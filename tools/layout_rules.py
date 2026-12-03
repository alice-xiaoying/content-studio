# -*- coding: utf-8 -*-
"""排版规则（第 92 批起，93 批扩到 24 条）—— 把"教程里的原则"变成**能算的数**。

用户的原话是"去找找看有没有排版的教程、好看的规则，然后用这些规则做推文"。
所以这个文件不是审美偏好表，每条规则都有出处，且都能对一个具体数字报"过了/没过"。

规则分层
--------
cover  封面（一张位图）：层级、留白、出血、安全边距、重心、画法统一、标题带、配重
text   正文（HTML）：行长、行高、字阶梯、段距、对齐、颜色数、标题归属
grid   网格与节奏：4/8pt 间距网格、段距一致性、基线节奏、跳跃率、段落节奏、中文标点

出处
----
C  Robin Williams《写给大家看的设计书》CRAP 四原则（亲密性/对齐/重复/对比）
G  《设计入门教室·版式的基本知识》：版心率、跳跃率、三分法、黄金比、出血
T  Web typography 通行参数：45–90 字符/行（Butterick）= 中文 20–35 字；
   正文行高 1.2–1.45 倍（西文）/ 1.7–1.9（中文笔画密，同一条原则的本地化）；
   标题行高 1.1–1.3；字阶比 1.2–1.333；**段距与首行缩进二选一**（Butterick）
S  8pt 网格 / 四层间距（Marc Andrew《8pt grid》，RAR 间距系统）：
   间距只从 4/8/16/24/32/48 里取；外层的空永远大于内层（格式塔·接近性）
Z  中文 / 公众号实测参数（13–15px 正文、行高 20–26px、段距=行高+5~8、
   字距 1–1.5px、页边距 8–16px）；半角标点不入中文句
W  WCAG 2.2：正文对比度 ≥4.5:1，大字（≥24px 或 ≥18.66px 粗体）≥3:1
详见 docs/排版规则.md（带链接与解释）。

一条原则 -> 一到两个可测量的量。测不了的（"大气""高级感"）不写进来，
因为写进来也只能靠我编一个分数，那比不检查更坏。
"""
from __future__ import annotations

import re

# ── 规则表 ──────────────────────────────────────────────────────
RULES = {
    # 封面
    "C1": {"group": "cover", "name": "主次对比",
           "why": "两个元素不一样，就让它彻底不一样；弱对比等于没对比（C·对比）",
           "limit": "主标题字号 / 副标字号 ≥ 1.6"},
    "C2": {"group": "cover", "name": "留白率",
           "why": "留白不是浪费，是让版面呼吸；但空到没有呼应就是没排（G·版心率）",
           "limit": "画面空白 15%–58%（按构图给区间）"},
    "C3": {"group": "cover", "name": "出血",
           "why": "有一件东西伸出画框，画面才有“外面”（G·出血设置）",
           "limit": "≥1 件物件触到画框边"},
    "C4": {"group": "cover", "name": "文字安全边距",
           "why": "字贴边就是没排；边距是版心的边界（G·边距）",
           "limit": "文字框四边距 ≥ 3.5% 画宽"},
    "C5": {"group": "cover", "name": "主次尺度",
           "why": "主要元素至少比次要大 50%，差一点看起来像失误（C·对比）",
           "limit": "最大件 / 中位件 ≥ 1.45"},
    "C6": {"group": "cover", "name": "视觉重心",
           "why": "重心落在三分线附近，画面才'站得住'（G·三分法）",
           "limit": "质心落在三分网格的交叉带内（容差 10% 画宽）"},
    "C7": {"group": "cover", "name": "画法统一",
           "why": "重复建立'同一套东西'的认知；混画法像三家店的货（C·重复）",
           "limit": "同一张封面只用 1 种画法（单色稿可全篇一种）"},
    "C8": {"group": "cover", "name": "标题在视线起点",
           "why": "Z 型动线：眼睛先落左上、再横扫（Z·动线）。标题掉到下半部，"
                  "读者要先'爬'过整张图才看到题目",
           "limit": "标题顶边落在画面上 4%–55%；不得压到画框顶"},
    "C9": {"group": "cover", "name": "左右配重",
           "why": "两边墨量差太多，画面会'倒'；单侧构图另有支点，不在此列"
                  "（G·均衡）",
           "limit": "左右两侧不透明像素比 ≤ 2.6（单侧构图豁免）"},
    "C10": {"group": "cover", "name": "底边完整",
            "why": "封面下方直接接正文，被切断的物件像'没画完'；出血只向上/左/右"
                   "（G·出血设置 + 装订边）",
            "limit": "0 件物件跨过画框底边"},
    # 正文
    "T1": {"group": "text", "name": "行长",
           "why": "45–75 字符/行最舒服，中文约 20–35 字；40 字是手机端可读上限（T）",
           "limit": "中文每行 18–43 字（25–35 最舒服）"},
    "T2": {"group": "text", "name": "行高",
           "why": "中文笔画密，行距要比西文大；1.2 会让上下行黏住（T）",
           "limit": "正文 1.55–2.15；标题 1.10–1.40"},
    "T3": {"group": "text", "name": "字阶",
           "why": "一页上的字号档数越多越乱；相邻档要拉开才叫层级（T·type scale）",
           "limit": "≤10 档（差 1px 算同档）；相邻档比 ≥1.10"},
    "T4": {"group": "text", "name": "段距",
           "why": "段距大于行距才有'分段'，小于行距就等于没分段（C·亲密性）",
           "limit": "段间距 ≤ 2.2 倍行距"},
    "T5": {"group": "text", "name": "主对齐",
           "why": "一页只用一种主导对齐；混用是'看起来乱'的头号元凶（C·对齐）",
           "limit": "正文只用 1 种对齐方式"},
    "T6": {"group": "text", "name": "颜色数",
           "why": "强调色越少越有力；到处强调等于没有强调（C·对比）",
           "limit": "非中性色 ≤3 个色相（同色相深浅算一个）"},
    "T7": {"group": "text", "name": "标题归属",
           "why": "标题离下一段要比离上一段近，否则读者不知道它管哪一段（C·亲密性）",
           "limit": "标题上间距 ≥ 下间距 × 1.4"},
    "T8": {"group": "text", "name": "段距与缩进二选一",
           "why": "首行缩进和空行都是'分段'的信号，两个一起用是重复；"
                  "而两者都没有，段落就粘成一坨（T·Butterick）",
           "limit": "有缩进则段距 ≈0；无缩进则段距 ≥ 0.45 × 行高"},
    "T9": {"group": "text", "name": "跳跃率",
           "why": "版面最大字 / 正文字 = 跳跃率。太小没气势，太大像海报贴字"
                  "（G·跳跃率 3–5 倍）",
           "limit": "最大字号 / 正文字号 2.2–6.5"},
    "T10": {"group": "grid", "name": "段落节奏",
            "why": "手机屏一段超过 6 行就成一堵墙，读者会滑走；长短段交错才有呼吸"
                   "（Z·公众号阅读实测）",
            "limit": "单段 ≤260 字；>180 字的段 ≤25%；平均段长 25–200 字"},
    "T12": {"group": "text", "name": "小标题统一",
            "why": "同级别的标题必须长一样 —— 大小/粗细/颜色/装饰只要有一项不同，"
                   "读者就会以为它低一级或高一级（C·重复 = 一致性）",
            "limit": "同一字号的小标题只允许 1 套（字重 + 颜色）"},
    "S1": {"group": "grid", "name": "间距网格",
           "why": "间距不是'看着办'，是从一套数字里选：4 的倍数在任何倍率下都是"
                  "整像素，17 和 20 分不出、16 和 24 一眼分得清（S·8pt 网格）",
           "limit": "纵向 margin 为 4 的倍数（≤3px 微调、负值叠压除外）"},
    "S2": {"group": "grid", "name": "段距一致",
           "why": "同一层级的段落，段距必须长一样；两三个数值混用说明每块随手写"
                  "（C·重复 = S·间距档）",
           "limit": "正文段距最多 2 档"},
    "Z1": {"group": "grid", "name": "中文标点",
           "why": "中文句子里夹半角逗号句号，是'没排'的指纹；全角标点才占一个汉字宽"
                  "（Z·中文排版规范）",
           "limit": "汉字后接 , . ! ? ; : 的次数为 0"},
    "W1": {"group": "text", "name": "对比度",
           "why": "读不清的字等于没写（W·WCAG）",
           "limit": "正文 ≥4.5:1，大字 ≥3:1"},
}


