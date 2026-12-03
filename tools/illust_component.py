# -*- coding: utf-8 -*-
"""装饰组件：角花 / 引号 / 笔画下划线 / 荧光笔 / 胶带 / 细边框。

跟分割线一样，只做**不含文字**的装饰（文字交给 HTML，编辑改字才不用重出图），
输出透明 PNG，文章里当 <img> 用。

用法:
  python tools/illust_component.py                # 全部各一张 + 预览
  python tools/illust_component.py --name corner --color "#2F2A26"
"""
import argparse
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter

import illust_rule as R

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SS = 3


def _c(w, h):
    im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def comp_corner(w, h, color, accent, **kw):
    """四条短边线组成的角花（左上角），配一小枝。"""
    im, d = _canvas = _c(w, h)
    m, L = 24 * SS, min(w, h) * 0.42 * SS
    for (x0, y0, x1, y1) in ((m, m, m + L, m), (m, m, m, m + L)):
        d.line([(x0, y0), (x1, y1)], fill=(*color, 200), width=int(1.3 * SS))
    for (x0, y0, x1, y1) in ((m + 7 * SS, m + 7 * SS, m + L * 0.8, m + 7 * SS),
                             (m + 7 * SS, m + 7 * SS, m + 7 * SS, m + L * 0.8)):
        d.line([(x0, y0), (x1, y1)], fill=(*color, 110), width=int(0.9 * SS))
    sp = R._center(["leaf-spray", "flower-spray", "sparkle"], h, accent,
                   cat=kw.get("cat", ""), mono=False, ratio=0.40)
    if sp is not None:
        im.alpha_composite(sp, (int(m + L * 0.30), int(m + L * 0.30)))
    else:
        d.ellipse([m + L * 0.42 - 4 * SS, m + L * 0.42 - 4 * SS,
                   m + L * 0.42 + 4 * SS, m + L * 0.42 + 4 * SS], fill=accent)
    return im


def comp_quote(w, h, color, accent, **kw):
    """大引号：直接用衬线字体的字形，比手画弧稳。"""
    from PIL import ImageFont
    im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    glyph = kw.get("glyph", "\u201c")
    size = int(h * SS * 1.55)
    f = None
    for path in (r"C:\Windows\Fonts\georgia.ttf", r"C:\Windows\Fonts\times.ttf",
                 r"C:\Windows\Fonts\msyhbd.ttc"):
        try:
            f = ImageFont.truetype(path, size)
            break
        except Exception:
            continue
    if f is None:
        d.ellipse([20 * SS, 20 * SS, 70 * SS, 90 * SS], fill=accent)
        return im
    d.text((8 * SS, -int(size * 0.30)), glyph, font=f, fill=(*accent, 235))
    return im


def comp_underline(w, h, color, accent, **kw):
    """手写感下划线：粗细起伏 + 末端上挑。"""
    im, d = _c(w, h)
    y0 = h * SS * 0.52
    n = 200
    for i in range(n):
        t0, t1 = i / n, (i + 1) / n
        x0, x1 = (18 + (w - 36) * t0) * SS, (18 + (w - 36) * t1) * SS
        base = math.sin(t0 * math.pi * 0.92) * 7 * SS
        lift = max(0.0, t0 - 0.86) * 90 * SS
        yy0 = y0 + base - lift
        base1 = math.sin(t1 * math.pi * 0.92) * 7 * SS
        lift1 = max(0.0, t1 - 0.86) * 90 * SS
        yy1 = y0 + base1 - lift1
        thick = 1.2 + 4.6 * math.sin(math.pi * min(1, t0 * 1.12)) ** 0.7
        thick *= (1.0 - 0.55 * max(0.0, t0 - 0.7) / 0.3)
        d.line([(x0, yy0), (x1, yy1)], fill=(*accent, 240), width=max(1, int(thick * SS)))
    return im


def comp_highlight(w, h, color, accent, **kw):
    """荧光笔色块：中段等宽、两端快速收尖，压在文字下面。"""
    im, d = _c(w, h)
    y = h * SS * 0.55
    pts_top, pts_bot = [], []
    taper = 0.10
    for i in range(81):
        t = i / 80
        x = (14 + (w - 28) * t) * SS
        k = min(1.0, min(t, 1 - t) / taper)
        k = k * k * (3 - 2 * k)  # smoothstep，端头不生硬
        pts_top.append((x, y - 12 * SS * k))
        pts_bot.append((x, y + 10 * SS * k))
    d.polygon(pts_top + pts_bot[::-1], fill=(*accent, 118))
    return im


def comp_tape(w, h, color, accent, **kw):
    """一截和纸胶带：上下毛边 + 细斜纹（用蒙版裁，边缘不会漏块）。"""
    from PIL import ImageChops
    W, H = w * SS, h * SS
    rnd = random.Random(kw.get("seed", 9))
    top, bot = [], []
    step = 5
    for i in range(0, w + step, step):
        x = min(i, w) * SS
        top.append((x, (14 + rnd.uniform(-2.6, 2.6)) * SS))
        bot.append((x, (h - 14 + rnd.uniform(-2.6, 2.6)) * SS))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(top + bot[::-1], fill=255)

    body = Image.new("RGBA", (W, H), (*accent, 96))
    stripes = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ds = ImageDraw.Draw(stripes)
    for x in range(-H, W, 14 * SS):
        ds.line([(x, H), (x + H, 0)], fill=(*color, 16), width=int(3 * SS))
    body.alpha_composite(stripes)
    body.putalpha(ImageChops.multiply(body.getchannel("A"), mask))
    return body


