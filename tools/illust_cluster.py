# -*- coding: utf-8 -*-
"""把若干张抠好的透明元素拼成一张"落叶/花瓣撒落"风格图。

这一步是「一堆枫叶、每片都不一样」的解法：模型只负责单片，
位置/角度/大小/疏密交给代码，所以每片天然不同，也不会画歪。

用法:
  python tools/illust_cluster.py --dir data/illust/_alpha --match maple \
         --n 9 --w 1200 --h 640 --bg "#F7EFE3" --out data/illust/_demo_cluster.png
"""
import argparse
import glob
import math
import os
import random

from PIL import Image, ImageEnhance

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_sprites(pattern, limit=0):
    files = [f for f in sorted(glob.glob(pattern))
             if not os.path.basename(f).startswith("_")]
    if limit:
        files = files[:limit]
    return [Image.open(f).convert("RGBA") for f in files]


def _fits(x, y, w, h, W, H, pad):
    return (x - w / 2 >= pad and x + w / 2 <= W - pad and
            y - h / 2 >= pad and y + h / 2 <= H - pad)


def _grade(sp, sat=1.0, tint=None, amt=0.0):
    """把素材往目标色调上收一点：降饱和 + 极淡色洗，避免亮色元素跟底图打架。"""
    if sat != 1.0:
        sp = ImageEnhance.Color(sp).enhance(sat)
    if tint and amt > 0:
        r, g, b, a = sp.split()
        rgb = Image.merge("RGB", (r, g, b))
        wash = Image.new("RGB", sp.size, tint)
        rgb = Image.blend(rgb, wash, amt)
        sp = Image.merge("RGBA", (*rgb.split(), a))
    return sp


