# -*- coding: utf-8 -*-
"""版式编译器 · 全量验收（结构 + 几何 + 像素）

对每篇样本做四件事：
  1. 编译 → 渲染，与原文比 **结构**（DOM 签名逐个节点）
  2. 375px 容器里量 **每个元素** 的 boundingRect，与原文比坐标
  3. 全页截图，与原文 **逐像素** 比
  4. 只改 accent 令牌再渲染，验证"换色不动版式"

用法（backend 目录）：
    python scripts/lc_verify_all.py ../.threeway/wx-samples --out ../.threeway/lc-verify
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lxml import etree  # noqa: E402
from PIL import Image  # noqa: E402
import numpy as np  # noqa: E402

from services.layout_compiler import (change_token, compile_article, render,  # noqa: E402
                                      structural_equal, token_coverage)
from services.layout_compiler.dom import find_content, load  # noqa: E402
from services.layout_compiler.tree import clean_style, promote_img_src  # noqa: E402
from lc_geo import SHELL, get_content  # noqa: E402

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]
EDGE = next((p for p in EDGE_CANDIDATES if os.path.exists(p)), None)


def edge(args, timeout=90):
    subprocess.run([EDGE] + args, capture_output=True, timeout=timeout)


def staticize(html_text: str) -> str:
    """原文静态化（与编译器同一口径），用于公平比对"""
    root = load(html_text)
    c = find_content(root)
    for el in c.iter():
        if not isinstance(el.tag, str):
            continue
        if el.get("style"):
            el.set("style", clean_style(el.get("style")))
        if el.tag == "img":
            promote_img_src(el)
    if c.get("style") == "":
        del c.attrib["style"]
    return etree.tostring(c, encoding="unicode", method="html")


def write_page(path: str, body: str):
    with open(path, "w", encoding="utf-8") as f:
        f.write(SHELL.format(body=body))


def geo(url: str) -> dict:
    out = subprocess.run(
        [EDGE, "--headless=new", "--disable-gpu", "--no-sandbox",
         "--user-data-dir=" + os.path.join(os.environ.get("TEMP", "/tmp"), "lcprof"),
         "--window-size=375,900", "--virtual-time-budget=5000", "--dump-dom", url],
        capture_output=True, timeout=120)
    txt = out.stdout.decode("utf-8", "ignore")
    i = txt.find("GEO:{")
    if i < 0:
        raise RuntimeError("no geo payload for " + url)
    obj, _end = json.JSONDecoder().raw_decode(txt[i + 4:])
    return obj


def shot(url: str, png: str, height: int):
    edge(["--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
          "--user-data-dir=" + os.path.join(os.environ.get("TEMP", "/tmp"), "lcprof"),
          f"--window-size=375,{min(height + 1, 20000)}",
          "--screenshot=" + png, url])


def pixel_diff(p1: str, p2: str):
    a = np.array(Image.open(p1).convert("RGB")).astype(int)
    b = np.array(Image.open(p2).convert("RGB")).astype(int)
    h = min(a.shape[0], b.shape[0])
    w = min(a.shape[1], b.shape[1])
    a, b = a[:h, :w], b[:h, :w]
    d = np.abs(a - b).sum(axis=2)
    return {
        "px_diff_pct": round(float((d > 10).mean() * 100), 4),
        "px_any_pct": round(float((d > 0).mean() * 100), 4),
        "shape_a": [int(a.shape[1]), int(a.shape[0])],
        "shape_b": [int(b.shape[1]), int(b.shape[0])],
    }


def geo_compare(A, B):
    """按文本对齐比坐标；返回最大偏差与角度的分位数"""
    idx = {}
    for j, it in enumerate(B["items"]):
        idx.setdefault(it["txt"], []).append(j)
    used, pairs = set(), []
    for it in A["items"]:
        for j in idx.get(it["txt"], []):
            if j not in used:
                used.add(j)
                pairs.append((it, B["items"][j]))
                break
    if not pairs:
        return {"pairs": 0}
    dy = max(abs(b["y"] - a["y"]) for a, b in pairs)
    dx = max(abs(b["x"] - a["x"]) for a, b in pairs)
    dw = max(abs(b["w"] - a["w"]) for a, b in pairs)
    dh = max(abs(b["h"] - a["h"]) for a, b in pairs)
    bad = sum(1 for a, b in pairs if abs(b["y"] - a["y"]) > 1 or abs(b["w"] - a["w"]) > 1)
    return {"pairs": len(pairs), "max_dy": round(dy, 1), "max_dx": round(dx, 1),
            "max_dw": round(dw, 1), "max_dh": round(dh, 1), "moved_gt1px": bad,
            "h_orig": A["h"], "h_rend": B["h"]}


def run_one(path: str, out: str):
    name = os.path.splitext(os.path.basename(path))[0]
    html_text = open(path, "rb").read().decode("utf-8", "ignore")
    sk = compile_article(html_text)
    out_html = render(sk)
    recol = change_token(sk, "color", "accent", "#0b6bcb")

    out = os.path.abspath(out)
    orig = staticize(html_text)
    se = structural_equal(orig, out_html)
    se_change = structural_equal(out_html, recol, ignore_colors=True)

    p_orig = os.path.join(out, f"{name}.orig.html")
    p_rend = os.path.join(out, f"{name}.rend.html")
    p_recol = os.path.join(out, f"{name}.recol.html")
    write_page(p_orig, orig)
    write_page(p_rend, out_html)
    write_page(p_recol, recol)

    A = geo("file:///" + p_orig.replace("\\", "/"))
    B = geo("file:///" + p_rend.replace("\\", "/"))
    C = geo("file:///" + p_recol.replace("\\", "/"))

    gc = geo_compare(A, B)
    gc_recol = geo_compare(A, C)

    s_orig = os.path.join(out, f"{name}.orig.png")
    s_rend = os.path.join(out, f"{name}.rend.png")
    s_recol = os.path.join(out, f"{name}.recol.png")
    shot("file:///" + p_orig.replace("\\", "/"), s_orig, A["h"])
    shot("file:///" + p_rend.replace("\\", "/"), s_rend, B["h"])
    shot("file:///" + p_recol.replace("\\", "/"), s_recol, C["h"])

    pd = pixel_diff(s_orig, s_rend)
    pd_recol = pixel_diff(s_orig, s_recol)

    title = sk["source"]["title"] or name
    return {
        "name": name, "title": title,
        "nodes": sk["fingerprint"]["node_count"],
        "blocks": sk["fingerprint"]["block_count"],
        "slots": len(sk["slots"]),
        "coverage": token_coverage(sk),
        "structure_equal": se["equal"],
        "structure_diffs": se["diff_count"],
        "structure_diff_sample": se["diffs"][:4],
        "recolor_structure_diffs": se_change["diff_count"],
        "tokens": sk["tokens"],
        "geo": gc,
        "geo_recol": gc_recol,
        "pixel": pd,
        "pixel_recol": pd_recol,
        "promoted_imgs": sk["stats"]["img_promoted"],
        "png": {"orig": s_orig, "rend": s_rend, "recol": s_recol},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    if not EDGE:
        print("找不到 Edge/Chrome，无法做几何与像素验收")
        return 1

    files = ([args.target] if os.path.isfile(args.target)
             else sorted(glob.glob(os.path.join(args.target, "*.html"))))
    files = [f for f in files if not re.search(r"\.(orig|rend|recol|rendered|recolored)\.html$", f)]
    out = args.out or os.path.join(os.path.dirname(os.path.abspath(args.target)), "lc-verify")
    os.makedirs(out, exist_ok=True)

    rows = []
    for p in files:
        r = run_one(p, out)
        rows.append(r)
        flag = "OK " if r["structure_equal"] and r["geo"].get("max_dy", 99) <= 1 else "!! "
        print(f"{flag}{r['name']}: 结构{'一致' if r['structure_equal'] else '不一致'} "
              f"几何 max_dy={r['geo'].get('max_dy')} 像素差={r['pixel']['px_diff_pct']}% "
              f"覆盖={r['coverage']:.2f}")

    with open(os.path.join(out, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    print("metrics ->", os.path.join(out, "metrics.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
