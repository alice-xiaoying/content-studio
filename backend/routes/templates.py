# -*- coding: utf-8 -*-
"""学习模板：粘贴公众号链接 → AI 提炼风格特征 → 存为分类模板；生成文章时可参考"""
import json
import os
import re
import time
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from routes.contentcraft import fetch_wechat_raw
from services.ai_service import AiService

from config import DATA_DIR

router = APIRouter(prefix="/api/templates", tags=["templates"])

# P1 数据分家：学习库是用户数据（AI 学习模板），迁至 data/（升级永不触碰）；
# 旧位置 backend/data/learned_templates.json 由 migrate_data.py 首次启动自动搬迁。
# 注意：本文件后续大量使用 `_DATA + ".bak"` 字符串拼接，故此处保持 str 类型。
_DATA = str(DATA_DIR / "learned_templates.json")


# ===== 学习库数据防护（防清零/防损坏） =====
# 机制：
# 1. 原子写 —— 先写 .tmp 再 os.replace，进程崩溃/断电也不会留下半截（空）文件
# 2. 双代备份 —— 每次保存前把当前文件轮换为 .bak，.bak 再轮换为 .bak2（保留最近 2 份完整历史）
# 3. 自愈读取 —— 主文件损坏/丢失时自动回退 .bak/.bak2，并用备份内容修复主文件
# 即使主文件被意外清空/写坏，学习库也不会丢，可从 .bak 找回。


def _backup_path(level=1):
    """备份文件路径：learned_templates.json.bak / .bak2"""
    return _DATA + (".bak" if level == 1 else ".bak2")


def _valid_items(path):
    """文件存在且内容是合法 JSON 列表 → True（坏文件不会被当成备份轮换）"""
    try:
        with open(path, encoding="utf-8") as f:
            return isinstance(json.load(f), list)
    except Exception:
        return False


def _atomic_write(items):
    """原子写：临时文件 + os.replace，崩溃时主文件要么是旧的完整内容、要么是新的完整内容"""
    os.makedirs(os.path.dirname(_DATA), exist_ok=True)
    tmp = _DATA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _DATA)


def _load():
    """读取学习库：主文件 → .bak → .bak2 依次尝试；主文件损坏/丢失时用备份自愈"""
    for p in (_DATA, _backup_path(1), _backup_path(2)):
        if not os.path.exists(p):
            continue
        try:
            with open(p, encoding="utf-8") as f:
                items = json.load(f)
            if isinstance(items, list):
                if p != _DATA:
                    # 自愈：主文件坏了/丢了，用备份内容修复主文件
                    try:
                        _atomic_write(items)
                    except Exception:
                        pass
                return items
        except Exception:
            continue
    return []


def _save(items):
    """保存学习库：先轮换备份（主文件→.bak→.bak2），再原子写主文件"""
    if _valid_items(_DATA):
        b1, b2 = _backup_path(1), _backup_path(2)
        if os.path.exists(b1):
            try:
                os.replace(b1, b2)  # .bak → .bak2（覆盖旧 .bak2）
            except Exception:
                pass
        try:
            os.replace(_DATA, b1)  # 当前主文件 → .bak
        except Exception:
            pass
    _atomic_write(items)


LEARN_PROMPT = """你是公众号写作与排版分析专家。分析下面这篇文章，提炼出它的**风格特征**作为可复用的模板，只输出 JSON：
{{
  "category": "模板分类（如：公文通知/活动宣传-食堂/活动宣传-运动会/校园新闻/人物专访...）",
  "name": "模板名（简短）",
  "title_style": "标题风格（句式/字数/语气，举例说明）",
  "structure": "结构骨架（开头怎么起、正文分几个部分、每部分写什么、结尾怎么收）",
  "writing_style": "写作特征（语气/句式/用词习惯/修辞手法）",
  "layout": "排版特征（使用的组件类型/配色倾向/段落节奏/装饰元素）",
  "example_snippet": "最有代表性的原文片段（200 字以内，供以后生成时模仿）"
}}
规则：特征要具体可执行（不要空话），example_snippet 保留原文。只输出 JSON。
"""


class LearnRequest(BaseModel):
    url: str = ""
    category: str = ""  # 用户指定分类（可选，AI 会推断）
    name: str = ""  # 模板名（可选）


