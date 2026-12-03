# -*- coding: utf-8 -*-
"""局部底纹（第 97 批）：一块地方有一块背景，不是整篇铺一张
================================================================

用户的原话：
  「有一些个可以不用全篇的背景，就单纯的一块儿用一下背景就可以。比如说
    有一些科技风的背景，像什么点阵啊、分子啊之类的都可以做一做。甚至实际上
    用不着那么麻烦，有一些只需要一点点的深蓝色的渐变或者一张背景图就可以。
    你就把它当做海报来做，就是海报背景来做，什么样的风格应该有什么样的东西。」

上一批（95–96）做的是 `bg_rules`：一整页铺一层多色晕染。它解决的是
"这页纸是什么颜色"。这一批要的是另一件事：**海报**。海报不是"整张纸染色"，
是"一块地方压上去一块东西"——深蓝底、点阵、分子结构、光晕，
文字压在上面，四周回到纸色。两者并存，不是替代：

    整页底（bg_rules）  →  这页纸是什么颜色     （弱，托住字）
    局部块（bg_motif）  →  这一块是海报         （强，抓眼睛）

所以判据完全不同。整页底要求"几乎看不出来"，局部块要求"一眼看出是一块"。
一条规则管两件事必然两头不讨好，这里单独一套 M1–M7。

两种实现，按能不能压文字分：

  · **CSS 纹样**（点阵 / 晶格 / 坐标纸 / 扫描线 / 横线本 / 光晕）
    纯 `background-image` 多层渐变，文字在同一个 section 里，走正常文档流。
    微信只认内联 style，这套最稳。

  · **海报图**（分子 / 电路 / 等高线）
    这些画不出渐变，只能代码画成 PNG，作为 `<img>` 插进去。**图里不放文字** ——
    微信禁绝对定位，把字压在图上的唯一办法是负 margin，那是拿版式赌兼容性。
    所以图就是图，是一条"海报带"，正文在它下面。
"""
from __future__ import annotations

import math
import random
import re

# ────────────────────────────────────────────────
# 一、色调：同一块纹样，压深底和压浅底是两种东西
# ────────────────────────────────────────────────
# dark 的底不是纯色，是"深蓝渐变"—— 海报的底从来不是一块平涂。
TONES = {
    "dark": {
        "base": "#0A1D31", "base2": "#123C5E",
        "ink": "#EAF3FF", "muted": "#8FB0CB", "accent": "#4FB3E0",
        "edge": "rgba(120,190,235,.22)",
    },
    "light": {"ink": "#14171C", "muted": "#6B7784"},
}

# 每种风格一块"自己的海报长什么样"。没有自己的纹样就不做 —— daily 是刻意的。
STYLE_PLATE = {
    "tech": {"tone": "dark", "motif": "dots", "accent": "#4FB3E0",
             "base": "#0A1D31", "base_light": "#F1F6FB",
             "why": "深蓝底 + 晶格 + 冷光晕：仪器的屏幕"},
    "edu": {"tone": "light", "motif": "ruled", "accent": "#C9A227",
            "base": "#FBF6E9", "base_light": "#F8F1DE",
            "why": "米黄纸 + 横线 + 左侧红边：讲义的一页"},
    "ink": {"tone": "light", "motif": "contour", "accent": "#8A6A48",
            "base": "#F5F0E4", "base_light": "#F5F0E4",
            "why": "宣纸 + 等高线：山水的一角"},
    "cute": {"tone": "light", "motif": "dots", "accent": "#E189A4",
             "base": "#FFF3F6", "base_light": "#FDECF1",
             "why": "粉底 + 大圆点：贴纸"},
    "daily": {"tone": "light", "motif": "", "accent": "#A9B49C",
              "base": "#FBFAF5", "why": "不做 —— 随手记不该有海报"},
}

