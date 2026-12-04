# -*- coding: utf-8 -*-
"""P0 发布打包骨架（v3.1-upgrade-strategy.md §3.2：GitHub Releases 附件约定）。

把一个版本打成"按需下载"的组件包，取代现在 1.18GB 整体 portable.zip：

  dist-release/
  ├─ app-<ver>.zip          # 域A·代码：backend 代码 + dist + VERSION.txt（约 35MB，多数升级只下这个）
  ├─ app-models-<mver>.zip  # 域A·模型权重：backend/models（SAM 等，约 371MB，权重不变则不重下）
  ├─ app-fonts-<fver>.zip   # 域A·字体：dist/fonts（约 67MB，字体不变则不重下）
  ├─ comfy-core-<cver>.zip  # 域B·ComfyUI 内核代码（约 48MB；P3-2）
  ├─ comfy-plugins-<pver>.zip # 域B·受管插件整替（约 300MB；P3-2，清单外用户插件不碰）
  ├─ update-manifest.json   # 显式声明各组件版本 + 目标路径 + sha256（启动器据此只拉变化的）
  └─ checksums.txt          # 每个附件的 sha256

为什么拆三个（实测组成，2026-10-23）：
- backend/models 371MB（SAM/SAM2 权重）+ dist/fonts 67MB 是静态资产，代码升级它们不变；
- 若不拆，每次加功能用户都要重下 400MB+，"按需升级"就废了。拆分后代码升级 ≈35MB。

安全纪律（铁律，代码里强制）：
- app.zip 只含【代码】：排除 uploads/、*.db、__pycache__、日志、测试文件；
- **learned_templates.json(.bak/.bak2) 是用户数据（AI 学习库，运行时写入）——绝不进任何包**；
- 每个包封好后扫描，发现数据位特征（uploads/、.db、__pycache__）立即删除该包并中止；
- 只读源目录，只写 dist-release/（纯新增目录，零数据风险）。

组件版本约定：
- app 版本 = VERSION.txt（每次发版都变）；
- app-models / app-fonts 有独立版本号（下方 MODELS_VERSION / FONTS_VERSION），
  **仅当权重/字体真的换了才手动 +1**——不变时启动器跳过下载。

域 B 的 comfy-core/plugins 两个分包已建（P3-2）：
- comfy-core-<comfyver>.zip：内核代码（排除 custom_nodes/models/input/output/user/temp、
  extra_model_paths.yaml——用户模型路由配置必须保留，约 48MB）；
- comfy-plugins-<pver>.zip：**只含 managed_plugins.txt 清单内的受管插件**（清单外的用户
  自装节点绝不进包、绝不被冲掉），并排除演示资产（examples/、Workflows/、*.mp4、*.gif，
  实测可从 989MB 降到 ~300MB）；
- comfy-python 包【暂不建】：内嵌 Python 环境实测 6.1GB，超 GitHub Releases 单附件
  2GB 上限，且用户重下 6GB 体感灾难。Python 环境变更走「requirements 重跑」
  （pip install -r ComfyUI/requirements.txt + manager_requirements.txt）或整包便携包渠道。

用法：
    python _make_release.py                 # 打全部组件包 + manifest + checksums
    python _make_release.py --notes "..."   # 附带发布说明（写进 manifest）
    python _make_release.py --channel ...   # 渠道覆盖；默认按 backend/version.py 的 PREVIEW 派生
"""

import hashlib
import json
import re
import sys
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION_FILE = ROOT / "VERSION.txt"
BACKEND = ROOT / "backend"
DIST = ROOT / "frontend" / "dist"
COMFY = ROOT / "ComfyUI"
COMFY_VERSION_TXT = COMFY / "comfyui_version.txt"
MANAGED_PLUGINS_FILE = COMFY / "managed_plugins.txt"
OUT_DIR = ROOT / "dist-release"

