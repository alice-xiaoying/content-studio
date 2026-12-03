# -*- coding: utf-8 -*-
"""分割线 / 装饰条组件生成器。

两类做法：
  A 纯代码画 —— 点、线、弧、齿、渐隐虚线，不依赖任何素材，永远能出。
  B 素材拼   —— 细线 + 花枝/星芒/叶片做中心；或一排 5 个不同元素串起来。

微信里只能用内联样式、不能 absolute，所以这些都输出成**透明底 PNG**，
在文章里当一个 <img style="width:100%"> 用，最稳。

用法:
  python tools/illust_rule.py                        # 全部样式各出一张 + 预览图
  python tools/illust_rule.py --style run --cat 秋季  # 秋叶串（自动挑 5 个不同元素）
  python tools/illust_rule.py --style sprig --accent "#2E5C6E"
"""
import argparse
import glob
import json
import math
import os
import random
import re

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALPHA = os.path.join(ROOT, "data", "illust", "_alpha")
SS = 3  # 超采样倍数：先画 3 倍大再缩，边缘才干净


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _canvas(w, h):
    im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def _smooth(d, pts, color, width):
    d.line(pts, fill=color, width=int(width * SS), joint="curve")


def _dots(d, cx, y, r, color, gap, n=3):
    for i in range(n):
        off = (i - (n - 1) / 2) * gap
        rr = r * SS
        d.ellipse([cx + off * SS - rr, y - rr, cx + off * SS + rr, y + rr], fill=color)


def _line(d, x0, x1, y, color, width=1.0, alpha=210):
    d.line([(x0 * SS, y), (x1 * SS, y)], fill=(*color, alpha), width=max(1, int(width * SS)))


# ---------- 素材 ----------

def _alpha_files():
    return [f for f in sorted(glob.glob(os.path.join(ALPHA, "*.png")))
            if not os.path.basename(f).startswith("_")]


_IDX = None


def _index():
    """素材索引（tools/illust_index.py 生成）；没有就退回扫文件名。"""
    global _IDX
    if _IDX is None:
        p = os.path.join(ROOT, "data", "illust", "index.json")
        try:
            _IDX = json.load(open(p, encoding="utf-8"))
        except Exception:
            _IDX = {}
    return _IDX


def _pick_distinct(cat, n, seed=0, tone=""):
    """同题材里挑 n 个"不同主体"的素材（同名不同变体只取一个）。

    tone="mono" 只取单色素材（分割线染主题色最干净）；"color" 取彩色素材。
    走索引时按题材精确取，索引不存在则退回按文件名前缀匹配。
    """
    idx = _index()
    if idx.get("cats", {}).get(cat):
        items = [it for it in idx["cats"][cat]["items"] if it.get("alpha")]
        if tone:
            items = [it for it in items if it.get("tone") == tone]
        rnd = random.Random(seed)
        rnd.shuffle(items)
        seen, out = set(), []
        for it in items:
            if it["base"] in seen:
                continue
            seen.add(it["base"])
            out.append(os.path.join(ROOT, it["alpha"]))
            if len(out) >= n:
                break
        return out

    files = _alpha_files()
    if cat:
        files = [f for f in files if os.path.basename(f).startswith(cat + "__")]
    seen, out = set(), []
    rnd = random.Random(seed)
    rnd.shuffle(files)
    for f in files:
        base = re.sub(r"-[a-z]$", "", os.path.splitext(os.path.basename(f))[0].split("__")[-1])
        if base in seen:
            continue
        seen.add(base)
        out.append(f)
        if len(out) >= n:
            break
    return out


def _load(f, max_h):
    im = Image.open(f).convert("RGBA")
    k = max_h / im.size[1]
    return im.resize((max(1, int(im.size[0] * k)), int(max_h)), Image.LANCZOS)


def _tint(im, color, amt=0.45):
    """保留笔画层次、把整体色相拉到主题色上（不像 mono 那样糊成一片）。"""
    r, g, b, a = im.split()
    rgb = Image.merge("RGB", (r, g, b))
    rgb = Image.blend(rgb, Image.new("RGB", im.size, color), amt)
    out = Image.merge("RGBA", (*rgb.split(), a))
    return out


def _to_mono(im, color):
    out = Image.new("RGBA", im.size, (*color, 255))
    out.putalpha(im.split()[-1])
    return out


# ---------- A 类：纯代码 ----------

