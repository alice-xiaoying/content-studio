"""
杂志式组件（第 69 批）

从 5 篇真实推文长图（桌面「推文模仿/需要切片」）里反推出来的版式语言。
和 64 批那套"声波竖条 + 斜切徽章"是两种风格：
那套偏"编辑排版"，这套偏"杂志/画册"——照片永远带框、章头永远带幽灵字或编号、
图片永远错落叠放、每段结尾用圆点或英文小字收气。

所有函数只吐内联 style 的 <section>，不含 position:absolute，
不含 flex gap，可以在微信公众号里直接用。

图片一律走 pic()：真图出 <img>，没图出虚线空位并标注"此处插入图片"。
"""
from __future__ import annotations

import re

# ────────────────────────────────────────────────
# 颜色 / 取值
# ────────────────────────────────────────────────


def _hex(c: str) -> tuple[int, int, int]:
    c = (c or "#000000").strip()
    if c.startswith("rgb"):
        n = [int(float(x)) for x in re.findall(r"[\d.]+", c)[:3]]
        return tuple(n)  # type: ignore[return-value]
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


def _hx(rgb) -> str:
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(v))) for v in rgb)


def mix(c1: str, c2: str, t: float) -> str:
    a, b = _hex(c1), _hex(c2)
    return _hx([a[i] + (b[i] - a[i]) * t for i in range(3)])


def rgba(c: str, a: float) -> str:
    r, g, b = _hex(c)
    return f"rgba({r},{g},{b},{a})"


def lum(c: str) -> float:
    r, g, b = [v / 255 for v in _hex(c)]
    f = lambda x: x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4
    return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)


def _d(t: dict) -> dict:
    c = t.get("accent") or "#2F6FD0"
    bg = t.get("bg") or "#FFFFFF"
    tinted = lum(bg) < .955
    return {
        "c": c, "c2": t.get("accent2") or mix(c, "#FFFFFF", .72),
        "bg": bg, "ink": t.get("ink") or "#1F2328",
        "muted": t.get("muted") or mix(t.get("ink") or "#1F2328", bg, .45),
        "line": mix(c, bg, .62) if not tinted else mix(c, "#FFFFFF", .45),
        "card": "#FFFFFF" if tinted else mix(c, "#FFFFFF", .965),
        "tinted": tinted,
        "pad": int(t.get("pad_x") or 22),
    }


def _pic(t: dict, src: str, *, ratio: str = "4:3", h: int = 0,
         radius: int = 0, label: str = "此处插入图片",
         crop: bool = True) -> str:
    """
    crop=True 时用 aspect-ratio 把照片裁成固定比例（拼贴、封面必须这样，
    否则三张不同长宽比的图排在一起就散了）。
    crop=False 留给"信息图"——流程图、赛程表，裁一刀就废。
    """
    rw, rh = (ratio.split(":") + ["1"])[:2] if ":" in (ratio or "") else ("4", "3")
    if src:
        css = (f"width:100%;display:block;object-fit:cover;"
               f"aspect-ratio:{rw}/{rh};" if crop and not h else
               "width:100%;display:block;")
        if h:
            css += f"height:{h}px;object-fit:cover;"
        if radius:
            css += f"border-radius:{radius}px;"
        return f'<img src="{src}" style="{css}"/>'
    try:
        from services import wechat_components as WC
        return WC.ph(t, ratio=ratio, radius=radius, height=h, label=label)
    except Exception:
        return ('<section style="padding-top:66%;background:#F2F3F5;'
                'text-align:center;"></section>')


def _gap(px: int) -> str:
    return f'<section style="height:{px}px;line-height:{px}px;font-size:0;"></section>'


# ────────────────────────────────────────────────
# 1. 带框照片（三种框）
# ────────────────────────────────────────────────

