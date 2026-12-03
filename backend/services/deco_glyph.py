# -*- coding: utf-8 -*-
"""矢量花纹库（第 86 批）—— 用 SVG 画真图形，不再拿圆角 div 凑形状

为什么另起一层
--------------
第 85 批之前的花纹都是"CSS 拼几何"：圆角矩形当叶子、圆点当小花。
好处是绝对安全，坏处是**只能拼出最简的形**——枫叶拼不出来、雪花拼不出来、
缎带拼不出来，所以一篇里能放的"语言"就那么几种，用户一眼就觉得"单一"。

微信能活下来的矢量只有一种：**内联 `<svg>`**（`wechat_svg.py` 的轮播已经验证过：
`<style>` / `class` / `id` / `position:absolute` 会被剥，SVG 的几何属性不会）。
于是这里用 `<path>` 直接画：一片枫叶 14 个锚点、一片雪花 18 条支脉、
一条缎带 2 条贝塞尔——复杂度是上一版的一个数量级。

三条硬约束（照抄 wechat_svg 的经验）
------------------------------------
1. **不用 `<defs>` / `<clipPath>` / `<mask>` / `<style>`**：全靠 id 引用，
   微信保存时删 id 就全废。所有属性直接写在元素上。
2. **不用 `position:absolute`**：清洗器会剥，靠 `display:inline-block` + 负 margin 排版。
3. **每个 glyph 自带 viewBox 与固定比例**：`size` 只给宽度，高度按比例算，
   这样同一个 glyph 在封面（54px）和章头（14px）都长得一样。

配色
----
glyph 只吃两个颜色：`c`（主）与 `c2`（辅，默认按 35% 提亮）。
真正决定"这篇是秋天还是冬天"的是 `SETS`——一套花纹 + 一组配伍色。
"""
from __future__ import annotations

import hashlib
import math
import re

from services.wechat_components import rgba, tint

# ══════════════════════════════════════════════════════
# 一、图形本体
# ══════════════════════════════════════════════════════
# 每个函数：(c, c2) -> svg 内部标记。viewBox 默认 100×100。

def _maple(c: str, c2: str) -> str:
    """枫叶：**极坐标现算**五裂叶。

    以前手写 24 个顶点，出来是一颗十角星 —— 因为裂片和缺口半径差不多，
    视觉上没有"主裂"。这里让裂尖半径按 [顶 1.0, 上侧 .88, 下侧 .70] 递减、
    缺口压到 .42，叶形才有枫叶那种"中间一裂最长、两侧依次收短"的样子。
    """
    cx, cy = 50.0, 54.0
    # (角度°, 半径)。裂尖在 0/±52/±115，缺口夹在中间；底部两点收成叶基。
    spec = [(-150, .42), (-115, .70), (-84, .40), (-52, .86), (-26, .42),
            (0, .96), (26, .42), (52, .86), (84, .40), (115, .70), (150, .42)]
    coords = [f"{cx + 46 * r * math.sin(math.radians(a)):.1f},"
              f"{cy - 46 * r * math.cos(math.radians(a)):.1f}" for a, r in spec]
    d = "M" + " L".join(coords) + " Z"
    veins = "".join(
        f'<path d="M{cx} {cy + 6} L{cx + 40 * r * math.sin(math.radians(a)):.1f} '
        f'{cy - 40 * r * math.cos(math.radians(a)) + 6:.1f}" '
        f'stroke="{c2}" stroke-width="1.3" fill="none" opacity=".5"/>'
        for a, r in ((-115, .70), (-52, .86), (0, .96), (52, .86), (115, .70)))
    return (f'<path d="{d}" fill="{c}"/>{veins}'
            f'<rect x="48.8" y="74" width="2.6" height="22" rx="1.3" fill="{c}"/>')


def _ginkgo(c: str, c2: str) -> str:
    """银杏：扇形叶 + 顶心缺口 + 放射叶脉（银杏的灵魂是那道 V 形口）。"""
    d = ("M50 90 C41 74 24 62 16 42 C25 27 37 21 47 20 L50 36 L53 20 "
         "C63 21 75 27 84 42 C76 62 59 74 50 90 Z")
    veins = "".join(
        f'<path d="M50 84 L{16 + i * 11.4:.1f} {24 + abs(i - 3) * 5:.1f}" '
        f'stroke="{c2}" stroke-width="1.1" fill="none" opacity=".55"/>'
        for i in range(7))
    return (f'<path d="{d}" fill="{c}"/>{veins}'
            f'<rect x="48.7" y="84" width="2.6" height="13" rx="1.3" fill="{c2}"/>')


