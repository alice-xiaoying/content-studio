# -*- coding: utf-8 -*-
"""对比度工具（供 geometry_enforce 选前景色用）。"""
import colorsys


def hex2rgb(h: str):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return None
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def _lin(c: float) -> float:
    c = c / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def rel_lum(rgb) -> float:
    r, g, b = (_lin(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    la, lb = rel_lum(a), rel_lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def best_fg(bg_hex: str, light: str = "#FFFFFF", dark: str = "#1A1A1A"):
    """在给定背景上，选白字还是黑字（取对比度高的那个）。"""
    bg = hex2rgb(bg_hex)
    if not bg:
        return light
    c_light = contrast(hex2rgb(light), bg)
    c_dark = contrast(hex2rgb(dark), bg)
    return light if c_light >= c_dark else dark


def ensure_readable(bg_hex: str, want: float = 4.5) -> str:
    """
    返回一个在该背景上对比度 >= want 的前景色。
    先试白/黑，都不够（背景是中灰）时，把背景色调亮或调暗到能拉开对比。
    """
    bg = hex2rgb(bg_hex)
    if not bg:
        return "#FFFFFF"
    cand = best_fg(bg_hex)
    if contrast(hex2rgb(cand), bg) >= want:
        return cand
    # 背景太"中"了：改成纯白或纯黑，取对比高的
    return "#FFFFFF" if rel_lum(bg) < 0.18 else "#111111"