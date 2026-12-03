# -*- coding: utf-8 -*-
"""风格维度（facets）验收：勾什么学什么，没勾的保持原样

演示 4 种勾选组合，同一篇内容：
    ① 只学配色        ② 只学排布节奏        ③ 学骨架+排布        ④ 全学（配色+字体+排布+骨架）

每个组合过三类尺子：
    安全：375 / 677 宽下无溢出、无文字裁切、无未解析占位符
    贴合：只对**勾选的维度**量相似度；没勾的维度标注"沿用原文"
    差异：和原文比，证明不是模板替换

用法（backend 目录）：
    python scripts/lc_facets.py ../.threeway/wx-samples --out ../.threeway/lc-facets --shoot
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
from services.layout_compiler.facets import (ALL_FACETS, FACETS, audit,  # noqa: E402
                                             build_profiles, make_layout)
from services.layout_compiler.style import (color_coherence, compose, flow_units,  # noqa: E402
                                            summarize)

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]
EDGE = next((p for p in EDGE_CANDIDATES if os.path.exists(p)), None)
PROFILE_DIR = os.path.join(os.environ.get("TEMP", "/tmp"), "lcfacets")

SHELL = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<style>
  html,body{margin:0;padding:0;background:#fff}
  #wrap{width:__W__px;margin:0;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
        font-size:17px;line-height:1.6;color:#333;word-wrap:break-word}
  #wrap img{max-width:100%}
</style></head><body><div id="wrap">__BODY__</div>
<pre id="__rep" style="display:none"></pre>
<script>
(function(){
  var wrap=document.getElementById('wrap'), vw=__W__;
  function inScroller(el){var p=el.parentElement;
    while(p&&p!==document.body){var cs=getComputedStyle(p);
      if(/(auto|scroll|hidden)/.test(cs.overflowX)){var r=p.getBoundingClientRect();
        if(r.right<=vw+1.5)return true;}p=p.parentElement;}return false;}
  var els=wrap.getElementsByTagName('*'),over=[],clip=[],depth=0;
  for(var i=0;i<els.length;i++){var el=els[i],r=el.getBoundingClientRect();
    var d=0,p=el;while(p&&p!==wrap){d++;p=p.parentElement;}if(d>depth)depth=d;
    if(r.width<0.5&&r.height<0.5)continue;
    if(r.right>vw+1.5&&!inScroller(el))over.push({t:el.tagName,r:Math.round(r.right),
      w:Math.round(r.width),tx:(el.textContent||'').slice(0,20)});
    var c2=getComputedStyle(el);
    if(el.scrollHeight>el.clientHeight+3&&c2.overflowY==='hidden'&&el.clientHeight>0)
      clip.push({t:el.tagName,sh:el.scrollHeight,ch:el.clientHeight});}
  document.getElementById('__rep').textContent='REP:'+JSON.stringify({w:vw,
    h:document.documentElement.scrollHeight,scroll_w:document.documentElement.scrollWidth,
    depth:depth,over_n:over.length,over:over.slice(0,4),clip_n:clip.length,clip:clip.slice(0,4)});
})();
</script></body></html>
"""


def measure(body: str, w: int, tag: str, out: str) -> dict:
    p = os.path.join(out, f"{tag}.{w}.html")
    open(p, "w", encoding="utf-8").write(
        SHELL.replace("__W__", str(w)).replace("__BODY__", body))
    r = subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-sandbox",
                        "--user-data-dir=" + PROFILE_DIR, f"--window-size={w},900",
                        "--virtual-time-budget=5000", "--dump-dom",
                        "file:///" + p.replace("\\", "/")], capture_output=True, timeout=120)
    t = r.stdout.decode("utf-8", "ignore")
    i = t.find("REP:{")
    if i < 0:
        raise RuntimeError("no REP for " + tag)
    obj, _ = json.JSONDecoder().raw_decode(t[i + 4:])
    return obj


def shot(body: str, w: int, h: int, tag: str, out: str) -> str:
    p = os.path.join(out, f"{tag}.{w}.html")
    png = os.path.join(out, f"{tag}.{w}.png")
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-sandbox",
                    "--hide-scrollbars", "--user-data-dir=" + PROFILE_DIR,
                    f"--window-size={w},{min(h + 1, 20000)}", "--screenshot=" + png,
                    "file:///" + p.replace("\\", "/")], capture_output=True, timeout=200)
    return png


def pixel_diff(a_path: str, b_path: str) -> float:
    a = np.array(Image.open(a_path).convert("RGB")).astype(int)
    b = np.array(Image.open(b_path).convert("RGB")).astype(int)
    h, w = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
    d = np.abs(a[:h, :w] - b[:h, :w]).sum(axis=2)
    return round(float((d > 10).mean() * 100), 2)


