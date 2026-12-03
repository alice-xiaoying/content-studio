# -*- coding: utf-8 -*-
"""版式编译器 · DOM 层

职责：把公众号文章的 HTML 变成"块序列"。
公众号文章的脏点（实测自 6 篇真实推文）：
  · 正文在 `#js_content` 里，但外面套了 rich_media 的若干层壳
  · 内容是 `<section>` 套 `<section>` 套 `<section>` 套 `<p>` 套 `<span>`
  · 空壳层只带 `box-sizing:border-box` / `margin:0` / `max-width:100%`
  · 图片用 `data-src`（懒加载），有的还是 `src` 占位
  · 文字级别样式（字号/颜色）几乎全在 `<span>` 上，容器上什么都没有
"""

from __future__ import annotations

import re

from lxml import etree, html as lhtml

from .styles import is_light, parse_style, style_noise_only

CONTENT_SELECTORS = (
    '//*[@id="js_content"]',
    '//*[contains(@class,"rich_media_content")]',
    "//article",
    "//body",
)

VOID_TAGS = {"img", "br", "hr", "input", "meta", "link", "source", "col", "area", "base", "wbr"}


def load(html_text: str):
    """宽松解析（公众号 HTML 有未闭合标签，lxml 的 recover 能扛）"""
    parser = lhtml.HTMLParser(recover=True, encoding="utf-8", huge_tree=True)
    if isinstance(html_text, bytes):
        html_text = html_text.decode("utf-8", "ignore")
    return lhtml.document_fromstring(html_text, parser=parser)


def find_content(root):
    for expr in CONTENT_SELECTORS:
        try:
            hits = root.xpath(expr)
        except Exception:
            hits = []
        for h in hits:
            if h is not None and len(h) > 0:
                return h
    return root


def own_style(el) -> dict:
    return parse_style(el.get("style") or "")


def merged_style(*dicts) -> dict:
    out = {}
    for d in dicts:
        if d:
            out.update(d)
    return out


def text_of(el) -> str:
    txt = "".join(el.itertext())
    txt = txt.replace("\u00a0", " ").replace("\u200b", "")
    txt = re.sub(r"[ \t\r\f\v]+", " ", txt)
    txt = re.sub(r"\n\s*\n+", "\n", txt)
    return txt.strip()


def images_of(el):
    out = []
    for img in el.iter("img"):
        src = img.get("data-src") or img.get("src") or ""
        if not src or src.startswith("data:image/svg"):
            continue
        out.append({
            "src": src,
            "width": img.get("data-w") or img.get("width"),
            "height": img.get("data-h") or img.get("height"),
            "style": own_style(img),
        })
    return out


def collapse(el, style_chain=None):
    """剥掉"什么都没说"的包裹层（对应微信规范 2.1：单子节点 + 无新样式 → 折叠）

    返回 (真正的块元素, 累积样式)。累积样式 = 外层样式 → 内层样式（近似 CSS 继承）。
    """
    chain = dict(style_chain or {})
    cur = el
    guard = 0
    while guard < 12:
        guard += 1
        st = own_style(cur)
        kids = [c for c in cur if isinstance(c.tag, str)]
        txt = (cur.text or "").strip()
        if len(kids) == 1 and not txt and style_noise_only(st):
            chain = merged_style(chain, st)
            cur = kids[0]
            continue
        break
    return cur, merged_style(chain, own_style(cur))


# 这些标签本身就是"一个块"，不再往下拆（p 里的 span 是行内强调，不是块）
LEAF_TAGS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote",
             "pre", "table", "figure", "figcaption", "img", "hr", "ul", "ol"}
SKIP_TAGS = {"script", "style", "svg", "noscript"}
# 行内标签：一个元素如果子节点全是这些，它自己就是一个"文字块"，不能再拆
INLINE_TAGS = {"span", "strong", "em", "b", "i", "a", "font", "u", "sub", "sup",
               "br", "code", "small", "mark", "label"}


def is_semantic_unit(el, st) -> bool:
    """这个元素自己是不是一个"语义单元"（卡片/引用框/表格…），是就不再往里拆

    ⚠️ 浅色卡片（#ecf9ff / #fffdf5 这类）必须也算——真实推文里 8 成卡片是浅色底。
    早期版本要求"底色不浅"，结果卡片在重编译时被拆成好几段，往返一致性直接掉到 0.6。
    """
    tag = (el.tag or "").lower()
    if tag in ("figure", "blockquote", "table", "pre"):
        return True

    bg = st.get("background-color")
    has_bg = bool(bg) and bg not in ("#ffffff", "#fff", "transparent")
    radius = max([v for k, v in st.items() if k.startswith("border-radius") and isinstance(v, (int, float))] or [0])
    pad = max([v for k, v in st.items() if k.startswith("padding") and isinstance(v, (int, float))] or [0])
    borders = [v for k, v in st.items() if k.startswith("border") and k.endswith("-width") and isinstance(v, (int, float))]

    if has_bg and (pad > 0 or radius >= 4):
        return True
    if radius >= 6 and pad > 0:
        return True
    if borders and min(borders) >= 1 and len(borders) >= 2:
        return True
    return False


def extract_blocks(el, inherited=None, depth=0, out=None):
    """把一棵子树拆成块序列。

    规则（实测自 6 篇真实推文）：
      · 叶子标签（p/h1..h6/li/blockquote/img…）直接成块
      · 空包裹层（单子节点）一路下钻
      · 语义单元（有底色/圆角+内边距/整圈边框/卡片标签）整块保留，不往里拆
      · 其余是"流容器"，按子节点继续拆
    """
    if out is None:
        out = []
    if depth > 24:
        return out

    st = merged_style(inherited, own_style(el))
    tag = (el.tag or "").lower()
    kids = [c for c in el if isinstance(c.tag, str) and c.tag not in SKIP_TAGS]

    if tag in LEAF_TAGS or not kids:
        out.append({"el": el, "style": st, "depth": depth})
        return out

    # 子节点全是行内标签（span/strong/a…）→ 这就是一个文字块，拆下去只会把句子切碎
    if all((k.tag or "").lower() in INLINE_TAGS for k in kids):
        out.append({"el": el, "style": st, "depth": depth})
        return out

    if depth > 0 and is_semantic_unit(el, st):
        out.append({"el": el, "style": st, "depth": depth})
        return out

    if len(kids) == 1:
        return extract_blocks(kids[0], st, depth + 1, out)

    for k in kids:
        extract_blocks(k, st, depth + 1, out)
    return out


def block_children(el):
    """取块序列：容器的直接子元素；纯文本子节点（无标签）也当块（合成 p）"""
    out = []
    for child in el:
        if not isinstance(child.tag, str):
            continue
        if child.tag in SKIP_TAGS:
            continue
        out.append(child)
    return out


def is_image_block(el) -> bool:
    text = text_of(el)
    imgs = images_of(el)
    if not imgs:
        return False
    # 全是图（文字极少）：
    return len(text) <= 4


def style_signature(style: dict) -> str:
    keys = sorted(k for k in style if k not in ("box-shadow",))
    return "|".join(f"{k}={style[k]}" for k in keys)
