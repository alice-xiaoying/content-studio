# -*- coding: utf-8 -*-
"""
装饰语汇（Decoration Vocabulary）
==================================

用户的诉求
----------
"骨架结构已经很好了，在这个骨架基础上对它进行修饰。"
"网上那些推文为什么好看，因为各个组件里面做了很多小图片——五角星、分割线、
 小花小草——做成小图片当组件一部分插进去，组合到一起。"

所以这一层的任务是：**在骨架之上铺装饰层**，让组件"有细节"。

微信的三条硬约束（决定技术路线）
--------------------------------
1. 内联 `<svg>` 会被微信编辑器过滤 → 不能用
2. `data:` URI 图片会被过滤 → 不能用
3. 外链 `<img src="https://...">` 可以，但必须是**公网可访问**地址

所以这里分两种装饰：
  A. **CSS 装饰**（`deco_*`）：用渐变/圆角/transform 画出来，微信 100% 支持，
     零外部依赖，立即可用。适合点阵、菱形、斜纹、波浪、锯齿、网格、角标。
  B. **PNG 素材**（`asset_*`）：真正的位图小图（五角星、小花、手绘分割线），
     需要放到公网可访问的目录（见 deco_assets.py + DECO_BASE_URL 配置）。

设计原则：装饰只加在"边缘与连接处"——
  章节头两侧、段落之间、图片上下、结尾落款处。
不要往正文中间塞装饰（会打断阅读）。
"""
from __future__ import annotations

import os

# 装饰素材的 URL 前缀。本地预览走 /uploads；上线前改成你的图床/CDN 地址。
DECO_BASE = os.environ.get("DECO_BASE_URL", "/uploads/deco")


def _hex_alpha(c: str, a: float) -> str:
    h = c.lstrip("#")
    if len(h) == 3:
        h = "".join(x * 2 for x in h)
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{a:g})"


# ════════════════════════════════════════════════
# A. CSS 装饰（零依赖）
# ════════════════════════════════════════════════

def dots(size: int = 4, gap: int = 12, color: str = "#000", alpha: float = 0.18,
         height: int = 10, align: str = "left") -> str:
    """点阵底纹／点线。用 radial-gradient 平铺，微信支持。"""
    return (
        f'<section style="height:{height}px;'
        f'background:radial-gradient(circle,{_hex_alpha(color, alpha)} 0 {size // 2}px,'
        f'transparent {size // 2}px) repeat-x;'
        f'background-size:{gap}px {height}px;'
        f'background-position:{align} center;"></section>'
    )


def diamond(color: str, size: int = 7, gap: int = 0) -> str:
    """小菱形（正方形旋转 45°）。用作分隔符、列表项符号、装饰点。"""
    m = f"margin:0 {gap}px;" if gap else ""
    return (f'<section style="width:{size}px;height:{size}px;background:{color};'
            f'transform:rotate(45deg);flex:0 0 {size}px;{m}"></section>')


def diamond_line(color: str, line_color: str, *, dash: bool = False) -> str:
    """
    装饰性分隔线：两侧细线 + 中央菱形（可带旁边两个小菱形）。

    这是"分割线小图"的 CSS 版 —— 参考图里那种"─◆─"的效果。
    """
    if dash:
        l = f'flex:1;height:0;border-top:1px dashed {line_color};'
    else:
        l = f'flex:1;height:1px;background:{line_color};'
    return (
        f'<section style="display:flex;align-items:center;">'
        f'<section style="{l}"></section>'
        f'<section style="flex:0 0 auto;display:flex;align-items:center;'
        f'margin:0 10px;">'
        f'{diamond(color, 4)}<section style="margin:0 5px;">{diamond(color, 7)}</section>'
        f'{diamond(color, 4)}</section>'
        f'<section style="{l}"></section>'
        f'</section>'
    )


def star_row(color: str, n: int = 3, size: int = 6, gap: int = 8) -> str:
    """
    一排小方块当"星点"（CSS 版）。真五角星见 asset_star()。
    用 rotate(45deg) 的方块 + 小圆点交替，比纯圆点更有节奏。
    """
    parts = []
    for i in range(n):
        if i:
            parts.append(f'<section style="width:{gap}px;"></section>')
        if i % 2 == 0:
            parts.append(diamond(color, size))
        else:
            parts.append(f'<section style="width:{size - 1}px;height:{size - 1}px;'
                         f'border-radius:50%;background:{color};flex:0 0 {size - 1}px;'
                         f'align-self:center;"></section>')
    return (f'<section style="display:flex;align-items:center;'
            f'justify-content:center;">{"".join(parts)}</section>')


def stripe(color: str, *, angle: int = 45, width: int = 6, alpha: float = 0.07,
           height: int = 40) -> str:
    """斜纹底纹。用 repeating-linear-gradient，微信支持。"""
    return (
        f'<section style="height:{height}px;'
        f'background:repeating-linear-gradient({angle}deg,'
        f'{_hex_alpha(color, alpha)} 0 {width}px,transparent {width}px {width * 2}px);"></section>'
    )


def grid(color: str, *, cell: int = 12, alpha: float = 0.06, height: int = 60) -> str:
    """细网格底纹（方格纸感）。两条 linear-gradient 叠加。"""
    c = _hex_alpha(color, alpha)
    return (
        f'<section style="height:{height}px;'
        f'background-image:linear-gradient({c} 1px,transparent 1px),'
        f'linear-gradient(90deg,{c} 1px,transparent 1px);'
        f'background-size:{cell}px {cell}px;"></section>'
    )


