# -*- coding: utf-8 -*-
"""排版规范化（Typography Normalizer）—— 装配结果出厂前的"对齐细节"工序。

为什么需要（2026-11-28 实测 6 篇真实成品）：
模型会自己发明字号和间距，每篇都带一堆噪声档位：
  04 终端风 19 种字号（9 / 9.5 / 11.5 / 12.5 / 13.5 半像素档）
  06 信息图 14 种字号，纵向间距中位数只有 7.5px（卡片几乎相贴）
人眼判断"专业/业余"几乎不看结构，就看这些：字号是不是一套、间距是不是一个节拍、
正文是不是够大。结构由 AI 负责，**一致性必须由代码兜**——同一份提示词要不来稳定结果。

处理顺序：
  1. 字号 → 吸到 canonical ramp（杀掉半像素档与 19/23/27/42/46 这类野档）
  2. 稀有档合并（只出现 1-2 次、且几乎没字的档并到最近档）
  3. 正文字号下限（正文 < 15px 按 15 处理；手机阅读底线）
  4. 行高 → 吸到 1.5/1.6/1.7/1.8/1.9/2.0（仅正文级字号；大标题不动）
  5. 间距 → 4px 网格（margin / padding / gap；≤3px 的细调值保留）
  6. 图片类 emoji 剥离（✓ ✗ ⚠ 这类符号位保留，它们是设计元素）

全部是确定性替换，不调模型。返回 (新 html, 报告)，报告可直接回给前端做体检显示。
"""
import math
import re

# ── 字号阶梯：只保留设计上真有意义的档位 ──
# 第 75 批收紧：参考长图源码实测只有 2 种字号档（14px 正文 / 大字标题）。
# 我们原来 21 档 → 一篇里能出现 14 种，这就是"一看就是 AI 做的"最硬证据。
# 收到 5 档：小字 / 正文 / 小标题 / 标题 / 幽灵大字。
# 注意 9/10/11 这种辅助小字保留（参考长图有英文轨和日期小字），
# 但中间的 13/15/16/18/22/25... 野档全部并入相邻档。
SIZE_RAMP = [10, 14, 16, 20, 32, 54]
# 正文下限：参考长图正文就是 14px；15px 下限会把正文顶到不存在的档，
# 导致正文和小标题撞档，反而更乱。
PROSE_FLOOR = 14.0
# 行高档位（仅正文级）
LH_RAMP = [1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 2.0]

TAG_RE = re.compile(r"<(section|p|span|div|strong|em|b|i|h[1-6])\b([^>]*)>", re.I)
STYLE_ATTR_RE = re.compile(r'style\s*=\s*"([^"]*)"', re.I)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
PX_RE = re.compile(r"(-?\d+(?:\.\d+)?)px")

# 图形式 emoji（有 emoji 表现形式的）。刻意**不**包含 ✓ ✗ ⚠ ● ◆ ★ → ※ 这些排版符号位。
_EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U0001F000-\U0001F2FF\U00002600-\U000026FF"
    "\U0001F900-\U0001F9FF\U0001FA70-\U0001FAFF\uFE0F\u200D]"
)

# 间距类属性（只动这些；height / width / border-radius 一概不碰）
_SPACE_PROPS = {
    "margin", "margin-top", "margin-bottom", "margin-left", "margin-right",
    "padding", "padding-top", "padding-bottom", "padding-left", "padding-right",
    "gap", "row-gap", "column-gap", "grid-gap",
}


def _snap_size(v: float) -> float:
    """字号吸到 ramp（等距取近，等距取大）"""
    best = SIZE_RAMP[0]
    bestd = abs(v - best)
    for r in SIZE_RAMP[1:]:
        d = abs(v - r)
        if d < bestd or (d == bestd and r > best):
            best, bestd = r, d
    return float(best)


def _snap_space(v: float) -> float:
    """间距吸到 4px 网格；≤3px 的细调值原样保留（胶囊 padding:2px 8px 这类）"""
    if v <= 3:
        return v
    return float(4 * math.floor(v / 4 + 0.5))


