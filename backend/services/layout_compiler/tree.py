# -*- coding: utf-8 -*-
"""版式编译器 · 骨架树（v2）

为什么必须保留整棵树，而不是摊平成块列表
------------------------------------------------
真实推文（6 篇辩论赛样本实测）里：
    display:flex 42 处 / grid 15 处 / transform 33 处 / overflow:hidden 43 处
这些元素的**版式完全依赖父子关系**——flex 子项的宽度由父容器决定，grid 的格子位置
写在子项上，transform 的百分比参照父盒。一旦把子树摊平成兄弟块，这些约束全部失效：
文字挤出去、卡片拉成 1500px、间距全乱。

v1 的做法（块列表 + inner 透传）在"颜色/字号"上能到 1.00，但几何一塌糊涂：
375px 容器里出现 1500px 宽的元素，209 个元素溢出右边界。**指标选错，就会以为做对了。**

v2 的取舍：渲染保真优先
    · 树结构一格不动（tag / 属性 / 文本 / tail 全部保留）
    · style 只把**精确匹配**的颜色和字号换成 {{token}}，其余字节原样
    · 于是 render(compile(x)) 与原文逐字节一致 —— 版式不可能变
    · "学版式"变成另一层：从树里抽 semantic unit（卡片/横幅/引用）和文本槽位，
      复用时只替换槽位文本，树仍是原树
"""

from __future__ import annotations

import html as htmlmod
import re

from lxml import etree

from .styles import (dist_rgb, lum_of, normalize_color, parse_style, rgb_of,
                     _split_decl)

VOID_TAGS = {"img", "br", "hr", "input", "meta", "link", "source", "col",
             "area", "base", "wbr", "embed", "param", "track"}
SKIP_TAGS = {"script", "noscript", "style", "template"}

# 微信把正文/懒加载图片先隐藏（visibility:hidden; opacity:0），等 JS 再显示。
# 我们导出的是静态 HTML，JS 不跑 → 必须去掉，否则整篇/整图看不见。
_HIDE_DECL = re.compile(r"^\s*(visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0*)?)\s*$", re.I)

_COLOR_VALUE = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)")


def token_for_color(v: str, tokens: dict, harmonize: bool = False):
    """颜色值 → token 名

    harmonize=False：只认**完全相等**（保证 render 出来与原文一字不差）
    harmonize=True ：色差 ≤12 且明暗档次一致也算（换风格时让近色跟着走，
                     代价是这些近色会被拉齐到 token 值，需要报告改了几处）

    ⚠️ 入参可能是 rgb(62,62,62) 这种写法，必须先归一化成 #rrggbb 再比。
    早期版本直接拿原串比，结果**一个颜色都没命中**（统计里 token_colors=0），
    换色点了没反应，而"结构一致"仍然报 True —— 静默假成功。
    """
    cols = tokens.get("color") or {}
    lv = (v or "").strip().lower()
    if not lv:
        return None
    norm = normalize_color(lv)
    cands = [lv]
    if isinstance(norm, str):
        cands.insert(0, norm.lower())
    for c in cands:
        for name, tv in cols.items():
            if isinstance(tv, str) and tv.lower() == c:
                return name
    if not harmonize:
        return None
    rgb = None
    for c in cands:
        rgb = rgb_of(c)
        if rgb:
            break
    if not rgb:
        return None
    best, bestd = None, 999.0
    for name, tv in cols.items():
        tr = rgb_of(tv or "")
        if not tr:
            continue
        d = dist_rgb(rgb, tr)
        if d < bestd:
            best, bestd = name, d
    if best and bestd <= 12 and abs(lum_of(rgb) - lum_of(rgb_of(cols[best]))) <= 40:
        return best
    return None


def tokenize_style(src: str, tokens: dict, harmonize: bool = False) -> str:
    """把 style 里的颜色/字号换成 {{token}}，**默认只精确命中**才换

    为什么只精确命中：聚类平均出来的颜色会让 render 的值与原值差几个色阶，
    "还原度 1.00" 就变成了假象。要整体协调请显式调 harmonize（改动会有报告）。
    """
    if not src:
        return src
    type_ = tokens.get("type") or {}
    body = type_.get("body")
    head = type_.get("heading")

    out = []
    for decl in _split_decl(src):
        if ":" not in decl:
            out.append(decl)
            continue
        prop, val = decl.split(":", 1)
        p, v = prop.strip().lower(), val.strip()
        newv = None

        if p == "font-size":
            px = parse_style(f"font-size:{v}").get("font-size")
            if isinstance(px, (int, float)):
                if body is not None and abs(px - float(body)) < 0.01:
                    newv = "{{type.body}}"
                elif head is not None and abs(px - float(head)) < 0.01:
                    newv = "{{type.heading}}"
        elif p == "color" or p.endswith("-color"):
            name = token_for_color(v, tokens, harmonize)
            if name:
                newv = "{{color.%s}}" % name
        elif p in ("background", "border", "border-top", "border-bottom",
                   "border-left", "border-right", "box-shadow", "background-image"):
            # 只在值里替换"整段颜色记号"，其余（url/位置/粗细）保持原样
            m = _COLOR_VALUE.search(v)
            if m:
                name = token_for_color(m.group(0), tokens, harmonize)
                if name:
                    newv = v[:m.start()] + "{{color.%s}}" % name + v[m.end():]

        if newv and newv != v:
            out.append(f"{prop.strip()}: {newv}")
        else:
            out.append(decl)
    return "; ".join(out)