def rule_hair(w, h, color, accent, **kw):
    im, d = _canvas(w, h)
    y = h * SS / 2
    for sgn in (-1, 1):
        _line(d, w / 2 + sgn * 16, w / 2 + sgn * (w / 2 - 40), y, color, 1.0, 200)
    r = 3.2 * SS
    cx = w * SS / 2
    d.polygon([(cx, y - r), (cx + r, y), (cx, y + r), (cx - r, y)], fill=accent)
    return im


def rule_dots(w, h, color, accent, **kw):
    im, d = _canvas(w, h)
    y = h * SS / 2
    cx = w * SS / 2
    _dots(d, cx, y, 3.0, accent, 24, 3)
    for sgn in (-1, 1):
        _line(d, w / 2 + sgn * 58, w / 2 + sgn * (w / 2 - 60), y, color, 1.0, 195)
    return im


def rule_double(w, h, color, accent, **kw):
    im, d = _canvas(w, h)
    y = h * SS / 2
    _line(d, 60, w - 60, y - 7 * SS, color, 1.0, 215)
    _line(d, 100, w - 100, y + 7 * SS, color, 0.8, 165)
    r = 6 * SS
    cx = w * SS / 2
    d.rectangle([cx - r, y - r * 0.62, cx + r, y + r * 0.62], outline=accent, width=int(1.5 * SS))
    return im


def rule_wave(w, h, color, accent, amp=10, periods=2.2, **kw):
    im, d = _canvas(w, h)
    y = h * SS / 2
    pts = [((40 + (w - 80) * i / 240) * SS,
            y + math.sin(i / 240 * math.pi * 2 * periods) * amp * SS) for i in range(241)]
    _smooth(d, pts, (*color, 230), 1.4)
    cx = w * SS / 2
    d.ellipse([cx - 3.6 * SS, y - 3.6 * SS, cx + 3.6 * SS, y + 3.6 * SS], fill=accent)
    return im


def rule_wave2(w, h, color, accent, amp=8, periods=2.6, **kw):
    im, d = _canvas(w, h)
    y = h * SS / 2
    for phase, alpha in ((0, 210), (math.pi, 120)):
        pts = [((40 + (w - 80) * i / 240) * SS,
                y + math.sin(i / 240 * math.pi * 2 * periods + phase) * amp * SS) for i in range(241)]
        _smooth(d, pts, (*color, alpha), 1.1)
    return im


def rule_arc(w, h, color, accent, bulge=16, **kw):
    """由中间向两侧张开的两段浅弧，中间一颗小菱形。"""
    im, d = _canvas(w, h)
    y = h * SS / 2
    cx = w * SS / 2
    for sgn in (-1, 1):
        pts = []
        for i in range(61):
            t = i / 60
            x = cx + sgn * (14 + t * (w / 2 - 54)) * SS
            yy = y - math.sin(t * math.pi * 0.5) * bulge * SS
            pts.append((x, yy))
        _smooth(d, pts, (*color, 205), 1.1)
    r = 3.4 * SS
    d.polygon([(cx, y - r), (cx + r, y), (cx, y + r), (cx - r, y)], fill=accent)
    return im


def rule_swash(w, h, color, accent, **kw):
    """一条书法味的 S 形笔势，两端细中间粗。"""
    im, d = _canvas(w, h)
    y = h * SS / 2
    for i in range(120):
        t0, t1 = i / 120, (i + 1) / 120
        x0 = (50 + (w - 100) * t0) * SS
        x1 = (50 + (w - 100) * t1) * SS
        yy0 = y + math.sin(t0 * math.pi * 2) * 13 * SS
        yy1 = y + math.sin(t1 * math.pi * 2) * 13 * SS
        thick = 0.5 + 1.8 * math.sin(math.pi * min(1, max(0, (t0 - 0.02) / 0.96)))
        d.line([(x0, yy0), (x1, yy1)], fill=(*color, 235), width=max(1, int(thick * SS)))
    return im


def rule_fade(w, h, color, accent, **kw):
    """两端渐隐的短划组成的长线：像一笔扫过去。"""
    im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    y = h * SS / 2
    x0, x1 = 54 * SS, (w - 54) * SS
    dash, gap = 22, 12
    x = x0
    span = x1 - x0
    while x < x1:
        t = (x - x0) / span
        k = min(1.0, min(t, 1 - t) / 0.22)
        d = ImageDraw.Draw(im)
        d.line([(x, y), (min(x + dash * SS, x1), y)],
               fill=(*color, int(225 * k)), width=int(1.6 * SS))
        x += (dash + gap) * SS
    return im


