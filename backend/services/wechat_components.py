# -*- coding: utf-8 -*-
"""
公众号组件库（WeChat Component Kit）
====================================

第 64 批：用户拿来一文件夹"推文模仿"截图，要求
「照它那个图中那个方式那个样子去做」——不是截图贴进去，是用代码画出同样的组件。

参考图的视觉语言（拆出来的公共语法）
------------------------------------
1. **编号徽章**：斜切小色块里放 01/No.1，永远是"实色 + 白字 + 轻微斜切"。
2. **声波竖条**：徽章两侧 3 根高度递增的竖条（7/12/17px），是这套风格的"签名"。
3. **渐变细线**：不是纯灰线，是"主色 → 透明"的渐变线，两端淡出。
4. **错位叠色**：一个浅色块 + 一个实色块错开 12~16px，产生"手工叠纸"的层次。
5. **大面积浅色块**：正文不再是白底裸字，而是淡到几乎看不见的同色底 + 大圆角。
6. **描边幽灵数字**：`-webkit-text-stroke` 的空心数字，只做背景层不抢内容。
7. **圆编号 + 色带**：小圆（26px）压在色块标签左侧，后面跟三点省略号。
8. **图片版式**：出血圆角 / 六边形裁切 / 胶片齿孔 / 白框拍立得。

工程约束（这几条决定了能不能贴进公众号）
----------------------------------------
- **只用内联 style**：微信会剥掉 <style>/class/id（见 wechat_sanitize）。
- **不用 position:absolute**：微信正文里会错位（sanitize 也会警告）。
  需要"压角"的地方一律用 inline-block + 负 margin + float 实现。
- **不用 flex gap**：老版本微信 webview 不支持 gap，一律用 margin。
- 正文宽度按 604px（640 画板 - 两侧 18px）设计，百分比 + 固定小尺寸混用。
"""

from __future__ import annotations

PAD = 18  # 画板内边距（640 画板 → 内容 604）


# ────────────────────────────────────────────────
# 0. 颜色工具
# ────────────────────────────────────────────────

def _rgb(h: str):
    h = (h or "#000000").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) == 8:      # #RRGGBBAA
        h = h[:6]
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        return 0, 0, 0


def _hex(r, g, b) -> str:
    f = lambda v: max(0, min(255, int(round(v))))
    return "#%02X%02X%02X" % (f(r), f(g), f(b))


def _mix(a: str, b: str, p: float) -> str:
    """a 混向 b，p=0 全 a，p=1 全 b。"""
    r1, g1, b1 = _rgb(a)
    r2, g2, b2 = _rgb(b)
    return _hex(r1 + (r2 - r1) * p, g1 + (g2 - g1) * p, b1 + (b2 - b1) * p)


def _is_warm(c: str) -> bool:
    """主色是不是暖调（红/橙/黄/褐）。灰度色一律算冷 —— 灰底上配粉色很怪。"""
    r, g, b = _rgb(c)
    mx, mn = max(r, g, b), min(r, g, b)
    if mx - mn < 14:          # 近乎中性色
        return False
    if mx == r:               # 红最大：红/橙/褐
        return True
    if mx == g and r > b:     # 黄绿（g 最大且蓝最少）
        return True
    return False


def tint(c: str, p: float) -> str:
    """往白里调（p 越大越淡）。"""
    return _mix(c, "#FFFFFF", p)


def shade(c: str, p: float) -> str:
    return _mix(c, "#101010", p)


def rgba(c: str, a: float) -> str:
    r, g, b = _rgb(c)
    return f"rgba({r},{g},{b},{a})"


