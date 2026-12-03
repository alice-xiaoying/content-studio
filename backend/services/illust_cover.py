# -*- coding: utf-8 -*-
"""封面 / 排版规则的服务层（第 92 批）—— 把 tools/ 里的画法与规则接进 Agent。

为什么要包一层
--------------
`tools/compose.py`、`tools/layout_rules.py` 是**开发期的命令行脚本**，
它们 import `services.illust_lib`，所以必须在 backend 已入 sys.path 时运行。
Agent 的运行环境反过来：backend 先加载，tools 还没被看见。
这里把 tools 加进 sys.path 再调用，两边都不改各自的依赖方向。

对外两个能力：
  cover(title, picks, ...)   AI 点名素材 → 一张封面 PNG（存 uploads，返回 URL + 规则报告）
  review(html)               正文 HTML → 排版规则报告（行长/行高/字阶/段距/对齐/颜色）
"""
from __future__ import annotations

import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

OUT_DIR = os.path.join(ROOT, "data", "uploads", "agent")


def _load():
    import compose as CP          # noqa: E402
    import layout_rules as LR     # noqa: E402
    return CP, LR


def cover(title: str, picks=(), gesture: str = "", domain: str = "",
          cat: str = "", sub: str = "", meta: str = "", folio: str = "",
          theme_dark: bool = False, seed: int = 0) -> dict:
    """生成一张封面。picks 是 AI 从目录里点名的素材名（可以是中文注）。

    返回 {ok, url, path, rules, info}。
    `rules.ok=False` 时**不要覆盖**，把 issues 读一遍再决定：
    它们就是"排版教程里的规则"在你这张图上的体检结果。
    """
    from services import illust_lib as L
    CP, LR = _load()
    prof = L.profile(title, want=domain)
    c = cat or prof["cat"]
    main = prof.get("wash") or "橙"
    paper = "#FBF7EE"
    ink = prof["ink"]
    if theme_dark:
        paper, ink = "#1D1D1B", "#EDE6D8"
    img, info = CP.compose(
        [], picks=list(picks or []), cat=c, gesture=gesture,
        w=900, h=1080, ink=ink, paper=paper,
        keys=(main, CP.CV.pair_key(main)), color=prof["ink"],
        title=title, sub=sub, meta=meta, folio=folio,
        serif=(prof["domain"] != "life"), seed=seed or 7)
    if img is None:
        return {"ok": False, "error": (info or {}).get("error", "画不出来"),
                "info": info}
    os.makedirs(OUT_DIR, exist_ok=True)
    name = "cover-" + hashlib.md5(
        (title + "|" + ",".join(picks or []) + "|" + gesture
         + "|" + str(seed)).encode("utf-8")).hexdigest()[:10] + ".png"
    path = os.path.join(OUT_DIR, name)
    img.save(path, optimize=True)
    rules = LR.check_cover(info)
    return {"ok": True, "url": "/uploads/agent/" + name,
            "path": os.path.relpath(path, ROOT).replace("\\", "/"),
            "profile": {"domain": prof["domain"], "cat": c,
                        "ink": prof["ink"], "label": prof["label"]},
            "rules": rules, "info": {k: v for k, v in info.items()
                                     if k not in ("boxes",)}}


def review(html: str, board: int = 640) -> dict:
    """正文排版规则体检（确定性，不花钱）。"""
    _CP, LR = _load()
    return LR.review(html or "", board=int(board or 640))


def fix(html: str, board: int = 640) -> dict:
    """按规则改稿（确定性）。返回 {html, changes, before, after}。"""
    _CP, LR = _load()
    return LR.fix(html or "", board=int(board or 640))


# ── 把封面塞回渲染好的 HTML ──────────────────────────────────────
def _span(html: str, start: int):
    depth, pos = 0, start
    while pos < len(html):
        o = html.find("<section", pos)
        c = html.find("</section>", pos)
        if c < 0:
            return None
        if 0 <= o < c:
            depth += 1
            pos = o + len("<section")
        else:
            depth -= 1
            pos = c + len("</section>")
            if depth == 0:
                return (start, pos)
    return None


def cover_span(html: str):
    """封面 = 顶层第一个 section 里的**第二个** section（与 decorate 同口径）。"""
    o = html.find("<section")
    if o < 0:
        return None
    outer = _span(html, o)
    if not outer:
        return None
    inner = html.find("<section", outer[0] + len("<section"))
    if inner < 0 or inner >= outer[1]:
        return None
    return _span(html, inner)


def inject(html: str, title: str, picks=(), gesture: str = "", **kw) -> tuple:
    """生成封面并替换 HTML 的封面区。返回 (html, 报告)。

    只在**已经渲染好的 html** 上动手，不碰结构、不碰正文 ——
    封面是一张图，塞错位置最多是难看，不会把整篇搞崩。
    """
    r = cover(title, picks=picks, gesture=gesture, **kw)
    if not r.get("ok"):
        return html, {"ok": False, "error": r.get("error"), "rules": r.get("rules")}
    sp = cover_span(html or "")
    if not sp:
        return html, {**r, "ok": False, "error": "HTML 里找不到封面 section"}
    seg = ('<section style="margin:0;padding:0;line-height:0;font-size:0;">'
           f'<img src="{r["url"]}" style="width:100%;display:block;margin:0;" />'
           "</section>")
    return html[:sp[0]] + seg + html[sp[1]:], r