def _snow(c: str, c2: str) -> str:
    """雪花：六向主脉 + 每脉两级分叉（共 18 条）。"""
    seg = []
    for k in range(6):
        a = math.pi / 2 + k * math.pi / 3
        seg.append(f'<line x1="50" y1="50" x2="{50 + 42 * math.cos(a):.1f}" '
                   f'y2="{50 - 42 * math.sin(a):.1f}"/>')
        for t, ln in ((0.52, 13), (0.78, 10)):
            bx, by = 50 + 42 * t * math.cos(a), 50 - 42 * t * math.sin(a)
            for da in (0.62, -0.62):
                seg.append(f'<line x1="{bx:.1f}" y1="{by:.1f}" '
                           f'x2="{bx + ln * math.cos(a + da):.1f}" '
                           f'y2="{by - ln * math.sin(a + da):.1f}"/>')
    return (f'<g stroke="{c}" stroke-width="2.4" stroke-linecap="round" fill="none">'
            + "".join(seg) + '</g>'
            f'<circle cx="50" cy="50" r="4" fill="{c2}"/>')


def _pine(c: str, c2: str) -> str:
    """松枝：主枝 + 两侧成对的针叶簇（每簇两根，斜上生长）。

    上一版每侧只画一根长针，出来是"鱼骨"。松针是**一簇一簇**的，
    所以每节画 2 根短针、夹角 32°，越往枝梢越短。
    """
    out = [f'<path d="M50 6 L50 94" stroke="{c2}" stroke-width="2.2" '
           f'stroke-linecap="round"/>']
    for i in range(7):
        y = 18 + i * 10.5
        ln = 26 - i * 2.2
        for s in (-1, 1):
            for da in (14, 40):
                ex = 50 + s * ln * math.cos(math.radians(da))
                ey = y + ln * math.sin(math.radians(da))
                out.append(f'<line x1="50" y1="{y:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" '
                           f'stroke="{c}" stroke-width="2.3" stroke-linecap="round"/>')
    out.append(f'<circle cx="50" cy="8" r="2.6" fill="{c}"/>')
    return "".join(out)


def _plum(c: str, c2: str) -> str:
    """梅花：五瓣圆 + 花芯，一笔枝。"""
    p = "".join(
        f'<circle cx="{50 + 19 * math.cos(math.pi / 2 + k * 2 * math.pi / 5):.1f}" '
        f'cy="{50 - 19 * math.sin(math.pi / 2 + k * 2 * math.pi / 5):.1f}" '
        f'r="13" fill="{c}"/>' for k in range(5))
    return (f'<path d="M8 96 C34 88 44 70 50 50" stroke="{c2}" stroke-width="2.6" '
            f'fill="none" stroke-linecap="round"/>'
            f'{p}<circle cx="50" cy="50" r="6" fill="{tint(c, .55)}"/>')


def _cherry(c: str, c2: str) -> str:
    """樱花：五瓣带缺口的花瓣（花瓣用二次贝塞尔，比圆更像花）。"""
    out = []
    for k in range(5):
        a = 90 + k * 72
        out.append(f'<g transform="rotate({a} 50 50)">'
                   f'<path d="M50 50 C36 42 34 24 44 16 C47 13 53 13 56 16 '
                   f'C66 24 64 42 50 50 Z" fill="{c}"/>'
                   f'<path d="M50 18 L50 26" stroke="{tint(c, .78)}" stroke-width="2"/>'
                   f'</g>')
    return "".join(out) + f'<circle cx="50" cy="50" r="5" fill="{c2}"/>'


def _wheat(c: str, c2: str) -> str:
    """麦穗：中轴 + 两侧麦粒（斜椭圆），秋收/丰报用。"""
    out = [f'<path d="M50 96 L50 18" stroke="{c2}" stroke-width="2.2"/>']
    for i in range(6):
        y = 26 + i * 11
        for s in (-1, 1):
            out.append(f'<ellipse cx="{50 + s * 9}" cy="{y}" rx="7" ry="5.4" '
                       f'fill="{c}" transform="rotate({s * -26} {50 + s * 9} {y})"/>')
    out.append(f'<ellipse cx="50" cy="20" rx="6" ry="8" fill="{c}"/>')
    return "".join(out)


def _laurel(c: str, c2: str) -> str:
    """月桂：两条弧枝各挂 5 片叶，颁奖/成就用。"""
    out = []
    for s in (-1, 1):
        out.append(f'<path d="M50 92 C{50 + s * 30} 84 {50 + s * 42} 56 '
                   f'{50 + s * 34} 22" stroke="{c2}" stroke-width="2.2" fill="none"/>')
        for i in range(5):
            t = .18 + i * .17
            x = 50 + s * (34 * math.sin(t * 2.4))
            y = 92 - t * 68
            out.append(f'<ellipse cx="{x + s * 9:.1f}" cy="{y:.1f}" rx="9" ry="4.6" '
                       f'fill="{c}" transform="rotate({s * -34} {x + s * 9:.1f} {y:.1f})"/>')
    return "".join(out)


