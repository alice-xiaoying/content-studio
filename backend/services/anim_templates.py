# -*- coding: utf-8 -*-
"""装饰动画模板（第 55 批 C3）

为什么不让 LLM 直接写 SMIL：白名单太窄（无 id、无跨元素触发、无 CSS、坐标要手算），
模型生成的 SMIL 十有八九会被微信洗掉，而且不可复现。
这里用**确定性模板 + 参数采样**：主题色/标题来自真实产物，结构固定可验收。

三个模板（都只用微信认的 SMIL 原语：animate / animateTransform，无 id/无 class/无 style 标签）：
  banner     开头横幅：标题淡入 + 上浮（时间触发，进页面自动播）
  divider    段落分隔：细线呼吸（循环，repeatCount=999）
  signature  结尾落款：点击展开（begin="click"，同元素自触发 —— 微信删 id，不能跨元素）
"""
import html as _html
import re

_WS = re.compile(r"\s+")


def _esc(s, limit=28):
    t = _WS.sub(" ", str(s or "")).strip()
    if len(t) > limit:
        t = t[:limit - 1] + "…"
    return _html.escape(t, quote=False)


def _colors(theme):
    c = (theme or {}).get("colors") or {}
    return {
        "accent": c.get("accent") or c.get("primary") or "#c0392b",
        "primary": c.get("primary") or c.get("accent") or "#c0392b",
        "bg": c.get("bg") or "#fffdf8",
        "text": c.get("text") or "#3f3f3f",
        "secondary": c.get("secondary") or "#e8d9c5",
    }


def banner(title, subtitle, theme):
    col = _colors(theme)
    t = _esc(title, 24) or "本 期 导 读"
    sub = _esc(subtitle, 30)
    return (
        '<section style="margin:0 0 18px;text-align:center;line-height:0;">'
        '<svg width="100%" viewBox="0 0 600 124" xmlns="http://www.w3.org/2000/svg">'
        f'<rect x="0" y="0" width="600" height="124" rx="14" fill="{col["primary"]}"/>'
        f'<rect x="6" y="6" width="588" height="112" rx="10" fill="none" stroke="{col["secondary"]}" stroke-width="1" opacity="0.45"/>'
        '<g opacity="0">'
        '<animate attributeName="opacity" from="0" to="1" dur="0.7s" begin="0.15s" fill="freeze"/>'
        '<animateTransform attributeName="transform" type="translate" from="0 16" to="0 0" '
        'dur="0.7s" begin="0.15s" fill="freeze"/>'
        f'<text x="300" y="60" text-anchor="middle" font-size="30" font-weight="bold" fill="#ffffff">{t}</text>'
        + (f'<text x="300" y="88" text-anchor="middle" font-size="15" fill="#ffffff" opacity="0.86">{sub}</text>'
           if sub else '')
        + '</g></svg></section>'
    )


def divider(theme):
    col = _colors(theme)
    return (
        '<section style="margin:20px 0;text-align:center;line-height:0;">'
        '<svg width="62%" viewBox="0 0 300 26" xmlns="http://www.w3.org/2000/svg">'
        f'<rect x="86" y="11" width="128" height="3" rx="1.5" fill="{col["accent"]}">'
        '<animate attributeName="opacity" values="0.25;1;0.25" dur="2.6s" repeatCount="999"/></rect>'
        f'<rect x="66" y="9" width="7" height="7" transform="rotate(45 69.5 12.5)" fill="{col["accent"]}" opacity="0.55">'
        '<animate attributeName="opacity" values="0.2;0.75;0.2" dur="2.6s" begin="0.6s" repeatCount="999"/></rect>'
        f'<rect x="227" y="9" width="7" height="7" transform="rotate(45 230.5 12.5)" fill="{col["accent"]}" opacity="0.55">'
        '<animate attributeName="opacity" values="0.2;0.75;0.2" dur="2.6s" begin="1.1s" repeatCount="999"/></rect>'
        '</svg></section>'
    )


def signature(sign_text, theme):
    col = _colors(theme)
    s = _esc(sign_text, 26) or "点 击 展 开"
    return (
        '<section style="margin:22px 0 8px;text-align:center;line-height:0;">'
        '<svg width="100%" viewBox="0 0 600 96" xmlns="http://www.w3.org/2000/svg">'
        f'<text x="300" y="42" text-anchor="middle" font-size="14" fill="{col["accent"]}" opacity="0.8">'
        f'— {s} —</text>'
        '<g opacity="0">'
        '<animate attributeName="opacity" from="0" to="1" dur="0.55s" begin="click" fill="freeze"/>'
        '<animateTransform attributeName="transform" type="translate" from="0 8" to="0 0" '
        'dur="0.55s" begin="click" fill="freeze"/>'
        f'<text x="300" y="74" text-anchor="middle" font-size="13" fill="{col["text"]}" opacity="0.7">'
        '（轻触这一行，查看完整落款）</text>'
        '</g></svg></section>'
    )


TEMPLATES = {"banner": banner, "divider": divider, "signature": signature}


def build(kind, theme, title="", subtitle="", sign_text=""):
    fn = TEMPLATES.get(kind)
    if not fn:
        return ""
    if kind == "banner":
        return banner(title, subtitle, theme)
    if kind == "divider":
        return divider(theme)
    return signature(sign_text, theme)


def inject(html, theme, title="", subtitle="", sign_text="",
           kinds=("banner", "divider", "signature")):
    """把动画块插进文章：横幅在开头、分隔在中段、落款在结尾之前

    返回 (new_html, inserted[])；插入位置按 `</section>` 计数估算，
    section 嵌套时也只影响"插在哪一段之间"，不会破坏已有结构。
    """
    out = str(html or "")
    if not out:
        return out, []
    inserted = []
    closes = [m.end() for m in re.finditer(r"</section\s*>", out, re.I)]
    if not closes:
        return out, []

    if "banner" in kinds:
        blk = build("banner", theme, title, subtitle)
        # 插在**第一个 <section 之前**（顶层 section 是平铺的，插前面不会破坏结构；
        # 早先写成"第一个 </section> 之后"，横幅会掉到第一段正文下面）
        m = re.search(r"<section\b", out, re.I)
        pos = m.start() if m else 0
        out = out[:pos] + blk + "\n" + out[pos:]
        inserted.append("banner")
        closes = [m.end() for m in re.finditer(r"</section\s*>", out, re.I)]

    if "divider" in kinds and len(closes) >= 4:
        pos = closes[max(1, int(len(closes) * 0.55))]
        out = out[:pos] + "\n" + build("divider", theme) + out[pos:]
        inserted.append("divider")
        closes = [m.end() for m in re.finditer(r"</section\s*>", out, re.I)]

    if "signature" in kinds and closes:
        pos = closes[-1]
        out = out[:pos] + "\n" + build("signature", theme, sign_text=(sign_text or title)) + out[pos:]
        inserted.append("signature")

    return out, inserted