def _snap_lh(v: float) -> float:
    best = LH_RAMP[0]
    bestd = abs(v - best)
    for r in LH_RAMP[1:]:
        d = abs(v - r)
        if d < bestd or (d == bestd and r > best):
            best, bestd = r, d
    return best


def _decls(style: str):
    """style → [(key, value)]（保序，便于原样重建）"""
    out = []
    for chunk in (style or "").split(";"):
        if not chunk.strip():
            continue
        k, _, v = chunk.partition(":")
        if k.strip():
            out.append((k.strip().lower(), v.strip()))
    return out


def _join(decls) -> str:
    return ";".join(f"{k}:{v}" for k, v in decls if v != "")


def normalize(html: str) -> tuple:
    """返回 (新 html, 报告 dict)"""
    report = {"size_remap": {}, "size_before": 0, "size_after": 0,
              "prose_floor": 0, "lh_snapped": 0, "space_snapped": 0,
              "emoji_removed": 0, "body_size": 0}
    if not html or "<" not in html:
        return html, report

    # ── 第一遍：收集字号 → 字数权重 / 出现次数 ──
    # ⚠️ 字数不能按"到下一个标签为止"算：装配结果几乎每个文字都包在
    # `<span leaf="">` 里，`<p style="font-size:15px"><span leaf="">正文</span></p>`
    # 的第一个子标签就是 span → 按区间算会得到 0 字，正文档判不出来
    # （实测 02 那篇 15px 有 21 处却统计成 0 字，正文被判成 20px 标题档）。
    # 正确做法：扫全部标签，元素自带 font-size 时更新"当前字号"，遇到实义文字
    # 就记到当前字号头上；遇到闭合标签则回退到父层字号。
    weight, count, styles = {}, {}, {}
    fs_stack = [None]
    pending_fs = None
    # 切分 token：`<tag ...>` / `</tag>` / 纯文本。用通用标签正则而不用
    # `<(section|p|...)\b([^>]*)>`：后者要求 \b 后面直接是属性或 '>'，
    # 而装配结果里常见 `<p\n  style="...">`（标签名后换行），会漏掉大量标签
    # （实测 01 那篇 142 个 style 标签只认出 7 个 → 行高/间距一个都没吸）。
    tok_re = re.compile(r"<(/)?([a-zA-Z][a-zA-Z0-9]*)\b([^>]*)>|([^<]+)", re.I)
    for m in tok_re.finditer(html):
        closing, tname, attrs, text = m.group(1), m.group(2), m.group(3), m.group(4)
        if text is not None:
            if pending_fs is not None:
                cjk = len(CJK_RE.findall(text))
                if cjk:
                    weight[pending_fs] = weight.get(pending_fs, 0) + cjk
            continue
        if closing:
            # 只弹到自己压入的层为止，**保留基底哨兵**。
            # 实测（2026-11-28 04 那篇）：输出被截断→补骨架后闭合标签比开标签多，
            # 第一个 `</x>` 就把基底 None 弹掉 → 下一个开标签 `fs_stack[-1]`
            # 直接 IndexError("list index out of range")，整步排版规范化被跳过，
            # 字号 19 级、行高一个没吸（前端只看到 typography=None）。
            if len(fs_stack) > 1:
                fs_stack.pop()
            # 闭合后"当前字号"要回到父层，否则 span 关闭后紧跟着的文本
            # （<p>…<span>x</span>尾巴</p> 里的"尾巴"）仍按 span 的字号算
            pending_fs = fs_stack[-1] if fs_stack else None
            continue
        st = STYLE_ATTR_RE.search(attrs or "")
        fs = None
        if st:
            for k, v in _decls(st.group(1)):
                if k == "font-size":
                    mm = PX_RE.search(v)
                    if mm:
                        fs = float(mm.group(1))
                    break
        eff = fs if fs is not None else (fs_stack[-1] if fs_stack else None)
        fs_stack.append(eff)
        if fs is not None:
            count[fs] = count.get(fs, 0) + 1
        pending_fs = eff
        if st:
            # 连"生效字号"一起存：行高要靠它判断是不是正文级（≤20px 才吸档）。
            # 第二遍只在元素**自己**写了 font-size 时才知道字号，父级继承的段落
            # （`<p style="line-height:1.85">` 这类）会被判成 cur_fs=None → 行高全跳过。
            idx = len(styles)
            styles[idx] = (m.start(3) + st.start(1), m.start(3) + st.end(1), st.group(1), eff)

    if not styles:
        return html, report

    report["size_before"] = len(weight)

    # ── 决定 body 字号：只看正文区间（12~19px）里字量最大的档 ──
    # ⚠️ 不能直接取全篇最大字量：96px 的装饰水印、40px 主标题混进来会把 body 判成标题档。
    # 也不能放宽到 20px：祝福类文章（02）正文 15~16px、标题 20px，宽到 20 就会把
    # 标题当正文，于是一堆标题被"抬到 20px"变成同一级，层次全塌。
    prose = {k: v for k, v in weight.items() if 12 <= k <= 19} or \
            {k: v for k, v in weight.items() if k <= 22} or weight
    body = max(prose.items(), key=lambda kv: kv[1])[0] if prose else 15.0
    snap_body = _snap_size(body)
    floor_hit = snap_body < PROSE_FLOOR
    body_target = PROSE_FLOOR if floor_hit else snap_body

    # ── 建映射 ──
    # 分三类，各有各的规则（实测踩过：一锅炖会把标题大字并进正文档）：
    #   A. ≤20px 正文/标签档：吸 ramp → 正文下限抬升 → 稀有档合并
    #   B. >20px 展示档（标题/KPI/水印）：**只吸 ramp**，绝不合并、绝不受下限影响
    #   C. 第 75 批：展示档也吸 ramp（ramp 里已含 32/54 两档大字）。
    #      原来 ≥40px 原样保留，导致 42/54 两个几乎一样的幽灵字档并存 ——
    #      参考长图源码只有 2 种字号档，这里不该留野档。
    remap = {}
    for s in weight:
        t = _snap_size(s)
        if s <= 20:
            # 正文下限：把 body ±1 的档一起抬到 PROSE_FLOOR（12px 以下的纯标签档不掺和）
            if floor_hit and abs(s - snap_body) <= 1 and s >= 11 and s < PROSE_FLOOR:
                t = body_target
        remap[s] = t

    # 稀有档合并：只动 ≤20px；出现 ≤2 次且总字数 <20 的档并到最近的"非稀有"档
    small = {s: t for s, t in remap.items() if s <= 20}
    weak = {s for s in small if count.get(s, 0) <= 2 and weight.get(s, 0) < 20}
    if weak and len(weak) < len(small):
        keep = [t for s, t in small.items() if s not in weak] or [body_target]
        for s in weak:
            t = remap[s]
            remap[s] = min(keep, key=lambda k: (abs(k - t), -k))

    report["size_remap"] = {f"{k:g}": f"{v:g}" for k, v in sorted(remap.items()) if abs(k - v) > 1e-9}
    report["size_after"] = len({v for v in remap.values()})
    report["body_size"] = body_target
    report["prose_floor"] = int(floor_hit)

    # ── 第二遍：改 style ──
    edits = []   # [(start, end, new_style_value)]
    for i, st in styles.items():
        abs_s, abs_e, raw, inherited_fs = st
        ds = _decls(raw)
        changed = False
        new = []
        cur_fs = inherited_fs
        self_fs = None
        for k, v in ds:
            if k == "font-size":
                mm = PX_RE.search(v)
                if mm:
                    self_fs = float(mm.group(1))
                break
        if self_fs is not None:
            # 第 75 批：weight 只收中文文字节点，纯数字/英文（327 / Part.01 /
            # LIGHT 幽灵字）不在 remap 里，会留着野档（实测 54/42/25 漏网）。
            # 这里对**所有**字号统一吸 ramp，remap 只负责正文下限的额外抬升。
            cur_fs = remap.get(self_fs, _snap_size(self_fs))
        for k, v in ds:
            if k == "font-size":
                mm = PX_RE.search(v)
                if mm:
                    old = float(mm.group(1))
                    t = remap.get(old, _snap_size(old))
                    if abs(t - old) > 1e-9:
                        new.append((k, f"{t:g}px"))
                        changed = True
                        continue
            if k == "line-height":
                # 只处理**无单位倍数**，且限定 1.2~2.2 的合理区间。
                # ⚠️ 两条实测血案（2026-11-28）：
                #   ① `line-height:1.1` 写在 22px 大标题上 —— 标题行高本来就该紧凑，
                #      吸到 1.4 会让标题变松垮；只对正文级（≤19px）吸档。
                #   ② `line-height:36px`（像素值）被当成倍数 36 → 吸到 2.0，
                #      标题行高直接对折，版式全毁。必须要求纯小数且落在合理区间。
                mv = re.fullmatch(r"(\d*\.?\d+)", v)
                if mv and cur_fs is not None and cur_fs <= 19:
                    old = float(mv.group(1))
                    if 1.15 <= old <= 2.2:
                        t = _snap_lh(old)
                        if abs(t - old) > 1e-9:
                            new.append((k, f"{t:g}"))
                            changed = True
                            report["lh_snapped"] += 1
                            continue
            if k in _SPACE_PROPS and "auto" not in v and "%" not in v:
                parts = []
                touched = False
                for num in re.finditer(r"(-?\d+(?:\.\d+)?)px", v):
                    old = float(num.group(1))
                    t = _snap_space(old)
                    if abs(t - old) > 1e-9:
                        touched = True
                        parts.append((num.start(), num.end(), f"{t:g}px"))
                if touched:
                    nv = v
                    for s0, e0, rep in reversed(parts):
                        nv = nv[:s0] + rep + nv[e0:]
                    new.append((k, nv))
                    changed = True
                    report["space_snapped"] += 1
                    continue
            new.append((k, v))
        if changed:
            edits.append((abs_s, abs_e, _join(new)))

    # ── 第三遍：emoji ──
    for m in _EMOJI_RE.finditer(html):
        report["emoji_removed"] += 1
    out = _EMOJI_RE.sub("", html)

    # style 编辑要按原位置重算（emoji 删除会移动偏移 → 先改 style 再删 emoji）
    if edits:
        out_style = html
        for s0, e0, nv in sorted(edits, key=lambda x: x[0], reverse=True):
            out_style = out_style[:s0] + nv + out_style[e0:]
        out = _EMOJI_RE.sub("", out_style)

    return out, report