def _seal(c: str, c2: str) -> str:
    """印章：双线方框 + 回纹，文化/人文题材的落款。"""
    return (f'<rect x="10" y="14" width="80" height="72" rx="4" fill="none" '
            f'stroke="{c}" stroke-width="5"/>'
            f'<rect x="19" y="23" width="62" height="54" rx="2" fill="none" '
            f'stroke="{c}" stroke-width="1.6" opacity=".8"/>'
            f'<path d="M31 38 L31 62 M44 38 L44 62 M56 38 L56 62 M69 38 L69 62" '
            f'stroke="{c}" stroke-width="5" stroke-linecap="butt"/>'
            f'<path d="M28 50 L72 50" stroke="{tint(c, .55)}" stroke-width="2.2"/>')


def _ribbon(c: str, c2: str) -> str:
    """缎带横幅：中间牌 + 左右折角飘尾（尾巴要"折"进去才像缎带）。"""
    return (f'<path d="M24 26 L4 16 L10 46 L4 76 L24 66 Z" fill="{c2}"/>'
            f'<path d="M76 26 L96 16 L90 46 L96 76 L76 66 Z" fill="{c2}"/>'
            f'<rect x="20" y="24" width="60" height="44" fill="{c}"/>'
            f'<path d="M20 24 L80 24 M20 68 L80 68" stroke="{rgba("#FFFFFF", .45)}" '
            f'stroke-width="2"/>'
            f'<path d="M32 46 L68 46" stroke="{rgba("#FFFFFF", .7)}" stroke-width="3" '
            f'stroke-linecap="round"/>')


def _bunting(c: str, c2: str) -> str:
    """三角旗串：一条弧线挂 5 面旗。活动/庆典开场。"""
    out = [f'<path d="M4 18 C30 44 70 44 96 18" stroke="{c2}" stroke-width="2" fill="none"/>']
    for i, x in enumerate((14, 30, 46, 62, 78)):
        y = 27 + 10 * math.sin(math.pi * (x - 4) / 92)
        out.append(f'<path d="M{x} {y:.1f} L{x + 12} {y:.1f} L{x + 6} {y + 16:.1f} Z" '
                   f'fill="{c if i % 2 == 0 else c2}"/>')
    return "".join(out)


def _torn(c: str, c2: str) -> str:
    """撕纸边：横向锯齿条，手账/信笺用来收口。"""
    pts = " ".join(f"{i * 4},{(9 if i % 2 else 16) + (3 if i % 3 else 0)}"
                   for i in range(26))
    return (f'<polyline points="0,9 {pts} 100,9" fill="none" stroke="{c}" '
            f'stroke-width="2.4" stroke-linejoin="round" opacity=".55"/>')


def _bracket(c: str, c2: str) -> str:
    """四角括号：档案/报告里框住一块内容（不用 posیتion:absolute 也能框）。"""
    g = "".join([
        f'<path d="M6 26 L6 6 L26 6" stroke="{c}" stroke-width="3.4" fill="none"/>',
        f'<path d="M74 6 L94 6 L94 26" stroke="{c}" stroke-width="3.4" fill="none"/>',
        f'<path d="M94 74 L94 94 L74 94" stroke="{c}" stroke-width="3.4" fill="none"/>',
        f'<path d="M26 94 L6 94 L6 74" stroke="{c}" stroke-width="3.4" fill="none"/>',
    ])
    return g


def _sunburst(c: str, c2: str) -> str:
    """放射光：12 道长短相间的线，配圆形用。"""
    out = []
    for k in range(12):
        a = k * math.pi / 6
        r1, r2 = (26, 44) if k % 2 == 0 else (30, 38)
        out.append(f'<line x1="{50 + r1 * math.cos(a):.1f}" '
                   f'y1="{50 - r1 * math.sin(a):.1f}" '
                   f'x2="{50 + r2 * math.cos(a):.1f}" '
                   f'y2="{50 - r2 * math.sin(a):.1f}" '
                   f'stroke="{c}" stroke-width="2.6" stroke-linecap="round"/>')
    return "".join(out) + f'<circle cx="50" cy="50" r="17" fill="{c2}"/>'


def _mountain(c: str, c2: str) -> str:
    """远山三层：深浅递进，游记/纪实开篇。"""
    return (f'<path d="M0 88 L26 40 L44 66 L62 30 L100 88 Z" fill="{tint(c, .55)}"/>'
            f'<path d="M0 88 L22 58 L40 78 L58 54 L100 88 Z" fill="{c}"/>'
            f'<path d="M0 92 L100 92 L100 96 L0 96 Z" fill="{rgba(c, .35)}"/>')