def wave_edge(color: str, *, height: int = 12, flip: bool = False) -> str:
    """波浪边（章节色带的上下沿）。用径向渐变平铺成扇贝形。"""
    rot = "transform:rotate(180deg);" if flip else ""
    r = height // 2
    return (
        f'<section style="height:{height}px;{rot}'
        f'background:radial-gradient(circle at 50% 100%,{color} 0 {r}px,transparent {r}px);'
        f'background-size:{height}px {height}px;'
        f'background-repeat:repeat-x;"></section>'
    )


def zigzag_edge(color: str, *, height: int = 10, flip: bool = False) -> str:
    """锯齿边（邮票/撕纸感）。用 conic-gradient 平铺三角。"""
    rot = "transform:rotate(180deg);" if flip else ""
    return (
        f'<section style="height:{height}px;{rot}'
        f'background:repeating-conic-gradient(from 45deg at 50% 100%,'
        f'{color} 0deg 90deg,transparent 90deg 180deg);'
        f'background-size:{height * 2}px {height}px;'
        f'background-repeat:repeat-x;"></section>'
    )


def corner_tri(color: str, *, size: int = 28, pos: str = "tr") -> str:
    """
    角落三角装饰（页面切角感）。

    用"border 造三角"的老技巧：宽高为 0，一条边透明。
    微信对 border 三角支持很好。
    """
    if pos == "tr":
        st = (f"border-top:{size}px solid {color};border-left:{size}px solid transparent;"
              f"margin-left:auto;")
    elif pos == "tl":
        st = f"border-top:{size}px solid {color};border-right:{size}px solid transparent;"
    elif pos == "br":
        st = (f"border-bottom:{size}px solid {color};border-left:{size}px solid transparent;"
              f"margin-left:auto;")
    else:  # bl
        st = f"border-bottom:{size}px solid {color};border-right:{size}px solid transparent;"
    return f'<section style="width:0;height:0;{st}"></section>'


def blob(color: str, *, size: int = 120, alpha: float = 0.12, radius: str = "") -> str:
    """
    不规则色块（"小花小草"那种有机形状的 CSS 近似）。

    用不对称 border-radius 造出水滴/叶片轮廓。微信支持。
    """
    r = radius or f"{size*0.62:.0f}px {size*0.38:.0f}px {size*0.55:.0f}px {size*0.45:.0f}px"
    return (f'<section style="width:{size}px;height:{size}px;'
            f'background:{_hex_alpha(color, alpha)};border-radius:{r};"></section>')


def leaf(color: str, *, size: int = 16, alpha: float = 0.5) -> str:
    """叶片（两角尖、两角圆的 border-radius 组合）。"""
    return (f'<section style="width:{size}px;height:{size * 1.6:.0f}px;'
            f'background:{_hex_alpha(color, alpha)};'
            f'border-radius:{size}px {size}px {size}px {size}px / '
            f'{size * 1.6:.0f}px {size * 1.6:.0f}px {size * 1.6:.0f}px '
            f'{size * 1.6:.0f}px;transform:rotate(-20deg);"></section>')


def ornament_h(color: str, line_color: str, *, w: int = 60) -> str:
    """横向装饰（左右各一条渐隐细线 + 中央小点），用于标题下方。"""
    fade_l = f"linear-gradient(90deg,transparent,{line_color})"
    fade_r = f"linear-gradient(90deg,{line_color},transparent)"
    return (
        f'<section style="display:flex;align-items:center;justify-content:center;">'
        f'<section style="width:{w}px;height:1px;background:{fade_l};"></section>'
        f'<section style="width:4px;height:4px;border-radius:50%;'
        f'background:{color};margin:0 8px;"></section>'
        f'<section style="width:{w}px;height:1px;background:{fade_r};"></section>'
        f'</section>'
    )


# ════════════════════════════════════════════════
# B. PNG 素材（需要公网地址，见 deco_assets.py）
# ════════════════════════════════════════════════

def asset(name: str, *, w: int = 0, h: int = 0, style: str = "") -> str:
    """
    插入一张装饰小图（PNG/SVG 都行，只要能公网访问）。

    name 不带扩展名时默认 .png，例如 asset("star") → /uploads/deco/star.png
    """
    fn = name if "." in name else name + ".png"
    url = f"{DECO_BASE}/{fn}"
    dims = ""
    if w:
        dims += f"width:{w}px;"
    if h:
        dims += f"height:{h}px;"
    return (f'<img src="{url}" style="{dims}display:block;border:0;{style}"/>')


def asset_inline(name: str, *, h: int = 14, style: str = "") -> str:
    """行内装饰小图（垂直居中，跟在文字后面）。"""
    return asset(name, h=h, style=f"display:inline-block;vertical-align:middle;{style}")


# 素材清单（deco_assets.py 会按这个生成）
ASSETS = {
    "star":        "五角星（实心，主色）",
    "star_line":   "五角星（描边，空心的）",
    "sparkle":     "四角闪光（十字星芒）",
    "leaf":        "小叶子",
    "flower":      "小花（五瓣）",
    "sprig":       "小枝（三片叶）",
    "divider_a":   "分割线 A（细线 + 中央菱形）",
    "divider_b":   "分割线 B（波浪 + 小圆点）",
    "divider_c":   "分割线 C（三点 + 渐隐线）",
    "arc":         "弧形装饰（半圆环）",
    "dot_grid":    "点阵方块",
    "ring":        "空心圆环",
    "corner":      "角落花饰",
    "arrow_right": "小箭头（列表引导）",
    "quote_mark":  "引号装饰（大号手写感）",
}