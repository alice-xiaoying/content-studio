# -*- coding: utf-8 -*-
"""风格层验收：同一篇内容 → 多种**排布**（不一样，但风格仍在这个账号的分布里）

产品定义（2026-10-28 与用户对齐）：
  · **风格 = 排布**：组件词汇 / 组合顺序 / 间距节奏 / 层级 / 对齐 / 图片处理
  · **颜色不算风格**：只要整体协调（不冷暖对冲、不撞色、文字有对比），换什么色都行
  → 所以颜色不进"风格相似度"，只进"协调性检查"

三件事：
  1. 从 6 篇语料提炼**排布画像**（组件词汇 / 用法 / 参数区间 / 组合语法）
  2. 取一篇内容，按采样的排布生成 3 个变体
  3. 每个变体过三把尺子：
       安全尺（硬）：375 / 677 宽下无溢出、无文字被裁、嵌套 ≤15 层
       风格尺（排版）：组件分布 / 组合序列 / 参数区间 / 层级
       颜色尺（协调）：单主色、冷暖一致、文字对比 ≥4.5
     再量"和原文有多不一样"，证明不是模板替换

用法（backend 目录）：
    python scripts/lc_style.py ../.threeway/wx-samples --out ../.threeway/lc-style --shoot
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from services.layout_compiler import compile_article, render  # noqa: E402
from services.layout_compiler.style import (build_profile, color_coherence, compose,  # noqa: E402
                                            flow_units, sample_layout, summarize)

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]
EDGE = next((p for p in EDGE_CANDIDATES if os.path.exists(p)), None)
PROFILE_DIR = os.path.join(os.environ.get("TEMP", "/tmp"), "lcstyle")

SHELL = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<style>
  html,body{{margin:0;padding:0;background:#fff}}
  #wrap{{width:{w}px;margin:0;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
        font-size:17px;line-height:1.6;color:#333;word-wrap:break-word}}
  #wrap img{{max-width:100%}}
</style></head>
<body><div id="wrap">{body}</div>
<pre id="__rep" style="display:none"></pre>
<script>
(function(){{
  var wrap = document.getElementById('wrap');
  var vw = {w};
  function inScroller(el) {{
    var p = el.parentElement;
    while (p && p !== document.body) {{
      var cs = getComputedStyle(p);
      if (/(auto|scroll|hidden)/.test(cs.overflowX)) {{
        var r = p.getBoundingClientRect();
        if (r.right <= vw + 1.5) return true;
      }}
      p = p.parentElement;
    }}
    return false;
  }}
  var els = wrap.getElementsByTagName('*'), over = [], clip = [], depth = 0;
  for (var i = 0; i < els.length; i++) {{
    var el = els[i], r = el.getBoundingClientRect();
    var d = 0, p = el;
    while (p && p !== wrap) {{ d++; p = p.parentElement; }}
    if (d > depth) depth = d;
    if (r.width < 0.5 && r.height < 0.5) continue;
    if (r.right > vw + 1.5 && !inScroller(el)) {{
      over.push({{t: el.tagName, r: Math.round(r.right), w: Math.round(r.width),
                 tx: (el.textContent || '').slice(0, 24)}});
    }}
    var cs2 = getComputedStyle(el);
    if (el.scrollHeight > el.clientHeight + 3 && cs2.overflowY === 'hidden' && el.clientHeight > 0) {{
      clip.push({{t: el.tagName, sh: el.scrollHeight, ch: el.clientHeight}});
    }}
  }}
  document.getElementById('__rep').textContent = 'REP:' + JSON.stringify({{
    w: vw, h: document.documentElement.scrollHeight,
    scroll_w: document.documentElement.scrollWidth,
    count: els.length, depth: depth,
    over: over.slice(0, 6), over_n: over.length,
    clip: clip.slice(0, 6), clip_n: clip.length
  }});
}})();
</script></body></html>
"""


def measure(html_body: str, w: int, tag: str, out_dir: str) -> dict:
    p = os.path.join(out_dir, f"{tag}.{w}.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(SHELL.format(w=w, body=html_body))
    r = subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-sandbox",
                        "--user-data-dir=" + PROFILE_DIR, f"--window-size={w},900",
                        "--virtual-time-budget=5000", "--dump-dom",
                        "file:///" + p.replace("\\", "/")],
                       capture_output=True, timeout=120)
    txt = r.stdout.decode("utf-8", "ignore")
    i = txt.find("REP:{")
    if i < 0:
        raise RuntimeError("no REP payload for " + tag)
    obj, _ = json.JSONDecoder().raw_decode(txt[i + 4:])
    return obj


