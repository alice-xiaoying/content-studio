# -*- coding: utf-8 -*-
"""审美装配 Agent：从组件库抽取组件装配文章（DeepSeek 决策 + 组件库保真结构）

流程：
  1. 解析主题 → 匹配组件库主题（theme_id），取该主题组件目录
  2. 轮1：DeepSeek 根据文章+审美参数，从组件目录选组件并规划结构（JSON）
  3. 从 HTML 库取出选中组件的真实 HTML（微信兼容内联样式，结构保真）
  4. 轮2：DeepSeek 基于组件结构填入文章内容 + 主题配色微调 → 平铺 section HTML
"""
import json
import os
import re
import time

from config import DATA_DIR
from services.ai_service import AiService
from services import component_memory as cmem
from services.retention import number_paragraphs as _number_paragraphs, strip_number_marks

# 第 49 批（2026-11-08）「装配超时」根治：
# 用户实测仍报「超过 240 秒」。压测出真相（backend/_tmp/timing2.py，2793 字文章）：
#   轮1 选组件 20~64s（同一模型波动极大）/ 轮2 拼装 **326s** —— 而 timeout=90 根本拦不住它：
#   httpx 的 timeout 只管**单次读**，模型慢慢吐字可以远超；
#   再叠加候选链 + 退避重试（3 次）→ 240s 外层 wait_for 直接砍断，用户只看到一句超时报错。
# 现在改成「总预算 + 硬 deadline」：每次尝试用 asyncio.wait_for 截断，预算用完立即收口，
# 绝不靠重试把时间放大。数值口径：轮1 ≤100s（只出 JSON 规划），轮2 吃剩下的（≤340s），
# 总预算 420s < 路由外层 440s < 前端 fetch 470s，三层同向递减。
ASSEMBLE_BUDGET = 420.0
ASSEMBLE_R1_TIMEOUT = 100.0
ASSEMBLE_R2_TIMEOUT = 340.0

# 第 53 批：轮2 输出上限。实测真相（D1 真实跑，deepseek-flash）：
#   completion_tokens=8192 里 **reasoning_tokens=8192**，content 是空串 ——
#   这是推理型模型：先思考再写，思考把输出预算吃光，正文一个字都没吐出来（finish=length）。
#   所以不是"模型不想写"，是上限太低。直连实测 16384 / 24576 均被接受，这里给 24576，
#   让「思考 + 整篇 HTML」都装得下；若上游不认（400），调用侧自动退回默认值。
ASM_R2_MAX_TOKENS = int(os.environ.get("CS_ASM_MAX_TOKENS", "24576") or 24576)

COMPACT_RETRY_HINT = """

⚠️ 上一次输出在长文中被截断了。这次请：块数与结构不变，但把每个 section 的样式声明压到最少
（同一属性只写一次、去掉重复装饰与多余嵌套），务必把**所有块**完整输出到结尾。"""


def _strip_fence(text: str) -> str:
    """去掉 ```html 围栏与首尾空白"""
    out = (text or "").strip()
    out = re.sub(r"^```(?:html)?\s*", "", out)
    out = re.sub(r"\s*```$", "", out)
    return out.strip()


def _loads_lenient(raw: str) -> dict:
    """宽松解析：容忍模型把 JSON 写到一半被 max_tokens 截断。

    实测症状（2026-11-28）：轮1 的规划 JSON 在 `"design": "..."` 中途断掉 →
    `Expecting ',' delimiter: line 59 column 6` → 整轮作废降级直出，白等 50s。

    策略：①先正常 parse；②失败则尝试补括号；③仍失败就砍掉最后一个不完整对象，
    闭合数组与根对象，尽量保住已规划好的前 N 个块。
    """
    raw = (raw or "").strip()
    try:
        return json.loads(raw)
    except Exception:
        pass
    for tail in ("}", "]}", '"}]}', '"]}}', "}}"):
        try:
            return json.loads(raw + tail)
        except Exception:
            continue
    for cut in range(len(raw) - 1, 0, -1):
        if raw[cut] != "}":
            continue
        head = raw[:cut + 1]
        for tail in ("]}", "]}", "}]}", "}"):
            try:
                d = json.loads(head + tail)
                if isinstance(d, dict) and d.get("sections"):
                    print(f"[assemble] 轮1 JSON 被截断，已救回 {len(d['sections'])} 个块", flush=True)
                    return d
            except Exception:
                continue
    return {}


def _html_truncated(html: str) -> bool:
    """section 开闭标签数量不一致 = 输出被截断（写到一半断了）"""
    if not html:
        return True
    opens = len(re.findall(r"<section\b", html, re.I))
    closes = len(re.findall(r"</section\s*>", html, re.I))
    return opens != closes


_FAIL_PREFIXES = ("[AI 调用失败", "[调用失败", "[未配置可用的 AI 模型", "[绑定错误")


def _failed(text: str) -> bool:
    t = (text or "").strip()
    return t.startswith(_FAIL_PREFIXES)


def _raise_if_failed(text: str, round_no: int):
    """超时/欠费/限流会把失败文案当正文返回，必须当场报错，别再往下走第三次调用。"""
    if _failed(text):
        raise RuntimeError(f"装配第 {round_no} 轮调用失败：{str(text)[:160]}")

_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
_CATALOG = None
_HTML_LIB = None

# 审美参数 → 提示词片段
AESTHETIC_PROMPTS = {
    "简洁": "风格要求：**简洁克制**——组件数量少（5-7 个），只选最必要的结构组件（引言/章节标题/正文/图片容器/结尾），避免装饰性组件，大量留白，视觉干净。",
    "平衡": "风格要求：**平衡适中**——组件数量 7-10 个，基础结构组件 + 少量点缀（高亮/引用/提示条），整体协调不花哨。",
    "华丽": "风格要求：**精致华丽**——组件数量 10-13 个，充分使用卡片、渐变、装饰元素（引言卡/目录卡/数据卡片/标签胶囊/图文卡/签名区），层次丰富视觉饱满。",
    # 用途向预设（用户说的"商务 / 祝福 / 通知 / 教程"等）：不只管块数，还管气质
    "商务": "风格要求：**商务专业**——组件数量 8-11 个，章节结构清晰、编号规整，多用数据/要点卡片承载事实，"
            "配色克制（主色只用在编号、底线、关键数据上），不用插画感装饰，不用感叹号式文案，整体像一份正式通报。",
    "祝福": "风格要求：**温暖祝福**——组件数量 6-9 个，节奏舒缓、留白多，多用引用块/金句卡/短句独立成段，"
            "句子短、分行多，避免密集信息，结尾有落款或寄语，整体像一封手写信。",
    "通知": "风格要求：**通知公告**——组件数量 7-9 个，把时间/地点/对象/方式拆成清晰信息条，"
            "关键约束（截止时间、资格条件）用提示条或高亮卡单独强调，层级一眼可辨，不加抒情修饰。",
    "教程": "风格要求：**教程干货**——组件数量 9-12 个，步骤用编号/步骤卡分段，"
            "每步有明确动作与小标题，重点结论单独用高亮卡或数据卡，便于跳读和存档。",
    "活动": "风格要求：**活动招募**——组件数量 8-11 个，开头抓人、信息条醒目（时间/地点/方式），"
            "用标签胶囊标注关键词，结尾有明确的行动指令（报名/参与方式），情绪积极但不浮夸。",
}


def _load():
    global _CATALOG, _HTML_LIB
    if _CATALOG is None:
        with open(os.path.join(_DATA_DIR, "component_catalog.json"), encoding="utf-8") as f:
            _CATALOG = json.load(f)
        with open(os.path.join(_DATA_DIR, "component_html_lib.json"), encoding="utf-8") as f:
            _HTML_LIB = json.load(f)
    return _CATALOG, _HTML_LIB


_THEME_META = None


def _theme_meta() -> dict:
    """主题元数据（中文名/用途标签/调性）+ 从真实组件反推的配色画像"""
    global _THEME_META
    if _THEME_META is None:
        base = os.path.join(_DATA_DIR, "theme_meta.json")
        prof = os.path.join(_DATA_DIR, "theme_profiles.json")
        meta = json.load(open(base, encoding="utf-8")) if os.path.exists(base) else {}
        meta.pop("_note", None)
        profiles = json.load(open(prof, encoding="utf-8")) if os.path.exists(prof) else {}
        for k, v in profiles.items():
            meta.setdefault(k, {}).update({"_colors": v})
        _THEME_META = meta
    return _THEME_META


