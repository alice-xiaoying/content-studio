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

from config import DATA_DIR
from services.ai_service import AiService

_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
_CATALOG = None
_HTML_LIB = None

# 审美参数 → 提示词片段
AESTHETIC_PROMPTS = {
    "简洁": "风格要求：**简洁克制**——组件数量少（5-7 个），只选最必要的结构组件（引言/章节标题/正文/图片容器/结尾），避免装饰性组件，大量留白，视觉干净。",
    "平衡": "风格要求：**平衡适中**——组件数量 7-10 个，基础结构组件 + 少量点缀（高亮/引用/提示条），整体协调不花哨。",
    "华丽": "风格要求：**精致华丽**——组件数量 10-13 个，充分使用卡片、渐变、装饰元素（引言卡/目录卡/数据卡片/标签胶囊/图文卡/签名区），层次丰富视觉饱满。",
}


def _load():
    global _CATALOG, _HTML_LIB
    if _CATALOG is None:
        with open(os.path.join(_DATA_DIR, "component_catalog.json"), encoding="utf-8") as f:
            _CATALOG = json.load(f)
        with open(os.path.join(_DATA_DIR, "component_html_lib.json"), encoding="utf-8") as f:
            _HTML_LIB = json.load(f)
    return _CATALOG, _HTML_LIB


def _resolve_theme_id(theme: dict) -> str:
    """主题分析结果 → 组件库主题 id（模糊匹配；默认石墨极简）"""
    catalog, _ = _load()
    theme_name = str((theme or {}).get("theme_name") or "")
    category = str((theme or {}).get("category") or "")
    # 1) 主题名直接匹配
    for t in catalog:
        if theme_name and (theme_name in t["themeName"] or t["themeName"] in theme_name):
            return t["theme"]
    # 2) 分类关键词匹配
    kw_map = {
        "红色": "red-white", "校园": "youth", "科技": "tech", "生活": "zen",
        "极简": "graphite-minimal", "设计": "graphite-minimal",
    }
    for kw, tid in kw_map.items():
        if kw in category or kw in theme_name:
            return tid
    return "graphite-minimal"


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


def _get_component_html(theme_id: str, name: str):
    """取组件 HTML（第一个变体；无则 None）"""
    _, lib = _load()
    variants = lib.get(f"{theme_id}::{name}") or lib.get(f"graphite-minimal::{name}")
    if not variants:
        return None
    v = variants[0]
    return v.get("html") or ""


SELECT_PROMPT = """你是公众号排版设计师。请为下面的文章规划组件结构，**只输出 JSON**：
{{
  "sections": [
    {{"component": "组件名（source=library 时必填，来自组件目录）", "source": "library 或 generate", "design": "source=generate 时的原创组件设计说明（配色/结构/装饰要点，source=library 时省略）", "purpose": "这个组件用来放什么内容"}}
  ]
}}
规则：
- **双轨制**：每个排版块选择一种来源——
  - `library`：从**组件目录**选现有组件（名字必须一字不差）
  - `generate`：**自己设计一个原创组件**（按主题风格从零写，要有设计感：独特的配色层次/装饰细节/信息结构，不要千篇一律的圆角卡片）
- 混合策略：基础结构（引言/章节标题/正文/图片）优先用库组件保证质量；**必须至少 {gen_min} 个块用 generate 原创**（这是体现审美的地方：设计出让人眼前一亮、贴合主题的独特组件，不要用目录里的现成组件）
- 数量：{count_rule}
- 覆盖文章完整结构：开头 → 章节 → 正文 → 配图 → 结尾
- {aesthetic}
- 配图位【插图N】所在段落，选择图片容器类组件
- 只输出 JSON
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
- 配色：贴合主题方案 colors（primary/secondary/accent/bg/text）
- 配图位：【插图N】按顺序对应图片列表第 N 张，替换为 <img src="对应图片URL" style="max-width:100%;border-radius:8px;margin:12px 0;">；图片不足才留占位 div
- 图片列表数量 = 用户实际提供的图片数，不要额外发明图片
- {aesthetic}
- 只输出 section 标签序列
主题配色：{colors}
"""


