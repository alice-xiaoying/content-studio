# -*- coding: utf-8 -*-
"""P0 版本派生同步（v3.1-upgrade-strategy.md §7：版本唯一真相源）。

权威链路：git tag v2.x.y → VERSION.txt（唯一真相源）→ 其余全部派生。
本脚本把真相源同步到各个"派生位"，并做一致性校验：

  1. VERSION.txt            → frontend/package.json 的 "version"
  2. ComfyUI/comfyui_version.py 的 __version__ → ComfyUI/comfyui_version.txt（域 B 真相源）

用法：
    python _sync_version.py            # 同步 + 校验，打印报告
    python _sync_version.py --check    # 只校验不同步（CI 可用来卡不一致）

约定：
- 发版只改 VERSION.txt（和打 git tag），然后跑一次本脚本；
- backend/version.py 不需要同步——它运行时直接读 VERSION.txt；
- 改 ComfyUI 内核版本后跑一次本脚本，刷新域 B 真相源文件。
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION_FILE = ROOT / "VERSION.txt"
PACKAGE_JSON = ROOT / "frontend" / "package.json"
COMFY_DIR = ROOT / "ComfyUI"
COMFY_VERSION_PY = COMFY_DIR / "comfyui_version.py"
COMFY_VERSION_TXT = COMFY_DIR / "comfyui_version.txt"

# 启动器/打包树（无 git，独立于本仓）——只校验，不回写。
LAUNCHER_VERSION_FILE = ROOT.parent / "content-studio-v2" / "VERSION.txt"


def read_text(p):
    try:
        return p.read_text(encoding="utf-8")
    except Exception:
        return None


def sync_package_json(version, check_only):
    """把 version 写进 package.json 顶层 "version"（正则替换，保持原格式）。"""
    text = read_text(PACKAGE_JSON)
    if text is None:
        return False, "package.json 读不到"
    matches = list(re.finditer(r'("version"\s*:\s*")[^"]*(")', text))
    if len(matches) != 1:
        return False, f"package.json 里找到 {len(matches)} 处 version 字段（预期 1），不敢乱改"
    m = matches[0]
    # 用分组切片重建（不要用 re.sub 模板：版本号 2.1.1 会把 \1 解析成组引用 \12）
    new = text[: m.start()] + m.group(1) + version + m.group(2) + text[m.end() :]
    if m.group(0) == f'"version": "{version}"':
        return True, f"package.json 已一致（{version}）"
    if check_only:
        return False, f"package.json={m.group(0)} 与 VERSION.txt={version} 不一致（--check 模式未改）"
    PACKAGE_JSON.write_text(new, encoding="utf-8")
    return True, f"package.json {m.group(0)} → {version}"


def sync_comfy_version_txt(check_only):
    """从 comfyui_version.py 的 __version__ 生成 comfyui_version.txt（域 B 真相源）。"""
    text = read_text(COMFY_VERSION_PY)
    if text is None:
        return False, "ComfyUI/comfyui_version.py 读不到（ComfyUI 未就位？）"
    m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', text)
    if not m:
        return False, "comfyui_version.py 里解析不到 __version__"
    ver = m.group(1)
    old = read_text(COMFY_VERSION_TXT)
    old = old.strip() if old else None
    if old == ver:
        return True, f"comfyui_version.txt 已一致（{ver}）"
    if check_only:
        return False, f"comfyui_version.txt={old} 与 comfyui_version.py={ver} 不一致（--check 模式未改）"
    COMFY_VERSION_TXT.write_text(ver + "\n", encoding="utf-8")
    return True, f"comfyui_version.txt {old} → {ver}"


def check_launcher_tree(version):
    """校验启动器树（D:\\content-studio-v2）的 VERSION.txt 是否与真相源一致。

    2026-11-28 F7 新增：启动器树**不在**本脚本原来的校验范围内，而 build_dist.ps1 的
    zip 名、gen_launcher.ps1 的 exe ProductVersion、panel.ps1 的版本标签分别从它取值。
    两棵树一旦漂移（当时 SRC=3.0.0 / V2=3.1.0），就会产出"文件名与包内版本对不上"的包，
    而且全程不报错。这里只**报警**不自动改 —— 版本号是发版决定，不能由同步脚本擅自写。
    """
    if not LAUNCHER_VERSION_FILE.exists():
        return True, "启动器树不存在，跳过"
    other = read_text(LAUNCHER_VERSION_FILE)
    other = other.strip() if other else None
    if other == version:
        return True, f"启动器树一致（{other}）"
    return False, (f"启动器树 VERSION.txt={other} 与真相源={version} 不一致 → "
                   f"build_dist 的 zip 名 / 启动器 exe 版本会跟着漂，发版前必须统一")


def main():
    check_only = "--check" in sys.argv[1:]
    ver = read_text(VERSION_FILE)
    ver = ver.strip() if ver else None
    if not ver:
        print("[FAIL] VERSION.txt 缺失或为空——它是唯一真相源，必须先建立")
        return 2
    print(f"VERSION.txt（真相源）: {ver}")

    ok = True
    for fn, label in (
        (lambda: sync_package_json(ver, check_only), "域A package.json"),
        (lambda: sync_comfy_version_txt(check_only), "域B comfyui_version.txt"),
        (lambda: check_launcher_tree(ver), "启动器树 VERSION.txt"),
    ):
        good, msg = fn()
        print(f"  [{'OK' if good else 'FAIL'}] {label}: {msg}")
        ok = ok and good

    print("版本校验:" + (" 全部一致" if ok else " 存在不一致"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