def list_themes() -> list:
    """全部可选主题（给前端选择器 / AI 决策用）"""
    meta = _theme_meta()
    out = []
    for tid, m in meta.items():
        c = (m.get("_colors") or {})
        out.append({
            "id": tid,
            "name": m.get("name") or tid,
            "tags": m.get("tags") or [],
            "tone": m.get("tone") or "",
            "best_for": m.get("best_for") or "",
            "primary": c.get("primary") or "",
            "bg_mode": c.get("bg_mode") or "light",
            "color_family": c.get("color_family") or "",
            "component_count": c.get("component_count") or 0,
        })
    return out


def _score_theme(theme: dict, tid: str, m: dict) -> float:
    """主题与文章调性的匹配分（0~1 的启发式，不做硬编码关键词专表）"""
    hay = " ".join([
        str((theme or {}).get("theme_name") or ""),
        str((theme or {}).get("category") or ""),
        str((theme or {}).get("layout") or ""),
        str((theme or {}).get("image_style") or ""),
        str((theme or {}).get("reason") or ""),
        " ".join((theme or {}).get("components") or []),
    ])
    score = 0.0
    # ① 标签命中：标签越长权重越大（"商务"比"活"更可信）
    for tag in (m.get("tags") or []):
        if tag and tag in hay:
            score += 1.0 + len(tag) * 0.15
    if m.get("name") and m["name"] in hay:
        score += 3.0
    if tid in hay:
        score += 4.0
    # ② 配色一致性：AI 给的主色与主题主色的色相/明暗接近 → 加分
    colors = (theme or {}).get("colors") or {}
    want = str(colors.get("primary") or "")
    got = ((m.get("_colors") or {}).get("primary") or "")
    if want.startswith("#") and got.startswith("#") and len(want) == 7 and len(got) == 7:
        try:
            def rgb(h):
                return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
            import colorsys
            def hsl(h):
                r, g, b = [x / 255 for x in rgb(h)]
                hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
                return hh * 360, ss, ll
            h1, s1, l1 = hsl(want)
            h2, s2, l2 = hsl(got)
            dh = min(abs(h1 - h2), 360 - abs(h1 - h2))
            # 色相接近（<35°）且饱和度都不低 → 真同色系
            if dh < 35 and s1 > 0.18 and s2 > 0.18:
                score += 2.0 * (1 - dh / 35)
            if abs(l1 - l2) < 0.15:
                score += 0.5
        except Exception:
            pass
    # ③ 组件覆盖度：主题组件数越接近需求越合适（略微偏好组件齐全的）
    return score


def _resolve_theme_id(theme: dict) -> str:
    """主题分析结果 → 组件库主题 id

    旧实现是一张 6 条的关键词表，其中 youth/tech/zen 三个 id 在 23 套主题里
    **根本不存在** → 校园/科技/生活类文章全部静默回落到石墨极简，
    这就是"23 套主题做出来都一个样"的根因（2026-11-28 实测 05-event-red 落到 youth、
    03-min-graphite 落到 zen，两个 id 都不存在）。

    现在改成：拿 23 套主题的真实元数据（中文名/用途标签/真实配色）逐条打分，
    取最高分；全部 0 分才回落 graphite-minimal。
    """
    meta = _theme_meta()
    if not meta:
        return "graphite-minimal"
    # 显式指定（前端主题选择器 / 调用方）优先
    want = str((theme or {}).get("theme_id") or (theme or {}).get("theme") or "")
    if want in meta:
        return want
    scored = [(_score_theme(theme, tid, m), tid) for tid, m in meta.items()]
    scored.sort(reverse=True)
    best_score, best_id = scored[0]
    if best_score <= 0:
        return "graphite-minimal"
    return best_id


def _theme_catalog_text(theme_id: str) -> str:
    """该主题的组件目录文本（名字 + 一句话描述）"""
    catalog, _ = _load()
    comps = [c for c in catalog if c["theme"] == theme_id]
    if not comps:
        comps = [c for c in catalog if c["theme"] == "graphite-minimal"]
    lines = []
    for c in comps:
        d = c["desc"].strip()
        lines.append(f"- {c['name']}" + (f"：{d}" if d and d != c["name"] else ""))
    return "\n".join(lines)


def _all_theme_menu() -> str:
    """全部主题菜单（供轮1 自己挑风格，而不是被强制指定一套）"""
    meta = _theme_meta()
    catalog, _ = _load()
    counts = {}
    for c in catalog:
        counts[c["theme"]] = counts.get(c["theme"], 0) + 1
    lines = []
    for tid, m in meta.items():
        tags = "/".join((m.get("tags") or [])[:6])
        lines.append(f"- {tid}｜{m.get('name') or tid}｜{m.get('tone') or ''}｜适用：{m.get('best_for') or ''}"
                     f"｜标签：{tags}｜组件 {counts.get(tid, 0)} 个")
    return "\n".join(lines)


def _get_component_html(theme_id: str, name: str):
    """取组件 HTML（第一个变体；无则 None）"""
    _, lib = _load()
    variants = lib.get(f"{theme_id}::{name}") or lib.get(f"graphite-minimal::{name}")
    if not variants:
        return None
    v = variants[0]
    return v.get("html") or ""


SELECT_THEME_PROMPT = """你是公众号视觉总监。为下面这篇文章挑**一套最贴合的视觉主题**，只输出 JSON：
{{"theme": "主题 id", "reason": "一句话说明为什么这套适合它的用途和调性"}}

【主题菜单】（共 {theme_count} 套，气质各不相同，**不要一律挑极简**）
{theme_menu}

规则：
- 按文章的**用途**（通知/活动/祝福/报告/教程/评论/发布…）和**调性**（正式/温柔/活泼/硬核/安静…）挑最贴合的；
- 用户指定的色系/风格要尊重（给了主色就挑同色系）；
- **不同用途必须选不同主题**：祝福类别用商务蓝、技术发布别用奶油暖调、数据报告别用禅意留白；
- theme 必须是菜单里的 id，一字不差。
"""

SELECT_PROMPT = """你是公众号排版设计师。为下面这篇文章规划组件结构，**只输出 JSON**：
{{
  "sections": [
    {{"component": "组件名（source=library 时必填，来自组件目录）", "source": "library 或 generate", "design": "source=generate 时的原创组件设计说明（配色/结构/装饰要点，source=library 时省略）", "purpose": "这个组件用来放什么内容"}}
  ]
}}
当前主题：{theme_id}（{theme_name}）——{theme_tone}
规则：
- **双轨制**：每个排版块选择一种来源——
  - `library`：从**下方该主题的组件目录**选现有组件（名字必须一字不差）
  - `generate`：**自己设计一个原创组件**（按主题风格从零写，要有设计感：独特的配色层次/装饰细节/信息结构，不要千篇一律的圆角卡片）
- 混合策略：基础结构（引言/章节标题/正文/图片）优先用库组件保证质量；**必须至少 {gen_min} 个块用 generate 原创**（这是体现审美的地方：设计出让人眼前一亮、贴合主题的独特组件，不要用目录里的现成组件）
- 数量：{count_rule}
- 覆盖文章完整结构：开头 → 章节 → 正文 → 配图 → 结尾
- {aesthetic}
- 配图位【插图N】所在段落，选择图片容器类组件
- 只输出 JSON
"""