# ────────────────────────────────────────────────
# 二、纹样
# ────────────────────────────────────────────────
# css=True  → 压得住文字（纯渐变）
# css=False → 只能当图（画不出来）
MOTIFS = {
    "dots": {
        "label": "点阵", "css": True, "styles": ("tech", "cute", "edu"),
        "use": "科技的精密感、可爱的糖纸；点距 16px 左右最像印刷网屏",
    },
    "lattice": {
        "label": "晶格", "css": True, "styles": ("tech",),
        "use": "斜向交叉线 + 节点：分子晶体、网络拓扑，比点阵更有结构",
    },
    "grid": {
        "label": "坐标纸", "css": True, "styles": ("tech", "edu"),
        "use": "方格纸/示波器网格；线要细、要淡，压字才不打架",
    },
    "scan": {
        "label": "扫描线", "css": True, "styles": ("tech", "daily"),
        "use": "老屏幕的横向扫描线；周期 4–6px，太密会摩尔纹",
    },
    "ruled": {
        "label": "横线本", "css": True, "styles": ("edu", "daily"),
        "use": "讲义/笔记本：横向等距线 + 左侧一条红边",
    },
    "glow": {
        "label": "光晕渐变", "css": True, "styles": ("tech", "ink", "cute"),
        "use": "只要一点颜色深浅变化，不要任何花纹 —— 用户说的"
               "「一点点深蓝渐变」就是它",
    },
    "contour": {
        "label": "等高线", "css": False, "styles": ("ink",),
        "use": "山水的等高线；同心但不规则，规则同心圆会像水波纹",
    },
    "molecule": {
        "label": "分子结构", "css": False, "styles": ("tech",),
        "use": "节点 + 化学键；键角要多样，全连成三角就是雪花",
    },
    "circuit": {
        "label": "电路走线", "css": False, "styles": ("tech",),
        "use": "直角折线 + 焊盘；只走 45°/90°，弧线就不像电路了",
    },
    "constellation": {
        "label": "星座连线", "css": False, "styles": ("tech", "ink"),
        "use": "稀疏星点 + 细连线；密度低才像星空，高了像污点",
    },
}

# 海报带的缓存版本号：**画法一改就要 +1**。
# `_poster_file` 是按文件名缓存的（`if not os.path.exists`），
# 名字不变就永远拿着旧图 —— 第 98 批加羽化时，旧 PNG 直接把新画法盖掉了。
POSTER_VER = 2

# 一篇里最多出现两种纹样，而且必须同族 —— 一边点阵一边毛笔，读者只觉得乱。
FAMILY = {
    "dots": "geometric", "lattice": "geometric", "grid": "geometric",
    "scan": "geometric", "ruled": "paper", "glow": "soft",
    "contour": "paper", "molecule": "geometric", "circuit": "geometric",
    "constellation": "soft",
}


def _rgb(h: str):
    h = (h or "#000000").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgba(h: str, a: float) -> str:
    r, g, b = _rgb(h)
    return "rgba(%d,%d,%d,%.3f)" % (r, g, b, a)


def _lum(h: str) -> float:
    """WCAG 相对亮度。"""
    def ch(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = _rgb(h)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a: str, b: str) -> float:
    la, lb = _lum(a), _lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


