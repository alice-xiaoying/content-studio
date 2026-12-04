# -*- coding: utf-8 -*-
"""
文章骨架系统（Article Skeleton）
=================================

问题
----
AI 装配出来的文章"看着乱"，根源不是缺装饰，而是**没有骨架**：
- 同一角色（章节序号"01"）在四个地方用了四种样式：蓝标签/40px幽灵数字/10px小标/32px序号
- 没有固定的页面节奏：封面→目录→章节→....，块的高度和间距每次都随机
- 每个 section 自由发挥，导致"整体没有章法"

参考长图的规律（实测）
----------------------
B 篇（135 模板）：
  内容区恒定 x=21..518（占宽 92%），块间距恒定，每段都是 1~2 个"标准块"。
A 篇（手绘折页）：
  12 页 A4 比例，每页都是"3 栏 / 满幅拼贴"，节奏完全一致。

所以正确做法是：**先定骨架，再把内容填进去**。
骨架规定：
  1. 有哪些区段（cover / toc / section×N / ending）
  2. 每个区段的结构（章节头 = 序号+主标+副标+细线；正文 = 段落；图组 = 1大2小）
  3. 全局唯一的样式令牌（序号只有一种画法、标题只有一种画法）

这样无论内容怎么变，成品都是"同一个体系"里长出来的，不会乱。
"""
from __future__ import annotations
import re

# ────────────────────────────────────────────────
# 一、样式令牌（全篇唯一，杜绝同类元素多种画法）
# ────────────────────────────────────────────────

def tokens(accent: str = "#018B71", accent2: str = "#EDD5AF",
           bg: str = "#FFFFFF", ink: str = "#1A1A1A",
           muted: str = "#7A7A78", pattern: str = "",
           pattern_strength: float = 1.0) -> dict:
    """
    一套令牌 = 整篇文章的"字体/间距/构件"字典。
    所有区段都从这里取值，保证同类元素只有一种画法。
    """
    return {
        "accent": accent,
        "accent2": accent2,
        "bg": bg,
        "ink": ink,
        "muted": muted,
        # 整篇底纹：dots / grid / stripes / glow / wave / ""（自动）
        "pattern": pattern,
        "pattern_strength": pattern_strength,

        # 字号（只用这几档，和 typography 的 ramp 对齐）
        "fs": {
            "cover_title": 28,
            "cover_sub": 13,
            "section_no": 44,       # 章节大序号（幽灵/实色都用它）
            "section_title": 20,
            "section_en": 10,
            "body": 14,       # 第 74 批：对齐参考长图（14px / 1.75em / 字距 1.5px）
            "caption": 11,
            "kicker": 10,
            "ending_title": 18,
        },
        # 文字呼吸（第 74 批）：参考长图源码里反复出现
        # font-size:14px; line-height:1.75em; letter-spacing:1.5px; text-align:justify。
        # 字距是"透不透气"的大头 —— 原来 0.7px 只有人家一半，中文挤成一团。
        "lh": {"body": 1.75},
        "ls": {"body": 1.5},
        # 间距（4 的倍数）
        "sp": {
            "block": 32,           # 区段之间
            "inner": 16,           # 区段内部
            "tight": 8,
            "para": 20,            # 段落之间
        },
        # 内容区
        "pad_x": 22,
        "content_pct": 92,
    }


# ────────────────────────────────────────────────
# 二、区段构件（每种角色只有一种实现）
# ────────────────────────────────────────────────

def _wrap(inner: str, t: dict, *, py: int = 0) -> str:
    p = f"padding:{py}px {t['pad_x']}px;" if py else f"padding:0 {t['pad_x']}px;"
    return f'<section style="{p}">{inner}</section>'

# ────────────────────────────────────────────────
# 三、八种标准区段（角色的唯一实现）
# ────────────────────────────────────────────────

def sec_cover(t: dict, *, title: str, sub: str = "", ghost: str = "",
              kicker: str = "", meta: str = "", style: str = "clean") -> str:
    """
    封面 —— 两种版式。

    style="clean"（默认，适合推送/祝福/活动/随笔）
        只有一个大标题。上面不放 kicker 小块、下面不放 meta 条。
        真实推送就是这样：点进来第一屏只有一个标题，干净、有重量。
        可选：幽灵西文（半透明，做背景层）+ 一句副标。

    style="report"（适合简报/报告/白皮书）
        带刊头：kicker 小标 + meta 信息条。这类文档需要"文件感"。

    用户反馈（第 60 批）："一般来说推送之类的，前面就只有一个标题，
    没有什么 1234 的小块" —— 所以 clean 是默认，report 才加刊头。
    """
    f, s = t["fs"], t["sp"]
    pad_x = t["pad_x"]

    # 幽灵字：垫在标题后面的装饰层
    g = ""
    if ghost:
        g = (f'<section style="font-size:40px;font-style:italic;font-weight:900;'
             f'color:{t["accent"]};opacity:.15;line-height:1;margin:0 0 -18px -2px;'
             f'white-space:nowrap;letter-spacing:-1px;">{ghost}</section>')

    if style == "report":
        head = ""
        if kicker:
            head = (
                f'<section style="display:flex;justify-content:space-between;'
                f'align-items:center;margin-bottom:{s["inner"]}px;">'
                f'<section style="font-size:{f["kicker"]}px;font-weight:700;'
                f'letter-spacing:3px;color:{t["muted"]};">{kicker}</section>'
                f'<section style="width:7px;height:7px;background:{t["accent"]};"></section>'
                f'</section>'
            )
        tail = ""
        if meta:
            tail = (
                f'<section style="display:flex;justify-content:space-between;'
                f'border-top:1px solid {t["accent2"]};border-bottom:1px solid {t["accent2"]};'
                f'padding:{s["tight"]}px 0;margin-top:{s["inner"]}px;'
                f'font-size:12px;color:{t["muted"]};letter-spacing:2px;">{meta}</section>'
            )
        return (
            f'<section style="padding:{s["block"]}px {pad_x}px {s["inner"]}px;">'
            f'{head}{g}'
            f'<section style="font-size:{f["cover_title"]}px;font-weight:700;'
            f'color:{t["ink"]};line-height:1.45;letter-spacing:1px;">{title}</section>'
            + (f'<section style="font-size:{f["cover_sub"]}px;color:{t["muted"]};'
               f'line-height:1.9;margin-top:{s["tight"]}px;letter-spacing:.5px;">{sub}</section>'
               if sub else "")
            + tail + '</section>'
        )

    # clean：只有大标题（+ 可选副标 / 幽灵字），上下留白撑起"第一屏"
    return (
        f'<section style="padding:{s["block"] + 16}px {pad_x}px {s["block"]}px;">'
        f'{g}'
        f'<section style="font-size:{f["cover_title"] + 4}px;font-weight:700;'
        f'color:{t["ink"]};line-height:1.5;letter-spacing:1.5px;">{title}</section>'
        + (f'<section style="font-size:{f["cover_sub"]}px;color:{t["muted"]};'
           f'line-height:1.95;margin-top:{s["inner"]}px;letter-spacing:.8px;">{sub}</section>'
           if sub else "")
        + '</section>'
    )