# ─────────────────────────────────────────────────────────────
# 纵向节奏统一（Vertical Rhythm）
# ─────────────────────────────────────────────────────────────
# 实测：装配输出是「平铺 section 序列」，每个 section 自带 padding-top/bottom 来造间距。
# 于是块与块的间距 = 上一个的 bottom-padding + 下一个的 top-padding，两个数都是模型随手写的：
#   06 实测相邻块间距 4/6/8/12/18px 乱跳（中位数只有 7.5px，卡片几乎相贴）；
#   01 是 28/34/36 来回。人眼一看就觉得"不整齐"，但很难说清哪里不对 —— 就是这个。
# 修法：只改平铺序列的 top/bottom padding，让「块间距」收敛到同一个值（取中位数吸 4px 网格）。
# 前提：≥70% 的顶层 section 是同一宽度（平铺骨架）才动手，嵌套卡片内部一概不碰。

_FLAT_OPEN_RE = re.compile(r"<section\b[^>]*>", re.I)


def _top_sections(html: str):
    """返回顶层 section 的 [(start, open_end, close_start, close_end, attrs, depth)]

    用深度计数定位顶层（装配输出里顶层就是同一层平铺）。
    ⚠️ 每一层都必须入栈 —— 只压 depth==1 的话，嵌套 section 的闭标签会把
    顶层的记录弹掉（实测：01 有 69 个 section，只认到 0 个顶层）。
    """
    stack = []
    out = []
    for m in re.finditer(r"<section\b[^>]*>|</section\s*>", html, re.I):
        if m.group(0).startswith("</"):
            if stack:
                start, open_end, attrs, depth = stack.pop()
                if depth == 1:
                    out.append((start, open_end, m.start(), m.end(), attrs, 1))
            continue
        depth = len(stack) + 1
        if depth == 1:
            attrs_m = STYLE_ATTR_RE.search(m.group(0))
            stack.append((m.start(), m.end(), attrs_m.group(1) if attrs_m else "", depth))
        else:
            stack.append((m.start(), m.end(), "", depth))
    return out