# ────────────────────────────────────────────────
# 三、CSS 图层
# ────────────────────────────────────────────────
def _feather_layers(paper: str, fade: int):
    """羽化：上下各一条"往回画纸色"的层，压在所有层的**最上面**。

    为什么是画纸色，不是画 `transparent`：微信里这整块是一张多层背景，
    最底下 `background-color` 是不透明的。画一层"透明渐变"上去，
    透出来的是那个底色 —— 只会让花纹淡掉，边缘依旧是一条硬线。
    要把边线抹掉，只能连底色一起盖，也就是**画纸色**。

    纸色由调用方传（bg_rules 里每个场合的 base），不能写死 `#fff`：
    暖调 / 靛青的纸不是纯白，铺一道纯白会变成一圈发光的晕。

    size 写 px、position 贴上下沿、repeat 关掉 —— 这样不依赖块高，
    也不用 `calc()`（老安卓 WebView 对渐变里的 calc 支持不稳）。
    """
    if fade <= 0:
        return []
    p = paper or "#FFFFFF"
    # 四个停靠点，不是两个：线性 alpha 的斜坡看着像"蒙了一层雾"，
    # 快到纸色、慢进深色（≈(1-t)^1.5），才是光照下去的衰减。
    stops = ", ".join("%s %d%%" % (_rgba(p, a), int(t * 100))
                      for t, a in ((0, 1.0), (0.30, 0.66), (0.60, 0.30), (1.0, 0.0)))
    return [
        ("linear-gradient(to bottom, %s)" % stops, "100%% %dpx" % fade, "0 0", "no-repeat"),
        ("linear-gradient(to top, %s)" % stops, "100%% %dpx" % fade, "0 100%", "no-repeat"),
    ]


def _layers(motif: str, tone: str, accent: str, base: str, seed: int = 0):
    """返回 [(gradient, size, pos, repeat)]，**上层在前**。"""
    t = TONES.get(tone, TONES["light"])
    dark = tone == "dark"
    # 深底要更浓的花纹才看得见；浅底反过来，花纹一浓就抢字。
    a1 = 0.30 if dark else 0.115
    a2 = 0.55 if dark else 0.22
    line = accent if dark else accent
    L = []

    def add(g, size="100% 100%", pos="0 0", rep="repeat"):
        L.append((g, size, pos, rep))

    # 底色层先算出来，最后才拼进去：CSS 多层背景**先写的在上面**，
    # 底色是不透明的，写在前面就把花纹全盖住了（第一版就是这么翻的）。
    base_layers = []
    if tone == "dark":
        base_layers = [
            ("linear-gradient(133deg, %s 0%%, %s 52%%, %s 100%%)"
             % (t["base2"], t["base"], t["base2"]), "100% 100%", "0 0", "repeat"),
            ("radial-gradient(ellipse 520px 300px at 8%% -10%%, %s, transparent 68%%)"
             % _rgba(accent, 0.30), "100% 100%", "0 0", "repeat"),
            ("radial-gradient(ellipse 420px 260px at 96%% 108%%, %s, transparent 70%%)"
             % _rgba("#1D7FA8", 0.22), "100% 100%", "0 0", "repeat"),
        ]

    if motif == "dots":
        step = 16 if not dark else 18
        add("radial-gradient(circle at 1px 1px, %s 1.15px, transparent 1.55px)"
            % _rgba(line, a2), "%dpx %dpx" % (step, step))
        add("radial-gradient(circle at 1px 1px, %s 2.1px, transparent 2.6px)"
            % _rgba(line, a1), "%dpx %dpx" % (step * 4, step * 4))
    elif motif == "lattice":
        # 两根斜线 + 交点上的节点：结构感来自"有节点"，不只是有网格
        # 斜线要细、要淡：48.4–51.6% 在 44px 的砖上是 1.4px，
        # 再加浓就成了菱形格纹（第一版就是这样，像毛衣不像晶格）。
        step = 42
        la = 0.17 if dark else 0.075
        add("linear-gradient(45deg, transparent 48.9%%, %s 48.9%%, %s 51.1%%, transparent 51.1%%)"
            % (_rgba(line, la), _rgba(line, la)),
            "%dpx %dpx" % (step, step))
        add("linear-gradient(-45deg, transparent 48.9%%, %s 48.9%%, %s 51.1%%, transparent 51.1%%)"
            % (_rgba(line, la), _rgba(line, la)),
            "%dpx %dpx" % (step, step))
        add("radial-gradient(circle at 0 0, %s 2.4px, transparent 3.0px),"
            "radial-gradient(circle at 0 0, %s 3.0px, transparent 3.6px)"
            % (_rgba(line, a2), _rgba(line, a2 * 0.55)),
            "auto, %dpx %dpx" % (step, step), "0 0", "repeat")
    elif motif == "grid":
        step = 32
        fine = 0.055 if not dark else a1 * 0.8
        add("linear-gradient(to right, %s 1px, transparent 1px)" % _rgba(line, fine),
            "%dpx %dpx" % (step, step))
        add("linear-gradient(to bottom, %s 1px, transparent 1px)" % _rgba(line, fine),
            "%dpx %dpx" % (step, step))
        add("linear-gradient(to right, %s 1px, transparent 1px)" % _rgba(line, fine * 1.7),
            "%dpx %dpx" % (step * 4, step * 4))
        add("linear-gradient(to bottom, %s 1px, transparent 1px)" % _rgba(line, fine * 1.7),
            "%dpx %dpx" % (step * 4, step * 4))
    elif motif == "scan":
        # 5px 一个周期：再密就和 1.2 倍屏的像素栅格打架，出摩尔纹
        sa = 0.10 if dark else 0.05
        add("repeating-linear-gradient(to bottom, %s 0px, %s 1px, transparent 1px, transparent 6px)"
            % (_rgba(line, sa), _rgba(line, sa)))
    elif motif == "ruled":
        add("repeating-linear-gradient(to bottom, transparent 0px, transparent 27px,"
            " %s 27px, %s 28px)" % (_rgba(line, 0.30), _rgba(line, 0.30)))
        add("linear-gradient(to right, transparent 0px, transparent 18px,"
            " %s 18px, %s 19px, transparent 19px)"
            % (_rgba("#B4593F", 0.42), _rgba("#B4593F", 0.42)), "100% 100%", "0 0", "repeat")
    elif motif == "glow":
        add("radial-gradient(ellipse 460px 260px at 12%% 12%%, %s, transparent 72%%)"
            % _rgba(accent, 0.26 if dark else 0.13))
        add("radial-gradient(ellipse 520px 300px at 92%% 96%%, %s, transparent 74%%)"
            % _rgba(accent, 0.18 if dark else 0.10))
    elif motif == "contour":
        # 画不出，走图。给一个极淡的渐变，让"没有图"的时候也不至于死白
        add("radial-gradient(ellipse 70%% 80%% at 18%% 0%%, %s, transparent 70%%)"
            % _rgba(accent, 0.07))
    return L + base_layers