GEOMETRY_PROMPT = """【几何语汇 · 必须遵守 —— 这是"设计感"与"AI 堆砌"的分界线】

❌ 禁止的默认形态（这是 AI 味最重的来源）：
- 整篇白底 + 一个个等宽矩形卡片自上而下排列
- 每张图片只用 `border:1px solid #E5E5E5` 或 `border-radius:8px` 简单包一下
- 所有 section 的左右边界完全对齐（同一 x 坐标），通篇零斜切、零出血、零叠压
- 用"大框套小框"制造层次（外框 padding + 内框 border，本质仍是同心矩形）

✅ 必须使用的构造手法（**每篇文章至少用 4 种，且至少出现 2 次出血或叠压**）：

1) **斜切色带** —— 章节分隔/页眉带不要用水平矩形，用 `transform:skewX(-10deg)`（**至少 5 度**，
   4 度在手机上基本看不出来），内部文字再用 `skewX(10deg)` 转正。
   左端用 `margin:0 -22px` 顶到画布边缘（出血）。
   例：`<section style="background:#018B71;transform:skewX(-10deg);padding:18px 22px;margin:0 -22px;"><section style="transform:skewX(10deg);color:#fff;font-size:18px;letter-spacing:1px;">标题</section></section>`

2) **双层错位垫底** —— 图片不要加灰描边，用 **box-shadow 双偏移**让背后露出两条不同颜色的窄边：
   `box-shadow:10px -10px 0 0 #EDD5AF,-10px 10px 0 0 #018B71;`
   这是"设计过"与"框住了"最直接的区别，**每篇至少用一次**。

3) **出血水印** —— 色块或巨型文字顶到左右边缘（`margin:0 -22px`），
   例如页尾一条大号**半透明**西文字：
   `font-size:64px;font-style:italic;color:rgba(204,106,30,0.16);white-space:nowrap;`
   ⚠️ 必须是 `rgba()` 带透明度，**不要用实色**——实色大字会盖住正文，半透明才是水印。

4) **跨栏叠压** —— 图片用负 margin 超出内容区，压到栏缝或色块上：
   `margin-left:-6%;margin-right:-14%;`（配合 `width:100%`）。
   拼贴感就来自"元素不是严格待在格子里"。

5) **错落（非对齐）** —— 双栏/三栏面板的顶边故意不在同一水平线，
   用 `transform:translateY(-24px)` / `translateY(-12px)` 错开。

6) **异形裁切** —— 图片用不对称圆角（`border-radius:90px 90px 0 0` 拱顶）、
   或一侧大圆角（`border-radius:0 40px 0 40px`），不要四边同值。

7) **幽灵字标题** —— 温柔/祝福/节气类：标题后垫一行超大低透明度斜体西文
   （`font-size:44px;font-style:italic;color:rgba(232,184,75,.34);margin-bottom:-22px;`），
   中文标题压在它前面。

8) **四段式组标题** —— 竖条（9×40 实色）+ 中文主标（19px）+ 疏排英文副标（11px,letter-spacing:1.5px）
   + 对侧粗体序号（24px）。用 flex 横排，不要靠 absolute 定位。

9) **图片组合不等大** —— 一组图不要等分。用"两上一下"（上两栏 flex:1 + 下方通栏）
   或"左宽右两窄"（60% + 40%）。等分网格是最典型的模板感。

10) **引文块用竖线** —— 不要加引号字符，用 `border-left:3px solid <主色>` + 左缩进 16px。

【硬约束】
- 仍然**禁止 position:absolute**；上述效果全部用 flex / 负 margin / transform / box-shadow / 渐变 实现
- 斜切与出血都不要超过画布（负 margin 只向外，不向内挤压正文）
- 同一手法不要连续用超过 3 次，避免变成新的套路
"""

ASSEMBLE_PROMPT = """你是公众号排版工程师。把文章内容装配成**平铺的 <section> 标签序列**：
- 每个排版块是一个 <section>（内联样式），不要任何外层包裹（不要 <div> 包所有内容）
- **微信编辑器限制（必须遵守）**：①只能用 <section> 标签，禁止 <div>（微信会吃掉 div 内联样式）；②全内联样式，禁止 <style>/class/外部 CSS；③禁止 <figure>/<figcaption>/<article>/<main> 等语义标签；④img 标签极简（只 src + style，不加多余属性）；⑤不要用浏览器默认样式（默认引用/无样式列表/默认表格）——引用、列表、表格、卡片都要有明确内联样式
- **支持嵌套**：外层 section 内部可以嵌套多个 section（卡片组/双栏/图文组合/信息卡簇），做出层次感——这是专业公众号排版（秀米/135 级别）的密度和精致度来源；嵌套 section 会被编辑器识别为嵌套积木
- **布局多样性**：每个 section 的视觉形式尽量不同（引言卡/图文组合/列表卡/引用块/分割线/签名区交替），相邻 section 不要雷同
- **两种组件来源**：
  1. 【库组件】基于给定的组件 HTML 结构：保留结构/样式，把示例文字替换为文章对应内容
  2. 【原创组件】自己从零设计：按「原创设计说明」写 section HTML——要有真正好的设计感（独特的配色层次、精致的装饰细节：渐变/阴影/描边/编号/标签/图标/引线/色块等组合运用、讲究的信息结构与留白节奏），避免模板化；样式必须**内联**、**微信兼容**（可用 flex/渐变/圆角/阴影/背景，不要外部 CSS/JS/媒体查询）
- 组件未覆盖的文章段落，用简洁的正文 section 补齐（风格与整体一致）
- **不得删减原文**：文章里的每一段都要出现在装配结果里（可以调整顺序、合并同主题段落，但不能整段丢掉；
  用户写/生成的字数就是最终字数，装配只负责排版美化）
- **逐段覆盖（第 53 批 A2）**：文章以 `§N` 编号逐段给出，**每个 §N 的文字都必须出现在输出里**，
  一个都不许漏；`§N` 这个编号本身**不要**写进 HTML（它只是给你对账用的锚点）。
- 配色：贴合主题方案 colors（primary/secondary/accent/bg/text）
- 配图位：【插图N】按顺序对应图片列表第 N 张，替换为 <img src="对应图片URL" style="max-width:100%;height:auto;display:block;border-radius:8px;margin:12px 0;">；
  **图片一律整张显示，禁止裁剪**：禁止 object-fit:cover/contain、禁止给 img 写固定 height，也禁止把图片塞进钉死高度 + overflow:hidden 的容器（比例不一致就会把原图切掉，用户无法接受）
- 图片不足才留占位 div
- 图片列表数量 = 用户实际提供的图片数，不要额外发明图片
- {aesthetic}
- **禁止绝对定位**：不要用 `position:absolute` / `top` / `left` / `right` / `z-index` 做任何装饰
  （微信渲染容器吃 `position:absolute`，水印编号会掉回文档流压住标题、或溢出盖住相邻正文）。
  想要"编号/水印"效果，用 flex 横向排列（编号 section + 标题 section）或直接写在标题里
- **字号只用这几档**：10 / 11 / 12 / 13 / 14 / 15 / 16 / 18 / 20 / 22 / 24 / 28 / 32 / 40 / 48；
  正文统一 15px（最小不低于 15px，手机阅读底线），行高 1.8~1.9；
  不要写 9.5 / 11.5 / 12.5 / 13.5 这类半像素字号
- **间距只用 4 的倍数**：4 / 8 / 12 / 16 / 20 / 24 / 28 / 32 / 40 / 48；同一层级的块间距保持一致
- **一段内容只写一次**：同一句话不要既做成卡片/结论条、又保留一个正文段落
{geometry}
- 只输出 section 标签序列
主题配色：{colors}
"""