def rule_bracket(w, h, color, accent, **kw):
    im, d = _canvas(w, h)
    y = h * SS / 2
    s = 12 * SS
    for x0, sgn in ((52 * SS, 1), ((w - 52) * SS, -1)):
        d.line([(x0, y - s), (x0 + sgn * s, y - s), (x0 + sgn * s, y + s)], fill=accent, width=int(1.4 * SS))
        d.line([(x0, y + s), (x0 + sgn * s, y + s)], fill=accent, width=int(1.4 * SS))
    _dots(d, w * SS / 2, y, 2.4, color, 13, 3)
    for sgn in (-1, 1):
        _line(d, w / 2 + sgn * 56, w / 2 + sgn * (w / 2 - 80), y, color, 0.9, 160)
    return im


def rule_tick(w, h, color, accent, **kw):
    """稀疏的刻度：每 5 根一根长刻度，像装订线。"""
    im, d = _canvas(w, h)
    y = h * SS / 2
    x, i = 66 * SS, 0
    while x <= (w - 66) * SS:
        tall = (i % 5 == 0)
        hh = (8 if tall else 4) * SS
        d.line([(x, y - hh), (x, y + hh)],
               fill=(*color, 200 if tall else 110), width=max(1, int((1.3 if tall else 0.9) * SS)))
        x += 26 * SS
        i += 1
    return im


# ---------- B 类：素材拼 ----------

def _center(sprite_names, h, color, cat="", mono=True, ratio=0.62, seed=0):
    """只按点名素材取；点名的没有就返回 None 让调用方退化成点线，
    绝不拿同题材的任意素材顶替（否则一个橡果色块会变成分割线的中心）。"""
    files = _alpha_files()
    cands = []
    for nm in sprite_names:
        cands += [f for f in files if nm in os.path.basename(f)]
    if not cands:
        return None
    im = _load(cands[seed % len(cands)], int(h * SS * ratio))
    return _to_mono(im, color) if mono else im


def rule_sprig(w, h, color, accent, **kw):
    im, d = _canvas(w, h)
    y = h * SS / 2
    cx = w * SS / 2
    sp = _center(["flower-spray", "leaf-spray", "sparkle"], h, accent,
                 cat=kw.get("cat", ""), mono=False, ratio=0.58,
                 seed=kw.get("seed", 0))
    if sp is not None:
        sp = _tint(sp, accent, 0.45)
    if sp is not None:
        im.alpha_composite(sp, (int(cx - sp.size[0] / 2), int(y - sp.size[1] / 2)))
        gap = sp.size[0] / 2 + 12 * SS
    else:
        _dots(d, cx, y, 3.2, accent, 20, 3)
        gap = 42 * SS
    for sgn in (-1, 1):
        _line(d, w / 2 + sgn * gap / SS, w / 2 + sgn * (w / 2 - 46), y, color, 1.0, 200)
    return im


def rule_run(w, h, color, accent, **kw):
    """一排 5 个各不相同的元素，用细线串起来——"每片都不一样"的用法。
    优先挑叶子/花/冰晶这类"轻"元素，别把南瓜、松果摆成一排货架。"""
    im, d = _canvas(w, h)
    y = h * SS / 2
    cat = kw.get("cat", "") or "秋季"
    files = [f for f in _alpha_files() if os.path.basename(f).startswith(cat + "__")]
    pref = ("leaf", "maple", "ginkgo", "oak", "blossom", "petal", "snowflake",
            "star", "sparkle", "feather", "spray", "holly", "cherry", "wheat")
    chosen, seen = [], set()
    for nm in pref:
        for f in files:
            base = re.sub(r"-[a-z]$", "", os.path.splitext(os.path.basename(f))[0].split("__")[-1])
            if nm in base and base not in seen:
                seen.add(base)
                chosen.append(f)
                break
        if len(chosen) >= 5:
            break
    if len(chosen) < 5:
        for f in _pick_distinct(cat, 5, seed=kw.get("seed", 3)):
            base = re.sub(r"-[a-z]$", "", os.path.splitext(os.path.basename(f))[0].split("__")[-1])
            if base not in seen:
                seen.add(base)
                chosen.append(f)
            if len(chosen) >= 5:
                break
    if not chosen:
        return rule_dots(w, h, color, accent)
    _line(d, 44, w - 44, y, color, 0.8, 130)
    n = len(chosen)
    for i, f in enumerate(chosen):
        sp = _load(f, int(h * SS * 0.46))
        sp = sp.rotate((-14, -5, 6, -8, 13)[i % 5], expand=True, resample=Image.BICUBIC)
        cx = w * SS * (i + 0.5) / n
        im.alpha_composite(sp, (int(cx - sp.size[0] / 2), int(y - sp.size[1] / 2)))
    return im