def _waves(c: str, c2: str) -> str:
    """三叠水波：每条用两段贝塞尔，比直线有呼吸。"""
    out = []
    for i, y in enumerate((40, 58, 76)):
        op = .45 + i * .2
        out.append(f'<path d="M2 {y} C20 {y - 12} 36 {y + 12} 52 {y} '
                   f'C68 {y - 12} 84 {y + 12} 98 {y}" stroke="{c}" '
                   f'stroke-width="{3 - i * .4:.1f}" fill="none" opacity="{op:.2f}"/>')
    return "".join(out)


def _moon(c: str, c2: str) -> str:
    """月牙：外弧 + 内弧，不用 mask。"""
    return (f'<path d="M62 10 A42 42 0 1 0 62 92 A34 34 0 1 1 62 10 Z" fill="{c}"/>'
            f'<circle cx="76" cy="30" r="2.6" fill="{c2}"/>'
            f'<circle cx="84" cy="48" r="1.8" fill="{c2}"/>')


def _sparkle(c: str, c2: str) -> str:
    """四角星芒（大小各一颗）：任何题材都能点缀。"""
    def star(cx, cy, r, col, op=1):
        q = r * .26
        return (f'<path d="M{cx} {cy - r} Q{cx + q} {cy - q} {cx + r} {cy} '
                f'Q{cx + q} {cy + q} {cx} {cy + r} Q{cx - q} {cy + q} {cx - r} {cy} '
                f'Q{cx - q} {cy - q} {cx} {cy - r} Z" fill="{col}" opacity="{op}"/>')
    return star(50, 44, 30, c) + star(76, 74, 13, c2, .85)


def _molecule(c: str, c2: str) -> str:
    """分子结构：节点 + 键，科普/科技。"""
    pts = [(50, 20), (26, 40), (74, 40), (50, 62), (22, 78), (78, 78)]
    bonds = [(0, 1), (0, 2), (1, 3), (2, 3), (1, 4), (2, 5), (3, 4), (3, 5)]
    out = [f'<line x1="{pts[a][0]}" y1="{pts[a][1]}" x2="{pts[b][0]}" '
           f'y2="{pts[b][1]}" stroke="{c2}" stroke-width="2.2"/>' for a, b in bonds]
    out += [f'<circle cx="{x}" cy="{y}" r="{7 if i == 0 else 5}" fill="{c}"/>'
            for i, (x, y) in enumerate(pts)]
    return "".join(out)


def _hex(c: str, c2: str) -> str:
    """六边形框：科技/数据块；双重描边。"""
    def h(r, lw, col, op=1):
        p = " ".join(f"{50 + r * math.cos(math.pi / 6 + k * math.pi / 3):.1f},"
                     f"{50 - r * math.sin(math.pi / 6 + k * math.pi / 3):.1f}"
                     for k in range(6))
        return (f'<polygon points="{p}" fill="none" stroke="{col}" '
                f'stroke-width="{lw}" opacity="{op}"/>')
    return h(40, 3.4, c) + h(30, 1.4, c2, .9)


def _dots(c: str, c2: str) -> str:
    """点阵：5×5，可当底纹也可当分隔。"""
    return "".join(f'<circle cx="{18 + i * 16}" cy="{18 + j * 16}" r="2.6" '
                   f'fill="{c}" opacity="{.85 - (i + j) * .05:.2f}"/>'
                   for i in range(5) for j in range(5))


def _film(c: str, c2: str) -> str:
    """胶片条：两端齿孔 + 中缝。"""
    holes = "".join(f'<rect x="3" y="{8 + i * 14}" width="5" height="8" rx="1.5" fill="{c2}"/>'
                    for i in range(6))
    holes += "".join(f'<rect x="92" y="{8 + i * 14}" width="5" height="8" rx="1.5" fill="{c2}"/>'
                     for i in range(6))
    return (f'<rect x="10" y="6" width="80" height="88" rx="3" fill="none" '
            f'stroke="{c}" stroke-width="3"/>' + holes)


def _tape(c: str, c2: str) -> str:
    """胶带：斜纹条，手账的签名件。"""
    stripes = "".join(
        f'<path d="M{x} 30 L{x + 12} 30 L{x + 4} 70 L{x - 8} 70 Z" fill="{c2}" opacity=".5"/>'
        for x in range(6, 100, 16))
    return (f'<rect x="0" y="30" width="100" height="40" fill="{c}" opacity=".82"/>' + stripes
            + f'<path d="M0 30 L100 30 M0 70 L100 70" stroke="{rgba("#FFFFFF", .35)}" '
              f'stroke-width="1" stroke-dasharray="4 3"/>')