def lum(c: str) -> float:
    r, g, b = _rgb(c)
    def f(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def fg_on(c: str) -> str:
    return "#FFFFFF" if lum(c) < 0.42 else "#161616"


class D:
    """一套由 accent 派生出来的色阶（只算一次）。"""

    def __init__(self, t: dict):
        self.c = t.get("accent", "#0B63F6")
        self.c2 = t.get("accent2") or tint(self.c, .78)
        # 渐变末端：偏青一点，参考图里蓝都带一点 cyan
        r, g, b = _rgb(self.c)
        self.deep = shade(self.c, .18)
        self.cyan = _mix(self.c, "#22D3EE", .38)
        self.pale = tint(self.c, .93)      # 正文块底
        self.pale2 = tint(self.c, .84)     # 次级底
        self.line = tint(self.c, .42)      # 结构线（要看得见）
        self.hair = tint(self.c, .62)      # 更淡的辅助线
        self.pad = t.get("pad_x", PAD)
        self.ink = t.get("ink", "#1E1E1E")
        self.muted = t.get("muted", "#8A8A8A")
        self.soft = tint(self.c, .955)
        # ★ 第 67 批：整篇底色。原文是「浅蓝底 + 白卡片」，
        #   底色一旦不是白的，正文块就必须换白卡，否则淡蓝叠淡蓝等于没有块。
        self.bg = t.get("bg") or "#FFFFFF"
        self.tinted = lum(self.bg) < 0.965
        # ★ 第 73 批（暗色皮肤）：暗底主题的 ink 是浅色（终端 = #E6EDF3），
        #   但正文/引文/提示这些卡片是白底 —— 浅字写白卡，整块看不见。
        #   所以"卡片内的文字"另给一对色：暗底主题强制深色，其余照旧。
        #   画在整篇底上的文字（章节头小字、图注、目录）仍用 d.ink / d.muted，
        #   它们在暗底上就该是浅色 —— 不要全局替换。
        self.dark = lum(self.bg) < 0.35
        self.card_ink = "#1E1E1E" if self.dark else self.ink
        self.card_muted = "#6B6B6B" if self.dark else self.muted
        # 有色底上给卡片一点白，白底上给最淡的同色（原逻辑两种都成立）
        self.card = "#FFFFFF" if self.tinted else self.pale
        self.card2 = "#FFFFFF" if self.tinted else self.pale2
        self.card_soft = tint(self.c, .97) if self.tinted else self.soft
        # 有色底上"结构线"要比底色深一档才看得见
        if self.tinted:
            self.line = _mix(self.c, "#FFFFFF", .28)
            self.hair = _mix(self.c, "#FFFFFF", .52)
        # 标题色：有色底跟主色（原文就是蓝标题配浅蓝底），白底用墨色更稳
        self.title = self.c if self.tinted else self.ink


def dd(t: dict) -> D:
    key = "_cmp_d"
    if key not in t:
        t[key] = D(t)
    return t[key]


# ────────────────────────────────────────────────
# 1. 基础零件
# ────────────────────────────────────────────────

def _wave(color: str, heights=(7, 12, 17), w: int = 3,
          gap: int = 2, shadow: bool = False) -> str:
    """
    声波竖条：3 根高度递增的圆头竖线 —— 整套风格的签名。

    ⚠️ 必须用 flex 居中，不能用 inline-block + vertical-align:middle：
    后者按基线对齐，三根条会各歪各的，看上去像三个散落的短横。
    """
    bars = []
    for h in heights:
        extra = f"box-shadow:0 0 0 .5px {rgba(color,.18)};" if shadow else ""
        bars.append(
            f'<section style="flex:0 0 {w}px;width:{w}px;height:{h}px;'
            f'background:{color};border-radius:{w}px;margin:0 {gap/2}px;{extra}"></section>'
        )
    return (f'<section style="display:flex;align-items:center;'
            f'justify-content:center;">{"".join(bars)}</section>')


def _hair(w: str = "100%", color: str = "", h: float = 1,
          fade: str = "none") -> str:
    """
    发丝线。默认**实色**：实测两端淡出在 1px 高度下会整条发虚，
    只有装饰性短线才用渐变。
    """
    if fade == "both":
        bg = f"linear-gradient(90deg,{rgba(color,.05)},{color} 18%,{color} 82%,{rgba(color,.05)})"
    elif fade == "right":
        bg = f"linear-gradient(90deg,{color} 0%,{color} 62%,{rgba(color,.06)} 100%)"
    elif fade == "left":
        bg = f"linear-gradient(90deg,{rgba(color,.06)} 0%,{color} 38%,{color} 100%)"
    else:
        bg = color
    # flex:1 是关键：这条线几乎总在 flex 行里（章节头、分隔线）。
    # 但**不能同时写 width:100%** —— 那会让两个兄弟元素互相挤压，
    # 实测右侧那半条被压没，看上去像"线断了一截"。
    wd = "" if w in ("100%", "auto") else f"width:{w};"
    return (f'<section style="height:{h}px;{wd}flex:1 1 0;min-width:0;'
            f'background:{bg};border-radius:{h}px;"></section>')


def _badge(text: str, d: D, *, skew: bool = True, fs: int = 14,
           py: int = 5, px: int = 12, grad: bool = True,
           fg: str = "") -> str:
    """斜切编号徽章（01 / No.1 / PART）。"""
    bg = (f"linear-gradient(135deg,{_mix(d.c,'#5AD1FF',.42)},{d.c} 55%,{d.deep})"
          if grad else d.c)
    sk = "transform:skewX(-10deg);" if skew else ""
    inner = "transform:skewX(10deg);" if skew else ""
    color = fg or fg_on(d.c)
    return (
        f'<section style="display:inline-block;background:{bg};{sk}'
        f'padding:{py}px {px}px;border-radius:3px;'
        f'box-shadow:0 3px 10px {rgba(d.c,.28)};">'
        f'<section style="display:inline-block;{inner}font-size:{fs}px;'
        f'font-weight:700;color:{color};line-height:1;letter-spacing:1px;'
        f'font-style:normal;">{text}</section></section>'
    )


def _ghost_no(no: str, d: D, fs: int = 46, weight: int = 800,
              italic: bool = False) -> str:
    """描边空心数字（不抢内容，只做层）。"""
    it = "font-style:italic;" if italic else ""
    return (
        f'<section style="font-size:{fs}px;font-weight:{weight};line-height:.9;'
        f'color:{tint(d.c,.86)};-webkit-text-stroke:1.5px {d.c};'
        f'letter-spacing:-1px;{it}">{no}</section>'
    )


def _pad(inner: str, *, py: int = 0, px: int = PAD, my: int = 0) -> str:
    m = f"margin:{my}px 0;" if my else ""
    return (f'<section style="padding:{py}px {px}px;{m}">{inner}</section>')


# ────────────────────────────────────────────────
# 2. 章节头（6 种，全部同一个"徽章 + 声波 + 渐变线"家族）
# ────────────────────────────────────────────────

def head_wave(t: dict, no: str, title: str, en: str = "") -> str:
    """
    居中徽章 + 两侧声波 + 渐变线（参考 slice_0 第 1/4 个）。
    最"正式"的一种，适合每个章节的主标题。
    """
    d = dd(t)
    return (
        f'<section style="padding:36px {d.pad}px 10px;">'
        f'<section style="display:flex;align-items:center;justify-content:center;">'
        f'{_hair("100%", d.line, 1.5, "right")}'
        f'<section style="padding:0 8px;">{_wave(d.line, heights=(8,13,19), w=3)}</section>'
        f'{_badge(no, d, fs=16, py=7, px=16)}'
        f'<section style="padding:0 8px;">{_wave(d.line, heights=(8,13,19), w=3)}</section>'
        f'{_hair("100%", d.line, 1.5, "left")}'
        f'</section>'
        f'<section style="text-align:center;font-size:20px;font-weight:700;'
        f'color:{d.title};letter-spacing:2px;line-height:1.5;margin-top:16px;">{title}</section>'
        + (f'<section style="text-align:center;font-size:10px;color:{d.muted};'
           f'letter-spacing:3px;margin-top:5px;text-transform:uppercase;">{en}</section>' if en else "")
        + '</section>'
    )


def head_badge(t: dict, no: str, title: str, en: str = "",
               color: str = "") -> str:
    """
    左徽章 + 声波 + 长线（参考 slice_0 第 2 个 / slice_1 "01 这是一个标题"）。
    标题在下、左对齐 —— 章节里有大段正文时用这个。
    """
    d = dd(t)
    tc = color or d.title
    return (
        f'<section style="padding:32px {d.pad}px 8px;">'
        f'<section style="display:flex;align-items:center;">'
        f'{_badge(no, d, fs=16, py=6, px=14)}'
        f'<section style="padding:0 6px 0 10px;">{_wave(d.c, heights=(9,14,19), w=3)}</section>'
        f'{_hair("100%", d.line, 1.5, "left")}'
        f'</section>'
        f'<section style="font-size:20px;font-weight:700;color:{tc};'
        f'letter-spacing:1.5px;line-height:1.5;margin-top:14px;">{title}</section>'
        + (f'<section style="font-size:10px;color:{d.muted};letter-spacing:3px;'
           f'margin-top:4px;text-transform:uppercase;">{en}</section>' if en else "")
        + '</section>'
    )


def head_ghost(t: dict, no: str, title: str, en: str = "") -> str:
    """
    描边大数字 + 两侧声波 + 线（参考 slice_0 第 4 个）。
    数字是空心的，所以"有体量但不压字"。
    """
    d = dd(t)
    return (
        f'<section style="padding:36px {d.pad}px 10px;">'
        f'<section style="display:flex;align-items:center;justify-content:center;">'
        f'{_hair("100%", d.line, 1.5, "right")}'
        f'<section style="padding:0 10px;">{_wave(d.line, heights=(9,15,21), w=3)}</section>'
        f'{_ghost_no(no, d, 42)}'
        f'<section style="padding:0 10px;">{_wave(d.line, heights=(21,15,9), w=3)}</section>'
        f'{_hair("100%", d.line, 1.5, "left")}'
        f'</section>'
        f'<section style="text-align:center;font-size:20px;font-weight:700;'
        f'color:{d.title};letter-spacing:2px;margin-top:12px;">{title}</section>'
        + (f'<section style="text-align:center;font-size:10px;color:{d.muted};'
           f'letter-spacing:3px;margin-top:4px;">{en}</section>' if en else "")
        + '</section>'
    )


def head_stack(t: dict, title: str, label: str = "", en: str = "") -> str:
    """
    双层错位色块（参考 slice_0 第 5 个 / slice_3 "论坛会议安排"）。
    浅色块在上偏右、实色块在下偏左，12px 错位 —— "手工叠纸"的层次。
    这是整套里最不像模板的一种，适合每个章节的"大标题"。
    """
    d = dd(t)
    fg = fg_on(d.c)
    cut = "polygon(0 0,100% 0,100% calc(100% - 13px),calc(100% - 13px) 100%,0 100%)"
    lab = ""
    if label:
        lab = (f'<section style="display:inline-block;font-size:10px;font-weight:700;'
               f'color:{fg};opacity:.82;letter-spacing:2px;margin-bottom:6px;'
               f'text-transform:uppercase;">{label}</section>')
    return (
        f'<section style="padding:34px {d.pad}px 12px;">'
        # 后面那块浅色：右移 34px、比实色高 16px，露出一个 L 形边
        # （只露 12px 宽时看着像"漏出来的背景"，露够 16px 才像有意叠的纸）
        f'<section style="height:28px;margin-left:34px;'
        f'background:linear-gradient(90deg,{tint(d.c,.60)},{tint(d.cyan,.52)});'
        f'border-radius:3px 3px 0 0;"></section>'
        # 前面那块实色：上移 12px 压住，右缩 34px
        f'<section style="margin:-12px 34px 0 0;background:'
        f'linear-gradient(135deg,{_mix(d.c,"#5AD1FF",.26)},{d.c} 58%,{d.deep});'
        f'clip-path:{cut};-webkit-clip-path:{cut};padding:15px 18px 17px;'
        f'box-shadow:0 6px 16px {rgba(d.c,.24)};">'
        f'{lab}'
        f'<section style="font-size:20px;font-weight:700;color:{fg};'
        f'letter-spacing:1.5px;line-height:1.5;">{title}</section>'
        + (f'<section style="font-size:10px;color:{rgba(fg,.72)};letter-spacing:2.5px;'
           f'margin-top:4px;">{en}</section>' if en else "")
        + '</section></section>'
    )


def head_tag(t: dict, no: str, title: str, tail: str = "dots") -> str:
    """
    小方标签 + 大标题 + 声波（参考 slice_0 第 3 个 "No.1 论坛会议安排"）。
    tail="dots" 时后面跟三点，="wave" 跟声波，="" 什么都不跟。
    """
    d = dd(t)
    chip = (
        f'<section style="display:inline-block;background:'
        f'linear-gradient(135deg,{d.c},{d.deep});padding:4px 8px;'
        f'border-radius:1px;font-size:10px;font-weight:700;color:{fg_on(d.c)};'
        f'letter-spacing:.5px;line-height:1.2;vertical-align:middle;'
        f'margin-right:12px;">{no}</section>'
    )
    if tail == "wave":
        end = (f'<section style="display:inline-block;vertical-align:middle;'
               f'margin-left:10px;">{_wave(d.c, heights=(6,10,14), w=2.5)}</section>')
    elif tail == "dots":
        end = (f'<section style="display:inline-block;vertical-align:middle;'
               f'margin-left:10px;line-height:0;">'
               + "".join(
                   f'<section style="display:inline-block;width:6px;height:6px;'
                   f'border-radius:50%;background:{c};margin-right:4px;"></section>'
                   for c in (tint(d.c, .35), tint("#F7C948", .2), tint("#3DD6A8", .3)))
               + '</section>')
    else:
        end = ""
    return (
        f'<section style="padding:32px {d.pad}px 8px;">'
        f'<section style="display:flex;align-items:center;">'
        f'{chip}'
        f'<section style="font-size:20px;font-weight:700;color:{d.title};'
        f'letter-spacing:1px;line-height:1.4;">{title}</section>{end}'
        f'</section>'
        f'<section style="margin-top:12px;">{_hair("100%", d.line, 1.5, "right")}</section>'
        f'</section>'
    )


def head_part(t: dict, no: str, title: str, note: str = "") -> str:
    """
    右对齐 PART 编号 + 细线（参考 slice_0 第 6 个）。
    版式很"杂志"：左侧一句斜体小注，右侧 PART 01 拉字距，
    下面一条线，线右端挂一个小雪/星。
    """
    d = dd(t)
    return (
        f'<section style="padding:36px {d.pad}px 10px;">'
        f'<section style="display:flex;align-items:baseline;justify-content:space-between;">'
        f'<section style="font-size:12px;color:{d.muted};letter-spacing:1px;'
        f'font-style:italic;">{note}</section>'
        f'<section style="font-size:12px;color:{d.ink};letter-spacing:4px;'
        f'font-weight:600;">PART {no}</section>'
        f'</section>'
        f'<section style="display:flex;align-items:center;margin-top:8px;">'
        f'{_hair("100%", d.line, 1.5, "none")}'
        f'<section style="width:6px;height:6px;background:{d.c};'
        f'margin-left:9px;"></section>'
        f'</section>'
        f'<section style="font-size:20px;font-weight:700;color:{d.title};'
        f'letter-spacing:1px;line-height:1.5;margin-top:12px;text-align:right;">{title}</section>'
        f'</section>'
    )


# ────────────────────────────────────────────────
# 3. 正文块（白底裸字 → 浅色块，这是"不散"的关键）
# ────────────────────────────────────────────────

def head_magazine(t: dict, no: str, title: str, en: str = "", *,
                  family: str = "ghost", ghost: str = "PART", right: str = "") -> str:
    """杂志式章头家族（第 74 批 B 批）—— 对标 5 张长图的三个章头。

    ghost  参考 D 篇「WINTER / Part.02 / 冬季邂逅美好景色 / 英文轨」
           幽灵英文大字垫在顶部，下面是 Part 小条 + 中文标题 + 一条细线。
    tab    参考 C 篇「❄ 秋收冬藏 ❄」——浅色胶囊托住标题，两侧圆点代替花枝。
    hanzi  参考 E 篇「壹 / 贰 / 叁」——汉字方块编号 + 标题 + 渐隐线。

    红线：只用内联 style；不用 absolute、不用 clip-path；圆点用背景色画。
    """
    d = dd(t)
    title = str(title or "").strip()
    no = str(no or "").strip()
    en_s = str(en or "").strip()

    # ── tab：浅色胶囊 + 两侧圆点 ──────────────────────────
    if family == "tab":
        dot = (f'<section style="display:inline-block;width:4px;height:4px;'
               f'border-radius:100%;background:{tint(d.c,.55)};'
               f'margin:0 10px 3px;"></section>')
        return (
            f'<section style="text-align:center;padding:34px {d.pad}px 10px;">'
            f'<section style="display:inline-block;background:{tint(d.c,.88)};'
            f'border-radius:22px;padding:8px 22px;">'
            f'{dot}'
            f'<section style="display:inline-block;font-size:18px;font-weight:700;'
            f'color:{d.title};letter-spacing:3px;">{title}</section>'
            f'{dot}'
            f'</section>'
            + (f'<section style="font-size:9px;color:{d.muted};letter-spacing:2px;'
               f'margin-top:8px;">{en_s}</section>' if en_s else "")
            + '</section>'
        )

    # ── hanzi：汉字方块编号 + 标题 + 渐隐线 ──────────────
    if family == "hanzi":
        nums = ("壹", "贰", "叁", "肆", "伍")
        try:
            idx = max(0, min(4, int(no) - 1)) if no.isdigit() else 0
        except Exception:
            idx = 0
        return (
            f'<section style="padding:34px {d.pad}px 10px;">'
            f'<section style="display:flex;align-items:center;">'
            f'<section style="flex:0 0 42px;width:42px;height:42px;'
            f'background:{d.c};border-radius:4px;text-align:center;'
            f'font-size:22px;font-weight:700;line-height:42px;'
            f'color:{fg_on(d.c)};">{nums[idx]}</section>'
            f'<section style="flex:1;padding-left:16px;">'
            f'<section style="font-size:19px;font-weight:700;color:{d.title};'
            f'letter-spacing:2px;line-height:1.4;">{title}</section>'
            + (f'<section style="font-size:9px;color:{d.muted};'
               f'letter-spacing:2px;margin-top:4px;">{en_s}</section>' if en_s else "")
            + '</section></section>'
            f'<section style="margin-top:12px;">{_hair("100%", d.line, 1.2, "right")}'
            f'</section></section>'
        )

    # ── ghost（默认）：幽灵大字 + Part 条 + 中文标题 + 英文轨 ──
    g = str(ghost or "PART").strip()[:14]
    gs = 54 if len(g) <= 7 else (42 if len(g) <= 11 else 32)
    part = (f'<section style="display:inline-block;background:{d.c};'
            f'color:{fg_on(d.c)};font-size:11px;font-weight:700;'
            f'letter-spacing:1.5px;padding:4px 11px;">Part.{no}</section>')
    rt = (f'<section style="font-size:10px;color:{d.muted};'
          f'letter-spacing:1.5px;">{right}</section>') if right else ""
    return (
        f'<section style="padding:30px {d.pad}px 8px;">'
        f'<section style="font-size:{gs}px;font-weight:800;line-height:1;'
        f'letter-spacing:2px;color:{tint(d.c,.70)};'
        f'white-space:nowrap;overflow:hidden;">{g}</section>'
        f'<section style="display:flex;align-items:center;'
        f'justify-content:space-between;margin-top:8px;">'
        f'{part}{rt}</section>'
        f'<section style="font-size:19px;font-weight:700;color:{d.title};'
        f'letter-spacing:2px;line-height:1.5;margin-top:9px;">{title}</section>'
        f'<section style="margin-top:10px;">{_hair("100%", d.line, 1.2, "right")}'
        f'</section>'
        + en_line(t, en_s, size=9) + '</section>'
    )


def hero_frame(t: dict, inner: str) -> str:
    """整幅框式章（第 85 批）：顶部主色条 + 极淡同色底 + 细框，连章头一起框住。

    为什么要有：一篇文章三章都用同一个章节头 + 同一张白卡，远看是"一块灰底重复
    三次"，正式场合撑不住。整幅章提供一个"翻页"断点 —— 读者滑到这里会停一下。
    全篇只给一处（variety 按 seed 挑中间那一章），多了就吵。

    底色只用 tint(.04)：几乎看不出色，但和纯白的相邻章拉开层次；
    文字仍是深墨，对比度不靠运气。
    """
    d = dd(t)
    # ⚠️ tint(c, p) 的 p 是"往白里混的比例"：p 越大越淡。
    # 第一版写成 tint(c,.045) → 几乎是纯主色，整章变成一大块蓝，
    # 白卡浮在上面像贴纸。要"几乎看不出、但和纯白拉得开"，用 .94。
    line = tint(d.c, .70)
    side = max(2, int(d.pad) - 14)
    return (
        f'<section style="padding:10px {side}px 4px;">'
        f'<section style="border:1px solid {line};border-top:3px solid {d.c};'
        f'border-radius:10px;background:{tint(d.c, .94)};'
        f'padding:20px 6px 8px;">{inner}</section>'
        f'</section>'
    )


def section_frame(t: dict, inner: str) -> str:
    """章级外框（第 75 批）：一条发丝线把**整章内容**圈起来，章头在框外。

    对标 A 篇「细线框卡片[图+正文]×4」和 B 篇「虚线框大卡」：
    框提供边界，背景保持透明 —— 底色交给整篇底，绝不在框里再铺一层白，
    否则卡片叠卡片会越套越胖（用户反复强调"太胖"）。

    padding 只给 12px，比块内卡片小一档 —— 外框是"收"，不是"撑"。
    """
    d = dd(t)
    line = tint(d.c, .52)          # 浅主色发丝线，比 hair 看得见但不抢眼
    side = max(4, int(d.pad) - 10)
    return (
        f'<section style="padding:8px {side}px;">'
        f'<section style="border:1px solid {line};border-radius:8px;'
        f'padding:12px 10px 6px;">{inner}</section>'
        f'</section>'
    )


def body_card(t: dict, texts, *, tone: int = 0, deco: str = "",
              lead: bool = False) -> str:
    """
    正文块（第 74 批重做：从 2 层改成 4 层）。

    参考长图 `B1_0.jpg` 里的正文：白卡上下各一条米黄细线，卡内文字
    `14px / 1.75em / 字距 1.5px / justify`。源码里更重的块是
    `bg:#40ac65 圆角 → bg:#23996e 内衬 → bg:#fff padding → 文字` 四层套。
    这里两种都做：
      tone=0（默认）→ 上细线 / 白卡 / 文字层 / 下细线
      tone=1        → 外色条 / 内衬 / 白卡 / 文字层（四层背景嵌套）
      tone=2        → 左竖线版（保留老写法）

    ★ 细线用浅主色画（`tint(d.c,.62)`），不是图片、不是 border ——
      这正是用户说的"背景也是组件一层层套出来的"。
    """
    d = dd(t)
    if isinstance(texts, str):
        texts = [texts]
    bg = [d.card, d.card2, d.card_soft][tone % 3]
    # 字号/字距/行高从令牌取，旧调用方没这几项就落回老值
    fs = (t.get("fs") or {}).get("body", 15)
    lh = (t.get("lh") or {}).get("body", 1.9)
    ls = (t.get("ls") or {}).get("body", 0.7)
    # 导语段（第 85 批）：首章第一段放大 2px、行距放开、字距略松 ——
    # 杂志式"开篇导语"，是正式排版里最省事也最见效的一档层级差。
    if lead:
        fs, lh, ls = fs + 2, round(lh + 0.06, 2), round(ls + 0.35, 2)
    ps = "".join(
        f'<section style="font-size:{fs}px;line-height:{lh};letter-spacing:{ls}px;'
        f'color:{d.card_ink};text-align:justify;margin-bottom:14px;">{p}</section>'
        for p in texts if p and p.strip()
    )
    bar = ""
    if tone == 2:
        bar = (f'<section style="float:left;width:2px;height:100%;min-height:60px;'
               f'background:{rgba(d.c,.5)};margin-right:16px;"></section>')
    corner = ""
    if deco:
        corner = (f'<section style="float:right;font-size:16px;color:{rgba(d.c,.55)};'
                  f'line-height:1;margin:-6px -4px 0 8px;">{deco}</section>')
    inner = bar + corner + ps

    # 有色底：白卡需要一点投影才"浮"得起来；白底不加（加了显脏）
    sh = (f'box-shadow:0 2px 10px {rgba(d.c,.07)};' if d.tinted else "")

    # ★ 第 85 批：三种正文层改成"一眼能看出不同"的三档。
    #   以前三档只是描边深浅差一点，同一篇里轮换等于没换（用户："单一"）。
    #   现在：0 白卡细线（克制） / 1 浅主色色块（有分量） / 2 描边卡（像引文框）。
    soft = tint(d.c, .62)
    if tone % 3 == 1:
        card = (f'<section style="background:{tint(d.c,.90)};border-radius:10px;'
                f'padding:26px 22px 14px;overflow:hidden;">{inner}</section>')
    elif tone % 3 == 2:
        card = (f'<section style="background:{d.card};border-radius:10px;'
                f'border:1.5px solid {tint(d.c,.55)};'
                f'padding:26px 21px 14px;overflow:hidden;">{inner}</section>')
    else:
        card = (f'<section style="background:{bg};border-radius:6px;{sh}'
                f'padding:24px 22px 12px;overflow:hidden;">{inner}</section>')

    # 上下收口细线只配第一种（白卡）；色块/描边卡自带边界，再加线就脏
    if tone % 3 == 0:
        top = (f'<section style="height:1px;width:calc(100% - 12px);'
               f'margin:0 auto 8px;background:{soft};"></section>')
        bot = (f'<section style="height:1px;width:calc(100% - 12px);'
               f'margin:8px auto 0;background:{soft};"></section>')
    else:
        top = bot = ""
    return (f'<section style="padding:14px {d.pad}px;">'
            f'{top}{card}{bot}</section>')


def body_rule(t: dict, texts, *, deco: str = "") -> str:
    """
    左竖线 + 底部出线（参考 slice_9 的"天地清相入"块）。
    竖线从头贯到尾、底线向右多伸 16px —— 这种"没闭合"的框最显手工。
    """
    d = dd(t)
    if isinstance(texts, str):
        texts = [texts]
    ps = "".join(
        f'<section style="font-size:15px;line-height:2;color:{d.ink};'
        f'letter-spacing:.7px;text-align:justify;margin-bottom:12px;">{p}</section>'
        for p in texts if p and p.strip()
    )
    return (
        f'<section style="padding:16px {d.pad}px;">'
        f'<section style="border-left:1.5px solid {tint(d.c,.35)};'
        f'border-bottom:1px solid {rgba(d.c,.22)};'
        f'padding:2px 0 12px 18px;">{ps}</section>'
        f'</section>'
    )


def steps_pill(t: dict, items) -> str:
    """
    圆编号 + 色带标题 + 浅底正文（参考 slice_2 的 1/2/3 三段）。
    圆压在色带左边、色带后跟三点，正文在下一层浅底块里。
    """
    d = dd(t)
    out = []
    for i, it in enumerate(items, 1):
        # 参考图是"淡色带 + 白字"，实测白字在淡粉/淡绿上只有 1.5:1，
        # 折中：色带取中间调、字取同色深阶（既保留马卡龙感又看得清）。
        hue = ["#F472B6", "#34D399", "#FBBF24", d.c][(i - 1) % 4]
        band = tint(hue, .55)
        inkc = shade(hue, .60)
        dot = (tint("#F472B6", .3), tint("#FBBF24", .2), tint("#34D399", .3))
        out.append(
            f'<section style="margin-bottom:22px;">'
            # 标题行：圆 + 色带
            f'<section style="margin-bottom:12px;">'
            f'<section style="display:inline-block;width:26px;height:26px;'
            f'border-radius:50%;background:{shade(hue,.48)};color:#FFFFFF;font-size:13px;'
            f'font-weight:700;text-align:center;line-height:26px;'
            f'vertical-align:middle;margin-right:8px;">{i}</section>'
            f'<section style="display:inline-block;background:{band};'
            f'padding:6px 14px;border-radius:2px;vertical-align:middle;">'
            f'<section style="font-size:15px;font-weight:700;color:{inkc};'
            f'letter-spacing:1px;line-height:1.2;">{it.get("title","")}</section></section>'
            f'<section style="display:inline-block;vertical-align:middle;'
            f'margin-left:10px;line-height:0;">'
            + "".join(f'<section style="display:inline-block;width:5px;height:5px;'
                      f'border-radius:50%;background:{c};margin-right:4px;"></section>'
                      for c in dot)
            + '</section></section>'
            # 正文浅块
            f'<section style="background:{d.soft};border-radius:8px;padding:18px 20px;">'
            f'<section style="font-size:15px;line-height:2;color:{d.card_ink};'
            f'letter-spacing:.6px;text-align:justify;">{it.get("text","")}</section>'
            f'</section></section>'
        )
    return f'<section style="padding:6px {d.pad}px;">{"".join(out)}</section>'


def quote_blob(t: dict, title: str, lines, *, no: str = "", tone: str = "") -> str:
    """
    不规则气泡引文（参考 slice_5 的"感恩节"块）。
    有机圆角 + 左下角三角尾巴 + 内部细线分行 + 可选左上圆编号。

    tone：pink / blue / sand；**不给就按主色冷暖自动选** ——
    以前默认写死 pink，蓝色、墨绿、灰色的专题里会凭空冒出一块粉色卡片。
    """
    d = dd(t)
    if not tone:
        # 第 74 批：不再按冷暖挑 pink/blue —— 那会让橄榄/墨绿专题里凭空
        # 冒出粉色气泡。直接用主色浅染，引文永远和皮肤一套色。
        base, ink = d.pale, d.card_ink
    else:
        base = {"pink": "#FBE3DF", "blue": d.pale, "sand": "#F8F0E4"}.get(tone, d.pale)
        ink = (_mix("#9A5B48", "#3A1B14", .25) if tone == "pink"
               else d.card_ink)   # 气泡底是浅色，暗色主题也不能写浅字
    rows = []
    for i, ln in enumerate(lines):
        last = i == len(lines) - 1
        rows.append(
            f'<section style="font-size:15px;line-height:1.9;color:{ink};'
            f'letter-spacing:.6px;text-align:center;padding:11px 4px;'
            f'border-bottom:{"none" if last else f"1px solid {rgba(ink,.22)}"};">{ln}</section>'
        )
    badge = ""
    if no:
        badge = (f'<section style="float:left;width:26px;height:26px;border-radius:50%;'
                 f'background:{shade(ink,.1)};color:#FFFFFF;font-size:12px;'
                 f'font-weight:700;text-align:center;line-height:26px;'
                 f'margin:-18px 0 0 -16px;">{no}</section>')
    return (
        f'<section style="padding:28px {d.pad}px;">'
        f'<section style="background:{base};'
        f'border-radius:38px 26px 40px 22px;'
        f'padding:28px 32px 20px;box-shadow:0 8px 22px {rgba(ink,.07)};">'
        f'{badge}'
        f'<section style="font-size:16px;font-weight:700;color:{ink};'
        f'letter-spacing:3px;text-align:center;padding-bottom:8px;">{title}</section>'
        f'{"".join(rows)}</section>'
        # 尾巴：左下三角（两层，做出"手绘"的双描边感）
        f'<section style="width:0;height:0;margin:-1px 0 0 44px;position:relative;'
        f'top:0;border-left:24px solid {base};'
        f'border-bottom:18px solid transparent;"></section>'
        f'</section>'
    )


def timeline(t: dict, items) -> str:
    """
    时间轴：六边形裁图 + 竖线圆点 + 渐变徽章 + 时间胶囊（参考 slice_4）。
    图片用 clip-path 六边形，是参考图里最容易被认出来的那个形状。
    """
    d = dd(t)
    hexagon = "polygon(50% 0,100% 26%,100% 74%,50% 100%,0 74%,0 26%)"
    hx = f"clip-path:{hexagon};-webkit-clip-path:{hexagon};"
    # AI 常把时间轴写成字符串数组（["2023 年成立","2024 年获奖"]），
    # 也可能是 None。这里统一收成 dict —— 否则 it.get 直接 AttributeError，
    # 整篇骨架链崩掉、前端只看到"降级成普通文本"。
    items = [it if isinstance(it, dict) else {"text": str(it)}
             for it in (items or []) if it is not None]
    rows = []
    for i, it in enumerate(items):
        last = i == len(items) - 1
        # 轴线要压到下一行：靠"行高被内容撑开 + 线 flex:1"实现，不用负 margin 拼接
        line = "" if last else f'<section style="width:1.5px;flex:1;background:{d.line};"></section>'
        gap = "" if last else "padding-bottom:26px;"
        rows.append(
            f'<section style="display:flex;align-items:stretch;">'
            # 六边形图
            f'<section style="flex:0 0 86px;width:86px;align-self:flex-start;">'
            f'{pic(t, it.get("img",""), ratio="6:7", clip=hexagon, height=100, extra=hx)}'
            f'</section>'
            # 轴（竖直贯穿本行，含行间距）
            f'<section style="flex:0 0 22px;display:flex;flex-direction:column;'
            f'align-items:center;align-self:stretch;">'
            f'<section style="width:9px;height:9px;border-radius:50%;'
            f'background:{d.c};margin-top:6px;box-shadow:0 0 0 3px {rgba(d.c,.14)};">'
            f'</section>{line}</section>'
            # 内容
            f'<section style="flex:1;min-width:0;{gap}">'
            f'<section style="margin-bottom:8px;">'
            f'<section style="display:inline-block;background:'
            f'linear-gradient(135deg,{_mix(d.c,"#5AD1FF",.35)},{d.c} 60%,{d.deep});'
            f'padding:5px 14px;border-radius:2px;vertical-align:middle;">'
            f'<section style="font-size:13px;font-weight:700;color:#FFFFFF;'
            f'letter-spacing:.5px;line-height:1.2;">{it.get("title","")}</section></section>'
            + (f'<section style="display:inline-block;background:{d.pale};'
               f'padding:5px 10px;vertical-align:middle;margin-left:4px;">'
               f'<section style="font-size:10px;color:{shade(d.c,.15)};'
               f'letter-spacing:.5px;line-height:1.2;">{it.get("time","")}</section>'
               f'</section>' if it.get("time") else "")
            + '</section>'
            f'<section style="background:{d.soft};padding:10px 12px;">'
            f'<section style="font-size:13px;line-height:1.85;color:{d.card_ink};'
            f'letter-spacing:.4px;text-align:justify;">{it.get("text","")}</section>'
            f'</section></section></section>'
        )
    return f'<section style="padding:10px {d.pad}px;">{"".join(rows)}</section>'


# ────────────────────────────────────────────────
# 3.5 图片占位（第 65 批）
# ────────────────────────────────────────────────
#
# 用户的话："文章里一些大图、包括二维码，它都是图片，你应该把图片的地方预留出来，
# 用空位代替的方式预留，说此处应该插入图片。"
#
# 所以这里的原则是：**组件负责"图应该多大、什么形状、在哪"，不负责"图画什么"**。
# 真图就放 <img>，没有真图就放一个能看懂的虚线空位 —— 绝不塞几何图形或假二维码
# 冒充内容（那样用户发出去才发现是假的，比空着更糟）。

import re as _re

_RATIO = {"1:1": 1.0, "4:3": 0.75, "3:4": 1.333, "16:9": 0.5625, "3:2": 0.667,
          "2:3": 1.5, "5:4": 0.8, "21:9": 0.4286, "6:7": 1.1667}

# 建议像素（按 900 宽折算，公众号常用宽度）
_SUGGEST = {"1:1": (900, 900), "4:3": (900, 675), "3:4": (900, 1200),
            "16:9": (900, 510), "3:2": (900, 600), "2:3": (900, 1350),
            "5:4": (900, 720), "21:9": (900, 385), "6:7": (760, 890)}

_URL_OK = ("http://", "https://", "//", "/", "./", "../", "uploads/", "static/")
_IMG_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".avif")