def css(motif: str = "", *, style: str = "", tone: str = "", accent: str = "",
        base: str = "", seed: int = 0, paper: str = "", fade=None) -> dict:
    """生成可直接写进 `style="..."` 的背景声明串（不含 padding）。

    paper/fade = 羽化：上下各 `fade` px 渐隐到 `paper`（这页纸的颜色）。
    fade=None 按色调取默认（深底 34px、浅底 18px），fade=0 才真的硬边。

    返回 {decl, motif, tone, ink, base, family, layers, fade}
    """
    p = STYLE_PLATE.get(style, {}) if style else {}
    m = (motif or p.get("motif") or "").strip()
    tn = (tone or p.get("tone") or "light").strip()
    ac = accent or p.get("accent") or TONES["dark"]["accent"]
    bs = (base or (p.get("base") if tn == "dark" else p.get("base_light"))
          or ("#0A1D31" if tn == "dark" else "#FAFCFD"))
    t = TONES.get(tn, TONES["light"])

    L = _layers(m, tn, ac, bs, seed) if m else []
    if not L and tn == "dark":
        L = _layers("", tn, ac, bs, seed)

    # 98 批：块边不再是刀切的。深色块在白纸上一刀下去，像贴了张色卡；
    # 上下各留一段渐变回纸色，它才像"压在纸上的一块"。
    fd = (34 if tn == "dark" else 18) if fade is None else int(fade)
    fd = max(0, min(fd, 96))
    L = _feather_layers(paper, fd) + L

    parts = ["background-color:%s" % bs]
    if L:
        parts.append("background-image:%s" % ",".join(g for g, _, _, _ in L))
        sizes = [s for _, s, _, _ in L]
        if any(s != "100% 100%" for s in sizes):
            parts.append("background-size:%s" % ",".join(sizes))
        parts.append("background-position:%s" % ",".join(p0 for _, _, p0, _ in L))
        # 必须一层一个值：CSS 里 background-repeat 的列表会**循环补位**，
        # 只写两个 no-repeat，剩下三层也会跟着 no-repeat（第一版就这么错了）。
        parts.append("background-repeat:%s" % ",".join(rp for _, _, _, rp in L))
    decl = ";".join(parts) + ";"
    return {"decl": decl, "motif": m, "tone": tn, "family": FAMILY.get(m, ""),
            "accent": ac, "base": bs, "fade": fd, "paper": paper or "#FFFFFF",
            "ink": t["ink"] if tn == "dark" else "#14171C",
            "muted": t["muted"] if tn == "dark" else "#6B7784",
            "layers": len(L)}


