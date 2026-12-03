# -*- coding: utf-8 -*-
"""生成素材总览图（接触印相），用于人眼验收。

用法: python tools/illust_sheet.py [--src data/illust] [--cols 6] [--thumb 220] [--out x.png]
"""
import argparse
import glob
import math
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = r"C:\Windows\Fonts\msyh.ttc"


def font(sz):
    try:
        return ImageFont.truetype(FONT, sz)
    except Exception:
        return ImageFont.load_default()


def sheet(files, out, cols=6, thumb=220, label_h=26, bg=(250, 249, 247)):
    n = len(files)
    rows = math.ceil(n / cols)
    pad = 12
    W = cols * (thumb + pad) + pad
    H = rows * (thumb + label_h + pad) + pad + 40
    canvas = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(canvas)
    d.text((pad + 4, 10), f"{n} assets", fill=(60, 55, 50), font=font(20))
    f = font(13)
    for i, path in enumerate(files):
        r, c = divmod(i, cols)
        x = pad + c * (thumb + pad)
        y = 40 + r * (thumb + label_h + pad)
        try:
            im = Image.open(path).convert("RGB")
        except Exception:
            continue
        im.thumbnail((thumb, thumb), Image.LANCZOS)
        d.rectangle([x, y, x + thumb, y + thumb], fill=(255, 255, 255), outline=(228, 224, 218))
        canvas.paste(im, (x + (thumb - im.size[0]) // 2, y + (thumb - im.size[1]) // 2))
        name = os.path.splitext(os.path.basename(path))[0].replace("__", "/")
        d.text((x + 2, y + thumb + 4), name[:26], fill=(90, 84, 78), font=f)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    canvas.save(out)
    return out, canvas.size


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--src", default="data/illust")
    p.add_argument("--cols", type=int, default=6)
    p.add_argument("--thumb", type=int, default=220)
    p.add_argument("--out", default="data/illust/_sheet.png")
    a = p.parse_args()
    src = a.src if os.path.isabs(a.src) else os.path.join(ROOT, a.src)
    files = [f for f in sorted(glob.glob(os.path.join(src, "*.png")))
             if not os.path.basename(f).startswith("_")]
    out = a.out if os.path.isabs(a.out) else os.path.join(ROOT, a.out)
    print(sheet(files, out, a.cols, a.thumb))


if __name__ == "__main__":
    main()
