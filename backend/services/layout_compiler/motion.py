# -*- coding: utf-8 -*-
"""版式编译器 · 动效层（motion）

微信推文的动效有三种写法：
  1. 内联 `animation: xxx 1s infinite` + `<head>` 里 `@keyframes xxx{...}`
  2. 内联 `transition`（淡入/位移），靠 JS 改 class 触发
  3. GIF / SVG 动画

第 3 种是素材，天然保留。第 1、2 种的问题在于：**@keyframes 写在 `<style>` 里，
而我们的编译只保留 `#js_content` 子树，`<style>` 在 SKIP_TAGS 被跳过** →
动画属性还在，关键帧没了 → 动效静默失效（元素停在第一帧，或者干脆不动）。

这一层只做两件事：
  · 采集：把文档里所有 @keyframes 按名字抓出来（带 -webkit- 前缀的也要）
  · 回填：渲染时把用到的 @keyframes 以 `<style>` 前置输出

边界（诚实标注）：
  · 只处理 @keyframes；`transition` 需要触发源（JS/class），静态页不会跑
  · 微信编辑器保存时会剥 `<style>`，所以这只在**预览/导出 HTML** 里有效；
    真发到公众号要靠"转成 GIF 或逐帧图片"，那是另一条链路
"""

from __future__ import annotations

import re

OPEN_KF = re.compile(r"@(?:-webkit-)?keyframes\s+([\w-]+)\s*\{", re.I)
ANIM_NAME = re.compile(r"animation(?:-name)?\s*:\s*([^;\"']+)", re.I)


def _match_brace(css: str, open_idx: int) -> int:
    """从 '{' 的位置开始，返回配对 '}' 的下标（css 里可能有嵌套 @media）"""
    depth = 0
    for i in range(open_idx, len(css)):
        if css[i] == "{":
            depth += 1
        elif css[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def collect(html_text: str) -> dict:
    """抓出文档里所有 @keyframes（同名只留一份，优先未加前缀的）"""
    css = "".join(re.findall(r"<style[^>]*>(.*?)</style>", html_text, re.S | re.I))
    out: dict[str, str] = {}
    for m in OPEN_KF.finditer(css):
        name = m.group(1)
        # 注意从 m.start() 开始截：从 '{' 开始会把 "@keyframes 名字" 一起丢掉，
        # 输出就变成一段裸的 {from{...}to{...}}（浏览器当无效规则丢弃）——踩过。
        start = m.end() - 1
        end = _match_brace(css, start)
        if end < 0:
            continue
        body = css[m.start():end + 1]
        # 同名时保留不带前缀的那份
        if name not in out or not m.group(0).lower().startswith("@-webkit"):
            out[name] = body
    return {"keyframes": out, "count": len(out), "css_len": len(css)}


def used_names(tree_html: str, known: dict) -> list:
    """哪些 @keyframes 真的被 inline animation 引用了"""
    names = set()
    for m in ANIM_NAME.finditer(tree_html):
        for tok in re.split(r"[\s,]+", m.group(1)):
            tok = tok.strip()
            if tok in known:
                names.add(tok)
    return sorted(names)


def to_style_tag(motion: dict) -> str:
    """把 @keyframes 拼成 <style>，渲染时前置（预览/导出用）

    每条同时补一份 -webkit- 前缀：微信内置浏览器（X5/WKWebView）对
    无前缀 keyframes 的支持不一致，补一份成本极低。
    """
    kf = (motion or {}).get("keyframes") or {}
    if not kf:
        return ""
    parts = []
    for name, body in kf.items():
        parts.append(body)
        low = body.lstrip().lower()
        brace = body.find("{")
        if not low.startswith("@-webkit") and brace > 0:
            parts.append("@-webkit-keyframes " + name + " " + body[brace:])
    return "<style>\n" + "\n".join(parts) + "\n</style>\n"


def summary(motion: dict) -> dict:
    motion = motion or {}
    kf = motion.get("keyframes") or {}
    return {"keyframes": sorted(kf), "count": len(kf)}