def mount(t: dict, src: str, *, style: str = "mount", color: str = "",
          ratio: str = "4:3", caption: str = "", meta: str = "",
          tilt: float = 0.0, h: int = 0,
          tag: str = "", tag_sub: str = "", pad: int | None = None,
          crop: bool = True, arch: bool = False) -> str:
    """
    照片 + 框。三种：
      mount 白边相框 + 投影 + 底部说明条（最像"拍立得"）
      thin  1px 细线框，不留白边（秀米最常见的做法）
      thick 厚色边（中秋那篇的奶茶色粗框）
    caption/meta 是说明条左右两端的字，走的是原文那种"WINTER / 2025.11.25"。
    """
    d = _d(t)
    col = color or d["c"]
    tf = (f'transform:rotate({tilt}deg);-webkit-transform:rotate({tilt}deg);'
          if tilt else "")
    img = _pic(t, src, ratio=ratio, h=h, crop=crop)
    if arch and src:
        # 拱形：上沿半圆、下沿方。用 border-radius 的斜杠写法，无 absolute。
        img = img.replace('style="', 'style="border-radius:50% 50% 0 0 / 32% 32% 0 0;'
                                     'overflow:hidden;', 1)

    if style == "thin":
        body = (f'<section style="border:1px solid {mix(col, "#FFFFFF", .35)};'
                f'{tf}">{img}</section>')
        cap = ""
    elif style == "thick":
        body = (f'<section style="border:6px solid {mix(col, "#E8D5B5", .55)};'
                f'padding:4px;background:#FFFFFF;{tf}">{img}</section>')
        cap = ""
    else:
        # 71 批：9px 白边太肥，照片被缩成豆腐块。改成 6px + 更轻的投影，
        # 想更"拍立得"就显式传 pad=9，别把默认值定肥。
        shade = "box-shadow:0 4px 16px rgba(0,0,0,.07);" if not d["tinted"] else ""
        body = (f'<section style="background:#FFFFFF;padding:6px 6px 0;'
                f'{shade}{tf}">{img}')
        if tag:
            # 标签压住照片下沿：负 margin 提上来，公众号里不会掉位
            body += (f'<section style="margin:-34px 0 0 12px;font-size:0;">'
                     f'<section style="display:inline-block;background:{col};'
                     f'padding:5px 12px;">'
                     f'<section style="font-size:12px;font-weight:700;'
                     f'color:#FFFFFF;letter-spacing:1.5px;line-height:1.5;">'
                     f'{tag}</section>'
                     + (f'<section style="font-size:8px;color:{rgba("#FFFFFF", .82)};'
                        f'letter-spacing:1.2px;line-height:1.4;">{tag_sub}</section>'
                        if tag_sub else "")
                     + '</section></section>'
                     f'<section style="height:10px;"></section>')
        elif caption or meta:
            body += (
                '<section style="display:flex;align-items:center;'
                'justify-content:space-between;padding:6px 2px 8px;">'
                f'<section style="font-size:10px;letter-spacing:2px;'
                f'color:{d["muted"]};">{caption}</section>'
                f'<section style="font-size:10px;letter-spacing:1px;'
                f'color:{mix(col, "#FFFFFF", .25)};">{meta}</section>'
                '</section>')
        else:
            body += '<section style="height:9px;"></section>'
        body += '</section>'
        cap = ""
    px = d["pad"] if pad is None else pad
    return f'<section style="padding:0 {px}px;">{body}{cap}</section>'


# ────────────────────────────────────────────────
# 2. 图上标签
# ────────────────────────────────────────────────