@router.post("/learn")
async def learn_template(data: LearnRequest):
    if not data.url:
        raise HTTPException(400, "缺少文章链接")
    # 1. 抓取文章
    try:
        title, content, _bg = await fetch_wechat_raw(data.url)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"抓取文章失败：{type(e).__name__}: {str(e)[:100]}（链接可能已失效，请用公众号文章的最新链接）")
    if not content:
        raise HTTPException(400, "抓取文章失败：链接无效或无法访问")
    if len(content) < 200:
        raise HTTPException(400, "文章内容过短，无法学习")
    # 转纯文本供 AI 分析（去掉标签）
    text = re.sub(r"<style[\s\S]*?</style>|<script[\s\S]*?</script>", "", content)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()[:4000]

    # 2. AI 提炼特征
    result = await AiService.chat_deepseek(
        LEARN_PROMPT,
        f"文章标题：{title}\n文章内容：\n{text}",
        temperature=0.4,
    )
    match = re.search(r"\{.*\}", result, re.DOTALL)
    if not match:
        raise HTTPException(400, "AI 未能提炼模板特征")
    try:
        tpl = json.loads(match.group())
    except Exception as e:
        raise HTTPException(400, f"模板特征解析失败: {e}")

    item = {
        "id": uuid.uuid4().hex[:8],
        "category": data.category or tpl.get("category") or "未分类",
        "name": data.name or tpl.get("name") or title[:20],
        "source_url": data.url,
        "source_title": title,
        "title_style": tpl.get("title_style", ""),
        "structure": tpl.get("structure", ""),
        "writing_style": tpl.get("writing_style", ""),
        "layout": tpl.get("layout", ""),
        "example_snippet": tpl.get("example_snippet", ""),
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
    }
    items = _load()
    items.append(item)
    _save(items)
    return {"template": item, "message": "学习完成，已存为模板"}


@router.get("")
async def list_templates():
    return _load()


class UpdateTemplateRequest(BaseModel):
    category: str = ""
    name: str = ""


@router.put("/{template_id}")
async def update_template(template_id: str, data: UpdateTemplateRequest):
    items = _load()
    for t in items:
        if t["id"] == template_id:
            if data.category:
                t["category"] = data.category
            if data.name:
                t["name"] = data.name
            _save(items)
            return {"template": t, "message": "已更新"}
    raise HTTPException(404, "模板不存在")


@router.delete("/{template_id}")
async def delete_template(template_id: str):
    items = _load()
    new = [t for t in items if t["id"] != template_id]
    if len(new) == len(items):
        raise HTTPException(404, "模板不存在")
    _save(new)
    return {"message": "已删除"}


def get_template_by_id(template_id: str):
    for t in _load():
        if t["id"] == template_id:
            return t
    return None


def template_prompt_block(t):
    """生成文章时注入的模板参考文本"""
    if not t:
        return ""
    return (
        "【参考模板：{name}（{category}）】\n"
        "- 标题风格：{title_style}\n"
        "- 结构骨架：{structure}\n"
        "- 写作特征：{writing_style}\n"
        "- 排版特征：{layout}\n"
        "- 示例片段：{example_snippet}\n"
        "请尽量贴合该模板的风格来写。"
    ).format(**{k: (t.get(k) or "")[:800] for k in ["name", "category", "title_style", "structure", "writing_style", "layout", "example_snippet"]})


# ============ 深度学习工作流（解析分段 → 风格/版式/组件 分路学习 → 存库） ============

async def _fetch_text(url: str):
    """抓取文章 → 纯文本"""
    try:
        title, content, _bg = await fetch_wechat_raw(url)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"抓取文章失败：{type(e).__name__}: {str(e)[:100]}（链接可能已失效，请用最新链接）")
    if not content or len(content) < 200:
        raise HTTPException(400, "文章内容过短，无法学习")
    text = re.sub(r"<style[\s\S]*?</style>|<script[\s\S]*?</script>", "", content)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return title or "", text


class ParseRequest(BaseModel):
    url: str = ""


@router.post("/parse")
async def parse_article(data: ParseRequest):
    """抓取 + 分段（纯文本块供风格/版式分析 + HTML 结构块供组件抽取）"""
    if not data.url:
        raise HTTPException(400, "缺少文章链接")
    title, text = await _fetch_text(data.url)
    # 纯文本分段（≤600 字/块）
    raw_paras = [p.strip() for p in re.split(r"[\n\r]+|[。！？]\s*", text) if p.strip()]
    blocks = []
    cur = ""
    for p in raw_paras:
        if len(cur) + len(p) > 600 and cur:
            blocks.append({"text": cur})
            cur = p
        else:
            cur = (cur + "。" + p) if cur else p
    if cur:
        blocks.append({"text": cur})
    # HTML 结构块：抓原始 HTML 拆所有自洽 section 子树（供组件抽取）
    html_blocks = []
    try:
        title2, content_html, _bg = await fetch_wechat_raw(data.url)
        html_blocks = _split_section_blocks(content_html)
    except Exception:
        pass
    return {"title": title, "blocks": blocks[:40], "block_count": len(blocks), "html_blocks": html_blocks[:30]}


