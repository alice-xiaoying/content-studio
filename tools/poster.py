# -*- coding: utf-8 -*-
"""海报 / 版面构图器（第 89 批）—— 插图不再"排一行"，而是进"图版"。

诊断（用户原话："纯粹是把它摆上去""没有排版的样子"）：
  1. 没有主体：7 个等大元素等距排列，读者不知道该看哪个。
  2. 没有裁切：素材整张摆上去，四周一圈透明边 → 贴纸。
  3. 没有前后：全在同一层，谁压谁说不清。
  4. 没有统一色调：8 个全彩图标并排 = 剪贴画。
  5. **最要命：图文没有关系**。字飘在图旁边的空气里，图和文互不相干，
     所以再怎么摆都像 PPT 堆叠。

这一版换掉的三个假设：

  - **插画不承担版面，版面由几何与字体承担。** 插画装进"图版"（plate）：
    有底色、有细边框、内部自带小构图的矩形，像期刊插图 / 展览海报。
    单件素材放大到 900px 只会得到"放大的图标"。
  - **图版内部才做构图**：主体按角锚定、轻微出血，配角压住它一角，
    点缀在反角；整块压成一个墨色的明度阶（duotone）。
  - **图文必须咬合**：标题板压在图上（反白）、标题栏紧贴图版边缘、
    或图版压住标题一角。`metrics()` 量"标题有多少面积落在图上"。

微信侧落地：图版是 `<img>`，标题环绕它（float 微信支持），或图版当背景 +
负 margin 压板。都不用 position:absolute。
"""
import hashlib
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "illust", "templates", "_poster")

FONTS = {
    "serif": r"C:\Windows\Fonts\Source Han Serif SC Heavy (TrueType).ttf",
    "sans": r"C:\Windows\Fonts\msyhbd.ttc",      # 必须带 CJK：NotoSans-Bold 没有汉字
    "sans_r": r"C:\Windows\Fonts\msyh.ttc",
}


_FCACHE = {}
_CMAPS = {}


def font(kind, size):
    key = (kind, int(size))
    if key in _FCACHE:
        return _FCACHE[key]
    try:
        f = ImageFont.truetype(FONTS.get(kind, FONTS["sans"]), max(8, int(size)))
    except Exception:
        f = ImageFont.truetype(FONTS["sans"], max(8, int(size)))
    _FCACHE[key] = f
    return f


def _cmap(kind):
    """字体里有哪些字。用来判断"这个字要不要换字体画"。

    Source Han Serif SC Heavy 是个**只含汉字、不含标点**的子集：
    "：·、，。—×" 全部渲染成豆腐块（"冬日市集：三十个摊位的暖"就是这么花的）。
    所以必须按字回退，不能整句换字体（换了标题的衬线气质就散了）。
    """
    if kind in _CMAPS:
        return _CMAPS[kind]
    cm = None
    try:
        from fontTools.ttLib import TTCollection, TTFont
        path = FONTS.get(kind)
        if path:
            try:
                cm = set(TTFont(path).getBestCmap())
            except Exception:
                cm = set()
                for f in TTCollection(path).fonts:
                    cm |= set(f.getBestCmap())
    except Exception:
        cm = None
    _CMAPS[kind] = cm
    return cm


def _font_for(ch, kind, size):
    cm = _cmap(kind)
    if cm and kind != "sans" and ord(ch) not in cm:
        return font("sans", size)
    return font(kind, size)


# ------------------------------------------------------------------ 基础
def _rgb(h):
    if isinstance(h, (tuple, list)):
        return tuple(int(v) for v in h[:3])
    h = (h or "#000000").lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _deep(hexcolor, vcap=0.66, smin=0.42):
    """海报用的墨色：压深一点。

    生活类的墨色是为"浅底小图标"定的（比如暖橙 #C97B3C），放大成一整块图版
    就发虚 —— 印在海报上的墨得有分量。只降明度、不动色相。
    """
    import colorsys
    r, g, b = [c / 255.0 for c in _rgb(hexcolor)]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    return "#%02X%02X%02X" % tuple(
        int(round(c * 255)) for c in colorsys.hsv_to_rgb(h, max(s, smin), min(v, vcap)))