def tag_line(t: dict, text: str, sub: str = "", *, color: str = "",
             align: str = "left", overlap: int = 16) -> str:
    """
    叠在照片下沿的标签。公众号不能用 absolute，
    所以用负 margin 把它"提"上来半个字高，视觉上就是压在图上。
    """
    d = _d(t)
    col = color or d["c"]
    pad = "14px" if align == "left" else "0"
    return (
        f'<section style="margin:-{overlap}px {d["pad"] + 8}px 0 {pad};'
        f'text-align:{align};font-size:0;">'
        f'<section style="display:inline-block;background:{col};'
        f'padding:5px 12px;">'
        f'<section style="font-size:12px;font-weight:700;color:#FFFFFF;'
        f'letter-spacing:1.5px;line-height:1.5;">{text}</section>'
        + (f'<section style="font-size:8px;color:{rgba("#FFFFFF", .8)};'
           f'letter-spacing:1.2px;line-height:1.4;">{sub}</section>' if sub else "")
        + '</section></section>'
    )


# ────────────────────────────────────────────────
# 3. 图片拼贴（错落）
# ────────────────────────────────────────────────

def collage(t: dict, slots: list, *, pattern: str = "hero",
            gap: int = 8) -> str:
    """
    slots: [(src, ratio, caption), ...]，最少 2 张。
      hero     一大（62%）+ 右列两小，第二小下探叠压
      duo      两栏不等高
      trio     上一下二
      stagger  左大右小、右下压住
    "错落"靠负 margin，不靠 absolute；每张都带白框，才有画册感。
    """
    d = _d(t)
    p = d["pad"]
    s = list(slots) + [("", "4:3", "")] * 4

    def cell(src, ratio, cap, **kw):
        return mount(t, src, ratio=ratio, caption=cap, pad=0, **kw)

    if pattern == "duo":
        inner = (
            f'<section style="font-size:0;padding:0 {p}px;">'
            f'<section style="display:inline-block;width:50%;vertical-align:top;box-sizing:border-box;'
            f'padding-right:{gap // 2}px;">{cell(*s[0])}</section>'
            f'<section style="display:inline-block;width:50%;vertical-align:top;box-sizing:border-box;'
            f'padding-left:{gap // 2}px;padding-top:{gap * 4}px;">'
            f'{cell(*s[1])}</section></section>'
        )
        return inner

    if pattern == "trio":
        return (
            f'<section style="padding:0 {p}px;">{cell(*s[0])}'
            f'<section style="height:{gap}px;"></section>'
            f'<section style="font-size:0;">'
            f'<section style="display:inline-block;width:50%;vertical-align:top;box-sizing:border-box;'
            f'padding-right:{gap // 2}px;">{mount(t, s[1][0], ratio=s[1][1], caption=s[1][2], pad=0)}</section>'
            f'<section style="display:inline-block;width:50%;vertical-align:top;box-sizing:border-box;'
            f'padding-left:{gap // 2}px;">{mount(t, s[2][0], ratio=s[2][1], caption=s[2][2], pad=0)}</section>'
            '</section></section>'
        )

    if pattern == "stagger":
        return (
            f'<section style="padding:0 {p}px;font-size:0;">'
            f'<section style="display:inline-block;width:64%;vertical-align:top;box-sizing:border-box;'
            f'padding-right:{gap}px;">{cell(*s[0])}'
            f'<section style="margin:-28px 0 0 -14px;width:72%;">'
            f'{mount(t, s[1][0], ratio=s[1][1], caption=s[1][2], tilt=-2)}</section>'
            '</section>'
            f'<section style="display:inline-block;width:36%;vertical-align:top;box-sizing:border-box;'
            f'padding-top:{gap * 5}px;">{cell(*s[2])}</section>'
            '</section>'
        )

    # hero（默认）
    return (
        f'<section style="padding:0 {p}px;font-size:0;">'
        f'<section style="display:inline-block;width:64%;vertical-align:top;box-sizing:border-box;'
        f'padding-right:{gap}px;">'
        f'{mount(t, s[0][0], ratio="1:1", caption=s[0][2], pad=0)}</section>'
        f'<section style="display:inline-block;width:36%;vertical-align:top;box-sizing:border-box;">'
        f'{mount(t, s[1][0], ratio="1:1", caption=s[1][2], pad=0)}'
        f'<section style="height:{gap}px;"></section>'
        f'{mount(t, s[2][0], ratio="3:2", caption=s[2][2], pad=0)}'
        '</section></section>'
    )


