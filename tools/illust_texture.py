# -*- coding: utf-8 -*-
"""底纹/背景素材：纯代码生成（PIL + numpy），不占模型。

六族：
  paper  纸基（宣纸/牛皮纸/米白/灰蓝/淡粉/墨绿…）带纤维、云斑、边缘微暗
  ink    水墨晕染（有色墨团在纸上扩散，边缘毛糙、深浅叠加）
  grid   格子纸（方格/点阵/横线/康奈尔，蓝灰绿三色）
  grad   渐变（线性/对角/径向/双光晕，多套主题色）
  brush  笔触墨迹（带 alpha，可叠在任何底上）
  grain  噪点磨砂（带 alpha）

用法:
  python tools/illust_texture.py --all                 # 全量重出
  python tools/illust_texture.py --kind ink --hue 橙   # 只出某一族
  python tools/illust_texture.py --all --sheet         # 出对照图

尺寸约定：横版 1400x900（封面/横幅），竖版 900x1200（长图底）。
"""
import argparse
import json
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "illust", "tex")
LAND = (1400, 900)
PORT = (900, 1200)

# 纸基色（米白系 / 冷调 / 暖调）
PAPERS = {
    "xuan": (247, 243, 234),      # 宣纸
    "oat": (243, 236, 222),       # 米色
    "kraft": (214, 190, 158),     # 牛皮
    "recycle": (232, 229, 220),   # 再生纸
    "sage": (232, 238, 231),      # 淡青
    "blush": (246, 235, 233),     # 淡粉
    "mist": (231, 236, 242),      # 灰蓝
    "ink": (34, 34, 36),          # 墨底
}

HUES = {
    "橙": (219, 122, 57),
    "朱红": (196, 74, 58),
    "墨绿": (74, 112, 86),
    "靛蓝": (58, 88, 138),
    "紫": (126, 92, 140),
    "茶": (128, 100, 68),
    "青": (66, 130, 128),
    "灰": (96, 96, 100),
    "黄": (206, 164, 62),
    "粉": (198, 130, 132),
}


