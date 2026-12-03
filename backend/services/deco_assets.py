# -*- coding: utf-8 -*-
"""
装饰素材生成器（PNG + 透明底）
================================

为什么用生成而不是切图：
  参考图里的小装饰大多嵌在手绘版式里，切出来带背景、质量差、颜色固定。
  而装饰零件的本质是"几何形状 + 一种颜色"——
  程序画可以做到：任意颜色、任意尺寸、完美透明、体积几 KB。

用户的比喻（齿轮拼装）在这里正好成立：
  每个形状是独立齿轮，按主题取色、按位置组合 → 每篇文章长得不一样。

用法：
  python -m services.deco_assets --gen "#018B71"     生成某一主色的一套
  或在代码里 build_set("#018B71", "#EDD5AF") 返回文件列表

形状（全部在 4x 超采样后缩小，边缘平滑）：
  star5 / star5_line / sparkle4 / flower5 / leaf / sprig
  divider_a / divider_b / divider_c / arc / ring / dotgrid
  corner / arrow / quote / tape
"""
from __future__ import annotations
import math
import os

from PIL import Image, ImageDraw

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))), "data", "uploads", "deco")

SS = 4          # 超采样倍数


def hex2rgb(h: str):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _canvas(w, h):
    return Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))


def _finish(im, w, h, name):
    os.makedirs(OUT_DIR, exist_ok=True)
    im = im.resize((w, h), Image.LANCZOS)
    p = os.path.join(OUT_DIR, name + ".png")
    im.save(p, optimize=True)
    return p


def _star_pts(cx, cy, r_out, r_in, n=5, rot=-math.pi / 2):
    pts = []
    for i in range(n * 2):
        r = r_out if i % 2 == 0 else r_in
        a = rot + i * math.pi / n
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def star5(color: str, size: int = 40, name: str = "star5"):
    """实心五角星。"""
    s = size
    im = _canvas(s, s)
    d = ImageDraw.Draw(im)
    c = s * SS / 2
    d.polygon(_star_pts(c, c, c * 0.96, c * 0.42), fill=hex2rgb(color) + (255,))
    return _finish(im, s, s, name)


def star5_line(color: str, size: int = 40, wid: float = 0.13, name: str = "star5_line"):
    """描边五角星（空心）。"""
    s = size
    im = _canvas(s, s)
    d = ImageDraw.Draw(im)
    c = s * SS / 2
    pts = _star_pts(c, c, c * 0.92, c * 0.40)
    d.polygon(pts, outline=hex2rgb(color) + (255,), width=max(1, int(s * SS * wid / 2)))
    return _finish(im, s, s, name)


def sparkle4(color: str, size: int = 40, name: str = "sparkle4"):
    """四角星芒（细长尖角，像闪光）。"""
    s = size
    im = _canvas(s, s)
    d = ImageDraw.Draw(im)
    c = s * SS / 2
    L, w = c * 0.98, c * 0.11
    pts = [(c, c - L), (c + w, c - w), (c + L, c), (c + w, c + w),
           (c, c + L), (c - w, c + w), (c - L, c), (c - w, c - w)]
    d.polygon(pts, fill=hex2rgb(color) + (255,))
    return _finish(im, s, s, name)


def flower5(color: str, size: int = 48, center: str = "", name: str = "flower5"):
    """五瓣小花（五个圆瓣 + 花心）。"""
    s = size
    im = _canvas(s, s)
    d = ImageDraw.Draw(im)
    c = s * SS / 2
    pr = c * 0.38          # 花瓣半径
    dist = c * 0.46        # 花瓣中心到花心距离
    for i in range(5):
        a = -math.pi / 2 + i * 2 * math.pi / 5
        px, py = c + dist * math.cos(a), c + dist * math.sin(a)
        d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=hex2rgb(color) + (255,))
    cc = hex2rgb(center) if center else (255, 255, 255)
    cr = c * 0.24
    d.ellipse([c - cr, c - cr, c + cr, c + cr], fill=cc + (255,))
    return _finish(im, s, s, name)


def leaf(color: str, w: int = 26, h: int = 44, rot: int = -18, name: str = "leaf"):
    """叶片（两条对称弧构成柳叶形），带中脉。"""
    W, H = w, h
    im = _canvas(W, H)
    d = ImageDraw.Draw(im)
    cw, ch = W * SS / 2, H * SS / 2
    pts = []
    for t in range(0, 181, 3):
        a = math.radians(t)
        pts.append((cw - cw * 0.92 * math.sin(a), ch - ch * 0.96 * math.cos(a)))
    for t in range(180, -1, -3):
        a = math.radians(t)
        pts.append((cw + cw * 0.92 * math.sin(a), ch - ch * 0.96 * math.cos(a)))
    d.polygon(pts, fill=hex2rgb(color) + (240,))
    # 中脉
    d.line([(cw, ch * 0.12), (cw, ch * 1.88)],
           fill=(255, 255, 255, 150), width=max(1, int(SS * 0.8)))
    im = im.rotate(rot, resample=Image.BICUBIC, expand=False)
    return _finish(im, W, H, name)