# ────────────────────────────────────────────────
# 四、海报图（渐变画不出来的三种）
# ────────────────────────────────────────────────

def _canvas(w: int, h: int):
    from PIL import Image
    return Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0)), w * 2, h * 2


def _vgrad(img, top: str, bot: str, ang: float = 0.0):
    """斜向线性渐变（PIL 没有，手写：按投影距离插值）。"""
    import numpy as np
    from PIL import Image
    W, H = img.size
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = math.cos(ang), math.sin(ang)
    p = (xx * dx + yy * dy)
    p = (p - p.min()) / max(1e-6, p.max() - p.min())
    a = np.array(_rgb(top), np.float32)
    b = np.array(_rgb(bot), np.float32)
    arr = a[None, None, :] * (1 - p[..., None]) + b[None, None, :] * p[..., None]
    layer = np.dstack([arr, np.full((H, W, 1), 255, np.float32)])
    img.alpha_composite(Image.fromarray(layer.astype("uint8"), "RGBA"))


def _glow(img, cx, cy, r, color, alpha):
    from PIL import Image, ImageDraw, ImageFilter
    W, H = img.size
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    r0, g0, b0 = _rgb(color)
    steps = 26
    for i in range(steps, 0, -1):
        k = i / float(steps)
        d.ellipse([cx - r * k, cy - r * k * 0.62, cx + r * k, cy + r * k * 0.62],
                  fill=(r0, g0, b0, int(alpha * 255 * (1 - k) ** 1.6)))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(r * 0.10)))


def _dots_bg(img, step, r, color, alpha, seed=0):
    from PIL import Image, ImageDraw
    W, H = img.size
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c = _rgb(color) + (int(alpha * 255),)
    y = 0
    while y < H + step:
        x = 0
        while x < W + step:
            d.ellipse([x - r, y - r, x + r, y + r], fill=c)
            x += step
        y += step
    img.alpha_composite(lay)


def _molecule(img, color, seed=0, n=18):
    """节点 + 化学键。

    随机撒点会聚成"三簇"：中间大片空，两头挤一团 —— 看着像污点，不像结构。
    改成**抖动网格**：先均分格子，每个格子里抖一个点，再连最近的两个。
    这样疏密是均匀的，才像一张网。
    """
    from PIL import Image, ImageDraw
    W, H = img.size
    rnd = random.Random(seed * 71 + 11)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    r, g, b = _rgb(color)
    cols = 8
    rows = max(2, int(round(cols * H / float(W) * 1.25)))
    pts = []
    for c in range(cols):
        for rr in range(rows):
            x = (c + 0.5) / cols * W + rnd.uniform(-0.28, 0.28) * W / cols
            y = (rr + 0.5) / rows * H + rnd.uniform(-0.28, 0.28) * H / rows
            pts.append((x, y))
    for i, p in enumerate(pts):
        near = sorted((math.dist(p, q), j) for j, q in enumerate(pts) if j != i)[:3]
        for k, (dist, j) in enumerate(near):
            if dist > W * 0.16 or (k and rnd.random() < 0.45):
                continue
            q = pts[j]
            d.line([p, q], fill=(r, g, b, 105), width=4)
    for i, p in enumerate(pts):
        hub = (i * 7 + seed) % 9 == 0
        rad = 13 if hub else 8
        d.ellipse([p[0] - rad, p[1] - rad, p[0] + rad, p[1] + rad],
                  fill=(r, g, b, 240))
        if hub:
            d.ellipse([p[0] - 26, p[1] - 26, p[0] + 26, p[1] + 26],
                      outline=(r, g, b, 120), width=3)
    img.alpha_composite(lay)