def shot(html_body: str, w: int, h: int, tag: str, out_dir: str) -> str:
    p = os.path.join(out_dir, f"{tag}.{w}.html")
    png = os.path.join(out_dir, f"{tag}.{w}.png")
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-sandbox",
                    "--hide-scrollbars", "--user-data-dir=" + PROFILE_DIR,
                    f"--window-size={w},{min(h + 1, 20000)}", "--screenshot=" + png,
                    "file:///" + p.replace("\\", "/")],
                   capture_output=True, timeout=200)
    return png


def pixel_diff(p1: str, p2: str) -> dict:
    a = np.array(Image.open(p1).convert("RGB")).astype(int)
    b = np.array(Image.open(p2).convert("RGB")).astype(int)
    h, w = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
    a, b = a[:h, :w], b[:h, :w]
    d = np.abs(a - b).sum(axis=2)
    return {"diff_pct": round(float((d > 10).mean() * 100), 2),
            "height": [int(a.shape[0]), int(b.shape[0])]}


def kinds(sk):
    return [u["feat"]["kind"] for u in flow_units(sk["tree"], sk.get("tokens") or {})]


def bigrams(seq):
    return Counter(zip(seq, seq[1:]))


def cosine(a: Counter, b: Counter) -> float:
    keys = set(a) | set(b)
    va = np.array([a.get(k, 0) for k in keys], dtype=float)
    vb = np.array([b.get(k, 0) for k in keys], dtype=float)
    na, nb = np.linalg.norm(va), np.linalg.norm(vb)
    return float(va.dot(vb) / (na * nb)) if na and nb else 0.0


def in_ranges(v, rng) -> bool:
    if not rng or rng.get("min") is None:
        return True
    return rng["min"] - 0.01 <= v <= rng["max"] + 0.01


def l1(a: Counter, b: Counter) -> float:
    keys = set(a) | set(b)
    sa, sb = sum(a.values()) or 1, sum(b.values()) or 1
    return round(sum(abs(a.get(k, 0) / sa - b.get(k, 0) / sb) for k in keys) / 2, 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("corpus")
    ap.add_argument("--out", default="")
    ap.add_argument("--content", default="", help="用哪一篇的内容（默认第一篇）")
    ap.add_argument("--shoot", action="store_true")
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.corpus, "*.html")))
    files = [f for f in files if not re.search(r"\.(orig|rend|recol|rendered|recolored)\.html$", f)]
    items = [(os.path.splitext(os.path.basename(p))[0],
              compile_article(open(p, "rb").read().decode("utf-8", "ignore"))) for p in files]

    prof = build_profile(items)
    out = os.path.abspath(args.out or os.path.join(args.corpus, "..", "lc-style"))
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "style_profile.json"), "w", encoding="utf-8") as f:
        json.dump(prof, f, ensure_ascii=False, indent=1)
    print(summarize(prof))
    print()

    src_name = args.content or items[0][0]
    src = dict(items)[src_name]
    src_kinds = kinds(src)

    corpus_kind = Counter()
    corpus_bigram = Counter()
    for _n, sk in items:
        ks = kinds(sk)
        corpus_kind.update(ks)
        corpus_bigram.update(bigrams(ks))

    variants = []
    for i, recipe in enumerate(("balanced", "warm", "cool")):
        L = sample_layout(prof, seed=100 + i * 7, recipe=recipe,
                          anchor_accent=(prof["accents"].get(src_name) or "#2487ba"))
        sk = compose(src, prof, L)
        html = render(sk)
        tag = f"v{i + 1}_{recipe}"
        r375 = measure(html, 375, tag, out)
        r677 = measure(html, 677, tag, out)
        ks = kinds(sk)
        checks = {
            "字号": in_ranges(L["body"], prof["ranges"]["font_size"]),
            "圆角": in_ranges(L["radius"], prof["ranges"]["radius"]),
            "内边距": in_ranges(L["pad"], prof["ranges"]["padding"]),
            "段间距": in_ranges(L["gap"], prof["ranges"]["gap"]),
        }
        variants.append({
            "tag": tag, "layout": L, "plan": sk["layout_plan"], "html": html,
            "rep375": r375, "rep677": r677,
            "layout_fit": {
                "kind_cosine": round(cosine(Counter(ks), corpus_kind), 3),
                "seq_cosine": round(cosine(bigrams(ks), corpus_bigram), 3),
                "range_ok": sum(1 for v in checks.values() if v),
                "range_checks": checks,
            },
            "color_fit": color_coherence(L["color"], prof["accents"].get(src_name)),
            "vs_source": {
                "kind_l1": l1(Counter(ks), Counter(src_kinds)),
                "seq_cosine": round(cosine(bigrams(ks), bigrams(src_kinds)), 3),
                "units": [len(src_kinds), len(ks)],
            },
            "hist": dict(Counter(ks)),
        })
        print(f"[{tag}] 375 溢出 {r375['over_n']} 裁切 {r375['clip_n']} 深度 {r375['depth']} · "
              f"排布相似 种类 {variants[-1]['layout_fit']['kind_cosine']} / "
              f"序列 {variants[-1]['layout_fit']['seq_cosine']} · "
              f"颜色协调 {'OK' if variants[-1]['color_fit']['ok'] else 'FAIL'}")

    src_html = render(src)
    base = measure(src_html, 375, "src", out)
    print(f"[src] 375 溢出 {base['over_n']} 裁切 {base['clip_n']} 深度 {base['depth']}")

    src_png = None
    if args.shoot:
        src_png = shot(src_html, 375, base["h"], "src", out)
        for v in variants:
            v["png"] = shot(v["html"], 375, v["rep375"]["h"], v["tag"], out)
            v["pixel"] = pixel_diff(src_png, v["png"])

    with open(os.path.join(out, "style_metrics.json"), "w", encoding="utf-8") as f:
        json.dump({"profile_summary": summarize(prof), "source": src_name, "base": base,
                   "variants": [{k: v for k, v in x.items() if k != "html"} for x in variants]},
                  f, ensure_ascii=False, indent=1)

    cards = []
    for v in variants:
        L, lf, cf, vs = v["layout"], v["layout_fit"], v["color_fit"], v["vs_source"]
        px = (v.get("pixel") or {}).get("diff_pct", "—")
        cards.append(f"""
<div class="card">
  <h2>{v['tag']} <span class="sub2">body {L['body']:g}px · 行高 {L['line_height']:g} ·
    段距 {L['gap']:g}px · 圆角 {L['radius']:g}px · 内边距 {L['pad']:g}px ·
    正文 {L['align_body']} · 卡片化 {L['card_mode']} · 分隔 {L['divider']} ·
    图片内缩 {L['img_inset']}%</span></h2>
  <div class="meta">排布相似度：组件 <b>{lf['kind_cosine']}</b> / 序列 <b>{lf['seq_cosine']}</b> ·
    参数区间 {lf['range_ok']}/4 · 相对原文：组件差异 {vs['kind_l1']}、序列相似 {vs['seq_cosine']}、
    像素差 {px}% · 安全：375 溢出 {v['rep375']['over_n']} 裁切 {v['rep375']['clip_n']} /
    677 溢出 {v['rep677']['over_n']}</div>
  <div class="meta">颜色（<b>不计入风格</b>）：主色 {L['color']['accent']} · 色相偏离原图
    {cf['hue_gap']}° · 浅底同族 {cf['surface_is_tint']} · 文字对比 {cf['text_contrast']} ·
    {'协调 ✔' if cf['ok'] else '不协调 ✘'}</div>
  <div class="pair">
    <div class="col"><p class="cap"><b>原文</b></p>
      <div class="frame"><img src="{os.path.basename(src_png) if src_png else ''}"></div></div>
    <div class="col"><p class="cap"><b>同内容 · 新排布</b></p>
      <div class="frame"><img src="{os.path.basename(v.get('png') or '')}"></div></div>
  </div>
</div>""")

    doc = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>风格层 · 同内容多排布</title><style>
