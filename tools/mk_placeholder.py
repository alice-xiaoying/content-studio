# -*- coding: utf-8 -*-
"""照片站位图：虚线框 + 交叉线 + 建议尺寸，用来试排 / 做模板。

刻意不画假照片（不拿几何冒充照片）—— 站位图就该长得像站位图，
让人一眼知道"这里要换图"。
"""
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "illust", "_ph")
F = r"C:\Windows\Fonts\msyh.ttc"

SIZES = {
    "3x2": (1200, 800),
    "4x3": (1200, 900),
    "1x1": (1200, 1200),
    "2x3": (900, 1350),
    "16x9": (1400, 800),
}


def make(w, h, label=""):
    im = Image.new("RGB", (w, h), (238, 234, 226))
    d = ImageDraw.Draw(im)
    # 细斜纹（很淡，只作底）
    for i in range(-h, w, 26):
        d.line([(i, h), (i + h, 0)], fill=(233, 228, 219), width=1)
    # 虚线边框
    m = max(6, int(min(w, h) * 0.012))
    dash = max(10, int(min(w, h) * 0.022))
    col = (196, 188, 176)
    for x in range(m, w - m, dash * 2):
        d.line([(x, m), (min(x + dash, w - m), m)], fill=col, width=3)
        d.line([(x, h - m), (min(x + dash, w - m), h - m)], fill=col, width=3)
    for y in range(m, h - m, dash * 2):
        d.line([(m, y), (m, min(y + dash, h - m))], fill=col, width=3)
        d.line([(w - m, y), (w - m, min(y + dash, h - m))], fill=col, width=3)
    # 交叉对角线（比虚线更淡）
    d.line([(m, m), (w - m, h - m)], fill=(226, 220, 210), width=2)
    d.line([(w - m, m), (m, h - m)], fill=(226, 220, 210), width=2)
    # 中央一个小相框图标（线描，不是假照片）
    cx, cy = w // 2, h // 2 - int(h * 0.07)
    bw, bh = int(w * 0.10), int(w * 0.075)
    d.rounded_rectangle([cx - bw, cy - bh, cx + bw, cy + bh], radius=10,
                        outline=(176, 166, 152), width=4)
    d.ellipse([cx - bw // 2 - 6, cy - bh // 2 - 4, cx - bw // 2 + 10, cy - bh // 2 + 12],
              outline=(176, 166, 152), width=4)
    d.line([(cx - bw + 8, cy + bh - 10), (cx - 8, cy - 4), (cx + 14, cy + 16)],
           fill=(176, 166, 152), width=4)
    # 文字
    fs = max(14, int(min(w, h) * 0.035))
    try:
        f1 = ImageFont.truetype(F, fs)
        f2 = ImageFont.truetype(F, max(12, int(fs * 0.8)))
    except Exception:
        f1 = f2 = ImageFont.load_default()
    t1 = label or f"建议尺寸 {w} × {h}"
    t2 = "插图位 · 换成真图"
    ty = cy + bh + int(fs * 1.5)     # 从图标下沿往下排，不按比例猜
    for txt, fnt, dy, c in ((t1, f1, 0, (128, 120, 108)),
                            (t2, f2, int(fs * 1.7), (162, 154, 142))):
        bb = d.textbbox((0, 0), txt, font=fnt)
        d.text((cx - (bb[2] - bb[0]) / 2, ty + dy), txt, font=fnt, fill=c)
    return im


def main():
    os.makedirs(OUT, exist_ok=True)
    for k, (w, h) in SIZES.items():
        p = os.path.join(OUT, f"ph-{k}.png")
        make(w, h).save(p, optimize=True)
        print("->", p)


if __name__ == "__main__":
    main()
