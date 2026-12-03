# -*- coding: utf-8 -*-
"""
HTML 导入（把外部 HTML 变成编辑器能用的正文）
==============================================

场景（第 62 批）：
  用户从秀米做好组件 → 同步到公众号后台 → 从后台扒出 HTML → 想导入本编辑器。

难点（实测这个 58 万字符的文件）：
  1. **385 层嵌套的 section**：秀米用大量无意义包裹层实现布局
  2. 有 `<svg><foreignObject>` 结构（秀米用它做形状遮罩），微信里能显示但编辑器不一定认
  3. `transform: rotateY(180deg)` / `perspective()` 这类 3D 变换
  4. 没用的空 section、重复的 `box-sizing`
  5. 图片是 mmbiz 外链（可保留，但要知道它们是外链）

处理策略（保守，宁可少改）：
  - 只做**安全的**清理：去空壳、去 3D transform、去重复属性、归一化 px
  - **不重排结构、不改样式、不动图片 URL**
  - 输出仍是一串平铺 section（编辑器就是这么存的）
"""
from __future__ import annotations

import re

# 危险/无意义的样式片段
DROP_STYLE_PROPS = [
    "box-sizing", "text-autospace", "transform-style", "perspective",
    "-webkit-transform", "-moz-transform", "-o-transform", "-ms-transform",
    "will-change", "backface-visibility", "touch-action", "user-select",
    "-webkit-tap-highlight-color", "pointer-events", "overflow-anchor",
    "text-size-adjust", "-webkit-text-size-adjust",
]

# 完全无内容的容器（清掉后不影响显示）
EMPTY_SECTION = re.compile(
    r"<section\b[^>]*>(?:\s|&nbsp;|<br\s*/?>)*</section>", re.I)


def _clean_style(style: str) -> str:
    """删掉无用属性，保留视觉相关。"""
    if not style:
        return ""
    parts = []
    for decl in style.split(";"):
        d = decl.strip()
        if not d:
            continue
        name = d.split(":", 1)[0].strip().lower()
        if name in DROP_STYLE_PROPS:
            continue
        # 去掉 3D 变换（秀米用它做镜像/透视，导入后要么反要么错位）
        low = d.lower()
        if any(k in low for k in ("rotatey", "rotatex", "perspective",
                                  "translate3d", "scale3d")):
            continue
        parts.append(d)
    out = ";".join(parts)
    return out + ";" if out else ""


def _norm_style_attr(m):
    st = m.group(1)
    return 'style="' + _clean_style(st) + '"'


def strip_wrappers(html: str) -> str:
    """
    剥掉外层的 html/body/div 包裹，只留 section 序列。
    编辑器存的是平铺 section，不能有 div 包所有内容。
    """
    s = html
    # 去掉 doctype / html / head / body 标签本身（保留内部）
    for tag in ("html", "head", "body"):
        s = re.sub(rf"</?{tag}\b[^>]*>", "", s, flags=re.I)
    s = re.sub(r"<!DOCTYPE[^>]*>", "", s, flags=re.I)
    s = re.sub(r"<meta\b[^>]*>", "", s, flags=re.I)
    # 顶层 div 包所有内容 → 拆掉
    m = re.fullmatch(r"\s*<div\b[^>]*>(.*)</div>\s*", s, re.S | re.I)
    if m and "<section" in m.group(1):
        s = m.group(1)
    return s.strip()


def unwrap_svg_foreignobject(html: str) -> str:
    """
    把 `<svg><foreignObject>内容</foreignObject></svg>` 拆成裸内容。

    秀米用 svg+foreignObject 做等比缩放容器，微信能显示，
    但编辑器解析时会当成一个不可编辑的整块。拆开后内容才能被编辑。
    """
    pat = re.compile(
        r"<svg\b[^>]*>\s*<foreignobject\b[^>]*>(.*?)</foreignobject>\s*</svg>",
        re.S | re.I)
    prev = None
    while prev != html:
        prev = html
        html = pat.sub(lambda m: m.group(1), html)
    # 剩下的纯图形 svg（无 foreignObject）保留 —— 那是真正的矢量装饰
    return html


def drop_placeholder_svg(html: str) -> tuple[str, int]:
    """
    删掉秀米的"零尺寸占位 svg"。

    实测：这个文件里 165 个 svg 全是
      <svg viewBox="0 0 1 1" style="...width:0..."></svg>
    它们是布局用的空壳（秀米拿它占位），删掉完全不影响显示。
    真正的矢量装饰（viewBox 有实际尺寸）要保留。
    """
    n = 0

    def repl(m):
        nonlocal n
        tag = m.group(0)
        # width:0 或 1x1 视口 → 占位符
        if re.search(r"width\s*:\s*0", tag) or 'viewbox="0 0 1 1"' in tag.lower():
            n += 1
            return ""
        return tag

    out = re.sub(r"<svg\b[^>]*>\s*</svg>", repl, html, flags=re.I | re.S)
    return out, n


