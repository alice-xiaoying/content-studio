# -*- coding: utf-8 -*-
"""底色：场合规则 + 多色晕染（第 95 批，services 侧的门面）
======================================================

规则本体在 `tools/bg_rules.py`（它只依赖标准库，numpy/PIL 都是函数内 import，
所以后端可以安全加载）。这里只做三件事：

  1. 从 plan 里读 AI 点名的 kind（`plan.bg.kind`），并**在正式场合摁回纯白**；
  2. 把结果写进渲染令牌：`bg`（铺底色）/ `_bg_css`（多层晕染）/ `pattern`（关掉纹理）；
  3. 回一份"为什么用这个底 + 体检结果"，让调用方看得见、日志里有据。

为什么底色不能交给 AI 直接写色值：它没有屏幕，也不知道读者在什么光线下看。
AI 能做的是"这是什么场合"，代码做的是"这个场合该是什么颜色、怎么晕开"。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))

_BR = None
_BM = None


def _load():
    global _BR
    if _BR is None:
        import bg_rules as _M
        _BR = _M
    return _BR


def _load_motif():
    global _BM
    if _BM is None:
        import bg_motif as _M
        _BM = _M
    return _BM


def _guarded(name: str, *a, **kw):
    """PIL 不在就跑不了海报图 —— 但底色不该因为配图失败而整篇发不出去。"""
    try:
        return True, getattr(_load_motif(), name)(*a, **kw)
    except Exception as e:                      # noqa: BLE001
        return False, {"error": str(e)}


def _from_plan(plan: dict) -> tuple:
    """plan.bg 可以是 "warm"、{"kind": "warm"}、
    {"kind":"warm","layout":"bottom"}、或 {"style":"tech"}。"""
    b = (plan or {}).get("bg")
    if isinstance(b, str):
        return b, "", ""
    if isinstance(b, dict):
        return (str(b.get("kind") or ""), str(b.get("layout") or ""),
                str(b.get("style") or ""))
    return "", "", ""


def apply(tokens: dict, plan: dict, seed: int = 0) -> dict:
    """写令牌 + 回报告。**失败不抛**：底色不行还能用白底把文章发出去。"""
    BR = _load()
    kind, layout, style = _from_plan(plan)
    ill = (plan or {}).get("illust") or {}
    sp = BR.spec(kind=kind, title=(plan or {}).get("title") or "",
                 domain=ill.get("domain") or "", seed=seed, layout=layout,
                 style=style)
    rep = BR.check(sp)
    tokens["bg"] = sp["base"]
    tokens["pattern"] = "none"
    has_cover = bool((plan or {}).get("illust", {}).get("picks"))
    tokens["_bg_css"] = BR.css(sp, fade_top=740 if has_cover else 0)
    tokens["_bg_kind"] = sp["kind"]
    tokens["_bg_style"] = sp.get("style") or ""
    hard = [i for i in rep["issues"] if not i.get("soft")]
    note = "底色：%s（%s｜%d 色%d 团）" % (
        sp["label"], sp["kind"], len(sp["colors"]), len(sp["blobs"]))
    if hard:
        note += "｜不合格：" + "、".join("%s %s" % (i["id"], i["note"]) for i in hard)
    elif rep["issues"]:
        note += "｜提示：" + "、".join(i["id"] for i in rep["issues"])

    # 局部块（97 批）：整页底是"这页纸什么颜色"，块是"这一块是海报"。
    # 两者并存：块压在纸上，四周仍回到纸色。
    pnote = _plate_tokens(tokens, plan, sp, seed)
    if pnote:
        note += "｜" + pnote
    return {"kind": sp["kind"], "style": sp.get("style") or "",
            "label": sp["label"], "spec": sp, "report": rep, "note": note}


def _plate_tokens(tokens: dict, plan: dict, sp: dict, seed: int) -> str:
    """写 `_plate`（压字的块）与 `_plate_poster`（海报带图），回一句说明。"""
    tokens["_plate"] = {}
    tokens["_plate_poster"] = ""
    if sp.get("_formal") or sp["kind"] == "white":
        return ""                       # M1：正式内容一块都不加
    b = (plan or {}).get("bg")
    plate_x = str(b.get("plate") or "") if isinstance(b, dict) else ""

    # 99 批：一篇只留一块 —— **封面用掉的那块也算**。
    # 两种"封面已经是海报"：暗色海报包的满幅深色封面；以及 `--cover poster`
    # 那种"图 + 压在图上的一条标题色带"。正文里再压一块，两块深色只隔半屏，
    # 眼睛收到的就是"两道杠"。用户原话：「一会出一个，一会出一个，
    # 这不知道还以为被狗啃了似的。」
    # 所以这不是"少放一块"，是这一篇的"头"已经被封面占住了，正文不要再抢。
    # 点名（plan.bg.plate）除外 —— 人明确要，就给他，只是那一块也仍然只有一块。
    if not (plate_x and plate_x != "none"):
        if tokens.get("_cover_band"):
            return "局部：封面已有标题色带，正文不再加块"
        if tokens.get("_pack") == "poster":
            return "局部：封面已是海报底，正文不再加块"

    ok, pt = _guarded("pick", sp.get("style") or "",
                      (plan or {}).get("title") or "", plate_x)
    if not ok or not pt.get("motif"):
        return ""
    motif, tone = pt["motif"], pt["tone"]

    # 图纹样（分子/电路/等高线）只能当图用：拿它去压字，等于把字放在一张
    # 不受控的底上。所以这一档不生成 `_plate`，只生成海报带。
    only_img = not (_load_motif().MOTIFS.get(motif) or {}).get("css", True)
    # 98 批：块要羽化回纸色 —— paper 取这页纸自己的底（暖调页面上铺纯白
    # 会变成一圈发光的晕），fade 默认深 34 / 浅 18。
    okc, c = _guarded("css", motif, style=sp.get("style") or "", tone=tone,
                      accent=pt.get("accent") or "", paper=sp.get("base") or "")
    if okc and not only_img:
        tokens["_plate"] = {"motif": motif, "tone": tone, "family": c["family"],
                            "decl": c["decl"], "ink": c["ink"], "base": c["base"],
                            "muted": c["muted"], "accent": c["accent"],
                            "fade": c.get("fade", 0), "paper": c.get("paper", "")}

    # 海报带：画不出来只能走图的三种。**图里不放字**，它只是一条"墙"。
    # 99 批：一块封顶 —— 章头已经有压字的块了，就不要再画一条带。
    # 以前 tech 是"点阵块 + 分子带"两条，读者一屏看到两处深色，就是"被狗啃"。
    post = motif if only_img else ""
    if post:
        path = _poster_file(post, tone, pt.get("accent") or "#4FB3E0",
                            seed, sp.get("style") or "")
        if path:
            tokens["_plate_poster"] = path

    what = "海报带 %s" % post if post else ""
    if tokens["_plate"]:
        what = ("%s＋" % what if what else "") + "底纹块 %s" % motif

    # 量一遍：局部块有自己的判据（深底反白、块数、占比），和整页底色不是一回事。
    # 一块：压字块高 ~190（+羽化让开的留白），海报带是 360 的通栏图。
    nb = 1
    h_total = (360 if post else 190) + 2 * max(0, int((tokens["_plate"] or {}).get("fade") or 0) - 14)
    okk, rep = _guarded("check", {**tokens["_plate"], "_formal": sp.get("_formal")},
                        blocks=nb, height=h_total // nb,
                        chars=0, styles_used=[m for m in (motif, post) if m])
    if okk and not rep["ok"]:
        what += "｜不合格：" + "、".join(
            "%s %s" % (i["id"], i["note"]) for i in rep["issues"] if i.get("hard"))
    elif okk:
        tokens["_plate_check"] = rep
    return ("局部：%s（%s）" % (what, "深底反白" if tone == "dark" else "浅底")) if what else ""


def _poster_file(motif: str, tone: str, accent: str, seed: int, style: str):
    """画一条海报带，返回**站内绝对路径** `/uploads/plates/xxx.png`。

    以前落在 `data/illust/templates/_poster/` 并返回相对路径：
    本地双击打开 HTML 时能看见，但经 API 返回给前端预览、或粘进微信编辑器后，
    `_poster/xxx.png` 是相对**页面**解析的，一律 404 —— 正文里一张裂图，
    而 `is_placeholder()` 又认为"带斜杠=真图"，占位框也不会兜。
    图片 URL 在这个项目里只有一种约定：`/uploads/...`（pic()、web_images、
    comfyui_client 都是），海报带没有理由例外。
    """
    try:
        from PIL import Image  # noqa: F401
    except Exception:
        return ""
    from config import UPLOAD_DIR
    d = os.path.join(str(UPLOAD_DIR), "plates")
    try:
        os.makedirs(d, exist_ok=True)
        ver = getattr(_load_motif(), "POSTER_VER", 0)
        name = "plate-%s-%s-v%d-%d.png" % (style or "x", motif, ver, int(seed) % 9999)
        p = os.path.join(d, name)
        if not os.path.exists(p):
            _load_motif().save_poster(
                p, motif, w=1240, h=360, seed=int(seed) % 9999,
                accent=accent, tone=tone,
                base="#0A1D31" if tone == "dark" else "#F5F0E4",
                base2="#123C5E" if tone == "dark" else "#FFFFFF")
        return "/uploads/plates/" + name
    except Exception:
        return ""


def check(kind: str = "", title: str = "", domain: str = "", seed: int = 0,
          style: str = "", plate: str = "") -> dict:
    """给工具用：查一种底色合不合格，并把 CSS 一起回（可直接贴）。"""
    BR = _load()
    sp = BR.spec(kind=kind, title=title, domain=domain, seed=seed, style=style)
    rep = BR.check(sp)
    out = {"ok": rep["ok"], "kind": sp["kind"], "style": sp.get("style") or "",
           "label": sp["label"], "colors": sp["colors"], "base": sp["base"],
           "metrics": rep["metrics"], "signature": BR.signature(sp),
           "issues": rep["issues"], "advice": rep["advice"], "css": BR.css(sp)}

    # 局部块（97 批）：和整页底不是一回事，单独量、单独回。
    if sp.get("_formal") or sp["kind"] == "white":
        out["plate"] = {"motif": "", "why": "正式内容不加局部块"}
        return out
    okp, pt = _guarded("pick", sp.get("style") or "", title, plate)
    if not okp or not pt.get("motif"):
        out["plate"] = {"motif": "", "why": (pt or {}).get("why", "")}
        return out
    motif = pt["motif"]
    only_img = not (_load_motif().MOTIFS.get(motif) or {}).get("css", True)
    okc, c = _guarded("css", motif, style=sp.get("style") or "",
                      tone=pt.get("tone") or "light", paper=sp.get("base") or "")
    info = {"motif": motif, "label": _load_motif().MOTIFS[motif]["label"],
            "tone": pt.get("tone") or "light", "only_image": only_img,
            "use": _load_motif().MOTIFS[motif]["use"]}
    if okc:
        info["css"] = c["decl"]
        info["ink"] = c["ink"]
        info["fade"] = c.get("fade")
        info["paper"] = c.get("paper")
        if not only_img:
            okk, prec = _guarded("check", {**c, "_formal": sp.get("_formal")},
                                 blocks=1, height=190, chars=0,
                                 styles_used=[motif])
            if okk:
                info["ok"] = prec["ok"]
                info["issues"] = prec["issues"]
                info["contrast"] = prec["contrast"]
    out["plate"] = info
    return out


def styles() -> dict:
    """给前端/提示词用：五种风格的枚举 + 一句话说明。"""
    BR = _load()
    return {k: {"label": v["label"], "use": v["use"], "see": v["see"],
                "base": v["base"], "colors": v["colors"]}
            for k, v in BR.STYLES.items()}


def sheet(path: str = "", w: int = 300, h: int = 210, which: str = "kinds") -> str:
    BR = _load()
    path = path or os.path.join(ROOT, "_bg_sheet.png" if which == "kinds"
                                else "_bg_styles.png")
    BR.sheet(path, w, h, which)
    return path