def sprig(color: str, w: int = 46, h: int = 54, name: str = "sprig"):
    """小枝：一根主茎 + 三片叶。"""
    W, H = w, h
    im = _canvas(W, H)
    d = ImageDraw.Draw(im)
    cx = W * SS / 2
    col = hex2rgb(color) + (255,)
    d.line([(cx, H * SS * 0.98), (cx, H * SS * 0.22)], fill=col,
           width=max(2, int(SS * 1.3)))
    for yy, side, sc in ((0.62, -1, 1.0), (0.44, 1, 0.9), (0.28, -1, 0.75)):
        ex = cx + side * W * SS * 0.30 * sc
        ey = H * SS * yy - H * SS * 0.10
        d.ellipse([ex - W * SS * 0.17 * sc, ey - H * SS * 0.10 * sc,
                   ex + W * SS * 0.17 * sc, ey + H * SS * 0.10 * sc], fill=col)
    return _finish(im, W, H, name)


def divider_a(color: str, w: int = 260, h: int = 20, name: str = "divider_a"):
    """分割线 A：两侧细线 + 中央实心菱形 + 两个小菱形。"""
    W, H = w, h
    im = _canvas(W, H)
    d = ImageDraw.Draw(im)
    cy = H * SS / 2
    col = hex2rgb(color) + (255,)
    thin = max(1, int(SS * 0.9))
    c = W * SS / 2
    d.line([(SS * 6, cy), (c - SS * 22, cy)], fill=col, width=thin)
    d.line([(c + SS * 22, cy), (W * SS - SS * 6, cy)], fill=col, width=thin)
    for dx, r in ((0, 6.5), (-15, 3.2), (15, 3.2)):
        x, y = c + dx * SS, cy
        rr = r * SS
        d.polygon([(x, y - rr), (x + rr, y), (x, y + rr), (x - rr, y)], fill=col)
    return _finish(im, W, H, name)


def divider_b(color: str, w: int = 260, h: int = 24, name: str = "divider_b"):
    """分割线 B：波浪线 + 三个圆点。"""
    W, H = w, h
    im = _canvas(W, H)
    d = ImageDraw.Draw(im)
    col = hex2rgb(color) + (255,)
    cy = H * SS * 0.5
    pts = [(x, cy + math.sin(x / (SS * 5.0)) * SS * 2.2) for x in range(SS * 8, W * SS - SS * 8, SS)]
    d.line(pts, fill=col, width=max(1, int(SS * 0.9)), joint="curve")
    for dx in (-10, 0, 10):
        r = SS * (3.4 if dx == 0 else 2.2)
        x = W * SS / 2 + dx * SS
        d.ellipse([x - r, cy - r, x + r, cy + r], fill=col)
    return _finish(im, W, H, name)


def divider_c(color: str, w: int = 240, h: int = 18, name: str = "divider_c"):
    """分割线 C：渐隐细线 + 中央小方块（最克制）。"""
    W, H = w, h
    im = _canvas(W, H)
    d = ImageDraw.Draw(im)
    cy = H * SS / 2
    base = hex2rgb(color)
    c = W * SS / 2
    for i in range(int(c - SS * 10)):
        a = int(255 * (i / max(1, c - SS * 10)) ** 1.6)
        x = SS * 6 + i
        d.line([(x, cy), (x, cy + max(1, int(SS * 0.8)))], fill=base + (a,))
        d.line([(W * SS - x, cy), (W * SS - x, cy + max(1, int(SS * 0.8)))], fill=base + (a,))
    sz = SS * 3.2
    d.rectangle([c - sz, cy - sz / 2, c + sz, cy + sz / 2], fill=base + (255,))
    return _finish(im, W, H, name)


def arc(color: str, size: int = 56, wid: int = 4, name: str = "arc"):
    """弧形（半圆环），做角落或标题旁的装饰。"""
    s = size
    im = _canvas(s, s)
    d = ImageDraw.Draw(im)
    c = hex2rgb(color) + (255,)
    d.arc([SS * 2, SS * 2, s * SS - SS * 2, s * SS - SS * 2],
          start=200, end=340, fill=c, width=max(1, int(wid * SS * 0.7)))
    return _finish(im, s, s, name)


def ring(color: str, size: int = 40, wid: float = 0.1, name: str = "ring"):
    """空心圆环。"""
    s = size
    im = _canvas(s, s)
    d = ImageDraw.Draw(im)
    w = max(1, int(s * SS * wid))
    d.ellipse([w, w, s * SS - w, s * SS - w],
              outline=hex2rgb(color) + (255,), width=w)
    return _finish(im, s, s, name)


