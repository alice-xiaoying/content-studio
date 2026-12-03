# -*- coding: utf-8 -*-
"""几何对比：原文 vs 编译渲染（读取 lc_geo 产出的 .geo.json）

用法：python scripts/lc_geodiff.py ../.threeway/lc-geo
"""
from __future__ import annotations

import glob
import json
import os
import sys


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def align(a, b):
    """按文本做贪心对齐，返回 [(ai, bi)]"""
    idx = {}
    for j, it in enumerate(b):
        idx.setdefault(it["txt"], []).append(j)
    pairs = []
    used = set()
    for i, it in enumerate(a):
        cand = idx.get(it["txt"])
        if not cand:
            continue
        for j in cand:
            if j in used:
                continue
            used.add(j)
            pairs.append((i, j))
            break
    return pairs


def main():
    d = sys.argv[1] if len(sys.argv) > 1 else "."
    names = sorted({os.path.basename(p).split(".")[0]
                    for p in glob.glob(os.path.join(d, "*.orig.geo.json"))})
    for n in names:
        A = load(os.path.join(d, f"{n}.orig.geo.json"))
        B = load(os.path.join(d, f"{n}.rend.geo.json"))
        pairs = align(A["items"], B["items"])
        diffs = []
        for i, j in pairs:
            a, b = A["items"][i], B["items"][j]
            diffs.append((abs(b["y"] - a["y"]), abs(b["x"] - a["x"]),
                          abs(b["w"] - a["w"]), a, b))
        diffs.sort(key=lambda t: -(t[0] + t[2]))
        bad = [x for x in diffs if x[0] > 6 or x[2] > 6]
        print(f"\n=== {n} ===")
        print(f"  页高 orig={A['h']} rend={B['h']} (差 {B['h']-A['h']:+})")
        print(f"  内容宽 orig={A['w']} rend={B['w']}")
        print(f"  元素 orig={len(A['items'])} rend={len(B['items'])} 配对={len(pairs)}")
        print(f"  位置/宽度偏差>6px: {len(bad)} / {len(pairs)}")
        for dy, dx, dw, a, b in diffs[:10]:
            t = (a["txt"] or a["t"])[:26].replace("\n", " ")
            print(f"   dy={dy:7.1f} dx={dx:6.1f} dw={dw:6.1f} | {t!r:<30}"
                  f" y {a['y']:.0f}->{b['y']:.0f} x {a['x']:.0f}->{b['x']:.0f}"
                  f" w {a['w']:.0f}->{b['w']:.0f}")
        # 溢出的元素（右边超出 375）
        over = [(it["x"] + it["w"], it) for it in B["items"] if it["x"] + it["w"] > 376]
        print(f"  渲染后溢出右边界的元素: {len(over)}")
        for r, it in sorted(over, key=lambda p: -p[0])[:5]:
            print(f"     right={r:.0f} {it['t']} {it['txt'][:24]!r} w={it['w']}")
        # 字号/行高差异
        fs = [(a, b) for i, j in pairs for a, b in [(A["items"][i], B["items"][j])]
              if a["fs"] != b["fs"] and a["txt"]]
        print(f"  字号不一致: {len(fs)}")
        for a, b in fs[:4]:
            print(f"     {a['fs']} -> {b['fs']} | {a['txt'][:24]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
