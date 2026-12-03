# -*- coding: utf-8 -*-
"""版式编译器 · 渲染层

skeleton(+tokens 覆盖) ──▶ article html

渲染时做两件事：
  1. 把 `{{scope.name}}` 占位替换成当前 token 值（颜色 → hex，字号 → Npx）
  2. 拼回块序列（每块一个标签 + 内联样式），图片按槽位原样输出

因为微信编辑器**不认 CSS 变量**，所以这里必须是"展开成内联值"，
而不是输出 `var(--accent)`。
"""

from __future__ import annotations

import re

from .dom import VOID_TAGS
from . import motion as motion_mod
from .tree import render_node, resolve as value_of

PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)\.([a-z_]+)\s*\}\}")
LENGTH_KEYS = ("font-size",)


def resolve(text: str, tokens: dict) -> str:
    """兼容旧调用：等同于 tree.resolve"""
    return value_of(text, tokens)


def render(skeleton: dict, tokens_override: dict | None = None) -> str:
    tokens = skeleton.get("tokens") or {}
    if tokens_override:
        merged = {k: dict(v) for k, v in tokens.items() if isinstance(v, dict)}
        for scope, group in tokens_override.items():
            merged.setdefault(scope, {}).update(group)
        tokens = merged

    # v2：整棵树渲染 —— 结构、属性、父子关系全部原样，只把 {{token}} 换回值。
    # 这是"排版不会变"的唯一保证：渲染前后 DOM 形状完全一致。
    tree = skeleton.get("tree")
    if tree:
        style = motion_mod.to_style_tag(skeleton.get("motion") or {})
        return style + render_node(tree, tokens)

    # v1 兼容路径（扁平块）：旧骨架文件还能渲染，但版式不保真，仅作兜底
    parts = []
    for b in skeleton.get("blocks", []):
        tag = b.get("tag") or "section"
        style = value_of(b.get("style_css") or "", tokens)
        inner = value_of(b.get("inner") or "", tokens)
        if tag in VOID_TAGS:
            parts.append(value_of(b.get("void_html") or "", tokens) or inner)
        elif style:
            parts.append(f'<{tag} style="{style}">{inner}</{tag}>')
        else:
            parts.append(f"<{tag}>{inner}</{tag}>")
    return "\n".join(parts)


def to_article_html(skeleton: dict, tokens_override: dict | None = None) -> str:
    """包成一篇完整文章（给预览/导入用）

    v2 的 tree 根节点本身就是 #js_content，直接返回；旧骨架才包一层。
    """
    body = render(skeleton, tokens_override)
    if skeleton.get("tree"):
        return body
    return (
        '<div id="js_content" class="rich_media_content" style="text-align: justify;">\n'
        f"{body}\n</div>"
    )


def diff_tokens(a: dict, b: dict):
    """列出两套 token 的差异（换色预览用）"""
    out = []
    for scope in sorted(set(a) | set(b)):
        ga, gb = a.get(scope) or {}, b.get(scope) or {}
        for name in sorted(set(ga) | set(gb)):
            if ga.get(name) != gb.get(name):
                out.append((f"{scope}.{name}", ga.get(name), gb.get(name)))
    return out