def svg_bg_to_div(html: str) -> tuple[str, int]:
    """
    把"用 svg 只为承载背景图"的容器换成 section。

    实测：秀米会把背景图画在
      <svg style="width:100%;background-image:url(...)">...</svg>
    里（svg 天生支持 background-image）。但微信/编辑器对 svg 支持不稳定，
    而同样一段样式放在 section 上完全等效。

    只在 svg **没有 viewBox 或 viewBox 为空**（说明它不是矢量图形）时替换，
    真正的矢量图（有 viewBox）保持不动。
    """
    n = 0

    def repl(m):
        nonlocal n
        whole = m.group(0)
        open_tag = m.group(1)
        inner = m.group(2)
        if re.search(r'viewbox\s*=\s*"[^"]*\d', open_tag, re.I):
            return whole          # 真矢量图，别动
        # 把 <svg 换成 <section，</svg> 换成 </section>
        new_open = re.sub(r"^<svg\b", "<section", open_tag, flags=re.I)
        n += 1
        return new_open + inner + "</section>"

    out = re.sub(r"(<svg\b[^>]*>)(.*?)</svg>", repl, html, flags=re.I | re.S)
    return out, n


def clean(html: str) -> tuple[str, dict]:
    """主入口：返回 (清理后的 HTML, 报告)。"""
    if not html or not html.strip():
        return "", {"error": "内容为空"}

    orig_len = len(html)
    rep = {"orig_bytes": orig_len}

    s = strip_wrappers(html)
    s = unwrap_svg_foreignobject(s)
    s, dropped_svg = drop_placeholder_svg(s)
    s, svg2div = svg_bg_to_div(s)

    # 1) 清洗所有 style
    s = re.sub(r'style="([^"]*)"', _norm_style_attr, s)
    s = re.sub(r"style='([^']*)'", _norm_style_attr, s)

    # 2) 删空 section（可能要多轮，因为删完外层又空了）
    prev = None
    rounds = 0
    while prev != s and rounds < 6:
        prev = s
        s = EMPTY_SECTION.sub("", s)
        rounds += 1

    # 3) 去掉 width:100% 之类的"声明尺寸"冗余（微信里图片自适应）
    s = re.sub(r'style=";+"', "", s)

    # 4) 统计
    rep.update({
        "final_bytes": len(s),
        "sections": s.count("<section"),
        "imgs": s.count("<img"),
        "svgs": s.count("<svg"),
        "external_imgs": len(re.findall(
            r'<img[^>]+src="https?://[^"]*qpic\.cn', s)),
        "shrink_pct": round((1 - len(s) / max(1, orig_len)) * 100, 1),
        "dropped_placeholder_svg": dropped_svg,
        "svg_bg_to_section": svg2div,
    })

    # 5) 微信兼容体检（只报不改）
    issues = []
    if re.search(r"position\s*:\s*(absolute|fixed)", s):
        issues.append("含 position:absolute/fixed（微信会吃掉，可能错位）")
    if re.search(r"<div\b", s):
        issues.append("仍有 div 标签（建议换成 section）")
    if re.search(r"<style\b", s):
        issues.append("含 <style> 标签（微信不支持，样式需内联）")
    if re.search(r"class=", s):
        issues.append("含 class 属性（微信不认外部样式表）")
    if rep["svgs"]:
        issues.append(f"含 {rep['svgs']} 个 svg（微信部分机型不支持，建议导出图片）")
    rep["issues"] = issues

    return s, rep


def _children_of_first_section(html: str):
    """若整篇被一个 section 包着，返回它内部的直接子 section 列表。"""
    h = html.strip()
    if not h.lower().startswith("<section"):
        return None
    # 找第一个 section 的配对闭合
    depth = 0
    start = None
    for m in re.finditer(r"</?section\b[^>]*>", h, re.I):
        if not m.group(0).startswith("</"):
            if depth == 0:
                start = m
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                inner_start = start.end()
                inner = h[inner_start:m.start()]
                # 只在内层确实有多个子 section 时才拆
                if inner.count("<section") >= 2:
                    return split_into_blocks(inner, _raw=True)
                return None
    return None


def split_into_blocks(html: str, _raw: bool = False) -> list:
    """
    按**顶层 section** 切块，供"导入为多个组件"用。

    这不是"切割图片"——是把一段 HTML 按它自己的顶层容器拆开，
    每块都是完整的组件，可以单独复用。
    """
    blocks = []
    depth = 0
    start = None
    i = 0
    n = len(html)
    while i < n:
        m = re.compile(r"</?section\b[^>]*>", re.I).search(html, i)
        if not m:
            break
        tag = m.group(0)
        is_close = tag.startswith("</")
        if not is_close:
            if depth == 0:
                start = m.start()
            depth += 1
        else:
            depth -= 1
            if depth == 0 and start is not None:
                blocks.append(html[start:m.end()])
                start = None
        i = m.end()
    # 兜底：标签不配对（内容被截断）时，depth 收不到 0，blocks 会是空的。
    # 这时按"深度 1 的开标签"切，至少让用户能看到内容，而不是"0 个块"。
    if not blocks and depth > 0:
        depth2 = 0
        start2 = None
        for m in re.finditer(r"</?section\b[^>]*>", html, re.I):
            if not m.group(0).startswith("</"):
                if depth2 == 0:
                    start2 = m.start()
                depth2 += 1
            else:
                if depth2 > 0:
                    depth2 -= 1
                if depth2 == 0 and start2 is not None:
                    blocks.append(html[start2:m.end()])
                    start2 = None
        # 收尾：最后一个没闭合的块
        if start2 is not None:
            blocks.append(html[start2:])
    # 只有一个块、而且是外壳 → 尝试拆它的直接子级
    if not _raw and len(blocks) == 1:
        kids = _children_of_first_section(blocks[0])
        if kids and len(kids) > 1:
            return kids
    return blocks