def _mix(c1, c2, t):
    a, b = _rgb(c1), _rgb(c2)
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _trim(im):
    b = im.split()[3].getbbox()
    return im.crop(b) if b else im


def _solid(im):
    a = np.asarray(im.split()[3], dtype=np.float32) / 255.0
    return float((a > 0.35).mean())


def _load(paths):
    out = []
    for f in paths:
        p = f if os.path.isabs(f) else os.path.join(ROOT, f)
        if not os.path.exists(p):
            continue
        try:
            out.append(_trim(Image.open(p).convert("RGBA")))
        except Exception:
            continue
    return out


def prep(items, hero=()):
    """挑件顺序：主体（按 HERO 表）在前，其余**同画法**优先。

    一条硬规则：**一块图版里不混画法**。蚀刻是密排线、线框是疏线，
    混在一起像两个来源的素材硬拼；同一画法才"成套"。
    """
    norm = []
    for it in items:
        if isinstance(it, str):
            base = os.path.basename(it).split("__")[-1].rsplit("-", 1)[0]
            norm.append({"file": it, "base": base, "style": ""})
        else:
            norm.append(dict(it))
    seen, uniq = set(), []
    for it in norm:
        if it["base"] in seen:
            continue
        seen.add(it["base"])
        uniq.append(it)
    if not uniq:
        return []
    h = None
    for w in hero:
        h = next((it for it in uniq if it["base"] == w), None)
        if h:
            break
    if h is None:                     # HERO 没命中：用"块头"评分兜底
        def sc(it):
            p = os.path.join(ROOT, it["file"])
            if not os.path.exists(p):
                return 9
            im = _trim(Image.open(p).convert("RGBA"))
            ar = im.size[0] / max(1, im.size[1])
            return abs(math.log(max(ar, 1e-3))) + abs(_solid(im) - 0.55)
        h = min(uniq, key=sc)

    # ① 先保"同一画法"：不够 4 件才放宽（一块图版混两种画法 = 两套素材硬拼）
    st = h.get("style", "")
    same = [it for it in uniq if it.get("style") == st]
    pool = same if len(same) >= 4 else uniq

    # ② 再按 HERO 的优先级排 —— 秋季要的是叶子和橡果，
    #    不能让"稻草人"因为长宽比合适就排到第四个位置上去。
    rank = {w: i for i, w in enumerate(hero)}
    pool.sort(key=lambda it: (rank.get(it["base"], 99),
                              0 if it is h else 1))
    return [it["file"] for it in pool]