def _circuit(img, color, seed=0):
    from PIL import Image, ImageDraw
    W, H = img.size
    rnd = random.Random(seed * 37 + 5)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    r, g, b = _rgb(color)
    for _ in range(16):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        seg = rnd.randint(2, 3)
        pts = [(x, y)]
        for _s in range(seg):
            k = rnd.choice([1, -1])
            if rnd.random() < 0.5:
                x += k * rnd.uniform(W * 0.06, W * 0.20)
            else:
                y += k * rnd.uniform(H * 0.12, H * 0.30)
            pts.append((x, y))
        d.line(pts, fill=(r, g, b, 120), width=3, joint="curve")
        d.ellipse([x - 8, y - 8, x + 8, y + 8], outline=(r, g, b, 200), width=3)
    img.alpha_composite(lay)


def _contour(img, color, seed=0):
    """等高线：同心但被正弦扰动。正圆会看成水波纹，一定要扭。"""
    from PIL import Image, ImageDraw
    W, H = img.size
    rnd = random.Random(seed * 13 + 3)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    r, g, b = _rgb(color)
    cx, cy = W * rnd.uniform(0.3, 0.7), H * rnd.uniform(0.35, 0.65)
    for ring in range(9):
        rad = W * (0.06 + ring * 0.055)
        amp = rad * rnd.uniform(0.05, 0.11)
        k1, k2 = rnd.randint(2, 4), rnd.randint(5, 7)
        ph = rnd.uniform(0, 6.28)
        pts = []
        for i in range(181):
            th = 2 * math.pi * i / 180
            rr = rad + amp * math.sin(k1 * th + ph) + amp * 0.5 * math.sin(k2 * th - ph)
            pts.append((cx + rr * math.cos(th) * 1.35, cy + rr * math.sin(th) * 0.85))
        d.line(pts, fill=(r, g, b, 165 if ring % 2 else 105), width=3)
    img.alpha_composite(lay)


_PAINT = {"molecule": _molecule, "circuit": _circuit, "contour": _contour}


def _feather(img, k: float = 0.09, k_top: float = None):
    """把图片上下边缘的 alpha 拉成斜坡 —— 图也能"渐隐进纸里"。

    CSS 那块能画纸色盖边，PNG 不行：它不知道身下的纸是什么色。
    但 PNG 有 alpha，**渐隐到透明**比渐隐到某个色更稳 —— 换纸也不会露馅。
    斜坡用 smoothstep，不是线性：线性在两端会留下一条能看出来的"起坡线"。
    """
    import numpy as np
    from PIL import Image
    W, H = img.size
    a = np.array(img.split()[-1], np.float32) / 255.0
    kt = k if k_top is None else k_top
    for kk, top in ((kt, True), (k, False)):
        n = int(H * kk)
        if n < 1:
            continue
        t = np.linspace(0.0, 1.0, n, dtype=np.float32)
        ramp = t * t * (3 - 2 * t)
        if top:
            a[:n, :] *= ramp[:, None]
        else:
            a[H - n:, :] *= ramp[::-1][:, None]
    img.putalpha(Image.fromarray((a * 255).astype("uint8"), "L"))
    return img


