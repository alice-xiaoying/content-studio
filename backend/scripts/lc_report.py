# -*- coding: utf-8 -*-
"""版式编译器 · 验收报告（v2，真实截图三栏对照）

前置：先跑 lc_verify_all.py 生成 metrics.json 与 png
用法：
    python scripts/lc_report.py ../.threeway/lc-verify
产出 report.html
"""

from __future__ import annotations

import json
import os
import sys


def esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


CSS = """
:root{--bd:#e4e0d6;--ink:#1d1b16;--muted:#6b665c;--gold:#a8791f;--ok:#1f7a4d;--bad:#b42318}
*{box-sizing:border-box}
body{margin:0;padding:26px 30px 70px;font:14px/1.65 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;
     color:var(--ink);background:#f7f6f2}
h1{font-size:21px;font-weight:600;margin:0 0 6px;letter-spacing:.2px}
.sub{color:var(--muted);font-size:13px;margin-bottom:20px}
h2{font-size:15px;font-weight:600;margin:0 0 3px}
.kpis{display:flex;gap:14px;flex-wrap:wrap;margin:0 0 22px}
.kpi{background:#fff;border:1px solid var(--bd);border-radius:12px;padding:12px 16px;min-width:150px}
.kpi b{display:block;font-size:24px;font-weight:600;font-variant-numeric:tabular-nums;line-height:1.25}
.kpi span{color:var(--muted);font-size:12px}
table{border-collapse:collapse;width:100%;background:#fff;border:1px solid var(--bd);border-radius:10px;overflow:hidden}
th,td{padding:9px 11px;text-align:left;border-bottom:1px solid var(--bd);font-size:13px;white-space:nowrap}
th{background:#f1efe8;font-weight:600;color:#4a463c}
td.n{font-variant-numeric:tabular-nums}
tr:last-child td{border-bottom:0}
.ok{color:var(--ok)}.bad{color:var(--bad)}
.badge{display:inline-block;padding:1px 8px;border-radius:99px;font-size:12px;background:#e8f5ec;color:var(--ok)}
.card{background:#fff;border:1px solid var(--bd);border-radius:14px;padding:16px 18px 18px;margin-top:26px}
.meta{color:var(--muted);font-size:12.5px;margin:2px 0 12px}
.tok{font-family:ui-monospace,Consolas,monospace;font-size:12px;color:#4a463c;background:#f6f4ec;
     border-radius:8px;padding:7px 10px;margin:0 0 14px;display:inline-block}
.pair{display:flex;gap:16px;align-items:flex-start;overflow-x:auto;padding-bottom:6px}
.col{flex:0 0 auto}
.cap{font-size:12px;color:var(--muted);margin:0 0 6px;height:16px}
.cap b{color:var(--ink);font-weight:600}
.frame{width:376px;height:720px;border:1px solid var(--bd);border-radius:10px;background:#fff;
       overflow-y:auto;overflow-x:hidden}
.frame img{width:375px;display:block}
.note{background:#fffdf4;border:1px solid #eadcae;border-radius:10px;padding:12px 16px;margin:22px 0 0;font-size:13px}
.note b{color:var(--gold)}
"""