# ────────────────────────────────────────────────
# 4. 杂志式章头
# ────────────────────────────────────────────────

def masthead(t: dict, title: str, *, ghost: str = "", part: str = "",
             date: str = "", en: str = "", color: str = "") -> str:
    """
    大字号幽灵英文垫底 + 左侧 Part.0x 色块 + 标题 + 右侧日期 + 英文小字。
    WINTER 那篇每章都是这个结构，是全篇"规整感"的来源。
    幽灵字不能用 absolute，用 line-height:0.8 + overflow:hidden 压在一行里。
    """
    d = _d(t)
    col = color or d["c"]
    g = ""
    if ghost:
        n = len(ghost)
        fs = 46 if n <= 7 else 40 if n <= 9 else 33 if n <= 12 else 27
        g = (f'<section style="font-size:{fs}px;font-weight:900;line-height:1;'
             f'color:{rgba(col, .13)};letter-spacing:-.5px;white-space:nowrap;'
             f'overflow:hidden;padding-bottom:2px;">{ghost}</section>')
    pt = ""
    if part:
        pt = (f'<section style="display:inline-block;background:{col};'
              f'padding:3px 9px;vertical-align:middle;">'
              f'<section style="font-size:10px;color:#FFFFFF;letter-spacing:1px;'
              f'line-height:1.5;">{part}</section></section>')
    dt = (f'<section style="display:inline-block;vertical-align:middle;'
          f'font-size:9px;color:{d["muted"]};letter-spacing:1.5px;">{date}</section>'
          if date else "")
    return (
        f'<section style="padding:26px {d["pad"]}px 10px;">'
        f'{g}'
        f'<section style="display:flex;align-items:center;justify-content:space-between;'
        f'margin-top:-4px;">'
        f'<section style="display:flex;align-items:center;">{pt}'
        f'<section style="width:10px;"></section>'
        f'<section style="font-size:19px;font-weight:700;color:{d["ink"]};'
        f'letter-spacing:1px;line-height:1.4;">{title}</section></section>'
        f'{dt}</section>'
        + (f'<section style="font-size:10px;color:{d["muted"]};letter-spacing:.6px;'
           f'line-height:1.9;margin-top:8px;text-align:center;">{en}</section>'
           if en else "")
        + '</section>'
    )


# ────────────────────────────────────────────────
# 5. 汉字编号章头
# ────────────────────────────────────────────────

def num_head(t: dict, no: str, title: str, *, en: str = "", color: str = "") -> str:
    """
    壹/贰/叁 方块编号 + 标题 + 一条渐隐横线（中秋那篇的做法）。
    和阿拉伯数字相比，汉字编号更"文化类"，一眼就知道不是模板默认样式。
    """
    d = _d(t)
    col = color or d["c"]
    return (
        f'<section style="padding:22px {d["pad"]}px 6px;">'
        f'<section style="display:flex;align-items:center;">'
        f'<section style="flex:0 0 auto;width:30px;height:30px;'
        f'background:{mix(col, "#FFFFFF", .82)};text-align:center;">'
        f'<section style="font-size:15px;font-weight:700;color:{col};'
        f'line-height:30px;">{no}</section></section>'
        f'<section style="width:12px;"></section>'
        f'<section style="font-size:18px;font-weight:700;color:{d["ink"]};'
        f'letter-spacing:1.5px;">{title}</section>'
        '</section>'
        f'<section style="height:1px;margin-top:10px;'
        f'background:linear-gradient(90deg,{rgba(col, .55)},{rgba(col, 0)});">'
        '</section>'
        + (f'<section style="font-size:9px;color:{d["muted"]};letter-spacing:2px;'
           f'margin-top:7px;">{en}</section>' if en else "")
        + '</section>'
    )


# ────────────────────────────────────────────────
# 6. 大引号引用
# ────────────────────────────────────────────────

