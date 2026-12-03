# -*- coding: utf-8 -*-
"""稀疏构图（第 91 批）—— 上一版"围一圈堆满"被否，重做"造型"。

用户原话：
  "你堆的也太多了……人家就零星几个。摆个造型什么就出来了，人围一圈，
   一些个叶子什么还好，像有一些东西你围一圈它就不好看了。有点儿创意行不行？
   不要什么就是堆一起围一圈就结束了。"

上一版的错，一句话：**把"构图"当成了"铺满"**。
  26 件沿一个正椭圆等距排一圈 → 三件事同时发生：
    ① 没有主角（全都差不多大，眼睛没处落）；
    ② 没有空（环上一处不落地，纸面透不过气）；
    ③ 没有前后（同一层叠在一起 = 贴纸）。
  而且把环形套在"有上下"的物件（相机、书、钟）上，等于让人倒立。

这一版换成"造型"：每张只用 **4–8 件**，先定一个**手势**，再让物件挂上去。

  arc     下弧：一圈只围**下面半圈**，分三簇、留两段大空档 —— 落在地上的叶子
  corner  角生：一枝从画外伸进来，叶挂在枝上，大小一路递减（枝是 code 画的）
  shelf   台面：底部一条墨，4–5 件高低错落地"站"在墨上，最左那件被画框切掉
  hanging 垂挂：从顶边吊 3 件，线是 code 画的，长短不一
  field   散点：一件巨大的出血压角，其余零星几件小的，字落在空处
  stack   侧堆：右侧沿边叠 4 件，左侧一列字

四条硬规矩（写进代码，不靠手感）：
  1. 主角 1 件（长边 ≈ 0.30–0.50W），配角 ≤ 3 件，点缀 ≤ 3 件。总数 ≤ 8。
  2. 至少 1 件被画框切掉（出血），至少 1 处空白 ≥ 画面 15%。
  3. 环上不许等距：簇内间距 0.6–1.4 倍随机，簇间留 ≥ 55° 空档。
  4. 字的位置不是给定的洞，是**量出来的空**：候选框按"与已放物件的重叠面积"
     打分，选最空的；再按手势的先验（上 / 下 / 侧）打破平局。

与 canvas.py 的关系：canvas 是"材料与笔"（纸、墨、素材、字），compose 是"怎么摆"。
"""
import hashlib
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import canvas as CV   # noqa: E402
import illust_texture as TX   # noqa: E402
import poster as P            # noqa: E402

ROOT = P.ROOT
OUT = P.OUT

# 画法优先级：平涂最像"贴纸"但最好看；剪影最差（一整块死色）。
ACCENT_ONLY = ("acorn", "chestnut", "pinecone", "grape", "corn")

STYLE_RANK = {"flat": 0, "paper": 1, "doodle": 2, "glyph": 3, "etching": 4,
              "woodcut": 5, "line": 6, "wire": 7, "diagram": 8,
              "schematic": 9, "silhouette": 10}

# 画法分两族：有**色块**的（flat/pastel/paper/geometric）和**走线**的
# （line/wire/glyph/schematic/etching/woodcut/doodle/silhouette）。
# 同族混着用能看（水彩配平涂是"一套插画"），跨族一眼是两家店。
FAMILY = {"flat": "fill", "pastel": "fill", "paper": "fill", "geometric": "fill",
          "line": "ink", "wire": "ink", "glyph": "ink", "doodle": "ink",
          "schematic": "ink", "diagram": "ink", "etching": "ink",
          "woodcut": "ink", "silhouette": "ink"}


# ------------------------------------------------------------------ 纸与墨
def wash(w, h, paper="#FBF7EE", keys=("橙", "黄"), seed=0, strength=1.15,
         where="bottom", at=None):
    """底色：一块**偏在一处**的墨，边缘被低频噪声咬出起伏。

    上一版铺满整条下缘、浓度又高 → 页面像被一条橙色渐变条压住，跟画里的东西
    没关系。这一版的墨是"倒下去的一摊"：中心可指定，上沿有起伏，整体虚化。
    """
    rnd = random.Random(seed)
    g = np.mgrid[0:h, 0:w]
    yy = g[0].astype(np.float32) / max(1, h - 1)
    xx = g[1].astype(np.float32) / max(1, w - 1)

    if at is None:
        at = {"bottom": (0.50, 1.04), "bl": (0.12, 1.04), "br": (0.88, 1.04),
              "left": (0.00, 0.60), "right": (1.00, 0.60),
              "top": (0.50, -0.04)}.get(where, (0.50, 1.04))
    cx0, cy0 = at

    # 边界画成"一条被噪声咬过的线"，而不是"一段模糊的坡"：
    # 放大看，水彩的边是**清的**，只是线本身在抖 —— 糊成一片就成了渐变。
    n1 = TX.value_noise(w, h, 4, octaves=3, seed=seed + 21)
    n2 = TX.value_noise(w, h, 11, octaves=2, seed=seed + 33)
    if where in ("bottom", "bl", "br", "top"):
        sv = (1.0 - yy) if where == "top" else yy
        b = 0.645 + 0.105 * (n1 - 0.5) + 0.038 * (n2 - 0.5)
        b = b + (0.09 if where in ("bl", "br") else 0.0)
        dep = sv - b
    else:
        # 径向：距离越大越"外面"，符号要反过来（正着写，整页都会被刷满）
        sv = np.sqrt(((xx - cx0) / 0.50) ** 2 + ((yy - cy0) / 0.44) ** 2)
        b = 0.86 + 0.13 * (n1 - 0.5) + 0.05 * (n2 - 0.5)
        dep = b - sv
    edge = np.clip(dep / 0.035, 0, 1)
    core = np.clip((dep - 0.22) / 0.16, 0, 1)
    ramp = np.maximum(edge * (0.36 if where in ('left', 'right') else 0.46),
                      core * (0.48 if where in ('left', 'right') else 0.62))
    ramp = np.maximum(ramp, np.clip((dep - 0.55) / 0.10, 0, 1) * 0.06)

    pool = np.zeros((h, w), np.float32)
    for _ in range(3):
        px = cx0 + rnd.uniform(-0.28, 0.28)
        py = cy0 + (rnd.uniform(-0.05, 0.12) if where != "top"
                    else -rnd.uniform(-0.05, 0.12))
        rx = rnd.uniform(0.20, 0.42)
        ry = rnd.uniform(0.10, 0.22)
        pool = np.maximum(pool, np.exp(
            -(((xx - px) / rx) ** 2 + ((yy - py) / ry) ** 2) * 2.0).astype(np.float32))
    pool = np.asarray(Image.fromarray((pool * 255).astype(np.uint8), "L")
                      .filter(ImageFilter.GaussianBlur(max(2, int(w * 0.030)))),
                      np.float32) / 255.0

    alpha = np.clip(ramp + pool * 0.16, 0, 0.92) * strength
    alpha = np.asarray(Image.fromarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8), "L")
                       .filter(ImageFilter.GaussianBlur(max(1, int(w * 0.006)))),
                       np.float32) / 255.0
    grain = np.asarray(Image.fromarray(
        (np.random.RandomState(seed + 5).normal(0, 1, (max(2, h // 3), max(2, w // 3)))
         * 38 + 128).clip(0, 255).astype(np.uint8), "L")
        .resize((w, h), Image.BILINEAR), np.float32) / 255.0
    mott = TX.value_noise(w, h, 8, octaves=3, seed=seed + 9)
    # 斑驳只作用在中淡区（alpha 0.25~0.75）；最浓的地方保持实
    # 密度起伏：整片都要有（水彩从来不是一块平色），越浓的地方越不明显
    dens = TX.value_noise(w, h, 3, octaves=3, seed=seed + 41)
    alpha = np.clip(alpha * (0.80 + 0.34 * dens + 0.16 * mott)
                    * (0.93 + 0.16 * grain), 0, 0.95)

    # 墨是**一层**（带 alpha），不是直接刷在纸上：字要落在纸上时，
    # 得能把墨从字底下"擦掉"（不然深色墨底上的字直接糊死）。
    col1 = np.array(TX.HUES[keys[0]], np.float32)
    rgb = np.repeat(col1[None, None, :], h, axis=0).repeat(w, axis=1)
    if len(keys) > 1:
        kx = cx0 + rnd.uniform(-0.22, 0.22)
        g2 = np.exp(-(((xx - kx) / 0.24) ** 2 + ((yy - cy0 + 0.03) / 0.18) ** 2) * 2.2)
        a2 = np.clip(g2.astype(np.float32) * alpha * 1.5, 0, 0.55) * strength
        rgb = rgb * (1 - a2[..., None]) + \
            np.array(TX.HUES[keys[1]], np.float32) * a2[..., None]
    # 水彩的"干边"：颜料在边界沉积出一道略深的边。只靠渐变铺底，边缘永远
    # 是软的 —— 那是渐变，不是墨。
    rim = np.clip(alpha * (1 - alpha) * 4.0, 0, 1) ** 0.9
    deep = rgb.mean(axis=(0, 1)) * 0.74
    rgb = rgb * (1 - (rim * 0.24)[..., None]) + deep * (rim * 0.24)[..., None]
    out = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha * 255, 0, 255)])
    return Image.fromarray(out.astype(np.uint8), "RGBA")