async def assemble(article: str, theme: dict, images: list, aesthetic: str = "平衡", template_id: str = ""):
    """主入口：返回平铺 section HTML（可选参考学习模板的版式/组件）"""
    catalog, _ = _load()
    aesthetic = aesthetic if aesthetic in AESTHETIC_PROMPTS else "平衡"
    ast_prompt = AESTHETIC_PROMPTS[aesthetic]
    count_rule = {"简洁": "5-7 个", "平衡": "7-10 个", "华丽": "12-16 个"}[aesthetic]
    # 学习模板参考（版式/组件，选配）
    learn_tpl = _load_learned_template(template_id)
    learn_ref = _learn_ref_prompt(learn_tpl)
    learn_comps = _learn_components_html(learn_tpl)

    theme_id = _resolve_theme_id(theme)
    catalog_text = _theme_catalog_text(theme_id)
    # 主题名（供轮2 参考）
    theme_label = theme_id
    for c in catalog:
        if c["theme"] == theme_id:
            theme_label = c["themeName"]
            break

    # ===== 轮1：选组件 + 结构规划（双轨：library 库组件 / generate 原创组件） =====
    gen_min = {"简洁": "1", "平衡": "2", "华丽": "3"}[aesthetic]
    select_prompt = SELECT_PROMPT.format(count_rule=count_rule, aesthetic=ast_prompt, gen_min=gen_min)
    user1 = f"文章内容：\n{article[:4000]}\n\n组件目录：\n{catalog_text}"
    if learn_ref:
        user1 += "\n\n" + learn_ref + "\n（以上为参考学习模板：结构骨架/惯用组件/版式特征，规划时尽量贴近它）"
    result1 = await AiService.chat_deepseek(
        select_prompt,
        user1,
        temperature=0.45,
    )
    match = re.search(r"\{.*\}", result1, re.DOTALL)
    if not match:
        raise ValueError("AI 未返回有效的组件规划 JSON")
    plan = json.loads(match.group())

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
    images_json = json.dumps([{"name": im.get("name", ""), "url": im.get("url", "")} for im in (images or [])], ensure_ascii=False)[:1000]
    assemble_prompt = ASSEMBLE_PROMPT.format(colors=colors, aesthetic=ast_prompt)
    parts = []
    if learn_comps:
        parts.append("优先使用的真实组件结构（来自学习模板，直接作为骨架，保持原样式）：\n" + "\n\n".join(learn_comps))
    if comp_blocks:
        parts.append("可用库组件结构（基于它们做骨架）：\n" + "\n\n".join(comp_blocks))
    if gen_blocks:
        parts.append("需要原创设计的组件（从零写，要有设计感）：\n" + "\n\n".join(gen_blocks))
    result2 = await AiService.chat_deepseek(
        assemble_prompt,
        f"文章内容：\n{article[:5000]}\n\n" + "\n\n".join(parts) + ("\n\n" + learn_ref + "\n（装配时参考该学习模板的版式骨架与组件用法）" if learn_ref else "") + f"\n\n图片列表（顺序对应插图号）：{images_json}",
        temperature=0.5,
    )
    html = result2.strip()
    html = re.sub(r"^```(?:html)?\s*", "", html)
    html = re.sub(r"\s*```$", "", html)
    return html, theme_id, theme_label, used_components, gen_blocks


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


# ===== 学习模板参考（装配时注入版式/组件特征） =====
# P1 数据分家：学习库是用户数据，迁至 data/（升级永不触碰）；旧位置由 migrate_data.py 自动搬迁。
_LEARN_DATA = os.path.join(str(DATA_DIR), "learned_templates.json")


def _load_learned_template(template_id: str):
    """按 id 取学习模板（读 JSON 文件，避免 routes 循环依赖）"""
    if not template_id:
        return None
    try:
        with open(_LEARN_DATA, encoding="utf-8") as f:
            items = json.load(f)
        for t in items:
            if t.get("id") == template_id:
                return t
    except Exception:
        pass
    return None


def _learn_ref_prompt(t):
    """学习模板 → 装配参考文本（结构模型/版式骨架/配方/设计变量/组件）"""
    if not t:
        return ""
    parts = []
    if t.get("structure_model"):
        parts.append(f"结构模型：{t['structure_model']}")
    if t.get("structure"):
        parts.append(f"版式骨架：{t['structure']}")
    if t.get("recipe"):
        r = t["recipe"]
        parts.append(f"组件配方（{r.get('article_type', '')}）：{', '.join(r.get('component_combo', []) or [])}{'；' + r.get('combo_note', '') if r.get('combo_note') else ''}")
    if t.get("components"):
        parts.append(f"惯用组件：{', '.join(t['components'][:10])}")
    if t.get("layout"):
        parts.append(f"版式特征：{t['layout']}")
    if t.get("tokens"):
        tok = t["tokens"]
        c = tok.get("colors") or {}
        ty = tok.get("typography") or {}
        tok_str = ", ".join([f"{k} {v}" for k, v in list(c.items())[:4]])
        if ty:
            tok_str += "; " + ", ".join([f"{k} {v}" for k, v in list(ty.items())[:3]])
        if tok_str:
            parts.append(f"设计变量：{tok_str}")
    if t.get("adaptation"):
        parts.append(f"变通建议：{t['adaptation']}")
    if not parts:
        return ""
    return "【参考学习模板：%s】\n%s" % (t.get("name") or "", "\n".join(parts))


def _learn_components_html(t, limit=5):
    """学习模板里抽取的真实组件 HTML → 装配轮2 的可用结构（优先于库组件）"""
    if not t:
        return []
    comps = t.get("components_html") or []
    out = []
    for c in comps[:limit]:
        h = (c.get("html") or "")[:2500]
        if h:
            out.append(f"【学习组件：{c.get('name', '组件')}】用途：{c.get('purpose', '')}\n{h}")
    return out
