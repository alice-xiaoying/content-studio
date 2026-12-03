# -*- coding: utf-8 -*-
"""画布式构图（第 90 批）—— 素材不是"版面元素"，是**颜料**。

用户的原话：
  "你拿这个插画去摆东西，实际上不也相当于在作画吗？……你也是在拼零件，
   而 AI 直接绘画相当于一次性把所有零件粘到一起，不能再拆开。
   所以这个事情并不是不可以做到，它的难易程度比 AI 直接绘画低很多。"

所以这一层不叫"排版"，叫"画"。画的四个手势，各自对应一个函数：

  wash()     铺底：纸 + 一团墨（位置 / 浓淡 / 晕开半径可变），从纸的下缘洇上来
  ring()     合围：沿一条椭圆走一圈，**大小、角度、远近、前后都不同**，边上的出画
  scatter()  散落：环外零星几片，制造"画框之外还有"
  rule()     收边：波浪线 / 条纹 / 短横 —— 全部代码画（模型画不出"几条斜线"）

为什么合围能用同一个函数搬到所有题材：一圈枫叶、一圈雪花、一圈书，
在构图上是同一件事 —— 中间空出来放字，四周用形状不同的东西围成一条
有疏密的边界。**题材只决定"什么形状"，不决定"怎么围"。**

与 poster.py 的分工：poster 管"图版"（矩形 + 边框 + 内部小构图），
canvas 管"整张纸"（无边界、无边框、元素直接压在一起）。
"""
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import illust_texture as TX   # noqa: E402
import poster as P            # noqa: E402

ROOT = P.ROOT
OUT = P.OUT

# 每个题材里"能围成一圈"的那几件：叶子 / 花枝 / 雪片 / 书本都行，
# 但南瓜、稻草人、消防栓围一圈不像花环。没列到的题材就全用。
RING_ONLY = {
    "秋季": ("maple", "ginkgo", "oak", "branch", "reed", "wheat", "pinecone",
             "acorn", "chestnut"),
    "冬季": ("snowflake", "pine-branch", "holly", "candy-cane", "mitten",
             "scarf", "wool-hat"),
    "春季": ("cherry-blossom", "cherry-branch", "sprout", "tulip", "daisy",
             "dandelion", "bee", "butterfly"),
    "夏季": ("lotus", "palm-leaf", "sunflower", "cicada", "dragonfly",
             "float-ring", "seashell", "starfish"),
    "植物": ("monstera", "fern", "eucalyptus", "ivy", "vine-curl", "rose",
             "tulip", "lavender", "clover", "bamboo", "grass-tuft",
             "bare-branch", "daisy", "sunflower", "succulent", "seed-pod"),
    "学术": ("open-book", "book-stack", "quill", "scroll", "laurel", "globe",
             "compass-rose", "map", "wax-seal", "candle"),
    "数理": ("icosahedron", "dodecahedron", "octahedron", "tetrahedron",
             "cube-frame", "torus", "mobius", "trefoil", "hypercube",
             "solids-row"),
    "天文": ("ringed-planet", "crescent-moon", "star-4pt", "orbit-path",
             "dish", "armillary", "eclipse", "constellation"),
}

# 单色画法（蚀刻/线框/线稿）不能做"颜色统一"：它们只有墨色，
# 一拉饱和度就把扫描噪点拉成彩色麻点（学术那批地球仪就是这么花了）。
# 能随便转的题材：叶子、雪花、花、星星没有"上下"。
# 手机、相机、桌椅、书本都有"正着放"这回事，转 60° 就像倒了（tech 那版就是这个毛病）。
FREE_ROT = ("秋季", "冬季", "春季", "夏季", "植物", "天文", "化学生物", "科学仪器")

MONO_STYLES = ("etching", "schematic", "line", "woodcut", "silhouette",
               "glyph", "wire", "diagram")


def _match(base, pats):
    return any(base == p or base.startswith(p) for p in pats)