async def assemble(article: str, theme: dict, images: list, aesthetic: str = "平衡"):
    """主入口：返回平铺 section HTML

    旧「学习模板参考」（template_id → learned_templates.json 的文字描述）已下线：
    学习统一走风格库（编译器量画像），版式收敛由 routes/ai.py 在装配后调
    style_library.compose_article 完成，比让 AI 读文字描述准得多。
    """
    catalog, _ = _load()
    aesthetic = aesthetic if aesthetic in AESTHETIC_PROMPTS else "平衡"
    ast_prompt = AESTHETIC_PROMPTS[aesthetic]
    count_rule = {"简洁": "5-7 个", "平衡": "7-10 个", "华丽": "12-16 个",
                  "商务": "8-11 个", "祝福": "6-9 个", "通知": "7-9 个",
                  "教程": "9-12 个", "活动": "8-11 个"}.get(aesthetic, "7-10 个")
    # 默认主题（按调性打分）—— AI 可在轮0 覆盖它
    theme_id = _resolve_theme_id(theme)
    auto_theme = not (str((theme or {}).get("theme_id") or (theme or {}).get("theme") or ""))

    # ===== 轮0：AI 自选主题（仅在调用方未显式指定时；失败就退回打分结果）=====
    t_start = time.monotonic()
    deadline = t_start + ASSEMBLE_BUDGET
    meta = _theme_meta()
    theme_menu = _all_theme_menu()
    if auto_theme and len(meta) > 1:
        try:
            pick = await AiService.chat_deepseek(
                SELECT_THEME_PROMPT.format(theme_count=len(meta), theme_menu=theme_menu),
                f"文章内容：\n{article[:3000]}\n\n用户指定的风格：\n"
                f"{json.dumps({k: v for k, v in (theme or {}).items() if k in ('theme_name','category','colors','layout','image_style')}, ensure_ascii=False)[:800]}",
                temperature=0.5,
                # 轮0 只出一个小 JSON，给 40s 足够；失败不阻塞，用打分结果兜底
                timeout=min(40.0, max(10.0, deadline - time.monotonic() - 10)),
                deadline=deadline,
            )
            if not _failed(pick):
                mm = re.search(r"\{.*\}", pick or "", re.DOTALL)
                if mm:
                    pj = json.loads(mm.group())
                    ptid = str(pj.get("theme") or "").strip()
                    if ptid in meta:
                        if ptid != theme_id:
                            print(f"[assemble] AI 换主题 {theme_id} → {ptid}（{meta[ptid].get('name')}）"
                                  f"：{str(pj.get('reason') or '')[:60]}", flush=True)
                        theme_id = ptid
        except Exception as e:
            print(f"[assemble] 轮0 选主题失败（用打分兜底 {theme_id}）: {e}", flush=True)
    theme_label = meta.get(theme_id, {}).get("name") or theme_id
    theme_tone = meta.get(theme_id, {}).get("tone") or ""
    catalog_text = _theme_catalog_text(theme_id)

    # ===== 轮1：选组件 + 结构规划（双轨：library 库组件 / generate 原创组件） =====
    gen_min = {"简洁": "1", "平衡": "2", "华丽": "3", "商务": "2", "祝福": "1",
               "通知": "1", "教程": "2", "活动": "2"}.get(aesthetic, "2")
    select_prompt = SELECT_PROMPT.format(
        count_rule=count_rule, aesthetic=ast_prompt, gen_min=gen_min,
        theme_id=theme_id, theme_name=theme_label, theme_tone=theme_tone,
    )
    user1 = f"文章内容：\n{article[:4000]}\n\n组件目录（{theme_id}）：\n{catalog_text}"
    # 历史原创组件（AI 自己以前设计过、且通过质检的）——让它能复用而不是每次从零想
    memo = cmem.menu_text(theme_id, 6)
    if memo:
        user1 += f"\n\n历史原创组件（你自己以前为这个主题设计的，通过质检，可以像库组件一样选）：\n{memo}\n" \
                 f"（选用时 source 写 library、component 写「原创沉淀·xxxxxx」）"
    result1 = await AiService.chat_deepseek(
        select_prompt,
        user1,
        temperature=0.45,
        timeout=ASSEMBLE_R1_TIMEOUT,
        deadline=deadline,
        # 轮1 只输出一个组件规划 JSON。实测见过 reasoning 把预算吃光、
        # JSON 写到第 59 行被截（`Expecting ',' delimiter`）→ 整轮白跑降级直出。
        # 给足 max_tokens 让「思考 + JSON」都装得下。
        extra_params={"max_tokens": int(os.environ.get("CS_ASM_R1_MAX_TOKENS", "16384") or 16384)},
    )
    print(f"[assemble] 轮1 完成 {time.monotonic() - t_start:.1f}s / {len(result1 or '')} 字", flush=True)
    _raise_if_failed(result1, 1)
    match = re.search(r"\{.*\}", result1, re.DOTALL)
    if not match:
        raise ValueError("AI 未返回有效的组件规划 JSON")
    plan = _loads_lenient(match.group())

    sections_plan = []
    if isinstance(plan, dict):
        sections_plan = plan.get("sections") or []
    if not sections_plan:
        # 兜底：整篇文章作为一个正文块
        sections_plan = [{"component": "正文", "source": "library", "purpose": "文章正文"}]

    # 分轨：library → 取组件 HTML；generate → 收集原创设计要求
    comp_blocks = []
    gen_blocks = []
    used_components = []
    for sp in sections_plan[:14]:
        source = str(sp.get("source") or "library")
        cname = str(sp.get("component") or "").strip()
        purpose = str(sp.get("purpose") or "")
        if source == "generate" or not cname:
            design = str(sp.get("design") or cname or "原创设计组件")
            gen_blocks.append(f"【原创组件 {len(gen_blocks) + 1}】用途：{purpose}\n设计说明：{design[:300]}")
        else:
            html = _get_component_html(theme_id, cname)
            if html:
                comp_blocks.append(f"【库组件：{cname}】用途：{purpose}\n{html[:2200]}")
                used_components.append(cname)
            elif cname.startswith("原创沉淀"):
                # 历史原创组件复用
                key = cname.split("·")[-1].strip()
                hit = next((x for x in cmem.list_for_theme(theme_id, 50)
                            if x["key"].endswith(key)), None)
                if hit and hit.get("html"):
                    comp_blocks.append(f"【原创沉淀组件（{hit.get('purpose') or ''}）】用途：{purpose}\n"
                                       f"{hit['html'][:2200]}")
                    used_components.append(cname)
                else:
                    gen_blocks.append(f"【原创组件 {len(gen_blocks) + 1}】用途：{purpose}\n"
                                      f"设计说明：按 {purpose} 设计一个原创组件")
            else:
                fuzzy = _fuzzy_find_component(theme_id, cname)
                if fuzzy:
                    comp_blocks.append(f"【库组件：{fuzzy[0]}（由「{cname}」近似匹配）】用途：{purpose}\n{fuzzy[1][:2200]}")
                    used_components.append(fuzzy[0])
                else:
                    gen_blocks.append(f"【原创组件 {len(gen_blocks) + 1}】用途：{purpose}\n设计说明：按 {cname} 设计一个原创组件")

    if not comp_blocks and not gen_blocks:
        raise ValueError("未找到可用组件")

    # ===== 轮2：拼装（库组件填内容 + 原创组件从零设计） =====
    colors = json.dumps((theme or {}).get("colors") or {}, ensure_ascii=False)[:800]
    # 主题真实主色也告诉模型（用户的配色可能和主题不搭，至少给它一个正确基准）
    tcolors = (meta.get(theme_id, {}) or {}).get("_colors") or {}
    if tcolors.get("primary"):
        colors += f"\n主题真实主色（该主题组件的原生配色，优先跟它保持一致）：{tcolors.get('primary')}"
    images_json = json.dumps([{"name": im.get("name", ""), "url": im.get("url", "")} for im in (images or [])], ensure_ascii=False)[:1000]
    assemble_prompt = ASSEMBLE_PROMPT.format(
        colors=colors, aesthetic=ast_prompt, geometry=GEOMETRY_PROMPT)
    parts = []
    if comp_blocks:
        parts.append("可用库组件结构（基于它们做骨架）：\n" + "\n\n".join(comp_blocks))
    if gen_blocks:
        parts.append("需要原创设计的组件（从零写，要有设计感）：\n" + "\n\n".join(gen_blocks))
    numbered, para_n = _number_paragraphs(article)
    user2 = f"文章内容（共 {para_n} 段，按 §N 编号）：\n{numbered}\n\n" + "\n\n".join(parts) + f"\n\n图片列表（顺序对应插图号）：{images_json}"
    print(f"[assemble] 轮2 开始（剩余预算 {deadline - time.monotonic():.1f}s）", flush=True)
    asm_meta: dict = {}
    r2_extra = {"max_tokens": ASM_R2_MAX_TOKENS}
    result2 = await AiService.chat_deepseek(
        assemble_prompt,
        user2,
        temperature=0.5,
        # 轮2 是整篇 HTML（长文实测可到 300s+）：吃预算剩下的时间，留 3s 给收尾
        timeout=min(ASSEMBLE_R2_TIMEOUT, max(30.0, deadline - time.monotonic() - 3)),
        deadline=deadline,
        meta=asm_meta,
        extra_params=r2_extra,
    )
    if _failed(result2) and ASM_R2_MAX_TOKENS != 4096:
        # 上游不认大 max_tokens（400）时退回默认值再试一次，别因为"想给更长输出"反而彻底失败
        print(f"[assemble] 轮2 放大 max_tokens 失败（{str(result2)[:80]}）→ 退回 4096 重试", flush=True)
        r2_extra = {}
        asm_meta = {}
        result2 = await AiService.chat_deepseek(
            assemble_prompt,
            user2,
            temperature=0.5,
            timeout=min(ASSEMBLE_R2_TIMEOUT, max(30.0, deadline - time.monotonic() - 3)),
            deadline=deadline,
            meta=asm_meta,
        )
    print(f"[assemble] 轮2 完成 {time.monotonic() - t_start:.1f}s / {len(result2 or '')} 字 "
          f"finish={asm_meta.get('finish_reason')} usage={asm_meta.get('usage')} "
          f"reasoning={asm_meta.get('reasoning_len')}", flush=True)
    _raise_if_failed(result2, 2)
    html = strip_number_marks(_strip_fence(result2))
    warn = ""
    # ── 输出完整性（第 49 批）──────────────────────────────────────
    # 用户：「做出来怎么这么短」。实测发现另一条原因：模型（尤其小模型/限流时）
    # 会把整篇 section 序列**写到一半就断**（finish_reason=length，或最后一个 <section> 没闭合），
    # 前端拿到半篇文章还以为成功了。这里先识别，再给一次「压缩输出」的机会，仍不完整就明确告警。
    if _html_truncated(html) or asm_meta.get("finish_reason") == "length":
        left = deadline - time.monotonic()
        print(f"[assemble] 轮2 输出不完整（finish={asm_meta.get('finish_reason')}，剩余 {left:.0f}s）→ 压缩重试", flush=True)
        best = html
        if left > 140:
            meta2: dict = {}
            retry = await AiService.chat_deepseek(
                assemble_prompt + COMPACT_RETRY_HINT,
                user2,
                temperature=0.4,
                timeout=min(ASSEMBLE_R2_TIMEOUT, left - 3),
                deadline=deadline,
                meta=meta2,
                extra_params=r2_extra,
            )
            if not _failed(retry):
                html2 = strip_number_marks(_strip_fence(retry))
                print(f"[assemble] 压缩重试 {len(html2)} 字 finish={meta2.get('finish_reason')}", flush=True)
                if html2 and not _html_truncated(html2):
                    best = html2          # 完整输出优先
                elif len(html2 or "") > len(best or ""):
                    best = html2          # 都残就留更长的，交回路上层修骨架+补原文
        html = best
        # 第 53 批：两次都空（实测出现过 finish=length + 0 字，正文全被 reasoning 吃掉）时
        # **不能再把空 HTML 当成功返回** —— 前端会拿到空文档，预览/导出连锁失败。
        # 抛错让路由走「直出兜底」（单轮、prompt 更短，成数更高）。
        if not (html or "").strip():
            raise RuntimeError("装配模型连续返回空内容（finish=length），改用直出兜底")
        if _html_truncated(html):
            warn = ("模型输出被截断：已修好骨架并按原文补齐缺失段落（补的是朴素正文）；"
                    "想要更好版式可把「审美」改成「简洁」重跑")

    # ── 原创组件沉淀（component_memory）───────────────────────────
    # 用户要的是「AI 自主开发组件」——设计完就丢，等于每次都从零猜，质量不稳定。
    # 这里把本次 generate 轨道产出的、且通过质检的组件收进 components_generated.json，
    # 下次同主题装配时它会出现在轮1 的组件目录里（标注「原创沉淀」）。
    saved_comps = 0
    try:
        if gen_blocks and not _html_truncated(html):
            plan_secs = [sp for sp in sections_plan if str(sp.get("source") or "") == "generate"]
            for g in cmem.split_generated(html, plan_secs):
                if cmem.save_component(g.get("html") or "", theme_id, g.get("purpose") or ""):
                    saved_comps += 1
            if saved_comps:
                print(f"[assemble] 原创组件入库 {saved_comps} 个（theme={theme_id}）", flush=True)
    except Exception as e:
        print(f"[assemble] 原创组件入库失败（不影响结果）: {e}", flush=True)

    return html, theme_id, theme_label, used_components, gen_blocks, warn


