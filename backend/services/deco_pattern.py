# -*- coding: utf-8 -*-
"""
纯 CSS 花纹引擎（第 67 批）
============================

用户的原话：
  「它的底色呀，那些个花纹啊之类的，这些花纹咱们素材库里可能也没有，
    然后有可能需要 AI 自己去做，让它们生成一种这样的一些个小花纹，
    然后把它们拼接到一起。」

素材库里的 PNG 是"一张一张的图"，拼不出原文那种
「整篇浅蓝底 + 角落枝叶 + 顶部光弧」的连续底纹。所以这里换一套思路：

  **全部用 CSS 画**，不产生任何图片文件 ——
   - 底纹：radial-gradient 点阵 / 细网格 / 极淡斜纹 / 顶部光弧（体积 0）
   - 枝叶：圆角对角 shape（`border-radius:0 100% 0 100%`）旋转拼成一簇
   - 扇贝边：`radial-gradient` 横向平铺，得到"一片一片的圆弧"
   - 半圆光弧：`border-radius` 半圆 + 渐变

为什么不用 SVG：微信正文不认 <svg>（会被剥成空行），只能用内联 style 的 div/section。

工程约束沿用组件库那套：
  - 只用内联 style（微信会剥 <style>/class）
  - **不用 position:absolute**（会错位），一律 inline-block + 负 margin + flex
  - 不用 flex gap
  - transform:rotate 微信保留（公众号里大量排版工具在用），但只用在小装饰上，
    即使被剥也只是"叶子摆正"，不会破版
"""

from __future__ import annotations


# ────────────────────────────────────────────────
# 颜色小工具（不依赖 wechat_components，避免循环 import）
# ────────────────────────────────────────────────

def _rgb(h: str):
    h = (h or "#000000").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) == 8:
        h = h[:6]
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        return 0, 0, 0


def rgba(c: str, a: float) -> str:
    r, g, b = _rgb(c)
    return f"rgba({r},{g},{b},{round(a, 3)})"


def _mix(a: str, b: str, p: float) -> str:
    r1, g1, b1 = _rgb(a)
    r2, g2, b2 = _rgb(b)
    f = lambda v: max(0, min(255, int(round(v))))
    return "#%02X%02X%02X" % (f(r1 + (r2 - r1) * p),
                              f(g1 + (g2 - g1) * p),
                              f(b1 + (b2 - b1) * p))


