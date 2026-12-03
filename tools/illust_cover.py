# -*- coding: utf-8 -*-
"""底图 + 元素簇 合成封面（演示"底图差一口气"怎么补）。

模型只出两样东西：一张场景底图、若干单片元素。
构图由代码控制——元素簇只铺在指定的角/边，中间留白给标题。

用法:
  python tools/illust_cover.py --scene data/illust/秋季__autumn-scene-1.png \
      --names maple-a,maple-c,oak-a,ginkgo-a --w 1080 --h 1350 \
      --out data/illust/_demo_cover.png
"""
import argparse
import glob
import os

from PIL import Image

import illust_cluster as C

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _avg_color(img):
    small = img.convert("RGB").resize((1, 1), Image.LANCZOS)
    return small.getpixel((0, 0))


def compose(scene_path, sprite_files, w, h, out, regions=None, seed=31,
            sat=0.88, amt=0.10):
    """regions: [(x0,y0,x1,y1,n,anchor)] 相对比例坐标"""
    base = Image.open(scene_path).convert("RGB")
    sw, sh = base.size
    scale = max(w / sw, h / sh)
    base = base.resize((int(sw * scale + 0.5), int(sh * scale + 0.5)), Image.LANCZOS)
    left = (base.size[0] - w) // 2
    top = (base.size[1] - h) // 2
    base = base.crop((left, top, left + w, top + h)).convert("RGBA")
    tint = None
    stats = C.palette_stats(base)
    sprites = [C.fit_palette(Image.open(f).convert("RGBA"), stats) for f in sprite_files]
    regions = regions or [(0.0, 0.74, 0.34, 1.0, 4, True),
                          (0.66, 0.72, 1.0, 1.0, 4, True),
                          (0.70, 0.0, 1.0, 0.22, 2, False)]
    for i, (x0, y0, x1, y1, n, anchor) in enumerate(regions):
        rw, rh = int((x1 - x0) * w), int((y1 - y0) * h)
        if rw < 20 or rh < 20:
            continue
        sub = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
        cs = (0.40, 0.56) if anchor else (0.16, 0.26)
        ss = (0.14, 0.24) if anchor else (0.09, 0.15)
        sub = C.place(sub, sprites, seed=seed + i * 7, n=n,
                      anchor_scale=cs, small_scale=ss, rot=(-40, 40),
                      sat=sat, tint=tint, amt=amt)
        base.alpha_composite(sub, (int(x0 * w), int(y0 * h)))

    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    base.convert("RGB").save(out, quality=95)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--scene", required=True)
    p.add_argument("--names", default="")
    p.add_argument("--w", type=int, default=1080)
    p.add_argument("--h", type=int, default=1350)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    alpha_dir = os.path.join(ROOT, "data", "illust", "_alpha")
    files = C.pick_names(alpha_dir, [s.strip() for s in a.names.split(",") if s.strip()])
    scene = os.path.abspath(a.scene)
    print(compose(scene, files, a.w, a.h, a.out))


if __name__ == "__main__":
    main()