def kinds_of(sk):
    return [u["feat"]["kind"] for u in flow_units(sk["tree"], sk.get("tokens") or {})]


def bigrams(seq):
    return Counter(zip(seq, seq[1:]))


def cosine(a: Counter, b: Counter) -> float:
    keys = set(a) | set(b)
    va = np.array([a.get(k, 0) for k in keys], float)
    vb = np.array([b.get(k, 0) for k in keys], float)
    na, nb = np.linalg.norm(va), np.linalg.norm(vb)
    return float(va.dot(vb) / (na * nb)) if na and nb else 0.0


def l1(a: Counter, b: Counter) -> float:
    keys = set(a) | set(b)
    sa, sb = sum(a.values()) or 1, sum(b.values()) or 1
    return round(sum(abs(a.get(k, 0) / sa - b.get(k, 0) / sb) for k in keys) / 2, 3)


def in_range(v, rng) -> bool:
    if not rng or rng.get("min") is None:
        return True
    return rng["min"] - 0.01 <= v <= rng["max"] + 0.01


def html_title(text: str) -> str:
    for pat in (r"var msg_title\s*=\s*[\"']([^\"']+)", r"<title>([^<]*)</title>"):
        m = re.search(pat, text)
        if m:
            return m.group(1).strip()
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("corpus")
    ap.add_argument("--out", default="")
    ap.add_argument("--content", default="")
    ap.add_argument("--shoot", action="store_true")
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.corpus, "*.html")))
    files = [f for f in files if not re.search(r"\.(orig|rend|recol|rendered|recolored)\.html$", f)]
    items = []
    for p in files:
        raw = open(p, "rb").read().decode("utf-8", "ignore")
        items.append((os.path.splitext(os.path.basename(p))[0],
                      compile_article(raw, title=html_title(raw))))

    prof = build_profiles(items)
    base = prof["base"]
    out = os.path.abspath(args.out or os.path.join(args.corpus, "..", "lc-facets"))
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "facets_profile.json"), "w", encoding="utf-8") as f:
        json.dump(prof, f, ensure_ascii=False, indent=1)

    src_name = args.content or items[0][0]
    src = dict(items)[src_name]
    src_kinds = kinds_of(src)
    corpus_kind, corpus_bg = Counter(), Counter()
    for _n, sk in items:
        ks = kinds_of(sk)
        corpus_kind.update(ks)
        corpus_bg.update(bigrams(ks))

    combos = [
        ("只学配色", {"color"}, None),
        ("只学排布", {"layout"}, None),
        ("学骨架+排布", {"skeleton", "layout"}, None),
        ("全学", {"color", "typography", "layout", "skeleton"}, None),
        # 反例：强行跨色相（蓝底配橙字），验证"协调护栏"真的会拦
        ("反例·跨色相", {"color", "layout", "skeleton"}, "#ff8124"),
    ]

    anchor = (prof["facets"]["color"]["palettes"].get(src_name) or {}).get("accent") or "#2487ba"
    rows = []
    for idx, (label, learn, force) in enumerate(combos):
        L = make_layout(prof, src, learn, seed=idx + 1, force_accent=force)
        co = color_coherence(L["color"], anchor)
        sk = compose(src, base, L)
        html = render(sk)
        tag = f"f{idx + 1}"
        r375 = measure(html, 375, tag, out)
        r677 = measure(html, 677, tag, out)
        a = audit(html)
        ks = kinds_of(sk)

        palette = {str(L["color"][k]).lower() for k in ("accent", "surface", "text") if L["color"].get(k)}
        palette |= {"#ffffff", "#000000"}
        tr = sum(a["text_colors"].values()) or 1
        in_pal = sum(n for c, n in a["text_colors"].items() if c in palette)
        # 字号只看"正文字号带"（≥12px）：8px/11px 是横幅里的装饰字，不该算进字体维度
        body_sizes = {float(k): v for k, v in a["text_sizes"].items() if float(k) >= 12}
        ts = sum(body_sizes.values()) or 1
        size_ok = sum(n for s, n in body_sizes.items()
                      if abs(s - L["body"]) < 0.6 or in_range(s, base["ranges"]["font_size"]))
        radii = [v for v in a["radii"] if v > 0]
        pads = [v for v in a["pads"] if v > 0]
        gaps = [v for v in a["gaps"] if v > 0]
        fit = {
            "color": {
                "palette_coverage": round(in_pal / tr, 3),
                "distinct_text_colors": len(a["text_colors"]),
                "accent": L["color"]["accent"],
                "hue_gap": co["hue_gap"],
                "coherent": co["ok"],
                "contrast": co["text_contrast"],
            },
            "typography": {
                "size_coverage": round(size_ok / ts, 3),
                "body": L["body"],
            },
            "layout": {
                "radius_in": round(sum(in_range(v, base["ranges"]["radius"]) for v in radii) / max(1, len(radii)), 3),
                "pad_in": round(sum(in_range(v, base["ranges"]["padding"]) for v in pads) / max(1, len(pads)), 3),
                "gap_in": round(sum(in_range(v, base["ranges"]["gap"]) for v in gaps) / max(1, len(gaps)), 3),
            },
            "skeleton": {
                "kind_cos": round(cosine(Counter(ks), corpus_kind), 3),
                "seq_cos": round(cosine(bigrams(ks), corpus_bg), 3),
                "cards": sk["layout_plan"].get("cards_created", 0),
                "divider": L["divider"],
            },
        }
        rows.append({
            "idx": idx, "label": label, "learn": sorted(learn),
            "skipped": L["skipped"], "layout": {k: v for k, v in L.items() if k != "color"},
            "color": L["color"], "fit": fit, "html": html,
            "safety": {"r375": r375, "r677": r677, "unresolved": a["unresolved"],
                       "low_contrast": a["low_contrast_n"]},
            "vs_src": {
                "kind_l1": l1(Counter(ks), Counter(src_kinds)),
                "seq_cos": round(cosine(bigrams(ks), bigrams(src_kinds)), 3),
                "units": [len(src_kinds), len(ks)],
            },
        })
        print(f"[f{idx+1} {label}] 溢出 {r375['over_n']}/{r677['over_n']} 裁切 {r375['clip_n']} "
              f"占位符 {a['unresolved']} 低对比 {a['low_contrast_n']} | 配色 {fit['color']['palette_coverage']} "
              f"字号 {fit['typography']['size_coverage']} 骨架 {fit['skeleton']['kind_cos']}"
              f"/{fit['skeleton']['seq_cos']} | L1 {rows[-1]['vs_src']['kind_l1']}")
        print(f"      颜色协调: 色相偏 {co['hue_gap']}° 对比 {co['text_contrast']} "
              f"{'OK' if co['ok'] else 'FAIL(冷暖对冲)'}")
        print(f"      参数: accent {L['color']['accent']} body {L['body']:g} gap {L['gap']:g} "
              f"pad {L['pad']:g} radius {L['radius']:g} 卡片 {L['card_mode']} 分隔 {L['divider']} "
              f"卡片数 {fit['skeleton']['cards']}")

    src_html = render(src)
    base_audit = audit(src_html)
    base_low = base_audit["low_contrast_n"]
    base_rep = measure(src_html, 375, "src", out)
    print(f"[src] 溢出 {base_rep['over_n']} 裁切 {base_rep['clip_n']} 深度 {base_rep['depth']}")

    if args.shoot:
        src_png = shot(src_html, 375, base_rep["h"], "src", out)
        for r in rows:
            r["png"] = shot(r["html"], 375, r["safety"]["r375"]["h"], f"f{r['idx']+1}", out)
            r["pixel"] = pixel_diff(src_png, r["png"])

    with open(os.path.join(out, "facets_metrics.json"), "w", encoding="utf-8") as f:
        json.dump({"source": src_name,
                   "rows": [{k: v for k, v in r.items() if k not in ("html", "png")} for r in rows]},
                  f, ensure_ascii=False, indent=1)

    # ---------------- 报告 ----------------
    reg = "".join(
        f"<tr><td><b>{k}</b></td><td>{v['label']}</td><td>{v['desc']}</td>"
        f"<td class='{'ok' if v['ready'] else 'no'}'>{'可学' if v['ready'] else '暂不支持'}</td></tr>"
        for k, v in FACETS.items())

    cards = []
    for r in rows:
        L, fit, s, vs = r["layout"], r["fit"], r["safety"], r["vs_src"]
        learned = "、".join(FACETS[k]["label"] for k in r["learn"])
        skipped = "、".join(FACETS[k]["label"] for k in r["skipped"]) or "—"
        facet_bits = []
        if "color" in r["learn"]:
            okc = fit["color"]["coherent"]
            facet_bits.append(
                f"配色：主色 {fit['color']['accent']}（色相偏离素材 {fit['color']['hue_gap']}°）、"
                f"文本用色覆盖 {fit['color']['palette_coverage']:.0%}、"
                f"文字对比 {fit['color']['contrast']}、协调 "
                f"<b style='color:{'#1f7a4d' if okc else '#b42318'}'>"
                f"{'通过' if okc else '不通过（冷暖对冲）'}</b>")
        if "typography" in r["learn"]:
            facet_bits.append(f"字体：字号覆盖 {fit['typography']['size_coverage']:.0%}"
                              f"（正文 {fit['typography']['body']:g}px）")
        if "layout" in r["learn"]:
            facet_bits.append(f"排布：圆角 {fit['layout']['radius_in']:.0%} / 内边距 "
                              f"{fit['layout']['pad_in']:.0%} / 段距 {fit['layout']['gap_in']:.0%} 落在语料区间")
        if "skeleton" in r["learn"]:
            facet_bits.append(f"骨架：组件分布 {fit['skeleton']['kind_cos']:.2f}、"
                              f"组合序列 {fit['skeleton']['seq_cos']:.2f}、"
                              f"新生成卡片 {fit['skeleton']['cards']} 个")
        cards.append(f"""
<div class="card">
  <h2>{r['label']} <span class="sub2">学：{learned} ｜ 不学（沿用原文）：{skipped}</span></h2>
  <div class="meta">安全：375 溢出 {s['r375']['over_n']} / 裁切 {s['r375']['clip_n']} ｜
     677 溢出 {s['r677']['over_n']} ｜ 未解析占位符 {s['unresolved']} ｜
     低对比节点 {s['low_contrast']}（原文基线 {base_low}）｜ 深度 {s['r375']['depth']}</div>
  <div class="meta">与原文差异：组件分布 L1 {vs['kind_l1']}、序列相似 {vs['seq_cos']}、
     单元数 {vs['units'][0]}→{vs['units'][1]}、像素差 {(r.get('pixel') if r.get('pixel') is not None else '—')}%</div>
  <div class="meta">{'<br>'.join(facet_bits)}</div>
  <div class="pair">
    <div class="col"><p class="cap"><b>原文</b></p>
      <div class="frame"><img src="{os.path.basename(src_png) if args.shoot else ''}"></div></div>
    <div class="col"><p class="cap"><b>{r['label']}</b></p>
      <div class="frame"><img src="{os.path.basename(r.get('png') or '')}"></div></div>
  </div>
</div>""")

    doc = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>风格维度 · 勾什么学什么</title><style>