# ─────────────────────────────────────────────────────────────
# 第 48 批（2026-11-08）：配图**默认不裁剪**
# 用户复报：「AI 装配出来的图被裁掉了，原图被完完全全裁掉一块；
#   能不能先整张放上去，让用户自己在文章里决定要不要裁？」
# AI 很爱写 `height:300px;object-fit:cover`（想填满图片容器槽位），
# 一旦图片比例和槽位不一致，原图就被上下/左右切掉。
# 这里做**代码级**归一化（不靠提示词自觉）：
#   ① img 去掉 object-fit / 固定 height / 固定 width → max-width:100%;height:auto
#   ② 直接包住 img 的那层 section 去掉固定 height 与 overflow:hidden（否则还是把图切掉）
# 想裁剪的用户后面可以用选中图片 → 📐 尺寸面板自己设高度/裁剪，主动权交回用户。
_MEDIA_TOKEN_RE = re.compile(r"<section\b[^>]*>|</section\s*>|<img\b[^>]*?/?>", re.I)
_ATTR_RE = re.compile(r'([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*"([^"]*)"')


def _style_decls(style: str):
    out = []
    for chunk in (style or "").split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        k, _, v = chunk.partition(":")
        out.append((k.strip().lower(), v.strip(), chunk))
    return out


def _set_attrs(tag: str, attrs: dict) -> str:
    """按 attrs 重建标签（保序：原有属性顺序，缺的补在末尾）"""
    name = re.match(r"<\s*([a-zA-Z0-9]+)", tag).group(1)
    order = [m.group(1) for m in _ATTR_RE.finditer(tag)]
    seen = []
    parts = []
    for k in order:
        if k in attrs and k not in seen:
            parts.append(f'{k}="{attrs[k]}"')
            seen.append(k)
    for k, v in attrs.items():
        if k not in seen:
            parts.append(f'{k}="{v}"')
    tail = "/" if tag.rstrip().endswith("/") else ""
    return f"<{name} " + " ".join(parts) + tail + ">"


def _drop_decls(style: str, drop) -> str:
    keep = []
    for k, _v, raw in _style_decls(style):
        if k in drop:
            continue
        keep.append(raw)
    return ";".join(keep)


def normalize_images(html: str) -> str:
    """把装配结果里的图片改成「整张显示」：不裁剪、不变形，尺寸交给用户后调。"""
    if not html or "<img" not in html.lower():
        return html
    edits = []          # [(start, end, 新标签)]
    stack = []          # [(start, end, attrs, style)]
    for m in _MEDIA_TOKEN_RE.finditer(html):
        tok = m.group(0)
        low = tok.lower()
        if low.startswith("</section"):
            if stack:
                stack.pop()
            continue
        attrs = {k: v for k, v in _ATTR_RE.findall(tok)}
        if low.startswith("<section"):
            stack.append((m.start(), m.end(), attrs, attrs.get("style", "")))
            continue
        # ── <img>：去掉固定高宽 / object-fit，改成"整张显示、等比缩放" ──
        st = attrs.get("style", "")
        kept = _drop_decls(st, {"object-fit", "object-position", "height", "width", "aspect-ratio",
                                "min-height", "max-height", "flex", "flex-basis"})
        have = {k for k, _v, _r in _style_decls(kept)}
        extra = [d for d in ("max-width:100%", "height:auto", "display:block")
                 if d.split(":")[0] not in have]
        attrs["style"] = ";".join(([kept] if kept else []) + extra)
        for a in ("width", "height", "object-fit", "loading"):   # 标签上的尺寸属性也去掉
            attrs.pop(a, None)
        edits.append((m.start(), m.end(), _set_attrs(tok, attrs)))
        # ── 直接父级 section：去掉钉死的高度与 overflow:hidden，否则图还是被切 ──
        if stack:
            s_start, s_end, s_attrs, s_style = stack[-1]
            if re.search(r"(^|;)\s*(height|min-height|max-height|overflow)\s*:", s_style):
                new_style = _drop_decls(s_style, {"height", "min-height", "max-height", "overflow"})
                s_attrs = dict(s_attrs)
                if new_style:
                    s_attrs["style"] = new_style
                else:
                    s_attrs.pop("style", None)
                stack[-1] = (s_start, s_end, s_attrs, new_style)
                edits.append((s_start, s_end, _set_attrs(html[s_start:s_end], s_attrs)))
    if not edits:
        return html
    out = html
    applied = set()
    for start, end, tag in sorted(edits, key=lambda x: x[0], reverse=True):
        if start in applied:      # 同一 token 只替换一次（img 与其父 section 不会重号）
            continue
        applied.add(start)
        out = out[:start] + tag + out[end:]
    return out


# ─────────────────────────────────────────────────────────────
# 对比度自愈（2026-11-28）
# 实测：终端风（暗色主题）在**白底正文区**里写了 #d4d4d4 的正文色
# → 对比度 1.48:1，手机上几乎看不见。暗色主题最容易犯这个错：
# 提示词说"配色跟主题一致"，模型就把暗色主题的浅色文字搬到白底 section 上。
# 这类问题是**可代码修的**：解析每个文字元素的 color 和它最近的不透明背景，
# 低于阈值就按"同色相、拉高明暗差"的方式就地改成可读色，不靠模型自觉。
_MIN_CONTRAST = 3.0
# 一次扫完：开标签 / 闭标签；span 也要参与，因为「背景色高亮块」常写成
# `<span style="background:#0891B2;color:#fff">`（自身有背景，只认 section 会判错）
_SCAN_RE = re.compile(r"<(/?)(section|p|span|strong|em|b|i|h[1-6])\b([^>]*)>", re.I)
_STYLE_RE = re.compile(r'style\s*=\s*"([^"]*)"', re.I)