def _cloud(c: str, c2: str) -> str:
    """祥云：三段圆弧 + 一个回卷。"""
    return (f'<path d="M10 70 C10 56 24 50 32 58 C34 44 52 40 60 52 '
            f'C68 42 86 46 86 60 C94 62 94 72 86 74 L16 74 C10 74 10 74 10 70 Z" '
            f'fill="{c}" opacity=".9"/>'
            f'<path d="M26 74 C26 66 34 63 38 68" stroke="{c2}" stroke-width="2.2" fill="none"/>'
            f'<path d="M50 74 C50 64 60 61 64 67" stroke="{c2}" stroke-width="2.2" fill="none"/>')


def _arrow(c: str, c2: str) -> str:
    """虚线上扬箭头：趋势/复盘。"""
    return (f'<path d="M8 84 C32 84 34 52 54 46 C70 41 80 32 88 20" stroke="{c}" '
            f'stroke-width="3.4" fill="none" stroke-linecap="round" '
            f'stroke-dasharray="7 5"/>'
            f'<path d="M74 16 L90 18 L86 34" stroke="{c}" stroke-width="3.4" fill="none" '
            f'stroke-linecap="round" stroke-linejoin="round"/>'
            f'<circle cx="8" cy="84" r="3.4" fill="{c2}"/>')


def _leaf(c: str, c2: str) -> str:
    """单叶线描：斜向叶 + 主脉，最通用的一枚。"""
    return (f'<path d="M50 90 C18 74 14 40 32 20 C52 4 82 12 88 34 '
            f'C94 58 76 84 50 90 Z" fill="{c}" opacity=".92"/>'
            f'<path d="M50 88 C50 66 56 42 74 24" stroke="{c2}" stroke-width="2" fill="none"/>'
            f'<path d="M56 62 L44 54 M60 48 L50 41 M64 36 L56 30" stroke="{c2}" '
            f'stroke-width="1.4" fill="none" opacity=".8"/>')


def _quill(c: str, c2: str) -> str:
    """羽毛笔：书写/来信。"""
    return (f'<path d="M84 10 C60 16 34 38 26 68 L46 62 C64 54 78 34 84 10 Z" '
            f'fill="{c}"/>'
            f'<path d="M26 68 L16 88" stroke="{c2}" stroke-width="3" stroke-linecap="round"/>'
            f'<path d="M40 56 C48 44 58 34 72 24" stroke="{c2}" stroke-width="1.4" '
            f'fill="none" opacity=".8"/>')


def _frame(c: str, c2: str) -> str:
    """细线菱框：用来套住章节编号。"""
    return (f'<path d="M50 8 L92 50 L50 92 L8 50 Z" fill="none" stroke="{c}" '
            f'stroke-width="2.4"/>'
            f'<path d="M50 20 L80 50 L50 80 L20 50 Z" fill="none" stroke="{c2}" '
            f'stroke-width="1" opacity=".8"/>')


BODIES = {
    "maple": (_maple, (100, 100)), "ginkgo": (_ginkgo, (100, 100)),
    "snow": (_snow, (100, 100)), "pine": (_pine, (100, 100)),
    "plum": (_plum, (100, 100)), "cherry": (_cherry, (100, 100)),
    "wheat": (_wheat, (100, 100)), "laurel": (_laurel, (100, 100)),
    "seal": (_seal, (100, 100)), "ribbon": (_ribbon, (100, 100)),
    "bunting": (_bunting, (100, 100)), "torn": (_torn, (100, 22)),
    "bracket": (_bracket, (100, 100)), "sunburst": (_sunburst, (100, 100)),
    "mountain": (_mountain, (100, 96)), "waves": (_waves, (100, 100)),
    "moon": (_moon, (100, 100)), "sparkle": (_sparkle, (100, 100)),
    "molecule": (_molecule, (100, 92)), "hex": (_hex, (100, 100)),
    "dots": (_dots, (100, 100)), "film": (_film, (100, 100)),
    "tape": (_tape, (100, 100)), "cloud": (_cloud, (100, 100)),
    "arrow": (_arrow, (100, 100)), "leaf": (_leaf, (100, 100)),
    "quill": (_quill, (100, 100)), "frame": (_frame, (100, 100)),
}

NAMES = {
    "maple": "枫叶", "ginkgo": "银杏", "snow": "雪花", "pine": "松枝",
    "plum": "梅花", "cherry": "樱花", "wheat": "麦穗", "laurel": "月桂",
    "seal": "印章", "ribbon": "缎带", "bunting": "三角旗", "torn": "撕纸边",
    "bracket": "四角括号", "sunburst": "放射光", "mountain": "远山",
    "waves": "水波", "moon": "月牙", "sparkle": "星芒", "molecule": "分子",
    "hex": "六边框", "dots": "点阵", "film": "胶片", "tape": "胶带",
    "cloud": "祥云", "arrow": "箭头", "leaf": "叶", "quill": "羽毛笔",
    "frame": "菱框",
}