def quote_big(t: dict, lines: list, *, color: str = "", size: int = 13) -> str:
    """
    首尾一对大引号，中间短句居中。冬日那篇的开篇就是它。
    引号用真引号字符放大（不用图片），换字体也不散。
    """
    d = _d(t)
    col = color or d["c"]
    body = "".join(
        f'<section style="font-size:{size}px;color:{d["ink"]};line-height:2.15;'
        f'letter-spacing:1.5px;">{x}</section>'
        for x in lines if x)
    q = (f'<section style="font-size:58px;line-height:.8;color:{rgba(col, .22)};'
         f'font-family:Georgia,serif;padding-left:2px;">&ldquo;</section>')
    q2 = (f'<section style="font-size:58px;line-height:.8;color:{rgba(col, .22)};'
          f'font-family:Georgia,serif;text-align:right;padding-right:2px;">'
          f'&rdquo;</section>')
    return (f'<section style="padding:8px {d["pad"] + 10}px 4px;">'
            f'{q}<section style="padding:2px 6px 0;text-align:center;">{body}'
            f'</section>{q2}</section>')


# ────────────────────────────────────────────────
# 7. 日期三连（放假通知）
# ────────────────────────────────────────────────

def date_row(t: dict, items: list, *, color: str = "") -> str:
    """
    items: [{"badge":"休","dow":"周五","day":"25"}, ...]
    每个是一张白卡：上面一个色块徽章 + 星期，下面大数字。
    这种"信息卡"是实用型推文的刚需，我们之前完全没有。
    """
    d = _d(t)
    col = color or "#C0392B"
    n = max(1, len(items[:4]))
    cells = []
    for it in items[:4]:
        b = (f'<section style="flex:0 0 auto;background:{col};border-radius:2px;'
             f'padding:1px 5px;margin-right:5px;">'
             f'<section style="font-size:9px;color:#FFFFFF;line-height:1.5;'
             f'letter-spacing:0;">{it.get("badge", "")}</section></section>'
             ) if it.get("badge") else ""
        cells.append(
            f'<section style="display:inline-block;width:{100 / n:.3f}%;'
            f'vertical-align:top;box-sizing:border-box;padding:0 3px;">'
            f'<section style="background:#FFFFFF;border:1px solid {rgba(col, .20)};'
            f'padding:11px 4px 12px;">'
            f'<section style="display:flex;align-items:center;justify-content:center;'
            f'height:16px;">{b}'
            f'<section style="font-size:10px;color:{d["muted"]};line-height:1;">'
            f'{it.get("dow", "")}</section></section>'
            f'<section style="font-size:25px;font-weight:800;color:{col};'
            f'line-height:1.45;margin-top:4px;text-align:center;'
            f'font-family:Georgia,serif;">{it.get("day", "")}</section>'
            '</section></section>')
    return (f'<section style="padding:6px {d["pad"] - 3}px 4px;font-size:0;">'
            f'{"".join(cells)}</section>')


# ────────────────────────────────────────────────
# 8. 节奏零件：圆点 / 色板 / 英文小字 / 线中带字 / 胶带
# ────────────────────────────────────────────────

def dots(t: dict, n: int = 3, *, color: str = "", alpha: float = .55) -> str:
    d = _d(t)
    col = color or d["c"]
    one = (f'<section style="display:inline-block;width:5px;height:5px;'
           f'border-radius:50%;background:{rgba(col, alpha)};margin:0 4px;'
           f'vertical-align:middle;"></section>')
    return (f'<section style="text-align:center;padding:10px 0;font-size:0;">'
            f'{one * n}</section>')


def palette(t: dict, colors: list, *, size: int = 7) -> str:
    """一排小色点——杂志排版里用来"收气"的零件，成本极低但很显精致。"""
    ones = "".join(
        f'<section style="display:inline-block;width:{size}px;height:{size}px;'
        f'border-radius:50%;background:{c};margin:0 3px;vertical-align:middle;">'
        '</section>' for c in colors[:6])
    return (f'<section style="text-align:center;padding:6px 0;font-size:0;">'
            f'{ones}</section>')


