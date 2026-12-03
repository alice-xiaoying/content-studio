# -*- coding: utf-8 -*-
"""版式编译器 · 几何验收（真实浏览器）

只做一件事：把「原文」和「编译后渲染」放进同一个 375px 容器，
用 headless Edge 量每个元素的 boundingRect，然后逐元素比坐标。

用法（backend 目录）：
    python scripts/lc_geo.py ../.threeway/wx-samples
产出：../.threeway/lc-geo/<name>.orig.html / .rend.html / .cmp.html
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lxml import etree, html as lhtml  # noqa: E402

from services.layout_compiler import compile_article, render  # noqa: E402

SHELL = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<style>
  html,body{{margin:0;padding:0;background:#fff}}
  #wrap{{width:375px;margin:0;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
        font-size:17px;line-height:1.6;color:#333;word-wrap:break-word}}
  #wrap img{{max-width:100%}}
</style></head>
<body><div id="wrap">{body}</div>
<pre id="__geo" style="display:none"></pre>
<script>
(function(){{
  var wrap = document.getElementById('wrap');
  var items = [];
  var all = wrap.getElementsByTagName('*');
  for (var i = 0; i < all.length; i++) {{
    var el = all[i];
    var r = el.getBoundingClientRect();
    var direct = '';
    for (var n = el.firstChild; n; n = n.nextSibling) {{
      if (n.nodeType === 3) direct += n.nodeValue;
    }}
    direct = direct.replace(/\\s+/g, ' ').trim();
    var cs = getComputedStyle(el);
    if (!direct && el.tagName !== 'IMG' && el.tagName !== 'SECTION' && el.tagName !== 'HR' && el.tagName !== 'P') continue;
    items.push({{
      t: el.tagName, k: i, x: +r.x.toFixed(1), y: +(r.y + window.scrollY).toFixed(1),
      w: +r.width.toFixed(1), h: +r.height.toFixed(1),
      txt: direct.slice(0, 80),
      fs: cs.fontSize, lh: cs.lineHeight, c: cs.color, bg: cs.backgroundColor,
      d: cs.display, mw: cs.maxWidth, pl: cs.paddingLeft, pr: cs.paddingRight,
      ta: cs.textAlign, fw: cs.fontWeight, ls: cs.letterSpacing
    }});
  }}
  document.getElementById('__geo').textContent = 'GEO:' + JSON.stringify({{
    h: document.documentElement.scrollHeight, w: wrap.scrollWidth, items: items
  }});
}})();
</script>
</body></html>
"""


def get_content(root):
    for expr in ('//*[@id="js_content"]',
                 '//*[contains(@class,"rich_media_content")]',
                 "//article", "//body"):
        hits = root.xpath(expr)
        for h in hits:
            if h is not None and len(h) > 0:
                return h
    return root


def original_body(html_text: str) -> str:
    """取原文正文子树，做与编译器**完全相同**的静态化处理，才好公平比几何：
      · 去掉 visibility:hidden / opacity:0（微信等 JS 显示）
      · 懒加载图 data-src → src（微信等 JS 替换）
    """
    from services.layout_compiler.tree import clean_style, promote_img_src

    parser = lhtml.HTMLParser(recover=True, encoding="utf-8", huge_tree=True)
    root = lhtml.document_fromstring(html_text, parser=parser)
    c = get_content(root)
    for el in c.iter():
        if not isinstance(el.tag, str):
            continue
        st = el.get("style")
        if st:
            el.set("style", clean_style(st))
        if el.tag == "img":
            promote_img_src(el)
    if c.get("style") == "":
        del c.attrib["style"]
    inner = (c.text or "")
    for ch in c:
        if isinstance(ch.tag, str):
            inner += etree.tostring(ch, encoding="unicode", method="html")
    return inner


def write_pages(path: str, out_dir: str, name: str):
    html_text = open(path, "rb").read().decode("utf-8", "ignore")
    sk = compile_article(html_text)
    orig = original_body(html_text)
    rend = render(sk)

    for tag, body in (("orig", orig), ("rend", rend)):
        p = os.path.join(out_dir, f"{name}.{tag}.html")
        with open(p, "w", encoding="utf-8") as f:
            f.write(SHELL.format(body=body))
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    files = ([args.target] if os.path.isfile(args.target)
             else sorted(glob.glob(os.path.join(args.target, "*.html"))))
    files = [f for f in files if not re.search(r"\.(orig|rend|rendered|recolored)\.html$", f)]
    out = args.out or os.path.join(os.path.dirname(os.path.abspath(args.target)), "lc-geo")
    os.makedirs(out, exist_ok=True)
    for p in files:
        name = os.path.splitext(os.path.basename(p))[0]
        write_pages(p, out, name)
        print("wrote", name)
    print("out ->", out)


if __name__ == "__main__":
    raise SystemExit(main())