# ══════════════════════════════════════════════════════
# 二、出图
# ══════════════════════════════════════════════════════

def glyph(name: str, c: str, *, size: int = 40, c2: str = "",
          opacity: float = 1.0, rot: float = 0, style: str = "") -> str:
    """一个图形。size = 宽度（px），高度按 viewBox 比例算。

    返回 `display:inline-block` 的外壳 —— 微信会剥 `position:absolute`，
    所以所有摆位都靠 inline-block / 负 margin / text-align，不靠定位。
    """
    if name not in BODIES:
        return ""
    fn, (vw, vh) = BODIES[name]
    c2 = c2 or tint(c, .35)
    try:
        body = fn(c, c2)
    except Exception:
        return ""
    w = max(6, int(size))
    h = max(4, int(round(w * vh / vw)))
    tf = ""
    if rot:
        tf = (f"transform:rotate({rot}deg);-webkit-transform:rotate({rot}deg);")
    return (f'<section style="display:inline-block;vertical-align:middle;'
            f'width:{w}px;height:{h}px;line-height:0;font-size:0;'
            f'{"" if opacity >= 1 else f"opacity:{opacity};"}{tf}{style}">'
            f'<svg width="{w}" height="{h}" viewBox="0 0 {vw} {vh}" '
            f'xmlns="http://www.w3.org/2000/svg" style="display:block;">'
            f'{body}</svg></section>')


def row(names, c: str, *, size: int = 22, gap: int = 14, c2: str = "",
        opacity: float = 1.0, align: str = "center") -> str:
    """一排图形（花纹条）。同一篇里反复用它，才有一致的"语言"。"""
    if isinstance(names, str):
        names = [names]
    cells = []
    for i, n in enumerate(names):
        s = size if i % 2 == 0 else max(8, int(size * .78))
        cells.append(glyph(n, c, size=s, c2=c2, opacity=opacity))
        if i < len(names) - 1:
            cells.append(f'<section style="display:inline-block;width:{gap}px;'
                         f'line-height:0;">&nbsp;</section>')
    return (f'<section style="text-align:center;line-height:0;font-size:0;'
            f'white-space:nowrap;">{"".join(cells)}</section>')


def strip(name: str, c: str, *, w: int = 0, opacity: float = .55,
          c2: str = "", flip: bool = False) -> str:
    """通栏细花纹（撕纸边/水波/点阵这类横向件），铺满 100% 宽。"""
    if name not in BODIES:
        return ""
    fn, (vw, vh) = BODIES[name]
    c2 = c2 or tint(c, .35)
    return (f'<svg width="100%" height="{max(6, int(vh * (w or 6) / 40))}" '
            f'viewBox="0 0 {vw} {vh}" preserveAspectRatio="none" '
            f'xmlns="http://www.w3.org/2000/svg" style="display:block;'
            f'{"transform:scaleY(-1);" if flip else ""}opacity:{opacity};">'
            f'{fn(c, c2)}</svg>')


def corner_mark(c: str, *, size: int = 26, where: str = "tl") -> str:
    """角标：纯 CSS 两条线拼 L 形，给封面/卡片做"裁切角"的意思。"""
    t = max(2, int(size * .1))
    s = f"{size}px"
    top, left, bottom, right = where in "tl", where in ("tl", "bl"), \
        where in "bl", where in ("tr", "br")
    style = (f"display:inline-block;width:{s};height:{s};"
             f"border-top:{t}px solid {c};" if top else
             f"display:inline-block;width:{s};height:{s};")
    style = f"display:inline-block;width:{s};height:{s};"
    if top:
        style += f"border-top:{t}px solid {c};"
    if bottom:
        style += f"border-bottom:{t}px solid {c};"
    if left:
        style += f"border-left:{t}px solid {c};"
    if right:
        style += f"border-right:{t}px solid {c};"
    return f'<section style="{style}"></section>'


# ══════════════════════════════════════════════════════
# 三、花纹套（决定"这篇是秋天还是冬天"）
# ══════════════════════════════════════════════════════