# 静态资产组件版本：仅当内容真的变更时手动 +1（启动器据此判断要不要重新下载）
MODELS_VERSION = "1"   # backend/models（SAM/SAM2 权重）
FONTS_VERSION = "1"    # dist/fonts（编辑器字体）
PLUGINS_VERSION = "1"  # ComfyUI/custom_nodes 受管插件（清单/内容变化时 +1）

# 任何包里【禁止出现】的数据位/噪音特征（封包后强制扫描）
FORBIDDEN_PATTERNS = ("uploads/", "__pycache__", ".db", ".pyc", ".log", "_test_", ".venv", "learned_templates")

# backend/ 代码排除规则（目录名命中即跳过；learned_templates* 是用户数据）
EXCLUDE_DIRS = {"uploads", "__pycache__", ".venv", "venv", "node_modules", ".git", "models",
                "screenshots"}          # screenshots/ 是截图脚本的临时落点
# `^_(?!_)`：**单下划线开头 = 开发期临时脚本**，36 个（_check_keys.py 读本机
# settings.json、_run_riemann.py / _serve.py 写死 D:\content-studio、_pixel_diff*.py
# 一次性比对…），它们不在版本库里，也不该随包发给用户。
# `(?!_)` 是给 __init__.py 留的：双下划线开头必须留，否则 backend 直接 import 崩。
# `preview.(gif|jpg)`：miniPaint 自带的演示图（3.4MB），index.html 里只引官网绝对地址，
# 本地这份从没被加载过。
EXCLUDE_FILE_RE = re.compile(
    r"(\.pyc$|\.log$|^_test_.*\.py$|^_(?!_).*\.py$|\.db$|^learned_templates"
    r"|^preview\.(gif|jpg)$)")

# ---- 域 B（ComfyUI）打包规则（P3-2）----
# comfy-core：内核代码；保留项（models/input/output/user/temp/custom_nodes）绝不进包，
# python/ 是内嵌 Python 环境（实测 6.1GB，超 GitHub 单附件上限 → comfy-python 包暂不建，
# 见模块 docstring），同样排除；extra_model_paths.yaml 是用户的模型路由配置，
# 升级时必须保留 → 排除。
COMFY_CORE_EXCLUDE_DIRS = {"custom_nodes", "models", "input", "output", "user", "temp",
                           "python", "tests", "tests-unit", "__pycache__", ".git", ".venv"}
COMFY_CORE_EXCLUDE_FILES = {"extra_model_paths.yaml", "managed_plugins.txt"}
COMFY_CORE_EXCLUDE_RE = re.compile(r"(\.pyc$|\.log$|\.db$|^_test_)")
# comfy-plugins：演示资产排除（实测占 676MB/989MB，非功能文件）；
# tests/ 与带头下划线的 _test_*.py 是第三方插件的开发文件，不随发布；
# ⚠️ 不能用通用 FORBIDDEN_PATTERNS 扫 plugins 包——"_test_" 子串会误伤
# 插件自带的 restart_test_server.sh / sam3 训练配置等正常文件（实测踩中）。
COMFY_PLUGIN_EXCLUDE_DIRS = {"__pycache__", ".git", "examples", "Workflows", "workflows", "tests"}
COMFY_PLUGIN_EXCLUDE_RE = re.compile(r"\.(mp4|gif|mov|avi)$|^_test_.*\.py$")
COMFY_PLUGIN_FORBID = ("uploads/", "__pycache__", ".pyc", ".db", ".log")


def read_managed_plugins():
    """读 ComfyUI/managed_plugins.txt → 受管条目列表（目录名或单文件名）。"""
    if not MANAGED_PLUGINS_FILE.exists():
        sys.exit(f"[FAIL] 缺少 {MANAGED_PLUGINS_FILE}（受管插件清单，域 B 整替依据）")
    names = []
    for line in MANAGED_PLUGINS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            names.append(line)
    if not names:
        sys.exit("[FAIL] managed_plugins.txt 为空")
    return names


