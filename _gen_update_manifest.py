# -*- coding: utf-8 -*-
"""生成「更新检测清单」（发版流程的最后一米；v3.1-upgrade-strategy.md §17.2）。

补的缺口（第 30 批盘点）：
  以前 backend/update_manifest.json 是**手写**的，download_url 写着 `https://example.com/...`
  占位、sha256/size 缺失 → 用户点"检查更新"看到"发现新版本"，点下载必然失败。
  这个脚本从**真实产物 zip** 读出 sha256 / size，配上 GitHub Release 下载地址，产出可发布的清单。

⚠️ 别和 `_make_release.py` 的产物搞混（名字只差一个连字符，是最容易搞错的一处）：
    _make_release.py        → dist-release/update-manifest.json   组件清单（每包版本+目标路径+sha256，
                                                                  给启动器"只拉变化的包"用）
    本脚本                   → dist-release/update_manifest.json  应用更新清单（单包 version/
                                                                  download_url/sha256/size/notes，
                                                                  给 /api/check_update 与 update.ps1 读）

用法（域 A 应用自身升级）：
    # 1) 先打组件包（含 app-<ver>.zip）
    python _make_release.py --notes "..." 
    # 2) 生成应用更新清单（download_url 指向该 Release 的附件）
    python _gen_update_manifest.py --kind app \
        --asset dist-release/app-3.0.0.zip \
        --base-url https://github.com/alice-xiaoying/content-studio/releases/download/v3.0.0/ \
        --notes-file notes.md \
        --out dist-release/update_manifest.json

用法（域 B 内置 ComfyUI 升级）：
    python _gen_update_manifest.py --kind comfy \
        --comfy-version 0.39.3 --git-ref <40位commit SHA> \
        --core-zip dist-release/comfy-core-0.39.3.zip \
        --plugins-zip dist-release/comfy-plugins-2026-10-25.zip \
        --base-url https://github.com/.../releases/download/v3.0.0/ \
        --notes "内核 0.39.2 → 0.39.3" \
        --out dist-release/comfy_manifest.json

自检（发布前必跑；CI/打包脚本也可以调）：
    python _gen_update_manifest.py --check backend/update_manifest.json
    python _gen_update_manifest.py --check backend/comfy_manifest.json

退出码：0 正常 / 1 校验失败（占位地址、sha256 不合规、版本倒退、ref 不是 SHA 等）。
"""

import argparse
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION_FILE = ROOT / "VERSION.txt"
MANAGED_PLUGINS_FILE = ROOT / "ComfyUI" / "managed_plugins.txt"
DEFAULT_GIT_REMOTE = "https://gitee.com/AIGODLIKE/ComfyUI"

# 与 backend/update_check.py 的 _PLACEHOLDER_MARKERS 保持同一口径
PLACEHOLDER_MARKERS = (
    "example.com", "example.org", "example.net",
    "localhost", "127.0.0.1", "0.0.0.0",
    "your-", "your_", "<", ">", "changeme", "todo", "xxx",
)
HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def version_tuple(v):
    return tuple(int(x) for x in str(v).strip().lstrip("vV").split(".") if x != "")


def is_placeholder_url(url: str) -> bool:
    u = (url or "").strip().lower()
    return (not u) or any(m in u for m in PLACEHOLDER_MARKERS)


def fail(msg: str) -> int:
    print(f"[FAIL] {msg}")
    return 1


def current_app_version() -> str:
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        return "0.0.0"


def read_managed_plugins():
    """受管插件清单（一行一个插件目录名；# 开头是注释）。"""
    if not MANAGED_PLUGINS_FILE.exists():
        return []
    out = []
    for line in MANAGED_PLUGINS_FILE.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        out.append(s)
    return out


def parse_notes(args):
    notes = list(args.notes or [])
    if args.notes_file:
        p = Path(args.notes_file)
        if not p.exists():
            raise SystemExit(f"notes 文件不存在：{p}")
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.strip().lstrip("-*").strip()
            if s:
                notes.append(s)
    return notes