def sec_toc(t: dict, items: list) -> str:
    """目录：竖列，每行 = 序号 + 标题 + 虚线 + 页码。

    items: [{"no":"01","title":"..."}, ...]
    """
    f, s = t["fs"], t["sp"]
    rows = []
    for it in items:
        rows.append(
            f'<section style="display:flex;align-items:baseline;'
            f'padding:{s["tight"]}px 0;border-bottom:1px solid {t["accent2"]};">'
            f'<section style="font-size:12px;font-weight:700;'
            f'color:{t["accent"]};letter-spacing:1px;flex:0 0 34px;">{it.get("no","")}</section>'
            f'<section style="flex:1;font-size:14px;color:{t["ink"]};'
            f'letter-spacing:.5px;">{it.get("title","")}</section>'
            f'</section>'
        )
    return (
        f'<section style="padding:{s["block"]}px {t["pad_x"]}px;">'
        f'<section style="font-size:{f["kicker"]}px;font-weight:700;letter-spacing:3px;'
        f'color:{t["muted"]};margin-bottom:{s["inner"]}px;">CONTENTS</section>'
        f'{"".join(rows)}</section>'
    )


def sec_head(t: dict, *, no: str, title: str, en: str = "",
             variant: str = "wave", label: str = "") -> str:
    """
    ★ 章节头 —— 全篇所有章节都用这**一个**函数，样式只有一种画法。

    这就是解决"重复但不同样式"的关键：不是禁止重复，
    而是**让重复的东西长得一模一样**。

    第 64 批：接了组件库（wechat_components）。参考"推文模仿"那批截图，
    章节头的真实语法是「斜切编号徽章 + 3 根声波竖条 + 渐变细线」。
    variant:
      "wave"  → 徽章居中，两侧声波，线向两端淡出（默认，最正式）
      "badge" → 徽章在左 + 声波 + 拉满的线（章节下面跟大段正文时用）
      "ghost" → 空心描边大数字 + 声波（有体量但不压字）
      "stack" → 浅块与实块错位 46px（最不像模板）
      "tag"   → 小方标签 No.1 + 标题 + 三点（轻量小节）
      "part"  → PART 编号右对齐 + 杂志感细线
      "skew"  → 旧：斜切出血色带（已映射到 stack）
      "rule"  → 旧：竖条 + 细线（已映射到 badge）
    """
    try:
        from services import wechat_components as WC
    except Exception:
        WC = None

    if WC is not None:
        alias = {"skew": "stack", "rule": "badge"}
        v = alias.get(variant, variant)
        if v == "stack":
            return WC.head_stack(t, title, label=label, en=en)
        if v == "part":
            return WC.head_part(t, no, title, note=label)
        if v == "tag":
            return WC.head_tag(t, f"No.{no}" if no else "No.1", title)
        if v == "badge":
            return WC.head_badge(t, no, title, en)
        if v == "ghost":
            return WC.head_ghost(t, no, title, en)
        if v == "wave":
            return WC.head_wave(t, no, title, en)
    return _sec_head_legacy(t, no=no, title=title, en=en, variant=variant)


def _sec_head_legacy(t: dict, *, no: str, title: str, en: str = "",
                     variant: str = "skew") -> str:
    f = t["fs"]
    accent = t["accent"]
    if variant == "skew":
        clip = "polygon(0 12px,100% 0,100% calc(100% - 12px),0 100%)"
        fg = _best_fg(accent)
        return (
            f'<section style="margin:0 -{t["pad_x"]}px 0 0;">'
            f'<section style="background:{accent};clip-path:{clip};'
            f'-webkit-clip-path:{clip};padding:22px {t["pad_x"]+14}px;'
            f'display:flex;align-items:center;justify-content:space-between;">'
            f'<section>'
            f'<section style="font-size:{f["section_title"]}px;font-weight:600;'
            f'color:{fg};letter-spacing:1.5px;line-height:1.4;">{title}</section>'
            + (f'<section style="font-size:{f["section_en"]}px;color:{fg};'
               f'opacity:.72;letter-spacing:2px;margin-top:2px;">{en}</section>' if en else "")
            + f'</section>'
            f'<section style="font-size:{f["section_no"]}px;font-weight:900;color:{fg};'
            f'opacity:.28;line-height:.9;letter-spacing:-1px;">{no}</section>'
            f'</section></section>'
        )
    # rule 变体
    return (
        f'<section style="padding:0 {t["pad_x"]}px;">'
        f'<section style="display:flex;align-items:flex-start;">'
        f'<section style="flex:0 0 8px;width:8px;height:38px;background:{accent};'
        f'margin-right:14px;margin-top:4px;"></section>'
        f'<section style="flex:1;">'
        f'<section style="font-size:{f["section_no"]}px;font-weight:900;color:{accent};'
        f'opacity:.22;line-height:.9;letter-spacing:-1px;">{no}</section>'
        f'<section style="font-size:{f["section_title"]}px;font-weight:600;'
        f'color:{t["ink"]};letter-spacing:1.5px;line-height:1.4;">{title}</section>'
        + (f'<section style="font-size:{f["section_en"]}px;color:{t["muted"]};'
           f'letter-spacing:2px;margin-top:3px;">{en}</section>' if en else "")
        + f'</section></section>'
        f'<section style="height:1px;background:{t["accent2"]};'
        f'margin-top:{t["sp"]["inner"]}px;"></section></section>'
    )


def sec_body(t: dict, paras: list) -> str:
    """正文段落组：统一 15px / 行高 1.9 / 段距 20px。"""
    f, s = t["fs"], t["sp"]
    ps = "".join(
        f'<section style="font-size:{f["body"]}px;'
        f'line-height:{(t.get("lh") or {}).get("body", 1.9)};'
        f'letter-spacing:{(t.get("ls") or {}).get("body", 0.7)}px;color:{t["ink"]};'
        f'margin-bottom:{s["para"]}px;text-align:justify;">{p}</section>'
        for p in paras if p and p.strip()
    )
    return f'<section style="padding:{s["inner"]}px {t["pad_x"]}px 0;">{ps}</section>'