def cover(im, w, h):
    """填满再裁。contain 会留一圈透明边，那是贴纸，不是排版。"""
    w, h = max(2, int(w)), max(2, int(h))
    s = max(w / im.size[0], h / im.size[1])
    tw, th = max(w, int(im.size[0] * s + 0.5)), max(h, int(im.size[1] * s + 0.5))
    sp = im.resize((tw, th), Image.LANCZOS)
    return sp.crop(((tw - w) // 2, (th - h) // 2, (tw - w) // 2 + w, (th - h) // 2 + h))


def _paste(canvas, sp, x, y):
    """允许负坐标 / 越界 —— 出血全靠它。"""
    W, H = canvas.size
    sx, sy = max(0, -x), max(0, -y)
    dx, dy = max(0, x), max(0, y)
    w, h = min(sp.size[0] - sx, W - dx), min(sp.size[1] - sy, H - dy)
    if w <= 0 or h <= 0:
        return
    part = sp.crop((sx, sy, sx + w, sy + h))
    box = canvas.crop((dx, dy, dx + w, dy + h))
    canvas.paste(Image.alpha_composite(box, part), (dx, dy))


def duotone(im, ink, paper="#FBFAF7", invert=False, gamma=0.62, floor=0.74):
    """双色调：把素材压成"纸 → 墨"一条明度阶。

    第一版按亮度改 alpha，结果**浅色填充被压没了**：枫叶的奶油色填充
    lum≈0.85，alpha 掉到 0.1，整片叶子只剩一根轮廓，看着像个幽灵。
    正确做法是 alpha 基本不动（形状由它负责），只把**颜色**在纸与墨之间插值，
    再按墨浓度轻微收一点 alpha（浅的地方印得淡一点，像真印刷）。
    """
    a = np.asarray(im, dtype=np.float32) / 255.0
    lum = np.clip(a[:, :, :3] @ np.array([0.299, 0.587, 0.114], dtype=np.float32), 0, 1)
    # 按这张图**自己的**明度重新拉阶：平涂插画常常只有 0.35~0.55 三个色阶，
    # 不拉阶就直接压成一块单色影（手电筒、相机、三脚架全一个深度，看着像剪影）。
    solid = a[:, :, 3] > 0.25
    if solid.any():
        lo, hi = np.percentile(lum[solid], [4, 96])
        if hi - lo > 0.05:
            lum = np.clip((lum - lo) / (hi - lo), 0, 1)
    t = ((1.0 - lum) / 1.0).clip(0, 1) ** gamma          # 1 = 最深的墨
    lo, hi = np.array(_rgb(paper), np.float32), np.array(_rgb(ink), np.float32)
    if invert:
        lo, hi = hi, lo
    out = np.zeros_like(a)
    out[:, :, :3] = (lo[None, None, :] + (hi - lo)[None, None, :] * t[:, :, None]) / 255.0
    out[:, :, 3] = a[:, :, 3] * (floor + (1.0 - floor) * t)
    return Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8), "RGBA")


# ------------------------------------------------------------------ 图版
def contain(im, w, h):
    """缩到框内，不裁 —— 场景式图版要保住主体完整。"""
    s = min(max(2, int(w)) / im.size[0], max(2, int(h)) / im.size[1])
    return im.resize((max(2, int(im.size[0] * s)), max(2, int(im.size[1] * s))),
                     Image.LANCZOS)


# 场景式图版的四个位置（图版内归一化）：大件在左、一路往右下递减、最后一件出血。
# 为什么不是"一排等大"：等大排序没有主次；递减 + 对角才有人眼愿意走的动线。
SCENE = [(0.010, 0.045, 0.425, 0.905),
         (0.452, 0.225, 0.262, 0.510),
         (0.730, 0.470, 0.230, 0.395),
         (0.762, 0.050, 0.278, 0.285)]


