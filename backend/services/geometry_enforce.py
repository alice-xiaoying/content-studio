# -*- coding: utf-8 -*-
"""
几何验收器（Geometry Enforcer）
================================
提示词只是"建议"，模型经常偷懒。这里做确定性兜底：
缺哪个手法就自动补，让"设计感"成为产线硬约束，而不是靠模型心情。

注意：AI 生成的 CSS 里常带空格（`font-size: 20px`），所有正则都必须容忍空白。
"""
from __future__ import annotations
import re

from . import color_util as _cu

SP = r"\s*"          # 可选空白


def audit(html: str) -> dict:
    h = html
    return {
        "skew":        len(re.findall(r"skewX\(|clip-path", h)),
        "offset":      len(re.findall(r"box-shadow" + SP + ":" + SP + r"-?\d+px" + SP + r"-?\d+px", h)),
        "bleed":       len(re.findall(r"margin" + SP + ":" + SP + r"[^;\"]*-22px", h)) +
                       len(re.findall(r"margin-(?:left|right)" + SP + ":" + SP + r"-22px", h)),
        "watermark":   len(re.findall(r"font-size" + SP + ":" + SP +
                                      r"(?:5[0-9]|6[0-9]|7[0-9]|8[0-9]|9[0-9]|1[0-9]{2})px", h)),
        "ghost":       len(re.findall(r"font-style" + SP + ":" + SP + r"italic", h)),
        "quote_bar":   len(re.findall(r"border-left" + SP + ":" + SP + r"[23]px solid", h)),
        "asym_radius": len(re.findall(r"border-radius" + SP + ":" + SP +
                                      r"\d+px" + SP + r"\d+px" + SP + r"\d+px" + SP + r"\d+px", h)),
        "flex_cols":   len(re.findall(r"display" + SP + ":" + SP + r"flex", h)),
    }


NEEDS = {
    "skew":      "斜切色带",
    "offset":    "双层错位垫底",
    "watermark": "出血水印",
    "quote_bar": "竖线引文",
}


def missing(html: str):
    a = audit(html)
    lack = [k for k in NEEDS if a.get(k, 0) == 0]
    kinds = sum(1 for v in a.values() if v > 0)
    return lack, kinds, a


# ─────────────────────────────────────────────
# 补：斜切色带（包住第一个"大字号短文本"标题）
# ─────────────────────────────────────────────

HEAD_PAT = re.compile(
    r'(?P<sec><section style="(?P<secstyle>[^"]{0,600})">' + SP +
    r'(?:<(?:p|section|div)[^>]{0,300}>[^<]{0,80}</(?:p|section|div)>' + SP + r'){0,3}'
    r'<(?P<tag>p|h[1-4]) style="(?P<hstyle>[^"]{0,400}?font-size' + SP + ':' + SP +
    r'(?:1[89]|2[0-9]|3[0-9])px[^"]{0,300})">' + SP +
    r'(?:<span[^>]{0,100}>)?(?P<title>[^<]{1,24}?)(?:</span>)?</(?P=tag)>)',
    re.S,
)


def _looks_like_heading(sec_style: str, txt: str) -> bool:
    """只有"短、无句读、不是数据、不是引文"的才算章节标题。

    实测误判案例（都靠下面这些规则挡掉）：
      "38%" / "3.1%"          → 数据标签
      "反直觉的结论：长文读得更完……" → 正文句子（含冒号 + 过长）
      "「修车是古典的，骑车是浪漫的。」" → 引文
      "01"                     → kicker 小序
    """
    t = txt.strip()
    if not (2 <= len(t) <= 16):        # 章节标题基本在 16 字内
        return False
    # 纯数字/纯编号
    if re.fullmatch(r"[0-9０-９]{1,3}[.、]?", t):
        return False
    # 数据标签（38% / +7pp / ¥1,200 / 1.2亿）
    if re.fullmatch(r"[+\-±]?[¥$￥]?[\d,.\s]+(?:%|‰|pp|亿|万|千|k|K|M|B)?", t):
        return False
    # 拉丁字母占比过高 → 是英文 kicker，不是中文标题
    if len(re.findall(r"[A-Za-z]", t)) > len(t) * 0.6:
        return False
    # 含冒号/分号/破折号 → 是"标签 + 正文"的句子
    if re.search(r"[：:；;—–]", t):
        return False
    # 含句末标点
    if re.search(r"[。！？!?]", t):
        return False
    # 结尾是逗号/顿号/引号 → 明显被截断的句子
    if t[-1] in "。，、；：！？.,;:!?\"'」』":
        return False
    # 剥掉中文序号后再判一次（"三、你能得到什么" → "你能得到什么"）
    core = re.sub(r"^[一二三四五六七八九十]+[、.]", "", t)
    core = re.sub(r"^[（(][一二三四五六七八九十\d]+[）)]", "", core)
    if not core or len(core) > 14:
        return False
    if re.search(r"[。，；！？：]", core):
        return False
    # 已知的正文/引文容器特征
    if any(k in sec_style for k in ("border-left", "italic")):
        return False
    return True