def _esc_text(s: str) -> str:
    return htmlmod.escape(s or "", quote=False)


def _esc_attr(s: str) -> str:
    return htmlmod.escape(s or "", quote=True)


def clean_style(src: str) -> str:
    """去掉 visibility:hidden / opacity:0（静态页看不见的坑）"""
    if not src:
        return ""
    keep = [d for d in _split_decl(src) if not _HIDE_DECL.match(d)]
    return "; ".join(keep)


def promote_img_src(el) -> bool:
    """微信图片是懒加载：src 为空，真地址在 data-src。静态页必须补上，否则全是空白"""
    if (el.get("src") or "").strip():
        return False
    ds = (el.get("data-src") or el.get("data-original") or "").strip()
    if not ds:
        return False
    el.set("src", ds)
    return True


def build_tree(el, tokens: dict, harmonize: bool = False, stats: dict | None = None):
    """lxml 元素 → 骨架树节点

    节点字段：
        t 标签名 · a 属性（不含 style）· s 内联样式（已令牌化）
        x 元素内前导文本 · q tail 文本（紧跟本元素之后的文本）· c 子节点
        r 原样 HTML（svg 这类不能拆的）
    """
    if stats is None:
        stats = {"nodes": 0, "token_colors": 0, "token_sizes": 0, "img_promoted": 0}
    tag = (el.tag or "").lower()
    if tag in SKIP_TAGS:
        return None

    # svg / math 这类拆开必坏，整段原样保留（里面也不做令牌化）
    if tag in ("svg", "math", "canvas", "video", "iframe"):
        stats["nodes"] += 1
        return {"t": "__raw", "r": etree.tostring(el, encoding="unicode", method="html")}

    if tag == "img" and promote_img_src(el):
        stats["img_promoted"] += 1

    node: dict = {"t": tag}

    attrs = {k: v for k, v in el.attrib.items() if k != "style"}
    if attrs:
        node["a"] = attrs

    src_style = el.get("style")
    if src_style:
        st = tokenize_style(src_style, tokens, harmonize)
        st = clean_style(st)
        if st:
            node["s"] = st
            before = parse_style(src_style)
            after = parse_style(st)
            for k in before:
                if before[k] != after.get(k):
                    if k == "font-size":
                        stats["token_sizes"] += 1
                    elif "color" in k:
                        stats["token_colors"] += 1

    if el.text:
        node["x"] = el.text

    kids = []
    for ch in el:
        if not isinstance(ch.tag, str):
            continue
        cn = build_tree(ch, tokens, harmonize, stats)
        if cn is None:
            continue
        if ch.tail:
            cn["q"] = ch.tail
        kids.append(cn)
    if kids:
        node["c"] = kids

    stats["nodes"] += 1
    return node


def render_node(n: dict, tokens: dict) -> str:
    t = n["t"]
    if t == "__raw":
        return resolve(n.get("r") or "", tokens)

    parts = [t]
    for k, v in (n.get("a") or {}).items():
        parts.append(f' {k}="{_esc_attr(v)}"')
    s = n.get("s")
    if s:
        parts.append(f' style="{_esc_attr(resolve(s, tokens))}"')
    open_tag = "<" + "".join(parts) + ">"
    if t in VOID_TAGS:
        return open_tag + _esc_text(n.get("q") or "")

    inner = _esc_text(n.get("x") or "")
    for c in n.get("c") or []:
        inner += render_node(c, tokens)
    return open_tag + inner + "</" + t + ">" + _esc_text(n.get("q") or "")


PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)\.([a-z_]+)\s*\}\}")


def resolve(text: str, tokens: dict) -> str:
    if not text or "{{" not in text:
        return text

    def sub(m):
        scope, name = m.group(1), m.group(2)
        val = (tokens.get(scope) or {}).get(name)
        if val is None:
            return m.group(0)
        if isinstance(val, (int, float)):
            return f"{float(val):g}px" if scope == "type" else f"{val:g}"
        return str(val)

    return PLACEHOLDER.sub(sub, text)


# ---------------------------------------------------------------- 语义层（从树里派生）

def walk(nodes, path=()):
    for i, n in enumerate(nodes or []):
        p = path + (i,)
        yield p, n
        yield from walk(n.get("c"), p)


def text_slots(tree: dict):
    """文本槽位：每个"自己带文字"的节点 = 一个可替换的位置

    复用时模型要做的只有一件事：把新段落填进这些槽位（按阅读顺序）。
    树的形状、样式、图片位置都不归它管。
    """
    out = []
    for p, n in walk([tree]):
        x = (n.get("x") or "").strip()
        if x:
            out.append({"path": list(p), "tag": n["t"], "text": x,
                        "chars": len(x), "style": n.get("s") or ""})
    return out


def media_slots(tree: dict):
    out = []
    for p, n in walk([tree]):
        if n["t"] == "img":
            out.append({"path": list(p), "src": (n.get("a") or {}).get("src", ""),
                        "width": (n.get("a") or {}).get("width"),
                        "height": (n.get("a") or {}).get("height"),
                        "style": n.get("s") or ""})
        elif n["t"] == "__raw":
            out.append({"path": list(p), "src": "", "kind": "raw"})
    return out


def node_count(tree: dict) -> int:
    return sum(1 for _ in walk([tree]))
