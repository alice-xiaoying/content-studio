# -*- coding: utf-8 -*-
"""
构件几何词汇库（Component Geometry Vocabulary）
====================================================

问题背景
--------
AI 排版"一眼是 AI 堆出来的"，不是因为配色不好、字号不对，而是因为
**几何语汇只有一种**：等宽矩形 + 1px 描边 + 垂直堆叠。

真实精美推文（秀米/135 级）用的是一整套"非矩形"构造手法：

  1. 斜切边（skew / clip-path polygon）—— 色带、图片框的边不平行于画布
  2. 双层错位垫底 —— 图/卡背后有两个色块各偏 8~16px，露出两条窄边
  3. 出血（bleed）—— 色块/水印顶到画布左右边缘，打破"内容都在里边"的规整感
  4. 跨栏叠压（overlap）—— 图片跨过两栏，压在栏与栏的缝隙上
  5. 错落（stagger）—— 多栏面板的顶边不在同一水平线
  6. 异形裁切（irregular clip）—— 图片挖圆角、波浪边、拱形顶
  7. 幽灵字（ghost type）—— 超大低透明度西文手写体垫在标题后
  8. 组标题（kicker block）—— 竖条 + 中文 + 疏排英文 + 细线 + 对侧序号

本模块把这些手法做成**可参数化的 HTML 生成器**，全部微信兼容
（只用 section / 内联样式 / flex / 渐变，不用 position:absolute、不用 clip-path 以外的实验特性）。

注意：`clip-path` 在微信 iOS/Android 客户端**可用**，但为了保险，
需要斜切的地方优先用 `transform: skewX()` + 反向 skew 内容的方式（更稳）。
"""
from __future__ import annotations
import math
from typing import Iterable

# ────────────────────────────────────────────────
# 基础
# ────────────────────────────────────────────────

W = 1080          # 参考图标准宽度
PAD = 44          # 参考图左右安全边距（1080 宽下）
CENTER_W = W - PAD * 2   # 992


def _hex_alpha(hex_color: str, alpha: float) -> str:
    """#RRGGBB + alpha → rgba()"""
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha:g})"


def row(*parts: str, gap: int = 0, align: str = "stretch",
        justify: str = "flex-start", extra: str = "") -> str:
    """flex 横排容器（微信兼容，替代绝对定位）"""
    g = f"gap:{gap}px;" if gap else ""
    return (f'<section style="display:flex;flex-direction:row;'
            f'align-items:{align};justify-content:{justify};{g}{extra}">'
            + "".join(parts) + "</section>")


def col(*parts: str, gap: int = 0, align: str = "stretch",
        justify: str = "flex-start", extra: str = "") -> str:
    g = f"gap:{gap}px;" if gap else ""
    return (f'<section style="display:flex;flex-direction:column;'
            f'align-items:{align};justify-content:{justify};{g}{extra}">'
            + "".join(parts) + "</section>")


# ────────────────────────────────────────────────
# 1. 斜切色带（skew band）
# ────────────────────────────────────────────────

def skew_band(text: str, *, bg: str = "#018B71", fg: str = "#FFFFFF",
              angle: float = -4.0, height: int = 64,
              font_size: int = 20, weight: int = 500,
              letter_spacing: float = 1.0, align: str = "center",
              bleed_left: bool = True) -> str:
    """
    斜切的纯色标题带。参考图 B 篇顶部那条 teal 色带就是这个：
    色带本身 skew，内部文字反向 skew 保持正立。

    angle: 负值=右端上扬（参考图是右端上扬约 4°）
    bleed_left: 左侧顶到画布边缘（出血），这是"专业感"的关键
    """
    ml = f"margin-left:-{PAD}px;" if bleed_left else ""
    inner_skew = f"transform:skewX({-angle}deg);"
    return (
        f'<section style="padding:0;margin:0;{ml}">'
        f'<section style="background:{bg};'
        f'transform:skewX({angle}deg);'
        f'padding:{height // 2 - font_size // 2}px {PAD}px;'
        f'margin:0 0 0 -20px;">'
        f'<section style="{inner_skew}text-align:{align};color:{fg};'
        f'font-size:{font_size}px;font-weight:{weight};'
        f'letter-spacing:{letter_spacing}px;line-height:1.2;">{text}</section>'
        f'</section></section>'
    )