def _hex_to_rgb(h: str):
    h = (h or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return None
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def _rel_lum(rgb):
    def f(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _contrast(fg, bg) -> float:
    a, b = _rel_lum(fg), _rel_lum(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def _parse_bg(style: str):
    """从 style 里取背景色：background-color 优先，其次 background / 渐变首色。"""
    decls = {}
    for chunk in (style or "").split(";"):
        k, _, v = chunk.partition(":")
        if k.strip():
            decls[k.strip().lower()] = v.strip()
    for key in ("background-color", "background", "background-image"):
        v = decls.get(key)
        if not v:
            continue
        # 渐变：取"最不透明的那个色标"。为什么不是首色（2026-11-28 实测 02 那篇）：
        # `linear-gradient(to bottom,#FDA4AF 0%,rgba(253,164,175,0) 100%)` 是
        # "粉色渐隐到全透明"，文字落在下半部分（接近透明白底），按首色算是粉底
        # → 判出 4.37:1 勉强过；但真正最难读的位置在渐隐端，且首色根本不是文字所在。
        # 取不透明度最高的色标，再与白底混合，得到的是"文字实际压着的那层色"。
        gm = re.findall(r"rgba?\([^)]+\)|#[0-9A-Fa-f]{3,8}", v)
        if len(gm) >= 2 and ("gradient" in v):
            best, best_a = None, -1.0
            for tok in gm:
                if tok.startswith("#"):
                    rgb = _hex_to_rgb(tok)
                    a = 1.0
                else:
                    nn = [float(x) for x in re.findall(r"[\d.]+", tok)]
                    if len(nn) < 3:
                        continue
                    rgb = tuple(int(x) for x in nn[:3])
                    a = nn[3] if len(nn) > 3 else 1.0
                if rgb is None:
                    continue
                if a > best_a:
                    best, best_a = (rgb, a), a
            # ⚠️ 装饰性叠加层不能当背景（2026-11-28 实测 06 那篇，血案）。
            # 模型在深色卡上画"网格纹"：
            #   repeating-linear-gradient(0deg, rgba(56,189,248,.10) 0,
            #                             rgba(56,189,248,.10) 1px, transparent 1px, transparent 12px)
            # 这是 10% 透明度的装饰细线压在**深色卡**上。旧逻辑取"最不透明色标"
            # (0.10)、再往白底混合 → 判成 rgb(235,248,254) 近白背景，
            # 于是把本该在深底上的 #38BDF8 亮蓝数字"修正"成 #0789C3 深蓝
            # —— 反而把一篇好文章改坏（实测 4 处 KPI 数字被打废）。
            # 正确判据：整条渐变若含透明色标（含 transparent 关键字），或最大
            # 不透明度仍低于 0.6，它只是叠加装饰/渐隐，真正背景在更外层 → 返回 None
            # 让父链去决定。这与探针 _contrast_audit.mjs 的口径一致。
            has_transparent_kw = re.search(r"\btransparent\b", v) is not None
            if has_transparent_kw or (best and best_a < 0.6):
                return None
            if best:
                rgb, a = best
                return _blend(rgb, a, (255, 255, 255)) if a < 0.99 else rgb
        m = re.search(r"#([0-9A-Fa-f]{3,6})", v)
        if m:
            return _hex_to_rgb(m.group(1))
        m = re.search(r"rgba?\(([^)]+)\)", v)
        if m:
            n = [float(x) for x in re.findall(r"[\d.]+", m.group(1))]
            if len(n) >= 3 and (len(n) < 4 or n[3] >= 0.9):
                return tuple(int(x) for x in n[:3])
    return None


_RGBA_RE = re.compile(r"rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*(?:,\s*([\d.]+)\s*)?\)")


def _blend(fg, alpha, bg):
    """半透明前景叠在不透明背景上的实际颜色"""
    return tuple(int(round(f * alpha + b * (1 - alpha))) for f, b in zip(fg, bg))


def _text_color(style: str):
    """解析 color → (rgb, alpha)。支持 #hex 与 rgb()/rgba()。

    ⚠️ 必须先解析 alpha（2026-11-28 实测 06 那篇）：
    模型爱写 `color:rgba(255,255,255,0.6)` 做「弱化」效果，但底色是**浅灰渐变**
    （#64748B→#334155）时，60% 白叠上去是 #A0A6AF —— 对比度 1.9:1，几乎看不见。
    只认 `#hex` 的旧实现连这些节点都没扫到，完全漏修。
    """
    m = re.search(r"(?:^|;)\s*color\s*:\s*(#[0-9A-Fa-f]{3,6}|rgba?\([^)]+\))", style or "")
    if not m:
        return None, 1.0
    raw = m.group(1)
    if raw.startswith("#"):
        return _hex_to_rgb(raw), 1.0
    n = [float(x) for x in re.findall(r"[\d.]+", raw)]
    if len(n) < 3:
        return None, 1.0
    a = n[3] if len(n) > 3 else 1.0
    return tuple(int(x) for x in n[:3]), a


def _is_off_palette(fg, bg) -> bool:
    """低饱和灰字压在饱和色背景上 → 是"模型随手写了个灰"，不是设计意图。

    实测（2026-11-28 01 那篇）：深蓝渐变 KPI 卡上的大数字写成 `#948989`（灰褐），
    对比度 3.06:1 刚好过 3:1 门槛，所以纯按对比度的规则会放过它 ——
    但读者看到的是「蓝底上一坨脏灰」，比看不清更难受。
    WCAG 允许大字号用 3:1，**设计上不允许**品牌色底上出现无色相的灰。
    """
    import colorsys
    def hsl(rgb):
        return colorsys.rgb_to_hls(*[x / 255 for x in rgb])
    _fh, fl, fs = hsl(fg)
    _bh, _bl, bs = hsl(bg)
    # 纯白/纯黑本身**就是**彩色底上的正解，不算"脏灰"。
    # 实测（2026-11-28 01 那篇复查）：`#FAFAFA` 压在 `#2563EB` 上 4.95:1 完全可读，
    # 却因饱和度 0 被判 off_palette → 反复"修"成同一个值，虚报 5 条不幂等。
    # 只有"中间调的无色相灰"才是模型随手写的、需要换掉的。
    if fl <= 0.12 or fl >= 0.93:
        return False
    return fs < 0.15 and bs > 0.25


def _font_size_of(style: str) -> float:
    """取内联 font-size（px）。取不到返回 0（未知 → 按正文处理）。"""
    m = re.search(r"(?:^|;)\s*font-size\s*:\s*([\d.]+)px", style or "")
    return float(m.group(1)) if m else 0.0


def _min_contrast_for(style: str, inherited_px: float = 0.0) -> float:
    """按 WCAG 2.1 AA 取该文字的最低对比度门槛。

    ⚠️ 这里踩过一个很隐蔽的坑（2026-11-28 06 那篇复查）：
    一直用 3.0 当唯一门槛，`_fix_color_for_bg` 又只扫到「刚过 3:1」就停，
    结果满篇小标签全都停在 3.09~3.35 —— **探针判 PASS，肉眼一片发灰**。
    根因是 3:1 只是**大字号**的下限（≥24px，或 ≥18.66px 且 bold）；
    正文/小字的标准是 4.5:1。门槛定错，修出来的东西就刚好卡在不可读边缘。

    现在按字号分档：大字号 3:1，其余 4.5:1。宁可多提亮一点，不要卡在边缘。
    """
    fs = _font_size_of(style) or inherited_px
    if fs >= 24:
        return 3.0
    if fs >= 18.66:
        return 3.0          # 粗体大字号也走 3:1（保守起见仍要求字号够大才放宽）
    return 4.5


def _fix_color_for_bg(fg, bg, target: float = _MIN_CONTRAST):
    """同色相地拉高明暗差，返回可读的 6 位 hex（大写）。

    ⚠️ 关键：**保持原色的明暗方向**，不要无条件"亮背景就压暗"。
    实测血案（2026-11-28）：暗色主题最外层 `<section style="color:#C9D1D9">`
    父链无背景（整篇 section 序列，最外层就是白的），按"白底→压暗"会把它改成
    `#6F849A`，看着像修好了；但同一份 HTML 若被包进暗色容器就是灾难。
    更稳的做法：先试"往原来的方向走"（原本偏亮就更亮，偏暗就更暗），
    只有走不通才反向。

    ⚠️ 第二条（2026-11-28 实测 01 那篇）：**低饱和的灰系前景色不做同色相提亮**。
    模型在深蓝渐变卡上给 KPI 数字写了 `#948989`（灰褐），同色相提到 `#D8D4D4`
    对比度是够了，但视觉上仍是一块"脏灰" —— 蓝底上的数字本来该是纯白。
    判据：前景色饱和度 < 0.12（近乎无色）且背景有明确色相 → 直接取中性黑白，
    这才是"没有色相意图"时该有的结果。
    """
    import colorsys
    r, g, b = [x / 255 for x in fg]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    bg_r, bg_g, bg_b = [x / 255 for x in bg]
    _bh, _bl, bg_s = colorsys.rgb_to_hls(bg_r, bg_g, bg_b)
    black, white = "#0A0A0A", "#FAFAFA"

    def neutral(bg_rgb):
        """纯黑/纯白里取对比度高的那个。

        ⚠️ 不能用「背景 rel_lum < 0.5 就选白」——黑白的**平衡点是 0.179**，
        不是 0.5：令 (L+0.05)² = 1.05×0.05 解得 L≈0.1791。
        实测血案（2026-11-28 06 那篇）：12px「29%」白字压在 rgb(148,163,184)
        石板灰上 = 2.46:1（白），而黑字是 8.19:1 —— 因为该底 rel_lum≈0.36，
        落在 0.179~0.5 这个"选白必错"的区间里。
        """
        cb = _contrast(_hex_to_rgb(black), bg_rgb)
        cw = _contrast(_hex_to_rgb(white), bg_rgb)
        return black if cb >= cw else white

    # 灰系文字 + 有彩色背景 → 走中性色（不是设计意图里的色相，别保留）
    if s < 0.15 and bg_s > 0.25:
        return neutral(bg)
    # 灰系文字 + 灰底/白底：色相本身没有意义（白字白底、浅灰字浅灰底都是"没选颜色"），
    # 同色相提亮只会得到 #948989 这种脏灰。直接取中性黑白。
    if s < 0.15:
        return neutral(bg)
    sat = max(s, 0.05)
    # 原色的明暗倾向：比背景亮 → 继续变亮；比背景暗 → 继续变暗
    fg_lum, bg_lum = _rel_lum(fg), _rel_lum(bg)
    prefer_light = fg_lum >= bg_lum

    def scan(go_light):
        for step in range(1, 26):
            nl = min(1.0, l + 0.04 * step) if go_light else max(0.0, l - 0.04 * step)
            cand = tuple(int(round(x * 255)) for x in colorsys.hls_to_rgb(h, nl, sat))
            # 冲高一点（+0.3）避免落点刚好卡在门槛上：门槛 4.5 时停在 4.51
            # 在不同字体渲染下随时掉回 4.4，读者看到的仍是"发灰"。
            if _contrast(cand, bg) >= target + 0.3:
                return "#" + "".join(f"{c:02X}" for c in cand)
        return None

    got = scan(prefer_light) or scan(not prefer_light)
    if got:
        return got
    # 都不行（背景是中灰）→ 直接取纯黑/纯白里对比度高的那个
    return black if _contrast(_hex_to_rgb(black), bg) >= _contrast(_hex_to_rgb(white), bg) else white


def fix_contrast(html: str) -> tuple:
    """就地修正"文字色与所在背景对比度过低"的地方，返回 (新 html, 修正条数)。

    两个易错点（都实测踩过）：
    ① **color 可以写在 `<section>` 上**（`<section style="...;color:#C9D1D9;">` 是
       整段正文的默认色）—— 只处理 p/span 会漏掉最常见的一种写法。
    ② **不能默认白底**：暗色主题里霓虹绿 `#3FB950` 在 #0D1117 上完全正常，
       若父链没解析到背景就按白底判断，会把它压暗成 `#329340`（把好设计改坏）。
       所以先扫描全文档建立每个节点的背景快照，只有**确实拿到背景**才判对比度；
       只有在叶子文字节点、且整条父链都没有任何背景时才按白底（微信正文默认白底）。
    """
    if not html or "<" not in html:
        return html, 0

    # ── 第一遍：给每个标签位置记录"生效背景"
    tags = list(_SCAN_RE.finditer(html))
    stack = []                     # 每层**有背景**容器的背景（None = 该层无自设背景）
    bg_own = [None] * len(tags)    # 标签自身所在层的背景（不含自身背景）
    bg_in = [None] * len(tags)     # 标签内部内容的背景（含自身背景）

    def cur_bg():
        for b in reversed(stack):
            if b is not None:
                return b
        return None                # 整条链都没有背景 → 未知（不默认白底）

    # 会"开一个背景作用域"的标签：section 必然，p/span 自带 background 时也算
    for i, m in enumerate(tags):
        closing, tag, attrs = m.group(1) == "/", m.group(2).lower(), m.group(3) or ""
        mstyle = _STYLE_RE.search(attrs)
        raw = mstyle.group(1) if mstyle else ""
        own = _parse_bg(raw) if not closing else None
        if closing:
            bg_own[i] = cur_bg()
            bg_in[i] = cur_bg()
            if stack:
                stack.pop()
            continue
        bg_own[i] = cur_bg()
        # ⚠️ 开标签必须**无条件**入栈（own 可以是 None），否则闭标签会把上面
        # 真正有背景的 section 弹掉：`<section bg><p>字</p><span>标签</span>` 里
        # p 的开标签没入栈、`</p>` 却 pop 了 section 的背景 → 之后所有节点都判成
        # 「父链无背景」而跳过修复。实测（2026-11-28）就是它让 04 的 #484F58 小标签
        # (2.28:1) 和 06 的深绿底 #564E4E (1.58:1) 一直没被修。
        stack.append(own)
        bg_in[i] = cur_bg()

    # ── 第二遍：就地改色
    fixed = 0
    out = []
    pos = 0
    # 继承字号栈：很多文字没写 font-size（靠父级继承），只读自身 style 会误判，
    # 把 13px 小标签当大字号放宽到 3:1。
    fs_stack = [0.0]
    # 继承颜色栈：`<p style="color:#E06513;font-size:40px">11<span style="font-size:16px">th</span></p>`
    # 里 span 自己没写 color，继承父级的橙色。父级 40px 按大字号算 3:1 就够，
    # 但 span 缩到 16px 后属于正文，需要 4.5:1 —— 实测 05 那个 "th" 就是 3.48:1 被漏掉。
    # 所以没写 color 的标签也要拿继承色去校验，并用**它自己的字号**判门槛。
    color_stack = [None]      # (raw_color, alpha)
    for i, m in enumerate(tags):
        out.append(html[pos:m.start()])
        pos = m.end()
        if m.group(1) == "/":
            out.append(m.group(0))
            if len(fs_stack) > 1:
                fs_stack.pop()
            if len(color_stack) > 1:
                color_stack.pop()
            continue
        tag = m.group(2).lower()
        attrs = m.group(3) or ""
        mstyle = _STYLE_RE.search(attrs)
        raw = mstyle.group(1) if mstyle else ""
        fg_raw, fg_alpha = _text_color(raw)
        cm = re.search(r"(?:^|;)\s*color\s*:\s*(#[0-9A-Fa-f]{3,6}|rgba?\([^)]+\))", raw)
        own_fs = _font_size_of(raw)
        fs_stack.append(own_fs or fs_stack[-1])
        own_color = (fg_raw, fg_alpha) if (cm and fg_raw) else None
        color_stack.append(own_color or color_stack[-1])
        if own_color is None:
            # 自己没写 color → 用继承色校验（继承色可能来自 40px 的父级，
            # 但这里的字号已经缩小，门槛必须按自己的字号算）
            inh = color_stack[-1]
            if inh is None:
                out.append(m.group(0))
                continue
            fg_raw, fg_alpha = inh
            if own_fs is None:
                # 只继承颜色、也没有自己的字号 → 与父级完全同款，父级已校验过
                out.append(m.group(0))
                continue
            # 需要重写：给它补一个 color，只改颜色不改结构
            cm = True
            mstyle = mstyle or _STYLE_RE.search('style=""')
        if not fg_raw:
            out.append(m.group(0))
            continue
        # 背景取"元素内部所见的那层"：自己写了 background 就用**自己的**（文字就压在上面），
        # 没写则等于最近的外层背景。`bg_in[i]` 两种情况都对（压栈后 cur_bg() 已包含自身），
        # 所以统一用它，不要再按 tag 分叉。
        # ⚠️ 实测两处血案（2026-11-28）：
        #   02：`<section style="background:#2563EB;color:#0A0A0A">秋</section>`
        #       —— 黑字压蓝底 2.95:1，却因"用外层白底"判成 19.8:1 而放行；
        #   04：`<span style="color:#6D86AC;background:#3FB950">[OK]</span>`
        #       —— 同款错位，1.46:1 一直没修。
        bg = bg_in[i] or bg_own[i]
        # 门槛按**实际生效字号**分档（大字号 3:1 / 其余 4.5:1）
        need = _min_contrast_for(raw, fs_stack[-2] if len(fs_stack) > 1 else 0.0)
        if bg is None:
            # 整条父链无背景：微信正文默认白底。但仍要保守——
            # 只有在文字本身足够浅（在白底上必然看不清）时才修，避免误伤深色主题的浅色系
            if _contrast(_blend(fg_raw, fg_alpha, (255, 255, 255)), (255, 255, 255)) >= need:
                out.append(m.group(0))
                continue
            bg = (255, 255, 255)
        # 半透明前景先按实际叠色判断（这才是读者看到的颜色）
        fg_eff = _blend(fg_raw, fg_alpha, bg) if fg_alpha < 0.99 else fg_raw
        if (_contrast(fg_eff, bg) < need or _is_off_palette(fg_eff, bg)):
            nc = _fix_color_for_bg(fg_eff, bg, need)
            # 算出来的颜色和原来的相同 → 不是一次修正，别计数、别改文本。
            # 实测（2026-11-28 01 那篇）：`#FAFAFA` 被 off_palette 误判后
            # _fix_color_for_bg 又还给 `#FAFAFA`，每轮都"修 5 条"、HTML 一字未变 ——
            # 计数虚高会让人以为修好了很多，实际是原地打转。
            cur_hex = "#%02X%02X%02X" % tuple(fg_raw)
            if nc.upper() != cur_hex.upper():
                if own_color is None:
                    # 继承色场景：raw 里没有 color 片段，直接把 color 追加到 style 末尾
                    new_raw = (raw.rstrip(";") + ";" if raw.strip() else "") + f"color:{nc};"
                else:
                    new_raw = raw[:cm.start(1)] + nc + raw[cm.end(1):]
                attrs_off = m.start(3) - m.start()
                abs_s = attrs_off + mstyle.start(1)
                abs_e = attrs_off + mstyle.end(1)
                whole = m.group(0)
                out.append(whole[:abs_s] + new_raw + whole[abs_e:])
                fixed += 1
                continue
        out.append(m.group(0))

    out.append(html[pos:])
    return "".join(out), fixed


def wechat_compat_check(html: str):
    """轻量微信兼容自检（规则检查，不耗 AI）：报告 div 包裹/style 标签/语义标签等问题"""
    issues = []
    if not html:
        return issues
    # 顶层包裹 div
    m = re.search(r"^\s*<div[^>]*>[\s\S]*?</div>\s*$", html, re.S)
    if m:
        issues.append("顶层被 <div> 包裹（微信会丢样式）")
    # style 标签
    if re.search(r"<style[^>]*>", html, re.I):
        issues.append("包含 <style> 标签（微信不支持）")
    # 语义标签
    for tag in ["figure", "figcaption", "article", "main", "table"]:
        if re.search(rf"<{tag}[\\s>]", html, re.I):
            issues.append(f"使用了 <{tag}>（微信不支持）")
    # 默认样式检测：无样式的引用/列表
    if re.search(r"<blockquote(?!\\s[^>]*style)", html, re.I):
        issues.append("有无样式 blockquote（默认引用）")
    if re.search(r"<(ul|ol)(?!\\s[^>]*style)", html, re.I):
        issues.append("有无样式列表")
    return issues


def _fuzzy_find_component(theme_id: str, name: str):
    """模糊匹配组件（去掉括号描述后子串匹配）"""
    _, lib = _load()
    prefix = f"{theme_id}::"
    # 同主题内匹配
    for key in lib:
        if key.startswith(prefix):
            cn = key.split("::", 1)[1]
            if name and (name in cn or cn in name or _norm(name) in _norm(cn)):
                return (cn, lib[key][0].get("html") or "")
    # 石墨极简兜底
    for key in lib:
        if key.startswith("graphite-minimal::"):
            cn = key.split("::", 1)[1]
            if name and (name in cn or cn in name or _norm(name) in _norm(cn)):
                return (cn, lib[key][0].get("html") or "")
    return None


def _norm(s):
    return re.sub(r"[（(].*?[)）]|[\s·—\-]", "", s or "")


# ════════════════════════════════════════════════
# 骨架装配（第 59 批 · 2026-11-28）
# ════════════════════════════════════════════════
async def assemble_by_skeleton(article: str, theme: dict, images: list,
                               deadline: float | None = None,
                               deco: str = "auto", deco_seed: int = 0,
                               refine: bool = False,
                               prior_hints: list | None = None) -> tuple[str, dict]:
    """
    骨架模式的装配：AI 只出结构 JSON，代码渲染成 HTML。

    refine=True 时跑一次内循环审查（第 76 批）：AI 看体检报告提建议，
    建议只写进 rep["refine"]，不自动改产出 —— 改 ghost/章节数要人拍板。

    为什么要有这条路径
    ------------------
    实测（第 58 批留档）：AI 直接产 HTML 时，同一角色会出现极多画法——
      01-biz-indigo：正文 7 种样式、辅助小字 6 种、章节序号 4 种（统一度 4.86）
      06-data-infographic：正文 20 种样式、辅助小字 20 种（统一度 10.43）
    这就是"整体特别乱"的量化原因。骨架模式下同类元素只有 1 种画法（统一度 1.88）。

    AI 负责它擅长的（读懂文章、分段、定章节、挑关键句），
    代码负责它擅长的（视觉一致性、间距节奏、构件复用）。
    """
    import json as _json
    from services import skeleton_build as _sb
    from services import skeleton_prompt as _sp

    t_start = time.monotonic()
    budget = 300.0 if deadline is None else max(30.0, deadline - time.monotonic() - 5)

    user = f"文章内容：\n{article}\n\n请按规则输出结构 JSON。"
    # 内循环第二轮：把上一轮的审查意见塞进规划 prompt（第 76 批）。
    # 只给"软问题"提示，不覆盖用户的分段、不改色值、不让 AI 写 HTML。
    if prior_hints:
        hints = "；".join(str(x)[:40] for x in prior_hints[:3])
        user += (f"\n\n上一版的审查意见（只用来避开这些问题，"
                 f"绝不因此改变原文的段落数和内容）：{hints}")
    meta: dict = {}
    raw = await AiService.chat_deepseek(
        _sp.PLAN_PROMPT, user, temperature=0.4,
        timeout=budget, deadline=deadline, meta=meta,
        extra_params={"max_tokens": 16384},
    )
    _raise_if_failed(raw, 1)
    print(f"[skeleton] 规划完成 {time.monotonic()-t_start:.1f}s / {len(raw or '')} 字", flush=True)

    tokens = _sb.tokens_from_theme(theme)
    imgs = [u if isinstance(u, str) else (u.get("url") or "") for u in (images or [])]
    # 换图在 build 里面、render 之前做。这里不再事后 re.sub ——
    # 事后替换时 pic() 已经按"没图"画了空位，替换只能改文字，出不来图。
    # theme 传进 build：皮肤层（第 73 批）按主题定版式手势，色仍由 theme 定。
    html, rep = _sb.build(raw, tokens, article=article, deco=deco,
                          seed=deco_seed, images=imgs, theme=theme)
    if rep.get("error"):
        raise RuntimeError(f"骨架解析失败: {rep['error']}")

    # ── 内循环（第 76 批）：让 AI 看体检报告提修改意见 ──────────────
    # 用户方法论：AI 一次写不出完整长模板，但能在循环里看产出、对照、改进。
    # 注意：**只收集建议，不自动改 html/plan** —— ghost/章节数这类改动会改变
    # 文稿语义，必须让人拍板。硬指标（字号/破图/保真）由代码算，不劳 AI。
    try:
        from services import refine_loop as _RL
        # 审查要看"出厂后"的样子：路由层还会跑 typography.normalize，
        # 这里先对副本跑一次，免得把已被代码修掉的字号野档误报给 AI。
        # 只改副本，真正返回的 html 不动（路由会再做一次，幂等）。
        audit_html = html
        try:
            from services import typography as _typo
            audit_html, _ = _typo.normalize(html)
        except Exception:
            pass
        suggestion = await _RL.refine(audit_html, rep, rep.get("plan") or {},
                                      article=article, meta=meta,
                                      enabled=refine)
        rep["refine"] = suggestion
        if suggestion.get("issues"):
            print(f"[skeleton] 内循环建议：{'；'.join(suggestion['issues'][:2])}", flush=True)
    except Exception as _e:
        rep["refine"] = {"issues": [], "changes": {}, "error": str(_e)}

    rep["elapsed"] = round(time.monotonic() - t_start, 1)
    rep["mode"] = "skeleton"
    print(f"[skeleton] 章节 {len(rep['plan'].get('sections',[]))} 个 / "
          f"一致性 {rep.get('consistency')} / 保真 {rep.get('fidelity',{}).get('rate','-')}", flush=True)
    return html, rep
