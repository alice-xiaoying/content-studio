# -*- coding: utf-8 -*-
"""按题材各出一张总览图，便于逐组验收（24 组一次看完）。

用法:
  python tools/illust_cat_sheets.py                 # 全部题材，落 data/illust/_cats/<题材>.png
  python tools/illust_cat_sheets.py --cats 果蔬,厨房
  python tools/illust_cat_sheets.py --alpha         # 用抠好的透明素材（暗底，能看白边）
"""
import argparse
import json
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "illust")
OUT = os.path.join(SRC, "_cats")
FONT = r"C:\Windows\Fonts\msyh.ttc"


def font(sz):
    try:
        return ImageFont.truetype(FONT, sz)
    except Exception:
        return ImageFont.load_default()


def sheet(files, out, cols=8, thumb=170, dark=False):
    rows = (len(files) + cols - 1) // cols
    pad, label = 10, 24
    W = cols * (thumb + pad) + pad
    H = rows * (thumb + label + pad) + pad + 34
    bg = (44, 48, 56) if dark else (250, 249, 247)
    canvas = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(canvas)
    fg = (235, 235, 235) if dark else (60, 55, 50)
    d.text((pad + 2, 8), f"{len(files)} assets", fill=fg, font=font(18))
    f = font(12)
    for i, p in enumerate(files):
        r, c = divmod(i, cols)
        x = pad + c * (thumb + pad)
        y = 34 + r * (thumb + label + pad)
        try:
            im = Image.open(p).convert("RGBA")
        except Exception:
            continue
        im.thumbnail((thumb, thumb), Image.LANCZOS)
        tile = Image.new("RGBA", (thumb, thumb), (0, 0, 0, 0))
        tile.alpha_composite(im, ((thumb - im.size[0]) // 2, (thumb - im.size[1]) // 2))
        canvas.paste(tile, (x, y), tile)
        name = os.path.splitext(os.path.basename(p))[0].replace("__", "/")
        d.text((x + 2, y + thumb + 4), name[:26], fill=fg, font=f)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    canvas.save(out)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cats", default="")
    p.add_argument("--alpha", action="store_true")
    p.add_argument("--cols", type=int, default=8)
    p.add_argument("--thumb", type=int, default=170)
    a = p.parse_args()
    idx = json.load(open(os.path.join(SRC, "index.json"), encoding="utf-8"))
    cats = [c.strip() for c in a.cats.split(",") if c.strip()] or list(idx["cats"].keys())
    for cat in cats:
        items = idx["cats"].get(cat, {}).get("items", [])
        key = "alpha" if a.alpha else "file"
        files = [os.path.join(ROOT, it[key]) for it in items if it.get(key)]
        files = [f for f in files if os.path.exists(f)]
        if not files:
            print("skip", cat)
            continue
        out = os.path.join(OUT, f"{cat}.png")
        sheet(sorted(files), out, a.cols, a.thumb, dark=a.alpha)
        print(f"{cat:6s} {len(files):4d} -> {out}")


if __name__ == "__main__":
    main()