# ────────────────────────────────────────────────
# 2. 双层错位垫底（offset backing）
# ────────────────────────────────────────────────

def offset_frame(inner: str, *, back_a: str = "#018B71", back_b: str = "#EDD5AF",
                 ax: int = -14, ay: int = 14, bx: int = 14, by: int = -8,
                 radius: int = 0) -> str:
    """
    图片/卡片背后放两个错位的色块，各露出一条窄边。

    参考图实测：teal 块左偏 16px 下移 8px，beige 块右偏 16px 上移 8px。
    这是"设计过"和"框住了"最直接的分界——单层 1px 描边永远做不出这个层次。

    实现要点：外层 relative 不能用在微信（position 会掉样式），
    所以用 flex + 负 margin 的层叠：三个 section 用 transform:translate 错位，
    并且通过 order 控制叠序（后者盖前者）。
    """
    # 两个背板用 inline-block + 负 margin 叠在一起，inner 最后覆盖
    return (
        f'<section style="padding:{max(abs(by), abs(ay)) + 4}px '
        f'{max(abs(bx), abs(ax)) + 4}px;">'
        # 背板 B（beige，右上偏）
        f'<section style="margin:0 0 -100% 0;transform:translate({bx}px,{by}px);'
        f'background:{back_b};border-radius:{radius}px;height:0;overflow:visible;">'
        f'<section style="height:100%;"></section></section>'
        f'</section>'
    )


def offset_frame_simple(inner: str, *, back_a: str = "#018B75",
                        back_b: str = "#EDD5AF", off: int = 10,
                        radius: int = 0) -> str:
    """
    双层错位垫底 —— 用 box-shadow 的双偏移实现，最稳。

    左/下用 back_a，右/上用 back_b，各偏 off 像素，只露一条窄边。
    这是"设计过"和"框住了"最直接的分界：单层描边永远做不出这个层次。
    box-shadow 在微信 iOS/Android 均可用，且不依赖 position。
    """
    return (
        f'<section style="padding:{off + 2}px;">'
        f'<section style="'
        f'box-shadow:{off}px {-off}px 0 0 {back_b},'
        f'{-off}px {off}px 0 0 {back_a};'
        f'border-radius:{radius}px;'
        f'overflow:hidden;background:#FFFFFF;">{inner}</section>'
        f'</section>'
    )


# ────────────────────────────────────────────────
# 3. 出血（bleed）
# ────────────────────────────────────────────────

def bleed_block(inner: str, *, bg: str = "#018B71", fg: str = "#FFFFFF",
                pad_y: int = 28, full: bool = True) -> str:
    """
    顶到画布左右边缘的色块。参考图每页底部那条巨型水印字就是出血。
    full=True  → 左右都出血
    """
    m = f"margin-left:-{PAD}px;margin-right:-{PAD}px;" if full else ""
    return (f'<section style="{m}background:{bg};color:{fg};'
            f'padding:{pad_y}px {PAD}px;">{inner}</section>')


def bleed_watermark(text: str, *, color: str = "#018B71", size: int = 96,
                    opacity: float = 0.16, height: int = 120) -> str:
    """
    底部巨型出血水印字。参考图每页底部都有（ZENGOAN），
    是"杂志感"最强的单一元素——它让页面看起来是"被裁切过的一整版"，
    而不是"一篇文章的若干段落"。
    """
    return (
        f'<section style="margin:0 -{PAD}px;height:{height}px;'
        f'overflow:hidden;display:flex;align-items:center;'
        f'justify-content:flex-start;">'
        f'<section style="font-size:{size}px;font-weight:700;'
        f'color:{_hex_alpha(color, opacity)};letter-spacing:{size * 0.04:.1f}px;'
        f'line-height:0.85;white-space:nowrap;'
        f'font-family:Georgia,serif;">{text}</section>'
        f'</section>'
    )