def comp_frame(w, h, color, accent, **kw):
    """细双线边框 + 四角小方块，用来圈一段话。"""
    im, d = _c(w, h)
    m, g = 10 * SS, 6 * SS
    d.rectangle([m, m, w * SS - m, h * SS - m], outline=(*color, 160), width=int(1.2 * SS))
    d.rectangle([m + g, m + g, w * SS - m - g, h * SS - m - g], outline=(*color, 90), width=int(0.8 * SS))
    for (cx, cy) in ((m, m), (w * SS - m, m), (m, h * SS - m), (w * SS - m, h * SS - m)):
        r = 4 * SS
        d.rectangle([cx - r, cy - r, cx + r, cy + r], fill=accent)
    return im


def comp_spark(w, h, color, accent, **kw):
    """三颗星芒（素材优先），用在标题旁。"""
    im, d = _c(w, h)
    sp = R._center(["sparkle", "star", "sunburst"], h, accent, cat=kw.get("cat", ""),
                   ratio=0.9, seed=kw.get("seed", 1))
    if sp is None:
        for i, (sx, sy, s) in enumerate(((0.2, 0.6, 1.0), (0.5, 0.35, 1.3), (0.78, 0.62, 0.8))):
            cx, cy, r = w * SS * sx, h * SS * sy, 6 * SS * s
            d.polygon([(cx, cy - r), (cx + r * .3, cy - r * .3), (cx + r, cy),
                       (cx + r * .3, cy + r * .3), (cx, cy + r),
                       (cx - r * .3, cy + r * .3), (cx - r, cy),
                       (cx - r * .3, cy - r * .3)], fill=accent)
        return im
    for i, (sx, sy, k) in enumerate(((0.22, 0.62, 0.6), (0.5, 0.34, 1.0), (0.76, 0.64, 0.45))):
        s2 = sp.resize((max(1, int(sp.size[0] * k)), max(1, int(sp.size[1] * k))), Image.LANCZOS)
        im.alpha_composite(s2, (int(w * SS * sx - s2.size[0] / 2), int(h * SS * sy - s2.size[1] / 2)))
    return im


COMPS = {
    "corner": (comp_corner, 420, 420),
    "quote": (comp_quote, 260, 220),
    "underline": (comp_underline, 900, 90),
    "highlight": (comp_highlight, 900, 90),
    "tape": (comp_tape, 700, 150),
    "frame": (comp_frame, 900, 260),
    "spark": (comp_spark, 300, 200),
}


def render(name, color="#2F2A26", accent="#B4632F", w=None, h=None, **kw):
    fn, dw, dh = COMPS[name]
    w = w or dw
    h = h or dh
    im = fn(w, h, R._hex(color), R._hex(accent), **kw)
    return im.resize((w, h), Image.LANCZOS)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--name", default="")
    p.add_argument("--cat", default="")
    p.add_argument("--color", default="#2F2A26")
    p.add_argument("--accent", default="#B4632F")
    p.add_argument("--out-dir", default="data/illust/comps")
    a = p.parse_args()

    out_dir = a.out_dir if os.path.isabs(a.out_dir) else os.path.join(ROOT, a.out_dir)
    os.makedirs(out_dir, exist_ok=True)
    todo = [a.name] if a.name else list(COMPS)
    for nm in todo:
        im = render(nm, a.color, a.accent, cat=a.cat)
        im.save(os.path.join(out_dir, f"{nm}.png"))
        print("comp", nm, im.size)

    if not a.name:
        from PIL import ImageFont
        pad = 22
        cols = 3
        tiles = []
        for nm in todo:
            tiles.append((nm, Image.open(os.path.join(out_dir, f"{nm}.png")).convert("RGBA")))
        tw = max(t[1].size[0] for t in tiles) + pad * 2
        th = max(t[1].size[1] for t in tiles) + pad * 2 + 22
        rows = math.ceil(len(tiles) / cols)
        for bg, suffix in (((252, 250, 246), "light"), ((28, 27, 26), "dark")):
            sheet = Image.new("RGB", (tw * cols, th * rows + 40), bg)
            dd = ImageDraw.Draw(sheet)
            try:
                f = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 15)
            except Exception:
                f = None
            dd.text((pad, 12), f"components · {suffix}", fill=(140, 130, 120), font=f)
            for i, (nm, im) in enumerate(tiles):
                r, c = divmod(i, cols)
                x = c * tw + (tw - im.size[0]) // 2
                y = 40 + r * th + (th - 22 - im.size[1]) // 2
                sheet.paste(im, (x, y), im)
                dd.text((c * tw + pad, 40 + r * th + th - 24), nm, fill=(150, 140, 130), font=f)
            sheet.save(os.path.join(out_dir, f"_preview_{suffix}.png"))
        print("preview ok")


if __name__ == "__main__":
    main()
