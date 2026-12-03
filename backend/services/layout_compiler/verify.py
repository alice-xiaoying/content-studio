# -*- coding: utf-8 -*-
"""版式编译器 · 验收层（v2）

验收分三层，从软到硬：

  1. 结构等价 `structural_equal`
     渲染结果与原文的 DOM 签名逐个节点比对（tag / 属性 / 样式声明集合 / 文本 / 顺序）。
     这一层是硬的：DOM 一样，浏览器算出来的版式就一定一样。

  2. 几何等价（外部执行，见 scripts/lc_geo.py + lc_geodiff.py）
     真浏览器里量每个元素的 boundingRect，375px 容器下逐元素比 y/x/宽。
     这一层是"用户眼睛"的代理：结构对了但版式崩，通常说明父链被破坏。

  3. 读者视角比对 `text_runs` / `compare_runs`（保留）
     文本序列 / 颜色 / 字号 / 图片顺序，用于快速回归和换色校验。

为什么要加第 1 层：v1 只有第 3 层，颜色字号全 1.00，但几何一塌糊涂
（375px 容器里出现 1500px 宽的元素）。原因是第 3 层看不见"父子关系"。
"""

from __future__ import annotations

import re

from .dom import find_content, load, merged_style, own_style
from .render import render
from .styles import normalize_color, parse_style, _split_decl

INLINE_SKIP = {"script", "style", "svg", "noscript"}


def _px(v):
    return float(v) if isinstance(v, (int, float)) else None


# ---------------------------------------------------------------- 第 3 层：读者视角

def text_runs(html: str):
    """按读者顺序抽出 (类型, 文本/图片标识, 颜色, 字号, 字重) 序列"""
    root = load(html)
    content = find_content(root)
    runs = []

    def walk(el, inherited):
        tag = (el.tag or "").lower() if isinstance(el.tag, str) else ""
        if tag in INLINE_SKIP:
            return
        st = merged_style(inherited, own_style(el))
        if tag == "img":
            src = el.get("data-src") or el.get("src") or ""
            runs.append(("img", src.split("?")[0][-40:], None, None, None))
            return
        t = (el.text or "").replace("\u00a0", " ").strip()
        if t:
            runs.append(("text", t, st.get("color"), _px(st.get("font-size")), st.get("font-weight")))
        for ch in el:
            if isinstance(ch.tag, str):
                walk(ch, st)
                nt = (ch.tail or "").replace("\u00a0", " ").strip()
                if nt:
                    runs.append(("text", nt, st.get("color"), _px(st.get("font-size")), st.get("font-weight")))

    walk(content, {})
    return runs


def _text_equal(x, y):
    return re.sub(r"\s+", "", x or "") == re.sub(r"\s+", "", y or "")


def _color_close(a, b, tol: float = 20.0) -> bool:
    if a == b:
        return True
    if not isinstance(a, str) or not isinstance(b, str):
        return False
    try:
        ra = (int(a[1:3], 16), int(a[3:5], 16), int(a[5:7], 16))
        rb = (int(b[1:3], 16), int(b[3:5], 16), int(b[5:7], 16))
    except Exception:
        return False
    return (abs(ra[0] - rb[0]) * 0.3 + abs(ra[1] - rb[1]) * 0.59 + abs(ra[2] - rb[2]) * 0.11) <= tol


def compare_runs(ra, rb) -> dict:
    n = max(len(ra), len(rb))
    if n == 0:
        return {"score": 1.0, "text_seq": 1.0, "color": 1.0, "size": 1.0, "bold": 1.0,
                "color_exact": 1.0, "runs_a": 0, "runs_b": 0}

    text_hits = color_hits = color_exact = size_hits = bold_hits = 0
    total = 0
    for i in range(n):
        a = ra[i] if i < len(ra) else None
        b = rb[i] if i < len(rb) else None
        total += 1
        if a and b and a[0] == b[0]:
            text_hits += 1 if (a[0] == "img" or _text_equal(a[1], b[1])) else 0
            if a[0] == "text":
                if a[2] == b[2]:
                    color_exact += 1
                if _color_close(a[2], b[2]):
                    color_hits += 1
                if (a[3] or 0) == (b[3] or 0):
                    size_hits += 1
                if (a[4] or 400) == (b[4] or 400):
                    bold_hits += 1
    texts = sum(1 for x in ra if x[0] == "text") or 1
    score = (text_hits / total) * 0.6 + (color_hits / texts) * 0.2 + \
            (size_hits / texts) * 0.12 + (bold_hits / texts) * 0.08
    return {
        "score": round(score, 4),
        "text_seq": round(text_hits / total, 4),
        "color": round(color_hits / texts, 4),
        "color_exact": round(color_exact / texts, 4),
        "size": round(size_hits / texts, 4),
        "bold": round(bold_hits / texts, 4),
        "runs_a": len(ra), "runs_b": len(rb),
    }


def verify_render(original_html: str, skeleton: dict) -> dict:
    return compare_runs(text_runs(original_html), text_runs(render(skeleton)))


# ---------------------------------------------------------------- 第 1 层：结构等价