def clear_for(layer, hole, W, H, pad=0.035):
    """在墨上"擦"出一块干净的纸给字站。

    字的对比度不是调出来的，是**留出来的**：深色墨底上排深色字，
    怎么调都不干净；把字底下那小块墨擦掉（边缘羽化），字立刻站得住。
    """
    if not hole:
        return layer
    x, y, w, h = hole
    p = pad * W
    m = Image.new("L", layer.size, 0)
    ImageDraw.Draw(m).rounded_rectangle(
        [x - p, y - p, x + w + p, y + h + p], radius=int(0.03 * W), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(max(2, int(0.022 * W))))
    a = np.asarray(layer.split()[3], np.float32) / 255.0
    mx = np.asarray(m, np.float32) / 255.0
    a = a * (1.0 - np.clip(mx * 1.15, 0, 1) * 0.94)
    layer.putalpha(Image.fromarray((a * 255).astype(np.uint8), "L"))
    return layer


# ------------------------------------------------------------------ 选件
def _hs(im):
    """平均色相 / 饱和度（只统计不透明像素，按饱和度加权）。"""
    a = np.asarray(im.convert("RGBA").resize((36, 36), Image.BILINEAR), np.float32)
    m = a[..., 3] > 120
    if not m.any():
        return 0.0, 0.0
    rgb = a[..., :3][m] / 255.0
    mx, mn = rgb.max(1), rgb.min(1)
    d = mx - mn
    sat = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0.0)
    hue = np.zeros(len(mx), np.float32)
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    nz = d > 1e-6
    hue[nz & (mx == r)] = ((g - b) / np.maximum(d, 1e-6))[nz & (mx == r)] % 6
    hue[nz & (mx == g)] = ((b - r) / np.maximum(d, 1e-6) + 2)[nz & (mx == g)]
    hue[nz & (mx == b)] = ((r - g) / np.maximum(d, 1e-6) + 4)[nz & (mx == b)]
    hue = hue * 60.0
    wts = sat ** 1.2
    if wts.sum() < 1e-6:
        return 0.0, 0.0
    ang = np.deg2rad(hue)
    hx = float((np.cos(ang) * wts).sum() / wts.sum())
    hy = float((np.sin(ang) * wts).sum() / wts.sum())
    return (math.degrees(math.atan2(hy, hx)) % 360), float((sat * wts).sum() / wts.sum())


def _hdist(a, b):
    d = abs(a - b) % 360
    return min(d, 360 - d)


def _choose_style(sp):
    """一个题材里挑**一种画法**。混着摆 = 三家店的货。

    平涂优先；没有平涂就按 STYLE_RANK 取最好的那种（剪影永远排最后：
    剪影被染成一色就是一块死红，学术那版整排都是红疙瘩）。
    """
    cnt = {}
    for x in sp:
        st = x[3] if len(x) > 3 else ""
        cnt[st] = cnt.get(st, 0) + 1
    if not cnt:
        return sp
    ok = [(STYLE_RANK.get(k, 20), -v, k) for k, v in cnt.items() if v >= 4]
    if ok:
        ok.sort()
        best = ok[0][2]
        hit = [x for x in sp if (x[3] if len(x) > 3 else "") == best]
        if len(hit) >= 4:
            return hit
    if cnt.get("flat", 0) >= 4:
        return [x for x in sp if (x[3] if len(x) > 3 else "") == "flat"]
    return sp


def pick(sp, n, ink, rnd, diver=1, prio=None, skip_accent=False,
         keep_branch=False):
    """挑 n 件，**颜色收在一个色族里、同一件最多出现 diver 次、主件按人给的顺序**。

    profile 里的 hero 是**排过序**的（maple → ginkgo → oak → … → chestnut）：
    枫叶是这片秋色的脸，栗子是配重。只按饱和度选，栗子和柿子会把枫叶挤掉。
    """
    if not sp:
        return []
    kh, _ = _hs(Image.new("RGBA", (4, 4), P._rgb(ink) + (255,)))
    scored = []
    for item in sp:
        im, mono = item[0], (item[2] if len(item) > 2 else False)
        if mono:
            hh, hs = kh, 0.55          # 单色稿已被染成主墨，视为中性
        else:
            hh, hs = _hs(im)
        sc = math.cos(math.radians(_hdist(hh, kh))) * 0.55 + min(1.0, hs * 1.1) * 0.25
        if not mono and hs < 0.10:
            sc -= 0.25                 # 灰扑扑的别当主角
        if ACCENT_ONLY and CV._match(item[1], ACCENT_ONLY):
            sc -= 0.55                 # 橡果/栗子/松果：圆疙瘩带根小棍，一放大就像棒棒糖
        if prio:
            for i, pat in enumerate(prio):
                if CV._match(item[1], (pat,)):
                    sc += 0.42 - 0.075 * min(i, 5)
                    break
            else:
                sc -= 0.30             # 不在 hero 名单里的降级
        scored.append((sc + rnd.uniform(-0.05, 0.05), item))
    scored.sort(key=lambda t: -t[0])

    # 主角级手势（一撮里最大那片）不用果实：橡果/栗子放大就是棒棒糖
    if skip_accent:
        rest = [x for _, x in scored if not CV._match(x[1], ACCENT_ONLY)]
        if len(rest) >= n:
            scored = [(0.0, x) for x in rest] + \
                     [(-1.0, x) for _, x in scored if CV._match(x[1], ACCENT_ONLY)]

    out, cnt = [], {}
    for _, item in scored:
        base = item[1]
        if "branch" in base and len(out) < n - 1 and not keep_branch:
            continue                   # 枝条是"结构"，不是"物件"：小图里像一根柴火
                                       # （AI 点名要枝条时除外：那是它的构图判断）
        if cnt.get(base, 0) >= diver:
            continue
        out.append(item)
        cnt[base] = cnt.get(base, 0) + 1
        if len(out) >= n:
            break
    if len(out) < n:
        for _, item in scored:
            if not any(item[0] is o[0] for o in out):
                out.append(item)
            if len(out) >= n:
                break
    return out


# ------------------------------------------------------------------ 落件
def _duo(im, ink, paper, acc=None, gamma=0.80):
    """把一张彩图压成"纸 → 墨"的一阶（可选中间一档副色）。

    库里同一题材有三家店的货：橙红平涂、赭褐剪影、淡粉纸片。并排就是拼贴稿。
    压成一阶之后，颜色差异被抹掉，**形状**留了下来 —— 像同一块版印的。
    """
    a = np.asarray(im.convert("RGBA"), np.float32) / 255.0
    lum = np.clip(a[:, :, :3] @ np.array([0.299, 0.587, 0.114], np.float32), 0, 1)
    solid = a[:, :, 3] > 0.25
    if solid.any():
        lo, hi = np.percentile(lum[solid], [3, 97])
        if hi - lo > 0.06:
            lum = np.clip((lum - lo) / (hi - lo), 0, 1)
    t = np.clip(1.0 - lum, 0, 1) ** gamma
    p0 = np.array(P._rgb(paper), np.float32)
    p2 = np.array(P._rgb(ink), np.float32)
    if acc is not None:
        p1 = np.array(P._rgb(acc), np.float32)
        lo = np.clip(t * 2.0, 0, 1)[..., None]
        hi = np.clip(t * 2.0 - 1.0, 0, 1)[..., None]
        mid = p0 * (1 - lo) + p1 * lo
        rgb = mid * (1 - hi) + p2 * hi
    else:
        rgb = p0 * (1 - t[..., None]) + p2 * t[..., None]
    alpha = a[:, :, 3] * (0.80 + 0.20 * t)
    out = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha * 255, 0, 255)])
    return Image.fromarray(out.astype(np.uint8), "RGBA")


D_SCALE = [1.0]


def place(artl, item, cx, cy, d, deg=0.0, ink="#B4451F", shadow=0,
          anchor="c"):
    """放一件：缩放 → 旋转 → （可选）软影 → 压到层上。

    anchor="b"：(cx,cy) 是底边中点 —— 台面那一排要"站"在同一条墨线上。
    """
    d = d * D_SCALE[0]
    im = CV._rot(CV._scale_to(item[0], d), deg)
    if anchor == "b":
        x, y = cx - im.size[0] / 2.0, cy - im.size[1]
    elif anchor == "t":
        x, y = cx - im.size[0] / 2.0, cy
    else:
        x, y = cx - im.size[0] / 2.0, cy - im.size[1] / 2.0
    # 下缘不许出画：封面下面接正文，切掉半片叶子像"没画完"
    Wc, Hc = artl.size
    y = min(y, Hc - im.size[1] - int(0.018 * Hc))
    if shadow:
        a = im.split()[3].filter(
            ImageFilter.GaussianBlur(max(2, int(im.size[0] * 0.045))))
        sh = Image.new("RGBA", im.size, P._rgb(ink) + (0,))
        sh.putalpha(a.point(lambda v: int(v * shadow / 255.0)))
        P._paste(artl, sh, int(x + d * 0.016), int(y + d * 0.022))
    P._paste(artl, im, int(x), int(y))
    return (x, y, float(im.size[0]), float(im.size[1]))