def sec_plate_quote(t: dict, plate: dict, text: str, *, who: str = "",
                    lines: list | None = None) -> str:
    """海报式引文：整段话压在一块深底上，左右出血。

    为什么用引文承载这块底，而不是章头：章头各家版面主题包**都有自己的画法**，
    在它上面再压一块等于两个头。引文不一样 —— 它本来就是"一段被单独拿出来
    的话"，给它一块牌子是最自然的，也不跟任何包打架。

    98 批：块上下各留 `fade` px 渐隐回纸色（深底 34、浅底 18），文字
    相应往里让 —— 让字落在实的芯里，不落在渐变上，否则反白对比度守不住。
    """
    s = t["sp"]
    ink = plate.get("ink") or t["ink"]
    muted = plate.get("muted") or ink
    acc = plate.get("accent") or t.get("accent", "")
    fd = int(plate.get("fade") or 0)
    pt, pb = 34 + max(0, fd - 16), 30 + max(0, fd - 16)
    body = "".join(
        f'<section style="font-size:17px;line-height:1.95;letter-spacing:.5px;'
        f'color:{ink};margin-bottom:10px;">{x}</section>' for x in (lines or [text]) if x)
    return (
        f'<section style="padding:{s["inner"]}px 0;">'
        f'<section style="{plate["decl"]}padding:{pt}px {t.get("pad_x", 20) + 8}px {pb}px;">'
        f'<section style="font-size:30px;line-height:.7;color:{acc};opacity:.55;'
        f'font-family:Georgia,serif;margin-bottom:8px;">“</section>'
        f'{body}'
        + (f'<section style="font-size:12px;color:{muted};text-align:right;'
           f'letter-spacing:1.5px;margin-top:6px;">— {who}</section>' if who else "")
        + '</section></section>'
    )



def sec_poster_band(t: dict, src: str, *, mt: int = 6, mb: int = 22) -> str:
    """海报带：一条通栏的图，**图里没有字**。

    第 97 批。把它当"墙"用，不当"底"用 —— 微信禁绝对定位，文字压图
    只能靠负 margin，那是拿版式赌兼容。图就是图，正文在它下面。
    """
    return (f'<section style="margin:{mt}px 0 {mb}px;padding:0;line-height:0;">'
            f'<img src="{src}" style="width:100%;display:block;"/></section>')


def sec_plate_head(t: dict, plate: dict, *, no: str, title: str, en: str = "",
                   kicker: str = "PART") -> str:
    """海报式章头：一块深底（或纸色块）压上去，左右出血，四周仍是纸色。

    和普通章头的区别不是"更好看"，是**它承认自己是一块**。普通章头是在
    纸面上写字，这一块是往纸上贴了一张海报 —— 用户说的"单纯一块儿用一下
    背景"。所以它有明确的位置，但**上下缘不切刀**：98 批给它加了羽化，
    深色块一刀切下去太突兀，渐变回纸色才像"压在纸上"而不是"贴了张色卡"。
    """
    s = t["sp"]
    f = t["fs"]
    pad = t.get("pad_x", 20)
    ink = plate.get("ink") or t["ink"]
    muted = plate.get("muted") or ink
    acc = plate.get("accent") or t.get("accent", "")
    tag = f'{kicker} {no}' if no else kicker
    fd = int(plate.get("fade") or 0)
    pt, pb = 30 + max(0, fd - 14), 32 + max(0, fd - 14)
    return (
        f'<section style="padding:{s["block"]}px 0 {s["inner"]}px;">'
        f'<section style="{plate["decl"]}padding:{pt}px {pad + 6}px {pb}px;">'
        f'<section style="display:flex;align-items:center;margin-bottom:14px;">'
        f'<section style="width:22px;height:2px;background:{acc};margin-right:10px;"></section>'
        f'<section style="font-size:{f["kicker"]}px;font-weight:700;letter-spacing:3px;'
        f'color:{muted};">{tag}</section>'
        f'</section>'
        f'<section style="font-size:{f["section_title"] + 4}px;font-weight:700;'
        f'color:{ink};letter-spacing:1.5px;line-height:1.45;">{title}</section>'
        + (f'<section style="font-size:{f["section_en"]}px;color:{muted};'
           f'letter-spacing:2.5px;margin-top:9px;text-transform:uppercase;">{en}</section>'
           if en else "")
        + '</section></section>'
    )


def sec_gallery(t: dict, imgs: list, pattern: str = "1-2") -> str:
    """图组：1 大 + 2 小（参考图从来不等分）。
    pattern "1-2" = 上面通栏 1 张，下面 2 张并排。
    """
    s = t["sp"]
    if not imgs:
        return ""
    if len(imgs) == 1:
        return (f'<section style="padding:{s["inner"]}px {t["pad_x"]}px;">'
                f'<img src="{imgs[0]}" style="width:100%;height:auto;display:block;"/>'
                f'</section>')
    big = imgs[0]
    rest = imgs[1:3]
    cells = "".join(
        f'<section style="flex:1 1 0;min-width:0;">'
        f'<img src="{u}" style="width:100%;height:auto;display:block;"/></section>'
        for u in rest
    )
    return (
        f'<section style="padding:{s["inner"]}px {t["pad_x"]}px;">'
        f'<img src="{big}" style="width:100%;height:auto;display:block;"/>'
        f'<section style="display:flex;gap:6px;margin-top:6px;">{cells}</section>'
        f'</section>'
    )


def sec_quote(t: dict, text: str, *, who: str = "") -> str:
    """引文：竖线 + 略大字号 + 落款右对齐。"""
    f, s = t["fs"], t["sp"]
    return (
        f'<section style="padding:{s["inner"]}px {t["pad_x"]}px;">'
        f'<section style="border-left:3px solid {t["accent"]};padding:4px 0 4px 18px;">'
        f'<section style="font-size:17px;line-height:1.95;color:{t["ink"]};'
        f'letter-spacing:.5px;">{text}</section>'
        + (f'<section style="font-size:12px;color:{t["muted"]};'
           f'text-align:right;margin-top:10px;letter-spacing:1px;">— {who}</section>' if who else "")
        + f'</section></section>'
    )


# ────────────────────────────────────────────────
# 真实素材装饰（第 62 批）
# 素材来自 11+13 篇公众号文章（含北科大材子风华），798 个可用件。
# 全部原样使用：不裁剪、不改色、不缩放（只在 img 上给显示高度）。
# ────────────────────────────────────────────────

def real_divider(t: dict, *, pick: dict | None = None, height: int = 16) -> str:
    """
    用**真实素材**做分隔线。

    ⚠️ 第 63 批修正（用户："一会儿这个风格，一会儿那个风格，能好看吗"）：
    原来这里每次调用都用随机 seed 独立取线，导致一篇里混着好几种风格。
    现在改成 **由调用方传入事先定好的一条**（pick），全篇共用一套。

    pick: 由 divider_set_plan() 预先分配好的某一条；不传则退回 CSS 版。
    """
    if not pick:
        return sec_divider(t, style="rule")
    try:
        from services import deco_library as _DL
        img = _DL.img_tag(pick, h=height,
                          style="display:inline-block;margin:0 auto;")
        return (f'<section style="padding:{t["sp"]["block"]}px {t["pad_x"]}px;'
                f'text-align:center;">{img}</section>')
    except Exception:
        return sec_divider(t, style="rule")