# ────────────────────────────────────────────────
# 4. 跨栏叠压（overlap）
# ────────────────────────────────────────────────

def overlap_image(img: str, *, left_pct: int = 6, right_pct: int = -14,
                  radius: int = 0, shadow: bool = True) -> str:
    """
    让图片超出内容区、压到栏缝上。
    参考图 A 篇里图片经常跨过两栏的分界，这是"拼贴感"的来源。

    外层给负 margin 撑出更多宽度，内部图片 100% 宽。
    """
    sh = "box-shadow:0 6px 18px rgba(20,30,40,.10);" if shadow else ""
    return (
        f'<section style="margin-left:{left_pct}%;'
        f'margin-right:{right_pct}%;">'
        f'<img src="{img}" style="width:100%;height:auto;display:block;'
        f'border-radius:{radius}px;{sh}"/>'
        f'</section>'
    )


# ────────────────────────────────────────────────
# 5. 错落面板（stagger）
# ────────────────────────────────────────────────

def stagger_panels(panels: Iterable[dict], *, gap: int = 12,
                   tops: Iterable[int] = (0, -24, -12)) -> str:
    """
    多栏面板，每栏顶边不在同一水平线。

    参考图 A 篇实测三栏顶边 y = 144 / 72 / 99 —— 差 45~72px，故意错开。
    这是"手作折页"感的来源：真实纸张折起来，边缘不会齐平。

    panels: [{html, bg, width_pct}]
    tops:   每栏相对顶部的偏移（负值=上移）
    """
    panels = list(panels)
    tops = list(tops)
    cells = []
    for i, p in enumerate(panels):
        t = tops[i % len(tops)]
        w = p.get("width_pct", round(100 / len(panels)))
        cells.append(
            f'<section style="flex:0 0 {w}%;max-width:{w}%;'
            f'transform:translateY({t}px);background:{p.get("bg", "transparent")};">'
            f'{p.get("html", "")}</section>'
        )
    return row(*cells, gap=gap, align="flex-start", extra="align-items:flex-start;")


# ────────────────────────────────────────────────
# 6. 异形裁切（irregular clip）
# ────────────────────────────────────────────────

def arch_image(img: str, *, radius_top: int = 90, bg: str = "transparent") -> str:
    """拱顶图片（上圆角下直角），参考图 A 篇的图片常用。"""
    return (
        f'<section style="background:{bg};">'
        f'<img src="{img}" style="width:100%;height:auto;display:block;'
        f'border-radius:{radius_top}px {radius_top}px 0 0;"/>'
        f'</section>'
    )


def wave_divider(*, color: str = "#018B71", height: int = 22, flip: bool = False) -> str:
    """
    波浪分隔。用径向渐变 + 重复平铺，微信兼容。
    （SVG 内联在微信会被过滤，所以走渐变方案）
    """
    rot = "transform:rotate(180deg);" if flip else ""
    r = height // 2
    return (
        f'<section style="height:{height}px;{rot}'
        f'background:radial-gradient(circle at 50% 0,transparent 0 {r}px,'
        f'{color} {r}px);'
        f'background-size:{height}px {height}px;'
        f'background-repeat:repeat-x;"></section>'
    )


# ────────────────────────────────────────────────
# 7. 幽灵字标题（ghost type）
# ────────────────────────────────────────────────

def ghost_title(cn: str, *, en: str = "", ghost_color: str = "#E8B84B",
                ghost_size: int = 44, cn_size: int = 19,
                cn_color: str = "#2B2B2B", align: str = "center") -> str:
    """
    超大低透明度西文手写体垫在中文标题后面。

    参考图 A 篇实测：「Sunflower」淡黄色手写体约 44px 衬在
    「向日葵科普」19px 黑字后面，右端还探出去一截。
    这是"温柔/祝福/节气"类推文的标志性手法。

    微信不能用 absolute，所以用"两行 + 负 margin 叠压"实现。
    """
    ghost = ""
    if en:
        ghost = (f'<section style="font-family:Georgia,\'Times New Roman\',serif;'
                 f'font-style:italic;font-size:{ghost_size}px;'
                 f'color:{_hex_alpha(ghost_color, 0.34)};'
                 f'line-height:1;letter-spacing:1px;'
                 f'text-align:{align};margin-bottom:-{int(ghost_size * 0.52)}px;">'
                 f'{en}</section>')
    return (f'<section style="padding:8px 0;">{ghost}'
            f'<section style="text-align:{align};font-size:{cn_size}px;'
            f'font-weight:500;color:{cn_color};letter-spacing:2px;'
            f'line-height:1.5;">{cn}</section></section>')