def _pad2(style: str):
    """解析 padding → (top, bottom)（只认 px；缺省按 CSS 简写规则补全）"""
    for k, v in _decls(style):
        if k == "padding":
            nums = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)px", v)]
            if not nums:
                return None
            if len(nums) == 1:
                return nums[0], nums[0]
            if len(nums) == 2:
                return nums[0], nums[0]
            if len(nums) == 3:
                return nums[0], nums[2]
            return nums[0], nums[2]
    top = bot = None
    for k, v in _decls(style):
        mm = PX_RE.search(v)
        if not mm:
            continue
        if k == "padding-top":
            top = float(mm.group(1))
        elif k == "padding-bottom":
            bot = float(mm.group(1))
    if top is None and bot is None:
        return None
    return top or 0.0, bot or 0.0


def _set_pad_ends(style: str, top: float, bottom: float) -> str:
    """把 style 的上下 padding 改成指定值，保留其余（左右 padding 等）"""
    ds = _decls(style)
    out = []
    handled = False
    had_pt = had_pb = False
    for k, v in ds:
        if k == "padding":
            nums = re.findall(r"(\d+(?:\.\d+)?)px", v)
            lr = nums[1] if len(nums) >= 2 else (nums[0] if nums else "0")
            out.append(("padding", f"{top:g}px {lr}px {bottom:g}px"))
            handled = True
            continue
        if k == "padding-top":
            out.append((k, f"{top:g}px"))
            had_pt = True
            continue
        if k == "padding-bottom":
            out.append((k, f"{bottom:g}px"))
            had_pb = True
            continue
        out.append((k, v))
    if not handled:
        if not had_pt:
            out.append(("padding-top", f"{top:g}px"))
        if not had_pb:
            out.append(("padding-bottom", f"{bottom:g}px"))
    return _join(out)


