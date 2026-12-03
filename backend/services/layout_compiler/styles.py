# -*- coding: utf-8 -*-
"""版式编译器 · 样式层

把内联 style 字符串解析成**属性字典**（而不是继续当字符串用），
并做三件事：
  1. 颜色归一化（rgb()/rgba()/名词色 → #rrggbb，带 alpha 时保留）
  2. 简写展开（margin / padding / border-radius / border）
  3. 噪声剔除（box-sizing 之类对版式无意义的属性）

为什么不用浏览器算 getComputedStyle：
  公众号文章是**纯内联样式**，绝大多数属性直接写在元素上，没有外链样式表。
  这里做的是"字符串 → 结构"的归一化，够用且没有 Chromium 依赖（包体已 1.4GB）。
"""

from __future__ import annotations

import re

# ---------------------------------------------------------------- 颜色

_NAMED = {
    "transparent": None,          # 特殊：表示无
    "black": "#000000", "white": "#ffffff", "red": "#ff0000", "green": "#008000",
    "blue": "#0000ff", "gray": "#808080", "grey": "#808080", "yellow": "#ffff00",
    "orange": "#ffa500", "purple": "#800080", "silver": "#c0c0c0", "navy": "#000080",
    "teal": "#008080", "maroon": "#800000", "olive": "#808000", "lime": "#00ff00",
    "aqua": "#00ffff", "fuchsia": "#ff00ff", "pink": "#ffc0cb", "brown": "#a52a2a",
}


def _hex2(v: int) -> str:
    return f"{max(0, min(255, int(round(v)))):02x}"


def normalize_color(v: str):
    """→ '#rrggbb' / '#rrggbbaa' / None(transparent) / 原字符串(认不出)"""
    if not v:
        return v
    s = v.strip().lower()
    if s in _NAMED:
        return _NAMED[s]
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            return "#" + "".join(c * 2 for c in h)
        if len(h) == 6:
            return "#" + h
        if len(h) == 8:
            return "#" + h
        return s
    m = re.match(r"rgba?\(([^)]+)\)", s)
    if m:
        parts = [p.strip() for p in re.split(r"[,/]", m.group(1)) if p.strip()]
        if len(parts) >= 3:
            try:
                r, g, b = (float(parts[i].rstrip("%")) for i in range(3))
                out = "#" + _hex2(r) + _hex2(g) + _hex2(b)
                if len(parts) == 4:
                    a = parts[3]
                    alpha = float(a.rstrip("%")) / (100 if a.endswith("%") else 1)
                    if alpha < 1:
                        out += _hex2(alpha * 255)
                return out
            except Exception:
                return s
    return s


# ---------------------------------------------------------------- 数值

def parse_length(v: str):
    """'15px' → 15.0；'1.8' → 1.8；'2em' → ('em', 2)；认不出 → None"""
    if v is None:
        return None
    s = str(v).strip().lower()
    m = re.match(r"^(-?[\d.]+)\s*(px|em|rem|%|pt|vw|vh)?$", s)
    if not m:
        return None
    num = float(m.group(1))
    unit = m.group(2) or ""
    if unit in ("", "px"):
        return num
    return (unit, num)


_EDGE_ORDER = ("top", "right", "bottom", "left")


def expand_box(value: str) -> dict:
    """margin/padding 简写 → {top,right,bottom,left}"""
    parts = [p for p in re.split(r"\s+", str(value).strip()) if p]
    if not parts:
        return {}
    if len(parts) == 1:
        parts = parts * 4
    elif len(parts) == 2:
        parts = [parts[0], parts[1], parts[0], parts[1]]
    elif len(parts) == 3:
        parts = [parts[0], parts[1], parts[2], parts[1]]
    return {k: parse_length(v) for k, v in zip(_EDGE_ORDER, parts[:4])}


def expand_radius(value: str) -> dict:
    parts = [p for p in re.split(r"\s+", str(value).strip()) if p]
    if not parts:
        return {}
    if len(parts) == 1:
        return {k: parse_length(parts[0]) for k in ("tl", "tr", "br", "bl")}
    if len(parts) == 2:
        tl, tr = parts[0], parts[1]
        return {"tl": parse_length(tl), "tr": parse_length(tr),
                "br": parse_length(tl), "bl": parse_length(tr)}
    if len(parts) == 3:
        return {"tl": parse_length(parts[0]), "tr": parse_length(parts[1]),
                "br": parse_length(parts[2]), "bl": parse_length(parts[1])}
    return {"tl": parse_length(parts[0]), "tr": parse_length(parts[1]),
            "br": parse_length(parts[2]), "bl": parse_length(parts[3])}


# ---------------------------------------------------------------- 主解析

NOISE_PROPS = {
    "box-sizing", "white-space", "word-break", "word-wrap", "overflow-wrap",
    "vertical-align", "outline", "cursor", "user-select", "-webkit-tap-highlight-color",
    "list-style", "outline-offset", "visibility", "z-index",
}

COLOR_PROPS = {"color", "background-color", "border-color", "border-top-color",
               "border-bottom-color", "border-left-color", "border-right-color",
               "background", "fill", "stroke"}