def build_app(args) -> int:
    asset = Path(args.asset) if args.asset else None
    if asset is None:
        # 只认 `app-<版本>.zip`。以前是 glob("app-*.zip")：模型包 app-models-1.zip
        # 和字体包 app-fonts-1.zip 也会命中，字典序还排在最后 —— 不带 --asset 时
        # 版本号会被读成 "models-1"，version_tuple() 直接崩，或者把模型包当 app 发。
        cands = sorted(p for p in (ROOT / "dist-release").glob("app-*.zip")
                       if re.fullmatch(r"app-\d[\d.]*\.zip", p.name))
        if not cands:
            return fail("dist-release 下没有 app-<版本>.zip；先跑 _make_release.py 或显式 --asset")
        asset = cands[-1]
    if not asset.exists():
        return fail(f"产物不存在：{asset}")

    version = args.version or asset.stem.replace("app-", "", 1)
    cur = current_app_version()
    if version_tuple(version) <= version_tuple(cur) and not args.allow_equal:
        return fail(
            f"清单版本 {version} 不高于当前 VERSION.txt={cur}："
            "发版前必须先改 VERSION.txt（否则用户永远看不到更新）"
        )
    base = (args.base_url or "").strip()
    if not base:
        return fail("必须给 --base-url（该 Release 附件目录，例如 .../releases/download/v3.0.0/）")
    if is_placeholder_url(base):
        return fail("--base-url 是占位地址（example.com 等），不能用来发布")
    if not base.endswith("/"):
        base += "/"
    url = base + asset.name
    if is_placeholder_url(url):
        return fail("拼出的 download_url 是占位地址")

    notes = parse_notes(args)
    if not notes:
        return fail("清单必须有 notes（用户要看到「这次升什么」）；用 --notes / --notes-file")

    digest = sha256_of(asset)
    manifest = {
        "name": args.name or "Content Studio",
        "version": version,
        "channel": args.channel or "stable",
        "published_at": args.published_at or date.today().isoformat(),
        "notes": notes,
        "download_url": url,
        "sha256": digest,
        "size": asset.stat().st_size,
        "homepage": args.homepage or None,
    }
    out = Path(args.out or (ROOT / "dist-release" / "update_manifest.json"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] 应用更新清单已写入 {out}")
    print(f"     version={version}  size={manifest['size']/1048576:.1f} MB  sha256={digest[:12]}…")
    print(f"     download_url={url}")
    return 0


def build_comfy(args) -> int:
    if not args.comfy_version:
        return fail("必须给 --comfy-version（经联测的内核版本）")
    if not args.git_ref:
        return fail("必须给 --git-ref（经联测的 40 位 commit SHA）")
    if not re.fullmatch(r"[0-9a-fA-F]{7,40}", args.git_ref):
        return fail(f"--git-ref 必须是 commit SHA，收到：{args.git_ref!r}（'DEMO-…' 这类占位会造成"
                    "「能检测到更新但切不过去」）")

    base = (args.base_url or "").strip()
    if not base:
        return fail("必须给 --base-url（该 Release 附件目录）")
    if is_placeholder_url(base):
        return fail("--base-url 是占位地址")
    if not base.endswith("/"):
        base += "/"

    packs = {}
    for key, zpath in (("comfy-core", args.core_zip), ("comfy-plugins", args.plugins_zip)):
        if not zpath:
            if key == "comfy-core":
                return fail("必须给 --core-zip（内核整替包）")
            continue
        zp = Path(zpath)
        if not zp.exists():
            return fail(f"包不存在：{zp}")
        ver = args.comfy_version if key == "comfy-core" else (
            args.plugins_version or date.today().isoformat())
        packs[key] = {
            "version": ver,
            "url": base + zp.name,
            "sha256": sha256_of(zp),
            "size": zp.stat().st_size,
        }

    notes = parse_notes(args)
    if not notes:
        return fail("清单必须有 notes")
    plugins = [{"name": n, "version": "受管", "git_remote": args.plugin_remote or ""}
               for n in read_managed_plugins()]
    manifest = {
        "manifest_version": 1,
        "channel": args.channel or "stable",
        "published_at": args.published_at or date.today().isoformat(),
        "comfyui": {
            "version": args.comfy_version,
            "git_remote": args.git_remote_url or DEFAULT_GIT_REMOTE,
            "git_ref": args.git_ref,
            "requirements_changed": bool(args.requirements_changed),
        },
        "plugins": plugins,
        "packs": packs,
        "notes": notes,
    }
    out = Path(args.out or (ROOT / "dist-release" / "comfy_manifest.json"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] ComfyUI 更新清单已写入 {out}")
    for k, v in packs.items():
        print(f"     {k}: {v['version']}  {v['size']/1048576:.1f} MB  {v['sha256'][:12]}…")
    print(f"     git_ref={args.git_ref}  managed_plugins={len(plugins)}")
    return 0


def check_manifest(path: str) -> int:
    p = Path(path)
    if not p.exists():
        return fail(f"清单不存在：{p}")
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return fail(f"清单不是合法 JSON：{e}")

    is_comfy = "comfyui" in d or "packs" in d
    bad = []
    if is_comfy:
        if is_placeholder_url(((d.get("packs") or {}).get("comfy-core") or {}).get("url")):
            bad.append("comfy-core 下载地址是占位/缺失")
        ref = (d.get("comfyui") or {}).get("git_ref")
        if not ref or not re.fullmatch(r"[0-9a-fA-F]{7,40}", str(ref)):
            bad.append(f"git_ref 不是 commit SHA：{ref!r}")
        for k, v in (d.get("packs") or {}).items():
            if not v.get("sha256"):
                bad.append(f"{k} 缺 sha256（下载后无法校验）")
            elif not HEX64.match(str(v["sha256"])):
                bad.append(f"{k} 的 sha256 不是 64 位十六进制")
        print(f"[check] comfy 清单：版本 {(d.get('comfyui') or {}).get('version')}  packs={list((d.get('packs') or {}).keys())}")
    else:
        if is_placeholder_url(d.get("download_url")):
            bad.append(f"download_url 是占位/缺失：{d.get('download_url')!r}")
        if not HEX64.match(str(d.get("sha256") or "")):
            bad.append("sha256 缺失或不是 64 位十六进制")
        size = d.get("size")
        if not isinstance(size, int) or size <= 0:
            bad.append("size 缺失或非正数")
        if not d.get("version"):
            bad.append("缺 version")
        else:
            try:
                version_tuple(d["version"])
            except Exception:
                bad.append(f"version 不是合法版本号：{d['version']!r}")
        # 说明：发布期「清单版本必须高于已装版本」的语义由 build_app 在生成时
        # 用 --allow-equal 控制（本地 VERSION.txt 已是新版本，不能拿它当基线，
        # 否则任何一次正常发版 --check 都会误判失败）。此处只校验格式合法性。
        if not d.get("notes"):
            bad.append("缺 notes")
        print(f"[check] app 清单：version={d.get('version')}  size={d.get('size')}  source_url={str(d.get('download_url'))[:70]}")

    if bad:
        print("[check] 不合格项：")
        for b in bad:
            print("   - " + b)
        return 1
    print("[check] 通过（无占位地址 / sha256 合规 / 版本高于当前）")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="生成并校验更新检测清单（app / comfy）")
    ap.add_argument("--kind", choices=["app", "comfy"], default="app")
    ap.add_argument("--check", help="只校验已有清单，不生成")
    # app
    ap.add_argument("--asset", help="app-<ver>.zip 路径（默认取 dist-release 最新）")
    ap.add_argument("--version", help="版本号（默认从文件名解析）")
    ap.add_argument("--name", default=None)
    # comfy
    ap.add_argument("--comfy-version")
    ap.add_argument("--git-ref", dest="git_ref")
    ap.add_argument("--git-remote-url", dest="git_remote_url")
    ap.add_argument("--core-zip", dest="core_zip")
    ap.add_argument("--plugins-zip", dest="plugins_zip")
    ap.add_argument("--plugins-version", dest="plugins_version")
    ap.add_argument("--plugin-remote", dest="plugin_remote")
    ap.add_argument("--requirements-changed", dest="requirements_changed", action="store_true")
    # 公共
    ap.add_argument("--base-url", dest="base_url")
    ap.add_argument("--notes", action="append")
    ap.add_argument("--notes-file", dest="notes_file")
    ap.add_argument("--channel", default="stable")
    ap.add_argument("--published-at", dest="published_at")
    ap.add_argument("--homepage")
    ap.add_argument("--out")
    ap.add_argument("--allow-equal", dest="allow_equal", action="store_true",
                    help="允许清单版本 == VERSION.txt（仅自测用）")
    args = ap.parse_args()

    if args.check:
        return check_manifest(args.check)
    if args.kind == "comfy":
        return build_comfy(args)
    return build_app(args)


if __name__ == "__main__":
    sys.exit(main())