COOL = ("靛蓝", "墨绿", "青", "紫", "灰")


def pair_key(k):
    """主墨 → 副墨。冷色配黄会混成橄榄绿（试过，很脏）。"""
    if k in COOL:
        return "青" if k != "青" else "靛蓝"
    return "黄" if k != "黄" else "橙"


def ground(w, h, paper="#FBF7EE", keys=("橙", "黄"), seed=0, strength=1.0,
           top=0.40, knee=1.00):
    """纸 + 底部晕染：**一条竖向的浓度坡 + 几团模糊的墨池**。

    为什么不用 wash_field 直接铺：它的边界是"噪声扭曲的椭圆"，放大到整页
    会露出一圈硬边（像地图海岸线）。真正的晕染底其实很简单 ——
    下浓上淡的坡，加两三团边缘发虚的墨，就够了；复杂的是颗粒，不是轮廓。
    """
    rnd = random.Random(seed)
    yy = (np.mgrid[0:h, 0:w][0].astype(np.float32)) / max(1, h - 1)
    xx = (np.mgrid[0:h, 0:w][1].astype(np.float32)) / max(1, w - 1)

    # ① 竖向浓度坡（主墨）：到底部渐饱
    a1 = np.clip((yy - top) / max(0.02, knee - top), 0, 1) ** 1.45

    # ② 墨池：贴下缘的几团大椭圆，边界用高斯糊开
    pool = np.zeros((h, w), np.float32)
    for i in range(4):
        cx = rnd.uniform(-0.10, 1.10)
        cy = rnd.uniform(0.86, 1.14)
        rx = rnd.uniform(0.30, 0.62)
        ry = rnd.uniform(0.16, 0.30)
        g = np.exp(-(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2) * 2.2)
        pool = np.maximum(pool, g.astype(np.float32))
    pool = np.asarray(Image.fromarray((pool * 255).astype(np.uint8), "L")
                      .filter(ImageFilter.GaussianBlur(max(2, int(w * 0.035)))),
                      np.float32) / 255.0

    # ③ 颗粒：颜料沉在纸纹里的那种不均匀
    grain = np.asarray(Image.fromarray(
        (np.random.RandomState(seed + 5).normal(0, 1, (max(2, h // 3), max(2, w // 3)))
         * 40 + 128).clip(0, 255).astype(np.uint8), "L")
        .resize((w, h), Image.BILINEAR), np.float32) / 255.0

    # 低频斑驳：纯渐变一眼是"软件渐变"，水彩是有块面的
    mott = TX.value_noise(w, h, 7, octaves=3, seed=seed + 9)
    alpha = np.clip(a1 * 0.62 + pool * 0.55, 0, 0.94) * strength
    alpha = np.clip(alpha * (0.72 + 0.42 * mott) * (0.90 + 0.22 * grain), 0, 0.95)

    base = np.asarray(Image.new("RGB", (w, h), P._rgb(paper)), np.float32)
    col1 = np.array(TX.HUES[keys[0]], np.float32)
    arr = base * (1 - alpha[..., None]) + col1 * alpha[..., None]

    # ④ 副色：偏一侧的一团，只在浓的地方显出来（淡处不脏）
    if len(keys) > 1:
        k = keys[1]
        cx = rnd.uniform(0.55, 0.90)
        g2 = np.exp(-(((xx - cx) / 0.42) ** 2 + ((yy - 0.95) / 0.30) ** 2) * 2.4)
        a2 = np.clip(g2.astype(np.float32) * alpha * 1.25, 0, 0.52) * strength
        col2 = np.array(TX.HUES[k], np.float32)
        arr = arr * (1 - a2[..., None]) + col2 * a2[..., None]

    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


# ------------------------------------------------------------------ 件
def sprites(items, cat="", limit=60, color="", keep_all=False):
    """取件：能围圈的排前面、同画法优先、单色不做颜色统一。

    keep_all=True 时**不做题材/画法筛选** —— 这是 AI 点过名的素材
    （它可能故意"秋天 + 一本书"），代码没有资格替它扔掉。
    """
    norm = []
    for it in items:
        if isinstance(it, str):
            norm.append({"file": it,
                         "base": os.path.basename(it).split("__")[-1].split("-")[0],
                         "style": ""})
        else:
            norm.append(dict(it))
    only = RING_ONLY.get(cat) or ()
    if only and not keep_all:
        hit = [x for x in norm if _match(x["base"], only)]
        # 命中就**只用命中的**：为了凑数把稻草人、南瓜拉进来，
        # 花环上就会突然站一个稻草人（真的发生过）。
        if len(hit) >= 4:
            norm = hit
    if norm and not keep_all:
        cnt = {}
        for x in norm:
            cnt[x.get("style", "")] = cnt.get(x.get("style", ""), 0) + 1
        best = max(cnt, key=cnt.get)
        same = [x for x in norm if x.get("style", "") == best]
        if len(same) >= 5:
            norm = same
    seen, out = set(), []
    for x in norm[:limit]:
        if x["file"] in seen:
            continue
        seen.add(x["file"])
        im = _load1(x["file"])
        if im is None:
            continue
        if x.get("style", "") in MONO_STYLES:
            # 单色稿染成领域墨色（蚀刻/线框只有墨，本来就该统一）
            if color and x.get("tone") == "mono":
                try:
                    from services import illust_lib as L
                    im = _load1(L.tinted(x["file"], color)) or im
                except Exception:
                    pass
        else:
            im = _unify(im)
        out.append((im, x["base"], x.get("style", "") in MONO_STYLES,
                    x.get("style", "")))
    return out


def _unify(im, sat=(0.34, 0.96), val=(0.38, 0.90)):
    """把素材的饱和度/明度夹进同一段。

    库里同一题材有"正红枫叶"和"淡粉枫叶"，并排就是两套素材；
    夹一段不是改色，是让它们像同一次印出来的。
    """
    hsv = im.convert("RGB").convert("HSV")
    hh, ss, vv = hsv.split()
    a = np.asarray(ss, np.float32) / 255.0
    b = np.asarray(vv, np.float32) / 255.0
    # 只夹**真有色**的像素。近白/近灰的像素色相是噪声（RGB 三通道几乎相等时
    # HSV 的 H 随机），把它们的饱和度抬到 0.34，等于给每个像素随机上一个色 ——
    # 放大后就是一块粉紫麻点（闹钟的铃铛内侧就是这么来的）。
    real = a >= 0.12
    a = np.where(real, np.clip(a, sat[0], sat[1]), a) * 255
    b = np.clip(b, val[0], val[1]) * 255
    hsv = Image.merge("HSV", (hh,
                              Image.fromarray(a.astype(np.uint8), "L"),
                              Image.fromarray(b.astype(np.uint8), "L")))
    out = hsv.convert("RGB").convert("RGBA")
    out.putalpha(im.split()[3])
    return out


def _load1(f):
    p = f if os.path.isabs(f) else os.path.join(ROOT, f)
    if not os.path.exists(p):
        return None
    try:
        return P._trim(Image.open(p).convert("RGBA"))
    except Exception:
        return None


def _scale_to(im, d):
    """长边缩到 d（像素）。"""
    s = d / max(1, im.size[0], im.size[1])
    return im.resize((max(2, int(im.size[0] * s)), max(2, int(im.size[1] * s))),
                     Image.LANCZOS)


def _rot(im, deg):
    return im.rotate(deg, expand=True, resample=Image.BICUBIC)


def _seq(n, m, seed, weight=None):
    """排一圈用件顺序：不出现"相邻两片一模一样"（重复的形状摆在隔壁，
    一眼就看出是拼的）。"""
    rnd = random.Random(seed)
    order = list(range(m))
    if weight:
        # 按权重铺开：叶子 3 份、果实 1 份 —— 一圈橡果不像花环，一圈叶子才是
        order = [i for i in order for _ in range(max(1, int(weight[i])))]
    out = []
    while len(out) < n:
        o = list(order)
        rnd.shuffle(o)
        out += o
    out = out[:n]
    for i in range(1, len(out)):
        if out[i] == out[i - 1]:
            j = (i + 3) % len(out)
            out[i], out[j] = out[j], out[i]
    return out


# ------------------------------------------------------------------ 合围
def _arc_table(rx, ry, n=720):
    """椭圆上 t → 弧长 的查表。等角度 ≠ 等距离：长轴那头会排得很稀。"""
    ts = np.linspace(-math.pi, math.pi, n)
    xs, ys = rx * np.cos(ts), ry * np.sin(ts)
    seg = np.hypot(np.diff(xs), np.diff(ys))
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    return ts, cum


def _t_at(cum, seg, total):
    """弧长 → 角度（线性插值）。"""
    i = int(np.searchsorted(cum, seg * total, side="right") - 1)
    i = max(0, min(len(cum) - 2, i))
    span = cum[i + 1] - cum[i]
    f = 0.0 if span <= 0 else (seg * total - cum[i]) / span
    return math.pi * 0 + (0 + i / (len(cum) - 1)) * 2 * math.pi - math.pi +         f * (2 * math.pi / (len(cum) - 1))


RING_SIZES = (1.00, 0.64, 0.86, 0.52, 0.94, 0.70, 0.58, 0.78)


def ring(artl, sp, *, cx, cy, rx, ry, n=20, seed=0, dmin=0.098, dmax=0.192,
         rot_j=26, r_j=(0.97, 1.06), phase=-90.0, tilt=0.0, weight=None,
         hole=None, hole_pad=0.012, follow=True):
    """沿椭圆摆一圈：**大小分档**（不是每一片都差不多）、角度跟切线、边上的出画。

    "等距同大"是货架；一圈东西必须有远近 —— 下缘（离读者近）大、上缘小。
    另外每一片都要**给洞口让路**：宁可往外挪、往外出血，也不许压到字上。
    """
    W, H = artl.size
    base = min(W, H)
    rnd = random.Random(seed)
    order = _seq(n, len(sp), seed + 5, weight)
    ts, cum = _arc_table(rx, ry)
    total = float(cum[-1])
    plan = []
    for i in range(n):
        t = _t_at(cum, (i + rnd.uniform(-0.30, 0.30)) / n, total) \
            + math.radians(phase) + math.pi
        wgt = (math.sin(t) + 1) * 0.5                  # 0=上缘  1=下缘
        cls = RING_SIZES[(i * 3 + rnd.randrange(len(RING_SIZES))) % len(RING_SIZES)]
        d = base * (dmin + (dmax - dmin) * cls) * (0.86 + 0.26 * wgt) \
            * rnd.uniform(0.94, 1.06)
        # 果实/配件只做点缀：橡果当"最大的一片"会像块石头
        if weight and weight[order[i]] < 3:
            d *= 0.74
        k = rnd.uniform(*r_j)
        px = cx + rx * math.cos(t) * k
        py = cy + ry * math.sin(t) * k
        # 给洞口让路：沿半径往外挪，挪不动就缩
        if hole:
            pad = base * hole_pad
            hx, hy, hw, hh = hole
            ux, uy = math.cos(t), math.sin(t)
            for _ in range(14):
                if not _hit(px, py, d, hx - pad, hy - pad, hw + 2 * pad, hh + 2 * pad):
                    break
                px += ux * base * 0.012
                py += uy * base * 0.012
                d *= 0.985
        if follow:
            # 顺切线走：叶子/雪花没有"上下"，顺着环长才自然
            tx, ty = -rx * math.sin(t), ry * math.cos(t)
            deg = math.degrees(math.atan2(ty, tx)) + 90 + tilt \
                + rnd.uniform(-rot_j, rot_j)
        else:
            # 有"上下"的物件：只在正立方向微倾。跟着切线转会变成"倒着放"，
            # 手机上那三个"错觉"（tech 那版）就是这么来的。
            deg = rnd.uniform(-rot_j, rot_j)
        plan.append((py, px, d, deg, order[i]))
    plan.sort(key=lambda r: r[0])       # 下缘的后画、压住上缘的 —— 前后靠这一句
    placed = []
    for py, px, d, deg, si in plan:
        im = _scale_to(sp[si][0], d)
        im = _rot(im, deg)
        P._paste(artl, im, int(px - im.size[0] / 2), int(py - im.size[1] / 2))
        placed.append((px, py, im.size[0], im.size[1]))
    return placed


def _hit(px, py, d, x, y, w, h):
    """按"内切半径 = 0.4d"判重叠 —— 叶子是不规则形，用 0.5d 会把空隙算得太紧。"""
    r = d * 0.40
    return not (px + r < x or px - r > x + w or py + r < y or py - r > y + h)


def scatter(artl, sp, *, n=4, seed=0, keep_out=None, dmax=0.09,
            lanes=("top", "left", "right")):
    """环外的零片：贴着画框几片小的，让画面有"还没落定"的动势。"""
    W, H = artl.size
    base = min(W, H)
    rnd = random.Random(seed + 77)
    out = []
    for i in range(n):
        lane = lanes[i % len(lanes)]
        if lane == "top":
            px, py = rnd.uniform(0.06, 0.94) * W, rnd.uniform(0.015, 0.075) * H
        elif lane == "left":
            px, py = rnd.uniform(-0.01, 0.055) * W, rnd.uniform(0.42, 0.62) * H
        else:
            px, py = rnd.uniform(0.945, 1.01) * W, rnd.uniform(0.40, 0.60) * H
        if keep_out and _inside(px, py, keep_out):
            continue
        d = base * dmax * rnd.uniform(0.55, 1.0)
        s = _rot(_scale_to(sp[i % len(sp)][0], d), rnd.uniform(0, 360))
        P._paste(artl, s, int(px - s.size[0] / 2), int(py - s.size[1] / 2))
        out.append((px, py))
    return out


def _inside(x, y, box):
    return box[0] <= x <= box[0] + box[2] and box[1] <= y <= box[1] + box[3]


# ------------------------------------------------------------------ 画线
def wave(d, x0, x1, y, *, amp=5, period=86, color=(0, 0, 0, 42), width=2,
         phase=0.0, step=3):
    """波浪线：手画的线不可能等幅等距，所以振幅与周期都随相位缓变。"""
    pts = []
    x = x0
    while x <= x1:
        u = (x - x0) / max(1.0, (x1 - x0))
        a = amp * (0.55 + 0.75 * math.sin(u * math.pi))       # 两头收
        p = period * (1.0 + 0.35 * math.sin(u * 3.1))
        pts.append((x, y + a * math.sin((x - x0) / p * 2 * math.pi + phase)))
        x += step
    d.line(pts, fill=color, width=width, joint="curve")


def stripes(d, x0, y0, *, n=3, gap=10, lens=(1.0, 0.62, 0.34), base_len=120,
            color=(0, 0, 0, 70), width=2, align="left"):
    for i in range(n):
        ln = base_len * lens[i % len(lens)]
        xa = x0 if align == "left" else x0 - ln / 2
        d.rectangle([xa, y0 + i * gap, xa + ln, y0 + i * gap + width], fill=color)


# ------------------------------------------------------------------ 字
def _tracked(d, xy, text, f, fill, track=0.0, size=0, kind="serif"):
    """逐字排：字距 + **按字回退字体**。

    两件事必须自己做：
      1) 字距 —— PIL 的 features 要 libraqm，本机没有；
      2) 回退 —— Source Han Serif 只含汉字，标点（：、·、—、"）全是豆腐块。
    """
    x, y = xy
    adv = size * track
    for ch in text:
        fc = P._font_for(ch, kind, size or 16)
        d.text((x, y), ch, font=fc, fill=fill)
        x += fc.getlength(ch) + adv
    return x - xy[0]


def _tw(text, kind, size, track=0.0):
    adv = size * track
    return sum(P._font_for(c, kind, size).getlength(c) + adv for c in text) - adv \
        if text else 0.0


def type_block(img, hole, *, title, sub="", meta="", ink="#20201D",
               serif=True, canvas_w=900, track=0.04):
    """把字**居中**排在洞里：洞是画出来的空白，字是最后放上去的。

    与 poster.draw_type 的区别只有一个 —— 对齐方式。图版里的字靠左，
    因为图版是"栏"；花环里的字必须居中，因为四周是对称的。
    """
    x, y, w, h = [int(v) for v in hole]
    d = ImageDraw.Draw(img)
    kind = "serif" if serif else "sans"
    body = P._rgb(ink)
    muted = P._mix(body, P._rgb("#FFFCF5"), 0.34)
    sc = canvas_w / 900.0
    inner = int(w * 0.92)

    size = int(78 * sc)
    best = None
    while size >= int(18 * sc):
        f = P.font(kind, size)
        lh = int(size * 1.28)
        lines = P._wrap(title, f, inner)
        if len(lines) * lh <= h * 0.58:
            best = (f, lh, lines)
            break
        size -= 2
    if not best:
        f = P.font(kind, int(20 * sc))
        lines = P._wrap(title, f, inner)[:5]
        best = (f, int(26 * sc), lines)
    f, lh, lines = best
    if len(lines) > 1:
        k, n = len(lines), len(title)
        cuts = [round(i * n / k) for i in range(k + 1)]
        lines = [title[cuts[i]:cuts[i + 1]] for i in range(k)]

    fsub = P.font("sans_r", max(12, int(16 * sc)))
    sub_lines = P._wrap(sub, fsub, int(inner * 0.80))[:3] if sub else []
    if len(sub_lines) > 1 and len(sub_lines[-1]) <= max(3, len(sub_lines[0]) // 2):
        # 末行只剩两三个字（"数之上"）比断句更刺眼：按字数均分重折
        k, n = len(sub_lines), len(sub)
        cuts = [round(i * n / k) for i in range(k + 1)]
        sub_lines = [sub[cuts[i]:cuts[i + 1]] for i in range(k)]
    slh = int(23 * sc)
    msz = max(9, int(11 * sc))

    total = (len(lines) * lh
             + (int(14 * sc) + len(sub_lines) * slh + int(10 * sc) if sub_lines else 0)
             + (msz + int(20 * sc) if meta else 0))
    yy = y + max(0, (h - total) // 2)

    if meta:
        mt = "　".join(meta) if isinstance(meta, (list, tuple)) else meta
        mw = _tw(mt, "sans_r", msz, 0.14)
        _tracked(d, (x + (w - mw) / 2, yy), mt, None, muted, 0.14, msz, "sans_r")
        yy += msz + int(20 * sc)

    for ln in lines:
        lw = _tw(ln, kind, size, track)
        _tracked(d, (x + (w - lw) / 2, yy), ln, f, body, track, size, kind)
        yy += lh

    if sub_lines:
        yy += int(14 * sc)
        # 短横线：居中的一道，比"线—字—线"更静
        rw = int(26 * sc)
        d.rectangle([x + w / 2 - rw / 2, yy, x + w / 2 + rw / 2,
                     yy + max(1, int(1.4 * sc))], fill=muted)
        yy += int(13 * sc)
        for ln in sub_lines:
            lw = _tw(ln, "sans_r", max(12, int(16 * sc)), 0)
            _tracked(d, (x + (w - lw) / 2, yy), ln, fsub, muted, 0,
                     max(12, int(16 * sc)), "sans_r")
            yy += slh
    return yy


# ------------------------------------------------------------------ 整张
def wreath(items, *, cat="", w=900, h=1080, ink="#B4451F", paper="#FBF7EE",
           keys=("橙", "黄"), color="",  title="", sub="", meta="", folio="", serif=True,
           seed=0, texts=True, fade=0.055, n=26, dmin=0.090, dmax=0.235, bottom_deco=True):
    """一张"花环式"封面：底部晕染 + 一圈形状不同的素材 + 中间的字 + 下缘收边。

    返回 (图, info)。info["hole"] 是文字的洞，`texts=False` 时洞留空，
    交给 HTML 塞真文字（见 `wreath_html`）。
    """
    sp = sprites(items, cat, color=color)
    if not sp:
        return None, {"error": "no sprite"}
    canvas = ground(w, h, paper=paper, keys=keys, seed=seed)
    artl = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    hole = (0.225 * w, 0.268 * h, 0.550 * w, 0.300 * h)
    # 叶子优先：RING_ONLY 前 5 个是"叶/枝"，后面的果实只是点缀
    only = RING_ONLY.get(cat) or ()
    weight = [3 if _match(x[1], only[:6]) else 1 for x in sp]
    # 线稿（几何体/仪器）放大 + 叠压 = 一团乱线：它们必须更小、更疏
    mono = sum(1 for x in sp if len(x) > 2 and x[2]) / max(1, len(sp))
    if mono > 0.6:
        dmax *= 0.70
        dmin *= 0.80
        n = max(14, int(n * 0.82))
    free = cat in FREE_ROT
    rot_j = 30 if free else 7                 # 有"上下"的物件只能小幅倾斜
    placed = ring(artl, sp, cx=0.5 * w, cy=0.430 * h, rx=0.398 * w,
                  ry=0.305 * h, n=n, seed=seed, dmin=dmin, dmax=dmax,
                  rot_j=rot_j, r_j=(0.96, 1.08), weight=weight, hole=hole,
                  follow=free)
    scat = scatter(artl, sp, n=4, seed=seed, keep_out=hole, dmax=0.085)

    canvas = Image.alpha_composite(canvas, artl)

    if bottom_deco:
        d = ImageDraw.Draw(canvas)
        dark = P._rgb(ink) + (72,)
        faint = P._rgb(ink) + (34,)
        wave(d, 0.315 * w, 0.685 * w, 0.826 * h, amp=5 * w / 900, period=78 * w / 900,
             color=dark, width=max(1, int(2 * w / 900)))
        wave(d, 0.370 * w, 0.630 * w, 0.848 * h, amp=3.4 * w / 900,
             period=60 * w / 900, color=faint, width=max(1, int(1.4 * w / 900)),
             phase=1.9)
        stripes(d, 0.5 * w, 0.880 * h, n=3, gap=int(9 * w / 900),
                lens=(1.0, 0.58, 0.28), base_len=118 * w / 900,
                color=P._rgb(ink) + (58,), width=max(1, int(1.6 * w / 900)),
                align="center")
        # 底部中间再放三件很小的（"笔筒"那类小摆件的位置）
        trio = sp[:3]
        xs = (0.5 - 0.052, 0.5, 0.5 + 0.052)
        for i, it in enumerate(trio):
            im = it[0]
            s = _rot(_scale_to(im, 0.046 * min(w, h)), (i - 1) * 12)
            P._paste(canvas, s, int(xs[i] * w - s.size[0] / 2),
                     int(0.930 * h - s.size[1] / 2))

    if texts and title:
        type_block(canvas, hole, title=title, sub=sub, meta=meta, ink=ink,
                   serif=serif, canvas_w=w)
    if folio:
        d = ImageDraw.Draw(canvas)
        P.small_text(canvas, (0.5 * w - 40 * w / 900, 0.955 * h), folio,
                     size=int(10 * w / 900), color=P._mix(ink, "#FFFFFF", 0.45),
                     track=0.18, maxw=int(0.3 * w))

    canvas = P._grain(canvas, seed=int(seed or 3) % 97)
    if fade:
        # 下缘淡出到透明：封面在图里是"一块米色纸"，正文是另一块纸底，
        # 不留这一道坡，两条边会在页面上撞出一条直线。
        hh = canvas.size[1]
        a = np.asarray(canvas.split()[3], np.float32) / 255.0
        ramp = np.clip((1.0 - np.mgrid[0:hh, 0:canvas.size[0]][0]
                        .astype(np.float32) / max(1, hh - 1)) / fade, 0, 1)
        canvas.putalpha(Image.fromarray(
            (np.clip(a * ramp, 0, 1) * 255).astype(np.uint8), "L"))
    return canvas, {"hole": tuple(int(v) for v in hole), "n": n,
                    "scatter": len(scat), "sprites": len(sp),
                    "canvas": (w, h)}


def wreath_html(art_src, hole, *, canvas=(900, 1080), ink="#B4451F",
                title="", lead="", meta="", folio="", serif=True,
                design_w=375.0):
    """图当底、字走真文字：把 `<img>` 用负 margin 拉回去，让字落进洞里。

    为什么不用 background-image：微信里 `background-size` 配 padding 撑高度
    会随文字行数变化而纵向拉伸，叶子跟着变形。`<img>` + 负 margin 没有这个问题，
    代价是洞必须留够余量（这里按 375 屏宽折 px，字号随屏不变、图随屏变）。
    """
    W, H = canvas
    x, y, w, h = hole
    ratio = design_w / float(W)
    top = (H - y) / float(W) * 100.0          # margin % 按父宽算
    lp = x / float(W) * 100.0
    wp = w / float(W) * 100.0
    tk = "Georgia,'Songti SC','Noto Serif SC',serif" if serif else \
        "'PingFang SC','Microsoft YaHei',sans-serif"
    tsz = max(13, int(h * 0.174 * ratio))
    ssz = max(10, int(h * 0.052 * ratio))
    o = (f"<section style=\"margin:0;padding:0;line-height:0;font-size:0;\">"
         f"<img src=\"{art_src}\" style=\"width:100%;display:block;margin:0;\" />"
         f"</section>"
         f"<section style=\"margin:-{top:.2f}% 0 0;padding:0 {100 - lp - wp:.2f}% "
         f"0 {lp:.2f}%;text-align:center;\">")
    if meta:
        o += (f"<section style=\"margin:0 0 {int(tsz*0.42)}px;font-size:"
              f"{max(8, int(tsz*0.30))}px;letter-spacing:3px;"
              f"color:rgba(80,60,45,.62);line-height:1.4;\">{meta}</section>")
    if title:
        o += (f"<section style=\"margin:0;font-size:{tsz}px;line-height:1.34;"
              f"letter-spacing:1px;color:{ink};font-family:{tk};"
              f"font-weight:700;\">{title}</section>")
    if lead:
        o += (f"<section style=\"margin:{int(tsz*0.42)}px 0 0;font-size:{ssz}px;"
              f"line-height:1.85;color:rgba(70,52,38,.66);\">{lead}</section>")
    if folio:
        o += (f"<section style=\"margin:{int(tsz*0.5)}px 0 0;font-size:"
              f"{max(8, int(tsz*0.26))}px;letter-spacing:2px;"
              f"color:rgba(90,70,52,.45);\">{folio}</section>")
    return o + "</section>"


def save(img, key, **kw):
    """存 RGBA PNG（canvas 图下缘是透明的，不能像 poster 那样压成 RGB）。"""
    os.makedirs(OUT, exist_ok=True)
    import hashlib
    h = hashlib.md5((key + "|canvas|" + str(kw)).encode()).hexdigest()[:8]
    name = f"{key}-canvas-{h}.png"
    img.save(os.path.join(OUT, name), optimize=True)
    return "data/illust/templates/_poster/" + name