# ── 方法层：给"写结构的人"看的十条（不是检查，是做法）──────────────
# 规则层回答"这张图/这篇稿违反了什么"，方法层回答"那该怎么排"。
# 两者同源：每条方法后面都能指到 1–2 条规则，改阈值时两边一起改。
METHODS = [
    {"id": "M1", "name": "间距网格", "src": "8pt grid / 格式塔·接近性",
     "do": "间距只从 4/8/12/16/24/32/48 里选；外层的空永远大于内层"
           "（卡内 padding < 卡与卡 < 章节之间）",
     "rules": ["S1", "S2"]},
    {"id": "M2", "name": "基线节奏", "src": "baseline grid",
     "do": "行高定死（正文 1.8）；段距 = 行高 + 6~8px；章节距 ≥ 段距 × 1.5",
     "rules": ["T2", "T4", "T8"]},
    {"id": "M3", "name": "分段二选一", "src": "Butterick·段落",
     "do": "首行缩进 2 字**或**段间空行，选一个；两个一起用等于把'分段'说了两遍",
     "rules": ["T8"]},
    {"id": "M4", "name": "行长", "src": "Butterick 45–90 字符",
     "do": "640px 白板 + 14px 正文，一行 42 字已是上限；想舒服就多分段、"
           "多插小标题，别靠缩字号",
     "rules": ["T1"]},
    {"id": "M5", "name": "跳跃率", "src": "《设计入门教室》",
     "do": "标题 2–3 倍正文；一页 ≤10 档字号；小标题**上面**的空要大于下面",
     "rules": ["T3", "T7", "T9"]},
    {"id": "M6", "name": "F 型动线", "src": "眼动研究 / 公众号阅读实测",
     "do": "读者只扫段首：每段第一句给结论；一段 2–6 行，超 200 字必须拆",
     "rules": ["T10"]},
    {"id": "M7", "name": "强调", "src": "CRAP·对比",
     "do": "一页 ≤3 个色相；强调只落在关键词上，别整段加粗换色",
     "rules": ["T6"]},
    {"id": "M8", "name": "中文标点", "src": "中文排版规范",
     "do": "全角标点；中文与英文/数字之间留一个空格；不混半角 , . ? !",
     "rules": ["Z1"]},
    {"id": "M9", "name": "封面", "src": "Z 动线 / 三分法 / 出血",
     "do": "标题在上半部；一件出血；空白 40–65%；一撮压住，撮与撮之间留空",
     "rules": ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10"]},
    {"id": "M10", "name": "图文关系", "src": "亲密性",
     "do": "图注紧跟图片（8–12px）；图片与下一段之间 ≥ 一个段距；一章最多一个图组",
     "rules": ["T7"]},
    {"id": "M11", "name": "对齐", "src": "CRAP·对齐",
     "do": "一页只用一种主导对齐（正文左对齐，图注/落款可单独居中）；"
           "不同组的元素不要硬对齐到同一条线",
     "rules": ["T5"]},
    {"id": "M12", "name": "亲密性", "src": "格式塔·接近性 / 《写给大家看的设计书》",
     "do": "相关的东西靠在一起：小标题离下文要比离上文近（上面留 1.5 倍、下面留 1 倍）；"
           "图注贴住图片；不相干的块之间**明显**拉开",
     "rules": ["T7"]},
    {"id": "M13", "name": "一致性", "src": "CRAP·重复",
     "do": "同级的东西只长一个样：小标题、图注、卡片、分割线各定一次，全篇照抄；"
           "要变化就变层级，不要变样式",
     "rules": ["T12", "S2"]},
    {"id": "M14", "name": "中文行内规则", "src": "W3C clreq / 中文排版需求",
     "do": "正文全角标点；数字、英文、单位用半角并与汉字之间加一个空格；"
           "省略号用「……」六个点；不把半角括号夹在汉字里",
     "rules": ["Z1"]},
    {"id": "M15", "name": "首屏三问", "src": "Z 动线 / 公众号打开率实测",
     "do": "读者第一屏只想确认三件事：这是什么、为什么值得读、要花多久。"
           "标题 + 一句导语 + 一张图，三行内说完，别用开场白铺垫",
     "rules": ["T9", "T10"]},
    {"id": "M16", "name": "色彩比例", "src": "60-30-10 配色法则",
     "do": "主色占六成（底/大面积）、辅色三成（卡片/分割）、强调色一成（关键词/编号）；"
           "强调色只落在**要记住的那几个词**上",
     "rules": ["T6"]},
    {"id": "M17", "name": "图文节奏", "src": "版心与视觉重量 / 杂志排版",
     "do": "连续三段文字后必须有一次视觉换气（图、引文、编号、留白）；"
           "一张图不超过一屏的三分之一，一章最多一个图组",
     "rules": ["T10", "T7"]},
    {"id": "M18", "name": "留白不是浪费", "src": "Bringhurst《The Elements of Typographic Style》",
     "do": "章节之间的空白要 ≥ 段距 × 2，页边距全篇一致；"
           "留白是分组的手段 —— 想让两组东西分开，先加空，再加线",
     "rules": ["S1", "S2"]},
]


def methods_brief(max_items: int = 18) -> str:
    """给 AI 的"怎么排"清单（塞进 PLAN_PROMPT 前面）。规则没过的稿子，
    多半就是这几条没守。"""
    lines = []
    for m in METHODS[:max_items]:
        lines.append("%s %s：%s" % (m["id"], m["name"], m["do"]))
    return "\n".join(lines)


def all_rules(group: str = "") -> list:
    return [{"id": k, **v} for k, v in RULES.items()
            if not group or v.get("group") == group]


def _ok(rid, val, note="", danger=False, soft=False):
    """一条体检结果。soft=True 是**提示**：写进来是因为它值得看一眼，
    但不该把整篇判成"不合格"（4px 网格差 2px、字号多一档这类）。"""
    return {"id": rid, "rule": RULES[rid]["name"], "ok": not danger,
            "soft": bool(soft),
            "value": val, "note": note,
            "limit": RULES[rid]["limit"]}


# ── 封面 ────────────────────────────────────────────────────────
_MONO = {"wire", "etching", "line", "schematic", "diagram", "glyph",
         "woodcut", "silhouette"}

# 与 compose.FAMILY 同表（compose 是开发期脚本，这里是服务层能看到的副本；
# 改一处必须改另一处 —— _test_p94 会校验两表一致）
FAMILY = {"flat": "fill", "pastel": "fill", "paper": "fill", "geometric": "fill",
          "line": "ink", "wire": "ink", "glyph": "ink", "doodle": "ink",
          "schematic": "ink", "diagram": "ink", "etching": "ink",
          "woodcut": "ink", "silhouette": "ink"}


def check_cover(info: dict) -> dict:
    """对 compose() 的 info 报规则。返回 {ok, issues, metrics, score}。

    只报**能改**的问题：不改"好不好看"，只报"违反了哪条可验证的规则"。
    """
    if not info or "boxes" not in info:
        return {"ok": False, "error": "没有度量信息（compose 需要新版 info）",
                "issues": []}
    w, h = info.get("canvas") or (900, 1080)
    boxes = [b for b in info.get("boxes") or [] if b[2] > 0 and b[3] > 0]
    typ = info.get("type") or {}
    issues, metrics = [], {}

    # C1 主次对比
    t, sb = typ.get("title") or 0, typ.get("sub") or 0
    if t and sb:
        r = t / float(sb)
        metrics["title_sub"] = round(r, 2)
        if r < 1.6:
            issues.append({**_ok("C1", round(r, 2), "副标和主标差得太小"), "ok": False})

    # C2 留白（按构图类型给区间：围一圈本来就是中空，出血大图本来就是满）
    fill = float(info.get("fill") or 0)
    ink = float(info.get("ink") or 0)
    cover = min(1.0, fill + ink * 0.72)
    white = max(0.0, 1.0 - cover)
    gs = info.get("gesture") or ""
    # 素材不够时（AI 点的名少、或库里凑不齐），构图本来就是"撑不满"的。
    # 这时候还硬判"太空/围不成圈"，是在拿成品的尺子量半成品。
    short = int(info.get("short") or 0)
    _uniq = int(info.get("uniq") or 0) or len(boxes)
    _want = int(info.get("want") or 0)
    _mono = bool(info.get("styles")) and set(info.get("styles")) <= _MONO
    # 区间是"空白像素占比"（物件与墨之外）。围一圈中空、出血大图压角，
    # 两者的空白都落在 0.4–0.75 这段；差别只在允不允许更满。
    lo, hi = {"ring": (0.45, 0.80), "drift": (0.38, 0.76),
              "hero": (0.32, 0.72), "field": (0.32, 0.78),
              "shelf": (0.40, 0.78), "stack": (0.40, 0.78),
              "corner": (0.42, 0.80), "hanging": (0.42, 0.80),
              "grid": (0.58, 0.91), "arc": (0.42, 0.78)}.get(gs, (0.40, 0.78))
    # 线稿（蚀刻/线框）本来就轻，要求它"铺满"会把所有科学类封面判死
    if _mono:
        hi = max(hi, 0.88)
    metrics["white"] = round(white, 3)
    metrics["white_range"] = [lo, hi]
    if not _mono:
        if white < lo:
            issues.append({**_ok("C2", round(white, 3), "太满，没有呼吸"), "ok": False})
        elif white > hi and short:
            issues.append({**_ok("C2", round(white, 3),
                                 "太空：只有 %d 件不同的素材（这个构图要 %d 件），"
                                 "不是构图的问题是素材不够" % (_uniq, _want or _uniq + short),
                                 soft=True)})
        elif white > hi:
            issues.append({**_ok("C2", round(white, 3), "太空，物件撑不住版面"),
                           "ok": False})
    else:
        # 线稿封面"空"是正常的：满不满由**线条密度**决定，像素覆盖率不是
        # 正确的量具（一条 2px 的线和一个实心面，覆盖率能差 20 倍）。
        metrics["white_skipped"] = "mono"

    # C3 出血
    bleed = sum(1 for (x, y, bw, bh) in boxes
                if x <= -2 or y <= -2 or x + bw >= w + 2 or y + bh >= h + 2)
    metrics["bleed"] = bleed
    # 围一圈、垂挂这类构图本来就"整件在画内"；要求它们出血等于要求它变形。
    # stack（侧堆）本来就把货堆在右边缘内侧、不切边；它靠那根竖线立住，
    # 要求它出血等于要求它改构图。
    if gs in ("hero", "corner", "shelf", "field", "drift") and bleed < 1:
        issues.append({**_ok("C3", bleed, "没有一件出画，画面是贴上去的"), "ok": False})

    # C4 文字安全边距
    hx, hy, hw, hh = info.get("hole") or (0, 0, w, h)
    m = min(hx, hy, w - (hx + hw), h - (hy + hh)) / float(w)
    metrics["margin"] = round(m, 3)
    if m < 0.035:
        issues.append({**_ok("C4", round(m, 3), "字贴到了边上"), "ok": False})

    # C5 主次尺度（1.45：主要元素大五成是理想值，实际排版 1.4 已能看出层次）
    # 网格构图不设主角：它的秩序来自重复与对齐，要求它有"最大件"等于要求它改构图。
    if len(boxes) >= 2 and gs != "grid":
        sides = sorted((max(b[2], b[3]) for b in boxes), reverse=True)
        mid = sides[len(sides) // 2] or 1
        r = sides[0] / float(mid)
        metrics["size_ratio"] = round(r, 2)
        if r < 1.45:
            issues.append({**_ok("C5", round(r, 2), "物件大小差不多，没有主次"), "ok": False})

    # C6 重心：三分点附近 **或** 中心带都成立。
    # 环形/对称构图本来就把重心放在中间（教程里"对称"也是合法构图），
    # 只认三分点会把所有漂亮的中心构图全判死。
    cx, cy = info.get("centroid") or (w // 2, h // 2)
    tol = 0.10 * w
    xs = (w / 3.0, 2 * w / 3.0)
    ys = (h / 3.0, 2 * h / 3.0)
    near = min(max(abs(cx - x), abs(cy - y)) for x in xs for y in ys)
    mid_off = max(abs(cx - w / 2.0), abs(cy - h / 2.0)) / float(w)
    metrics["centroid_off"] = round(near / w, 3)
    metrics["centroid_mid"] = round(mid_off, 3)
    # 只对"围绕中心/下弧"的构图检查重心：出血大图压角、台面站一排，
    # 重心天然在角上，把它们判成"偏"是我把规则用错了地方。
    if gs == "ring" and short:
        issues.append({**_ok("C6", round(near / w, 3),
                             "只有 %d 件不同的素材（环要 %d 件），围不成圈，重心自然偏"
                             % (_uniq, _want or _uniq + short),
                             soft=True)})
        metrics["centroid_x"] = round(abs(cx - w / 2.0) / float(w), 3)
    elif gs == "ring" and near > tol and mid_off > 0.09:
        issues.append({**_ok("C6", round(near / w, 3),
                             "重心既不在三分线上、也不在中心带"), "ok": False})
    elif gs == "arc":
        # 下弧本来就把重量压在下缘，纵向是设计好的，只有**横向**偏心才叫歪
        hx_off = abs(cx - w / 2.0) / float(w)
        metrics["centroid_x"] = round(hx_off, 3)
        if hx_off > 0.10:
            issues.append({**_ok("C6", round(hx_off, 3),
                                 "下弧的重心横向偏了 %.0f%%" % (hx_off * 100)),
                           "ok": False})

    # C7 画法数（按**族**算：色块族 / 线条族）
    # 水彩配平涂、线框配蚀刻，读者都认作"一套插画"；色块配单线才是两家店。
    # 只按 style 名字数会把一套插画判死 —— 量具要对准"读者看得出的差别"。
    sts = [s for s in (info.get("styles") or []) if s]
    fams = sorted({FAMILY.get(s.lower(), "fill") for s in sts})
    metrics["styles"] = len(sts)
    metrics["style_families"] = fams
    if len(fams) > 1:
        issues.append({**_ok("C7", len(fams),
                             "同一张里混了 %d 族画法（%s）"
                             % (len(fams), "、".join("%s:%s" % (f, "/".join(
                                 s for s in sts if FAMILY.get(s.lower(), "fill") == f))
                                 for f in fams))), "ok": False})
    elif len(sts) > 1:
        # 同族不同画法：能看，但成套程度差一点 —— 提示，不判死
        issues.append({**_ok("C7", len(sts),
                             "同族里混了 %d 种画法（%s）" % (len(sts), "/".join(sts)),
                             soft=True)})

    # C8 标题带（Z 型动线的起点）
    # 只在**知道标题框位置**时检查。围合/上弧本来就是把字放中间，
    # 但它们也不会掉到下半部 —— 所以只卡"不许压顶、不许掉到下半部"。
    ty = typ.get("title_top")
    if isinstance(ty, (int, float)) and h:
        band = float(ty) / float(h)
        metrics["title_top"] = round(band, 3)
        if band < 0.04:
            issues.append({**_ok("C8", round(band, 3), "标题顶到画框边上了"), "ok": False})
        elif band > 0.55:
            issues.append({**_ok("C8", round(band, 3),
                                 "标题掉到下半部，视线起点在空白里"), "ok": False})

    # C9 左右配重（单侧构图豁免：它们的美就在不对称）
    bal = info.get("balance")
    # 只有**对称构图**才谈左右配重。hero 压一侧、field 飘一片、drift 顺风走，
    # 单边重是构图本身；拿配重去判它们，等于说"你为什么不画成对称的"。
    if bal is not None and gs in ("ring", "arc"):
        metrics["balance"] = round(float(bal), 2)
        if float(bal) > 2.6:
            issues.append({**_ok("C9", round(float(bal), 2),
                                 "左右墨量差 %.1f 倍，画面在倒" % float(bal)),
                           "ok": False})

    # C10 底边完整：封面下方接正文，被切断的物件看起来是"没画完"
    cut = sum(1 for (x, y, bw, bh) in boxes if y + bh >= h + 2)
    metrics["bottom_cut"] = cut
    if cut:
        issues.append({**_ok("C10", cut, "%d 件物件被底边切断" % cut), "ok": False})

    # 和正文那套同一口径：ok 只看**硬规则**，soft 只记在报告里。
    # 否则"素材只有 5 件，环摆不满"这种前提不成立的情况，会把成品判成不合格。
    hard = [i for i in issues if not i.get("soft")]
    score = round(1.0 - len(hard) * 0.10, 2)
    return {"ok": not hard, "issues": issues, "hard": len(hard),
            "soft": len(issues) - len(hard), "metrics": metrics,
            "score": max(0.0, score)}


# ── 正文 ────────────────────────────────────────────────────────
_RE_SIZE = re.compile(r"font-size\s*:\s*([\d.]+)px")
_RE_LH = re.compile(r"line-height\s*:\s*([\d.]+)(px|%|)")
_RE_ALIGN = re.compile(r"text-align\s*:\s*(left|right|center|justify)")
_RE_MARGIN = re.compile(r"margin\s*:\s*([\d.]+)px(?:\s+([\d.]+)px)?(?:\s+([\d.]+)px)?")
_RE_COLOR = re.compile(r"(?<![-\w])color\s*:\s*(#[0-9a-fA-F]{3,8}|rgba?\([^)]*\))")
_RE_TAG = re.compile(r"<[^>]+>")
_RE_ZH = re.compile(r"[\u4e00-\u9fff]")
# 汉字后面跟半角标点（且后面还是汉字/空白）—— 中文句子里混了英文标点
_RE_HALF = re.compile(r"[\u4e00-\u9fff]\s*[,;:!?]\s*(?:[\u4e00-\u9fff]|\s|$)")


def _blocks(html: str):
    """取**叶子块**（最内层）：section/p 里没有别的块的那些。

    公众号的段落就是 `<section style="font-size:14px…">正文</section>`，
    外面还套着 2–4 层容器。用非贪婪正则一次匹配会**从外层开标签一直吃到
    第一个闭标签**，把紧随其后的第一段吞进容器里 —— 所以这里按标签栈扫，
    只有"栈里最内层"的块才算段落。
    """
    out = []
    open_re = re.compile(r"<(section|p)\b([^>]*)>", re.I)
    close_re = re.compile(r"</(section|p)\s*>", re.I)
    stack = []          # [(tag, attrs, content_start)]
    pos = 0
    while True:
        o = open_re.search(html, pos)
        c = close_re.search(html, pos)
        if not o and not c:
            break
        if o and (not c or o.start() < c.start()):
            stack.append((o.group(1).lower(), o.group(2) or "", o.end()))
            pos = o.end()
            continue
        tag = c.group(1).lower()
        # 找到栈里最近的同名开标签（容忍作者漏写闭标签）
        for i in range(len(stack) - 1, -1, -1):
            if stack[i][0] == tag:
                _tg, attrs, cstart = stack[i]
                inner = html[cstart:c.start()]
                if "<section" not in inner.lower() and "<p " not in inner.lower() \
                        and "<p>" not in inner.lower():
                    st = re.search(r'style="([^"]*)"', attrs)
                    if st:
                        txt = _RE_TAG.sub("", inner).replace("&nbsp;", " ").strip()
                        out.append((st.group(1), txt, tag))
                del stack[i:]
                break
        pos = c.end()
    return out


def _margin_v(style: str):
    """纵向 margin：(top, bottom)。四值缩写取 1/3 位。"""
    m = re.search(r"margin\s*:\s*([^;\"']+)", style or "")
    top = bot = None
    if m:
        vs = []
        for tok in m.group(1).split():
            mm = re.match(r"^(-?[\d.]+)px$", tok)
            if mm:
                vs.append(float(mm.group(1)))
        if len(vs) == 1:
            top = bot = vs[0]
        elif len(vs) == 2:
            top, bot = vs
        elif len(vs) >= 3:
            top, bot = vs[0], vs[2]
    mt = re.search(r"margin-top\s*:\s*(-?[\d.]+)px", style or "")
    mb = re.search(r"margin-bottom\s*:\s*(-?[\d.]+)px", style or "")
    if mt:
        top = float(mt.group(1))
    if mb:
        bot = float(mb.group(1))
    return top, bot


def _neutral(c):
    """灰/黑/白不算强调色。"""
    c = c.strip()
    if c.startswith("rgba"):
        return True
    hx = c.lstrip("#")
    if len(hx) == 3:
        hx = "".join(ch * 2 for ch in hx)
    if len(hx) < 6:
        return True
    try:
        r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
    except Exception:
        return True
    mx, mn = max(r, g, b), min(r, g, b)
    return (mx - mn) < 26 or mx < 60


def _lum(c: str) -> float:
    """相对亮度（0–1）。用来分"浅底深字"和"深底浅字"。"""
    hx = (c or "").strip().lstrip("#")
    if len(hx) == 3:
        hx = "".join(ch * 2 for ch in hx)
    if len(hx) < 6:
        return 0.0
    try:
        r, g, b = (int(hx[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except Exception:
        return 0.0
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _hue(c: str):
    """色相角度（0–360）。同色相的深浅是**一个**颜色，不是三个。"""
    hx = c.strip().lstrip("#")
    if len(hx) == 3:
        hx = "".join(ch * 2 for ch in hx)
    try:
        r, g, b = (int(hx[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except Exception:
        return None
    mx, mn = max(r, g, b), min(r, g, b)
    if mx == mn:
        return None
    d = mx - mn
    if mx == r:
        hh = ((g - b) / d) % 6
    elif mx == g:
        hh = (b - r) / d + 2
    else:
        hh = (r - g) / d + 4
    return (hh * 60) % 360


def _families(colors, tol=20.0):
    """把颜色按色相归族：±20° 以内算同一个颜色（主色 + 它的深浅）。"""
    hs = []
    for c in colors:
        h = _hue(c)
        if h is None:
            continue
        for fam in hs:
            if min(abs(h - fam[0]), 360 - abs(h - fam[0])) <= tol:
                fam.append(h)
                break
        else:
            hs.append([h])
    return [[round(sum(f) / len(f)), len(f)] for f in hs]


def measure_html(html: str, board: int = 640) -> dict:
    """从内联 style 里抽排版参数。够用，不引 DOM。

    行长是**算**出来的：白板 640px、正文左右各留 24px 内边距，
    除以正文字号就是每行字数 —— 中文一个字号一个字宽。
    公众号段落是 `<section style="font-size:14px…">正文</section>`，
    所以正文字号要从**有实义文字的叶子块**里取，不能拿全篇出现最多的字号
    （那是 10px 的页脚和图注，会把行长算成 59 字）。
    """
    html = html or ""
    blks = _blocks(html)
    texty = [(s, t) for s, t, _tag in blks if len(_RE_ZH.findall(t)) >= 15]

    def _fs(st):
        m = re.search(r"font-size\s*:\s*([\d.]+)px", st)
        return float(m.group(1)) if m else None

    sizes = [float(x) for x in _RE_SIZE.findall(html)]
    body = 0.0
    if texty:
        cnt = {}
        for s, _t in texty:
            v = _fs(s)
            if v:
                cnt[v] = cnt.get(v, 0) + 1
        if cnt:
            # 正文 = 有实义文字最多的那一档，优先 14–18px
            cand = {k: v for k, v in cnt.items() if 14 <= k <= 18} or cnt
            body = max(cand.items(), key=lambda kv: (kv[1], -kv[0]))[0]
    if not body:
        body = 16.0
        if sizes:
            cnt = {}
            for x in sizes:
                cnt[x] = cnt.get(x, 0) + 1
            cand = [x for x in cnt if 14 <= x <= 18] or [x for x in cnt if x >= 14]
            body = max(cand or list(cnt), key=lambda x: (cnt[x], -x))

    # 正文块：字号等于正文号的叶子块
    paras = [(s, t) for s, t in texty if _fs(s) == body]
    inner = board - 48
    line_chars = round(inner / max(1.0, body), 1)

    # 正文行高（像素）：取正文块里最常见的那档
    lh_px, ratios = [], []
    for s, _t in paras:
        m = re.search(r"line-height\s*:\s*([\d.]+)(px|)", s)
        if not m:
            continue
        v = float(m.group(1))
        if m.group(2) == "px":
            if v >= 8:
                lh_px.append(round(v, 1))
        elif v >= 0.9:
            lh_px.append(round(v * body, 1))
            ratios.append(round(v, 2))
    if not lh_px:                       # 退回全篇（老调用方 / 无正文块）
        for v, unit in _RE_LH.findall(html):
            try:
                v = float(v)
            except Exception:
                continue
            if unit == "px" and v >= 8:
                lh_px.append(round(v, 1))
            elif unit != "px" and v >= 0.9:
                lh_px.append(round(v * body, 1))
                ratios.append(round(v, 2))
    ratio = 1.6
    if lh_px:
        c = {}
        for x in lh_px:
            c[x] = c.get(x, 0) + 1
        line_px = max(c.items(), key=lambda kv: kv[1])[0]
        ratio = round(line_px / max(1.0, body), 2)
    else:
        line_px = round(body * ratio, 1)

    # 段距：正文块的 bottom-margin（多档都留着，S2 要看档数）
    gaps, zero_gap = [], False
    for s, _t in paras:
        top, bot = _margin_v(s)
        v = bot if bot is not None else top
        if v is None:
            continue
        if v == 0:
            zero_gap = True        # 明确写了 0 的（缩进排版）不能被下面的兜底改回 14
            continue
        if 0 < v < 120:
            gaps.append(v)
    if not gaps and not zero_gap:
        for a, b, c in _RE_MARGIN.findall(html):
            try:
                v = float(c or b or a)
            except Exception:
                continue
            if 0 < v < 120:
                gaps.append(v)
    gap_counts = {}
    for v in gaps:
        gap_counts[v] = gap_counts.get(v, 0) + 1
    gap = max(gap_counts.items(), key=lambda kv: kv[1])[0] if gap_counts else 0.0

    # 纵向 margin 是否落在 4px 网格（≤3px 微调、负值叠压豁免）
    off = []
    for s, _t in paras:
        for v in _margin_v(s):
            if v is not None and v > 3 and abs(v % 4) > 0.5:
                off.append(v)

    # 引号/标点：中文句子里的半角标点
    plain = _RE_TAG.sub(" ", html).replace("&nbsp;", " ")
    punct = _RE_HALF.findall(plain)

    # 首行缩进（中文段落的另一种"分段"写法）
    indent = 0.0
    for s, _t in paras:
        m = re.search(r"text-indent\s*:\s*([\d.]+)(px|em)", s)
        if m:
            v = float(m.group(1))
            indent = v if m.group(2) == "px" else v * body
            break

    aligns = _RE_ALIGN.findall(html)
    colors = [c.lower() for c in _RE_COLOR.findall(html)]

    # 小标题：短、比正文大。用来查"同级小标题是不是一个样式"和"上下留白朝向"。
    # 长块不算（那是正文），和正文同号的不算（那是加粗句）。
    heads = []
    for s, t in [(s, t) for s, t, _tag in blks]:
        n = len(_RE_ZH.findall(t))
        # 1–2 个汉字的多半是数据块（"327件""8页"），不是标题；
        # 把它们算进"同字号小标题"里，每篇都会被判成样式不统一。
        if not (3 <= n <= 30):
            continue
        fs = _fs(s)
        if not fs or fs < body * 1.15:
            continue
        wm = re.search(r"font-weight\s*:\s*(\d+|bold|normal)", s)
        cm = _RE_COLOR.search(s)
        mt, mb = _margin_v(s)
        heads.append({"size": round(fs, 1), "n": n,
                      "weight": (wm.group(1) if wm else "inherit"),
                      "color": (cm.group(1).lower() if cm else ""),
                      "mt": mt, "mb": mb, "text": t[:14]})
    # 强调色按**色相族**算：主色 #479A8B 和它的深浅 #6CBCAD、#018B71
    # 是一套颜色，不是三种。按 hex 数颜色会把每篇正常稿子都判成"太花"。
    accents = sorted({c for c in colors if not _neutral(c)})
    fams = _families(accents)
    body_aligns = []
    for s, t in paras:
        if len(_RE_ZH.findall(t)) < 40:
            continue
        am = _RE_ALIGN.search(s)
        if am:
            body_aligns.append(am.group(1))

    return {"body_size": body, "line_chars": line_chars, "line_height": ratio,
            "line_px": line_px, "para_gap": gap,
            "para_count": len(paras),
            "para_gap_vals": sorted(gap_counts),
            "indent": round(indent, 1),
            "aligns": aligns, "body_aligns": body_aligns,
            "heads": heads,
            "accents": accents, "accent_fams": fams, "spacing_off": off,
            "max_size": max(sizes) if sizes else body,
            "para_lens": [len(_RE_ZH.findall(t)) for _s, t in paras],
            "punct_bad": len(punct),
            "punct_sample": [p.strip() for p in punct[:3]],
            "size_steps": sorted(set(round(s, 1) for s in sizes))}


def check_text(m: dict) -> dict:
    """正文规则。m 来自 measure_html()（或渲染器自己量的同名键）。"""
    issues, metrics = [], dict(m)
    # 正文块一个也没认出来（老格式 / 全是图 / 全在嵌套容器里）时，
    # 正文类指标全是回退值 —— 拿回退值报错就是"拿错量具"。如实标记跳过。
    weak = int(m.get("para_count") or 0) == 0
    if weak:
        metrics["skipped"] = ["T1", "T2", "T8", "T10", "S1", "S2"]

    # T1 行长
    lc = float(m.get("line_chars") or 0)
    if lc and not weak and not (18 <= lc <= 43):
        issues.append({**_ok("T1", lc, "每行 %s 字（白板 640px 估算）" % lc), "ok": False})

    # T2 行高
    lr = float(m.get("line_height") or 0)
    if lr and not weak and not (1.55 <= lr <= 2.15):
        issues.append({**_ok("T2", lr, "正文行高 %s" % lr), "ok": False})

    # T3 字阶
    # 版面上的字号是**算**出来的（按 W/900 缩放），会出现 12.5 / 15.5 这种
    # 取整噪声。差 1px 的算同一档 —— 读者看不出 15 和 16 的层级差，
    # 那不是"假层级"，是同一个数被缩放了两次。
    raw = [s for s in (m.get("size_steps") or []) if s >= 9]
    used = []
    for s in raw:
        if not used or abs(s - used[-1]) > 1.0:
            used.append(s)
    if len(used) > 10:
        issues.append({**_ok("T3", len(used), "用了 %d 档字号" % len(used), soft=True),
                       "ok": False})
    pairs = [(a, b) for a, b in zip(used, used[1:]) if b - a > 1.0]
    small = [b / a for a, b in pairs if a > 0]
    if small and min(small) < 1.10:
        issues.append({**_ok("T3", round(min(small), 2),
                             "相邻两档只差 %d%%" % round((min(small) - 1) * 100),
                             soft=True),
                       "ok": False})

    # T4 段距（上界）
    gap = float(m.get("para_gap") or 0)
    if gap and lr and gap > 2.2 * lr * float(m.get("body_size") or 16):
        issues.append({**_ok("T4", gap, "段距比 2.2 倍行距还大，段落散架"), "ok": False})

    # T5 主对齐
    # 只算**正文**的对齐：标题居中、落款右对齐是正常版式，
    # 把它们一起算进来，等于要求整篇只能有一种对齐 —— 那是另一种难看。
    al = [a for a in (m.get("body_aligns") or []) if a in ("left", "center", "right", "justify")]
    if len(set(al)) > 1:
        issues.append({**_ok("T5", ",".join(sorted(set(al))), "正文混用了多种对齐"), "ok": False})

    # T6 颜色数（按色相族，不按 hex：同色相深浅是一套色）
    fams = m.get("accent_fams") or []
    if len(fams) > 3:
        issues.append({**_ok("T6", len(fams), "强调色 %d 个色相" % len(fams)), "ok": False})

    # T8 段距 / 缩进：二选一，且不能都没有。
    # 正确的量具是**空白**不是 margin：行与行之间的空白 = 行高 − 字号；
    # 段与段之间 = 那个空白 + margin。行高 1.6 和 2.0 的稿子，
    # 同样 16px 的 margin 观感差很多，只比 margin 会拿错尺子。
    line_px = float(m.get("line_px") or 0)
    indent = float(m.get("indent") or 0)
    if line_px and not weak:
        lead = max(1.0, line_px - float(m.get("body_size") or 16))
        pgap = gap + lead
        ratio_gap = pgap / lead
        metrics["para_lead_ratio"] = round(ratio_gap, 2)
        if indent >= body_em(m) and gap > 0.5 * lead:
            issues.append({**_ok("T8", gap, "又首行缩进又空行，两个分段信号重复"),
                           "ok": False})
        elif indent < 1 and int(m.get("para_count") or 0) >= 3 \
                and ratio_gap < 1.35:
            issues.append({**_ok("T8", round(ratio_gap, 2),
                                 "段间空白只有行间的 %.2f 倍，段落粘住了" % ratio_gap),
                           "ok": False})

    # T9 跳跃率
    mx = float(m.get("max_size") or 0)
    bs = float(m.get("body_size") or 0)
    if mx and bs:
        jump = mx / bs
        metrics["jump"] = round(jump, 2)
        if not (2.2 <= jump <= 6.5):
            issues.append({**_ok("T9", round(jump, 2),
                                 "最大字/正文 = %.1f 倍" % jump), "ok": False})

    # T10 段落节奏
    lens = [x for x in (m.get("para_lens") or []) if x >= 15]
    if len(lens) >= 4:
        avg = sum(lens) / float(len(lens))
        longest = max(lens)
        walls = sum(1 for x in lens if x > 180)
        metrics["para_avg"] = round(avg, 0)
        metrics["para_max"] = longest
        if longest > 260:
            issues.append({**_ok("T10", longest, "有一段 %d 字，手机上是一堵墙" % longest),
                           "ok": False})
        elif walls / float(len(lens)) > 0.25:
            issues.append({**_ok("T10", walls, "%d/%d 段超过 180 字" % (walls, len(lens))),
                           "ok": False})
        if avg < 25:
            issues.append({**_ok("T10", round(avg), "平均每段 %.0f 字，碎得读不成句" % avg),
                           "ok": False})

    # T7 标题归属（亲密性）：标题离下一段要比离上一段近。
    # 之前只在 RULES 里登记，没真的量 —— 现在按小标题的上下 margin 判。
    heads = m.get("heads") or []
    ratios = []
    for hd in heads:
        mt, mb = hd.get("mt"), hd.get("mb")
        if mt is None or mb is None or mb <= 0:
            continue
        if mt <= 0:
            continue
        ratios.append(round(mt / float(mb), 2))
    if ratios:
        metrics["head_lead"] = ratios[:6]
        bad = [r for r in ratios if r < 1.4]
        if len(bad) > len(ratios) / 2.0:
            issues.append({**_ok("T7", min(bad),
                                 "%d/%d 个小标题离上文比离下文近，管不住下面那段"
                                 % (len(bad), len(ratios))), "ok": False})

    # T12 小标题统一：同字号的一组小标题，字重/颜色只能有一套
    by_size = {}
    for hd in heads:
        # 深色卡上的白字和浅底上的黑字不是"两套样式"，是两个底色。
        # 按 (字号, 字色明暗) 分组，否则每篇只要有一张深色卡就报"不统一"。
        light = 1 if _lum(hd.get("color") or "") > 0.72 else 0
        by_size.setdefault((hd["size"], light), []).append(hd)
    mixed = []
    for (sz, _light), hs in by_size.items():
        if len(hs) < 2:
            continue
        sig = {(h["weight"], h["color"]) for h in hs}
        if len(sig) > 1:
            mixed.append((sz, len(sig), len(hs)))
    if mixed:
        sz, k, n = max(mixed, key=lambda x: x[2])
        issues.append({**_ok("T12", k,
                             "%gpx 的 %d 个小标题用了 %d 套字重/颜色" % (sz, n, k),
                             soft=True), "ok": False})

    # S1 间距网格（允许 ±1px 的缩放取整误差；10px 差 2px，仍算手滑）
    off = [v for v in (m.get("spacing_off") or [])
           if v > 3 and abs(v - 4 * round(v / 4.0)) > 1.0]
    if off:
        vals = sorted(set(off))
        issues.append({**_ok("S1", ",".join("%g" % v for v in vals),
                             "纵向 margin 不在 4px 网格上（差 2px，看着没差，改不改都行）",
                             soft=True), "ok": False})

    # S2 段距档数
    gv = [v for v in (m.get("para_gap_vals") or []) if v > 0]
    if len(gv) > 2:
        issues.append({**_ok("S2", len(gv), "正文用了 %d 种段距" % len(gv)), "ok": False})

    # Z1 中文标点
    bad = int(m.get("punct_bad") or 0)
    if bad:
        sm = "、".join(m.get("punct_sample") or [])
        issues.append({**_ok("Z1", bad, "中文里混了 %d 处半角标点（%s）" % (bad, sm)),
                       "ok": False})

    score = round(1.0 - len(issues) * 0.08, 2)
    return {"ok": not issues, "issues": issues, "metrics": metrics,
            "score": max(0.0, score)}


def body_em(m: dict) -> float:
    """一个"字"的宽度（px）。缩进按 2 字（2em）算才叫缩进。"""
    return 2.0 * float(m.get("body_size") or 16)


def review(html: str, board: int = 640) -> dict:
    """一步：量 + 判。给 Agent 的 layout_review 工具直接用。

    分两级：硬规则决定"过不过"，软提示只记下来（4px 网格差 2px、字号多一档
    这类，写进来是因为值得看一眼，但不该把整篇判死）。
    """
    m = measure_html(html, board=board)
    r = check_text(m)
    hard = [i for i in r["issues"] if not i.get("soft")]
    r["ok"] = not hard
    r["hard"] = len(hard)
    r["soft"] = len(r["issues"]) - len(hard)
    # 不只是判红：把"这一条没过该怎么做"一起给出来（方法层的原话）
    bad = {i["id"] for i in hard}
    r["advice"] = [{"id": m["id"], "do": m["do"]}
                   for m in METHODS if bad & set(m["rules"])]
    return r


# ── 改稿：把规则**落到 HTML 上**，不只是报红 ────────────────────────
# 只做"机械可判"的四件事，不碰结构、不碰字号体系、不换配色：
#   1. 正文段距统一到最常见的那一档（S2），并吸附到 4px 网格（S1）
#   2. 小标题的上留白补到 ≥ 下留白 × 1.4（T7）
#   3. 同字号小标题的字重/颜色统一到多数派（T12）
#   4. 中文句子里的半角标点换成全角（Z1）
# 改完必须**重新体检**：改稿器自己也要被量，不能"我说改好了"。
_RE_STYLE_ATTR = re.compile(r'style="([^"]*)"')


def _fs_of(style: str):
    m = re.search(r"font-size\s*:\s*([\d.]+)px", style or "")
    return float(m.group(1)) if m else None


def _with_v(style: str, which: str, v: float):
    """返回把 margin-top / margin-bottom 设成 v 的新 style（不会就返回 None）。"""
    prop = "margin-top" if which == "top" else "margin-bottom"
    m = re.search(prop + r"\s*:\s*(-?[\d.]+)px", style)
    if m:
        return style[:m.start()] + "%s:%gpx" % (prop, v) + style[m.end():]
    m = re.search(r"margin\s*:\s*([^;\"]+)", style)
    if not m:
        return None
    toks = m.group(1).split()
    if len(toks) == 1:
        return None                      # 四边同值：改一个会动到左右，不碰
    vals = [t for t in toks]
    if len(vals) == 2:
        if which == "bottom":
            vals[1] = "%gpx" % v
        else:
            vals[0] = "%gpx" % v
    else:
        vals[2 if which == "bottom" else 0] = "%gpx" % v
    return style[:m.start(1)] + " ".join(vals) + style[m.end(1):]


def _snap(v: float) -> float:
    return float(4 * round(v / 4.0))


def _fullwidth_text(html: str) -> tuple:
    """只在**标签之外**的文本里换标点（属性里的 : ; 一个都不能动）。"""
    parts = re.split(r"(<[^>]+>)", html or "")
    n = 0
    for i, seg in enumerate(parts):
        if seg.startswith("<"):
            continue
        new = seg
        new = re.sub(r"(?<=[\u4e00-\u9fff])\s*,\s*(?=[\u4e00-\u9fff])", "，", new)
        new = re.sub(r"(?<=[\u4e00-\u9fff])\s*;\s*(?=[\u4e00-\u9fff])", "；", new)
        new = re.sub(r"(?<=[\u4e00-\u9fff])\s*:\s*(?=[\u4e00-\u9fff])", "：", new)
        new = re.sub(r"(?<=[\u4e00-\u9fff])\s*!\s*(?=[\u4e00-\u9fff])", "！", new)
        new = re.sub(r"(?<=[\u4e00-\u9fff])\s*\?\s*(?=[\u4e00-\u9fff])", "？", new)
        new = re.sub(r"(?<=[\u4e00-\u9fff])\.(?=[\u4e00-\u9fff])", "。", new)
        if new != seg:
            n += 1
            parts[i] = new
    return "".join(parts), n


def fix(html: str, board: int = 640) -> dict:
    """按规则改稿。返回 {html, before, after, changes}。

    **保守**：只在"同一个 style 串"上改，而且只改纵向 margin / 字重 / 颜色。
    改不到的不硬改（比如 `margin:0` 四边同值的块，动了会连左右边距一起变）。
    """
    html = html or ""
    m = measure_html(html, board=board)
    before = review(html, board=board)
    body = float(m.get("body_size") or 16)
    gap = float(m.get("para_gap") or 0)
    blks = _blocks(html)
    map_style = {}
    changes = []

    # 1) 正文段距：统一到众数 + 吸附 4px，并且**至少**够 T8 的下限
    #    （只吸附会出事：众数是 6px 的稿子吸到 8px 仍然"段落粘住"，
    #     改完还报红 —— 改稿器自己也得过体检。）
    if gap:
        lead = max(1.0, float(m.get("line_px") or 0) - body)
        if float(m.get("indent") or 0) >= 2 * body:
            target = 0.0            # 首行缩进派：段距就该是 0（T8 二选一）
        else:
            target = max(_snap(gap), float(4 * int((lead * 1.35) // 4 + 1)))
        for s, t, _tag in blks:
            if _fs_of(s) != body or len(_RE_ZH.findall(t)) < 15:
                continue
            top, bot = _margin_v(s)
            v = bot if bot is not None else top
            if v is None:
                continue
            if abs(v - target) < 0.6:
                continue
            ns = _with_v(s, "bottom" if bot is not None else "top", target)
            if ns and ns != s:
                map_style[s] = ns
                changes.append("段距 %g→%g" % (v, target))

    # 2) 小标题上下留白：上 ≥ 下 × 1.4（只在 T7 真的判红时改）
    heads = m.get("heads") or []
    if any(i["id"] == "T7" and not i.get("soft") for i in before["issues"]):
        for hd in heads:
            if hd.get("mt") is None or hd.get("mb") is None or hd["mb"] <= 0:
                continue
            if hd["mt"] >= 1.4 * hd["mb"]:
                continue
            want = _snap(1.4 * hd["mb"])
            for s, t, _tag in blks:
                if _fs_of(s) != hd["size"] or t[:14] != hd["text"]:
                    continue
                ns = _with_v(s, "top", want)
                if ns and ns != s:
                    map_style[s] = ns
                    changes.append("小标题上留白 %g→%g" % (hd["mt"], want))
                break
    # 同字号小标题的样式统一（T12）只**报**不改：换字重/颜色是设计决定，
    # 不是机械修正 —— "把强调色标题改成黑色"能把版面的重点一起改没。

    out = html
    for old, new in map_style.items():
        out = out.replace('style="%s"' % old, 'style="%s"' % new)
    out, n_punct = _fullwidth_text(out)
    if n_punct:
        changes.append("半角标点 %d 处" % n_punct)

    after = review(out, board=board)
    return {"html": out, "changes": changes,
            "before": {"ok": before["ok"], "hard": before["hard"],
                       "issues": [(i["id"], i["value"]) for i in before["issues"]]},
            "after": {"ok": after["ok"], "hard": after["hard"],
                      "issues": [(i["id"], i["value"]) for i in after["issues"]]}}