body{{margin:0;padding:26px 30px 60px;font:14px/1.65 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;
     background:#f7f6f2;color:#1d1b16}}
h1{{font-size:21px;margin:0 0 4px}}
.sub{{color:#6b665c;font-size:13px;margin-bottom:16px;max-width:920px}}
table{{border-collapse:collapse;width:100%;background:#fff;border:1px solid #e4e0d6;border-radius:10px;overflow:hidden}}
th,td{{padding:8px 12px;text-align:left;border-bottom:1px solid #e4e0d6;font-size:13px;vertical-align:top}}
th{{background:#f1efe8;font-weight:600}} tr:last-child td{{border-bottom:0}}
td.ok{{color:#1f7a4d;font-weight:600}} td.no{{color:#b45309;font-weight:600}}
pre{{background:#fff;border:1px solid #e4e0d6;border-radius:10px;padding:12px 16px;font-size:12.5px;
     white-space:pre-wrap;line-height:1.7}}
.card{{background:#fff;border:1px solid #e4e0d6;border-radius:14px;padding:16px 18px;margin-top:22px}}
h2{{font-size:15px;margin:0 0 4px}} .sub2{{font-weight:400;color:#6b665c;font-size:12.5px}}
.meta{{color:#6b665c;font-size:12.5px;margin:2px 0 4px}}
.pair{{display:flex;gap:16px;align-items:flex-start;margin-top:8px}}
.cap{{font-size:12px;color:#6b665c;margin:0 0 6px}}
.frame{{width:378px;height:760px;border:1px solid #e4e0d6;border-radius:10px;overflow-y:auto;background:#fff}}
.frame img{{width:375px;display:block}}
</style></head><body>
<h1>风格维度 · 勾什么学什么</h1>
<div class="sub">学习库不再是"一个风格"，而是一组可勾选的维度。没勾的维度**沿用原文参数**，
勾了的从语料分布里采样——所以既能"只换配色不动排布"，也能"只学骨架不管颜色"。</div>
<table><tr><th>维度</th><th>名称</th><th>学什么</th><th>状态</th></tr>{reg}</table>
<pre>{summarize(base)}</pre>
{''.join(cards) if args.shoot else '<p>（未截图，加 --shoot）</p>'}
</body></html>"""
    rp = os.path.join(out, "facets_report.html")
    open(rp, "w", encoding="utf-8").write(doc)
    print("report ->", rp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
