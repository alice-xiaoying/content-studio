# -*- coding: utf-8 -*-
"""清理 ComfyUI input/ 下的孤儿临时图（休整批 A3，DSH P1-2 的落地）。

背景：`push_to_comfyui`（发送工作流到 ComfyUI）会把 /uploads 里的图片复制进
ComfyUI/input/ 并命名 `wf_*`，`build_api` 路径刻意不回收（用户要在 ComfyUI 里
打开工作流时图还在）——设计使然，但用户若不打开/删了工作流，这些临时图就成孤儿。

本脚本默认 dry-run（只列不删）；确认后加 --delete 才真删。
删除条件（同时满足）：① 文件名 wf_* 前缀；② 修改时间超过 --older-hours（默认 24）。

用法：
    python scripts/cleanup_comfy_input.py            # 列出孤儿
    python scripts/cleanup_comfy_input.py --delete   # 真删（先看列表再执行）
"""
import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import COMFYUI_DIR  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="清理 ComfyUI input/ 孤儿 wf_* 临时图")
    ap.add_argument("--delete", action="store_true", help="真删（默认只列不删）")
    ap.add_argument("--older-hours", type=float, default=24, help="只清理超过 N 小时的文件（默认 24）")
    args = ap.parse_args()

    if not COMFYUI_DIR:
        print("未检测到 ComfyUI 目录（config.COMFYUI_DIR 为空），退出")
        return 1
    inp = Path(COMFYUI_DIR) / "input"
    if not inp.is_dir():
        print(f"input 目录不存在：{inp}")
        return 1

    cutoff = time.time() - args.older_hours * 3600
    orphans = []
    for p in sorted(inp.glob("wf_*")):
        try:
            if p.is_file() and p.stat().st_mtime < cutoff:
                orphans.append(p)
        except OSError:
            continue

    if not orphans:
        print(f"没有超过 {args.older_hours} 小时的 wf_* 孤儿文件")
        return 0

    total = sum(p.stat().st_size for p in orphans)
    print(f"发现 {len(orphans)} 个孤儿文件（合计 {total/1024/1024:.1f} MB）：")
    for p in orphans:
        print(f"  {p.name}  ({p.stat().st_size/1024:.0f} KB)")

    if not args.delete:
        print("\n（dry-run）确认无误后加 --delete 执行删除")
        return 0

    removed = 0
    for p in orphans:
        try:
            p.unlink()
            removed += 1
        except OSError as e:
            print(f"  删除失败 {p.name}: {e}")
    print(f"\n已删除 {removed}/{len(orphans)} 个文件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