SHORTHAND_BOX = {"margin", "padding"}
SHORTHAND_RADIUS = {"border-radius"}


def _split_decl(s: str):
    """按 ; 切声明，但不要切到 rgb(...)/url(...) 里面"""
    out, buf, depth = [], [], 0
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == ";" and depth == 0:
            out.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if buf:
        out.append("".join(buf))
    return [x.strip() for x in out if x.strip()]


def parse_style(style: str) -> dict:
    """内联 style → 归一化属性字典（键全部小写，值已归一化）"""
    if not style:
        return {}
    raw = {}
    for decl in _split_decl(style):
        if ":" not in decl:
            continue
        k, v = decl.split(":", 1)
        k = k.strip().lower()
        v = v.strip()
        if not k or not v:
            continue
        if k.startswith("-") and not k.startswith("-webkit"):
            continue
        raw[k] = v

    out = {}
    for k, v in raw.items():
        if k in NOISE_PROPS:
            continue
        # 微信懒加载占位：图片先 opacity:0，等 JS 再置 1。
        # 我们导出的是静态 HTML，JS 不会跑 → 保留 0 等于把图导成"隐形"。
        if k == "opacity":
            try:
                if float(str(v).strip()) == 0:
                    continue
            except Exception:
                pass
        if k in SHORTHAND_BOX:
            box = expand_box(v)
            for edge, num in box.items():
                out[f"{k}-{edge}"] = num
            continue
        if k in SHORTHAND_RADIUS:
            for corner, num in expand_radius(v).items():
                out[f"border-radius-{corner}"] = num
            continue
        if k == "border" or k.startswith("border-") and k.count("-") >= 1 and k.split("-")[-1] in ("top", "bottom", "left", "right"):
            m = re.match(r"^(-?[\d.]+)\s*(px|em)?\s+(\w+)\s+(.+)$", v)
            if m:
                base = k if k == "border" else k.rsplit("-", 1)[0]
                side = "" if k == "border" else "-" + k.split("-")[-1]
                out[f"{base}-width{side}"] = parse_length(m.group(1) + (m.group(2) or "px"))
                out[f"{base}-style{side}"] = m.group(3)
                out[f"{base}-color{side}"] = normalize_color(m.group(4))
                continue
        if k in COLOR_PROPS:
            if k == "background":
                # background 可能是 'red' / '#fff url(...) no-repeat'
                first = v.split()[0] if v.split() else v
                col = normalize_color(first)
                if isinstance(col, str) and (col.startswith("#") or col in _NAMED):
                    out["background-color"] = col
                continue
            out[k] = normalize_color(v)
            continue
        if k in ("font-size", "line-height", "letter-spacing", "text-indent",
                 "width", "height", "max-width", "min-height", "border-width",
                 "box-shadow", "font-weight", "opacity", "padding-top"):
            if k == "font-weight":
                fw = v.strip().lower()
                out[k] = 700 if fw in ("bold", "bolder") else (400 if fw in ("normal", "lighter") else parse_length(fw))
            else:
                out[k] = parse_length(v) if k != "box-shadow" and "color" not in k else v
            continue
        out[k] = v
    return out


def style_noise_only(style: dict) -> bool:
    """这套样式是否"什么都没说"（只用来判断包裹层能否折叠）"""
    for k, v in style.items():
        if k in NOISE_PROPS:
            continue
        if k.startswith(("margin", "padding")):
            if v in (0, 0.0, None):
                continue
            return False
        if k in ("width", "height"):
            if v in (100, ("%", 100), None) or (isinstance(v, tuple) and v[1] == 100):
                continue
            return False
        if k in ("background-color",) and v in (None, "#ffffff", "#fff"):
            continue
        return False
    return True


# ---------------------------------------------------------------- 令牌归类

NEUTRAL_TEXT = {"#000000", "#333333", "#3f3f3f", "#262626", "#1a1a1a", "#222222"}
LIGHT_BG = {"#ffffff", "#fefefe", "#fdfdfd", "#fafafa", "#f8f8f8", "#f7f7f7", "#f5f5f5"}


def is_neutral_color(c: str) -> bool:
    if not c or not isinstance(c, str) or not c.startswith("#") or len(c) < 7:
        return True
    r, g, b = int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
    mx, mn = max(r, g, b), min(r, g, b)
    return (mx - mn) <= 24          # 近似灰


def is_light(c: str) -> bool:
    if not c or not isinstance(c, str) or not c.startswith("#") or len(c) < 7:
        return False
    r, g, b = int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
    return (0.299 * r + 0.587 * g + 0.114 * b) > 230


# ---------------------------------------------------------------- 色差

def rgb_of(c: str):
    """'#rrggbb' → (r,g,b)；认不出 → None"""
    if not c or not isinstance(c, str) or not c.startswith("#") or len(c) < 7:
        return None
    try:
        return (int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16))
    except Exception:
        return None


def dist_rgb(a, b) -> float:
    """感知加权色差（0~255）"""
    return abs(a[0] - b[0]) * 0.3 + abs(a[1] - b[1]) * 0.59 + abs(a[2] - b[2]) * 0.11


def lum_of(rgb) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
