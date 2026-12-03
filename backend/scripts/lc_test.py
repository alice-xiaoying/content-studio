# -*- coding: utf-8 -*-
"""版式编译器 · 快速自检（不开浏览器，只做结构与令牌检查）

用法（backend 目录）：
    python scripts/lc_test.py ../.threeway/wx-samples
    python scripts/lc_test.py xxx.html --out ../.threeway/lc-out

开浏览器的完整验收（几何 + 像素）见 lc_verify_all.py。
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lxml import etree  # noqa: E402

from services.layout_compiler import (change_token, compile_article, render,  # noqa: E402
                                      structural_equal, token_coverage)
from services.layout_compiler.dom import find_content, load  # noqa: E402
from services.layout_compiler.tree import clean_style, promote_img_src  # noqa: E402


def guess_title(html: str) -> str:
    for pat in (r"var msg_title\s*=\s*[\"']([^\"']+)",
                r'<meta property="og:title" content="([^"]+)"',
                r"<title>([^<]*)</title>"):
        m = re.search(pat, html)
        if m:
            return m.group(1).strip()
    return ""


def staticize(html_text: str) -> str:
    """原文静态化（与编译器同一口径），用于公平比对结构"""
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


def run_one(path: str, out_dir: str = "", url: str = "") -> dict:
    raw = open(path, "rb").read()
    html_text = raw.decode("utf-8", "ignore")
    title = guess_title(html_text)

    t0 = time.time()
    sk = compile_article(html_text, source_url=url, title=title)
    ms = int((time.time() - t0) * 1000)

    out_html = render(sk)
    se = structural_equal(staticize(html_text), out_html)
    recol = change_token(sk, "color", "accent", "#0b6bcb")
    se_recol = structural_equal(out_html, recol, ignore_colors=True)

    name = os.path.splitext(os.path.basename(path))[0]
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, name + ".skeleton.json"), "w", encoding="utf-8") as f:
            json.dump(sk, f, ensure_ascii=False, indent=1)
        with open(os.path.join(out_dir, name + ".rendered.html"), "w", encoding="utf-8") as f:
            f.write(out_html)
        with open(os.path.join(out_dir, name + ".recolored.html"), "w", encoding="utf-8") as f:
            f.write(recol)

    roles = {}
    for b in sk["blocks"]:
        roles[b["role"]] = roles.get(b["role"], 0) + 1

    return {
        "file": os.path.basename(path),
        "title": title,
        "src_kb": round(len(raw) / 1024),
        "ms": ms,
        "nodes": sk["fingerprint"]["node_count"],
        "blocks": sk["fingerprint"]["block_count"],
        "slots": len(sk["slots"]),
        "media": len(sk["media"]),
        "roles": roles,
        "tokens": sk["tokens"],
        "coverage": token_coverage(sk),
        "structure_equal": se["equal"],
        "structure_diffs": se["diff_count"],
        "recolor_hits": len(re.findall(r"#0b6bcb", recol, re.I)),
        "recolor_struct_diffs": se_recol["diff_count"],
        "promoted_imgs": sk["stats"]["img_promoted"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--out", default="")
    ap.add_argument("--url", default="")
    args = ap.parse_args()

    files = ([args.target] if os.path.isfile(args.target)
             else sorted(glob.glob(os.path.join(args.target, "*.html"))))
    files = [f for f in files if not re.search(r"\.(orig|rend|recol|rendered|recolored)\.html$", f)]
    if not files:
        print("没有找到 html 文件")
        return 1

    rows = []
    for p in files:
        try:
            rows.append(run_one(p, args.out, args.url))
        except Exception as e:
            import traceback
            print(f"[FAIL] {p}: {e}")
            traceback.print_exc()

    print()
    print(f"{'文件':<8}{'节点':>6}{'槽位':>6}{'令牌覆盖':>9}{'结构':>7}{'差异':>6}"
          f"{'换色命中':>9}{'换色改结构':>11}{'补图':>6}{'耗时':>7}")
    print("-" * 78)
    for r in rows:
        print(f"{r['file']:<8}{r['nodes']:>6}{r['slots']:>6}{r['coverage']:>9.2f}"
              f"{('OK' if r['structure_equal'] else 'BAD'):>7}{r['structure_diffs']:>6}"
              f"{r['recolor_hits']:>9}{r['recolor_struct_diffs']:>11}"
              f"{r['promoted_imgs']:>6}{r['ms']:>6}ms")
    print()
    for r in rows:
        t = r["tokens"]
        print(f"{r['file']}: {r['title'][:34]}")
        print(f"   tokens : text={t['color'].get('text')} accent={t['color'].get('accent')} "
              f"surface={t['color'].get('surface')} body={t['type']['body']:g}px "
              f"heading={t['type']['heading']:g}px")
        print(f"   roles  : {r['roles']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
