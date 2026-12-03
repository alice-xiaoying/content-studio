# -*- coding: utf-8 -*-
"""Agent 小循环运行入口（第 78 批）—— 一条命令跑完整任务。

用法：
    python agent_run.py --goal "黎曼猜想被 AI 证明" --article docs/refs/riemann/article.txt

自己上网搜资料 → 出结构 → 渲染 → 过闸门 → 截图 → 交付。
全程只给两样原始输入：题目 + 文章文字（可选图片）。
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time

BK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BK, "backend"))
os.chdir(os.path.join(BK, "backend"))

from services.agent_core.loop import AgentCore
from services.agent_core.tools import REGISTRY
from services.agent_core import builtin_tools  # noqa: F401


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--goal", required=True, help="任务目标")
    ap.add_argument("--article", default="", help="文章文字文件（可选）")
    ap.add_argument("--images", nargs="*", default=[], help="图片 URL 列表")
    ap.add_argument("--budget", type=float, default=2.0, help="本次预算（元）")
    ap.add_argument("--turns", type=int, default=12, help="最大轮次")
    ap.add_argument("--out", default="", help="输出目录")
    args = ap.parse_args()

    article = ""
    if args.article:
        p = args.article if os.path.isabs(args.article) else os.path.join(BK, args.article)
        article = open(p, encoding="utf-8").read()
        print(f"输入文章：{len(article)} 字")

    out = args.out or os.path.join(BK, "docs", "refs", "agent_runs",
                                   time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(out, exist_ok=True)

    print(f"目标：{args.goal}")
    print(f"工具：{', '.join(REGISTRY.names())}")
    print(f"预算：{args.budget} 元 / 上限 {args.turns} 轮")
    print("-" * 60)

    t0 = time.monotonic()
    agent = AgentCore(budget=args.budget, max_turns=args.turns)
    result = await agent.run(args.goal, article=article,
                             images=args.images, workdir=out)
    elapsed = time.monotonic() - t0

    print("-" * 60)
    print(f"完成：{len(result['html'])} 字符 HTML / {result['steps']} 步 / "
          f"{elapsed:.1f}s")
    print("护栏：", result["guard"])
    print("轨迹：")
    for t in result["trace"]:
        print(f"  #{t['turn']:<2} {t['action']:<18} → {t['result'][:60]}")

    html_path = os.path.join(out, "result.html")
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8">'
            '<style>body{margin:0;background:#EDEDED}'
            '#wx{width:640px;margin:0 auto;font-family:"PingFang SC",sans-serif;}'
            '</style></head><body><div id="wx">' + result["html"] +
            '</div></body></html>')
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(page)
    print("产出：", html_path)
    if result.get("session_path"):
        print("日志：", result["session_path"])


if __name__ == "__main__":
    asyncio.run(main())
