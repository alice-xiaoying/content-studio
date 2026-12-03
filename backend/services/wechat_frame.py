# -*- coding: utf-8 -*-
"""框纸（第 71 批）—— 图片的"底色 / 框"与"瘦文字框"

为什么要单开一个模块
--------------------
之前所有照片都走 `mount()`：9px 白边 + 投影 + 8/10px 图注内边距。
那是拍立得，不是推文。真实推文里 90% 的照片是**贴边的**：

    原文（秀米 WINTER 那块）            之前的产出
    ┌─ 1px 细线 ─────────┐              ╭──────────────╮
    │┌──────────────────┐│              │  ████  ← 9px 白边
    ││   照片（满格）    ││   对比       │  照片被缩成小块
    │└──────────────────┘│              │  外加一圈投影
    └────────────────────┘              ╰──────────────╯

所以这里把"框"拆成六种，全部**瘦**：最深的一档也只有 6px，细线那档 0 留白。

    名称      视觉                              典型出处
    hair     1px 细线，零留白                    秀米/135 最常用
    double   外框 1px + 3px 空隙 + 内框 1px        "外框套内框"，印刷品感
    mat      5px 色纸（图片底色）                  杂志、画册
    offset   右侧/下侧 6px 色条（错位底色）         日杂、小红书
    board    6px 卡纸 + 22px 下沿（放图注）         相纸、装裱
    none     光板，只给 2px 圆角                  信息图

以及 `tbox()`：文字占的框要更瘦 —— 1px 线 + 9/12px 内边距，
不用 14~16px（那是卡片，不是引文框）。

工程红线（与 64/70 批一致）
--------------------------
· 只用内联 style；不用 position:absolute；不用 flex gap。
· 颜色全部从主题派生，不写死。
"""
from services import wechat_components as WC
from services import wechat_mag as M


def _d(t: dict) -> dict:
    # 组件库的 dd() 返回 D 对象（属性访问），这里统一成 dict 方便拼字符串
    D = WC.dd(t)
    return {"c": D.c, "bg": D.bg, "ink": D.ink, "muted": D.muted,
            "hair": D.hair, "line": D.line, "pad": D.pad,
            "tinted": D.tinted, "soft": D.soft, "pale": D.pale}


# ────────────────────────────────────────────────
# 1. 框：把任意 HTML 包进一副"瘦框"
# ────────────────────────────────────────────────

KINDS = ("hair", "double", "mat", "offset", "board", "sleeve", "none")
# 每种框吃掉的净宽（border*2 + padding*2），算高度时要从可用宽度里扣掉
_INSET = {"hair": 2, "double": 8, "mat": 10, "offset": 6, "board": 12,
          "sleeve": 18, "none": 0}


def wrap(t: dict, inner: str, *, kind: str = "hair", color: str = "",
         caption: str = "", meta: str = "") -> str:
    """
    给一段内容套框。inner 一般是照片，也可以是 SVG 轮播。

    caption/meta 只在 board（下沿卡纸）里放在框内，
    其余情况交给调用方的瘦图注，避免"框里再套一层说明条"变胖。
    """
    d = _d(t)
    c = color or d["c"]
    kind = kind if kind in KINDS else "hair"

    if kind == "none":
        return f'<section style="font-size:0;border-radius:2px;overflow:hidden;">{inner}</section>'

    if kind == "hair":
        # 最常用：照片顶到线，只有 1px。原文里 80% 的图是这样。
        return (f'<section style="border:1px solid {d["hair"]};'
                f'font-size:0;">{inner}</section>')

    if kind == "double":
        # 外框套内框：两条 1px，中间 3px 空隙。像画册里的"图版线"。
        line_out = M.mix(c, d["bg"], .58)
        line_in = M.mix(c, d["bg"], .74)
        return (f'<section style="border:1px solid {line_out};padding:3px;'
                f'font-size:0;">'
                f'<section style="border:1px solid {line_in};font-size:0;">'
                f'{inner}</section></section>')

    if kind == "mat":
        # 色纸：5px，不描边。颜色默认取主题色的一层薄染，看起来像"纸"。
        mat = M.mix(c, "#FFFFFF", .86) if not d["tinted"] else M.mix(c, "#FFFFFF", .80)
        return (f'<section style="background:{mat};padding:5px;font-size:0;">'
                f'{inner}</section>')

    if kind == "sleeve":
        # 套袖（第 74 批）：对标参考长图的「绿框 + 米黄内衬 + 照片」。
        # ★ 两层都是**背景 + padding**，不是 border —— 用户说的"背景也是
        #   组件一层层套出来的"就是这种做法。
        outer = M.mix(c, "#000000", .12)       # 中深主色，不是荧光原色
        lining = M.mix(c, "#FFFFFF", .88)      # 浅主色内衬（米黄位）
        return (f'<section style="background:{outer};padding:5px;font-size:0;">'
                f'<section style="background:{lining};padding:4px;font-size:0;">'
                f'{inner}</section></section>')

    if kind == "offset":
        # 错位底色：右/下各 6px 色条。等价于一块色纸垫在照片右下角，
        # 但用的是 border，不需要 absolute，微信里不会错位。
        mat = M.mix(c, "#FFFFFF", .78)
        return (f'<section style="border-right:6px solid {mat};'
                f'border-bottom:6px solid {mat};font-size:0;">{inner}</section>')

    # board：上/左右 6px，下沿 22px 装裱留白，图注压在留白里
    body = f'<section style="background:#FFFFFF;padding:6px 6px 0;font-size:0;">{inner}'
    body += '<section style="height:22px;line-height:22px;font-size:0;"></section>'
    if caption or meta:
        body += ('<section style="display:flex;align-items:center;'
                 'justify-content:space-between;height:22px;margin-top:-22px;'
                 'padding:0 6px;">'
                 f'<section style="font-size:9px;letter-spacing:1.6px;'
                 f'color:{d["muted"]};line-height:22px;">{caption}</section>'
                 f'<section style="font-size:9px;letter-spacing:1px;'
                 f'color:{M.mix(c, d["bg"], .55)};line-height:22px;">{meta}</section>'
                 '</section>')
    body += '</section>'
    return (f'<section style="background:{M.mix(c, d["bg"], .82)};padding:0;">'
            f'{body}</section>')