def _margin2(style: str):
    """解析 margin → (top, bottom, left, right)，单位 px；auto 视为 None"""
    top = bot = left = right = 0.0
    has = False
    for k, v in _decls(style):
        if k == "margin":
            if "auto" in v:
                return None
            nums = [float(x) for x in re.findall(r"(-?\d+(?:\.\d+)?)px", v)]
            if not nums:
                return None
            has = True
            if len(nums) == 1:
                top = bot = left = right = nums[0]
            elif len(nums) == 2:
                top = bot = nums[0]
                left = right = nums[1]
            elif len(nums) == 3:
                top, left, right = nums
                bot = nums[0]
            else:
                top, right, bot, left = nums
            return top, bot, left, right
        mm = PX_RE.search(v)
        if not mm:
            continue
        n = float(mm.group(1))
        has = True
        if k == "margin-top":
            top = n
        elif k == "margin-bottom":
            bot = n
        elif k == "margin-left":
            left = n
        elif k == "margin-right":
            right = n
    return (top, bot, left, right) if has else None


def _set_margin(style: str, top: float, bottom: float) -> str:
    """把 style 的上下 margin 改成指定值，保留左右（左右 auto 也保留）"""
    m = _margin2(style)
    if m is None:
        return style
    _t, _b, left, right = m
    ds = _decls(style)
    out = []
    done = False
    for k, v in ds:
        if k == "margin":
            out.append(("margin", f"{top:g}px {right:g}px {bottom:g}px {left:g}px"))
            done = True
            continue
        if k == "margin-top":
            out.append((k, f"{top:g}px"))
            done = True
            continue
        if k == "margin-bottom":
            out.append((k, f"{bottom:g}px"))
            done = True
            continue
        out.append((k, v))
    if not done:
        out.append(("margin-top", f"{top:g}px"))
        out.append(("margin-bottom", f"{bottom:g}px"))
    return _join(out)


# 间距簇容差：相差 ≤14px 视为"同一档节奏"，同簇内部才统一
_CLUSTER_TOL = 14.0