def poster(motif: str, w: int = 1240, h: int = 380, *, seed: int = 0,
           accent: str = "#4FB3E0", base: str = "#0A1D31", base2: str = "#123C5E",
           tone: str = "dark"):
    """画一张海报带（RGBA）。**不带文字** —— 文字由 HTML 负责。"""
    from PIL import Image
    img, W, H = _canvas(w, h)
    if tone == "dark":
        _vgrad(img, base2, base, math.radians(28))
        _glow(img, W * 0.10, H * -0.05, W * 0.42, accent, 0.30)
        _glow(img, W * 0.94, H * 1.08, W * 0.34, "#1D7FA8", 0.24)
        _dots_bg(img, 36, 2.2, accent, 0.20, seed)
    else:
        _vgrad(img, "#FFFFFF", base, math.radians(8))
        _dots_bg(img, 44, 2.0, accent, 0.10, seed)
    fn = _PAINT.get(motif)
    if fn:
        fn(img, accent, seed)
    # 98 批：一条硬边贴在正文里，像插入了一张图；羽化之后它才是"一处背景"。
    return _feather(img.resize((w, h), Image.LANCZOS), 0.09)


def save_poster(path: str, motif: str, **kw) -> str:
    im = poster(motif, **kw)
    im.save(path)
    return path


# ────────────────────────────────────────────────
# 五、规则 M1–M7
# ────────────────────────────────────────────────
RULES = {
    "M1": {"name": "正式内容不加块",
           "limit": "标题命中 FORMAL → 任何 plate 都不许出现",
           "why": "公告里跳出一块深蓝海报，读者会以为点错了"},
    "M2": {"name": "局部就是局部",
           "limit": "全篇只 1 块，且 ≤ 全篇高度 20%",
           "why": "块占了半篇，就不是“局部一块”，是换了个整页底"},
    "M3": {"name": "深底必须反白",
           "limit": "底亮度 < 0.35 → 文字对比 ≥ 4.5:1",
           "why": "深蓝底压黑字，等于把字藏起来"},
    "M4": {"name": "纹样看得见但压不住字",
           "limit": "纹样对比 0.015–0.12（相对底色）",
           "why": "太淡等于没有；太浓，字上像蒙了一层网"},
    "M5": {"name": "纹样尺度要对",
           "limit": "点距/线距 6–48px",
           "why": "点距 4px 是噪点，80px 是马赛克"},
    "M6": {"name": "同篇纹样同族",
           "limit": "全篇 ≤ 2 种，且 family 相同；深块 ≤ 2 处",
           "why": "一边点阵一边毛笔，比不加还乱"},
    "M7": {"name": "深块不托长文",
           "limit": "深块里的字 ≤ 48 字，块高 ≤ 420px",
           "why": "深底读长段，眼睛十分钟就累"},
    "M8": {"name": "块边要羽化",
           "limit": "深色块上下各 ≥24px 渐隐回纸色；字离渐变终点 ≥12px",
           "why": "深色块一刀切在白纸上像贴了张色卡，渐变回纸色才像压在纸上"},
    "M9": {"name": "封面占了就别再抢",
           "limit": "封面本身是深色海报底 → 正文一块都不加",
           "why": "两块深色只隔半屏，眼睛收到的是“两道杠”，不是“一块”"},
}

METHODS = [
    ("G1", "海报不是整张纸染色", "一块压上去，四周回到纸色；对比越强，越要留得短"),
    ("G2", "深底要渐变，不要平涂", "平涂的深蓝是 PPT 色块；带光晕才有“灯打在纸上”"),
    ("G3", "纹样只给一种", "点阵就点阵，不要再叠斜线；海报的秩序来自克制"),
    ("G4", "图里不放字", "文字压图只能靠负 margin 赌兼容，微信里早晚翻车"),
    ("G5", "风格决定纹样，不是反过来", "科技=点阵/晶格/分子，讲义=横线，水墨=等高线"),
]