def real_ornament(t: dict, *, cat: str = "icon", seed: int = 0,
                  height: int = 22, align: str = "center") -> str:
    """
    在标题旁/段落间插一个真实素材点缀（星芒/叶子/飘带/手绘标）。

    align: center | left | right
    """
    try:
        from services import deco_library as _DL
        picks = _DL.pick(cat, 1, seed=seed)
        if not picks:
            return ""
        img = _DL.img_tag(picks[0], h=height)
        if align == "center":
            wrap = "text-align:center;"
            img = img.replace('style="', 'style="margin:0 auto;', 1)
        elif align == "right":
            wrap = "text-align:right;"
            img = img.replace('style="', 'style="margin-left:auto;', 1)
        else:
            wrap = "text-align:left;"
        return (f'<section style="padding:0 {t["pad_x"]}px;{wrap}">{img}</section>')
    except Exception:
        return ""


def sec_divider(t: dict, *, style: str = "rule") -> str:
    """分隔：极细线 + 中央小方块（不用花哨图形）。"""
    if style == "dots":
        return (f'<section style="padding:{t["sp"]["block"]}px {t["pad_x"]}px;'
                f'text-align:center;font-size:10px;color:{t["accent2"]};'
                f'letter-spacing:8px;">· · ·</section>')
    return (
        f'<section style="padding:{t["sp"]["block"]}px {t["pad_x"]}px;">'
        f'<section style="display:flex;align-items:center;">'
        f'<section style="flex:1;height:1px;background:{t["accent2"]};"></section>'
        f'<section style="width:5px;height:5px;background:{t["accent"]};'
        f'margin:0 10px;transform:rotate(45deg);"></section>'
        f'<section style="flex:1;height:1px;background:{t["accent2"]};"></section>'
        f'</section></section>'
    )


def sec_columns(t: dict, items: list) -> str:
    """
    多栏并列（2~3 栏）—— 用于部门/要点/对比。

    参考 B 篇的 "WRITE / SHOOT / ARCHIVE" 三栏就是这个。
    关键：栏与栏之间用**竖向细线**分隔，不用卡片框（框会显得笨重）。
    """
    f, s = t["fs"], t["sp"]
    items = items or []
    if not items:
        return ""
    n = len(items)
    cells = []
    for i, it in enumerate(items):
        sep = ""
        if i > 0:
            sep = (f'<section style="flex:0 0 1px;width:1px;'
                   f'background:{t["accent2"]};margin:0 10px;"></section>')
        cells.append(
            sep +
            f'<section style="flex:1 1 0;min-width:0;">'
            f'<section style="font-size:{f["caption"] + 1}px;font-weight:700;'
            f'color:{t["accent"]};letter-spacing:1.5px;margin-bottom:6px;">'
            f'{it.get("title","")}</section>'
            f'<section style="font-size:{f["caption"] + 1}px;color:{t["muted"]};'
            f'line-height:1.85;letter-spacing:.3px;">{it.get("text","")}</section>'
            f'</section>'
        )
    return (
        f'<section style="padding:{s["inner"]}px {t["pad_x"]}px;">'
        f'<section style="display:flex;align-items:flex-start;">{"".join(cells)}</section>'
        f'</section>'
    )


def sec_stats(t: dict, items: list) -> str:
    """
    数据条（2~4 个指标横排）。

    数字用大字号 + 主色，单位小字跟上，标签在最下面。
    背景用极浅的同色系，避免"白底裸数字"显得空。
    """
    f, s = t["fs"], t["sp"]
    items = items or []
    if not items:
        return ""
    cells = []
    for it in items:
        cells.append(
            f'<section style="flex:1 1 0;min-width:0;text-align:center;">'
            f'<section style="font-size:26px;font-weight:700;color:{t["accent"]};'
            f'line-height:1.1;letter-spacing:-.5px;">{it.get("value","")}'
            f'<span style="font-size:12px;font-weight:500;'
            f'margin-left:2px;">{it.get("unit","")}</span></section>'
            f'<section style="font-size:12px;color:{t["muted"]};'
            f'margin-top:6px;letter-spacing:.5px;">{it.get("label","")}</section>'
            f'</section>'
        )
    return (
        f'<section style="padding:{s["block"] - 4}px {t["pad_x"]}px;">'
        f'<section style="display:flex;align-items:flex-start;background:{t["accent2"]};'
        f'opacity:.999;padding:{s["inner"]}px 8px;border-radius:2px;">'
        f'{"".join(cells)}</section></section>'
    )


def sec_steps(t: dict, items: list) -> str:
    """
    步骤列表 —— 大序号 + 标题 + 说明，序号用描边圆圈（比实心块轻）。

    参考图里"招募流程/怎么加入"就用这种结构。
    """
    f, s = t["fs"], t["sp"]
    items = items or []
    rows = []
    for i, it in enumerate(items, 1):
        rows.append(
            f'<section style="display:flex;align-items:flex-start;'
            f'margin-bottom:{s["inner"] if i < len(items) else 0}px;">'
            f'<section style="flex:0 0 26px;width:26px;height:26px;'
            f'border:1px solid {t["accent"]};border-radius:50%;'
            f'text-align:center;line-height:24px;font-size:12px;'
            f'font-weight:700;color:{t["accent"]};margin-right:12px;">{i}</section>'
            f'<section style="flex:1;min-width:0;">'
            f'<section style="font-size:14px;font-weight:600;color:{t["ink"]};'
            f'line-height:1.6;letter-spacing:.5px;">{it.get("title","")}</section>'
            + (f'<section style="font-size:{f["caption"] + 1}px;color:{t["muted"]};'
               f'line-height:1.8;margin-top:2px;">{it.get("text","")}</section>'
               if it.get("text") else "")
            + '</section></section>'
        )
    return f'<section style="padding:{s["inner"]}px {t["pad_x"]}px;">{"".join(rows)}</section>'


def sec_note(t: dict, text: str) -> str:
    """提示条 —— 浅色底 + 左侧小标，用于"注：""提示："这类补充。"""
    f, s = t["fs"], t["sp"]
    if not text:
        return ""
    return (
        f'<section style="padding:0 {t["pad_x"]}px;margin:{s["tight"]}px 0;">'
        f'<section style="background:{t["accent2"]};padding:12px 14px;'
        f'border-radius:2px;font-size:{f["caption"] + 1}px;color:{t["muted"]};'
        f'line-height:1.85;letter-spacing:.3px;">{text}</section></section>'
    )