body{{margin:0;padding:26px 30px 60px;font:14px/1.65 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;
     background:#f7f6f2;color:#1d1b16}}
h1{{font-size:21px;margin:0 0 4px}} .sub{{color:#6b665c;font-size:13px;margin-bottom:16px;max-width:900px}}
pre{{background:#fff;border:1px solid #e4e0d6;border-radius:10px;padding:12px 16px;font-size:12.5px;
     white-space:pre-wrap;line-height:1.7}}
.card{{background:#fff;border:1px solid #e4e0d6;border-radius:14px;padding:16px 18px;margin-top:22px}}
h2{{font-size:15px;margin:0 0 4px}} .sub2{{font-weight:400;color:#6b665c;font-size:12.5px}}
.meta{{color:#6b665c;font-size:12.5px;margin:2px 0 6px}}
.pair{{display:flex;gap:16px;align-items:flex-start;margin-top:8px}}
.cap{{font-size:12px;color:#6b665c;margin:0 0 6px}}
.frame{{width:378px;height:760px;border:1px solid #e4e0d6;border-radius:10px;overflow-y:auto;background:#fff}}
.frame img{{width:375px;display:block}}
</style></head><body>
<h1>风格层 · 同一篇内容的不同排布</h1>
<div class="sub">内容（文字/图片/顺序）不动。只改<b>排布</b>：字号、行高、段距、圆角、内边距、段落是否卡片化、
栏间分隔、图片通栏或内缩。所有取值都在语料观测区间内。<b>颜色不算风格</b>——只做协调性检查。</div>
<pre>{summarize(prof)}</pre>
{''.join(cards) if args.shoot else '<p>（未截图，加 --shoot）</p>'}
</body></html>"""
    rp = os.path.join(out, "style_report.html")
    with open(rp, "w", encoding="utf-8") as f:
        f.write(doc)
    print("report ->", rp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