def en_caption(t: dict, text: str, *, width: str = "76%") -> str:
    d = _d(t)
    return (f'<section style="padding:0 {d["pad"]}px 6px;text-align:center;">'
            f'<section style="display:inline-block;width:{width};font-size:9px;'
            f'color:{rgba(d["muted"], .9)};letter-spacing:.8px;line-height:1.9;'
            f'text-transform:uppercase;">{text}</section></section>')


def rule_label(t: dict, text: str, *, color: str = "") -> str:
    """—— 中秋节放假通知 ——。中间一个标签，两侧渐隐线。"""
    d = _d(t)
    col = color or d["c"]
    line = (f'<section style="display:inline-block;vertical-align:middle;'
            f'width:56px;height:1px;background:linear-gradient(90deg,'
            f'{rgba(col, 0)},{rgba(col, .5)});"></section>')
    line2 = (f'<section style="display:inline-block;vertical-align:middle;'
             f'width:56px;height:1px;background:linear-gradient(90deg,'
             f'{rgba(col, .5)},{rgba(col, 0)});"></section>')
    return (f'<section style="text-align:center;padding:16px 0 10px;font-size:0;">'
            f'{line}<section style="display:inline-block;margin:0 10px;'
            f'vertical-align:middle;font-size:13px;font-weight:700;color:{col};'
            f'letter-spacing:2px;">{text}</section>{line2}</section>')


def tape(t: dict, *, color: str = "#E9D27E", w: int = 54, h: int = 16,
         rot: float = -6) -> str:
    """
    胶带：半透明色块 + 两端锯齿感（用 1px 的虚线边框模拟撕口）。
    压在照片角上，是"手账风"最强的一眼识别物。
    """
    return (f'<section style="display:inline-block;width:{w}px;height:{h}px;'
            f'background:{rgba(color, .62)};'
            f'transform:rotate({rot}deg);-webkit-transform:rotate({rot}deg);'
            f'box-shadow:0 1px 3px rgba(0,0,0,.06);"></section>')


def brush_title(t: dict, title: str, sub: str = "", *, color: str = "") -> str:
    """
    手绘高亮条：底色用不规则圆角（50% 50% 45% 55% / 60% 40% 60% 40%），
    比纯矩形像"笔刷"。中秋/秋日两篇的章头都是这一路。
    """
    d = _d(t)
    col = color or d["c"]
    return (
        f'<section style="text-align:center;padding:18px {d["pad"]}px 8px;">'
        f'<section style="display:inline-block;background:{rgba(col, .18)};'
        f'border-radius:50% 50% 45% 55% / 60% 40% 60% 40%;'
        f'padding:5px 22px;">'
        f'<section style="font-size:16px;font-weight:700;color:{mix(col, "#000000", .35)};'
        f'letter-spacing:2.5px;line-height:1.7;">{title}</section></section>'
        + (f'<section style="font-size:10px;color:{d["muted"]};letter-spacing:2px;'
           f'margin-top:5px;">{sub}</section>' if sub else "")
        + '</section>'
    )


def paper(t: dict, *, texture: str = "grain") -> str:
    """
    纸底。纹理必须极淡（透明度 3~5%），否则长文里会显得脏。
    grain = 单向细纹；dot = 点阵；"" = 纯色。
    """
    d = _d(t)
    if texture == "grain":
        img = (f'repeating-linear-gradient(90deg,{rgba(d["ink"], .022)} 0 1px,'
               f'transparent 1px 3px)')
    elif texture == "dot":
        img = (f'radial-gradient({rgba(d["ink"], .05)} 1px,transparent 1px)')
    else:
        return d["bg"]
    return f'{d["bg"]} {img}'