def sec_ending(t: dict, *, title: str, body: str = "", sign: str = "") -> str:
    """结尾：出血深色块 + 大标题 + 落款；最后一条出血水印。"""
    f, s = t["fs"], t["sp"]
    fg = _best_fg(t["accent"])
    # 落款可能很长（"出品丨… / 文案丨… / 责编丨…"），一行挤在色块里会糊成一片。
    # 按 " / " 拆行，每行一项 —— 这也是原始推文的排法。
    sl = [x.strip() for x in (sign or "").replace("\n", " ").replace("　", " ")
          .split(" / ") if x.strip()]
    # 署名常常是一长串"公众号名 出品丨… 资料来源丨… 文案丨… 视觉丨…"。
    # 按"标签丨内容"切（名字里的空格不分家）：`责编丨赵君晗 吴奕辰 于旗` 是一项。
    # 之前按空格每两个词一切，会把"吴奕辰"从"责编"那行切走、单独成行。
    _rows = []
    for it in sl:
        for piece in re.split(r"\s+(?=[^\s丨]{1,8}丨)", it):
            piece = piece.strip()
            if piece and piece not in _rows:      # 顺带去重（公众号名常被写两遍）
                _rows.append(piece)
    sl = _rows
    # 太短的行两两合并，否则 7 行落款又高又碎
    if len(sl) >= 5:
        sl = ["　".join(sl[i:i + 2]) for i in range(0, len(sl), 2)]
    if len(sl) > 1:
        sign_html = "".join(
            f'<section style="font-size:10px;color:{fg};opacity:.62;'
            f'letter-spacing:1px;line-height:2;word-break:break-word;">{x}</section>'
            for x in sl)
        sign_html = (f'<section style="margin-top:{s["inner"]}px;'
                     f'text-align:center;">{sign_html}</section>')
    else:
        sign_html = (f'<section style="font-size:12px;color:{fg};opacity:.6;'
                     f'letter-spacing:1px;margin-top:{s["inner"]}px;'
                     f'word-break:break-word;">{sign}</section>'
                     if sign else "")
    # ★ 出血块的水平 padding 必须**大于**出血量：
    #   出血 18px、padding 也 18px 时，内容宽正好等于画板宽 640，
    #   长落款（出品丨… 文案丨… 责编丨…）一行排满就会顶出画板被裁。
    #   多给 12px 安全边，落款再长也只会在块内换行。
    px = t["pad_x"] + 24
    return (
        f'<section style="margin:0 -{t["pad_x"]}px;background:{t["accent"]};'
        f'padding:{s["block"]}px {px}px;text-align:center;">'
        f'<section style="font-size:20px;font-weight:600;color:{fg};'
        f'letter-spacing:3px;">{title}</section>'
        + (f'<section style="font-size:12px;color:{fg};opacity:.75;'
           f'letter-spacing:2px;margin-top:10px;line-height:1.9;">{body}</section>' if body else "")
        + sign_html
        + '</section>'
    )


def _best_fg(bg: str) -> str:
    """在给定底色上选黑/白。"""
    h = bg.lstrip("#")
    if len(h) == 3:
        h = "".join(c*2 for c in h)
    try:
        r, g, b = int(h[0:2],16), int(h[2:4],16), int(h[4:6],16)
    except ValueError:
        return "#FFFFFF"
    def lin(c):
        c = c/255
        return c/12.92 if c <= 0.03928 else ((c+0.055)/1.055)**2.4
    L = 0.2126*lin(r) + 0.7152*lin(g) + 0.0722*lin(b)
    return "#FFFFFF" if L < 0.42 else "#141414"


# ────────────────────────────────────────────────
# 四、骨架 → HTML（确定性渲染，AI 只负责选结构和填字）
# ────────────────────────────────────────────────