# ────────────────────────────────────────────────
# 2. 带框照片
# ────────────────────────────────────────────────

def frame(t: dict, src: str, *, kind: str = "hair", ratio: str = "4:3",
          color: str = "", h: int = 0, caption: str = "", meta: str = "",
          crop: bool = True, label: str = "此处插入图片",
          pad: int | None = None) -> str:
    """
    照片 + 框。h=0 时按 ratio + 框的净宽算高度（不靠 aspect-ratio，
    因为框的 border/padding 会把可用宽度改掉，百分比会差几像素）。

    ⚠️ 必须走 WC.pic()：mag 的 _pic() 不判占位符，
    传 `【插图3】` 进去会渲染成一张破图（src 就是那串方括号）。
    """
    d = _d(t)
    px = d["pad"] if pad is None else pad
    inset = _INSET.get(kind, 2)
    if h:
        height = h
    else:
        rw, rh = (ratio.split(":") + ["1"])[:2] if ":" in (ratio or "") else ("4", "3")
        inner = max(120, 640 - 2 * px - inset)
        height = int(round(inner * float(rh) / float(rw)))
    img = WC.pic(t, src, ratio=ratio, height=(height if crop else 0), label=label)
    body = wrap(t, img, kind=kind, color=color, caption=caption, meta=meta)
    return f'<section style="padding:10px {px}px 4px;">{body}</section>'


# ────────────────────────────────────────────────
# 3. 瘦文字框
# ────────────────────────────────────────────────

def tbox(t: dict, text: str, *, label: str = "", kind: str = "hair",
         color: str = "", align: str = "left", size: int = 13) -> str:
    """
    文字框。三档，都比卡片瘦：
      hair  1px 细线 + 9/12px 内边距（默认，最像原文）
      tint  浅底无描边 + 10/12px
      rule  左侧 2px 实色竖线 + 上下 6px（引文、编者按）
    """
    d = _d(t)
    c = color or d["c"]
    head = (f'<section style="font-size:9px;letter-spacing:2.4px;'
            f'line-height:1.6;color:{M.mix(c, d["bg"], .30)};'
            f'margin-bottom:6px;">{label}</section>' if label else "")
    body = (f'<section style="font-size:{size}px;line-height:1.9;'
            f'color:{d["ink"]};letter-spacing:.4px;text-align:{align};">{text}</section>')

    if kind == "rule":
        return (f'<section style="padding:6px 0 6px 12px;'
                f'border-left:2px solid {c};">{head}{body}</section>')
    if kind == "tint":
        return (f'<section style="background:{M.mix(c, d["bg"], .94)};'
                f'padding:10px 12px;">{head}{body}</section>')
    return (f'<section style="border:1px solid {d["hair"]};padding:9px 12px;">'
            f'{head}{body}</section>')


# ────────────────────────────────────────────────
# 4. 瘦图注（照片下面那一行，两档）
# ────────────────────────────────────────────────

def cap(t: dict, text: str, *, meta: str = "", align: str = "left",
        rule: bool = False, pad: int | None = None) -> str:
    """
    图注。之前 12px + 10px 上边距，一多就与照片抢视线；
    真实推文里是 9~10px、字距拉到 1.6px，几乎无色。
    rule=True 时上方加一条 1px 短线（画册做法）。
    """
    d = _d(t)
    px = d["pad"] if pad is None else pad
    if not text and not meta:
        return ""
    line = (f'<section style="height:1px;background:{d["hair"]};'
            f'width:38px;margin:0 0 6px;"></section>' if rule else "")
    return (f'<section style="padding:6px {px}px 0;">{line}'
            f'<section style="display:flex;align-items:baseline;'
            f'justify-content:{"center" if align == "center" else "space-between"};">'
            f'<section style="font-size:9px;letter-spacing:1.6px;line-height:1.9;'
            f'color:{d["muted"]};flex:1;">{text}</section>'
            + (f'<section style="font-size:9px;letter-spacing:1px;'
               f'color:{M.mix(d["c"], d["bg"], .55)};padding-left:8px;">{meta}</section>'
               if meta else "")
            + '</section></section>')