def place(canvas, sprites, seed=7, n=None, anchor_scale=(0.30, 0.40),
          small_scale=(0.14, 0.22), rot=(-45, 45), mode="scatter",
          margin=0.05, anchor_ratio=0.34, sat=1.0, tint=None, amt=0.0):
    """anchor_ratio: 其中多少片当"主叶"(大件)，其余当碎叶(小件)。"""
    W, H = canvas.size
    rnd = random.Random(seed)
    pick = sprites[:]
    rnd.shuffle(pick)
    n = n or len(pick)
    if not pick:
        return canvas
    pad = int(min(W, H) * margin)
    base = min(W, H)
    n_anchor = max(1, int(round(n * anchor_ratio)))

    # 先定尺寸，再定位置（避免大件占满导致小件无处落）
    sized = []
    for i in range(n):
        s = rnd.uniform(*anchor_scale) if i < n_anchor else rnd.uniform(*small_scale)
        tw = max(28, int((H if mode == "band" else base) * s))
        sp = pick[i % len(pick)]
        th = max(28, int(tw * sp.size[1] / sp.size[0]))
        sized.append((tw, th, sp))
    sized.sort(key=lambda t: -t[0])  # 大件先落位

    placed = []
    # 抖动网格 + 最远点优先：先保证整张画布都被覆盖，再靠尺寸差与旋转制造层次
    cols = max(1, int(round(math.sqrt(n * W / max(1, H)))))
    rows = max(1, math.ceil(n / cols))
    cells = [(c, r) for r in range(rows) for c in range(cols)]
    cw, ch = W / cols, H / rows
    used_centers = []

    # band：沿一条缓 S 曲线飘过去的"落叶带"，比均匀撒点更像设计过的构图
    band = []
    if mode == "band":
        for i in range(len(sized)):
            t = (i + 0.5) / len(sized)
            x = W * (0.04 + 0.92 * t) + rnd.uniform(-0.5, 0.5) * (W / max(1, len(sized))) * 0.7
            y = (H * 0.52 + math.sin(t * math.pi * 1.15 - 0.35) * H * 0.20
                 + rnd.uniform(-0.13, 0.13) * H)
            k = (0.80 + 0.50 * math.sin(math.pi * t) ** 0.9) * rnd.uniform(0.78, 1.22)
            band.append((x, y, k))

    for idx, (tw, th, sp) in enumerate(sized):
        if mode == "band":
            _, _, k = band[idx]
            tw = max(24, int(tw * k))
            th = max(24, int(tw * sp.size[1] / sp.size[0]))
        sp2 = _grade(sp, sat, tint, amt).resize((tw, th), Image.LANCZOS)
        if rnd.random() < 0.45:
            sp2 = sp2.transpose(Image.FLIP_LEFT_RIGHT)
        sp2 = sp2.rotate(rnd.uniform(*rot), expand=True, resample=Image.BICUBIC)
        sw, sh = sp2.size

        best = None
        for attempt in range(20):
            if mode == "band":
                bx, by, _ = band[idx]
                x = min(max(bx + rnd.uniform(-0.3, 0.3) * (W / max(1, len(sized))),
                            sw / 2), W - sw / 2)
                y = min(max(by + rnd.uniform(-0.3, 0.3) * sh, sh / 2), H - sh / 2)
            elif mode == "arc":
                t = rnd.uniform(0, 1)
                ang = math.pi * (0.05 + 0.9 * t)
                x = W * 0.5 + W * 0.44 * math.cos(ang)
                y = H * 0.60 - H * 0.52 * math.sin(ang)
            else:
                if used_centers:
                    # 选离已用格子最远的候选（加一点抖动，避免每张图都长一样）
                    scored = []
                    for (c, r) in cells:
                        cx, cy = (c + 0.5) * cw, (r + 0.5) * ch
                        d = min(math.hypot(cx - u[0], cy - u[1]) for u in used_centers)
                        scored.append((d, c, r))
                    scored.sort(reverse=True)
                    top = scored[:max(2, len(scored) // 3)]
                    d, c, r = top[rnd.randrange(len(top))]
                else:
                    c, r = cells[rnd.randrange(len(cells))]
                x = (c + 0.5) * cw + rnd.uniform(-0.40, 0.40) * cw
                y = (r + 0.5) * ch + rnd.uniform(-0.40, 0.40) * ch
                x = min(max(x, sw / 2), W - sw / 2)
                y = min(max(y, sh / 2), H - sh / 2)
            if _fits(x, y, sw, sh, W, H, pad):
                best = (x, y)
                break
        if best is None:
            best = (rnd.uniform(sw / 2, W - sw / 2), rnd.uniform(sh / 2, H - sh / 2))
        placed.append(best)
        used_centers.append(best)
        canvas.alpha_composite(sp2, (int(best[0] - sw / 2), int(best[1] - sh / 2)))
    return canvas


def build(pattern, n, w, h, bg, out, seed=7, mode="scatter",
          anchor_scale=(0.30, 0.40), small_scale=(0.14, 0.22)):
    sprites = load_sprites(pattern)
    if not sprites:
        raise SystemExit(f"no sprite matched: {pattern}")
    base = Image.new("RGBA", (w, h), bg)
    base = place(base, sprites, seed=seed, n=n, mode=mode,
                 anchor_scale=anchor_scale, small_scale=small_scale)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    base.convert("RGB").save(out, quality=95)
    return out


def build_from_files(files, n, w, h, bg, out, seed=7, mode="scatter",
                     anchor_scale=(0.30, 0.40), small_scale=(0.14, 0.22)):
    sprites = [Image.open(f).convert("RGBA") for f in files]
    if not sprites:
        raise SystemExit("no sprite")
    base = Image.new("RGBA", (w, h), bg)
    base = place(base, sprites, seed=seed, n=n, mode=mode,
                 anchor_scale=anchor_scale, small_scale=small_scale)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    base.convert("RGB").save(out, quality=95)
    return out


def pick_names(dirpath, names):
    files = [f for f in sorted(glob.glob(os.path.join(dirpath, "*.png")))
             if not os.path.basename(f).startswith("_")]
    out = []
    for nm in names:
        for f in files:
            if nm in os.path.basename(f):
                out.append(f)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dir", default="data/illust/_alpha")
    p.add_argument("--match", default="")
    p.add_argument("--names", default="", help="逗号分隔的关键词，按主题挑元素")
    p.add_argument("--n", type=int, default=9)
    p.add_argument("--w", type=int, default=1200)
    p.add_argument("--h", type=int, default=640)
    p.add_argument("--bg", default="#F7EFE3")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--mode", default="scatter", choices=["scatter", "arc"])
    p.add_argument("--out", default="data/illust/_demo_cluster.png")
    a = p.parse_args()
    if a.names:
        files = pick_names(os.path.join(ROOT, a.dir) if not os.path.isabs(a.dir) else a.dir,
                           [s.strip() for s in a.names.split(",") if s.strip()])
        out = build_from_files(files, a.n, a.w, a.h, a.bg, a.out, seed=a.seed, mode=a.mode)
    else:
        pat = os.path.join(a.dir, f"*{a.match}*.png") if a.match else os.path.join(a.dir, "*.png")
        out = build(pat, a.n, a.w, a.h, a.bg, a.out, seed=a.seed, mode=a.mode)
    print("wrote", out)


if __name__ == "__main__":
    main()


def palette_stats(img):
    """底图的色域上限：饱和度和明度各取分位，用来把外来元素"收"回同一区间。"""
    import numpy as np
    hsv = np.array(img.convert("HSV"))
    s = hsv[..., 1].astype(np.float32)
    v = hsv[..., 2].astype(np.float32)
    sel = s > 20
    s_col = s[sel] if sel.sum() > 50 else s.ravel()
    return {"s": float(np.percentile(s_col, 88)), "v": float(np.percentile(v, 96))}


def fit_palette(sp, stats, s_cap=None, v_cap=None):
    """把素材的饱和度/明度压到底图区间内，避免"荧光色贴在灰调底上"。"""
    import numpy as np
    hsv = np.array(sp.convert("HSV")).astype(np.float32)
    s, v = hsv[..., 1], hsv[..., 2]
    s_cap = s_cap if s_cap is not None else stats["s"]
    v_cap = v_cap if v_cap is not None else stats["v"]
    opaque = np.array(sp.split()[-1]) > 8
    if opaque.sum() < 50:
        return sp
    s_top = np.percentile(s[opaque], 92) or 1.0
    v_top = np.percentile(v[opaque], 92) or 1.0
    if s_top > s_cap:
        s = s * (s_cap / s_top)
    if v_top > v_cap:
        v = v * (v_cap / v_top)
    hsv[..., 1] = np.clip(s, 0, 255)
    hsv[..., 2] = np.clip(v, 0, 255)
    out = Image.fromarray(hsv.astype(np.uint8), "HSV").convert("RGBA")
    out.putalpha(sp.split()[-1])
    return out