SETS = {
    "autumn": {
        "label": "深秋", "pal": ["#B4451F", "#D9A02B", "#8A5A32"],
        "lead": "maple", "line": "wheat", "fill": ["ginkgo", "maple", "wheat"],
        "strip": "torn",
    },
    "winter": {
        "label": "冬日", "pal": ["#4F7691", "#9DB7C8", "#DCE7EF"],
        "lead": "snow", "line": "snow", "fill": ["snow", "pine", "moon"],
        "strip": "torn",
    },
    "spring": {
        "label": "春日", "pal": ["#D2708C", "#E8B6A0", "#8FAF7A"],
        "lead": "cherry", "line": "leaf", "fill": ["cherry", "plum", "leaf"],
        "strip": "torn",
    },
    "summer": {
        "label": "盛夏", "pal": ["#1F8A7A", "#E0A93B", "#8FC6D9"],
        "lead": "waves", "line": "waves", "fill": ["sunburst", "waves", "leaf"],
        "strip": "waves",
    },
    "science": {
        "label": "理性", "pal": ["#2C6480", "#7FA9BF", "#C6D8E2"],
        "lead": "molecule", "line": "dots", "fill": ["molecule", "hex", "frame"],
        "strip": "dots",
    },
    "culture": {
        "label": "人文", "pal": ["#8C3A2B", "#BE9455", "#E3D6BE"],
        "lead": "seal", "line": "cloud", "fill": ["plum", "cloud", "seal"],
        "strip": "torn",
    },
    "business": {
        "label": "商务", "pal": ["#1E3A5C", "#A8894E", "#CBD4DE"],
        "lead": "arrow", "line": "dots", "fill": ["sparkle", "hex", "arrow"],
        "strip": "dots",
    },
    "life": {
        "label": "生活", "pal": ["#C97B4E", "#9DAE93", "#EFE0CE"],
        "lead": "tape", "line": "leaf", "fill": ["leaf", "tape", "sparkle"],
        "strip": "torn",
    },
}

_KW = [
    (("秋", "枫", "银杏", "丰收", "十月", "十一月", "落叶", "凉"), ("autumn",)),
    (("冬", "雪", "寒", "十二月", "一月", "腊", "初雪", "平安夜", "圣诞"), ("winter",)),
    (("春", "樱", "花", "三月", "四月", "清明", "踏青", "新芽"), ("spring",)),
    (("夏", "暑", "六月", "七月", "毕业", "海", "荷"), ("summer",)),
    (("数学", "物理", "算法", "猜想", "科学", "原理", "模型", "量子", "定理", "黎曼"),
     ("science",)),
    (("文化", "历史", "人文", "非遗", "书法", "诗词", "传统", "故事"), ("culture",)),
    (("报告", "季度", "年度", "营收", "战略", "增长", "复盘", "数据", "商务"),
     ("business",)),
    (("生活", "手记", "随笔", "日常", "味道", "厨房", "旅行", "猫", "咖啡",
      "典礼", "开学", "迎新", "毕业", "大会", "活动", "庆典", "比赛", "社团"),
     ("life",)),
]


def set_for(title: str = "", seed: int = 0) -> str:
    """题材词优先，其次按标题哈希 —— 同一篇稳定，不同篇轮换。"""
    t = title or ""
    for words, sets in _KW:
        if any(w in t for w in words):
            return sets[0]
    order = ["autumn", "winter", "science", "life", "culture", "business",
             "spring", "summer"]
    base = seed or int(hashlib.md5((t or "x").encode("utf-8")).hexdigest()[:6], 16)
    return order[base % len(order)]


def apply(t: dict, plan: dict, *, seed: int = 0) -> str:
    """把花纹套挂到 tokens 上（`_gs` 套名 / `_gc` 三色 / `_gset` 套定义）。

    为什么挂在 tokens 上而不是各处现算：一篇里所有花纹必须同色同族，
    否则就是用户说的"一会儿这个一会儿那个"。
    """
    sid = str(plan.get("_glyphset") or "").strip()
    if sid not in SETS:
        sid = set_for(plan.get("title") or "", seed)
    t["_gs"] = sid
    t["_gset"] = SETS[sid]
    t["_gc"] = SETS[sid]["pal"]
    return sid


def colors(t: dict) -> tuple:
    """取这套花纹的三色，缺省回落主色。"""
    pal = t.get("_gc") or []
    accent = t.get("accent", "#333333")
    return (pal[0] if pal else accent,
            pal[1] if len(pal) > 1 else tint(accent, .4),
            pal[2] if len(pal) > 2 else tint(accent, .72))


def band(t: dict, kind: str = "lead", *, size: int = 22, opacity: float = .95) -> str:
    """章节头下面的花纹条：`lead` 单枚 / `line` 通行小件 / `trio` 三件。"""
    st = t.get("_gset") or SETS["life"]
    c0, c1, c2 = colors(t)
    if kind == "lead":
        return row([st["lead"]], c0, size=size, c2=c1, opacity=opacity)
    if kind == "trio":
        return row(st["fill"][:3], c0, size=max(10, size - 6), gap=18, c2=c1,
                   opacity=opacity)
    return row([st["line"], st["lead"], st["line"]], c0, size=max(8, size - 8),
               gap=10, c2=c1, opacity=opacity)