def _wrap_headings(html: str, accent: str, fg: str = "#FFFFFF", limit: int = 3):
    """把所有**真正的章节标题**改造成斜切色带（最多 limit 个，避免满篇色带）。

    只改前几个，是因为后面可能出现"小节标题"，全做成色带会喧宾夺主。
    """
    n = 0
    out, pos = [], 0
    for m in HEAD_PAT.finditer(html):
        if n >= limit:
            break
        sec_style, title = m.group("secstyle"), m.group("title")
        if not _looks_like_heading(sec_style, title):
            continue
        # 关键：白字压在浅色主色上会看不清（实测 06 的青色 #0EA5E9 上白字仅 2.77:1）
        # 这里按背景自动选前景色，保证 >= 4.5:1
        fg_fixed = _cu.ensure_readable(accent, 4.5)
        clip = "polygon(0 14px,100% 0,100% calc(100% - 14px),0 100%)"
        band = (
            f'<section style="margin:0 -22px 30px 0;">'
            f'<section style="background:{accent};clip-path:{clip};'
            f'-webkit-clip-path:{clip};padding:26px 40px 26px 34px;">'
            f'<p style="font-size:19px;font-weight:500;color:{fg_fixed};'
            f'letter-spacing:2px;margin:0;line-height:1.45;">{title.strip()}</p>'
            f'</section></section>'
        )
        out.append(html[pos:m.start("sec")])
        out.append(band)
        pos = m.end()
        n += 1
    out.append(html[pos:])
    return "".join(out), n


# ─────────────────────────────────────────────
# 补：双层错位垫底（改造裸 img）
# ─────────────────────────────────────────────

def _upgrade_plain_image(html: str, accent: str, accent2: str, limit: int = 2):
    n = 0
    out, pos = [], 0
    for m in re.finditer(r'<img[^>]*src="([^"]+)"[^>]*>', html):
        if n >= limit:
            break
        seg = html[max(0, m.start() - 240):m.start()]
        if "box-shadow" in seg:
            continue
        src = m.group(1)
        rep = (
            f'<section style="padding:12px;">'
            f'<section style="box-shadow:10px -10px 0 0 {accent2},'
            f'-10px 10px 0 0 {accent};background:#FFFFFF;">'
            f'<img src="{src}" style="width:100%;height:auto;display:block;"/>'
            f'</section></section>'
        )
        out.append(html[pos:m.start()])
        out.append(rep)
        pos = m.end()
        n += 1
    out.append(html[pos:])
    return "".join(out), n


# ─────────────────────────────────────────────
# 补：出血水印
# ─────────────────────────────────────────────

def _append_watermark(html: str, word: str, accent: str, alpha: float = 0.16):
    """追加出血水印。

    水印是装饰元素（不是需要阅读的正文），所以不追求对比度达标；
    但它必须是**低透明度**，否则会盖过正文抢视线。0.16 是实测的合适值。
    """
    if not word:
        return html, False
    wm = (
        f'<section style="margin:0 -22px;overflow:hidden;height:80px;'
        f'display:flex;align-items:center;" aria-hidden="true">'
        f'<section style="font-size:64px;font-style:italic;font-weight:900;'
        f'color:{accent};opacity:{alpha};white-space:nowrap;'
        f'line-height:1;letter-spacing:2px;">{word}</section></section>'
    )
    return html + wm, True


# ─────────────────────────────────────────────
# 修：幽灵字必须半透明
# ─────────────────────────────────────────────

GHOST_PAT = re.compile(
    r'<section style="(?P<st>[^"]{0,400}?font-size' + SP + ':' + SP +
    r'(?:3[2-9]|[4-9][0-9]|1[0-9]{2})px[^"]{0,400}?)">(?P<txt>[A-Za-z][^<]{0,30})</section>',
)


def _normalize_ghost(html: str, alpha: float = 0.18):
    """把"幽灵字"改成真正的幽灵：半透明。

    实测（01 那篇）：模型学会了放一行超大的 `Q3 REPORT`（40px italic 900），
    但用了实色 `#5382EF` —— 那不是水印，是真字，会跟下面的标题抢视线、
    视觉上像"字叠字"的脏污。参考图的幽灵字是 30% 左右透明度的淡色。
    这里检测"超大斜体西文"并补 opacity，不动字号与位置。
    """
    n = 0

    def repl(m):
        nonlocal n
        st = m.group("st")
        if "opacity" in st or "rgba(" in st:
            return m.group(0)
        # 只处理斜体/大字重的大号西文
        if "italic" not in st and "900" not in st and "800" not in st:
            return m.group(0)
        new_st = st.rstrip(";") + f";opacity:{alpha};"
        n += 1
        return f'<section style="{new_st}">{m.group("txt")}</section>'

    out = GHOST_PAT.sub(repl, html, count=3)
    return out, n


# ─────────────────────────────────────────────
# 主入口
# ─────────────────────────────────────────────

def enforce(html: str, *, accent: str = "#018B71", accent2: str = "#EDD5AF",
            watermark_word: str = "", min_kinds: int = 4, fg: str = "#FFFFFF"):
    lack, kinds, before = missing(html)
    rep = {"before": before, "kinds_before": kinds, "actions": []}

    if "skew" in lack:
        html, n = _wrap_headings(html, accent, fg)
        if n:
            rep["actions"].append(f"把 {n} 个章节标题改造成斜切色带")

    if "offset" in lack:
        html, n = _upgrade_plain_image(html, accent, accent2)
        if n:
            rep["actions"].append(f"给 {n} 张图片加双层错位垫底")

    if "watermark" in lack and watermark_word:
        html, ok = _append_watermark(html, watermark_word, accent)
        if ok:
            rep["actions"].append("追加出血水印")

    # 幽灵字规范化（无论缺不缺都跑：模型爱用实色大字，视觉上会"字叠字"）
    html, n_ghost = _normalize_ghost(html)
    if n_ghost:
        rep["actions"].append(f"把 {n_ghost} 处超大斜体字改成半透明幽灵字")

    after = audit(html)
    rep["after"] = after
    rep["kinds_after"] = sum(1 for v in after.values() if v > 0)
    rep["pass"] = rep["kinds_after"] >= min_kinds
    return html, rep