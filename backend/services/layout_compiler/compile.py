# -*- coding: utf-8 -*-
"""版式编译器 · 编译层

article html ──▶ skeleton(json)

骨架里存三样东西：
  · tokens   —— 语义化设计变量（color.text / color.accent / type.body …）
  · blocks[] —— 块序列，每块有 role / tag / style（已令牌化）/ inner（已令牌化）
  · media    —— 图片槽位（比例、是否全宽）

"令牌化"是这套东西的关键：块里所有颜色/字号都被换成 `{{accent}}` 这类占位，
渲染时再取值。于是"换一个颜色"= 改一个 token，全文一起变，而结构一格不动。
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter

from lxml import etree

from .dom import (VOID_TAGS, extract_blocks, find_content, images_of, load,
                  merged_style, own_style, style_signature, text_of)
from .styles import is_light, is_neutral_color, parse_style
from . import motion as motion_mod
from .tree import build_tree, media_slots, node_count, text_slots

UNITLESS = {"line-height", "opacity", "font-weight", "z-index", "flex", "order", "flex-grow"}

SIGN_WORDS = ("编辑", "审核", "来源", "排版", "摄影", "文案", "责编", "撰稿", "指导老师", "出品")

ROLE_LABEL = {
    "cover": "封面/横幅", "heading": "小标题", "paragraph": "正文段落",
    "quote": "引用/强调块", "card": "卡片", "figure": "图片", "divider": "分隔线",
    "sign": "署名/尾注", "panel": "空容器",
}


# ---------------------------------------------------------------- 序列化

def serialize_style(d: dict) -> str:
    """属性字典 → 内联 style（值里允许出现 {{token}} 占位）"""
    parts = []
    for k, v in d.items():
        if v is None:
            continue
        if isinstance(v, tuple):           # (unit, num) —— 非 px 单位，原样保留
            val = f"{v[1]:g}{v[0]}"
        elif isinstance(v, (int, float)):
            if k in UNITLESS:
                val = f"{v:g}"
            elif k.endswith("color") or k in ("color",):
                val = str(v)
            else:
                val = f"{v:g}px"
        else:
            val = str(v)
        parts.append(f"{k}: {val}")
    return "; ".join(parts)


# ---------------------------------------------------------------- 角色判定

def _px(v):
    return v if isinstance(v, (int, float)) else None


def classify(el, style, text, imgs, index):
    tag = (el.tag or "").lower()
    size = _px(style.get("font-size"))
    weight = style.get("font-weight")
    bg = style.get("background-color")
    pad = max([_px(v) or 0 for k, v in style.items() if k.startswith("padding")] or [0])
    radius = max([_px(v) or 0 for k, v in style.items() if k.startswith("border-radius")] or [0])
    left_border = _px(style.get("border-left-width")) or 0
    height = _px(style.get("height"))

    if imgs and len(text) <= 4:
        return "cover" if index == 0 else "figure"
    if tag == "hr" or (not text and height is not None and 0 < height <= 4):
        return "divider"
    if not text and not imgs:
        return "panel"
    if weight and weight >= 700 and (size is None or size >= 16) and len(text) <= 40:
        return "heading"
    if left_border >= 2 or tag == "blockquote":
        return "quote"
    if bg and not is_light(bg) and pad > 0:
        return "card"
    if radius >= 8 and pad > 0:
        return "card"
    if len(text) <= 40 and any(w in text for w in SIGN_WORDS):
        return "sign"
    return "paragraph"


# ---------------------------------------------------------------- 令牌

def _collect(blocks_raw):
    """从所有块 + 块内所有 span 收集颜色/字号，用于归纳 token

    sizes_long 单独统计"长文本块"（>=60 字）里的字号——那才是正文字号；
    全量众数会被标题/封面/署名的 20px 抢走。
    """
    colors, sizes, sizes_long, bgs, borders = Counter(), Counter(), Counter(), Counter(), Counter()
    for b in blocks_raw:
        is_long = len(b["text"]) >= 60
        for k, v in b["style"].items():
            if k.endswith("color") or k == "color":
                if isinstance(v, str) and v and v != "transparent":
                    (bgs if k.startswith("background") else colors)[v] += 1
            if k == "border-color" or k.endswith("-color") and k.startswith("border"):
                if isinstance(v, str) and v:
                    borders[v] += 1
        for el in b["el"].iter():
            if not isinstance(el.tag, str):
                continue
            st = own_style(el)
            for k, v in st.items():
                if (k.endswith("color") or k == "color") and isinstance(v, str) and v != "transparent":
                    (bgs if k.startswith("background") else colors)[v] += 1
                if k == "font-size" and isinstance(v, (int, float)):
                    sizes[v] += 1
                    if is_long:
                        sizes_long[v] += 1
    return colors, sizes, sizes_long, bgs, borders


def _near_white(c: str) -> bool:
    if not c or not isinstance(c, str) or not c.startswith("#") or len(c) < 7:
        return False
    r, g, b = int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
    return min(r, g, b) >= 248


def _rgb(c: str):
    if not c or not isinstance(c, str) or not c.startswith("#") or len(c) < 7:
        return None
    try:
        return (int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16))
    except Exception:
        return None


def _dist(a, b) -> float:
    return (abs(a[0] - b[0]) * 0.3 + abs(a[1] - b[1]) * 0.59 + abs(a[2] - b[2]) * 0.11)


def _lum(rgb) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def cluster_palette(colors: Counter, max_n: int = 6):
    """把散装色号聚成"调色板"：相近色合并（加权中位），按出现次数排序

    为什么必须聚：一篇真实推文里常出现 #2487ba / #2187b8 / #2b8ac0 这种肉眼分不出的
    变体，逐色建 token 会让调色板爆炸；不建 token 则换色只改一半。
    """
    clusters = []
    for c, n in colors.most_common():
        rgb = _rgb(c)
        if rgb is None:
            continue
        for cl in clusters:
            if _dist(rgb, cl["rgb"]) <= 16:
                total = cl["count"] + n
                cl["rgb"] = tuple(
                    (cl["rgb"][i] * cl["count"] + rgb[i] * n) / total for i in range(3)
                )
                cl["count"] = total
                cl.setdefault("members", Counter())[c] += n
                break
        else:
            clusters.append({"rgb": rgb, "count": n, "members": Counter({c: n})})
    clusters.sort(key=lambda x: -x["count"])
    return clusters[:max_n]


def _name_palette(clusters, text_counts=None):
    """给聚类起语义名：text / accent / surface / accent_soft / text_muted / border

    accent 的挑法：**按"被当作文字颜色"的权重**，不是按总面积/次数。
    否则浅色装饰底（#61c6ea 这种）会因为铺得多而抢走 accent 的位置，
    用户换色时会发现"我改的是背景不是强调字"。

    ⚠️ token 值取"该簇里真实出现过的色号"，不是簇中心平均值。
    因为令牌化默认只精确命中：若写平均值，render 出来的每个颜色都和原文差几个色阶，
    "结构完全一致"就变成了假象（早期版本踩过，色值漂移但不报错）。
    """
    text_counts = text_counts or {}

    def tw(cl):
        return sum(text_counts.get(m, 0) for m in cl.get("members", ()))

    remaining = list(range(len(clusters)))
    out = []

    def value_of(cl, by_text=False):
        members = cl.get("members") or {}
        if members:
            if by_text:
                return max(members, key=lambda m: text_counts.get(m, 0))
            return max(members.items(), key=lambda kv: kv[1])[0]
        return "#%02x%02x%02x" % tuple(int(round(v)) for v in cl["rgb"])

    def take(pred, name, rank=None, by_text=False):
        pool = [i for i in remaining if pred(clusters[i])]
        if not pool:
            return False
        if rank:
            pool.sort(key=lambda i: rank(clusters[i]), reverse=True)
        i = pool[0]
        remaining.remove(i)
        out.append((name, value_of(clusters[i], by_text)))
        return True

    take(lambda cl: _lum(cl["rgb"]) < 130 and (max(cl["rgb"]) - min(cl["rgb"])) <= 40,
         "text", rank=tw, by_text=True)
    take(lambda cl: (max(cl["rgb"]) - min(cl["rgb"])) > 40, "accent", rank=tw, by_text=True)
    take(lambda cl: _lum(cl["rgb"]) > 225, "surface", rank=lambda cl: cl["count"])
    for name in ("accent_soft", "text_muted", "border"):
        if any(n == name for n, _v in out):
            continue
        take(lambda cl: True, name, rank=lambda cl: cl["count"])
    return out


def build_tokens(blocks_raw):
    colors, sizes, sizes_long, bgs, borders = _collect(blocks_raw)
    all_colors = Counter()
    all_colors.update(colors)
    for c, n in bgs.items():
        if c and c != "transparent":
            all_colors[c] += n

    clusters = cluster_palette(all_colors, max_n=6)
    palette = _name_palette(clusters, colors) if clusters else []
    color_tokens = {name: val for name, val in palette}
    if not color_tokens:
        color_tokens = {"text": "#000000", "accent": "#c61919", "surface": "#fdfdfd"}
    color_tokens.setdefault("text", "#000000")
    color_tokens.setdefault("accent", "#c61919")
    color_tokens.setdefault("surface", "#fdfdfd")

    body = 15.0
    for s, _n in (sizes_long or sizes).most_common():
        body = float(s)
        break
    head = max([float(s) for s, _n in sizes.items() if s > body] or [body + 4])

    return {"color": color_tokens, "type": {"body": body, "heading": head}}


# ---------------------------------------------------------------- 令牌化

def _tokenize_value(prop, val, tokens):
    """把一个属性值映射成 {{token}}，认不出就原样返回

    先精确命中，再"就近归类"：色差 <=12 且明暗档次一致才算同一个色，
    避免把深藏青误并进正文灰（那样换色会连带改掉卡片的深色底）。
    """
    if isinstance(val, str) and val.startswith("#"):
        cols = tokens.get("color") or {}
        for name, tv in cols.items():
            if tv and str(tv).lower() == val.lower():
                return "{{color.%s}}" % name
        rgb = _rgb(val)
        if rgb:
            best, bestd = None, 999.0
            for name, tv in cols.items():
                tr = _rgb(tv)
                if not tr:
                    continue
                d = _dist(rgb, tr)
                if d < bestd:
                    best, bestd = name, d
            if best and bestd <= 12 and (abs(_lum(rgb) - _lum(_rgb(cols[best]))) <= 40):
                return "{{color.%s}}" % best
        return val
    if prop == "font-size" and isinstance(val, (int, float)):
        if abs(val - tokens["type"]["body"]) < 0.01:
            return "{{type.body}}"
        if abs(val - tokens["type"]["heading"]) < 0.01:
            return "{{type.heading}}"
    return val


def tokenize_element(el, tokens):
    """把元素（及其子树）里的颜色/字号换成 token 占位；返回被令牌化的声明数"""
    n = 0
    for node in el.iter():
        if not isinstance(node.tag, str):
            continue
        raw = node.get("style")
        if not raw:
            continue
        st = parse_style(raw)
        out = {}
        for k, v in st.items():
            nv = _tokenize_value(k, v, tokens)
            if nv != v:
                n += 1
            out[k] = nv
        node.set("style", serialize_style(out))
    return n


# ---------------------------------------------------------------- 主入口

def compile_article(html_text, source_url: str = "", title: str = "",
                    harmonize: bool = False) -> dict:
    """文章 HTML → 骨架

    产物两份，用途分开：
      · tree   —— 渲染用，**保真**（结构/属性/样式逐字节保留，只换 token 值）
      · blocks —— 分析用，摊平后的语义块序列（角色统计、覆盖率、换色命中）
    """
    root = load(html_text)
    content = find_content(root)

    # 1) 先做只读分析（此时 DOM 还是原样）
    raw_blocks = []
    for i, b in enumerate(extract_blocks(content)):
        el, style = b["el"], b["style"]
        text = text_of(el)
        imgs = images_of(el)
        if not text and not imgs:
            continue
        raw_blocks.append({"el": el, "style": style, "text": text, "imgs": imgs,
                           "order": i, "depth": b["depth"]})

    # 2) 归纳 token（颜色/字号）
    tokens = build_tokens(raw_blocks)

    # 3) 再建保真树（这一步会改写 DOM 的 style，所以必须放在分析之后）
    tstats = {"nodes": 0, "token_colors": 0, "token_sizes": 0, "img_promoted": 0}
    tree = build_tree(content, tokens, harmonize=harmonize, stats=tstats)

    blocks = []
    for i, b in enumerate(raw_blocks):
        el = b["el"]
        role = classify(el, b["style"], b["text"], b["imgs"], i)
        block_style = {k: _tokenize_value(k, v, tokens) for k, v in b["style"].items()}

        media = []
        for im in b["imgs"]:
            ratio = None
            try:
                w, h = float(im["width"]), float(im["height"])
                if w > 0 and h > 0:
                    ratio = round(h / w, 4)
            except Exception:
                pass
            media.append({"kind": "img", "aspect": ratio,
                          "full_width": im["style"].get("width") in (100, ("%", 100))})

        blocks.append({
            "order": i,
            "role": role,
            "role_label": ROLE_LABEL.get(role, role),
            "tag": (el.tag or "section").lower(),
            "style": block_style,
            "style_css": serialize_style(block_style),
            "style_keys": sorted(block_style.keys()),
            "text": b["text"],
            "text_len": len(b["text"]),
            "depth": b["depth"],
            "media": media,
        })

    slots = text_slots(tree)
    # 动效：@keyframes 在 <style> 里，必须在全文（不是 #js_content 子树）上采集
    mot = motion_mod.collect(html_text)
    fp = {
        "block_count": len(blocks),
        "node_count": node_count(tree),
        "role_seq": [b["role"] for b in blocks],
        "tag_seq": [b["tag"] for b in blocks],
        "text_total": sum(b["text_len"] for b in blocks),
    }
    return {
        "id": hashlib.md5((source_url or html_text[:2000]).encode("utf-8", "ignore")).hexdigest()[:12],
        "schema": 2,
        "source": {"url": source_url, "title": title},
        "tokens": tokens,
        "tree": tree,
        "slots": [{"path": s["path"], "tag": s["tag"], "chars": s["chars"]} for s in slots],
        "media": media_slots(tree),
        "blocks": blocks,
        "motion": mot,
        "fingerprint": fp,
        "stats": tstats,
    }