def is_placeholder(src: str) -> bool:
    """
    这个 src 是"真图"还是"占位"？

    真图只认：http(s)://、//、站内路径（/uploads/x.png、uploads/x.png）。
    其余（空、`【插图1】`、`{{img}}`、`placeholder`、base64 占位）一律当占位：
    宁可多留一个空位让人补图，也不要发出去变成一个破图图标。
    """
    s = str(src or "").strip()
    if not s:
        return True
    if s.startswith("data:"):
        return True
    low = s.lower()
    if low.startswith(_URL_OK):
        return False
    if low.endswith(_IMG_EXT):        # img/winter.svg、photo-1.jpg
        return False
    if "/" in low or "\\" in low:      # 任意相对路径
        return False
    return True


def _ph_pad(ratio: str, content_h: int = 92, canvas: int = 576) -> float:
    """
    用百分比 padding 把空位撑成目标比例 —— 因为微信里不能用 absolute，
    而百分比 padding 永远跟着宽度走，窄屏也不会变形。
    """
    r = _RATIO.get(ratio, 0.75)
    return max(0.05, r / 2 - content_h / (2 * canvas)) * 100


def ph(t: dict, *, ratio: str = "4:3", label: str = "此处插入图片",
       note: str = "", radius: int = 0, clip: str = "", color: str = "",
       height: int = 0, icon: bool = True, size: int = 0,
       align: str = "center", bg: str = "") -> str:
    """
    图片占位块。三种形态：

    1. clip 给了（六边形等）→ 直接一个浅色裁切块，里面写"图"
    2. height / size 给了 → 固定正方形/固定高（二维码、头像那种小格子）
    3. 默认 → 按比例撑开的虚线框 + 加号 + "此处插入图片" + 建议尺寸
    """
    d = dd(t)
    c = color or shade(d.c, .05)
    bgc = bg or d.soft
    w1, h1 = _SUGGEST.get(ratio, (900, 675))
    # 半径可以是数字（像素）也可以是 CSS 字符串（出血图那种四角不同）
    rr = radius if isinstance(radius, str) and radius else (
        f"{radius}px" if radius else "0")

    if clip:
        return (
            f'<section style="height:{height or 100}px;background:{d.pale};'
            f'clip-path:{clip};-webkit-clip-path:{clip};text-align:center;'
            f'font-size:11px;color:{c};line-height:{height or 100}px;'
            f'letter-spacing:1px;">图</section>'
        )

    if size:
        top = max(6, size // 2 - (23 if icon else 10))
        return (
            f'<section style="width:{size}px;height:{size}px;margin:0 auto;'
            f'box-sizing:border-box;border:1px dashed {rgba(c,.55)};'
            f'background:{bgc};border-radius:{rr};text-align:center;">'
            f'<section style="padding-top:{top}px;">'
            f'{_ph_icon(c, 22) if icon else ""}'
            f'<section style="font-size:10px;color:{c};line-height:1.4;'
            f'letter-spacing:.5px;">{label}</section>'
            f'</section></section>'
        )

    if height:
        return (
            f'<section style="height:{height}px;box-sizing:border-box;'
            f'border:1px dashed {rgba(c,.42)};background:{bgc};'
            f'border-radius:{rr};text-align:center;">'
            f'<section style="padding-top:{max(8, height // 2 - 44)}px;">'
            f'{_ph_icon(c)}'
            f'<section style="font-size:13px;color:{c};letter-spacing:1px;'
            f'line-height:1.5;">{label}</section>'
            f'</section></section>'
        )

    pad = _ph_pad(ratio)
    nt = note or f"建议 {w1} × {h1}"
    return (
        f'<section style="padding:{pad:.1f}% 14px;box-sizing:border-box;'
        f'border:1px dashed {rgba(c,.42)};background:{bgc};'
        f'border-radius:{rr};text-align:{align};">'
        f'{_ph_icon(c)}'
        f'<section style="font-size:13px;color:{c};letter-spacing:1px;'
        f'line-height:1.6;">{label}</section>'
        f'<section style="font-size:10px;color:{rgba(c,.62)};margin-top:6px;'
        f'letter-spacing:1px;">{nt} · {ratio}</section>'
        f'</section>'
    )


def _ph_icon(c: str, size: int = 30) -> str:
    """占位图标：一个细边方框里一个加号（纯 CSS，不依赖字体图标）。"""
    return (f'<section style="width:{size}px;height:{size}px;margin:0 auto 10px;'
            f'box-sizing:border-box;border:1.5px solid {rgba(c,.75)};'
            f'border-radius:4px;text-align:center;font-size:{size - 12}px;'
            f'line-height:{size - 4}px;color:{c};font-weight:400;">+</section>')


def pic(t: dict, src: str, *, ratio: str = "4:3", radius: int = 0,
        radius_css: str = "", clip: str = "", object_fit: str = "cover",
        extra: str = "", label: str = "此处插入图片", height: int = 0) -> str:
    """
    统一的"图片位"：真图出图，没图出空位。
    所有图片组件都必须走这里，避免出现 `<img src="【插图1】">` 这种破图。
    """
    if is_placeholder(src):
        return ph(t, ratio=ratio, radius=radius, clip=clip, height=height,
                  label=label)
    r = radius_css or (f"border-radius:{radius}px;" if radius else "")
    # 第 74 批：原长图源码里图片槽的固定写法是
    # `section[margin:-1px 0 0] > img[width:100% !important]` —— 负 1px 消掉
    # 图片和上下块之间的那道细缝。这里把负 margin 直接放到 img 上，
    # 水平居中仍保留（竖图不能贴左）。
    if height:
        return (f'<img src="{src}" style="width:100%;height:{height}px;'
                f'object-fit:{object_fit};display:block;margin:-1px 0 0;'
                f'{r}{extra}"/>')
    # 不锁高：宽图铺满画板，竖图（吉祥物、海报、长截图）靠 max-height 收住，
    # 两边都等比、都居中 —— 否则一张 1080×1318 的竖图会独占一屏。
    return (f'<img src="{src}" style="width:auto;max-width:100%;max-height:620px;'
            f'height:auto;display:block;margin:-1px auto 0;{r}{extra}"/>')


# ────────────────────────────────────────────────
# 4. 图片版式
# ────────────────────────────────────────────────

def img_bleed(t: dict, src: str, *, side: str = "right", cap: str = "") -> str:
    """
    出血圆角图：一侧贴到画板边缘，另一侧大圆角（参考 slice_8）。
    出血是"活气"的来源 —— 通栏图人人会做，单边出血才像设计过。
    """
    d = dd(t)
    if side == "right":
        m, rad = f"0 -{d.pad}px 0 0", "18px 0 0 18px"
    else:
        m, rad = f"0 0 0 -{d.pad}px", "0 18px 18px 0"
    c = ""
    if cap:
        c = (f'<section style="font-size:12px;color:{d.muted};letter-spacing:1px;'
             f'padding:8px {d.pad}px 0;text-align:{"right" if side=="right" else "left"};">{cap}</section>')
    return (
        f'<section style="padding:14px 0;">'
        f'<section style="margin:{m};">'
        f'{pic(t, src, ratio="4:3", radius=rad, radius_css=rad)}'
        f'</section>{c}</section>'
    )


def img_strip(t: dict, src: str, *, cap: str = "") -> str:
    """
    左侧色条 + 右移图（参考 slice_7 顶部）。
    色条露在图外面 10px，比"给图加个边框"自然得多。
    """
    d = dd(t)
    return (
        f'<section style="padding:16px {d.pad}px 0;">'
        # 色条用"左边框 + 负 margin"做，不用 position:absolute（微信会错位）
        f'<section style="margin-left:6px;border-left:14px solid {d.pale};'
        f'padding-left:20px;">'
        f'{pic(t, src, ratio="4:3")}'
        f'</section>'
        + (f'<section style="text-align:right;margin-top:10px;font-size:12px;'
           f'color:{d.muted};letter-spacing:1px;">{cap}</section>' if cap else "")
        + '</section>'
    )


def img_pair(t: dict, left: str, right: str, *, ratio: str = "5-6") -> str:
    """一大一小错位并排（参考 slice_8 下半）：小图中对齐、大图下对齐。"""
    d = dd(t)
    l, r = ratio.split("-")
    l, r = int(l), int(r)
    tot = l + r
    return (
        f'<section style="padding:12px {d.pad}px;">'
        f'<section style="display:flex;align-items:flex-end;">'
        f'<section style="flex:0 0 {l/tot*100:.2f}%;padding-right:6px;">'
        f'{pic(t, left, ratio="4:3", radius=4, height=232)}</section>'
        f'<section style="flex:0 0 {r/tot*100:.2f}%;padding-left:6px;padding-bottom:16px;">'
        f'{pic(t, right, ratio="4:3", radius=4, height=196)}</section>'
        f'</section></section>'
    )


def film(t: dict, src: str, *, color: str = "#E4574C", holes: int = 0) -> str:
    """
    胶片框（参考 slice_12 / slice_32）：上下红色齿孔带。
    齿孔用 repeating-linear-gradient 画，不需要任何图片。
    """
    d = dd(t)
    band = (
        f'<section style="height:22px;background:{color};padding:4px 0;'
        f'box-sizing:border-box;">'
        f'<section style="height:14px;background-image:'
        f'repeating-linear-gradient(90deg,#FFFFFF 0 9px,transparent 9px 19px);"></section>'
        f'</section>'
    )
    return (
        f'<section style="padding:16px {d.pad}px;">'
        f'{band}'
        f'{pic(t, src, ratio="16:9", radius=0)}'
        f'{band}</section>'
    )


def polaroid(t: dict, src: str, *, cap: str = "") -> str:
    """白框拍立得 + 手写体角标（参考 slice_13 的斜放白框）。"""
    d = dd(t)
    return (
        f'<section style="padding:20px {d.pad}px;">'
        f'<section style="background:#FFFFFF;padding:11px 11px 0;'
        f'border:1px solid #EDEDED;'
        f'box-shadow:0 10px 26px rgba(0,0,0,.14);">'
        f'{pic(t, src, ratio="4:3", radius=0)}'
        f'<section style="font-size:12px;color:{d.muted};letter-spacing:2px;'
        f'text-align:center;padding:12px 0 14px;">{cap or "（图注）"}</section>'
        f'</section></section>'
    )


# ────────────────────────────────────────────────
# 4.5 多图组件（两图 / 三图 / 一大两小 / 四宫格）
# ────────────────────────────────────────────────

def _cell(t, u, h: int, *, radius: int = 4, pr: int = 0, pl: int = 0,
          flex: str = "1 1 0", ratio: str = "4:3",
          label: str = "此处插入图片") -> str:
    """图格：flex:1 均分，间距用 padding（微信不支持 flex gap）。"""
    pad = ""
    if pr:
        pad += f"padding-right:{pr}px;"
    if pl:
        pad += f"padding-left:{pl}px;"
    return (f'<section style="flex:{flex};min-width:0;{pad}">'
            f'{pic(t, u, ratio=ratio, radius=radius, height=h, label=label)}'
            f'</section>')


def img_grid(t: dict, imgs, *, layout: str = "", gap: int = 6,
             radius: int = 4, caps=None) -> str:
    """
    多图组件 —— 用户点名要的"两图、三图那种"。

    layout（不填就按张数自动选）：
      "1"    单张通栏大图
      "2"    两张等高并排
      "3"    三张并排（横条感，适合过程/并列）
      "1-2"  左一张大图 + 右两张竖排（杂志感最强）
      "2-1"  左两张竖排 + 右一张大图（"两小一大"）
      "1-1"  一大一小，底边对齐
      "1-2h" 上大下二（横构图主图 + 两张细节）
      "1-3h" 上大下三（主图 + 三条细节）
      "3-1h" 上三下大（三条细节 + 通栏压底）
      "2x2"  四张两行两列
      "3x2"  六宫格
      "tri"  上两张、下一张通栏（错落收尾）

    每一格都是"图片位"：有真图放图，没图放"此处插入图片"的空位 ——
    因为组件的职责是把**位置和比例**定好，不是替内容决定画什么。
    """
    d = dd(t)
    imgs = list(imgs or [])
    if not imgs:
        imgs = [""]
    n = len(imgs)
    layout = layout or {1: "1", 2: "2", 3: "3", 4: "2x2",
                        5: "3x2", 6: "3x2"}.get(n, "3")

    # ★ 装不下就再接一组，绝不静默丢图。
    #   72 批实测：7 张图配 3x2，第 7 张直接消失（老流程就丢在这里）。
    _cap = {"1": 1, "2": 2, "3": 3, "1-2": 3, "2-1": 3, "1-1": 2,
            "1-2h": 3, "1-3h": 4, "3-1h": 4, "2x2": 4, "3x2": 6, "tri": 3}.get(layout, 6)
    if n > _cap:
        head = img_grid(t, imgs[:_cap], layout=layout, gap=gap,
                        radius=radius, caps=caps)
        tail = img_grid(t, imgs[_cap:], gap=gap, radius=radius)
        return head + f'<section style="height:{gap}px;font-size:0;"></section>' + tail

    if layout == "1" or n == 1:
        # 单图不锁高：流程图、赛程表、通知长图这类"信息图"必须整张看得见，
        # 固定高 + object-fit:cover 会把上下裁掉，等于把内容裁没了。
        body = _cell(t, imgs[0], 0, radius=radius, ratio="3:2", label="图片 1")

    elif layout == "2":
        h = 232
        body = (f'<section style="display:flex;">'
                + _cell(t, imgs[0], h, radius=radius, pr=gap // 2, label="图片 1")
                + _cell(t, imgs[1 if n > 1 else 0], h, radius=radius, pl=gap // 2,
                        label="图片 2")
                + '</section>')

    elif layout == "3":
        h = 150
        cells = "".join(
            _cell(t, u, h, radius=radius, pr=gap // 2 if i < 2 else 0,
                  pl=gap // 2 if i else 0, ratio="1:1", label=f"图片 {i + 1}")
            for i, u in enumerate((imgs + ["", ""])[:3]))
        body = f'<section style="display:flex;">{cells}</section>' 

    elif layout == "1-2":
        left, right = imgs[0], (imgs + ["", ""])[1:3]
        h = 272
        small = (h - gap) // 2
        body = (
            f'<section style="display:flex;align-items:stretch;">'
            f'<section style="flex:0 0 60%;min-width:0;padding-right:{gap}px;">'
            f'{pic(t, left, ratio="4:3", radius=radius, height=h, label="图片 1")}'
            f'</section>'
            f'<section style="flex:1 1 0;min-width:0;">'
            f'<section style="margin-bottom:{gap}px;">'
            f'{pic(t, right[0], ratio="4:3", radius=radius, height=small, label="图片 2")}'
            f'</section>'
            f'{pic(t, right[1], ratio="4:3", radius=radius, height=small, label="图片 3")}'
            f'</section></section>'
        )

    elif layout == "1-1":                  # 一大一小：大图占 63%，小图底边对齐
        h, hs = 300, 208
        body = (
            f'<section style="display:flex;align-items:flex-end;">'
            + _cell(t, imgs[0], h, radius=radius, pr=gap, flex="0 0 63%",
                    ratio="3:4", label="图片 1")
            + _cell(t, imgs[1] if n > 1 else "", hs, radius=radius, ratio="3:4",
                    label="图片 2")
            + '</section>'
        )

    elif layout == "2-1":                  # 两小一大：左边两张竖排，右边一张大
        h = 300
        small = (h - gap) // 2
        right = (imgs + ["", ""])[2]
        body = (
            f'<section style="display:flex;align-items:stretch;">'
            f'<section style="flex:0 0 37%;min-width:0;padding-right:{gap}px;">'
            f'<section style="margin-bottom:{gap}px;">'
            f'{pic(t, imgs[0], ratio="1:1", radius=radius, height=small, label="图片 1")}'
            f'</section>'
            f'{pic(t, imgs[1] if n > 1 else "", ratio="1:1", radius=radius, height=small, label="图片 2")}'
            f'</section>'
            f'<section style="flex:1 1 0;min-width:0;">'
            f'{pic(t, right, ratio="3:4", radius=radius, height=h, label="图片 3")}'
            f'</section></section>'
        )

    elif layout == "1-2h":                 # 上大下二：横构图的主图带两张细节
        body = (
            f'<section>{pic(t, imgs[0], ratio="3:2", radius=radius, height=214, label="图片 1")}</section>'
            f'<section style="display:flex;margin-top:{gap}px;">'
            + _cell(t, imgs[1] if n > 1 else "", 128, radius=radius, pr=gap // 2,
                    ratio="1:1", label="图片 2")
            + _cell(t, imgs[2] if n > 2 else "", 128, radius=radius, pl=gap // 2,
                    ratio="1:1", label="图片 3")
            + '</section>'
        )

    elif layout == "1-3h":                 # 上大下三：一张主图 + 三张并排细节
        body = (
            f'<section>{pic(t, imgs[0], ratio="16:9", radius=radius, height=196, label="图片 1")}</section>'
            f'<section style="display:flex;margin-top:{gap}px;">'
            + "".join(_cell(t, (imgs + ["", "", ""])[i + 1], 96, radius=radius,
                            pr=gap // 2 if i < 2 else 0,
                            pl=gap // 2 if i else 0, ratio="1:1",
                            label=f"图片 {i + 2}") for i in range(3))
            + '</section>'
        )

    elif layout == "3-1h":                 # 上三下大：三张并排 + 一张通栏压底
        body = (
            f'<section style="display:flex;">'
            + "".join(_cell(t, (imgs + ["", "", ""])[i], 96, radius=radius,
                            pr=gap // 2 if i < 2 else 0,
                            pl=gap // 2 if i else 0, ratio="1:1",
                            label=f"图片 {i + 1}") for i in range(3))
            + '</section>'
            f'<section style="margin-top:{gap}px;">'
            f'{pic(t, imgs[3] if n > 3 else "", ratio="21:9", radius=radius, height=198, label="图片 4")}'
            f'</section>'
        )

    elif layout == "2x2":
        h = 196
        pad = (imgs + ["", "", "", ""])[:4]
        row1 = (_cell(t, pad[0], h, radius=radius, pr=gap // 2, label="图片 1")
                + _cell(t, pad[1], h, radius=radius, pl=gap // 2, label="图片 2"))
        row2 = (_cell(t, pad[2], h, radius=radius, pr=gap // 2, label="图片 3")
                + _cell(t, pad[3], h, radius=radius, pl=gap // 2, label="图片 4"))
        body = (f'<section style="display:flex;">{row1}</section>'
                f'<section style="display:flex;margin-top:{gap}px;">{row2}</section>')

    elif layout == "3x2":            # 六宫格：一组活动照最常用
        h = 132
        pad = (imgs + [""] * 6)[:6]
        rows = []
        for r in range(2):
            cells = ""
            for c in range(3):
                k = r * 3 + c
                cells += _cell(t, pad[k], h, radius=radius,
                               pr=gap // 2 if c < 2 else 0,
                               pl=gap // 2 if c else 0, ratio="1:1",
                               label=f"图片 {k + 1}")
            rows.append(f'<section style="display:flex;">{cells}</section>')
        body = rows[0] + f'<section style="height:{gap}px;"></section>' + rows[1]

    else:  # tri：上两小、下通栏
        h = 190
        last_pic = pic(t, imgs[2] if n > 2 else "", ratio="21:9", radius=radius,
                       height=200, label="图片 3")
        top = (_cell(t, imgs[0], h, radius=radius, pr=gap // 2, label="图片 1")
               + _cell(t, imgs[1] if n > 1 else "", h, radius=radius, pl=gap // 2,
                       label="图片 2"))
        body = (f'<section style="display:flex;">{top}</section>'
                f'<section style="margin-top:{gap}px;">{last_pic}</section>')

    cap = ""
    if caps:
        cap = (f'<section style="font-size:12px;color:{d.muted};letter-spacing:1px;'
               f'text-align:center;margin-top:10px;">{caps}</section>')

    return f'<section style="padding:14px {d.pad}px;">{body}{cap}</section>'


def collage(t: dict, imgs, *, pattern: str = "stagger", cap: str = "") -> str:
    """错落拼贴（第 74 批 C 批）—— 对标长图里"大小不等、边不对齐、有叠压"的图组。

    D 篇：左大 + 右小，中间一张大图用负 margin 压上去（后写的在上层）。
    C 篇：大图 + 小图叠在右下角，旁边胶带/色板点。

    红线：不用 absolute、不用 clip-path。叠压靠**负 margin + 文档顺序**；
    白边靠 5px padding + 1px 细线的背景盒，不用 border 撑胖。
    """
    d = dd(t)
    imgs = [u for u in (imgs or []) if u]
    if not imgs:
        return ""

    def box(src: str) -> str:
        # 参考长图照片 = 深框 + 浅内衬 + 图，两层背景套出来（不是 border）
        from services import wechat_frame as WF
        return WF.wrap(t, pic(t, src), kind="sleeve")

    cap_html = ""
    if cap:
        cap_html = (f'<section style="font-size:9px;color:{d.muted};'
                    f'letter-spacing:1.6px;text-align:center;'
                    f'padding:8px 0 0;">{cap}</section>')

    if pattern == "overlap" and len(imgs) >= 2:
        body = (
            f'<section style="font-size:0;line-height:0;">'
            f'<section style="display:inline-block;width:70%;vertical-align:top;">'
            f'{box(imgs[0])}</section>'
            f'<section style="display:inline-block;width:36%;margin-left:-6%;'
            f'vertical-align:bottom;">{box(imgs[1])}</section>'
            f'</section>')
        if len(imgs) > 2:
            body += (f'<section style="width:56%;margin:-18px 0 0 6%;'
                     f'font-size:0;">{box(imgs[2])}</section>')
        return (f'<section style="padding:10px {d.pad}px;">'
                f'{body}{cap_html}</section>')

    # stagger（默认）：上排左大右小（右边下移 26px），下排大图负 margin 压上来
    n = len(imgs)
    if n == 1:
        return f'<section style="padding:10px {d.pad}px;">{box(imgs[0])}{cap_html}</section>'
    top = (
        f'<section style="font-size:0;line-height:0;">'
        f'<section style="display:inline-block;width:60%;vertical-align:top;">'
        f'{box(imgs[0])}</section>'
        f'<section style="display:inline-block;width:36%;margin-left:4%;'
        f'vertical-align:top;margin-top:26px;">{box(imgs[1])}</section>'
        f'</section>')
    bot = ""
    if n > 2:
        bot = (f'<section style="width:80%;margin:-34px 0 0 16%;font-size:0;">'
               f'{box(imgs[2])}</section>')
    if n > 3:
        bot += (f'<section style="font-size:0;margin-top:8px;">'
                f'<section style="display:inline-block;width:47%;">{box(imgs[3])}</section>'
                f'<section style="display:inline-block;width:47%;margin-left:6%;">'
                f'{box(imgs[4] if n > 4 else imgs[3])}</section></section>')
    return (f'<section style="padding:10px {d.pad}px;">'
            f'{top}{bot}{cap_html}</section>')


def gallery(t: dict, imgs, *, pattern: str = "1-2", cap: str = "",
            meta: str = "") -> str:
    """
    图组的统一入口。pattern 决定"怎么摆"，不决定"摆什么"：

      bleed  → 单边出血大图（一张）
      pair   → 一大一小错位（两张）
      film   → 胶片框（一张）
      polaroid → 白框拍立得（一张）
      slide / slide_right / fade → SVG 轮播（2~6 张循环播放）
      hair / double / mat / offset / board → 瘦框（一张，外框套内框/色纸/卡纸）
      arch / arc / pair_arch / window / strip → 异形图组（照片各有轮廓、互相咬合）
      1 / 2 / 3 / 1-1 / 1-2 / 2-1 / 1-2h / 1-3h / 3-1h / 2x2 / tri → 多图网格

    不管哪种，缺图的位置一律显示"此处插入图片"。
    """
    imgs = [u for u in (imgs or [])]
    if not imgs:
        return ""
    p = (pattern or "").strip()
    if p in ("slide", "slide_right", "fade"):
        # 轮播：微信唯一能跑的动画是 SMIL，见 wechat_svg
        from services import wechat_svg as WSv
        return WSv.carousel(t, imgs, mode="fade" if p == "fade" else "slide",
                            dir="right" if p == "slide_right" else "left",
                            cap=cap, meta=meta)
    if p in ("collage", "collage_stagger", "collage_overlap"):
        mode = "overlap" if p == "collage_overlap" else "stagger"
        return collage(t, imgs, pattern=mode, cap=cap)
    if p in ("hair", "double", "mat", "offset", "board"):
        # 瘦框：外框套内框 / 色纸 / 错位底色 / 卡纸
        from services import wechat_frame as WF
        head = WF.frame(t, imgs[0], kind=p, caption=cap, meta=meta)
        if len(imgs) == 1:
            return head
        return head + img_grid(t, imgs[1:], layout="", caps=None)
    if p in ("arc", "arch", "pair_arch", "window", "strip"):
        # 异形图组只认固定槽数；图多了分一半去九宫格，绝不吃图
        from services import wechat_shape as WS
        slots = {"arc": 5, "arch": 5, "pair_arch": 2, "window": 3, "strip": 3}[p]
        if len(imgs) <= slots:
            return WS.wall(t, imgs, pattern=p, cap=cap, meta=meta)
        head = WS.wall(t, imgs[:slots], pattern=p, cap=cap, meta=meta)
        tail = img_grid(t, imgs[slots:], layout="2x2" if len(imgs) - slots == 4 else "3")
        return head + tail
    if p == "bleed":
        return img_bleed(t, imgs[0])
    if p == "film":
        return film(t, imgs[0])
    if p == "polaroid":
        return polaroid(t, imgs[0])
    if p == "pair":
        return img_pair(t, imgs[0], imgs[1] if len(imgs) > 1 else "")
    return img_grid(t, imgs, layout=p, caps=cap)


# ────────────────────────────────────────────────
# 5. 分隔 / 目录 / 提示 / 标签
# ────────────────────────────────────────────────

def breath_dots(t: dict, n: int = 3, *, shade_p: float = 0.42) -> str:
    """收气三点：参考长图 D 篇正文后的 ●●●。

    ★ 圆点是**背景色画出来的**，不是图片、不是 border —— 这正是长图源码
      里 `background-color:#fffae5;width:13px;border-radius:100%` 的做法。
    """
    d = dd(t)
    c = tint(d.c, shade_p)
    cells = "".join(
        f'<section style="display:inline-block;width:5px;height:5px;'
        f'border-radius:100%;background:{c};margin:0 4px;"></section>'
        for _ in range(max(1, n)))
    return (f'<section style="text-align:center;padding:18px 0 6px;'
            f'line-height:0;">{cells}</section>')


def palette_dots(t: dict, n: int = 4) -> str:
    """色板点：参考长图 C 篇图组下的 4 个彩点，同色系深浅。"""
    d = dd(t)
    pool = [tint(d.c, .30), tint(d.c, .62), d.c2, shade(d.c, .08), tint(d.c, .80)]
    n = max(3, min(5, n))
    cells = "".join(
        f'<section style="display:inline-block;width:8px;height:8px;'
        f'border-radius:100%;background:{pool[i % len(pool)]};'
        f'margin:0 5px;"></section>'
        for i in range(n))
    return (f'<section style="text-align:center;padding:14px 0 6px;'
            f'line-height:0;">{cells}</section>')


def en_line(t: dict, text: str, *, size: int = 10, letter: int = 2) -> str:
    """英文轨：参考长图 D 篇正文后的灰色英文小段（字距 2px、行高 1.9）。"""
    d = dd(t)
    txt = str(text or "").strip()
    if not txt:
        return ""
    return (f'<section style="font-size:{size}px;line-height:1.9;'
            f'color:{d.muted};letter-spacing:{letter}px;text-align:center;'
            f'padding:8px {d.pad}px 4px;">{txt}</section>')


def divider(t: dict, kind: str = "wave") -> str:
    """
    分隔线四种（全篇只用一种，这是"统一风格"的硬要求）：
      wave  = 线 + 双侧声波 + 线（参考 slice_4 底部）
      double= 双细线，下面一条更淡（参考 slice_0 顶部）
      dots  = 三点 + 长线（参考 slice_17）
      rule  = 极细线 + 中央菱形
    """
    d = dd(t)
    if kind == "double":
        return (
            f'<section style="padding:28px {d.pad}px;">'
            f'{_hair("100%", d.line, 1.5, "both")}'
            f'<section style="height:4px;"></section>'
            f'{_hair("100%", rgba(d.c, .28), 1, "both")}'
            f'</section>'
        )
    if kind == "dots":
        return (
            f'<section style="padding:28px {d.pad}px;">'
            f'<section style="display:flex;align-items:center;">'
            f'<section style="line-height:0;">'
            + "".join(f'<section style="display:inline-block;width:6px;height:6px;'
                      f'border-radius:50%;background:{c};margin-right:5px;"></section>'
                      for c in (tint("#F7C948", .1), tint("#F472B6", .45), tint("#34D399", .35)))
            + f'</section>'
            f'<section style="padding-left:12px;flex:1;">'
            f'{_hair("100%", d.line, 1.5, "right")}</section>'
            f'</section></section>'
        )
    if kind == "rule":
        return (
            f'<section style="padding:28px {d.pad}px;">'
            f'<section style="display:flex;align-items:center;">'
            f'{_hair("100%", d.line, 1.5, "right")}'
            f'<section style="width:5px;height:5px;background:{d.c};'
            f'transform:rotate(45deg);margin:0 10px;"></section>'
            f'{_hair("100%", d.line, 1.5, "left")}'
            f'</section></section>'
        )
    # wave：线一定要"断在竖条上"，不能留空档
    return (
        f'<section style="padding:28px {d.pad}px;">'
        f'<section style="display:flex;align-items:center;justify-content:center;">'
        f'{_hair("100%", d.line, 1.5, "right")}'
        f'<section style="padding:0 13px;">{_wave(d.line, heights=(8,13,18), w=3, gap=3)}</section>'
        f'{_hair("100%", d.line, 1.5, "left")}'
        f'</section></section>'
    )


def toc(t: dict, items, *, en: str = "CONTENTS") -> str:
    """
    目录：描边序号 + 标题 + 渐隐虚线 + 页码。
    序号用空心数字，和 head_ghost 同族，全篇一眼一个系统。
    """
    d = dd(t)
    rows = []
    for it in items:
        rows.append(
            f'<section style="display:flex;align-items:center;'
            f'padding:13px 0;border-bottom:1px solid {rgba(d.c,.13)};">'
            f'<section style="flex:0 0 40px;">{_ghost_no(it.get("no","01"), d, 20, 800)}</section>'
            f'<section style="flex:1;font-size:15px;color:{d.ink};font-weight:600;'
            f'letter-spacing:1px;">{it.get("title","")}</section>'
            f'<section style="flex:0 0 auto;font-size:10px;color:{d.muted};'
            f'letter-spacing:1px;">{it.get("page","")}</section>'
            f'</section>'
        )
    return (
        f'<section style="padding:18px {d.pad}px 6px;">'
        f'<section style="display:flex;align-items:center;margin-bottom:6px;">'
        f'<section style="font-size:10px;letter-spacing:4px;color:{d.muted};'
        f'font-weight:700;">{en}</section>'
        f'<section style="flex:1;padding-left:14px;">{_hair("100%", d.line, 1, "right")}</section>'
        f'</section>{"".join(rows)}</section>'
    )


def note_tip(t: dict, text: str, *, icon: str = "✳") -> str:
    """提示条：左侧图形 + 浅底，用于"注 / 提示"。"""
    d = dd(t)
    return (
        f'<section style="padding:10px {d.pad}px;">'
        f'<section style="background:{d.soft};border-radius:4px;padding:14px 16px;">'
        f'<section style="display:inline-block;vertical-align:top;font-size:13px;'
        f'color:{d.c};line-height:1.7;margin-right:8px;">{icon}</section>'
        f'<section style="display:inline-block;width:calc(100% - 26px);'
        f'vertical-align:top;font-size:12px;line-height:1.9;color:{d.card_muted};'
        f'letter-spacing:.3px;">{text}</section>'
        f'</section></section>'
    )


def pill(t: dict, text: str, sub: str = "", *, tone: str = "solid") -> str:
    """
    胶囊标签（参考 slice_12 价格条 / slice_28 点击蓝字）。
    tone: solid 实色 / soft 浅底 / ghost 描边
    """
    d = dd(t)
    if tone == "solid":
        bg, fg, bd = f"linear-gradient(135deg,{d.c},{d.deep})", "#FFFFFF", "none"
    elif tone == "soft":
        bg, fg, bd = d.pale, shade(d.c, .1), "none"
    else:
        bg, fg, bd = "transparent", d.c, f"1px solid {rgba(d.c,.45)}"
    s = (f'<section style="display:inline-block;font-size:10px;color:{rgba(fg,.85)};'
         f'text-decoration:line-through;margin-left:6px;">{sub}</section>') if sub else ""
    return (
        f'<section style="display:inline-block;background:{bg};border:{bd};'
        f'border-radius:999px;padding:7px 16px;">'
        f'<section style="display:inline-block;font-size:12px;font-weight:700;'
        f'color:{fg};letter-spacing:.5px;line-height:1.2;">{text}</section>{s}</section>'
    )


def stat_band(t: dict, items) -> str:
    """数据条：大数字 + 单位 + 标签，横排，之间用发丝线分隔。"""
    d = dd(t)
    cells = []
    for i, it in enumerate(items):
        sep = (f'<section style="flex:0 0 1px;width:1px;background:{rgba(d.c,.16)};'
               f'margin:4px 0;"></section>') if i else ""
        cells.append(
            sep +
            f'<section style="flex:1;text-align:center;">'
            f'<section style="font-size:25px;font-weight:800;color:{d.c};'
            f'line-height:1.1;letter-spacing:-.5px;">{it.get("value","")}'
            f'<span style="font-size:12px;font-weight:500;margin-left:2px;">'
            f'{it.get("unit","")}</span></section>'
            f'<section style="font-size:10px;color:{d.card_muted};margin-top:5px;'
            f'letter-spacing:1px;">{it.get("label","")}</section></section>'
        )
    return (
        f'<section style="padding:16px {d.pad}px;">'
        f'<section style="display:flex;align-items:flex-start;background:{d.soft};'
        f'border-radius:6px;padding:20px 8px;">{"".join(cells)}</section></section>'
    )


# ────────────────────────────────────────────────
# 6. 结尾 / 二维码
# ────────────────────────────────────────────────

def _pseudo_qr(seed: int = 7, cell: int = 5, n: int = 21) -> str:
    """
    没有真二维码时画一个"像二维码"的占位（21×21 模块 + 三个定位角）。
    只用 div，不用 svg —— 微信里最稳。真二维码请传 qr 参数。
    """
    rnd = seed * 2654435761 % 4294967296

    def nxt():
        nonlocal rnd
        rnd = (rnd * 1103515245 + 12345) % 2147483648
        return rnd / 2147483648

    def finder(r, c):
        for (fr, fc) in ((0, 0), (0, n - 7), (n - 7, 0)):
            if fr <= r < fr + 7 and fc <= c < fc + 7:
                dr, dc = r - fr, c - fc
                if dr in (0, 6) or dc in (0, 6):
                    return True
                if 2 <= dr <= 4 and 2 <= dc <= 4:
                    return True
                return False
        return None

    rows = []
    for r in range(n):
        for c in range(n):
            f = finder(r, c)
            on = f if f is not None else (nxt() > 0.52)
            if r == 6 or c == 6:
                on = (r + c) % 2 == 0
            if on:
                rows.append(f"{c*cell}px {r*cell}px 0 0 #1B1B1B")
    # 用一个元素 + 几百条 box-shadow 画全部模块：
    # 比 441 个 div 省 10 倍体积，渲染出来一模一样。
    sh = ",".join(rows)
    side = n * cell
    # 用一个 5×5 的元素 + 几百条 box-shadow 画全部模块：
    # 比 441 个 div 省 10 倍体积。外层框定边长，阴影自然溢出铺满（不裁剪）。
    return (f'<section style="display:inline-block;padding:10px;background:#FFFFFF;">'
            f'<section style="width:{side}px;height:{side}px;">'
            f'<section style="width:{cell}px;height:{cell}px;background:transparent;'
            f'box-shadow:{sh};"></section></section></section>')


def ending_qr(t: dict, *, qr: str = "", name: str = "公众号",
              wechat: str = "", weibo: str = "", word: str = "",
              hint: str = "点击蓝字 · 关注我们", variant: str = "tape",
              with_divider: bool = True) -> str:
    """
    结尾关注区（参考 slice_25~28 的五种二维码框）。
    variant:
      tape   = 顶部胶带 + 圆角框 + 手写英文（最像参考图里那张）
      ticket = 左侧虚线撕口 + 竖排字（票根感）
      card   = 浅色圆角卡 + 图左文右
      bare   = 只有码 + 两行联系方式 + 一条线
    """
    d = dd(t)
    # 二维码本身就是一张图片 —— 没给就留空位，不画假码（假码发出去是事故）
    qr_html = ((f'<img src="{qr}" style="width:118px;height:118px;display:block;"/>'
                if not is_placeholder(qr) else
                ph(t, size=118, label="公众号二维码", radius=4,
                   bg="#FFFFFF")))
    lines = ""
    for lab, val in (("微信号", wechat), ("微博", weibo)):
        if val:
            lines += (
                f'<section style="font-size:13px;line-height:2;letter-spacing:.5px;">'
                f'<span style="color:{d.c};font-weight:700;">{lab}</span>'
                f'<span style="color:{rgba(d.c,.55)};margin:0 7px;">|</span>'
                f'<span style="color:{d.muted};">{val}</span></section>'
            )
    head = (f'<section style="text-align:center;font-size:13px;color:{d.ink};'
            f'letter-spacing:2px;font-weight:600;margin-bottom:16px;">{hint}</section>')
    word_html = ""
    if word:
        word_html = (f'<section style="text-align:center;font-size:20px;'
                     f'font-family:Georgia,serif;font-style:italic;color:{d.c};'
                     f'letter-spacing:1px;margin-top:10px;">{word}</section>')
    nm = (f'<section style="text-align:center;font-size:10px;letter-spacing:4px;'
          f'color:{d.muted};margin-top:6px;">{name}</section>') if name else ""

    if variant == "ticket":
        perf = ("repeating-linear-gradient(180deg,#FFFFFF 0 6px,transparent 6px 12px)")
        body = (
            f'<section style="display:inline-block;background:{d.pale};'
            f'border-radius:6px;padding:12px;">'
            f'<section style="display:flex;align-items:stretch;">'
            # 票根
            f'<section style="width:32px;background:{d.c};border-radius:3px 0 0 3px;'
            f'position:relative;display:flex;align-items:center;'
            f'justify-content:center;">'
            f'<section style="width:12px;font-size:10px;color:#FFFFFF;'
            f'letter-spacing:3px;line-height:1.2;writing-mode:vertical-rl;'
            f'text-align:center;">{name}</section></section>'
            f'<section style="width:8px;background-image:{perf};"></section>'
            f'{qr_html}'
            f'</section></section>'
        )
    elif variant == "card":
        body = (
            f'<section style="background:{d.soft};border-radius:10px;'
            f'padding:18px;display:flex;align-items:center;">'
            f'<section style="flex:0 0 auto;background:#FFFFFF;padding:8px;'
            f'border-radius:4px;">{qr_html}</section>'
            f'<section style="flex:1;padding-left:16px;">'
            f'<section style="font-size:12px;color:{d.c};letter-spacing:2px;'
            f'font-weight:700;margin-bottom:8px;">{name}</section>{lines}</section>'
            f'</section>'
        )
    elif variant == "bare":
        body = (
            f'<section style="text-align:center;">'
            f'<section style="display:inline-block;padding:8px;background:#FFFFFF;'
            f'border:1px solid {rgba(d.c,.16)};">{qr_html}</section>'
            f'<section style="margin-top:16px;">{lines}</section></section>'
        )
    else:  # tape
        tape = (f'<section style="width:74px;height:20px;background:{rgba(d.c,.22)};'
                f'transform:rotate(-4deg);margin:0 auto -12px;"></section>')
        body = (
            f'{tape}'
            f'<section style="text-align:center;">'
            f'<section style="display:inline-block;background:{d.pale};'
            f'border-radius:8px;padding:12px;">{qr_html}</section>'
            f'{word_html}{lines}</section>'
        )
    return (
        f'<section style="padding:36px {d.pad}px 44px;text-align:center;">'
        + (f'<section style="margin-bottom:20px;">{divider(t, "dots")}</section>'
           if with_divider else "")
        + f'{head}{body}{nm}</section>'
    )


def cover(t: dict, title: str, *, kicker: str = "", sub: str = "",
          ghost: str = "", meta: str = "", deco: str = "") -> str:
    """
    封面：一个大标题 + 一处"签名"（声波 + 渐变线），不做 1234 的小块。
    用户明确要求过：推送第一屏只有大标题。

    第 67 批：有了整篇底色之后，封面分两种画法 ——
      · 白底（tinted=False）：原来的裸排版，靠留白撑场面
      · 有色底（tinted=True）：标题装进一张白卡（原文就是"白卡浮在浅蓝上"），
        卡上方挂一条枝叶/光弧装饰带（deco="branch" 时）
    """
    d = dd(t)
    k = (f'<section style="display:inline-block;background:{d.pale};'
         f'padding:5px 12px;border-radius:2px;font-size:10px;font-weight:700;'
         f'color:{shade(d.c,.12)};letter-spacing:2px;">{kicker}</section>'
         '<section style="height:20px;"></section>') if kicker else ""
    g = (f'<section style="font-size:54px;font-weight:900;'
         f'color:{rgba(d.c,.16)};line-height:1;letter-spacing:-1px;'
         f'margin:0 0 8px -2px;white-space:nowrap;">{ghost}</section>') if ghost else ""

    band = ""
    if deco and d.tinted:
        try:
            from services import deco_pattern as _DP
            # 只传主色：叶色由 leaf_for() 按冷暖决定（蓝底 → 琥珀叶）
            band = _DP.cover_top_deco(d.c)
        except Exception:
            band = ""

    # 有色底上标题跟着主色走（原文就是蓝标题配浅蓝底）；白底保持墨色更稳
    tc = d.c if d.tinted else d.ink
    head = (
        f'{k}{g}'
        f'<section style="font-size:{30 if len(title) < 14 else 26}px;font-weight:800;'
        f'color:{tc};line-height:1.5;letter-spacing:2px;">{title}</section>'
        + (f'<section style="font-size:13px;color:{d.muted};line-height:1.95;'
           f'letter-spacing:1px;margin-top:16px;">{sub}</section>' if sub else "")
        + f'<section style="display:flex;align-items:center;margin-top:24px;">'
          f'<section style="padding-right:10px;">{_wave(d.c, heights=(7,12,17), w=3)}</section>'
          f'<section style="width:44%;">{_hair("100%", d.line, 1.5, "right")}</section>'
          f'</section>'
        + (f'<section style="font-size:10px;color:{d.muted};letter-spacing:3px;'
           f'margin-top:12px;">{meta}</section>' if meta else "")
    )

    if d.tinted:
        # 白卡浮在底色上：卡片上方先出装饰带，再是卡内标题
        try:
            from services import deco_pattern as _DP
            glow = _DP.glow_band(d.bg, d.c)
        except Exception:
            glow = ""
        return (
            f'<section style="padding:0 0 10px;{glow}">'
            f'{band}'
            f'<section style="margin:{0 if band else 26}px {d.pad}px 0;'
            f'background:#FFFFFF;border-radius:14px;'
            f'box-shadow:0 4px 18px {rgba(d.c,.10)};'
            f'padding:34px 26px 30px;">'
            f'{head}'
            f'</section>'
            f'</section>'
        )
    return (
        f'<section style="padding:64px {d.pad}px 40px;">'
        f'{head}'
        f'</section>'
    )