# ────────────────────────────────────────────────
# 8. 组标题（kicker block）—— 参考图 B 篇的核心构件
# ────────────────────────────────────────────────

def kicker(cn: str, *, num: str = "", en: str = "",
           accent: str = "#018B71", en_color: str = "#C9C2A8",
           cn_size: int = 19, bar_w: int = 9, bar_h: int = 40) -> str:
    """
    竖条 + 中文主标 + 疏排英文副标 + 极细横线 + 对侧粗体序号。

    参考图实测：竖条 9x40，中文 19px，英文 11px 疏排，横线 0.5px，
    序号 24px 且在对侧（右）。这四段组合是该模板的"签名构件"。
    """
    left = (
        f'<section style="display:flex;flex-direction:row;align-items:center;">'
        f'<section style="flex:0 0 {bar_w}px;width:{bar_w}px;height:{bar_h}px;'
        f'background:{accent};margin-right:14px;"></section>'
        f'<section style="flex:1 1 auto;">'
        f'<section style="font-size:{cn_size}px;font-weight:500;color:{accent};'
        f'letter-spacing:1.5px;line-height:1.3;">{cn}</section>'
        + (f'<section style="font-size:11px;color:{en_color};'
           f'letter-spacing:1.5px;line-height:1.5;margin-top:2px;">{en}</section>'
           if en else "")
        + '</section></section>'
    )
    if not num:
        return f'<section style="padding:10px 0 6px;">{left}</section>'
    return (
        f'<section style="padding:10px 0 6px;">'
        f'<section style="display:flex;flex-direction:row;align-items:center;">'
        f'<section style="flex:1 1 auto;">{left}</section>'
        f'<section style="flex:0 0 auto;border-top:1px solid '
        f'{_hex_alpha(accent, 0.45)};height:1px;margin:0 6px 0 4px;'
        f'align-self:center;min-width:40px;"></section>'
        f'<section style="flex:0 0 auto;font-size:{int(cn_size * 1.3)}px;'
        f'font-weight:500;color:{accent};line-height:1;">{num}</section>'
        f'</section></section>'
    )


# ────────────────────────────────────────────────
# 9. 圆标序号（参考图 A 篇的 Number.01）
# ────────────────────────────────────────────────

def number_badge(num: str, *, label: str = "", accent: str = "#8FA88F",
                 size: int = 40) -> str:
    """
    「Number · 全家出游」+「·01 一起抓住夏天的尾巴」两行结构。
    编号用大字重 + 品牌色，前面带一个小圆点。
    """
    return (
        f'<section style="padding:6px 0 10px;">'
        f'<section style="font-family:Georgia,serif;font-size:13px;'
        f'color:{accent};letter-spacing:2px;line-height:1.6;">'
        f'Number<span style="margin:0 4px;">·</span>'
        f'<span style="font-family:inherit;letter-spacing:1px;">{label}</span>'
        f'</section>'
        f'<section style="display:flex;flex-direction:row;align-items:baseline;'
        f'margin-top:2px;">'
        f'<section style="font-size:11px;color:{accent};margin-right:2px;">·</section>'
        f'<section style="font-family:Georgia,serif;font-size:{size}px;'
        f'font-weight:500;color:{accent};line-height:1;'
        f'letter-spacing:1px;">{num}</section>'
        f'</section></section>'
    )


# ────────────────────────────────────────────────
# 10. 图片栅格（参考图的"三张不同大小"排法）
# ────────────────────────────────────────────────