def inline(items, *, picks=(), w=900, h=560, ink="#2C6480", paper="#F8FAFC",
           cat="", color="", seed=0, n=3, style=""):
    """内文配图：2–3 件排成一条，全部完整可见，不裁切、不出血、不缩成图标。

    封面那套构图是"围绕一块文字空"设计的（ring/hero/field），没有字的时候
    那块空就成了死白，物件还容易被画框切掉。内文图是**独立的图**，
    它只需要：主体清楚、大小一致、站在同一条基线上。
    """
    from collections import Counter
    rnd = random.Random(seed or 3)
    if picks:
        r, _inf = _resolve_picks(picks, max(2, n), cat)
        items = r or items
    raw = CV.sprites(items or [], cat, color=color, keep_all=True)
    if not raw:
        return None, {"error": "no sprite"}
    sp, _hz = _harmonize(raw)
    if style:
        hit = [x for x in sp if len(x) > 3 and x[3] == style]
        if len(hit) >= 2:
            sp = hit
    # 同一个 base 只取一张（两片同样的叶子并排像复制粘贴）
    seen, uniq = set(), []
    for x in sp:
        if x[1] in seen:
            continue
        seen.add(x[1])
        uniq.append(x)
    sp = uniq[:max(2, n)]
    H = h
    ds = [0.58 * H * rnd.uniform(0.94, 1.10) for _ in sp]
    wid = [d * x[0].width / max(1.0, x[0].height) for d, x in zip(ds, sp)]
    gap = 0.055 * w
    total = sum(wid) + gap * (len(sp) - 1)
    if total > 0.86 * w:
        k = 0.86 * w / total
        ds = [d * k for d in ds]
        wid = [q * k for q in wid]
        total *= k
    artl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    x = (w - total) / 2.0
    _ = None
    base = 0.76 * h
    placed = []
    for i, (d, xw) in enumerate(zip(ds, wid)):
        y = base + rnd.uniform(-0.02, 0.02) * h
        placed.append(place(artl, sp[i], x + xw / 2.0, y, d,
                            rnd.uniform(-4, 4), ink, shadow=0, anchor="b"))
        x += xw + gap
    # 画完之后按内容裁一次、居中放回画框：手势给的基线是给封面用的，
    # 内文图没有字要避，留着上下的空只会显得"图很小"。
    bb = artl.getbbox()
    if bb:
        art2 = artl.crop(bb)
        k = min(w * 0.94 / max(1, art2.width), h * 0.90 / max(1, art2.height))
        art2 = art2.resize((max(1, int(art2.width * k)),
                            max(1, int(art2.height * k))), Image.LANCZOS)
        artl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        artl.alpha_composite(art2, ((w - art2.width) // 2, (h - art2.height) // 2))
        placed = [((w - art2.width) // 2, (h - art2.height) // 2,
                   art2.width, art2.height)]
    canvas = Image.new("RGBA", (w, h), P._rgb(paper) + (255,))
    canvas = Image.alpha_composite(canvas, artl)
    return canvas.convert("RGB"), {"n": len(sp), "style": style or _hz.get("style"),
                                   "harmony": _hz, "boxes": placed}


# ------------------------------------------------------------------ 造型
def _avoid(px, py, d, hole, W, H, dirv=None, tries=6):
    """给文字框让路：沿指定方向往外挪，挪不动就缩。

    方向必须由调用方给（弧上就往径向外推）——按"离框心"推会把下缘的叶子
    直接推出画外（试过，一圈叶子全没了）。
    """
    if not hole:
        return px, py, d
    hx, hy, hw, hh = hole
    if dirv is None:
        cx, cy = hx + hw / 2.0, hy + hh / 2.0
        vx, vy = px - cx, py - cy
        n = math.hypot(vx, vy) or 1.0
        vx, vy = vx / n, vy / n
    else:
        vx, vy = dirv
    for _ in range(tries):
        if not _inter((px - d * 0.38, py - d * 0.38, d * 0.76, d * 0.76),
                      (hx, hy, hw, hh)):
            break
        px += vx * W * 0.020
        py += vy * W * 0.020
        d *= 0.955
        px = min(max(px, -0.04 * W), 1.04 * W)
        py = min(max(py, -0.04 * H), 1.04 * H)
    return px, py, d


def _notes(artl, sp, W, H, rnd, ink, shadow=0):
    """顶部零片：两片很小的落单叶子。

    只有底部有东西时，上半页是"空"，不是"留白" —— 空和留白差的是**有没有呼应**。
    顶部两片小的，跟底部那一堆形成"正在落"的关系，页面才立得住。
    """
    if len(sp) < 3:
        return []
    base = min(W, H)
    out = []
    picks = [sp[-1], sp[-2]]
    spots = [(rnd.uniform(0.10, 0.24), rnd.uniform(0.055, 0.105), 0.080),
             (rnd.uniform(0.74, 0.89), rnd.uniform(0.045, 0.090), 0.062)]
    for it, (x, y, d) in zip(picks, spots):
        out.append(place(artl, it, x * W, y * H, base * d * rnd.uniform(0.9, 1.1),
                         rnd.uniform(-40, 40), ink, shadow=shadow))
    return out


def g_arc(artl, sp, W, H, rnd, ink, **kw):
    """下弧：只围下面半圈，三簇两空档。

    一整圈是"花环"，半圈是"落在地上的一堆叶子"。
    簇内要**互相压住**（一撮），不是等距排开（一排）。等距是货架，成撮才是堆。
    中间那块框是**先留出来的**：叶子给字让路，不是字躲叶子。
    """
    cx, cy = 0.50 * W, 0.485 * H
    rx, ry = 0.400 * W, 0.320 * H
    base = min(W, H)
    hole = (0.125 * W, 0.150 * H, 0.750 * W, 0.360 * H)
    clusters = [(14, 0.185, 2), (92, 0.355, 3), (166, 0.215, 2)]
    items = (sp * 3)[:sum(c[2] for c in clusters)]
    j, plan = 0, []
    for (a, dm, k) in clusters:
        t0 = math.radians(a)
        d0 = base * dm
        # 切线方向 + 外法线：簇内按**尺寸**散开（按角度散，三片叶子会叠成一片）
        tx, ty = -rx * math.sin(t0), ry * math.cos(t0)
        tn = math.hypot(tx, ty) or 1.0
        tx, ty = tx / tn, ty / tn
        nx, ny = math.cos(t0), math.sin(t0)
        for i in range(k):
            d = d0 * (1.0 if i == 0 else rnd.uniform(0.58, 0.74))
            off = (i - (k - 1) / 2.0) * d0 * 0.60 * rnd.uniform(0.85, 1.15)
            push = (0.10 * d0 if i else 0.0) + rnd.uniform(-0.01, 0.01) * d0
            px = cx + rx * math.cos(t0) * rnd.uniform(0.99, 1.02) + tx * off + nx * push
            py = cy + ry * math.sin(t0) * rnd.uniform(0.99, 1.02) + ty * off + ny * push
            px, py, d = _avoid(px, py, d, hole, W, H, dirv=(nx, ny))
            deg = math.degrees(math.atan2(ry * math.cos(t0), -rx * math.sin(t0))) + 90 \
                + rnd.uniform(-26, 26)
            plan.append((py, px, d, deg, items[j]))
            j += 1
    plan.sort(key=lambda p: p[0])          # 下缘的后画 —— 前后靠这一句
    out = []
    for py, px, d, deg, it in plan:
        out.append(place(artl, it, px, py, d, deg, ink, shadow=kw.get("shadow", 0)))
    _notes(artl, sp, W, H, rnd, ink, kw.get("shadow", 0))
    return out, hole


def _bez(p0, p1, p2, p3, n=160):
    out = []
    for i in range(n + 1):
        t = i / float(n)
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                    + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                    + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def _stem(d, pts, w0, w1, color, seed=0, twigs=2, scale=1.0):
    """画一根渐细的枝：line 的 width 只能是整数，所以一段一段地降。"""
    rnd = random.Random(seed)
    n = len(pts) - 1
    for i in range(n):
        t = i / max(1.0, n)
        w = max(1, int(round(w0 + (w1 - w0) * t ** 1.1)))
        d.line([pts[i], pts[i + 1]], fill=color, width=w, joint="curve")
    for _ in range(twigs):
        i = rnd.randrange(int(n * 0.18), max(int(n * 0.18) + 1, int(n * 0.78)))
        x, y = pts[i]
        x2, y2 = pts[min(n, i + 6)]
        ang = math.atan2(y2 - y, x2 - x) + rnd.choice((-1, 1)) * rnd.uniform(0.55, 0.95)
        ln = rnd.uniform(0.05, 0.10) * scale
        d.line([(x, y), (x + math.cos(ang) * ln, y + math.sin(ang) * ln)],
               fill=color, width=max(1, int(round(w1 * 1.2))))


def g_corner(artl, sp, W, H, rnd, ink, side="bl", **kw):
    """角生：一枝从画外横伸进来，叶挂在枝上。

    上一版枝是斜的（左下→中上），串成一串斜的糖葫芦，右上还空着一大片。
    这一版枝**横贴在下缘**：占住画面的"地"，上面整片留给字 —— 一枝插在瓶里就是这个关系。
    """
    base = min(W, H)
    sx = 1 if side.endswith("r") else -1
    p0 = (0.5 * W + sx * 0.60 * W, 0.990 * H)
    p1 = (0.5 * W + sx * 0.34 * W, 0.880 * H)
    p2 = (0.5 * W - sx * 0.06 * W, 0.910 * H)
    p3 = (0.5 * W - sx * 0.50 * W, 0.880 * H)
    pts = _bez(p0, p1, p2, p3, 200)

    d = ImageDraw.Draw(artl)
    _stem(d, pts, max(2, int(base * 0.011)), max(1, int(base * 0.0030)),
          P._rgb(ink) + (150,), seed=rnd.randrange(99), scale=0.5 * W)

    ts = [(0.10, 0.385, 2), (0.40, 0.265, 2), (0.68, 0.155, 2)]
    items = (sp * 2)[:sum(c[2] for c in ts)]
    out, j = [], 0
    for (t, dm, k) in ts:
        idx = int(t * (len(pts) - 1))
        x, y = pts[idx]
        x2, y2 = pts[min(len(pts) - 1, idx + 6)]
        ang = math.atan2(y2 - y, x2 - x)
        for i in range(k):
            side_o = 1 if i % 2 == 0 else -1
            # 簇内沿枝、垂直枝各偏一点：两片叶要压在一起，不能并排
            al = (0.46 if i else 0.0) * side_o
            pe = (0.40 if i else -0.16) * side_o
            px = x + math.cos(ang) * al * base * dm \
                + math.cos(ang + math.pi / 2) * pe * base * dm
            py = y + math.sin(ang) * al * base * dm \
                + math.sin(ang + math.pi / 2) * pe * base * dm
            deg = math.degrees(ang) + 90 + rnd.uniform(-28, 28)
            out.append(place(artl, items[j], px, py,
                             base * dm * (1.0 if i == 0 else rnd.uniform(0.62, 0.80)),
                             deg, ink, shadow=kw.get("shadow", 0)))
            j += 1
    _notes(artl, sp, W, H, rnd, ink, kw.get("shadow", 0))
    return out, (0.07 * W, 0.135 * H, 0.86 * W, 0.380 * H)


def g_shelf(artl, sp, W, H, rnd, ink, **kw):
    """台面：一条墨上站一排，高低错落，最左那件被画框切掉。"""
    base = min(W, H)
    y0 = 0.800 * H
    xs = [-0.045, 0.210, 0.400, 0.580, 0.795]
    ds = [0.380, 0.168, 0.252, 0.150, 0.222]
    items = (sp * 2)[:len(xs)]
    # 先画小的、后画大的：台面上"前面那件更大、挡住后面" —— 反了就成
    # 一块蛋糕压在可颂上，像摆错位（真的发生过）。
    order = [1, 3, 0, 2, 4]
    out = []
    for i in order:
        d = base * ds[i] * rnd.uniform(0.96, 1.04)
        px = xs[i] * W + rnd.uniform(-0.010, 0.010) * W
        py = y0 + rnd.uniform(-0.010, 0.010) * H
        out.append(place(artl, items[i], px, py, d, rnd.uniform(-2, 2), ink,
                         shadow=kw.get("shadow", 14), anchor="b"))
    # 台面顶上不飘"碎屑"：一排站好的物件上空两小块食物，只像掉渣
    return out, (0.065 * W, 0.120 * H, 0.870 * W, 0.400 * H)


def g_hanging(artl, sp, W, H, rnd, ink, **kw):
    """垂挂：从顶边吊下来，线是 code 画的，长短错落。"""
    base = min(W, H)
    xs = [0.225, 0.470, 0.705]
    lens = [0.100, 0.040, 0.165]
    ds = [0.180, 0.330, 0.112]
    items = (sp * 2)[:3]
    d = ImageDraw.Draw(artl)
    out = []
    for i, x in enumerate(xs):
        px = x * W
        ly = lens[i] * H
        sag = rnd.uniform(-0.018, 0.018) * W
        d.line([(px, -2), (px + sag * 0.5, ly * 0.55), (px + sag, ly + 2)],
               fill=P._rgb(ink) + (110,), width=max(1, int(base * 0.0018)),
               joint="curve")
        out.append(place(artl, items[i], px + sag, ly, base * ds[i],
                         rnd.uniform(-8, 8), ink, shadow=kw.get("shadow", 0),
                         anchor="t"))
    return out, (0.085 * W, 0.400 * H, 0.830 * W, 0.380 * H)


def g_field(artl, sp, W, H, rnd, ink, **kw):
    """散点：一件巨大的压在角上出血，其余零星几件小的。"""
    base = min(W, H)
    big = 0.50 if rnd.random() < 0.5 else 0.44
    if rnd.random() < 0.62:
        spots = [(0.885, 0.115, big, -18), (0.150, 0.360, 0.165, 14),
                 (0.330, 0.700, 0.130, -30), (0.760, 0.620, 0.090, 40)]
    else:
        spots = [(0.10, 0.86, big, 12), (0.790, 0.230, 0.150, -14),
                 (0.560, 0.560, 0.105, 30), (0.300, 0.130, 0.080, -20)]
    items = (sp * 2)[:len(spots)]
    out = []
    for i, (px, py, dd, deg) in enumerate(spots):
        out.append(place(artl, items[i], px * W, py * H, base * dd,
                         deg + rnd.uniform(-8, 8), ink, shadow=kw.get("shadow", 0)))
    return out, None


def g_grid(artl, sp, W, H, rnd, ink, **kw):
    """网格 / 图鉴：等距矩阵，大小一致，上方留一条字区。

    瑞士网格的手势 —— 秩序来自**重复与对齐**，不来自"谁比谁大"。
    所以这一版刻意不设主角、不做出血、不做旋转：想要主角就用 hero。
    适合标本/图鉴/清单/参数类题材。
    """
    base = min(W, H)
    hole = (0.080 * W, 0.075 * H, 0.840 * W, 0.250 * H)
    top, bot = 0.370 * H, 0.940 * H
    left, right = 0.080 * W, 0.920 * W
    n = max(2, min(9, len(sp)))
    cols = 3 if n >= 5 else 2
    rows = max(1, (n + cols - 1) // cols)
    cw = (right - left) / cols
    ch = (bot - top) / rows
    d = min(cw, ch) * 0.80
    out = []
    for i in range(n):
        r_, c_ = divmod(i, cols)
        # 最后一行不满时居中排，让下缘不空出一块（对齐是要看出来的）
        k = min(cols, n - r_ * cols)
        x0 = left + (cols - k) * cw / 2.0
        px = x0 + (c_ + 0.5) * cw
        py = top + (r_ + 0.5) * ch
        out.append(place(artl, sp[i], px, py, d,
                         rnd.uniform(-1.5, 1.5), ink, shadow=kw.get("shadow", 0)))
    return out, hole


def g_hero(artl, sp, W, H, rnd, ink, **kw):
    """孤本：一件放大到画框外的"大图"，配一两件小的。

    贴纸感来自"每件都是完整、差不多大的"。把一件放到 0.7W 并切掉三分之一，
    它就从"图标"变成了"图"。
    **出血只许出左/右/上，不许出下**：封面下面接的是正文，
    下缘切掉半片叶子，读者看到的是"没画完"，不是"出血"。
    """
    base = min(W, H)
    items = (sp * 2)[:3]
    # 主角得"撑得住"：一支窄长的毛笔放大到 0.7W，只会变成贴着左边的一条，
    # 顺带把留白拉到 0.75（"太空"）。按**实心面积 × 长宽比是否接近方图**挑主角，
    # 选完其余两件仍按原顺序当配角。
    if len(items) >= 2:
        def _heft(x):
            im = x[0]
            a = float((np.asarray(im.split()[3].resize((32, 32)), np.float32) > 25).mean())
            asp = im.width / float(max(1, im.height))
            return a * (1.0 if 0.55 <= asp <= 1.9 else 0.55)
        best = max(items[:3], key=_heft)
        rest = [x for x in items if x is not best]
        items = [best] + rest
    sx = 1 if rnd.random() < 0.5 else -1
    big = 0.760 if rnd.random() < 0.5 else 0.680
    plan = [(0.5 * W - sx * 0.44 * W, 0.700 * H, big, sx * -26),
            (0.5 * W + sx * 0.40 * W, 0.180 * H, 0.215, sx * 16),
            (0.5 * W + sx * 0.08 * W, 0.500 * H, 0.082, sx * 38)]
    out = []
    for i, (px, py, dd, deg) in enumerate(plan):
        if i >= len(items):
            break
        out.append(place(artl, items[i], px, py, base * dd,
                         deg + rnd.uniform(-6, 6), ink, shadow=kw.get("shadow", 0)))
    if sx > 0:      # 大件在左，字在右上
        return out, (0.360 * W, 0.105 * H, 0.600 * W, 0.350 * H)
    return out, (0.040 * W, 0.105 * H, 0.600 * W, 0.350 * H)


def g_ring(artl, sp, W, H, rnd, ink, **kw):
    """疏环：四小撮叶子围成一圈，中间空出来写字。

    上一版 26 片等距绕一圈 = 花圈。这一版只放 **9 片、分四撮**：
    撮与撮之间留 60°–70° 的空，圈才透气；四撮的尺度按上/下分开
    （下缘近、上缘远），一眼就知道这是一圈有远近的东西，不是贴纸带。
    """
    base = min(W, H)
    cx, cy = 0.500 * W, 0.455 * H
    rx, ry = 0.400 * W, 0.345 * H
    clusters = [(96, 0.300, 3), (166, 0.220, 2), (238, 0.155, 2), (310, 0.190, 2)]
    items = (sp * 3)[:sum(c[2] for c in clusters)]
    j, plan = 0, []
    for (a, dm, k) in clusters:
        t0 = math.radians(a)
        d0 = base * dm
        tx, ty = -rx * math.sin(t0), ry * math.cos(t0)
        tn = math.hypot(tx, ty) or 1.0
        tx, ty = tx / tn, ty / tn
        nx, ny = math.cos(t0), math.sin(t0)
        for i in range(k):
            d = d0 * (1.0 if i == 0 else rnd.uniform(0.54, 0.72))
            off = (i - (k - 1) / 2.0) * d0 * 0.74 * rnd.uniform(0.85, 1.15)
            px = cx + rx * math.cos(t0) + tx * off + nx * rnd.uniform(-0.01, 0.02) * d0
            py = cy + ry * math.sin(t0) + ty * off + ny * rnd.uniform(-0.01, 0.02) * d0
            deg = math.degrees(math.atan2(ry * math.cos(t0), -rx * math.sin(t0))) + 90 \
                + rnd.uniform(-26, 26)
            plan.append((py, px, d, deg, items[j]))
            j += 1
    plan.sort(key=lambda p: p[0])
    out = []
    for py, px, d, deg, it in plan:
        out.append(place(artl, it, px, py, d, deg, ink, shadow=kw.get("shadow", 0)))
    return out, (0.150 * W, 0.235 * H, 0.700 * W, 0.330 * H)


def g_drift(artl, sp, W, H, rnd, ink, **kw):
    """吹散：一簇叶子从下角斜着飘向中间，越飘越小、越飘越散。

    "摆个造型"最省事的一种造型是**一条有方向的斜线**：眼睛跟着走，
    大小递减告诉人远近。只走半程 —— 走到对角，字就没地方站了（试过，
    标题顶在叶子上，一个字都读不出）。重的一头压在角上，另一头让给字。
    """
    base = min(W, H)
    sx = 1 if rnd.random() < 0.5 else -1
    p0 = (0.5 * W - sx * 0.46 * W, 1.020 * H)
    p1 = (0.5 * W - sx * 0.34 * W, 0.840 * H)
    p2 = (0.5 * W - sx * 0.06 * W, 0.600 * H)
    p3 = (0.5 * W + sx * 0.14 * W, 0.375 * H)
    pts = _bez(p0, p1, p2, p3, 220)
    ts = [0.04, 0.18, 0.32, 0.45, 0.57, 0.68, 0.78]
    ds = [0.375, 0.305, 0.240, 0.185, 0.140, 0.100, 0.068]
    items = (sp * 2)[:len(ts)]
    out = []
    for i, (t, dm) in enumerate(zip(ts, ds)):
        idx = int(t * (len(pts) - 1))
        x, y = pts[idx]
        x2, y2 = pts[min(len(pts) - 1, idx + 5)]
        ang = math.atan2(y2 - y, x2 - x)
        off = base * dm * 0.36 * (1 if i % 2 == 0 else -1) * rnd.uniform(0.35, 1.15)
        px = x + math.cos(ang + math.pi / 2) * off
        py = y + math.sin(ang + math.pi / 2) * off
        out.append(place(artl, items[i], px, py, base * dm * rnd.uniform(0.95, 1.05),
                         math.degrees(ang) + 90 + rnd.uniform(-32, 32), ink,
                         shadow=kw.get("shadow", 0)))
    if sx > 0:
        return out, (0.335 * W, 0.075 * H, 0.630 * W, 0.350 * H)
    return out, (0.035 * W, 0.075 * H, 0.630 * W, 0.350 * H)


def g_stack(artl, sp, W, H, rnd, ink, **kw):
    """侧堆：右边缘叠两撮，左边一列字。堆不是等距串，是一撮压一撮。"""
    base = min(W, H)
    cl = [(0.700, 0.310, 2), (0.410, 0.170, 2)]
    items = (sp * 2)[:sum(c[2] for c in cl)]
    out, j = [], 0
    for (cy, dm, k) in cl:
        for i in range(k):
            px = (0.855 + rnd.uniform(-0.02, 0.02)) * W + (0.055 * W * (1 if i else 0)) * rnd.choice((-1, 1))
            py = cy * H + (0.030 * H if i else 0) * rnd.choice((-1, 1))
            out.append(place(artl, items[j], px, py,
                             base * dm * (1.0 if i == 0 else rnd.uniform(0.62, 0.80)),
                             rnd.uniform(-12, 12), ink, shadow=kw.get("shadow", 0)))
            j += 1
    d = ImageDraw.Draw(artl)
    d.line([(0.640 * W, 0.150 * H), (0.640 * W, 0.800 * H)],
           fill=P._rgb(ink) + (46,), width=max(1, int(base * 0.0015)))
    return out, (0.055 * W, 0.160 * H, 0.530 * W, 0.520 * H)


GESTURES = {"arc": g_arc, "corner": g_corner, "shelf": g_shelf,
            "hanging": g_hanging, "field": g_field, "stack": g_stack,
            "hero": g_hero, "drift": g_drift, "ring": g_ring, "grid": g_grid}
NEED = {"arc": 7, "corner": 6, "shelf": 5, "hanging": 3, "field": 4, "stack": 4,
        "hero": 3, "drift": 7, "ring": 9, "grid": 6}

# 题材 → 手势优先级。有"上下"的东西不进 arc；叶子花雪才配围。
CAT_GESTURES = {
    "秋季": ("ring", "ring", "hero", "corner"),
    "冬季": ("ring", "hanging", "hero", "shelf"),
    "春季": ("ring", "ring", "hero", "corner"),
    "夏季": ("ring", "hero", "corner", "shelf"),
    "植物": ("ring", "corner", "hero", "shelf"),
    "生活": ("shelf", "corner", "stack"),
    "文房": ("shelf", "corner", "stack"),
    "纸品": ("shelf", "corner", "field"),
    "文具": ("shelf", "corner", "field"),
    "厨房": ("shelf", "corner", "stack"),
    "食物": ("shelf", "corner", "field"),
    "果蔬": ("shelf", "arc", "field"),
    "家居": ("shelf", "corner", "stack"),
    "数码": ("shelf", "corner", "stack"),
    "工具": ("shelf", "corner", "stack"),
    "乐器": ("corner", "field", "shelf"),
    "运动健康": ("shelf", "corner", "stack"),
    "宠物": ("field", "corner", "shelf"),
    "学术": ("stack", "shelf", "corner"),
    "数理": ("field", "corner", "stack"),
    "天文": ("field", "stack", "corner"),
    "科学仪器": ("shelf", "corner", "field"),
    "化学生物": ("field", "shelf", "corner"),
    "工程": ("shelf", "stack", "corner"),
    "装饰": ("hanging", "arc", "corner"),
    "节假": ("hanging", "arc", "field"),
}

GROUND_WHERE = {"arc": "bottom", "shelf": "bottom", "corner": "bl", "ring": "bottom",
                "hanging": "top", "field": "br", "stack": "right",
                "hero": "bl", "drift": "br"}


# ------------------------------------------------------------------ 字
_JC = {"tok": None}


def _tokens(text):
    """汉字按词切（jieba）。折行切在词中间（"风把秋/天吹到了"）比断句更刺眼。"""
    if _JC["tok"] is None:
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                import jieba
            jieba.setLogLevel(60)
            _JC["tok"] = jieba
        except Exception:
            _JC["tok"] = False
    if not _JC["tok"]:
        return [text]
    try:
        return [w for w in _JC["tok"].lcut(text) if w]
    except Exception:
        return [text]


PUNCT = "，。、：；！？·—…）」』”’"
BAD_START = "的了着过地得们吗呢吧啊呀嘛" + PUNCT
BAD_END = "第把被和在是与对为一个这那每各"


def _cuts(text, k):
    """k 段的所有可切点（词边界），按"离均分点近 + 不落在虚词上"排序。"""
    n = len(text)
    if k <= 1:
        return []
    b, acc = [], 0
    for w in _tokens(text):
        acc += len(w)
        if 0 < acc < n:
            b.append(acc)
    b = sorted(set(b + [i + 1 for i, c in enumerate(text) if c in PUNCT and i + 1 < n]))

    def score(j, ideal):
        s = abs(j - ideal) / max(1.0, n)
        if text[j] in BAD_START:
            s += 0.55
        if text[j - 1] in BAD_END:
            s += 0.35
        if text[j - 1] in PUNCT:
            s -= 0.30
        return s

    out, prev = [], 0
    for i in range(1, k):
        ideal = n * i / k
        cand = [j for j in b if j > prev + 0 and j < n - (k - i)]
        if not cand:
            return None
        j = min(cand, key=lambda x: score(x, ideal))
        out.append(j)
        prev = j
    return out


def _lines(text, f, inner, k=None):
    """折成 k 行：优先词边界，其次均分；每行都要放得下。"""
    n = len(text)
    ks = [k] if k else [1, 2, 3, 4]
    for kk in ks:
        if kk > 1 and n < kk * 2:
            continue
        cs = _cuts(text, kk)
        if cs is None:
            continue
        cuts = [0] + cs + [n]
        ls = [text[cuts[i]:cuts[i + 1]] for i in range(kk)]
        if all(s and f.getlength(s) <= inner for s in ls):
            return ls
    if k:
        return None
    return P._wrap(text, f, inner)


LAST_TYPE = {}


def type_block(img, box, *, title, sub="", meta="", ink="#20201D", align="center",
               serif=True, W=900, track=0.05, top_bias=0.26, max_size=96,
               ornament=True):
    """把字排进一块**量出来的空**里。

    先试一行、两行、三行，各求"能放下的最大字号"，取**够大且行数少**的那个：
    字号先掉到 0.72 倍以下才换行数，否则宁可小一号也不把标题拆成三行。
    带一枚"落款"式的小饰线（两道波 + 三道短线，code 画的）——
    印刷品上有这一笔，纸才像被"排"过，而不是字浮在背景上。
    """
    x, y, w, h = [float(v) for v in box]
    kind = "serif" if serif else "sans"
    sc = W / 900.0
    d = ImageDraw.Draw(img)
    body = P._rgb(ink)
    muted = P._mix(body, P._rgb("#FFFCF5"), 0.38)
    inner = w - 2 * int(w * 0.06)

    meta_sz = max(10, int(12.5 * sc))
    sub_sz = max(12, int(16.5 * sc))
    target = int(min(h * 0.50, max_size * sc))
    best, best_sc = None, -9
    for k in (1, 2, 3):
        if k > 1 and len(title) < k * 2:
            continue
        size = target
        while size >= int(19 * sc):
            f = P.font(kind, size)
            lh = int(size * 1.32)
            ls = _lines(title, f, inner, k)
            if ls and len(ls) * lh <= h * 0.74:
                break
            size -= 2
        if size < int(19 * sc):
            continue
        fit = size / float(target) - 0.055 * (k - 1)
        if fit > best_sc:
            best_sc = fit
            best = (P.font(kind, size), int(size * 1.32), _lines(title, P.font(kind, size), inner, k))
        if size >= target * 0.80:
            break
    if not best:
        f = P.font(kind, int(22 * sc))
        best = (f, int(30 * sc), _lines(title, f, inner) or [title])
    f, lh, ls = best
    size = f.size
    LAST_TYPE.update({"title": size, "sub": sub_sz if sub else 0,
                      "meta": meta_sz if meta else 0, "lines": len(ls)})

    fsub = P.font("sans_r", sub_sz)
    subs = P._wrap(sub, fsub, int(inner * 0.94))[:3] if sub else []
    if len(subs) > 1 and len(subs[-1]) <= max(3, len(subs[0]) // 2):
        k, n = len(subs), len(sub)
        cuts = [round(i * n / k) for i in range(k + 1)]
        subs = [sub[cuts[i]:cuts[i + 1]] for i in range(k)]
    slh = int(sub_sz * 1.9)

    total = (len(ls) * lh
             + (int(16 * sc) + len(subs) * slh if subs else 0)
             + (meta_sz + int(20 * sc) if meta else 0)
             + (int(34 * sc) if ornament else 0))
    yy = y + max(0, (h - total) * (0.5 if align == "center" else top_bias))

    def put(text, sz, font_, color, tr):
        tw = CV._tw(text, "sans_r" if font_ is fsub else kind, sz, tr)
        if align == "center":
            xx = x + (w - tw) / 2
        elif align == "right":
            xx = x + w - tw - int(w * 0.06)
        else:
            xx = x + int(w * 0.06)
        CV._tracked(d, (xx, yy), text, font_, color, tr, sz,
                    "sans_r" if font_ is fsub else kind)

    if meta:
        mt = "　".join(meta) if isinstance(meta, (list, tuple)) else meta
        put(mt, meta_sz, P.font("sans_r", meta_sz), muted, 0.16)
        yy += meta_sz + int(20 * sc)
    # 标题带：给 C8（Z 型动线：标题要在视线上半段）量的两个数
    LAST_TYPE["title_top"] = int(yy)
    for ln in ls:
        put(ln, size, f, body, track)
        yy += lh
    LAST_TYPE["title_bottom"] = int(yy)
    if subs:
        yy += int(16 * sc)
        rw = int(34 * sc)
        if align == "center":
            rx = x + (w - rw) / 2
        elif align == "right":
            rx = x + w - rw - int(w * 0.06)
        else:
            rx = x + int(w * 0.06)
        d.rectangle([rx, yy, rx + rw, yy + max(1, int(1.5 * sc))],
                    fill=P._mix(body, P._rgb("#FFFCF5"), 0.55))
        yy += int(19 * sc)
        for ln in subs:
            put(ln, sub_sz, fsub, muted, 0.0)
            yy += slh
    if ornament:
        yy += int(16 * sc)
        x0 = (x + (w - 0.22 * W) / 2 if align == "center"
              else (x + w - 0.22 * W - int(w * 0.06) if align == "right"
                    else x + int(w * 0.06)))
        CV.wave(d, x0, x0 + 0.22 * W, yy, amp=2.6 * sc, period=42 * sc,
                color=P._rgb(ink) + (58,), width=max(1, int(1.4 * sc)))
        CV.stripes(d, x0 + 0.045 * W, yy + int(7 * sc), n=3,
                   gap=int(5 * sc), lens=(1.0, 0.55, 0.30),
                   base_len=int(0.075 * W), color=P._rgb(ink) + (52,),
                   width=max(1, int(1.2 * sc)), align="left")
    return yy


def _hall_lum(img, box):
    """字框里的平均明度（0=黑 1=白）。用来决定要不要反白。"""
    x, y, w, h = [int(v) for v in box]
    sub = img.crop((max(0, x), max(0, y), min(img.size[0], x + w), min(img.size[1], y + h)))
    if not sub.size[0] or not sub.size[1]:
        return 1.0
    a = np.asarray(sub.convert("RGB").resize((32, 32)), np.float32) / 255.0
    return float((a @ np.array([0.299, 0.587, 0.114], np.float32)).mean())


# ------------------------------------------------------------------ 找空
def _inter(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x = max(ax, bx)
    y = max(ay, by)
    r = min(ax + aw, bx + bw) - x
    s = min(ay + ah, by + bh) - y
    return max(0.0, r) * max(0.0, s)


def _fit_hole(hole, placed, W, H):
    """文字框避开已放的物件：挪一挪、收一收，取"被压得最少"的那个。

    设计好的框只是**意图**；叶子真的压到字上（ginkgo 盖住"上"）时，
    框得让 —— 宁可偏一点，不能让字缺一笔。
    """
    if not hole:
        return hole, 0.0
    x0, y0, w0, h0 = hole
    best = None
    for dy in (0, -0.030, 0.030, -0.060, 0.060):
        for dx in (0, -0.035, 0.035):
            for ws in (1.0, 0.90, 0.80):
                w = w0 * ws
                x = min(max(x0 + dx * W, 0.045 * W), W - w - 0.045 * W)
                y = min(max(y0 + dy * H, 0.040 * H), H - h0 - 0.040 * H)
                box = (x, y, w, h0)
                pad = 0.018 * W
                cov = sum(_inter(box, (p[0] - pad, p[1] - pad,
                                       p[2] + 2 * pad, p[3] + 2 * pad))
                          for p in placed) / max(1.0, w * h0)
                sc = cov * 10 + abs(dy) * 2.0 + abs(dx) * 1.2 + (1 - ws) * 0.8
                if best is None or sc < best[0]:
                    best = (sc, box, cov)
                if cov <= 0.002:
                    break
            if best and best[2] <= 0.002:
                break
        if best and best[2] <= 0.002:
            break
    return best[1], round(best[2], 3)


def find_hole(placed, W, H, prefer=("top",), ink_map=None):
    """在纸上找一块最空的矩形放字。

    候选是九块"像版面的框"，按被物件压住的面积排序，再按手势的先验打破平局。
    先验只用来打破平局，不许盖过"这里是空的"这个事实。
    """
    cands = [(0.10, 0.075, 0.80, 0.330), (0.10, 0.120, 0.80, 0.300),
             (0.10, 0.520, 0.80, 0.340), (0.06, 0.130, 0.46, 0.420),
             (0.48, 0.130, 0.46, 0.420), (0.06, 0.300, 0.44, 0.400),
             (0.50, 0.320, 0.44, 0.380), (0.18, 0.290, 0.64, 0.320),
             (0.10, 0.600, 0.72, 0.260)]
    cands = [(a * W, b * H, c * W, e * H) for (a, b, c, e) in cands]
    prior = {"top": (0.5, 0.20), "bottom": (0.5, 0.66), "left": (0.26, 0.42),
             "right": (0.74, 0.42), "center": (0.5, 0.44)}
    best = None
    for c in cands:
        area = c[2] * c[3]
        pad = 0.018 * W
        cov = sum(_inter(c, (p[0] - pad, p[1] - pad, p[2] + 2 * pad, p[3] + 2 * pad))
                  for p in placed) / max(1.0, area)
        cx, cy = (c[0] + c[2] / 2) / W, (c[1] + c[3] / 2) / H
        praw = min(math.hypot(cx - prior[p][0], cy - prior[p][1])
                   for p in prefer if p in prior)
        ink = 0.0
        if ink_map is not None:
            sub = ink_map[int(c[1]):int(c[1] + c[3]), int(c[0]):int(c[0] + c[2])]
            ink = float(sub.mean()) if sub.size else 0.0
        sc = cov * 8.0 + ink * 1.5 + praw * 0.60 + (4.0 if cov > 0.012 else 0.0)
        if best is None or sc < best[0]:
            best = (sc, c, round(cov, 3))
    return best[1], best[2]


# ------------------------------------------------------------------ 整张
def _resolve_picks(picks, need, cat, by_style=True):
    """AI 点的素材名 → 够用的 items（每个物件多带几种画法，供上层成套）。"""
    try:
        from services import illust_catalog as IC
    except Exception:
        return [], {"error": "illust_catalog 不可用"}
    names = picks if not isinstance(picks, str) else \
        [x for x in picks.replace("，", ",").split(",") if x.strip()]
    if not names:
        return [], {}
    per = 3 if by_style else min(3, max(1, -(-need // max(1, len(names)))))
    r = IC.resolve(names, cat=cat, per=per, by_style=by_style)
    info = {"picks": list(names), "per": per,
            "missing": r.get("missing") or [],
            "fuzzy": r.get("fuzzy") or [],
            "mono": r.get("mono") or 0}
    if not r.get("items"):
        info["error"] = r.get("error") or "点名素材全部落空"
        return [], info
    return r["items"], info


def _organic(sp) -> int:
    """这批素材里有几件是"长在枝上的"（叶/花/枝/果），corner 才挂得住。"""
    global _BASE_CAT
    if _BASE_CAT is None:
        try:
            from services import illust_lib as L
            _BASE_CAT = {it.get("base"): it.get("cat") for it in L.elements("")}
        except Exception:
            _BASE_CAT = {}
    cats = {"秋季", "冬季", "春季", "夏季", "植物", "果蔬", "装饰"}
    return sum(1 for x in sp if _BASE_CAT.get(x[1]) in cats)


_BASE_CAT = None


def _harmonize(sp):
    """AI 点名之后，**选一套画法**，再逐个物件回选。返回 (sprites, 报告)。

    分工要清楚：AI 决定"配什么"（枫叶/银杏/栗子），
    代码决定"用哪张"（同一套印出来的）。

    上一版只在**已经取好的那一张**里投票，物件没有该画法就回退成"随便一张"，
    等于票投完了还是三家店的货（科学类 5 件能混出 3 种画法）。
    现在两级：
      1. 先按**族**投（色块族 / 线条族）—— 这两族混在一起最刺眼；
      2. 再在族内选覆盖物件最多的画法，每个物件**回它的全部姿态**。
    没有这个族的物件**放下**（不替换成别的），在报告里如实写出来。
    """
    from collections import Counter, defaultdict
    by_base = defaultdict(list)
    for x in sp:
        by_base[x[1]].append(x)

    def st(x):
        return x[3] if len(x) > 3 and x[3] else ""

    # 族：按"有没有色块"分。同族不同画法（水彩 vs 平涂）能看，
    # 跨族（色块 vs 单线）一眼是两家店。
    fams, fam_n = defaultdict(set), Counter()
    for b, xs in by_base.items():
        for x in xs:
            f = FAMILY.get(st(x).lower(), "fill")
            fams[f].add(b)
            fam_n[f] += 1
    best_fam = max(fams, key=lambda f: (len(fams[f]), fam_n[f]))
    bases = {b for b in by_base if best_fam in
             {FAMILY.get(st(x).lower(), "fill") for x in by_base[b]}}

    votes = Counter()
    for b in bases:
        for s in {st(x) for x in by_base[b] if FAMILY.get(st(x).lower(), "fill") == best_fam}:
            votes[s] += 1
    best = max(votes.items(), key=lambda kv: (kv[1], -STYLE_RANK.get(kv[0], 20)))[0] \
        if votes else ""

    pos = {id(x): i for i, x in enumerate(sp)}
    out, dropped = [], []
    for b, xs in by_base.items():
        if b not in bases:
            dropped.append(b)          # 画法不搭 → 不用，也不换别的
            continue
        cand = [x for x in xs if FAMILY.get(st(x).lower(), "fill") == best_fam]
        if not cand:
            continue
        # 该物件没有主画法时，退到**别处也用得最多**的那种，
        # 而不是随手拿第一张 —— 这样整个版面里的画法种类最少。
        pick_st = best if any(st(x) == best for x in cand) else max(
            {st(x) for x in cand},
            key=lambda s: (sum(1 for v in by_base.values()
                               for y in v if st(y) == s), -STYLE_RANK.get(s, 20)))
        hit = [x for x in cand if st(x) == pick_st] or cand[:1]
        out.extend(hit)
    out.sort(key=lambda x: pos.get(id(x), 99))
    rep = {"harmony": {"family": best_fam, "style": best,
                       "bases": len(bases), "dropped": dropped,
                       "style_mix": len(out) and len({st(x) for x in out}) > 1}}
    return out, rep


def compose(items, *, picks=(), literal=False, cat="", gesture="", hero=(),
            w=900, h=1080, ink="#B4451F",
            paper="#FBF7EE", keys=("橙", "黄"), color="", seed=0,
            title="", sub="", meta="", folio="", serif=True, texts=True,
            fade=0.015, shadow=0, strength=1.15, where="", align="",
            diver=1, max_size=96, treat="", fit=False):
    """一张"造型"封面。返回 (图, info)。

    picks: AI 从目录里点名的素材（base 名 / 中文注 / 题材/base）。
      **点名了就照点名用**：不再按题材表、画法、hero 名单重排，
      只保留排版需要的规则（谁当主角、谁出画、谁让字）。
      点不到的名字会进 info["missing"]，如实上报，绝不静默换货。
    """
    rnd = random.Random(seed or 7)
    order = CAT_GESTURES.get(cat) or ("corner", "shelf", "arc")
    gs = gesture or order[seed % len(order)]
    if gs not in GESTURES:
        gs = "corner"

    info = {}
    need = max(4, NEED.get(gs, 5))
    if picks:
        _it, _inf = _resolve_picks(picks, need, cat)
        info.update(_inf)
        if _it:
            items, literal = _it, True

    raw = CV.sprites(items, cat, color=color, keep_all=literal)
    if not raw:
        return None, {"error": "no sprite", **info}

    if literal:
        sp, _hz = _harmonize(raw)
        info.update(_hz)
    else:
        sp = _choose_style(raw)
    if hero and not literal:
        hit = [x for x in sp if CV._match(x[1], hero)] or \
              [x for x in raw if CV._match(x[1], hero)]
        if len(hit) >= 3:
            sp = hit
    mono = sum(1 for x in sp if len(x) > 2 and x[2]) / max(1, len(sp))

    sp = pick(sp, max(4, NEED.get(gs, 5)), ink, rnd,
              diver=(2 if literal else max(1, diver if mono < 0.6 else 1)),
              prio=None if literal else (tuple(hero) if hero else None),
              # 果实类"不能放大"是排版规则，AI 选了它也不该当主角
              skip_accent=gs in ("ring", "hero", "drift", "hanging"),
              keep_branch=literal)
    if treat in ("duo", "duo2"):
        paper_hex = paper
        acc = P._mix(ink, paper_hex, 0.55)
        sp = [(_duo(x[0], ink, paper_hex, acc if treat == "duo2" else None),
               x[1], x[2]) + (x[3:] if len(x) > 3 else ()) for x in sp]

    # 构图合不合用，由代码把关（AI 只决定"配什么"，它没有每个物件的像素）。
    # corner 是"一枝横伸进来、叶挂在枝上"：书、杯、钟这些立着的东西挂不上去，
    # 硬挂就成了几件小图标浮在纸边 —— 宽高比看不出来（杯子也是横的），
    # 要看它是"长在枝上的"还是"摆在桌上的"。
    if gs == "corner" and sp and _organic(sp) < 2:
        gs = "shelf"
        info["gesture_swap"] = "corner→shelf（这批不是枝叶花果，挂不住）"
        need = max(4, NEED.get(gs, 5))
    if gs == "hanging" and sp:
        tall = sum(1 for x in sp if x[0].height >= 1.5 * x[0].width)
        if tall < 2:
            gs = "drift"
            info["gesture_swap"] = "hanging→drift（没有垂得下来的东西）"
            need = max(4, NEED.get(gs, 5))

    gm = where or GROUND_WHERE.get(gs, "bottom")
    # 网格构图不铺墨底：一摊墨等于给这张"图鉴"加了一条地平线，
    # 上下两行物件被切成两个世界，对齐就白排了。
    if gs == "grid" and not where:
        gm = "none"
    layer = None
    ink_map = None
    if mono > 0.6 and gm in ("bl", "br", "left", "right"):
        gm = "bottom"          # 线稿只配"一条地"，不配"一摊墨"：摊在中间像块污渍
    # 线稿是细线，缩到 0.2W 就没了；必须放大 + 不上墨底，靠纸吃线
    D_SCALE[0] = 1.32 if mono > 0.6 else 1.0
    if mono > 0.6:
        gm = "none"
    if gm != "none":
        # 线稿（几何体/蚀刻）跟大块墨底同色，会被吞掉：墨只上淡一半
        st = strength \
            * (0.78 if gs in ("shelf", "stack") else 1.0)
        layer = wash(w, h, paper=paper, keys=keys, seed=seed, strength=st,
                     where=gm)
        a = np.asarray(layer.split()[3].resize((w // 8, h // 8)), np.float32)
        ink_map = np.clip(a / 255.0, 0, 1)

    artl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # 点名点得比构图需要的少（环要 9 件、只点了 2 件）时，各手势内部会越界。
    # 这里补足到 need：重复用同一件（换尺寸/角度），并在 info 里如实记一笔，
    # 让报告去说"素材不够"，而不是让画图直接抛 IndexError。
    _uniq = len({x[1] for x in sp})
    _short = max(0, need - len(sp))
    if _short and sp:
        sp = (sp * (need // len(sp) + 2))[:need]
    kw = {}
    if gs == "corner":
        kw["side"] = "bl" if (seed % 2 == 0) else "br"
    placed, hole = GESTURES[gs](artl, sp, w, h, rnd, ink, shadow=shadow, **kw)

    if hole is not None:
        hole, cov = _fit_hole(hole, placed, w, h)
    if hole is None:
        prefer = {"field": ("left", "center"), "arc": ("top",),
                  "shelf": ("top",), "corner": ("top",),
                  "hanging": ("bottom", "center"), "stack": ("left",),
                  "hero": ("top",)}.get(gs, ("center",))
        if gs == "corner" and kw.get("side") == "br":
            prefer = ("top", "left")
        hole, cov = find_hole(placed, w, h, prefer=prefer, ink_map=ink_map)
        hole, cov = _fit_hole(hole, placed, w, h)
    else:
        cov = 0.0

    # 无字图（内文插图）：封面那套要"给标题留一块空"，所以画完总有一大片
    # 白。内文图没有字，那片空就是死白。按实际内容裁到边界、再放大填满画框。
    if fit and not texts:
        bb = artl.getbbox()
        if bb:
            art2 = artl.crop(bb)
            k = min(w * 0.90 / max(1, art2.width), h * 0.86 / max(1, art2.height))
            art2 = art2.resize((max(1, int(art2.width * k)),
                                max(1, int(art2.height * k))), Image.LANCZOS)
            artl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            artl.alpha_composite(art2, ((w - art2.width) // 2,
                                        (h - art2.height) // 2))
            placed = [((w - art2.width) // 2, (h - art2.height) // 2,
                       art2.width, art2.height)]

    canvas = Image.new("RGBA", (w, h), P._rgb(paper) + (255,))
    if layer is not None:
        canvas = Image.alpha_composite(canvas, layer)
    canvas = Image.alpha_composite(canvas, artl)

    if not align:
        align = {"stack": "left", "corner": "left", "field": "left",
                 "hero": "center"}.get(gs, "center")
    tink = ink
    if texts and title:
        # 字落在深墨上就反白。深墨上排深字，怎么调都不干净；
        # 反过来印（米白字压在蓝墨上）反而像正经封面。
        lum = _hall_lum(canvas, hole)
        if lum < 0.62:
            tink = P._mix(paper, "#FFFFFF", 0.55)
        type_block(canvas, hole, title=title, sub=sub, meta=meta, ink=tink,
                   align=align, serif=serif, W=w, max_size=max_size)
    if folio:
        P.small_text(canvas, (hole[0] + 10, hole[1] + hole[3] + 10), folio,
                     size=int(10 * w / 900), color=P._mix(ink, "#FFFFFF", 0.45),
                     track=0.18, maxw=int(hole[2]))

    canvas = P._grain(canvas, seed=int(seed or 3) % 97)
    if fade:
        hh = canvas.size[1]
        a = np.asarray(canvas.split()[3], np.float32) / 255.0
        ramp = np.clip((1.0 - np.mgrid[0:hh, 0:canvas.size[0]][0]
                        .astype(np.float32) / max(1, hh - 1)) / fade, 0, 1)
        canvas.putalpha(Image.fromarray(
            (np.clip(a * ramp, 0, 1) * 255).astype(np.uint8), "L"))
    # 量给"排版规则"看的一组数：字阶、留白、出血、重心。
    # 规则要能算出"违反哪一条"，而不是靠我再盯一遍图。
    _boxes = [tuple(int(v) for v in b) for b in placed]
    _area = sum(max(0, b[2]) * max(0, b[3]) for b in _boxes)
    # 覆盖率按**实际不透明像素**算，不按 bbox：
    # 一片叶子的 bbox 里大半是透明的，按框算会把稀疏环报成"太满"。
    _fill_px = float((np.asarray(artl.split()[3], np.float32) > 25).mean())
    # 左右配重：两半各有多少不透明像素（C9）。单侧构图不看这一条，
    # 但数还是要量出来 —— 规则层决定用不用它。
    _am = np.asarray(artl.split()[3], np.float32) > 25
    _l = float(_am[:, :w // 2].mean())
    _r = float(_am[:, w // 2:].mean())
    _bal = (max(_l, _r) / max(1e-6, min(_l, _r))) if min(_l, _r) > 1e-4 else 9.9
    _ink = 0.0
    if layer is not None:
        _a = np.asarray(layer.split()[3], np.float32) / 255.0
        _ink = float((_a > 0.15).mean())
    _cx = sum((b[0] + b[2] / 2.0) * b[2] * b[3] for b in _boxes) / max(1.0, _area)
    _cy = sum((b[1] + b[3] / 2.0) * b[2] * b[3] for b in _boxes) / max(1.0, _area)
    return canvas, {"hole": tuple(int(v) for v in hole), "gesture": gs,
                    "cover": cov, "sprites": len(sp),
                    "placed": len(placed), "canvas": (w, h),
                    "boxes": _boxes, "fill": round(_fill_px, 3),
                    "ink": round(_ink, 3), "centroid": (round(_cx), round(_cy)),
                    "balance": round(min(_bal, 9.9), 2),
                    "short": _short, "uniq": _uniq, "want": need,
                    "type": dict(LAST_TYPE),
                    "styles": sorted({x[3] for x in sp if len(x) > 3 and x[3]}),
                    **info}


def save(img, key, **kw):
    os.makedirs(OUT, exist_ok=True)
    hh = hashlib.md5((key + "|compose|" + str(kw)).encode()).hexdigest()[:8]
    name = f"{key}-compose-{hh}.png"
    img.save(os.path.join(OUT, name), optimize=True)
    return "data/illust/templates/_poster/" + name