def render(plan: dict, t: dict, deco: str = "auto", seed: int = 0) -> tuple[str, dict]:
    """
    plan = {
      "kicker": "A LETTER TO YOU",
      "title": "文章主标题",
      "sub": "一句话副标",
      "meta": "2026 · 第 12 期",
      "ghost": "HAPPY",
      "toc": [{"no":"01","title":"..."}],
      "sections": [
         {"no":"01","title":"...","en":"...","head":"skew",
          "blocks":[
            {"type":"body","paras":["...","..."]},
            {"type":"gallery","imgs":["url1","url2","url3"],"pattern":"1-2"},
            {"type":"quote","text":"...","who":"..."},
            {"type":"divider","style":"rule"}
          ]}
      ],
      "ending": {"title":"...","body":"...","sign":"..."},
      "watermark": "AUTUMN"
    }

    deco: 装饰强度
      "none"  → 纯骨架，不加任何素材（最快、最稳）
      "auto"  → 章节头旁点 1 个装饰 + 分隔线用真实素材（默认）
      "rich"  → 每个章节头都配装饰、每条分隔都用真实素材、结尾加点缀

    返回 (html, stats)
    """
    parts, stats = [], {"sections": 0, "blocks": 0, "imgs": 0, "chars": 0}

    # 组件库（第 64 批）：整套视觉语汇都在这里，骨架只负责"摆位"
    try:
        from services import wechat_components as WC
    except Exception:
        WC = None

    # 整篇底色是不是"有色"的 —— 封面/正文块/结构线都要按这个分叉，先算一次
    try:
        from services import deco_pattern as _DP0
        t["_tinted"] = _DP0.is_tinted(t.get("bg", "#FFFFFF"))
    except Exception:
        t["_tinted"] = False

    # ★ 全篇分割线方案：一开始就定死一套（同风格 + 同色系），
    #   后面所有分隔都从这套里按顺序取，绝不各自随机 —— 这是"统一"的机制保证。
    div_plan, div_i, div_style = [], 0, "css"
    if deco in ("auto", "rich"):
        try:
            from services import deco_library as _DL
            # ★ 第 73 批：全篇只留 2 种线（主 + 备），按 [主,主,主,备] 循环。
            #   原来是套内取 6 条轮换 —— 一篇里 6 种分割线，读者一眼就看出乱。
            #   用户口径："最多两种到三种到顶，四五种就很难看。"
            div_plan = _DL.divider_sequence(seed, main_n=3, alt_n=1)
            _st = _DL.pick_divider_set(seed)
            div_style = _st.get("style", "css")
        except Exception:
            div_plan = []

    # ★ 全篇点缀图标也定死一个（用户："一会儿这个风格一会儿那个"）
    #   章节头下面挂的图标如果每条都换，比不挂还乱。
    orn_pick = None
    if deco in ("auto", "rich"):
        try:
            from services import deco_library as _DL
            _or = _DL.pick("icon", 1, seed=seed)
            orn_pick = _or[0] if _or else None
        except Exception:
            orn_pick = None

    def _orn(height: int = 20) -> str:
        """章节头下的小点缀：**全篇同一种**，但"哪一种"按篇换（第 85 批）。

        以前全篇固定用素材库里那个图标 —— 篇篇一样，自然显得"单一"。
        现在 variety 按 seed 给这套篇定一个花纹口（叶簇/如意/小花/散点/花枝/
        素材图标），同一篇里仍然只出现一种 —— 统一靠"同一套"，多样靠"换套"。
        """
        kind = str(plan.get("_ornament") or "").strip()
        if kind and kind != "asset":
            try:
                from services import deco_pattern as _DP
                c = (WC.dd(t).c if WC else t.get("accent", ""))
                if kind == "sprig":
                    f = _DP.sprig(c, n=3, scale=.85)
                elif kind == "ruyi":
                    f = _DP.ruyi(c, size=.9, alpha=.5)
                elif kind == "flower":
                    f = _DP.flower(c, size=.95)
                elif kind == "dots":
                    f = _DP.dot_sprinkle(c, n=5, size=3, alpha=.55)
                elif kind == "row":
                    f = _DP.ornament_row(c)
                else:
                    f = ""
                if f:
                    return (f'<section style="padding:10px {t["pad_x"]}px 0;'
                            f'text-align:center;line-height:0;">{f}</section>')
            except Exception:
                pass
        if not orn_pick:
            return ""
        try:
            from services import deco_library as _DL
            img = _DL.img_tag(orn_pick, h=height,
                              style="margin:0 auto;")
            return (f'<section style="padding:10px {t["pad_x"]}px 0;'
                    f'text-align:center;">{img}</section>')
        except Exception:
            return ""

    def _next_div(height: int = 16) -> str:
        nonlocal div_i
        # 版面主题包（86 批）：每套包有自己的分隔语汇（撕纸/短条/花枝/虚线），
        # 一律套素材库那套线就白换版了。
        if div_plan is not None and (_pack or "classic") != "classic":
            try:
                from services import layout_pack as _LPk
                _d = _LPk.divider(_pack, t, seed)
                if _d:
                    return _d
            except Exception:
                pass
        if not div_plan:
            return sec_divider(t, style="rule")
        pick = div_plan[div_i % len(div_plan)]
        div_i += 1
        return real_divider(t, pick=pick, height=height)

    # 版面主题包（85 批）：封面貌由包决定；包的封面返回空串才落回经典封面。
    _pack = t.get("_pack") or "classic"
    _pk_cover = ""
    if WC and _pack != "classic":
        try:
            from services import layout_pack as _LP
            _pk_cover = _LP.cover(_pack, t, plan)
        except Exception:
            _pk_cover = ""

    # 封面（clean=只有大标题 / report=带刊头）
    if _pk_cover:
        parts.append(_pk_cover)
    elif WC and plan.get("cover_style","clean") == "clean":
        parts.append(WC.cover(t, plan.get("title",""),
                              kicker=plan.get("kicker",""),
                              sub=plan.get("sub",""),
                              ghost=plan.get("ghost",""),
                              meta=plan.get("meta",""),
                              deco="branch" if t.get("_tinted") else ""))
    else:
        parts.append(sec_cover(t, title=plan.get("title",""),
                               sub=plan.get("sub",""),
                               ghost=plan.get("ghost",""),
                               kicker=plan.get("kicker",""),
                               meta=plan.get("meta",""),
                               style=plan.get("cover_style","clean")))

    # 海报带（97 批）在**第一章之后**插入，见下面的循环收尾 —— 它和深底章头
    # 都是深色的，紧挨着就成了两块黑板。

    # 目录：**默认不做**（第 67 批，用户："一般来说前面都不加目录的"）。
    # 只有原文自己就带"目录/分节目录"、或报告类要求目录时才显式打开：
    #   toc_pos: "none"（默认）/ "top"（报告类）/ "after_first"
    toc_html = ((WC.toc(t, plan["toc"]) if WC else sec_toc(t, plan["toc"]))
                if plan.get("toc") else "")
    toc_pos = plan.get("toc_pos", "none")
    if toc_pos == "none":
        toc_html = ""
    if toc_html and toc_pos == "top":
        parts.append(toc_html)
        toc_html = ""

    # 章节
    toc_done = not toc_html
    last_was_div = False

    _plate_used = False
    # 有引文就让引文承载这块底（更自然，也不跟版面主题包抢章头）
    _has_quote = any(b.get("type") == "quote"
                     for _s in plan.get("sections") or []
                     for b in (_s.get("blocks") or []))
    for sec in plan.get("sections", []):
        last_was_div = False
        stats["sections"] += 1
        # 海报块只用**一处**（M2：局部就是局部）。默认给第一章 ——
        # 开篇那一块最该"抓眼睛"，后面每章都来一块就成了页眉。
        _pl = t.get("_plate") or {}
        # 首章用招贴、其余章回常规 —— 全篇仍然只有一块，系统没被破坏。
        if _pl and not _plate_used and not _has_quote:
            _plate_used = True
            parts.append(sec_plate_head(t, _pl, no=sec.get("no", ""),
                                        title=sec.get("title", ""),
                                        en=sec.get("en", "")))
            _skip_head = True      # 章头已经画过，跳过下面那套
        else:
            _skip_head = False
        _hero = bool(sec.get("_hero"))
        _hero_at = len(parts)
        _pk_head = ""
        if WC and _pack != "classic":
            try:
                from services import layout_pack as _LP
                _pk_head = _LP.head(_pack, t, sec, plan)
            except Exception:
                _pk_head = ""
        if _skip_head:
            pass
        elif _pk_head:
            # 版面主题包自带的章节头（杂志大编号/笔刷/竖线），不再叠皮肤章头
            parts.append(_pk_head)
        elif WC and t.get("_head_family"):
            # 第 74 批 B 批：杂志章头家族（幽灵字/浅色胶囊/汉字编号），
            # 对标 5 张长图里重复出现的章头。整篇只用一个家族。
            parts.append(WC.head_magazine(
                t, sec.get("no", ""), sec.get("title", ""), sec.get("en", ""),
                family=t["_head_family"],
                # 章头与封面用同一个英文词（参考 D 篇封面/章头都是 WINTER）
                ghost=(plan.get("ghost") or plan.get("watermark") or "PART"),
                right=(plan.get("meta") or "")))
        else:
            parts.append(sec_head(t, no=sec.get("no",""), title=sec.get("title",""),
                                  en=sec.get("en",""),
                                  # 皮肤定的章节头优先（全篇一种）；没皮肤才看章节自己填的
                                  variant=(t.get("_head") or sec.get("head") or "wave"),
                                  label=sec.get("label","")))
        # 章级外框只包 blocks，不包章头（对标 A 篇：编号条在框外，框内是正文+图）
        frame_from = len(parts)
        if _pack != "classic":
            # 包自带花纹（叶簇/花枝/散点），全篇同一种
            try:
                from services import layout_pack as _LP
                parts.append(_LP.ornament(_pack, t, seed))
            except Exception:
                pass
        elif deco in ("auto", "rich"):
            # 章节头下的小点缀：全篇同一个图标（不再每条换）
            parts.append(_orn(height=20))
        elif t.get("_tinted"):
            # 第 67 批：浅色底 + 代码画花纹的风格，章节头下面挂一条"花枝"，
            # 全篇同一套（点-叶-花-叶-点），不是每章换一种。
            try:
                from services import deco_pattern as _DP
                parts.append(_DP.ornament_row(t.get("accent", "")))
            except Exception:
                pass
        for blk in sec.get("blocks", []):
            stats["blocks"] += 1
            last_was_div = False      # 每块重置，章末只认"最后一块真是分隔线"
            ty = blk.get("type")
            if ty == "body":
                paras = blk.get("paras") or []
                stats["chars"] += sum(len(p) for p in paras)
                # 正文层三种（细线白卡/色条卡/竖线卡），由 variety 按章轮换；
                # 以前写死 tone=0，三章就是三张一模一样的卡 —— 用户说的"单一"。
                try:
                    _tone = int(blk.get("_tone", sec.get("_tone", 0)) or 0) % 3
                except Exception:
                    _tone = 0
                _pk_body = ""
                if WC and _pack != "classic":
                    try:
                        from services import layout_pack as _LP
                        _pk_body = _LP.body(_pack, t, paras,
                                            lead=bool(blk.get("_lead")))
                    except Exception:
                        _pk_body = ""
                parts.append(_pk_body or (WC.body_card(
                    t, paras, tone=_tone, deco=blk.get("deco",""),
                    lead=bool(blk.get("_lead"))) if WC else sec_body(t, paras)))
                # 第一段正文之后放目录（toc_pos=after_first）
                if not toc_done:
                    parts.append(toc_html)
                    toc_done = True
            elif ty == "gallery":
                imgs = blk.get("imgs") or []
                stats["imgs"] += len(imgs)
                if WC and imgs:
                    pat = blk.get("pattern") or ("bleed" if len(imgs) == 1 else "")
                    parts.append(WC.gallery(t, imgs, pattern=pat,
                                            cap=blk.get("cap") or ""))
                else:
                    parts.append(sec_gallery(t, imgs, pattern=blk.get("pattern","1-2")))
            elif ty == "quote":
                if _pl and not _plate_used:
                    _plate_used = True
                    parts.append(sec_plate_quote(
                        t, _pl, blk.get("text", ""), who=blk.get("who", ""),
                        lines=blk.get("lines") or None))
                elif WC:
                    lines = blk.get("lines") or []
                    if lines:
                        parts.append(WC.quote_blob(t, blk.get("title") or blk.get("who",""),
                                                   lines, tone=(blk.get("tone") or "")))
                    else:
                        parts.append(WC.quote_blob(t, blk.get("who","") or "　",
                                                   [blk.get("text","")],
                                                   tone=(blk.get("tone") or "")))
                else:
                    parts.append(sec_quote(t, blk.get("text",""), who=blk.get("who","")))
            elif ty == "timeline" and WC:
                items = blk.get("items") or []
                stats["imgs"] += sum(1 for it in items
                                     if isinstance(it, dict) and it.get("img"))
                parts.append(WC.timeline(t, items))
            elif ty == "divider":
                if deco in ("auto", "rich"):
                    parts.append(_next_div(height=16 if deco == "auto" else 20))
                else:
                    parts.append(WC.divider(t, blk.get("style", "wave"))
                                 if WC else sec_divider(t, style=blk.get("style","rule")))
                last_was_div = True
            elif ty == "columns":
                parts.append(sec_columns(t, blk.get("items") or []))
            elif ty == "stats":
                parts.append(WC.stat_band(t, blk.get("items") or [])
                             if WC else sec_stats(t, blk.get("items") or []))
            elif ty == "steps":
                parts.append(WC.steps_pill(t, blk.get("items") or [])
                             if WC else sec_steps(t, blk.get("items") or []))
            elif ty == "note":
                parts.append(WC.note_tip(t, blk.get("text",""))
                             if WC else sec_note(t, blk.get("text","")))
            elif ty == "pill" and WC:
                parts.append('<section style="padding:10px %dpx;text-align:center;">%s'
                             '</section>' % (t["pad_x"],
                                             WC.pill(t, blk.get("text",""), blk.get("sub",""))))
            elif ty == "raw":
                # 兜底：允许个别自定义块，但**不鼓励**
                parts.append(blk.get("html",""))
        if not toc_done:
            parts.append(toc_html)
            toc_done = True
        # 章末正好是一条分隔线 → 它和下一个章节头挨着，两条线夹一层留白，很难看。
        # 直接把这条"章末线"撤掉，让章节头自己去分隔。
        if last_was_div and parts:
            parts.pop()
            last_was_div = False

        # 第 75 批：把整章 blocks 套进一条发丝线外框（章头留在外面）。
        # 必须在章末线处理之后、补分隔线之前 —— 否则框会多包一条线。
        if WC and t.get("_section_frame") and len(parts) > frame_from:
            parts[frame_from:] = [WC.section_frame(t, "".join(parts[frame_from:]))]
        if stats["sections"] == 1 and t.get("_plate_poster"):
            # 海报带必须在**外框收口之后**插：塞在框里就成了一张"卡片里的图"，
            # 出了框才是通栏的一堵墙。位置选在第一章末 —— 读者刚读完开篇，
            # 这里正好是翻页的地方。
            parts.append(sec_poster_band(t, t["_plate_poster"], mt=18, mb=26))

        # 整幅框式章（第 85 批）：连章头一起框，做一次"翻页"断点。全篇至多一处。
        if WC and _hero and len(parts) > _hero_at:
            parts[_hero_at:] = [WC.hero_frame(t, "".join(parts[_hero_at:]))]

        if last_was_div:
            # 上一块已经是分隔线：不再补，且章末**已经有线**了
            last_was_div = True
        elif deco in ("auto", "rich"):
            parts.append(_next_div(height=16))
            last_was_div = True
        elif sec.get("head", "wave") in ("wave", "badge"):
            # 章节头自带"声波 + 两侧长线"，章末再来一条就是两条线夹着一点内容。
            # 这种情况留白收章，让下一个章节头自己去分隔。
            last_was_div = False
        else:
            parts.append(WC.divider(t, "wave") if WC else sec_divider(t, style="rule"))
            last_was_div = True

    # 结尾
    if plan.get("ending"):
        e = plan["ending"]
        # 有二维码就放真码，没有就放空位 —— 但只要是"关注区"就一定要出现，
        # 否则用户会漏掉结尾这块（参考图里几乎每篇结尾都有二维码框）。
        if WC and (e.get("qr") or e.get("name") or e.get("wechat")
                   or e.get("weibo") or e.get("var")):
            # 带二维码的关注区（参考图里最常见的一种结尾）
            parts.append(WC.ending_qr(t, qr=e.get("qr",""),
                                      name=e.get("name", ""),
                                      wechat=e.get("wechat",""),
                                      weibo=e.get("weibo",""),
                                      word=e.get("word",""),
                                      hint=e.get("hint","点击蓝字 · 关注我们"),
                                      variant=e.get("var","tape"),
                                      with_divider=not last_was_div))
            if e.get("title") or e.get("body"):
                parts.append(sec_ending(t, title=e.get("title",""),
                                        body=e.get("body",""), sign=e.get("sign","")))
        else:
            parts.append(sec_ending(t, title=e.get("title",""), body=e.get("body",""),
                                    sign=e.get("sign","")))

    # 素材署名（86 批）：用到 CC-BY 的矢量件时，文末补一行小字。
    # 不是装饰，是许可要求 —— 删掉会侵权，所以放在 watermark 之前固定位置。
    if _pack != "classic":
        try:
            from services import layout_pack as _LPc
            _cr = _LPc.credit(t)
            if _cr:
                parts.append(_cr)
        except Exception:
            pass

    # 结尾点缀（rich 才加，避免每篇都一样）
    if deco == "rich":
        parts.append(real_ornament(t, cat="shape", seed=7, height=40))

    # 出血水印（底部收尾的一行大字）
    if plan.get("watermark"):
        wm = plan["watermark"]
        parts.append(
            f'<section style="margin:0 -{t["pad_x"]}px;overflow:hidden;'
            f'padding:10px 0 18px {t["pad_x"]}px;display:flex;align-items:center;" '
            f'aria-hidden="true">'
            f'<section style="font-size:42px;font-style:italic;font-weight:900;'
            f'color:{t["accent"]};opacity:.14;white-space:nowrap;line-height:1.2;'
            f'letter-spacing:1px;">{wm}</section></section>'
        )

    # 外层：底色 + 底纹 + 内容区宽度
    # ★ 第 67 批：原文那种"整篇浅蓝底 + 极淡花纹"就是这一层。
    #   花纹全部由 deco_pattern 用 CSS 画（不产生图片文件，微信不会剥渐变）。
    sheet = f'background:{t["bg"]};padding:0;'
    if t.get("_bg_css"):
        # 第 95 批：底色由 bg_rules 统一决定（纯白 或 多色晕染）。
        # 它带着自己的 background-image，不能再让 sheet_style 叠一层纹理 ——
        # 晕染底上再铺网点，就成了"渐变 + 花纹"两套语言。
        sheet = t["_bg_css"]
    else:
        try:
            from services import deco_pattern as _DP
            sheet = _DP.sheet_style(t["bg"], t.get("accent",""),
                                    texture=t.get("pattern",""),
                                    strength=t.get("pattern_strength", 1.0))
        except Exception:
            pass
    html = f'<section style="{sheet}">' + "".join(parts) + '</section>'
    stats["divider_style"] = div_style
    stats["divider_used"] = div_i
    return html, stats