def build(d: str):
    with open(os.path.join(d, "metrics.json"), encoding="utf-8") as f:
        rows = json.load(f)

    total_nodes = sum(r["nodes"] for r in rows)
    worst_px = max(r["pixel"]["px_diff_pct"] for r in rows)
    worst_dy = max(r["geo"].get("max_dy", 0) for r in rows)
    all_ok = all(r["structure_equal"] and r["geo"].get("max_dy", 9) <= 1 for r in rows)

    kpis = f"""
<div class="kpis">
  <div class="kpi"><b class="{'ok' if all_ok else 'bad'}">{'100%' if all_ok else '—'}</b><span>结构等价（{len(rows)}/{len(rows)} 篇 DOM 逐节点一致）</span></div>
  <div class="kpi"><b class="{'ok' if worst_dy <= 1 else 'bad'}">{worst_dy:g}px</b><span>最大位置偏差（375px 容器逐元素量）</span></div>
  <div class="kpi"><b class="{'ok' if worst_px <= 1 else 'bad'}">{worst_px:g}%</b><span>最差像素差（全页截图逐像素）</span></div>
  <div class="kpi"><b>{total_nodes}</b><span>保留节点总数</span></div>
</div>"""

    trs = []
    for r in rows:
        g, p = r["geo"], r["pixel"]
        s_cls = "ok" if r["structure_equal"] else "bad"
        d_cls = "ok" if g.get("max_dy", 9) <= 1 else "bad"
        p_cls = "ok" if p["px_diff_pct"] <= 1 else "bad"
        trs.append(
            f"<tr><td>{esc(r['name'])}</td><td>{esc(r['title'])[:26]}</td>"
            f"<td class=n>{r['nodes']}</td><td class=n>{r['slots']}</td>"
            f"<td class='n {s_cls}'>{'一致' if r['structure_equal'] else str(r['structure_diffs']) + ' 处差异'}</td>"
            f"<td class='n {d_cls}'>{g.get('max_dy', '—')} px</td>"
            f"<td class=n>{g.get('h_orig')} / {g.get('h_rend')}</td>"
            f"<td class='n {p_cls}'>{p['px_diff_pct']}%</td>"
            f"<td class=n>{r['coverage']:.0%}</td>"
            f"<td class='n {'ok' if r['recolor_structure_diffs'] == 0 else 'bad'}'>"
            f"{'0 处' if r['recolor_structure_diffs'] == 0 else r['recolor_structure_diffs']}</td></tr>"
        )

    cards = []
    for r in rows:
        t = r["tokens"]
        tok = (f"text {t['color'].get('text')} · accent {t['color'].get('accent')} · "
               f"surface {t['color'].get('surface')} · body {t['type']['body']:g}px · "
               f"heading {t['type']['heading']:g}px")
        n = r["name"]
        cards.append(f"""
<div class="card">
  <h2>{esc(r['title'])[:40]}</h2>
  <div class="meta">{esc(n)} · 节点 {r['nodes']} · 文本槽位 {r['slots']} · 令牌覆盖 {r['coverage']:.0%}
     · 几何偏差 {r['geo'].get('max_dy')}px · 像素差 {r['pixel']['px_diff_pct']}%</div>
  <div class="tok">{esc(tok)}</div>
  <div class="pair">
    <div class="col"><p class="cap"><b>① 原文</b>（微信排版原样，懒加载图已补 src）</p>
      <div class="frame"><img src="{n}.orig.png" loading="lazy"></div></div>
    <div class="col"><p class="cap"><b>② 编译 → 渲染</b>（结构 {r['structure_diffs']} 处差异）</p>
      <div class="frame"><img src="{n}.rend.png" loading="lazy"></div></div>
    <div class="col"><p class="cap"><b>③ 只改 accent</b>（结构 {r['recolor_structure_diffs']} 处差异）</p>
      <div class="frame"><img src="{n}.recol.png" loading="lazy"></div></div>
  </div>
</div>""")

    doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>版式编译器 v2 · 验收报告</title><style>{CSS}</style></head>
<body>
<h1>版式编译器 v2 · 验收报告</h1>
<div class="sub">6 篇真实推文（材料学院新生辩论赛）· 验收口径：结构等价 / 几何逐元素 / 全页像素 ·
三栏可各自滚动，纵向对比同一位置</div>
{kpis}
<table>
<tr><th>样本</th><th>标题</th><th>节点</th><th>槽位</th><th>结构</th><th>最大位移</th>
<th>页高 原/渲</th><th>像素差</th><th>令牌覆盖</th><th>换色结构改动</th></tr>
{''.join(trs)}
</table>
<div class="note">
<b>为什么这次可信</b>：v1 只比"文本序列 / 颜色 / 字号"，三项都是 1.00，但版式是崩的
（375px 容器里出现 1500px 宽的区块、209 个元素溢出）。原因是那套指标看不见父子关系。
v2 改成三层验收：<b>结构</b>（DOM 逐节点签名）、<b>几何</b>（真浏览器逐元素 boundingRect）、
<b>像素</b>（全页截图逐像素）。三项同时过，才说明"看起来一模一样"。
</div>
{''.join(cards)}
</body></html>"""
    path = os.path.join(d, "report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)
    print("report ->", path, f"({len(doc) // 1024} KB)")
    return path


def main():
    d = sys.argv[1] if len(sys.argv) > 1 else "."
    build(d)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