def _strip_absolute(html: str) -> tuple:
    """把绝对定位的装饰元素改成"无障碍"的安全写法。返回 (新 html, 处理条数)。

    ⚠️ 实测重灾区（2026-11-28，03 极简 / 06 信息图 / 04 终端风 三篇都有）：
    AI 爱用 `position:absolute; right:-6px; top:-20px` 放大号水印编号，想做出
    "编号压在标题后面"的高级感。但有两个致命问题：
      ① 微信用的是自己的渲染容器，`position:absolute` 常被吃掉 → 编号掉回文档流，
         变成一个孤零零的 64px 大字插在标题上方，或直接压住标题文字；
      ② 父级若没有 `overflow:hidden` + `position:relative` 配对，一旦生效就溢出到
         相邻块，把下一段正文盖掉一半（截图里"02"被标题吃掉一半正是这个）。
    处理方式：**只针对 decoration（无 position:absolute 的正文文字/图片/布局块）之外**
    的绝对定位元素——即字号 ≥40px 或内容为纯数字/纯符号的装饰件 —— 去掉定位改成
    右上角小水印；带实义的绝对定位（如"↑↓"对比图标）保留但去掉负偏移。
    """
    if not html or "position:absolute" not in html.replace(" ", ""):
        return html, 0

    fixed = 0
    out = html
    # 逐个处理"带 position:absolute 的开标签 + 到对应闭标签"的片段
    pat = re.compile(r'<([a-zA-Z][a-zA-Z0-9]*)\b([^>]*position\s*:\s*absolute[^>]*)>', re.I)
    spans = []
    for m in pat.finditer(html):
        tname = m.group(1)
        close = f"</{tname}>"
        end = html.find(close, m.end())
        if end < 0:
            continue
        inner = html[m.end():end]
        spans.append((m.start(), end + len(close), tname, m.group(2), inner))

    for s, e, tname, attrs, inner in reversed(spans):
        st = STYLE_ATTR_RE.search(attrs)
        if not st:
            continue
        raw = st.group(1)
        # 判断是不是装饰件：字号很大，或内容只有数字/符号/英文短标签
        big = False
        fs_m = re.search(r"font-size\s*:\s*([\d.]+)px", raw)
        if fs_m and float(fs_m.group(1)) >= 40:
            big = True
        plain = re.sub(r"<[^>]+>", "", inner).strip()
        deco = bool(plain) and len(plain) <= 4 and re.fullmatch(r"[\d\W_]+", plain or "")
        if not (big or deco):
            continue      # 有实义的绝对定位元素不动（如对比图标）

        # 关键决策：**直接删掉**，不要试图保留。
        # 绝对定位失效后，无论怎么改样式，一个 28px 的"02"单独留在文档流里都是
        # 新增的视觉噪音（孤零零压在标题上方，比原来更丑）。它的唯一作用就是
        # "压在标题背后当水印"，而这个效果在微信里本来就做不出来 —— 删掉才是
        # 正确结果：标题干净、不遮挡、不溢出。
        fixed += 1
        out = out[:s] + out[e:]
    return out, fixed