def dotgrid(color: str, size: int = 48, n: int = 4, gap: float = 0.26,
            name: str = "dotgrid"):
    """点阵方块（n×n 小圆点）。"""
    s = size
    im = _canvas(s, s)
    d = ImageDraw.Draw(im)
    col = hex2rgb(color) + (200,)
    step = s * SS * gap
    o = (s * SS - step * (n - 1)) / 2
    r = max(1, int(s * SS * 0.045))
    for i in range(n):
        for j in range(n):
            x, y = o + i * step, o + j * step
            d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    return _finish(im, s, s, name)


def corner(color: str, size: int = 44, name: str = "corner"):
    """角落花饰（两条弧 + 一颗小点）。"""
    s = size
    im = _canvas(s, s)
    d = ImageDraw.Draw(im)
    col = hex2rgb(color) + (255,)
    w = max(1, int(SS * 1.4))
    d.arc([SS * 3, SS * 3, s * SS - SS * 2, s * SS - SS * 2],
          start=180, end=270, fill=col, width=w)
    d.arc([SS * 9, SS * 9, s * SS - SS * 1, s * SS - SS * 1],
          start=180, end=270, fill=col, width=max(1, w // 2))
    r = SS * 2.4
    d.ellipse([SS * 3 - r, SS * 3 - r, SS * 3 + r, SS * 3 + r], fill=col)
    return _finish(im, s, s, name)


def arrow(color: str, w: int = 26, h: int = 16, name: str = "arrow"):
    """小箭头（列表引导）。"""
    W, H = w, h
    im = _canvas(W, H)
    d = ImageDraw.Draw(im)
    col = hex2rgb(color) + (255,)
    cy = H * SS / 2
    lw = max(2, int(SS * 1.1))
    d.line([(SS, cy), (W * SS - SS * 4, cy)], fill=col, width=lw)
    d.line([(W * SS - SS * 10, cy - SS * 4), (W * SS - SS * 4, cy)],
           fill=col, width=lw)
    d.line([(W * SS - SS * 10, cy + SS * 4), (W * SS - SS * 4, cy)],
           fill=col, width=lw)
    return _finish(im, W, H, name)


def tape(color: str, w: int = 76, h: int = 26, name: str = "tape"):
    """胶带（半透明斜边纸条）。"""
    W, H = w, h
    im = _canvas(W, H)
    d = ImageDraw.Draw(im)
    c = hex2rgb(color)
    pts = [(SS * 4, SS * 3), (W * SS - SS * 4, SS * 3),
           (W * SS - SS * 9, H * SS - SS * 3), (SS * 9, H * SS - SS * 3)]
    d.polygon(pts, fill=c + (105,))
    return _finish(im, W, H, name)


# ──────────────────────────────────────────────
# 一套素材（同一主色）
# ──────────────────────────────────────────────

def build_set(accent: str, accent2: str = "", prefix: str = "") -> dict:
    """
    按主色生成一整套装饰。prefix 用于多套并存（每篇文章一套）。
    返回 {名称: 相对路径}
    """
    accent2 = accent2 or accent
    pre = (prefix + "_") if prefix else ""
    made = {}
    jobs = [
        ("star5",       lambda n: star5(accent, 40, n)),
        ("star5_line",  lambda n: star5_line(accent, 40, name=n)),
        ("sparkle4",    lambda n: sparkle4(accent, 40, n)),
        ("flower5",     lambda n: flower5(accent, 48, accent2, n)),
        ("leaf",        lambda n: leaf(accent, 26, 44, -18, n)),
        ("sprig",       lambda n: sprig(accent, 46, 54, n)),
        ("divider_a",   lambda n: divider_a(accent, 260, 20, n)),
        ("divider_b",   lambda n: divider_b(accent, 260, 24, n)),
        ("divider_c",   lambda n: divider_c(accent, 240, 18, n)),
        ("arc",         lambda n: arc(accent, 56, 4, n)),
        ("ring",        lambda n: ring(accent2, 40, 0.1, n)),
        ("dotgrid",     lambda n: dotgrid(accent, 48, 4, 0.26, n)),
        ("corner",      lambda n: corner(accent, 44, n)),
        ("arrow",       lambda n: arrow(accent, 26, 16, n)),
        ("tape",        lambda n: tape(accent2, 76, 26, n)),
    ]
    for name, fn in jobs:
        p = fn(pre + name)
        made[name] = os.path.basename(p)
    return made


if __name__ == "__main__":
    import sys
    accent = sys.argv[1] if len(sys.argv) > 1 else "#018B71"
    accent2 = sys.argv[2] if len(sys.argv) > 2 else "#EDD5AF"
    s = build_set(accent, accent2)
    print(f"生成 {len(s)} 个素材（主色 {accent}）→ {OUT_DIR}")
    tot = 0
    for k, v in s.items():
        kb = os.path.getsize(os.path.join(OUT_DIR, v)) / 1024
        tot += kb
        print(f"  {v:22s} {kb:6.1f} KB")
    print(f"合计 {tot:.0f} KB")