# ---------------------------------------------------------------- 噪声工具
def value_noise(w, h, cells, octaves=4, persistence=0.55, seed=0):
    """多倍频值噪声，返回 0..1 的 float32。"""
    rnd = np.random.RandomState(seed)
    out = np.zeros((h, w), np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cw = max(2, int(cells * (2 ** o)))
        ch = max(2, int(cells * (2 ** o) * h / max(1, w)))
        grid = rnd.rand(ch, cw).astype(np.float32) * 2 - 1
        layer = np.array(Image.fromarray(((grid * 0.5 + 0.5) * 255).astype(np.uint8))
                         .resize((w, h), Image.BICUBIC), np.float32) / 255.0
        out += (layer * 2 - 1) * amp
        total += amp
        amp *= persistence
    out /= max(1e-6, total)
    return np.clip(out * 0.5 + 0.5, 0, 1)


def fiber(w, h, seed=0, strength=7.0):
    """横向纤维：细噪声沿 x 方向拉长。"""
    n = np.random.RandomState(seed).randn(h, w).astype(np.float32)
    n = np.array(Image.fromarray(((n * 0.25 + 0.5) * 255).astype(np.uint8))
                 .filter(ImageFilter.GaussianBlur(0.6)), np.float32) / 255.0
    # 沿横向做几次错位平均，形成丝状
    acc = n.copy()
    for k in (1, 2, 3, 5, 8):
        acc += np.roll(n, k, axis=1)
    acc /= 6.0
    return (acc - 0.5) * 2 * strength


def paper_base(w, h, rgb, seed=0, grain=6.0, cloud=0.07, fiber_amt=1.0):
    """纸底：底色 + 云斑 + 纤维 + 细颗粒 + 边缘微暗。"""
    arr = np.ones((h, w, 3), np.float32) * np.array(rgb, np.float32)
    # 云斑：低频噪声做明度起伏
    cl = value_noise(w, h, 3, octaves=3, seed=seed) - 0.5
    arr += (cl * 255 * cloud * 2)[..., None]
    # 纤维
    if fiber_amt:
        arr += (fiber(w, h, seed + 7, strength=grain * fiber_amt))[..., None]
    # 细颗粒
    rnd = np.random.RandomState(seed + 11)
    arr += (rnd.randn(h, w) * grain * 0.6)[..., None]
    # 边缘微暗（贴合真实纸张的厚边）
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ex = np.minimum(xx, w - 1 - xx) / (w * 0.5)
    ey = np.minimum(yy, h - 1 - yy) / (h * 0.5)
    edge = np.clip(np.minimum(ex, ey) * 2.2, 0, 1)
    arr *= (0.955 + 0.045 * edge)[..., None]
    return np.clip(arr, 0, 255)


def to_img(arr):
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def blob_mask(w, h, cx, cy, r, seed, ragged=0.30, soft=1.0):
    """不规则墨团蒙版（0..1）。半径随角度抖动，模拟洇开的边。"""
    ss = 2  # 超采样，边缘更顺
    W, H = w * ss, h * ss
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    n = 90
    rnd = random.Random(seed)
    pts = []
    wob = [rnd.uniform(-1, 1) for _ in range(6)]
    for i in range(n):
        a = 2 * math.pi * i / n
        k = 1.0
        for j, wv in enumerate(wob):
            k += ragged * wv * math.cos((j + 2) * a + j)
        rr = r * k
        pts.append((cx * ss + math.cos(a) * rr, cy * ss + math.sin(a) * rr * 0.92))
    d.polygon(pts, fill=255)
    m = m.filter(ImageFilter.GaussianBlur(6 * ss * soft)).resize((w, h), Image.LANCZOS)
    # 内部再叠一点噪声，避免死平
    nz = value_noise(w, h, 4, octaves=4, seed=seed + 3)
    a = np.array(m, np.float32) / 255.0
    a = np.clip(a * (0.82 + 0.36 * nz), 0, 1)
    return a


# ---------------------------------------------------------------- 六族
def tex_paper(w, h, key="xuan", seed=0, **kw):
    rgb = PAPERS[key]
    arr = paper_base(w, h, rgb, seed=seed, grain=5.5 if key != "ink" else 3.0,
                     cloud=0.075 if key != "ink" else 0.05)
    if key == "kraft":
        arr = paper_base(w, h, rgb, seed=seed, grain=9.0, cloud=0.10)
    # 几处很淡的水渍（浅色纸才有）
    if key != "ink":
        rnd = random.Random(seed + 5)
        for i in range(rnd.randint(1, 3)):
            cx, cy = rnd.uniform(0.1, 0.9) * w, rnd.uniform(0.1, 0.9) * h
            r = rnd.uniform(0.10, 0.26) * min(w, h)
            a = blob_mask(w, h, cx, cy, r, seed + 20 + i, ragged=0.12, soft=1.6) * 0.055
            arr *= (1 - a[..., None] * 0.55)
    return to_img(arr)


def wash_field(w, h, seed, n=3, scale=0.34, warp=0.30, elong=1.9, where=None):
    """水彩/水墨的"晕开场"（0..1）：几个大椭圆经噪声扭曲后叠合。

    关键在**域扭曲**——直接用椭圆会得到一朵花；把坐标先按低频噪声推歪，
    边界才会像水自己洇出去那样不规则。返回 (core, edge)：
      core 墨的浓淡；edge 边缘沉积（真实水彩在边界会更浓）。
    """
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rnd = np.random.RandomState(seed)
    # 低频噪声当位移场
    nx = (value_noise(w, h, 3, octaves=3, seed=seed + 1) - 0.5) * 2
    ny = (value_noise(w, h, 3, octaves=3, seed=seed + 2) - 0.5) * 2
    amp = min(w, h) * warp
    wx = xx + nx * amp
    wy = yy + ny * amp

    f = np.zeros((h, w), np.float32)
    for i in range(n):
        if where == "corner":
            cx = rnd.uniform(-0.05, 0.30) * w
            cy = rnd.uniform(-0.05, 0.30) * h
        elif where == "top":
            cx = rnd.uniform(0.15, 0.85) * w
            cy = rnd.uniform(-0.10, 0.12) * h
        elif where == "band":
            cx = rnd.uniform(-0.05, 1.05) * w
            cy = rnd.uniform(0.38, 0.62) * h
        elif where == "bottom":
            # 底部铺底（第 90 批）：墨团落在下缘之外，只让晕开的边进来，
            # 像颜料从纸的下缘洇上来 —— 不是"贴着边放一块"。
            cx = rnd.uniform(0.02, 0.98) * w
            cy = rnd.uniform(0.80, 1.10) * h
        else:
            cx = rnd.uniform(0.22, 0.78) * w
            cy = rnd.uniform(0.22, 0.78) * h
        r = rnd.uniform(0.55, 1.0) * scale * min(w, h)
        rx = r * rnd.uniform(1.0, elong)
        ry = r * rnd.uniform(0.55, 1.0)
        ang = rnd.uniform(0, math.pi)
        dx = wx - cx
        dy = wy - cy
        ca, sa = math.cos(ang), math.sin(ang)
        u = (dx * ca + dy * sa) / max(1.0, rx)
        v = (-dx * sa + dy * ca) / max(1.0, ry)
        d = np.sqrt(u * u + v * v)
        f = np.maximum(f, np.clip(1.0 - d, 0, 1) ** 0.62)
    core = np.clip(f * 1.08, 0, 1)
    # 边缘沉积：梯度大的地方补一点浓度
    gy, gx = np.gradient(core)
    edge = np.clip(np.sqrt(gx * gx + gy * gy) * min(w, h) * 0.55, 0, 1)
    return core, edge


def tex_ink(w, h, key="橙", seed=0, paper="xuan", strength=0.55, **kw):
    """水墨晕染：纸底 + 大团有色墨，边缘洇开并沉积，颗粒感像颜料沉在纸纹里。"""
    base = np.array(tex_paper(w, h, paper, seed=seed), np.float32)
    col = np.array(HUES[key], np.float32)
    core, edge = wash_field(w, h, seed + 30, n=kw.get("n", 3),
                            scale=kw.get("scale", 0.36), warp=kw.get("warp", 0.30),
                            where=kw.get("where"))

    # 颜料颗粒：纸纹决定哪里沉得多（真实水彩的 granulation）
    grain = value_noise(w, h, 10, octaves=4, seed=seed + 41)
    alpha = core * (0.62 + 0.46 * grain)
    alpha = alpha + edge * 0.26 * (0.6 + 0.8 * grain)
    alpha = np.clip(alpha * strength, 0, 0.96)

    # 底部渐隐：底纹当"整页背景"用时，图片下边缘会切出一条直线；
    # 让墨在下方 45% 内平滑收到 0，接到纸底上就看不出来了。
    if kw.get("fade") == "bottom":
        yy, _ = np.mgrid[0:h, 0:w].astype(np.float32)
        ramp = np.clip((1.0 - yy / (h - 1)) / 0.55, 0, 1) ** 1.6
        alpha = alpha * ramp

    if kw.get("alpha_out"):
        # 透明水洗：只留墨、纸交给页面。这样叠在任何纸底上都不会有接缝
        out = np.ones((h, w, 4), np.float32)
        out[..., :3] = col
        out[..., 3] = np.clip(alpha * 1.15, 0, 1) * 255
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")

    # 主体上色
    arr = base * (1 - alpha[..., None]) + col * alpha[..., None]
    # 边缘沉积处颜色更深一档
    deep = np.array([c * 0.78 for c in HUES[key]], np.float32)
    ea = np.clip(edge * 0.22 * strength, 0, 0.32)
    arr = arr * (1 - ea[..., None]) + deep * ea[..., None]
    # 留白处的水痕（一圈很淡的边界）
    return to_img(arr)


def tex_grid(w, h, kind="square", key="蓝", seed=0, paper="oat", **kw):
    """格子纸：方格 / 点阵 / 横线 / 康奈尔。"""
    im = tex_paper(w, h, paper, seed=seed)
    d = ImageDraw.Draw(im, "RGBA")
    line_rgb = {
        "蓝": (92, 120, 168), "灰": (128, 128, 132),
        "绿": (96, 136, 112), "茶": (150, 122, 92),
    }[key]
    gap = max(16, int(min(w, h) / 24))
    lc = (*line_rgb, 142)
    if kind == "square":
        for x in range(0, w + 1, gap):
            d.line([(x, 0), (x, h)], fill=lc, width=2)
        for y in range(0, h + 1, gap):
            d.line([(0, y), (w, y)], fill=lc, width=2)
    elif kind == "dot":
        for y in range(gap // 2, h, gap):
            for x in range(gap // 2, w, gap):
                d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(*line_rgb, 185))
    elif kind == "lined":
        for y in range(gap, h, gap):
            d.line([(0, y), (w, y)], fill=lc, width=2)
        d.line([(int(w * 0.12), 0), (int(w * 0.12), h)], fill=(*line_rgb, 110), width=3)
    elif kind == "cornell":
        for y in range(gap, h, gap):
            d.line([(0, y), (w, y)], fill=lc, width=1)
        d.line([(int(w * 0.74), 0), (int(w * 0.74), h)], fill=(*line_rgb, 100), width=2)
        d.line([(0, int(h * 0.16)), (w, int(h * 0.16))], fill=(*line_rgb, 100), width=2)
    return im


def tex_grad(w, h, kind="linear", key="橙", seed=0, key2="", **kw):
    """渐变：线性 / 对角 / 径向 / 双光晕（柔和、可当封面底）。"""
    c1 = np.array(HUES[key], np.float32)
    c2 = np.array(HUES[key2] if key2 else "黄", np.float32)
    t = np.ones((h, w), np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    if kind == "linear":
        t = yy / (h - 1)
    elif kind == "diag":
        t = (xx / (w - 1) * 0.55 + yy / (h - 1) * 0.45)
    elif kind == "radial":
        cx, cy = w * 0.5, h * 0.42
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (math.hypot(w, h) * 0.62)
        t = np.clip(d, 0, 1)
    elif kind == "glow":
        cx, cy = w * 0.32, h * 0.34
        d1 = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (math.hypot(w, h) * 0.55)
        cx2, cy2 = w * 0.82, h * 0.80
        d2 = np.sqrt((xx - cx2) ** 2 + (yy - cy2) ** 2) / (math.hypot(w, h) * 0.60)
        t = np.clip(np.minimum(d1, d2) * 1.15, 0, 1)
    # 平滑（ease），让渐变不那么机械
    t = np.clip(t, 0, 1) ** 1.25
    arr = c1[None, None, :] * (1 - t[..., None]) + c2[None, None, :] * t[..., None]
    # 加一层很淡的云斑与颗粒，避免纯数字渐变
    cl = (value_noise(w, h, 3, octaves=3, seed=seed) - 0.5) * 7
    arr += cl[..., None]
    arr += np.random.RandomState(seed + 2).randn(h, w)[..., None] * 1.6
    return to_img(arr)


def brush_alpha(w, h, kind="stroke", seed=0, **kw):
    """笔触/墨迹蒙版（0..1），用主题色叠在任何底上。"""
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    rnd = random.Random(seed)
    if kind == "stroke":
        y0 = h * rnd.uniform(0.3, 0.7)
        pts = []
        for i in range(60):
            t = i / 59
            x = w * (0.08 + 0.84 * t)
            y = y0 + math.sin(t * math.pi * 1.2 + rnd.uniform(-0.2, 0.2)) * h * 0.05
            pts.append((x, y))
        for i in range(len(pts) - 1):
            t = i / max(1, len(pts) - 1)
            th = max(2, int(h * 0.06 * math.sin(math.pi * min(1, t * 1.15 + 0.08))))
            d.line([pts[i], pts[i + 1]], fill=255, width=th)
    elif kind == "splat":
        for i in range(rnd.randint(6, 14)):
            cx, cy = rnd.uniform(0.15, 0.85) * w, rnd.uniform(0.15, 0.85) * h
            r = rnd.uniform(0.02, 0.13) * min(w, h)
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    elif kind == "edge":
        # 一侧的扇形排笔（做页边）
        for i in range(rnd.randint(4, 7)):
            y = h * (0.2 + 0.12 * i) + rnd.uniform(-8, 8)
            d.line([(0, y), (w * rnd.uniform(0.35, 0.8), y + rnd.uniform(-20, 20))],
                   fill=255, width=int(h * rnd.uniform(0.012, 0.03)))
    m = m.filter(ImageFilter.GaussianBlur(max(0.6, min(w, h) * 0.0016)))
    a = np.array(m, np.float32) / 255.0
    nz = value_noise(w, h, 6, octaves=4, seed=seed + 4)
    # 干笔：边缘吃掉一些，形成飞白
    a = a * np.clip(0.35 + 1.25 * nz, 0, 1)
    return np.clip(a, 0, 1)


def tex_brush(w, h, kind="stroke", key="墨绿", seed=0, **kw):
    a = brush_alpha(w, h, kind=kind, seed=seed)
    col = np.array(HUES[key], np.float32)
    arr = np.ones((h, w, 4), np.float32)
    arr[..., :3] = col
    arr[..., 3] = a * 255 * 0.92
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def tex_grain(w, h, key="细", seed=0, **kw):
    """噪点/磨砂叠加层（alpha 由噪声给，颜色为中性灰）。"""
    scale = {"细": 9, "粗": 26, "布纹": 40}[key]
    rnd = np.random.RandomState(seed)
    if key == "布纹":
        n = value_noise(w, h, 3, octaves=2, seed=seed)
        g = (rnd.randn(h, w) * 0.5 + n * 0.5)
    else:
        g = rnd.randn(h, w)
    g = (g - g.min()) / max(1e-6, g.max() - g.min())
    a = np.clip((g - 0.35) * 1.9, 0, 1) ** 1.1
    arr = np.ones((h, w, 4), np.float32) * 128
    arr[..., 3] = a * 255 * 0.55
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    im = im.filter(ImageFilter.GaussianBlur(scale / 22.0))
    return im


# ---------------------------------------------------------------- 配方表
def recipes():
    """(id, family, params, size) — id 即文件名，前缀即族。"""
    R = []

    # 1) 纸基 8 + 竖版 3
    for k in ("xuan", "oat", "kraft", "recycle", "sage", "blush", "mist", "ink"):
        R.append((f"paper-{k}", "paper", {"key": k}, LAND))
    for k in ("xuan", "oat", "mist"):
        R.append((f"paper-{k}-port", "paper", {"key": k}, PORT))

    # 2) 水墨晕染：8 色 × 横/竖
    for i, k in enumerate(HUES):
        R.append((f"ink-{k}", "ink", {"key": k, "seed": 100 + i * 7, "paper": "xuan",
                                      "strength": 0.62}, LAND))
    for i, k in enumerate(("橙", "墨绿", "靛蓝", "紫", "青")):
        R.append((f"ink-{k}-port", "ink", {"key": k, "seed": 300 + i * 11,
                                           "paper": "xuan", "strength": 0.58}, PORT))
    # 淡染（strength 0.30 上下）：压在封面标题后面不抢字，这才是排版里常用的
    for i, k in enumerate(("橙", "朱红", "墨绿", "靛蓝", "紫", "青", "茶", "黄")):
        R.append((f"ink-{k}-soft-corner", "ink",
                  {"key": k, "seed": 350 + i * 29, "where": "corner",
                   "scale": 0.50, "strength": 0.30, "fade": "bottom"}, LAND))
    for i, k in enumerate(("橙", "墨绿", "靛蓝", "紫")):
        R.append((f"ink-{k}-soft-top", "ink",
                  {"key": k, "seed": 390 + i * 31, "where": "top",
                   "scale": 0.44, "strength": 0.26, "fade": "bottom"}, LAND))

    # 透明水洗（PNG 带 alpha）：叠在纸底/任意色块上都没有接缝，排版优先用这一组
    for i, k in enumerate(("橙", "朱红", "墨绿", "靛蓝", "紫", "青", "茶", "黄")):
        R.append((f"wash-{k}-corner", "wash",
                  {"key": k, "seed": 620 + i * 37, "where": "corner", "scale": 0.52,
                   "strength": 0.34, "fade": "bottom", "alpha_out": True}, LAND))
    for i, k in enumerate(("橙", "墨绿", "靛蓝", "紫")):
        R.append((f"wash-{k}-top", "wash",
                  {"key": k, "seed": 660 + i * 41, "where": "top", "scale": 0.46,
                   "strength": 0.30, "fade": "bottom", "alpha_out": True}, LAND))

    # 角落/顶部/横带三种构图（排版里真正用得上的位置）
    for i, k in enumerate(("橙", "墨绿", "靛蓝", "紫", "青", "朱红")):
        R.append((f"ink-{k}-corner", "ink", {"key": k, "seed": 400 + i * 17,
                                             "where": "corner", "scale": 0.52,
                                             "strength": 0.55}, LAND))
    for i, k in enumerate(("橙", "墨绿", "靛蓝")):
        R.append((f"ink-{k}-top", "ink", {"key": k, "seed": 450 + i * 19,
                                          "where": "top", "scale": 0.46,
                                          "strength": 0.5}, LAND))
    for i, k in enumerate(("橙", "靛蓝", "墨绿", "紫")):
        R.append((f"ink-{k}-band", "ink", {"key": k, "seed": 470 + i * 23,
                                           "where": "band", "scale": 0.34,
                                           "strength": 0.45}, LAND))

    # 深色墨底上的浅墨（暗色皮肤用）
    for i, k in enumerate(("橙", "青", "紫")):
        R.append((f"ink-{k}-dark", "ink", {"key": k, "seed": 500 + i * 13,
                                           "paper": "ink", "strength": 0.5}, LAND))

    # 3) 格子纸：4 种 × 3 色
    for i, kind in enumerate(("square", "dot", "lined", "cornell")):
        for j, key in enumerate(("蓝", "灰", "绿")):
            R.append((f"grid-{kind}-{key}", "grid",
                      {"kind": kind, "key": key, "seed": 700 + i * 5 + j}, LAND))
    R.append(("grid-square-蓝-port", "grid", {"kind": "square", "key": "蓝", "seed": 760}, PORT))

    # 4) 渐变：4 型 × 多配色
    GRAD = [("linear", "橙", "黄"), ("diag", "墨绿", "青"), ("radial", "靛蓝", "紫"),
            ("glow", "朱红", "橙"), ("linear", "青", "墨绿"), ("diag", "紫", "粉"),
            ("radial", "茶", "橙"), ("glow", "靛蓝", "青"), ("linear", "灰", "mist_"),
            ("diag", "黄", "橙")]
    for i, (kind, k1, k2) in enumerate(GRAD):
        p = {"kind": kind, "key": k1, "seed": 900 + i * 3}
        if k2 != "mist_":
            p["key2"] = k2
        else:
            p["key2"] = "灰"
        R.append((f"grad-{kind}-{k1}-{k2 if k2 != 'mist_' else '灰'}", "grad", p, LAND))
    R.append(("grad-glow-橙-port", "grad", {"kind": "glow", "key": "橙", "key2": "黄",
                                            "seed": 980}, PORT))

    # 5) 笔触墨迹（alpha）
    for i, kind in enumerate(("stroke", "splat", "edge")):
        for j, key in enumerate(("墨绿", "橙", "靛蓝", "灰")):
            R.append((f"brush-{kind}-{key}", "brush",
                      {"kind": kind, "key": key, "seed": 1100 + i * 9 + j}, LAND))

    # 6) 噪点磨砂（alpha）
    for i, k in enumerate(("细", "粗", "布纹")):
        R.append((f"grain-{k}", "grain", {"key": k, "seed": 1300 + i}, LAND))

    return R


FAMILY_FN = {
    "paper": tex_paper, "ink": tex_ink, "grid": tex_grid,
    "grad": tex_grad, "brush": tex_brush, "grain": tex_grain,
    "wash": tex_ink,          # 同一个函数，alpha_out=True 出透明版
}


def build_one(rid, fam, params, size, alpha_ok=True):
    w, h = size
    fn = FAMILY_FN[fam]
    im = fn(w, h, **params)
    if im.mode == "RGBA":
        path = os.path.join(OUT, rid + ".png")
        im.save(path, optimize=True)
    else:
        path = os.path.join(OUT, rid + ".jpg")
        im.save(path, quality=88, subsampling=1, optimize=True)
    return path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--all", action="store_true")
    p.add_argument("--kind", default="")
    p.add_argument("--hue", default="")
    p.add_argument("--sheet", action="store_true")
    a = p.parse_args()
    os.makedirs(OUT, exist_ok=True)

    recs = recipes()
    if a.kind:
        recs = [r for r in recs if r[1] == a.kind]
    if a.hue:
        recs = [r for r in recs if a.hue in r[0]]

    items = []
    for rid, fam, params, size in recs:
        path = os.path.join(OUT, rid + ".png")
        if not os.path.exists(path):
            path = os.path.join(OUT, rid + ".jpg")
        if os.path.exists(path) and not a.all:
            pass
        else:
            path = build_one(rid, fam, params, size)
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        with Image.open(path) as im:
            w, h = im.size
            alpha = (im.mode in ("RGBA", "LA"))
        items.append({"id": rid, "family": fam, "file": rel, "w": w, "h": h,
                      "alpha": alpha, "params": {k: v for k, v in params.items()
                                                 if k != "seed"}, "seed": params.get("seed", 0)})
        print(f"  {rid:26s} {fam:6s} {w}x{h}")

    man_path = os.path.join(OUT, "manifest.json")
    json.dump({"count": len(items), "items": items},
              open(man_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"\n{len(items)} textures -> {man_path}")

    if a.sheet:
        make_sheet(items)


def make_sheet(items):
    F = r"C:\Windows\Fonts\msyh.ttc"
    f = ImageFont.truetype(F, 13)
    ft = ImageFont.truetype(F, 20)
    cols, tw, th = 6, 210, 138
    pad, head = 12, 46
    rows = (len(items) + cols - 1) // cols
    W = cols * (tw + pad) + pad
    H = head + rows * (th + 26 + pad) + pad
    c = Image.new("RGB", (W, H), (250, 249, 246))
    d = ImageDraw.Draw(c)
    d.text((pad, 14), f"底纹库 {len(items)} 张", fill=(40, 38, 35), font=ft)
    for i, it in enumerate(items):
        r, cc = divmod(i, cols)
        x = pad + cc * (tw + pad)
        y = head + r * (th + 26 + pad)
        path = os.path.join(ROOT, it["file"])
        im = Image.open(path).convert("RGBA").resize((tw, th), Image.LANCZOS)
        bg = Image.new("RGBA", (tw, th), (245, 242, 236, 255))
        bg.alpha_composite(im)
        im = bg.convert("RGB")
        d.rectangle([x, y, x + tw, y + th], outline=(228, 224, 218))
        c.paste(im, (x, y))
        d.text((x + 1, y + th + 3), it["id"], fill=(80, 76, 70), font=f)
    out = os.path.join(ROOT, "data", "illust", "_tex_sheet.png")
    c.save(out)
    print("sheet ->", out)


if __name__ == "__main__":
    main()