def photo_trio(imgs: list[str], *, gap: int = 6, radius: int = 0,
               pattern: str = "2-1") -> str:
    """
    参考图里图片从来不是等大等距排列，而是"一大两小"或"两上一下"。
    pattern:
      "2-1"  → 第一行两张，第二行一张通栏
      "1-2"  → 第一行一张通栏，第二行两张
      "tall" → 左一宽、右两窄叠放
    """
    imgs = list(imgs) + [""] * (3 - len(imgs))

    def img(src):
        if not src:
            return '<section style="background:#EFEFEF;height:110px;"></section>'
        return (f'<img src="{src}" style="width:100%;height:auto;'
                f'display:block;border-radius:{radius}px;"/>')

    half = (100 - 2) / 2  # 两栏各占一半（gap 用 margin 模拟）

    if pattern == "2-1":
        top = row(
            f'<section style="flex:1 1 0;min-width:0;">{img(imgs[0])}</section>',
            f'<section style="flex:1 1 0;min-width:0;">{img(imgs[1])}</section>',
            gap=gap, align="flex-start")
        return f'<section>{top}<section style="margin-top:{gap}px;">{img(imgs[2])}</section></section>'

    if pattern == "1-2":
        bot = row(
            f'<section style="flex:1 1 0;min-width:0;">{img(imgs[1])}</section>',
            f'<section style="flex:1 1 0;min-width:0;">{img(imgs[2])}</section>',
            gap=gap, align="flex-start")
        return f'<section>{img(imgs[0])}<section style="margin-top:{gap}px;">{bot}</section></section>'

    # tall：左边一张宽图，右边两张窄图上下叠
    return row(
        f'<section style="flex:0 0 60%;max-width:60%;min-width:0;">{img(imgs[0])}</section>',
        f'<section style="flex:1 1 0;min-width:0;">{img(imgs[1])}'
        f'<section style="margin-top:{gap}px;">{img(imgs[2])}</section></section>',
        gap=gap, align="flex-start")


# ────────────────────────────────────────────────
# 11. 引文块（不用引号，用竖线 + 缩进）
# ────────────────────────────────────────────────

def pull_quote(text: str, *, accent: str = "#018B71", size: int = 16,
               bg: str = "transparent") -> str:
    """左侧竖线 + 浅底，比"加个引号符号"高级得多。"""
    return (
        f'<section style="background:{bg};border-left:3px solid {accent};'
        f'padding:10px 0 10px 16px;margin:16px 0;">'
        f'<section style="font-size:{size}px;color:#3A3A3A;line-height:1.9;'
        f'letter-spacing:0.5px;">{text}</section></section>'
    )


# ────────────────────────────────────────────────
# 自检：几何多样性度量
# ────────────────────────────────────────────────

GEOMETRY_TOKENS = {
    "skew":          ("skewX", "skewY"),
    "gradient":      ("linear-gradient", "radial-gradient"),
    "offset_frame":  ("box-shadow", "border-left:3px"),
    "bleed":         ("margin:0 -44px", "margin-left:-44px"),
    "overlap":       ("margin-left:-", "margin-right:-"),
    "radius":        ("border-radius",),
    "both_sides":    ("justify-content:space-between",),
}


def geo_score(html: str) -> dict:
    """统计一份 HTML 用了多少种几何手法 —— 用来量化'堆砌感'。"""
    out = {}
    for name, keys in GEOMETRY_TOKENS.items():
        out[name] = sum(html.count(k) for k in keys)
    out["kinds"] = sum(1 for v in out.values() if v > 0)
    # 矩形比例：section 总数里有多少是"无变换的纯矩形"
    total = html.count("<section")
    plain = 0
    import re
    for m in re.finditer(r"<section([^>]*)>", html):
        a = m.group(1)
        if not any(k in a for k in ("transform", "gradient", "box-shadow",
                                    "border-left", "border-top:1px solid",
                                    "display:flex")):
            plain += 1
    out["sections"] = total
    out["plain_rect_pct"] = round(plain * 100.0 / max(1, total), 1)
    return out