def rule_star(w, h, color, accent, **kw):
    im, d = _canvas(w, h)
    y = h * SS / 2
    cx = w * SS / 2
    sp = _center(["sparkle", "star", "sunburst"], h, accent, cat=kw.get("cat", ""), ratio=0.7)
    if sp is not None:
        im.alpha_composite(sp, (int(cx - sp.size[0] / 2), int(y - sp.size[1] / 2)))
        gap = sp.size[0] / 2 + 14 * SS
    else:
        _dots(d, cx, y, 2.8, accent, 16, 3)
        gap = 38 * SS
    for sgn in (-1, 1):
        _line(d, w / 2 + sgn * gap / SS, w / 2 + sgn * (w / 2 - 50), y, color, 0.9, 195)
    return im


def rule_petal(w, h, color, accent, **kw):
    """一条细线 + 三枚同题材素材（左中右），比单点更像成品。"""
    im, d = _canvas(w, h)
    y = h * SS / 2
    _line(d, 46, w - 46, y, color, 0.8, 120)
    sp = _center(["flower-spray", "leaf-spray"], h, accent, mono=False, ratio=0.62,
                 seed=kw.get("seed", 1))
    if sp is not None:
        sp = _tint(sp, accent, 0.40)
    cx = w * SS / 2
    if sp is not None:
        im.alpha_composite(sp, (int(cx - sp.size[0] / 2), int(y - sp.size[1] / 2)))
        side = sp.size[0] / 2 + 70 * SS
    else:
        side = 120 * SS
    for sgn in (-1, 1):
        _dots(d, cx + sgn * side, y, 2.6, accent, 12, 3)
    return im


STYLES = {
    "hair": rule_hair, "dots": rule_dots, "double": rule_double,
    "wave": rule_wave, "wave2": rule_wave2, "arc": rule_arc,
    "swash": rule_swash, "fade": rule_fade, "bracket": rule_bracket,
    "tick": rule_tick, "sprig": rule_sprig, "run": rule_run,
    "star": rule_star, "petal": rule_petal,
}


def render(style, w=1200, h=150, color="#2F2A26", accent="#B4632F", **kw):
    im = STYLES[style](w, h, _hex(color), _hex(accent), **kw)
    return im.resize((w, h), Image.LANCZOS)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--style", default="")
    p.add_argument("--cat", default="")
    p.add_argument("--color", default="#2F2A26")
    p.add_argument("--accent", default="#B4632F")
    p.add_argument("--w", type=int, default=1200)
    p.add_argument("--h", type=int, default=150)
    p.add_argument("--out-dir", default="data/illust/rules")
    a = p.parse_args()

    out_dir = a.out_dir if os.path.isabs(a.out_dir) else os.path.join(ROOT, a.out_dir)
    os.makedirs(out_dir, exist_ok=True)
    todo = [a.style] if a.style else list(STYLES)
    for st in todo:
        im = render(st, a.w, a.h, a.color, a.accent, cat=a.cat)
        im.save(os.path.join(out_dir, f"{st}.png"))
        print("rule", st, im.size)

    if not a.style:
        from PIL import ImageDraw as _D, ImageFont
        try:
            f = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 15)
        except Exception:
            f = None
        pad, label_h = 20, 24
        W = a.w + pad * 2
        H = (a.h + label_h + pad) * len(todo) + 44
        for bg, name in (((252, 250, 246), "light"), ((28, 27, 26), "dark")):
            sheet = Image.new("RGB", (W, H), bg)
            dd = _D.Draw(sheet)
            dd.text((pad, 12), f"dividers · {name}", fill=(140, 130, 120), font=f)
            for i, st in enumerate(todo):
                im = Image.open(os.path.join(out_dir, f"{st}.png")).convert("RGBA")
                y = 38 + i * (a.h + label_h + pad)
                sheet.paste(im, (pad, y), im)
                dd.text((pad + 4, y + a.h + 2), st, fill=(150, 140, 130), font=f)
            sheet.save(os.path.join(out_dir, f"_preview_{name}.png"))
        print("preview ok")


if __name__ == "__main__":
    main()