# ══════════════════════════════════════════════════════
# 四、外部矢量素材（第 86 批 · deco_fetch 采回来的 300+ 件）
# ══════════════════════════════════════════════════════
# 手画的 28 枚负责"签名图形"，外部集负责"数量和细节"。
# 外部件是标准 `<svg>`（`currentColor` 上色），这里读进来把颜色替换掉再内联 ——
# 不能拿 `<img src>` 引，那是死色，跟不上主题色。

_MAN = None
_SVG = {}


def _root():
    import os
    from pathlib import Path
    here = Path(__file__).resolve()
    return here.parents[2] / "data" / "deco_svg"


def manifest() -> dict:
    global _MAN
    if _MAN is not None:
        return _MAN
    import json
    p = _root() / "manifest.json"
    try:
        _MAN = json.load(open(p, encoding="utf-8")).get("items") or {}
    except Exception:
        _MAN = {}
    return _MAN


def find(cat: str = "", *, credit: bool = False, limit: int = 0) -> list:
    """按分类列素材 key。`credit=False` 时排除需要署名的 CC-BY 件。"""
    out = []
    for k, it in manifest().items():
        if cat and it.get("cat") != cat:
            continue
        if not credit and it.get("need_credit"):
            continue
        out.append(k)
    out.sort()
    return out[:limit] if limit else out


def lookup(name: str) -> str:
    """`maple-leaf` / `game-icons:maple-leaf` → 完整 key（找不到返回空）。"""
    man = manifest()
    if name in man:
        return name
    for k, it in man.items():
        if it.get("name") == name or it.get("base") == name:
            return k
    return ""


def asset(key: str, c: str, *, size: int = 40, opacity: float = 1.0,
          rot: float = 0, style: str = "") -> str:
    """内联一件外部矢量。`c` 直接替换 `currentColor`。"""
    key = lookup(key) or key
    it = manifest().get(key)
    if not it:
        return glyph(key, c, size=size, opacity=opacity, rot=rot, style=style)
    svg = _SVG.get(key)
    if svg is None:
        try:
            with open(_root() / it["file"], encoding="utf-8") as f:
                svg = f.read()
            _SVG[key] = svg
        except Exception:
            return ""
    vb = "0 0 24 24"
    m = re.search(r'viewBox="([^"]+)"', svg)
    if m:
        vb = m.group(1)
    parts = vb.split()
    try:
        vw, vh = float(parts[2]), float(parts[3])
    except Exception:
        vw = vh = 24.0
    body = re.sub(r"^[\s\S]*?<svg[^>]*>", "", svg)
    body = re.sub(r"</svg>\s*$", "", body)
    body = body.replace("currentColor", c)
    w = max(6, int(size))
    h = max(4, int(round(w * vh / vw)))
    tf = (f"transform:rotate({rot}deg);-webkit-transform:rotate({rot}deg);"
          if rot else "")
    return (f'<section style="display:inline-block;vertical-align:middle;'
            f'width:{w}px;height:{h}px;line-height:0;font-size:0;'
            f'{"" if opacity >= 1 else f"opacity:{opacity};"}{tf}{style}">'
            f'<svg width="{w}" height="{h}" viewBox="{vb}" '
            f'xmlns="http://www.w3.org/2000/svg" style="display:block;">'
            f'{body}</svg></section>')


def asset_row(keys, c: str, *, size: int = 22, gap: int = 12,
              opacity: float = 1.0) -> str:
    """一排外部素材（和 `row()` 一样用于花纹条）。"""
    cells = []
    for i, k in enumerate(keys):
        s = size if i % 2 == 0 else max(8, int(size * .8))
        cells.append(asset(k, c, size=s, opacity=opacity))
        if i < len(keys) - 1:
            cells.append(f'<section style="display:inline-block;width:{gap}px;'
                         f'line-height:0;">&nbsp;</section>')
    return (f'<section style="text-align:center;line-height:0;font-size:0;'
            f'white-space:nowrap;">{"".join(cells)}</section>')


def credit_line(keys) -> str:
    """用到 CC-BY 素材时的一行署名（微信里放在文末小字，不打断阅读）。"""
    man = manifest()
    names = set()
    for k in keys:
        it = man.get(lookup(k) or k)
        if it and it.get("need_credit"):
            names.add(f"{it['author']}（{it['license']}）")
    if not names:
        return ""
    return ("图形素材：" + "、".join(sorted(names)) + "，经 Iconify 取用")