def pick(style: str = "", title: str = "", explicit: str = "") -> dict:
    """决定这篇要不要块、要哪一种。返回 {motif, tone, ...}，空 motif = 不做。"""
    e = (explicit or "").strip().lower()
    if e in ("none", "off"):
        return {"motif": "", "tone": "", "why": "指定不做"}
    if e in MOTIFS:
        m = MOTIFS[e]
        p = STYLE_PLATE.get(style) or STYLE_PLATE["tech"]
        return {"motif": e, "tone": p["tone"], "accent": p["accent"],
                "base": p["base"], "why": m["use"]}
    p = STYLE_PLATE.get(style or "", {})
    if not p or not p.get("motif"):
        return {"motif": "", "tone": "", "why": "这种风格不做海报块"}
    return {"motif": p["motif"], "tone": p["tone"], "accent": p["accent"],
            "base": p["base"], "why": p.get("why", "")}


def check(spec: dict, *, blocks: int = 1, height: int = 260,
          page_h: int = 3162, chars: int = 0, styles_used=(),
          cover_poster: bool = False) -> dict:
    """量一块海报牌。blocks = 全篇几块，height = 这块多高。"""
    issues = []
    m = spec.get("motif") or ""
    tn = spec.get("tone") or "light"
    base = spec.get("base") or "#FFFFFF"
    ink = spec.get("ink") or "#14171C"

    if spec.get("_formal") and m:
        issues.append({"id": "M1", "hard": True, "note": "正式内容配了海报块"})

    ratio = (height * blocks) / float(max(1, page_h))
    if blocks > 1:
        issues.append({"id": "M2", "hard": True,
                       "note": "%d 块，一篇只给一块" % blocks})
    elif ratio > 0.20:
        issues.append({"id": "M2", "hard": True,
                       "note": "合计占页高 %.0f%%，超过 20%%" % (ratio * 100)})

    if _lum(base) < 0.35:
        c = contrast(base, ink)
        if c < 4.5:
            issues.append({"id": "M3", "hard": True,
                           "note": "深底 %.2f:1，字读不出来" % c})
    if height > 420 and tn == "dark":
        issues.append({"id": "M7", "hard": True, "note": "深块 %dpx，太高" % height})
    if chars > 48 and tn == "dark":
        issues.append({"id": "M7", "hard": True, "note": "深块里 %d 字，太长" % chars})
    # 98 批：深色块必须有羽化。用户原话「要不然太突兀」——
    # 一条 34px 的渐变带就能把"色卡"变成"压在纸上的一块"。
    fd = spec.get("fade")
    if m and tn == "dark" and int(fd if fd is not None else 0) < 24:
        issues.append({"id": "M8", "hard": True,
                       "note": "深块边缘没羽化（fade=%s）" % fd})
    # 99 批：封面已经是深色海报底时，正文这一块就是第二道杠。
    if cover_poster and (m or blocks):
        issues.append({"id": "M9", "hard": True,
                       "note": "封面已是深色海报底，正文不该再加块"})
    fams = {FAMILY.get(s, "") for s in styles_used} - {""}
    if len(styles_used) > 2 or len(fams) > 1:
        issues.append({"id": "M6", "hard": True,
                       "note": "一篇里 %d 种纹样 / %d 个族" % (len(styles_used), len(fams))})

    return {"ok": not any(i["hard"] for i in issues), "issues": issues,
            "ratio": round(ratio, 3), "contrast": contrast(base, ink),
            "fade": spec.get("fade"), "base_lum": round(_lum(base), 3)}


def brief() -> str:
    """给 AI 看的纹样例目（只点名，不写色值）。"""
    lines = []
    for k, v in MOTIFS.items():
        lines.append("- `%s` %s：%s（%s）" % (
            k, v["label"], v["use"], "压字" if v["css"] else "只能当图"))
    return "\n".join(lines)