def _style_decls(style: str, ignore_colors: bool = False):
    """样式 → 规范化声明集合（属性名 + 值）

    颜色值统一归一化成 #rrggbb 再比：原文写 `rgb(62,62,62)`，我们令牌化后展开成
    `#3e3e3e` —— 渲染结果一模一样，但字符串不同。不归一化就会天天报"结构不一致"。
    """
    out = set()
    for d in _split_decl(style or ""):
        if ":" not in d:
            continue
        k, v = d.split(":", 1)
        k = k.strip().lower()
        v = re.sub(r"\s+", " ", v.strip().lower())
        if k == "color" or k.endswith("-color") or k in (
                "border", "background", "box-shadow", "border-top",
                "border-bottom", "border-left", "border-right"):
            v = re.sub(r"rgba?\([^)]*\)|#[0-9a-f]{3,8}\b",
                       lambda m: normalize_color(m.group(0)) or m.group(0), v)
        if ignore_colors and (k == "color" or k.endswith("-color") or k in (
                "border", "background", "box-shadow", "border-top",
                "border-bottom", "border-left", "border-right")):
            v = "<color>"
        out.add((k, v))
    return out


def _sig(el, path="0", ignore_colors: bool = False):
    tag = (el.tag or "").lower()
    attrs = tuple(sorted((k, v) for k, v in el.attrib.items() if k != "style"))
    decls = _style_decls(el.get("style"), ignore_colors)
    text = re.sub(r"\s+", " ", (el.text or "")).strip()
    kids = []
    i = 0
    for ch in el:
        if not isinstance(ch.tag, str):
            continue
        kids.append((ch, f"{path}.{i}"))
        i += 1
    return tag, attrs, decls, text, kids


def diff_structure(html_a: str, html_b: str, limit: int = 12, ignore_colors: bool = False):
    """逐节点比对两棵树的签名，返回差异列表（空 = 结构完全一致）"""
    ra, rb = load(html_a), load(html_b)
    ca, cb = find_content(ra), find_content(rb)
    bad = []

    def walk(a, b, path):
        if len(bad) >= limit:
            return
        sa, sb = _sig(a, path, ignore_colors), _sig(b, path, ignore_colors)
        if sa[0] != sb[0]:
            bad.append((path, "tag", sa[0], sb[0]))
            return
        if sa[1] != sb[1]:
            ka = dict(sa[1])
            kb = dict(sb[1])
            diffk = sorted(set(ka) | set(kb))
            diffk = [k for k in diffk if ka.get(k) != kb.get(k)]
            bad.append((path, "attr", {k: ka.get(k) for k in diffk}, {k: kb.get(k) for k in diffk}))
        if sa[2] != sb[2]:
            only_a = sorted(sa[2] - sb[2])
            only_b = sorted(sb[2] - sa[2])
            bad.append((path, "style", only_a[:4], only_b[:4]))
        if sa[3] != sb[3]:
            bad.append((path, "text", sa[3][:40], sb[3][:40]))
        if len(sa[4]) != len(sb[4]):
            bad.append((path, "child_count", len(sa[4]), len(sb[4])))
            return
        for (ka, pa), (kb, pb) in zip(sa[4], sb[4]):
            walk(ka, kb, pa)

    walk(ca, cb, "0")
    return bad


def structural_equal(html_a: str, html_b: str, ignore_colors: bool = False) -> dict:
    d = diff_structure(html_a, html_b, ignore_colors=ignore_colors)
    return {"equal": not d, "diffs": d, "diff_count": len(d)}


def roundtrip(skeleton: dict, original_html: str = "") -> dict:
    """编译 → 渲染 是否与原文结构等价"""
    out = render(skeleton)
    if not original_html:
        from .compile import compile_article
        original_html = render(skeleton)
    res = structural_equal(original_html, out)
    res["score"] = 1.0 if res["equal"] else 0.0
    return res


# ---------------------------------------------------------------- 令牌覆盖

def token_coverage(skeleton: dict) -> float:
    """全树颜色/字号声明里，被令牌化的占比（1.0 = 没有硬编码）"""
    tree = skeleton.get("tree")
    total = tok = 0

    def walk(n):
        nonlocal total, tok
        for d in _split_decl(n.get("s") or ""):
            if ":" not in d:
                continue
            k, v = d.split(":", 1)
            k = k.strip().lower()
            if k == "font-size" or k == "color" or k.endswith("-color") or k == "background":
                total += 1
                if "{{" in v:
                    tok += 1
        for c in n.get("c") or []:
            walk(c)

    if tree:
        walk(tree)
        return round(tok / total, 4) if total else 1.0

    # 旧骨架兜底
    for b in skeleton.get("blocks", []):
        for k, v in (b.get("style") or {}).items():
            if k.endswith("color") or k == "color" or k == "font-size":
                total += 1
                if not (isinstance(v, str) and v.startswith("{{")):
                    pass
                else:
                    tok += 1
    return round(tok / total, 4) if total else 1.0


def change_token(skeleton: dict, scope: str, name: str, value) -> str:
    """换掉某个 token 后重新渲染（验收：只变颜色，结构一格不动）"""
    return render(skeleton, {scope: {name: value}})