def read_version():
    v = VERSION_FILE.read_text(encoding="utf-8").strip()
    if not v:
        sys.exit("[FAIL] VERSION.txt 为空")
    return v


def read_channel():
    """渠道标签跟随 backend/version.py 的 PREVIEW 标记，避免清单与发布口径打架。

    也可用 --channel 显式覆盖（如灰度渠道）。产物 channel 必须与 Release 的
    prerelease 标记一致：预览版写 preview，正式版写 stable。
    """
    if "--channel" in sys.argv:
        i = sys.argv.index("--channel")
        if i + 1 < len(sys.argv):
            c = sys.argv[i + 1].strip().lower()
            if c:
                return c
    try:
        src = (BACKEND / "version.py").read_text(encoding="utf-8")
        if re.search(r"^PREVIEW\s*=\s*True", src, re.M):
            return "preview"
    except Exception:
        pass
    return "stable"


def read_comfy_version():
    try:
        return COMFY_VERSION_TXT.read_text(encoding="utf-8").strip() or None
    except Exception:
        return None


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _add_tree(zf, base, arc_prefix, exclude_dirs, exclude_file_re):
    """把 base 目录树打进 zip（arc_prefix 为 zip 内前缀），按规则排除。"""
    n = 0
    for p in sorted(base.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(base)
        if any(part in exclude_dirs for part in rel.parts):
            continue
        if exclude_file_re.search(p.name):
            continue
        zf.write(p, arcname=f"{arc_prefix}{rel.as_posix()}")
        n += 1
    return n


def build_component(name, out_path, writer, forbid_prefixes=(), forbid_patterns=FORBIDDEN_PATTERNS):
    """封包 + 双重安检：① 数据位特征（forbid_patterns）② 包级禁入前缀
    （如 comfy-core 禁止出现 ComfyUI/models/、custom_nodes/、extra_model_paths.yaml）。
    任一命中 → 删除该包并中止（绝不带病发布）。
    注意：forbid_prefixes 里以 / 结尾的按前缀匹配，不结尾的按全等匹配
    （否则 extra_model_paths.yaml 会误伤 .yaml.example，pitfalls 类教训）。"""
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        nfiles = writer(zf)
    bad = []
    with zipfile.ZipFile(out_path) as zf:
        for n in zf.namelist():
            if any(pat in n for pat in forbid_patterns):
                bad.append(n)
            elif any((n.startswith(p) if p.endswith("/") else n == p) for p in forbid_prefixes):
                bad.append(n)
    if bad:
        out_path.unlink()
        sys.exit(f"[FAIL] {name} 中发现数据位特征，已删除该包并中止：{bad[:5]}")
    return nfiles, sha256_of(out_path), out_path.stat().st_size


def main():
    notes = []
    if "--notes" in sys.argv:
        i = sys.argv.index("--notes")
        if i + 1 < len(sys.argv):
            notes = [sys.argv[i + 1]]
    only = None
    if "--only" in sys.argv:
        i = sys.argv.index("--only")
        if i + 1 < len(sys.argv):
            only = sys.argv[i + 1]      # "app" | "comfy" | None（None=全部）

    version = read_version()
    comfy_version = read_comfy_version()
    OUT_DIR.mkdir(exist_ok=True)
    components = []

    # 1) app 代码包：backend/（不含 models/）+ dist/（不含 fonts/）+ VERSION.txt
    def write_app(zf):
        zf.write(VERSION_FILE, arcname="VERSION.txt")
        n = _add_tree(zf, BACKEND, "backend/", EXCLUDE_DIRS, EXCLUDE_FILE_RE)
        # backend/models 被整目录排除（371MB 权重走 app-models 包），但里面的
        # __init__.py 是 **ORM 包**（Article / Tag / Image / Folder …），routes/*.py
        # 全都 `from models import Article`。只在权重包里意味着：
        #   (1) 只装 app 包**起不来**（ModuleNotFoundError: models）；
        #   (2) 改一行模型定义就得让所有人重下 340MB。
        # 所以：代码进 app，权重留 models。同名文件在两边都有，内容一致，互不冲突。
        init_py = BACKEND / "models" / "__init__.py"
        if init_py.exists():
            zf.write(init_py, arcname="backend/models/__init__.py")
            n += 1
        n += _add_tree(zf, DIST, "dist/", {"fonts"}, re.compile(r"__never_match__"))
        return n

    if only in (None, "app"):
        n, digest, size = build_component(f"app-{version}", OUT_DIR / f"app-{version}.zip", write_app)
        print(f"app-{version}.zip: {n} 个文件, {size/1048576:.1f} MB")
        components.append({
            "name": "app", "version": version, "asset": f"app-{version}.zip",
            "sha256": digest, "size_bytes": size, "target": "./", "required": True,
            "desc": "后端代码 + 前端构建产物 + VERSION.txt",
        })

        # 2) 模型权重包：backend/models（独立版本，权重不变不重下）
        def write_models(zf):
            return _add_tree(zf, BACKEND / "models", "backend/models/",
                             {"__pycache__"}, re.compile(r"__never_match__"))

        n, digest, size = build_component(f"app-models-{MODELS_VERSION}",
                                          OUT_DIR / f"app-models-{MODELS_VERSION}.zip", write_models)
        print(f"app-models-{MODELS_VERSION}.zip: {n} 个文件, {size/1048576:.1f} MB")
        components.append({
            "name": "app-models", "version": MODELS_VERSION, "asset": f"app-models-{MODELS_VERSION}.zip",
            "sha256": digest, "size_bytes": size, "target": "./backend/models", "required": True,
            "desc": "SAM/SAM2 模型权重（仅权重变更时升版本）",
        })

        # 3) 字体包：dist/fonts（独立版本）
        def write_fonts(zf):
            return _add_tree(zf, DIST / "fonts", "dist/fonts/",
                             {"__pycache__"}, re.compile(r"__never_match__"))

        n, digest, size = build_component(f"app-fonts-{FONTS_VERSION}",
                                          OUT_DIR / f"app-fonts-{FONTS_VERSION}.zip", write_fonts)
        print(f"app-fonts-{FONTS_VERSION}.zip: {n} 个文件, {size/1048576:.1f} MB")
        components.append({
            "name": "app-fonts", "version": FONTS_VERSION, "asset": f"app-fonts-{FONTS_VERSION}.zip",
            "sha256": digest, "size_bytes": size, "target": "./dist/fonts", "required": True,
            "desc": "编辑器字体（仅字体变更时升版本）",
        })

    # ---- 域 B：ComfyUI 组件（P3-2）----
    comfy_components = []
    if comfy_version and COMFY.is_dir():
        # 4) comfy-core：内核代码（保留项/用户配置绝不进包）
        core_forbid = tuple(
            f"ComfyUI/{d}/" for d in ("models", "input", "output", "user", "temp", "custom_nodes", "python")
        ) + ("ComfyUI/extra_model_paths.yaml",)

        def write_core(zf):
            n = 0
            for p in sorted(COMFY.rglob("*")):
                if not p.is_file():
                    continue
                rel = p.relative_to(COMFY)
                if any(part in COMFY_CORE_EXCLUDE_DIRS for part in rel.parts):
                    continue
                if p.name in COMFY_CORE_EXCLUDE_FILES or COMFY_CORE_EXCLUDE_RE.search(p.name):
                    continue
                zf.write(p, arcname=f"ComfyUI/{rel.as_posix()}")
                n += 1
            return n

        n, digest, size = build_component(f"comfy-core-{comfy_version}",
                                          OUT_DIR / f"comfy-core-{comfy_version}.zip",
                                          write_core, core_forbid)
        print(f"comfy-core-{comfy_version}.zip: {n} 个文件, {size/1048576:.1f} MB")
        comfy_components.append({
            "name": "comfy-core", "version": comfy_version,
            "asset": f"comfy-core-{comfy_version}.zip",
            "sha256": digest, "size_bytes": size, "target": "./ComfyUI", "required": False,
            "desc": "ComfyUI 内核代码（保留 models/input/output/user/temp/custom_nodes/路由配置）",
        })

        # 5) comfy-plugins：只打受管清单内的插件（用户自装节点不进包不被冲）
        managed = read_managed_plugins()
        missing = [m for m in managed if not (COMFY / "custom_nodes" / m).exists()]
        if missing:
            sys.exit(f"[FAIL] 受管清单有条目不存在：{missing}（请核对 managed_plugins.txt）")
        plugins_forbid = ("ComfyUI/custom_nodes/__pycache__",)

        def write_plugins(zf):
            n = 0
            for m in managed:
                src = COMFY / "custom_nodes" / m
                if src.is_file():
                    zf.write(src, arcname=f"ComfyUI/custom_nodes/{m}")
                    n += 1
                    continue
                for p in sorted(src.rglob("*")):
                    if not p.is_file():
                        continue
                    rel = p.relative_to(src)
                    if any(part in COMFY_PLUGIN_EXCLUDE_DIRS for part in rel.parts):
                        continue
                    if COMFY_PLUGIN_EXCLUDE_RE.search(p.name):
                        continue
                    zf.write(p, arcname=f"ComfyUI/custom_nodes/{m}/{rel.as_posix()}")
                    n += 1
            return n

        n, digest, size = build_component(f"comfy-plugins-{PLUGINS_VERSION}",
                                          OUT_DIR / f"comfy-plugins-{PLUGINS_VERSION}.zip",
                                          write_plugins, plugins_forbid,
                                          forbid_patterns=COMFY_PLUGIN_FORBID)
        print(f"comfy-plugins-{PLUGINS_VERSION}.zip: {n} 个文件, {size/1048576:.1f} MB"
              f"（受管 {len(managed)} 项）")
        comfy_components.append({
            "name": "comfy-plugins", "version": PLUGINS_VERSION,
            "asset": f"comfy-plugins-{PLUGINS_VERSION}.zip",
            "sha256": digest, "size_bytes": size, "target": "./ComfyUI/custom_nodes",
            "required": False,
            "desc": f"受管插件整替（{len(managed)} 项，见 managed_plugins.txt；用户自装不动）",
            "managed_count": len(managed),
        })

    manifest = {
        "manifest_version": 1,
        "channel": read_channel(),
        "published_at": date.today().isoformat(),
        "app": {"version": version, "asset": f"app-{version}.zip"},
        "components": components + comfy_components,
        "comfyui": {"version": comfy_version},
        "requires_comfy": comfy_version,
        "notes": notes,
        "_todo_p1": "data/ 分家后，user_settings.json 备份/恢复入口进启动器（P4）",
    }
    all_assets = components + comfy_components
    (OUT_DIR / "update-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "checksums.txt").write_text(
        "".join(f"{c['sha256']}  {c['asset']}\n" for c in all_assets), encoding="utf-8"
    )

    total = sum(c["size_bytes"] for c in all_assets)
    print(f"完成，产物在 {OUT_DIR}/：")
    for c in all_assets:
        print(f"  {c['asset']}  ({c['size_bytes']/1048576:.1f} MB)")
    print(f"  update-manifest.json / checksums.txt  合计 {total/1048576:.1f} MB")
    print(f"提示：把这些文件作为附件挂到 GitHub Release v{version}；URL 由 Release 资产解析。")
    print(f"升级成本提示：用户已装同版本 models/fonts/comfy-plugins 时，本次升级只需下载 app-{version}.zip"
          + (f" + comfy-core-{comfy_version}.zip" if comfy_components else "") + "。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