def _split_section_blocks(html: str):
    """收集所有自洽 section 子树（任意深度，栈配对），过滤空壳；巨型容器也保留（可能是整体背景/布局层）"""
    from html.parser import HTMLParser

    class Collector(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.stack = []  # 每层: {depth, buf}
            self.blocks = []
            self.cur_section = None

        def _tag(self, tag, attrs, close=False):
            return ("</" + tag + ">") if close else ("<" + tag + "".join(f' {k}="{v}"' for k, v in attrs) + ">")

        def handle_starttag(self, tag, attrs):
            s = self._tag(tag, attrs)
            if tag == "section":
                self.stack.append({"buf": [s]})
            for lv in self.stack:
                lv["buf"].append(s)

        def handle_startendtag(self, tag, attrs):
            s = self._tag(tag, attrs)
            for lv in self.stack:
                lv["buf"].append(s)

        def handle_endtag(self, tag):
            s = "</" + tag + ">"
            if tag == "section" and self.stack:
                lv = self.stack.pop()
                lv["buf"].append(s)
                self.blocks.append("".join(lv["buf"]))
            for lv in self.stack:
                lv["buf"].append(s)

        def handle_data(self, data):
            for lv in self.stack:
                lv["buf"].append(data)

    c = Collector()
    try:
        c.feed(html)
    except Exception:
        pass
    # 过滤：无内容空壳去掉；巨型容器（≥30KB）保留但标为容器层
    out = []
    for b in c.blocks:
        txt = re.sub(r"<[^>]+>", "", b).strip()
        if len(b) < 60:
            continue
        if not txt and "<img" not in b:
            continue
        out.append(b)
    # 去重（子块可能被外层包含——保留全部，AI 会选）
    return out


class BlocksRequest(BaseModel):
    title: str = ""
    blocks: list = []
    html_blocks: list = []  # HTML 结构块（组件抽取/设计变量提取用）


STYLE_PROMPT = """你是公众号写作风格分析师。分析下面文章的写作风格。**两轮循环**：
第一轮：逐块提炼写作特征（语气/句式/用词/修辞/结构习惯）；
第二轮：综合校验——把第一轮的特征去重、归纳成可执行的风格画像，并补一条「金句/开头句式」示范。
只输出 JSON：
{{
  "writing_style": "写作风格画像（语气/句式/用词/修辞，具体可执行）",
  "title_style": "标题风格（句式/字数/语气）",
  "opening_formula": "开头句式/金句示范",
  "closing_formula": "结尾句式示范"
}}
"""


@router.post("/learn-style")
async def learn_style(data: BlocksRequest):
    blocks_text = "\n\n".join([f"[块{i + 1}] {b.get('text', '')[:400]}" for i, b in enumerate((data.blocks or [])[:25])])
    if not blocks_text:
        raise HTTPException(400, "没有可分析的段落")
    result = await AiService.chat_deepseek(STYLE_PROMPT, f"文章标题：{data.title or ''}\n\n{blocks_text}", temperature=0.4)
    m = re.search(r"\{.*\}", result, re.DOTALL)
    if not m:
        raise HTTPException(400, "风格分析失败")
    return json.loads(m.group())


LAYOUT_PROMPT = """你是公众号排版结构分析师。分析下面文章的版式排布，**先推导结构模型再输出骨架**，只输出 JSON：
{{
  "structure_model": "结构模型判断（内容更偏叙事/信息说明/目录组织/情绪表达/数据展示？密度偏好：高密度多卡片 or 大留白弱分隔？标题体系形式：刊头式/栏目条式/章节式/标签索引式/便签贴纸式？）",
  "layout_analysis": "版式特征（段落节奏/信息层级/留白/装饰密度）",
  "layout_skeleton": "版式骨架（按顺序列出：开头用什么结构→正文分几块每块什么结构→结尾）",
  "recipe": {{"article_type": "适用文章类型（如：活动宣传/校园新闻/公文通知/人物专访）", "component_combo": ["组件名"], "combo_note": "这类文章怎么搭配使用，怎么变通"}}
}}
规则：结构模型必须从文章实际内容推导（不要套固定模板）；recipe 给出 1 套最匹配的组件组合配方。"""


STYLE_TOKENS_PROMPT = """你是公众号设计变量分析师。从文章的样式信息中提炼**设计变量速查表**，只输出 JSON：
{{
  "colors": {{"主色": "hex", "强调色": "hex", "背景色": "hex", "正文色": "hex", "装饰色": "hex"}},
  "typography": {{"正文字号": "如 15px", "标题字重": "如 700", "行高": "如 1.8", "字体族": "如 系统默认/衬线"}},
  "radii_shadows": {{"圆角风格": "大圆角/小圆角/无", "阴影风格": "无/浅投影/重投影", "边框风格": "无/细分隔线/粗边框"}},
  "spacing": "间距节奏（段落间距/卡片内边距/区块间距）"
}}
规则：从文章 HTML 中实际存在的样式提取（如 style 里的 color/background/border-radius/box-shadow/font-size），不臆造；提取不到的字段给合理默认。"""


@router.post("/learn-layout")
async def learn_layout(data: BlocksRequest):
    blocks_text = "\n\n".join([f"[块{i + 1}] {b.get('text', '')[:400]}" for i, b in enumerate((data.blocks or [])[:25])])
    if not blocks_text:
        raise HTTPException(400, "没有可分析的段落")
    # 版式 + 结构模型 + 配方
    result = await AiService.chat_deepseek(LAYOUT_PROMPT, f"文章内容：\n{blocks_text}", temperature=0.4)
    m = re.search(r"\{.*\}", result, re.DOTALL)
    if not m:
        raise HTTPException(400, "版式分析失败")
    layout = json.loads(m.group())
    # 设计变量速查表（从 HTML 提取样式，选配）
    tokens = {}
    html_blocks = data.html_blocks or []
    if html_blocks:
        html_snippet = "\n\n".join(html_blocks[:8])[:12000]
        try:
            r2 = await AiService.chat_deepseek(STYLE_TOKENS_PROMPT, f"文章 HTML 片段（含内联样式）：\n{html_snippet}", temperature=0.35)
            m2 = re.search(r"\{.*\}", r2, re.DOTALL)
            if m2:
                tokens = json.loads(m2.group())
        except Exception:
            tokens = {}
    layout["tokens"] = tokens
    return layout


COMP_PROMPT = """你是公众号排版组件分析师。从文章的 HTML/样式描述中识别可复用的排版组件，并给出**变通运用**建议，只输出 JSON：
{{
  "components": ["组件名（如：引言卡/章节标题/引用块/图片容器/提示条/签名区/分割线）"],
  "adaptation": "变通建议（这些组件如何改配色/换内容/换场景复用到其他文章，举 2-3 个例子）"
}}
"""


COMP_DEEP_PROMPT = """你是公众号排版组件识别专家。给你一篇文章拆分出的 HTML 结构块（每个块是一个顶层 section 及其内部内容，已标注 [块0]/[块1]...），识别其中**真正的可复用排版组件**。只输出 JSON：
{{
  "components": [
    {{"block_index": 0, "name": "组件名（如：引言卡/章节标题/图文卡/规则列表/选手卡片/签名区）", "purpose": "用途", "keep": true, "note": "说明（含动图/特殊元素请注明）"}}
  ]
}}
规则：
- **block_index 必须对应输入里的块编号**（[块0] 就是 block_index:0）
- 只选**自洽完整**的组件：样式内联、脱离文章上下文也能独立使用
- **保真理解**：仔细看每个块的真实 HTML——动图（gif）、小尺寸图标、特定宽高的装饰，在微信里就是那个尺寸/比例，**保持原样**；不要臆想它很大、不要改尺寸
- 排除：纯装饰碎片（依赖周围内容的残片）、空壳、无内容的占位、超大背景图块
- 块数量多时选最重要的 6-10 个
"""


@router.post("/learn-comp")
async def learn_comp(data: BlocksRequest):
    blocks_text = "\n\n".join([f"[块{i + 1}] {b.get('text', '')[:400]}" for i, b in enumerate((data.blocks or [])[:25])])
    if not blocks_text:
        raise HTTPException(400, "没有可分析的段落")
    result = await AiService.chat_deepseek(COMP_PROMPT, f"文章内容：\n{blocks_text}", temperature=0.4)
    m = re.search(r"\{.*\}", result, re.DOTALL)
    if not m:
        raise HTTPException(400, "组件分析失败")
    parsed = json.loads(m.group())
    return parsed


class CompDeepRequest(BaseModel):
    html_blocks: list = []


@router.post("/learn-comp-deep")
async def learn_comp_deep(data: CompDeepRequest):
    """深度组件学习：AI 理解识别 HTML 块中的真实组件 + 保真清洗，返回可复用组件 HTML"""
    blocks = data.html_blocks or []
    if not blocks:
        raise HTTPException(400, "没有 HTML 结构块（请先运行「解析分段」）")
    # 块太多截断（每块限长，最多 10 块）
    blocks_text = "\n\n".join([f"[块{i + 1}]\n{b[:3000]}" for i, b in enumerate(blocks[:10])])
    if len(blocks_text) > 25000:
        blocks_text = blocks_text[:25000]
    result = await AiService.chat_deepseek(COMP_DEEP_PROMPT, f"HTML 结构块：\n{blocks_text}", temperature=0.35)
    m = re.search(r"\{.*\}", result, re.DOTALL)
    if not m:
        raise HTTPException(400, "组件识别失败")
    try:
        parsed = json.loads(m.group())
    except Exception as e:
        raise HTTPException(400, f"组件识别解析失败: {e}")

    comps = parsed.get("components") or []
    keepers = [c for c in comps if c.get("keep")]
    # 按 block_index 取对应 HTML 块（AI 明确标注索引，防错位）
    picked = []
    for c in keepers[:8]:
        idx = c.get("block_index")
        if isinstance(idx, int) and 0 <= idx < len(blocks):
            picked.append({
                "name": c.get("name", f"组件{idx + 1}"),
                "purpose": c.get("purpose", ""),
                "note": c.get("note", ""),
                "html": _clean_component_html(blocks[idx]),
            })
    return {"components": [c for c in comps if not c.get("keep")], "adaptation": "", "components_html": picked}


def _clean_component_html(html: str):
    """保真清洗：去微信隐藏标记/空壳噪音，**不改任何尺寸/样式**（防止动图/小元素被放大）"""
    s = html
    # 去 mp-style-type 隐藏标记
    s = re.sub(r"<mp-style-type[^>]*>.*?</mp-style-type>", "", s, flags=re.S)
    s = re.sub(r"<mp-style-type[^>]*/>", "", s)
    # 去空 <p><br></p> 装饰段落
    s = re.sub(r"<p[^>]*>\s*<br[^>]*>\s*</p>", "", s, flags=re.S)
    # 去掉微信 data- 属性中的脚本危险属性（保留普通 data-*）
    s = re.sub(r"\son[a-z]+\s*=\s*[\"'][^\"']*[\"']", "", s, flags=re.I)
    return s.strip()


class SaveDeepRequest(BaseModel):
    url: str = ""
    category: str = ""
    name: str = ""
    source_title: str = ""
    writing: dict = {}
    layout: dict = {}
    components: dict = {}
    components_html: list = []  # [{name, purpose, note, html}] 真实组件结构
    merge_template_id: str = ""  # 扩充已有模板（合并进该模板，不新建）


def _merge_dedupe(items, key):
    """按 key 去重合并"""
    seen = set()
    out = []
    for it in items:
        k = str(it.get(key) if isinstance(it, dict) else it).strip()
        if k and k not in seen:
            seen.add(k)
            out.append(it)
    return out


def _merge_style(old: str, new: str) -> str:
    """写作风格融合：去重拼接（保留两份精华，标注来源篇数）"""
    parts = []
    if old:
        parts.append(old)
    if new and new not in old:
        parts.append(new)
    return "\n".join(parts) if len(parts) > 1 else (parts[0] if parts else "")


@router.post("/save")
async def save_deep_template(data: SaveDeepRequest):
    """综合 风格+版式+组件（含真实组件 HTML） → 存库；merge_template_id 时合并进已有模板（扩充学习）"""
    writing = data.writing or {}
    layout = data.layout or {}
    comp = data.components or {}
    new_htmls = data.components_html or []

    # ===== 完整性防护：学习内容为空（流程中断/上游失败产生的空保存）→ 拒绝入库，不计入学习库 =====
    has_content = bool(
        (writing.get("writing_style") or writing.get("title_style") or writing.get("opening_formula") or writing.get("closing_formula"))
        or (layout.get("layout_skeleton") or layout.get("structure_model") or layout.get("layout_analysis"))
        or (comp.get("components") or comp.get("adaptation"))
        or new_htmls
    )
    if not has_content:
        raise HTTPException(400, "本次学习内容为空（流程中断或上游分析未完成），未保存到学习库")

    # ===== 幂等保护：同一篇文章（同 URL）短时间内重复保存 → 返回已有，不新建 =====
    if data.url:
        items0 = _load()
        now = time.time()
        for t in items0:
            if t.get("source_url") == data.url and t.get("created_ts", 0) and now - t.get("created_ts", 0) < 1800:
                return {"template": t, "message": "该文章近期已保存过（自动去重）", "merged": True, "deduped": True}

    if data.merge_template_id:
        # ===== 扩充已有模板：合并进旧条目（不新建） =====
        items = _load()
        for t in items:
            if t["id"] == data.merge_template_id:
                # 风格融合（去重拼接）
                if writing.get("writing_style"):
                    t["writing_style"] = _merge_style(t.get("writing_style") or "", writing["writing_style"])
                if writing.get("title_style"):
                    t["title_style"] = _merge_style(t.get("title_style") or "", writing["title_style"])
                if writing.get("opening_formula"):
                    t["opening_formula"] = _merge_style(t.get("opening_formula") or "", writing["opening_formula"])
                if writing.get("closing_formula"):
                    t["closing_formula"] = _merge_style(t.get("closing_formula") or "", writing["closing_formula"])
                # 结构/配方/设计变量：新内容补充（旧的保留，新的非空则覆盖为更全面版本）
                if layout.get("layout_skeleton"):
                    t["structure"] = _merge_style(t.get("structure") or "", layout["layout_skeleton"])
                if layout.get("layout_analysis"):
                    t["layout"] = _merge_style(t.get("layout") or "", layout["layout_analysis"])
                if layout.get("structure_model"):
                    t["structure_model"] = _merge_style(t.get("structure_model") or "", layout["structure_model"])
                if layout.get("recipe"):
                    t["recipe"] = layout["recipe"]
                if layout.get("tokens"):
                    t["tokens"] = layout["tokens"]
                # 组件名并集 + 真实组件追加去重
                new_names = comp.get("components") or []
                t["components"] = _merge_dedupe((t.get("components") or []) + new_names, "")
                old_htmls = t.get("components_html") or []
                merged_htmls = _merge_dedupe(old_htmls + new_htmls, "name")
                t["components_html"] = merged_htmls[:20]
                # 变通建议 + 示例积累
                if comp.get("adaptation"):
                    t["adaptation"] = _merge_style(t.get("adaptation") or "", comp["adaptation"])
                if data.source_title and data.source_title not in (t.get("source_title") or ""):
                    t["source_title"] = (t.get("source_title") or "") + " / " + data.source_title
                if writing.get("opening_formula") and writing["opening_formula"] not in (t.get("example_snippet") or ""):
                    t["example_snippet"] = _merge_style(t.get("example_snippet") or "", writing["opening_formula"])
                t["learn_count"] = (t.get("learn_count") or 1) + 1
                t["updated_at"] = time.strftime("%Y-%m-%d %H:%M")
                _save(items)
                return {"template": t, "message": f"已扩充模板（累计学习 {t['learn_count']} 篇）", "merged": True}
        raise HTTPException(404, "要扩充的模板不存在")

    # ===== 新建模板 =====
    item = {
        "id": uuid.uuid4().hex[:8],
        "category": data.category or "未分类",
        "name": data.name or (data.source_title or "学习模板")[:20],
        "source_url": data.url,
        "source_title": data.source_title,
        "title_style": writing.get("title_style") or "",
        "structure": layout.get("layout_skeleton") or "",
        "writing_style": writing.get("writing_style") or "",
        "layout": layout.get("layout_analysis") or "",
        "structure_model": layout.get("structure_model") or "",
        "recipe": layout.get("recipe") or {},
        "tokens": layout.get("tokens") or {},
        "opening_formula": writing.get("opening_formula") or "",
        "closing_formula": writing.get("closing_formula") or "",
        "components": comp.get("components") or [],
        "adaptation": comp.get("adaptation") or "",
        "components_html": new_htmls,
        "example_snippet": writing.get("opening_formula") or "",
        "learn_count": 1,
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
        "created_ts": time.time(),
    }
    items = _load()
    items.append(item)
    _save(items)
    return {"template": item, "message": "学习完成，已存入模板库（含真实组件）"}