def plate(artl, rect, files, ink, paper, *, invert=False, border=True,
          radius=0, mode="fill", seed=0):
    """一块图版：底色 + 内部小构图 + 细边框。

    mode="fill"   窄图版（图条/缩略）：cover 填满再裁。
    mode="scene"  大图版：**一个图标放大铺满只会得到"放大的图标"**，
                  改成四件按对角递减摆开、最后一件出血 —— 才有"一幅图"的意思。
    """
    x, y, w, h = [int(v) for v in rect]
    if w < 8 or h < 8:
        return {}
    bg = _mix(paper, ink, 0.93) if invert else _mix(paper, ink, 0.085)
    d = ImageDraw.Draw(artl)
    if radius:
        d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=radius, fill=bg + (255,))
    else:
        d.rectangle([x, y, x + w - 1, y + h - 1], fill=bg + (255,))

    sprites = _load(files)
    inner = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    n = len(sprites)
    if n and mode == "scene":
        rnd = np.random.default_rng(seed or 11)
        for k, it in enumerate(sprites[:4]):
            sx, sy, sw, sh = SCENE[k]
            box_w, box_h = sw * w, sh * h
            sp = contain(it, box_w, box_h)
            px = int(sx * w + (box_w - sp.size[0]) * rnd.uniform(0.3, 0.7))
            py = int(sy * h + (box_h - sp.size[1]) * rnd.uniform(0.25, 0.75))
            _paste(inner, sp, px, py)
    elif n:
        hw, hh = int(w * 1.08), int(h * 1.02)
        _paste(inner, cover(sprites[0], hw, hh),
               -int((hw - w) * 0.5), -int((hh - h) * 0.5))
        if n > 1:
            sw, sh = int(w * 0.44), int(h * 0.38)
            _paste(inner, cover(sprites[1], sw, sh),
                   w - int(sw * 0.78), h - int(sh * 0.72))
        if n > 2:
            sw, sh = int(w * 0.19), int(h * 0.17)
            _paste(inner, cover(sprites[2], sw, sh), int(w * 0.05), int(h * 0.05))

    inner = duotone(inner, ink, paper, invert=invert)
    _paste(artl, inner, x, y)

    if border:
        d.rectangle([x, y, x + w - 1, y + h - 1],
                    outline=_rgb(ink) + (108,), width=max(1, w // 360))
    return {"rect": (x, y, w, h), "bg": bg}


def small_text(img, xy, text, *, size=12, color="#8A8378", track=0.0,
               maxw=None, kind="sans_r"):
    if not text:
        return
    d = ImageDraw.Draw(img)
    f = font(kind, size)
    s = text if track <= 0 else ("".join(c + " " for c in text)).strip()
    if maxw:
        while f.getlength(s) > maxw and size > 8:
            size -= 1
            f = font(kind, size)
    d.text((int(xy[0]), int(xy[1])), s, font=f, fill=_rgb(color))


# ------------------------------------------------------------------ 文字
def _wrap(text, fnt, maxw):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        t = cur + ch
        if fnt.getlength(t) > maxw and cur:
            lines.append(cur)
            cur = ch
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def draw_type(img, hole, *, title, sub="", meta="", ink="#20201D", on_ink=False,
              serif=True, scale=1.0, rule=True):
    """把字排进洞里，返回底部 y。字号从洞反推 —— 洞小就降级，绝不溢出。"""
    x, y, w, h = [int(v) for v in hole]
    d = ImageDraw.Draw(img)
    body = _rgb("#FDFBF6") if on_ink else _rgb(ink)
    muted = _mix(body, _rgb(ink) if on_ink else _rgb("#FDFBF6"), 0.42)
    kind = "serif" if serif else "sans"

    yy = y
    if meta:
        small_text(img, (x, yy), meta, size=int(11 * scale), color=muted,
                   track=0.12, maxw=w)
        yy += int(28 * scale)

    reserve = int(54 * scale) if sub else int(8 * scale)
    avail = max(int(40 * scale), h - (yy - y) - reserve)
    best, size = None, int(64 * scale)
    while size >= int(15 * scale):
        f = font(kind, size)
        lh = int(size * 1.26)
        lines = _wrap(title, f, w)
        if len(lines) * lh <= avail:
            best = (f, lh, lines)
            break
        size -= 2
    if not best:
        f = font(kind, int(15 * scale))
        lines = _wrap(title, f, w)[:6]
        best = (f, int(19 * scale), lines)
    f, lh, lines = best
    if len(lines) > 1:
        # 按**字数均分**切，不按宽度折：按宽度折会折出"…一百万美／元"这种孤字行。
        # 均分后每行字数 ≤ 贪心首行的字数，所以一定还放得下。
        k, n = len(lines), len(title)
        cuts = [round(i * n / k) for i in range(k + 1)]
        lines = [title[cuts[i]:cuts[i + 1]] for i in range(k)]
    for ln in lines:
        d.text((x, yy), ln, font=f, fill=body)
        yy += lh

    if sub:
        yy += int(12 * scale)
        if rule:
            lw = min(int(w * 0.22), int(88 * scale))
            d.rectangle([x, yy, x + lw, yy + max(1, int(1.5 * scale))], fill=body)
            yy += int(22 * scale)
        f2 = font("sans_r", int(17 * scale))
        for ln in _wrap(sub, f2, w)[:3]:
            d.text((x, yy), ln, font=f2, fill=muted)
            yy += int(29 * scale)
    return yy


# ------------------------------------------------------------------ 骨架
# 坐标归一化 (x, y, w, h)，越界 = 出血。type 是**文字洞**，版面绕开它。
SK = {
    # 页边式：上细线 + 左图版（带图注）+ 右标题栏 + 底部小图条。留白靠边距。
    "margin": {
        "plates": [((0.055, 0.108, 0.500, 0.430), False)],
        "strip": ((0.055, 0.828, 0.140, 0.082), 3),
        "type": (0.600, 0.104, 0.345, 0.400),
        "lead": (0.055, 0.622, 0.890, 0.150),
        "rules": [(0.055, 0.070, 0.945, 0.070), (0.055, 0.833, 0.945, 0.833)],
        "cap": (0.055, 0.552),
    },
    # 满幅图版 + 墨色标题板压住它的下沿（反白字）。最强的"人做的"信号。
    "panel": {
        "plates": [((0.0, -0.015, 1.0, 0.620), False)],
        "panel": (0.0, 0.452, 0.800, 0.452),
        "type": (0.068, 0.486, 0.630, 0.198),
        "lead": (0.068, 0.652, 0.660, 0.070),
        "lead_on_panel": True,
        "rules": [],
        "cap": None,
    },
    # 错位叠压：大图版 + 小图版压住它一角，标题在下、贴小图版的左边线。
    "stack": {
        "plates": [((0.020, 0.048, 0.600, 0.430), False),
                   ((0.425, 0.352, 0.520, 0.310), True)],
        "type": (0.055, 0.720, 0.870, 0.150),
        "lead": (0.055, 0.880, 0.560, 0.070),
        "rules": [(0.055, 0.692, 0.945, 0.692)],
        "cap": None,
    },
}


def _wash(canvas, path, where, color, alpha=0.55):
    if not path:
        return
    p = path if os.path.isabs(path) else os.path.join(ROOT, path)
    if not os.path.exists(p):
        return
    im = Image.open(p).convert("RGBA")
    W, H = canvas.size
    s = max(W / im.size[0], H / im.size[1]) * 1.05
    im = im.resize((int(im.size[0] * s), int(im.size[1] * s)), Image.LANCZOS)
    px = W - im.size[0] if where in ("br", "tr") else 0
    py = H - im.size[1] if where in ("br", "bl") else 0
    a = np.asarray(im.split()[3], dtype=np.float32) * alpha
    im.putalpha(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "L"))
    if color:
        flat = Image.new("RGBA", im.size, _rgb(color) + (255,))
        flat.putalpha(im.split()[3])
        im = flat
    _paste(canvas, im, px, py)


def _grain(canvas, amt=0.05, seed=3):
    W, H = canvas.size
    rnd = np.random.default_rng(int(seed) or 3)
    n = rnd.normal(0, 1, (max(2, H // 2), max(2, W // 2))).astype(np.float32)
    n = np.asarray(Image.fromarray(((n * 26) + 128).clip(0, 255).astype(np.uint8), "L")
                   .resize((W, H), Image.BILINEAR), dtype=np.float32) / 255.0
    a = np.asarray(canvas, dtype=np.float32) / 255.0
    a[:, :, :3] = np.clip(a[:, :, :3] + (n[:, :, None] - 0.5) * amt * 2, 0, 1)
    return Image.fromarray((a * 255).astype(np.uint8), "RGBA")


def compose(items, *, grammar="panel", w=900, h=1150, ink="#2C6480",
            paper="#FBFAF7", wash="", wash_color="", title="", sub="", lead="",
            meta="", folio="", cap="", serif=True, hero=(), seed=0):
    """搭一张版。items 可以是 `pick()` 的路径，也可以是 `pick_meta()` 的条目。"""
    sk = SK.get(grammar) or SK["panel"]
    ink = _deep(ink)
    files = prep(items, hero)
    if not files:
        return None, {"error": "no sprite"}
    paper_rgb = _rgb(paper)

    canvas = Image.new("RGBA", (w, h), paper_rgb + (255,))
    art = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if wash:
        _wash(art, wash, "br" if grammar != "panel" else "bl", wash_color or ink, 0.42)

    info = {"grammar": grammar, "plates": []}
    for i, (rect, inv) in enumerate(sk["plates"]):
        r = [rect[0] * w, rect[1] * h, rect[2] * w, rect[3] * h]
        # 注意：这里不能用 sub —— 会把副标题参数覆盖掉（导语变成一串文件路径）
        seg = files[i * 3:] + files[:i * 3] if i else files
        if i:
            seg = seg[:3]
        info["plates"].append(plate(art, r, seg, ink, paper_rgb, invert=inv,
                                    mode="scene" if r[2] > w * 0.34 else "fill",
                                    seed=seed + i))

    # 底部小图条（页边式）：三个窄图版，像图版索引
    if sk.get("strip"):
        (sx, sy, sw, sh), cnt = sk["strip"]
        for k in range(cnt):
            r = [(sx + k * (sw + 0.018)) * w, sy * h, sw * w, sh * h]
            seg = files[k + 1:] + files[:k + 1]
            info["plates"].append(plate(art, r, seg, ink, paper_rgb, border=True,
                                        mode="fill", seed=seed + 9 + k))

    # 墨色标题板：压在图版下沿
    if sk.get("panel"):
        px, py, pw, ph = sk["panel"]
        d = ImageDraw.Draw(art)
        d.rectangle([int(px * w), int(py * h), int((px + pw) * w), int((py + ph) * h)],
                    fill=_rgb(ink) + (255,))

    canvas = Image.alpha_composite(canvas, art)

    d = ImageDraw.Draw(canvas)
    for rx, ry, rx2, ry2 in sk.get("rules", []):
        t = max(1, h // 760)
        d.rectangle([int(rx * w), int(ry * h), int(rx2 * w), int(ry2 * h) + t],
                    fill=_rgb(ink) + (60,))

    bottom = 0
    if title:
        th = tuple(int(v * (w if i % 2 == 0 else h)) for i, v in enumerate(sk["type"]))
        bottom = draw_type(canvas, th, title=title, sub="", meta=meta, ink=ink,
                           on_ink=bool(sk.get("panel")), serif=serif, scale=w / 900.0)
        info["hole"] = th

    if sub or lead:
        lx, ly, lw_, lh_ = sk["lead"]
        ly = max(int(ly * h), bottom + int(14 * w / 900.0))
        f = font("sans_r", int(16 * w / 900.0))
        muted = _mix(paper, ink, 0.30) if sk.get("lead_on_panel") else _mix(ink, "#FFFFFF", 0.45)
        d2 = ImageDraw.Draw(canvas)
        yy = ly
        for ln in _wrap(sub or lead, f, int(lw_ * w))[:3]:
            d2.text((int(lx * w), yy), ln, font=f, fill=muted)
            yy += int(26 * w / 900.0)
        info["lead_box"] = (int(lx * w), ly, int(lw_ * w), lh_)

    if cap and sk.get("cap"):
        small_text(canvas, (sk["cap"][0] * w, sk["cap"][1] * h), cap,
                   size=int(11 * w / 900.0), color=_mix(ink, paper, 0.52),
                   track=0.06, maxw=int(0.5 * w))
    if folio:
        small_text(canvas, (0.055 * w, 0.952 * h), folio, size=int(11 * w / 900.0),
                   color=_mix(ink, paper, 0.5), track=0.14, maxw=int(0.4 * w))

    canvas = _grain(canvas, seed=int(seed or 3) % 97)
    info.update(metrics(canvas, art, info, w, h))
    return canvas, info


def metrics(canvas, art, info, w, h):
    cov = np.asarray(art.split()[3], dtype=np.float32) / 255.0 > 0.25
    ov = 0.0
    if info.get("hole"):
        x, y, ww, hh = info["hole"]
        blk = cov[max(0, y):y + hh, max(0, x):x + ww]
        ov = float(blk.mean()) if blk.size else 0.0
    bleed = sum(1 for p in info["plates"]
                if p and (p["rect"][0] < 0 or p["rect"][1] < 0
                          or p["rect"][0] + p["rect"][2] > w
                          or p["rect"][1] + p["rect"][3] > h))
    ys, xs = np.nonzero(cov[::4, ::4])
    return {"art_cov": round(float(cov.mean()), 3), "type_on_art": round(ov, 3),
            "bleed": bleed,
            "weight_x": round(float(xs.mean() / max(1, (w // 4))) if len(xs) else 0.5, 3)}


def save(img, key, **kw):
    os.makedirs(OUT, exist_ok=True)
    h = hashlib.md5((key + "|" + "|".join(f"{k}={v}" for k, v in sorted(kw.items())
                                          if isinstance(v, (int, float, str)))).encode()).hexdigest()[:8]
    name = f"{key}-{kw.get('grammar', 'panel')}-{h}.png"
    p = os.path.join(OUT, name)
    img.convert("RGB").save(p, optimize=True, quality=93)
    return "data/illust/templates/_poster/" + name


# ------------------------------------------------------------------ 进产线
def art(items, *, w=900, h=620, ink="#2C6480", paper="#FBFAF7", hero=(),
        seed=0, wash="", wash_color=""):
    """只出"图版"那一条（不含文字、不含色板）。

    为什么拆开：标题必须是**真文字**（微信要能搜、能选、能被朗读），
    所以色板和字交给 HTML，图版交给位图。两者用负 margin 咬在一起。
    """
    ink = _deep(ink)
    files = prep(items, hero)
    if not files:
        return None
    paper_rgb = _rgb(paper)
    canvas = Image.new("RGBA", (w, h), paper_rgb + (255,))
    artl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if wash:
        _wash(artl, wash, "br", wash_color or ink, 0.38)
    plate(artl, (-int(w * 0.02), -int(h * 0.05), int(w * 1.04), int(h * 1.10)),
          files, ink, paper_rgb, mode="scene", border=False, seed=seed)
    canvas = Image.alpha_composite(canvas, artl)
    return _grain(canvas, seed=int(seed or 3) % 97)


def cover_html(art_src, *, ink="#2C6480", paper="#FBFAF7", title="", lead="",
               meta="", folio="", overlap=0.075, ratio=900 / 760, serif=True):
    """封面 = 图版位图 + 色板 + 真文字。全部内联 style，不用 position。"""
    pad = 62  # 640 宽下 588 内容宽时约 30px 的视觉边距，用百分比表达
    ink_hex = ink if ink.startswith("#") else "#2C6480"
    ov = int(round(overlap * 1000)) / 10
    t = (f"<section style=\"margin:0;padding:0;line-height:0;font-size:0;\">"
         f"<img src=\"{art_src}\" style=\"width:100%;display:block;margin:0;\" />"
         f"</section>"
         f"<section style=\"margin:-{ov}% 0 0;padding:4.6% 7.2% 5.2%;"
         f"background:{ink_hex};\">")
    if meta:
        t += (f"<section style=\"margin:0 0 14px;font-size:10px;letter-spacing:3px;"
              f"color:rgba(255,255,255,.62);line-height:1.4;\">{meta}</section>")
    if title:
        t += (f"<section style=\"margin:0;font-size:30px;line-height:1.32;"
              f"letter-spacing:1px;color:#FDFBF6;"
              f"font-family:{'Georgia,' if serif else ''}'Songti SC','Noto Serif SC',serif;"
              f"font-weight:700;\">{title}</section>")
    if lead:
        t += (f"<section style=\"margin:16px 0 0;font-size:13px;line-height:1.9;"
              f"color:rgba(255,255,255,.72);\">{lead}</section>")
    if folio:
        t += (f"<section style=\"margin:18px 0 0;font-size:9px;letter-spacing:3px;"
              f"color:rgba(255,255,255,.42);\">{folio}</section>")
    return t + "</section>"