# ────────────────────────────────────────────────
# 五、一致性自检：同类元素是不是只有一种画法
# ────────────────────────────────────────────────

def audit_consistency(html: str) -> dict:
    """
    检查"同一角色是否出现多种样式"——这正是"看着乱"的量化指标。

    关键：角色必须按**结构位置**判，不能按文字长度猜。
    之前用"文字<=10字 = 短标题"的粗略规则，把章节标题/目录条目/正文小标
    混成一个角色，导致评分失真（4.0 但其实很统一）。
    """
    import re as _re

    rows = []
    for m in _re.finditer(r'<(section|p|span|h[1-6]) style="([^"]{0,500})"[^>]*>([^<]{0,60})', html):
        st, txt = m.group(2), m.group(3).strip()
        if not txt:
            continue
        # 图片占位框里的文案（"此处插入图片"、"+""、尺寸建议）不是排版角色：
        # 用户插好真图后整块会被删掉，把它算进"正文一致性"只会让指标虚高。
        if _re.match(r"^(\+|此处插入图片|图片 ?\d+|公众号二维码|（图注）|建议 [\d\s]+×\s*\d+)$", txt):
            continue
        fs = _re.search(r"font-size\s*:\s*(\d+(?:\.\d+)?)px", st)
        fw = _re.search(r"font-weight\s*:\s*(\d+)", st)
        col = _re.search(r"color\s*:\s*(#[0-9A-Fa-f]{3,6})", st)
        rows.append({
            "txt": txt,
            "pre": html[max(0, m.start()-160):m.start()],   # 前置上下文，用于判角色
            "style": st,
            "fs": float(fs.group(1)) if fs else None,
            "fw": fw.group(1) if fw else "400",
            "color": (col.group(1) or "").upper() if col else "",
        })

    def role(r):
        t, pre, st = r["txt"], r["pre"], r["style"]
        fs, fw = (r["fs"] or 0), int(r["fw"])
        # ── 与组件库对齐的通用角色规则（不依赖谁生成的 HTML）──
        if "writing-mode" in st:
            return "竖排字"
        if "border-radius:50%" in st and fs <= 14:
            return "圆编号"
        if _re.search(r"letter-spacing:\s*[345]px", st) and fs <= 12:
            return "西文小标"
        if fs >= 40:
            return "水印大字"
        if fs >= 22:
            return "大数字"
        if fs >= 18 and fw >= 600 and not _re.fullmatch(r"0?\d{1,2}", t):
            return "章节标题"
        if "text-align:center" in st and fs and 14 <= fs <= 17:
            return "引文行"
        # 章节头：紧跟在 clip-path 色带或"竖条"里，且字号 >= 18
        if "clip-path" in pre or "polygon(" in pre:
            return "章节标题"
        if _re.fullmatch(r"0?\d{1,2}", t):
            # 大号序号（>=32）
            if (r["fs"] or 0) >= 32:
                return "章节大序号"
            return "目录序号"
        # 目录条目：前面有 border-bottom 的行
        if "border-bottom" in pre and (r["fs"] or 0) <= 16:
            return "目录条目"
        if _re.fullmatch(r"[A-Za-z0-9\s·&/\.\-—]{2,40}", t):
            return "西文小标"
        if (r["fs"] or 0) >= 17 or "border-left" in r["style"]:
            return "正文强调"
        if (r["fs"] or 0) <= 10:
            return "微字"
        if (r["fs"] or 0) <= 12:
            return "辅助小字"
        # 正文按字号分档：15 是主档，13/14 是卡片内正文。
        # 层级不同本来就不是同一角色，混在一起统计只会制造假警报。
        if (r["fs"] or 0) >= 15:
            return "正文·主"
        return "正文·次"

    groups = {}
    for r in rows:
        if r["fs"] is None:
            continue
        groups.setdefault(role(r), []).append(r)

    report = {}
    for k, items in groups.items():
        combos = {(i["fs"], i["fw"], i["color"]) for i in items}
        report[k] = {"count": len(items), "variants": len(combos),
                     "styles": sorted(combos, key=lambda x: -x[0])[:6]}

    # 统一度 = 每种角色平均变体数（1.0 = 完美统一）
    if not report:
        report["_score"] = 0.0
        return report
    report["_score"] = round(sum(v["variants"] for v in report.values()) / len(report), 2)
    # 与角色无关的"经济度"：全篇到底用了几档字号、几种文字色。
    # 第 64 批起组件变多，角色分口径会漂，这两个数才是稳定的横向指标。
    report["_fs_styles"] = len({r["fs"] for r in rows if r["fs"]})
    report["_color_styles"] = len({r["color"] for r in rows if r["color"]})
    report["_worst"] = max(report.items(), key=lambda kv: 0 if kv[0].startswith("_") else kv[1]["variants"])[0]
    return report