def rhythm(html: str) -> tuple:
    """统一平铺 section 序列的纵向间距。返回 (新 html, 报告)

    ⚠️ 三条实测教训（2026-11-28）：
    ① 间距主要来自 **margin**，不是 padding。第一版改 padding 完全没效果
       （01 从 32.7 变 34，噪声级别），因为块间距是 `margin-bottom` 撑出来的。
    ② **不能一刀切**：06 信息图里有 9 处 0px 间距 —— 那是连续的 KPI 卡组，
       设计上就该贴紧；全拉开 36px 等于把设计改坏（实测标准差 8.5 → 21.4）。
       所以先按容差把间距聚成簇，**同簇内部**才统一到该簇中位数。
    ③ 簇间距不一致（如 22/24/32/44/56 五档）说明模型每块随手写，这类才要收敛。
    """
    rep = {"gap_before": 0.0, "gap_after": 0.0, "touched": 0, "mode": "skip", "clusters": []}
    if not html or html.count("<section") < 3:
        return html, rep
    tops = _top_sections(html)
    if len(tops) < 3:
        return html, rep

    margins = [_margin2(attrs) for _s, _oe, _cs, _ce, attrs, _d in tops]
    pads = [_pad2(attrs) for _s, _oe, _cs, _ce, attrs, _d in tops]

    def gap_at(i):
        """第 i-1 块与第 i 块之间的视觉间距（margin-bottom+padding-bottom+padding-top+margin-top）"""
        a, b = margins[i - 1], margins[i]
        pa, pb = pads[i - 1], pads[i]
        if a is None or b is None:
            return None
        return a[1] + (pa[1] if pa else 0) + (pb[0] if pb else 0) + b[0]

    gaps = []
    for i in range(1, len(tops)):
        g = gap_at(i)
        if g is not None:
            gaps.append((i, g))
    if len(gaps) < 3:
        return html, rep

    vals = sorted(g for _i, g in gaps)
    med = vals[len(vals) // 2]
    mean = sum(vals) / len(vals)
    sd = math.sqrt(sum((g - mean) ** 2 for g in vals) / len(vals))
    rep["gap_before"] = round(med, 1)
    if sd <= 3.0:
        rep["mode"] = "already-even"
        rep["gap_after"] = round(med, 1)
        return html, rep

    # ── 按容差聚簇 ──
    clusters = []          # [[值...]]
    for v in vals:
        if clusters and abs(v - clusters[-1][-1]) <= _CLUSTER_TOL:
            clusters[-1].append(v)
        elif clusters and abs(v - sum(clusters[-1]) / len(clusters[-1])) <= _CLUSTER_TOL:
            clusters[-1].append(v)
        else:
            clusters.append([v])
    # 每簇目标值 = 该簇中位数吸 4px 网格
    cluster_targets = []
    for c in clusters:
        c_sorted = sorted(c)
        t = _snap_space(c_sorted[len(c_sorted) // 2])
        cluster_targets.append({"vals": c, "n": len(c), "target": t})
    rep["clusters"] = [{"n": c["n"], "target": c["target"]} for c in cluster_targets]

    # 只收敛"成员 ≥2 且确实不齐"的簇
    def target_for(v):
        for c in cluster_targets:
            lo, hi = min(c["vals"]), max(c["vals"])
            if lo - 0.01 <= v <= hi + 0.01 and c["n"] >= 2 and (hi - lo) > 0.5:
                return c["target"]
        return None

    # 逐块算出新的 bottom-margin：间距 = prev.bottom + cur.top（padding 保持不动）
    new_margin = [list(m) if m else [0.0, 0.0, 0.0, 0.0] for m in margins]
    changed_idx = set()
    for i, g in gaps:
        t = target_for(g)
        if t is None:
            continue
        a, b = margins[i - 1], margins[i]
        if a is None or b is None:
            continue
        # 把差值补到当前块的 top（更局部，不会把上一块推向下方内容）
        delta = t - g
        new_margin[i][0] = max(0.0, b[0] + delta)
        changed_idx.add(i)

    if not changed_idx:
        rep["mode"] = "no-op"
        rep["gap_after"] = round(med, 1)
        return html, rep

    edits = []
    for idx in changed_idx:
        s, oe, _cs, _ce, attrs, _d = tops[idx]
        if not attrs:
            continue
        nv = _set_margin(attrs, new_margin[idx][0], new_margin[idx][1])
        if nv == attrs:
            continue
        st = STYLE_ATTR_RE.search(html[s:oe])
        if not st:
            continue
        edits.append((s + st.start(1), s + st.end(1), nv))
    if not edits:
        rep["mode"] = "no-op"
        rep["gap_after"] = round(med, 1)
        return html, rep

    out = html
    for s0, e0, nv in sorted(edits, key=lambda x: x[0], reverse=True):
        out = out[:s0] + nv + out[e0:]
    rep["touched"] = len(edits)
    rep["mode"] = "unified"
    rep["gap_after"] = round(sum(c["target"] * c["n"] for c in cluster_targets) / len(vals), 1)
    return out, rep