def lum(c: str) -> float:
    r, g, b = _rgb(c)

    def f(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


# ────────────────────────────────────────────────
# 1. 整篇底纹
# ────────────────────────────────────────────────
# 每种纹理返回 (background-image 值, background-size 值)
# size 为空 = 渐变铺满，不设 background-size

def _tex_dots(c: str, s: float):
    """点阵：最接近"印刷网点纸"的那种极淡圆点。"""
    return (f"radial-gradient({rgba(c, .16 * s)} 1.1px, transparent 1.3px)",
            "13px 13px")


def _tex_grid(c: str, s: float):
    """细网格：两条 1px 线交叉，像稿纸。"""
    a = rgba(c, .10 * s)
    return (f"linear-gradient({a} 1px, transparent 1px),"
            f"linear-gradient(90deg, {a} 1px, transparent 1px)",
            "26px 26px")


def _tex_stripes(c: str, s: float):
    """极淡斜纹：45° 细条，远景看不出，近看有纸纹。"""
    return (f"repeating-linear-gradient(135deg, {rgba(c, .07 * s)} 0 1.5px,"
            f" transparent 1.5px 10px)", "")


def _tex_glow(c: str, s: float):
    """顶部大光弧 + 底部回声：原文封面那种"上面亮、往下淡"的渐变蓝。"""
    return ("radial-gradient(125% 78% at 50% -6%, "
            f"{rgba(_mix(c, '#FFFFFF', .55), .95 * s)} 0%,"
            f"{rgba(_mix(c, '#FFFFFF', .30), .55 * s)} 42%,"
            f"transparent 72%),"
            "radial-gradient(90% 40% at 8% 100%, "
            f"{rgba(c, .07 * s)} 0%, transparent 70%)", "")


def _tex_wave(c: str, s: float):
    """水波：横向的同色圆弧叠层（比点阵更有"水"的意思）。"""
    return (f"radial-gradient(60% 22% at 50% 0%, {rgba(c, .10 * s)} 0%,"
            f" transparent 100%),"
            f"radial-gradient(60% 22% at 50% 100%, {rgba(c, .08 * s)} 0%,"
            f" transparent 100%)", "")


_TEXTURES = {
    "dots": _tex_dots,
    "grid": _tex_grid,
    "stripes": _tex_stripes,
    "glow": _tex_glow,
    "wave": _tex_wave,
}


def texture_names() -> list:
    return list(_TEXTURES.keys())


def sheet_style(bg: str, accent: str = "", texture: str = "",
                strength: float = 1.0, fg: str = "") -> str:
    """
    整篇外层 section 的 style。

    bg       : 底色（原文那种浅蓝 → 传 #EAF2FB）
    accent   : 纹理用的主色（一般就是主题主色）
    texture  : dots / grid / stripes / glow / wave / none
               "" 时自动：底不是纯白 → glow（顶部光弧，最像真实推送）
    strength : 纹理浓度（0.5 很淡 / 1 正常 / 1.6 明显）
    fg       : 备用文字色（不参与计算，只占位保证签名稳定）
    """
    bg = bg or "#FFFFFF"
    c = accent or "#2F6FD0"
    kind = (texture or "").strip().lower()
    if kind in ("", "auto"):
        # ★ 长文默认**不铺渐变**：radial 的百分比是按"整篇高度"算的，
        #   5000px 的文章会在中段出现一条明显的深浅分界，正文像蒙了层雾。
        #   顶部高光交给封面那一层去画（cover_top_deco），整篇只要均匀底色。
        kind = "none"
    if kind not in _TEXTURES:
        kind = "none"

    css = [f"background:{bg}"]
    if kind != "none":
        img, size = _TEXTURES[kind](c, max(0.2, min(2.0, strength)))
        css.append(f"background-image:{img}")
        css.append("background-repeat:repeat")
        if size:
            css.append(f"background-size:{size}")
    css.append("padding:0")
    return ";".join(css) + ";"


def is_tinted(bg: str) -> bool:
    """底色是不是"有色"的（不是白/近白）。决定正文块画白卡还是淡色块。"""
    return lum(bg or "#FFFFFF") < 0.965


# ────────────────────────────────────────────────
# 2. 枝叶（角落的叶簇）
# ────────────────────────────────────────────────

def leaf(color: str, *, w: int = 18, h: int = 30, rot: int = -30,
         light: str = "") -> str:
    """一片叶：对角圆角（0 100% 0 100%）→ 一头尖一头圆的橄榄形。"""
    g = (f"linear-gradient(155deg,{light or _mix(color,'#FFFFFF',.35)},"
         f"{color})")
    return (f'<section style="display:inline-block;width:{w}px;height:{h}px;'
            f'background:{g};border-radius:0 100% 0 100%;'
            f'transform:rotate({rot}deg);-webkit-transform:rotate({rot}deg);'
            f'margin:0 1px;"></section>')


def sprig(color: str, *, n: int = 3, scale: float = 1.0, flip: bool = False,
          light: str = "") -> str:
    """
    叶簇：3~5 片叶按扇形角度排开，就是原文角落那种"一枝带叶"。
    flip=True 时整体镜像（放到右边）。

    ⚠️ 负 margin 不能太大：三片叶各 -3px 会挤成一坨"贝壳"，
       看上去是一个色块而不是叶子。每片之间留 1px，扇形才展开。
    """
    rot = [-56, -30, -4, 22, 46][:max(2, min(5, n))]
    w, h = int(15 * scale), int(30 * scale)
    parts = [leaf(color, w=w, h=h, rot=(r if not flip else -r),
                  light=light) for r in rot]
    return (f'<section style="font-size:0;line-height:0;white-space:nowrap;'
            f'display:inline-block;">{"".join(parts)}</section>')


def leaf_for(accent: str, accent2: str = "") -> tuple:
    """
    叶子的取色：**冷暖对比**才好看。
    主色是蓝/青/紫（冷）→ 叶用琥珀黄（原文就是黄花配蓝底）；
    主色本身就是暖色（红/橙/黄）→ 叶用同色加深一档，避免撞色。
    返回 (叶色, 枝色)。
    """
    if accent2:
        return accent2, _mix(accent2, "#5E7D4F", .45)
    r, g, b = _rgb(accent)
    if b >= r:                      # 冷色
        return "#F0B429", "#8FA96B"
    return _mix(accent, "#F0B429", .35), _mix(accent, "#5E7D4F", .45)


def branch(color: str, *, len_: int = 52, scale: float = 1.0, flip: bool = False,
           light: str = "", stem: str = "") -> str:
    """枝 + 叶：一条细斜枝，枝上一簇叶。用在封面左右上角。"""
    d = "rotate(-32deg)" if not flip else "rotate(32deg)"
    sc = stem or _mix(color, "#5E7D4F", .40)
    st = (f'<section style="display:inline-block;vertical-align:middle;'
          f'width:1.5px;height:{int(len_ * scale)}px;'
          f'background:linear-gradient(180deg,{rgba(sc,.10)},{sc});'
          f'border-radius:2px;transform:{d};-webkit-transform:{d};'
          f'margin:0 2px 0 0;"></section>')
    spr = sprig(color, n=3, scale=scale, flip=flip, light=light)
    inner = (spr + st) if flip else (st + spr)
    return f'<section style="font-size:0;line-height:0;">{inner}</section>'


# ────────────────────────────────────────────────
# 3. 边饰：扇贝 / 半圆光弧 / 藤蔓 / 云纹
# ────────────────────────────────────────────────

def vine(color: str, *, n: int = 6, seg: int = 30, h: int = 12,
         thick: float = 1.4, alpha: float = .5,
         leaf_color: str = "", dot_every: int = 2) -> str:
    """
    藤蔓线：上拱、下拱交替拼出的"手画波浪"，每 dot_every 段挂一个圆点当花苞。

    为什么不用一条直线：直的分割线是"排版"，藤蔓是"手绘"。原文那种小清新
    推文几乎不用直线，全用这种带起伏的线。

    ⚠️ 拼法要点（试出来的）：
      · 父级必须 `font-size:0;line-height:0`，否则 inline-block 之间有 4px 空隙，
        波浪会断成一节一节。
      · 下拱要 `margin-top:{h}px` 才能接到上拱的右端（上拱弧在顶，收尾在底部）。
      · 不用 absolute —— 微信会剥。
    """
    c = rgba(color, alpha)
    parts = []
    for i in range(n):
        if i % 2 == 0:      # 上拱
            s = (f'<section style="display:inline-block;width:{seg}px;'
                 f'height:{h}px;border-top:{thick}px solid {c};'
                 f'border-radius:50% 50% 0 0 / 100% 100% 0 0;'
                 f'vertical-align:top;"></section>')
        else:               # 下拱（下移 h，接上拱的收笔）
            s = (f'<section style="display:inline-block;width:{seg}px;'
                 f'height:{h}px;border-bottom:{thick}px solid {c};'
                 f'border-radius:0 0 50% 50% / 0 0 100% 100%;'
                 f'vertical-align:top;margin-top:{h}px;"></section>')
        parts.append(s)
        if dot_every and i % dot_every == 0:
            lc = leaf_color or color
            parts.append(
                f'<section style="display:inline-block;width:4px;height:4px;'
                f'border-radius:50%;background:{rgba(lc, .7)};'
                f'vertical-align:top;margin-top:{2 if i % 2 == 0 else h + 2}px;'
                f'margin-left:-2px;margin-right:-2px;"></section>')
    return (f'<section style="font-size:0;line-height:0;height:{h * 2}px;'
            f'overflow:hidden;text-align:center;">{"".join(parts)}</section>')


def ruyi(color: str, *, size: float = 1.0, alpha: float = .55,
         thick: float = 1.6) -> str:
    """
    如意云头：小圆 + 大圆 + 小圆（互相咬合），下方一条短横当"云脚"。

    ⚠️ 第一版画错了：三个环排成一行、再拿一根横线从中间穿过去，
       渲染出来像"针穿两个圈"。真实的云头是**上三圆、下短横**，
       圆要咬合成一个整体轮廓。改法：上下两行，圆之间负 margin 咬合。
    """
    c = rgba(color, alpha)
    big = int(30 * size)
    sml = int(13 * size)

    def ring(d, mx):
        return (f'<section style="display:inline-block;width:{d}px;height:{d}px;'
                f'border:{thick}px solid {c};border-radius:50%;'
                f'vertical-align:bottom;margin:0 {mx}px;"></section>')

    heads = (f'<section style="font-size:0;line-height:0;white-space:nowrap;">'
             f'{ring(sml, -5)}{ring(big, -6)}{ring(sml, -5)}</section>')
    foot = (f'<section style="width:{big - int(4 * size)}px;height:{thick}px;'
            f'background:{c};border-radius:{thick}px;'
            f'margin:{int(2 * size)}px auto 0;"></section>')
    return (f'<section style="display:inline-block;text-align:center;'
            f'vertical-align:middle;">{heads}{foot}</section>')


def scallop(color: str, *, h: int = 10, cell: int = 22, align: str = "top") -> str:
    """
    扇贝边：横向平铺的半圆。常放在色块底部当"花边"。
    align=top 圆弧朝下（做块的下沿），bottom 圆弧朝上（做上沿）。
    """
    y = "0%" if align == "top" else "100%"
    img = f"radial-gradient(circle at 50% {y}, {color} 0 {cell // 2}px, transparent {cell // 2}px)"
    return (f'<section style="height:{h}px;background-image:{img};'
            f'background-size:{cell}px {h * 2}px;background-repeat:repeat-x;'
            f'background-position:center;"></section>')


def arc_band(color: str, *, h: int = 64, alpha: float = .16) -> str:
    """
    半圆光弧：一个超宽的半圆压在顶部，模拟原文封面那种"蓝色大圆角块"。
    不用 absolute —— 它就在文档流里，高度由 h 决定，超出部分靠 overflow:hidden 裁。
    """
    return (f'<section style="height:{h}px;overflow:hidden;">'
            f'<section style="width:150%;margin-left:-25%;height:{h * 2.4}px;'
            f'background:{rgba(color, alpha)};'
            f'border-radius:50% 50% 0 0 / 100% 100% 0 0;'
            f'border-top-left-radius:50% 100%;'
            f'border-top-right-radius:50% 100%;"></section></section>')


def dot_sprinkle(color: str, *, n: int = 6, size: int = 3, alpha: float = .5) -> str:
    """一串散点：用 inline-block + 不同上下 margin 制造"随机撒"的错觉。"""
    seq = [(0, 0), (1, 7), (0, 3), (2, 10), (0, 5), (1, 12)]
    out = []
    for i in range(min(n, len(seq))):
        mx, dy = seq[i]
        out.append(
            f'<section style="display:inline-block;width:{size}px;height:{size}px;'
            f'border-radius:50%;background:{rgba(color, alpha)};'
            f'margin:0 {3 + mx * 2}px {dy}px 0;"></section>')
    return f'<section style="font-size:0;line-height:0;">{"".join(out)}</section>'


# ────────────────────────────────────────────────
# 4. 拼花：章节之间的小装饰（点 + 叶 + 花）
# ────────────────────────────────────────────────

def _dot(c: str, size: int, alpha: float, my: int = 0) -> str:
    return (f'<section style="display:inline-block;width:{size}px;height:{size}px;'
            f'border-radius:50%;background:{rgba(c, alpha)};'
            f'vertical-align:middle;margin:0 3px {my}px;"></section>')


def _petal(c: str, w: int = 9, h: int = 14, rot: int = 0,
           light: str = "") -> str:
    """一片花瓣：椭圆 + 旋转，几片围一圈就是一朵小花（不用 absolute）。"""
    g = f"linear-gradient(180deg,{light or _mix(c,'#FFFFFF',.42)},{rgba(c,.85)})"
    return (f'<section style="display:inline-block;width:{w}px;height:{h}px;'
            f'background:{g};border-radius:50% 50% 50% 50% / 60% 60% 40% 40%;'
            f'transform:rotate({rot}deg);-webkit-transform:rotate({rot}deg);'
            f'margin:0 -1px;vertical-align:middle;"></section>')


def flower(c: str, *, size: float = 1.0, light: str = "") -> str:
    """
    四瓣小花：上 1 点 / 中 3 点（点-芯-点）/ 下 1 点。

    为什么不用"椭圆花瓣拼一圈"：没有 position:absolute 时，
    几片旋转的椭圆只能靠负 margin 挤在一起，挤完就是一坨。
    圆点排成的花反而干净、稳定，缩到 20px 也认得出是花。
    """
    p = max(3, int(4 * size))          # 花瓣点
    k = max(5, int(7 * size))          # 花芯
    lc = light or _mix(c, "#FFFFFF", .25)
    row = lambda items: (
        '<section style="text-align:center;line-height:0;font-size:0;">'
        + "".join(
            (f'<section style="display:inline-block;width:{d}px;height:{d}px;'
             f'border-radius:50%;background:{col};vertical-align:middle;'
             f'margin:0 1px;"></section>') for d, col in items)
        + '</section>')
    return (
        '<section style="display:inline-block;vertical-align:middle;'
        'line-height:0;font-size:0;">'
        + row([(p, rgba(lc, .95))])
        + '<section style="text-align:center;line-height:0;font-size:0;'
          'margin-top:-1px;">'
        + f'<section style="display:inline-block;width:{p}px;height:{p}px;'
          f'border-radius:50%;background:{rgba(lc,.95)};vertical-align:middle;'
          f'margin:0 1px;"></section>'
          f'<section style="display:inline-block;width:{k}px;height:{k}px;'
          f'border-radius:50%;background:{rgba(c,1)};vertical-align:middle;'
          f'margin:0 1px;"></section>'
          f'<section style="display:inline-block;width:{p}px;height:{p}px;'
          f'border-radius:50%;background:{rgba(lc,.95)};vertical-align:middle;'
          f'margin:0 1px;"></section>'
          '</section>'
        + '<section style="text-align:center;line-height:0;font-size:0;'
          'margin-top:-1px;">'
        + f'<section style="display:inline-block;width:{p}px;height:{p}px;'
          f'border-radius:50%;background:{rgba(lc,.95)};vertical-align:middle;'
          f'margin:0 1px;"></section>'
          '</section>'
        + '</section>'
    )


def ornament_row(accent: str, leaf_color: str = "", *, wide: int = 0) -> str:
    """
    章节之间的"花枝"：点 + 叶 + 花 + 点，居中一行。
    原文那种小装饰不是随便撒的，而是**每个章节头下面同一套**，
    所以这里做成固定组合 —— 全篇一个花纹，才不会一会儿一个样。
    """
    lc = leaf_color or leaf_for(accent)[0]
    leaf_w, leaf_h = 12, 20
    l1 = (f'<section style="display:inline-block;width:{leaf_w}px;height:{leaf_h}px;'
          f'background:linear-gradient(160deg,{_mix(lc,"#FFFFFF",.35)},{lc});'
          f'border-radius:0 100% 0 100%;transform:rotate(-26deg);'
          f'-webkit-transform:rotate(-26deg);vertical-align:middle;'
          f'margin:0 7px;"></section>')
    l2 = (f'<section style="display:inline-block;width:{leaf_w - 2}px;'
          f'height:{leaf_h - 4}px;'
          f'background:linear-gradient(160deg,{_mix(lc,"#FFFFFF",.48)},{lc});'
          f'border-radius:0 100% 0 100%;transform:rotate(30deg);'
          f'-webkit-transform:rotate(30deg);vertical-align:middle;'
          f'margin:0 7px;"></section>')
    return (
        '<section style="text-align:center;padding:18px 0 8px;font-size:0;'
        'line-height:0;">'
        f'{_dot(accent, 4, .35)}{_dot(accent, 6, .50)}'
        f'{l1}{flower(lc, size=1.8)}{l2}'
        f'{_dot(accent, 6, .50)}{_dot(accent, 4, .35)}'
        '</section>'
    )


# ────────────────────────────────────────────────
# 5. 组合：封面装饰带
# ────────────────────────────────────────────────

def glow_band(bg: str, accent: str, *, h: int = 0, alpha: float = .75) -> str:
    """
    顶部高光：只铺在封面那一层（不外溢到正文），
    解决"长文用整篇渐变会中段发灰"的问题。
    白卡片压在中间，只露出两侧的渐变边缘 —— 正是原文那种"卡片浮在光里"。
    """
    top = _mix(bg, "#FFFFFF", .82)
    return (f"background-image:radial-gradient(130% 58% at 50% 0%,"
            f"{rgba(top, alpha)} 0%,{rgba(top, 0)} 70%);")


def cover_top_deco(accent: str, leaf_color: str = "", *, texture: str = "glow",
                   height: int = 0) -> str:
    """
    封面顶部那条装饰：左枝 + 右枝 + 中间散点。
    代替原文的"几何蓝块 + 黄色枝叶"，颜色跟随主题，不再是截图。

    ⚠️ 不要给这条带子负 margin：上移出容器就被裁，叶子只剩半片。
       宁可让它规规矩矩占 76px，视觉上"枝条探进卡片上方"也够。
    """
    lc = leaf_color
    if not lc:
        lc = leaf_for(accent)[0]
    left = branch(lc, len_=44, scale=.95, flip=False, light=_mix(lc, "#FFFFFF", .30))
    right = branch(lc, len_=38, scale=.85, flip=True, light=_mix(lc, "#FFFFFF", .30))
    dots = dot_sprinkle(accent, n=5, alpha=.45)
    return (
        '<section style="padding:16px 14px 2px;">'
        f'<section style="display:flex;align-items:flex-start;'
        f'justify-content:space-between;">'
        f'<section>{left}</section>'
        f'<section style="padding-top:20px;">{dots}</section>'
        f'<section style="padding-top:6px;">{right}</section>'
        '</section>'
        '</section>'
    )
