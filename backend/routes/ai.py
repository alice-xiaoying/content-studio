from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from services.ai_service import AiService, self_base_url
from services.template_service import TemplateService
from models import Article
from pydantic import BaseModel

router = APIRouter(prefix="/api/ai", tags=["AI 工具"])

def _require_image_url(url):
    """AI 生图/修图接口的返回必须是可显示图片；出错文本直接转 400，前端弹原因而不是裂图"""
    if isinstance(url, str) and (url.startswith('http://') or url.startswith('https://')
                                 or url.startswith('data:image') or url.startswith('/uploads/')):
        return url
    msg = str(url or '（空返回）')
    raise HTTPException(status_code=400, detail=f"生图失败：{msg[:300]}")



class WriteRequest(BaseModel):
    topic: str = ""
    style: str = "通知公告"
    tone: str = "正式"
    word_count: int = 800
    key_points: str = ""
    template_id: int = 1


class StructureRequest(BaseModel):
    topic: str = ""
    style: str = "通知公告"
    tone: str = "正式"
    word_count: int = 800
    key_points: str = ""


# 文章结构 JSON 协议（AI 只出结构，不出 HTML；视觉由主题组件装配）
# 枚举：title / intro / toc / heading / paragraph / highlight / quote / list / image_slot / divider / ending
STRUCTURE_PROMPT = """你是公众号文章结构策划。根据主题输出**结构化 JSON 大纲**（绝不输出 HTML、绝不输出 Markdown），严格遵循：
{{"title": "文章标题", "sections": [
  {{"type": "intro", "text": "开头引言/金句"}},
  {{"type": "heading", "text": "章节标题", "level": 1}},
  {{"type": "paragraph", "text": "正文段落"}},
  {{"type": "highlight", "text": "重点强调内容"}},
  {{"type": "quote", "text": "引用/名言"}},
  {{"type": "image_slot", "desc": "配图描述（用于 AI 生图）"}},
  {{"type": "list", "items": ["要点1", "要点2"]}},
  {{"type": "heading", "text": "下一章节", "level": 2}},
  ...
]}}, "ending": "结尾总结/升华"}}
规则：
- type 只能是枚举值：intro/heading/paragraph/highlight/quote/image_slot/list/divider
- 全文 3-8 个 image_slot（配图位），desc 具体可生图（如"井冈山红旗雕塑，红色教育，水墨风"）
- heading level 1=主章节 2=小节；段落简短（50-120 字）；总字数约 {word_count} 字
- 只能输出 JSON，不要任何解释文字
"""


@router.post("/generate-structure")
async def ai_generate_structure(data: StructureRequest):
    import json, re
    result = await AiService.chat_deepseek(
        STRUCTURE_PROMPT.format(word_count=data.word_count or 800),
        f"主题：{data.topic}\n风格：{data.style}\n语气：{data.tone}\n重点：{data.key_points or '无'}",
        temperature=0.7,
    )
    # 提取 JSON（容错：AI 可能带 ```json 包裹或前后文字）
    clean = re.sub(r'```(?:json)?|```', '', result).strip()
    match = re.search(r'\{.*\}', clean, re.DOTALL)
    if not match:
        return {"error": "AI 未返回有效 JSON（可能是模型输出格式漂移或上游报错）", "raw": clean[:500]}
    try:
        structure = json.loads(match.group())
    except Exception as e:
        return {"error": f"JSON 解析失败: {e}", "raw": clean[:500]}
    return {"structure": structure}


class ThemeRequest(BaseModel):
    topic: str = ""
    content: str = ""  # 正文内容/大纲结构（可选，有则分析更准）


# 主题分析：AI 输出完整主题方案（分类/配色/排版/配图/组件/封面）
# colors/layout/components 尽量贴近 themeLibrary 已有资产（AI 分析决策，库提供素材）
THEME_PROMPT = """你是公众号视觉主题设计师。根据主题和内容分析出**完整主题方案**，只输出 JSON：
{{
  "category": "内容分类（如：红色教育/校园活动/科技评论/生活感悟）",
  "theme_name": "主题方案名（简洁有特色）",
  "colors": {{"primary": "主色hex", "secondary": "辅色hex", "accent": "强调色hex", "bg": "背景色hex", "text": "正文色hex"}},
  "typography": {{"title_weight": "标题字重建议", "body_size": "正文字号", "line_height": "行高"}},
  "layout": "排版风格（居中留白/卡片式/杂志式/极简线条等）",
  "image_style": "配图风格（水墨风/扁平插画/实拍图/手绘风等）",
  "image_suggestions": ["3-5条具体配图描述，可直接用于生图"],
  "components": ["推荐使用的组件（如：开头引言卡/章节标题/图片容器/引用块/结尾签名区）"],
  "cover": "封面图设计建议描述",
  "reason": "一句话说明为什么这个方案适合该主题"
}}
规则：
- 配色要贴合内容调性（红色教育用红/金、科技用蓝/深色、校园用明亮色等）
- components 从常见公众号组件中选（引言卡/目录/章节标题/正文/高亮/引用/提示条/列表/图片容器/分割线/结尾/签名区）
- image_suggestions 每条具体可生图（含风格词）
- 只能输出 JSON
"""


@router.post("/analyze-theme")
async def ai_analyze_theme(data: ThemeRequest):
    import json, re
    content_snippet = (data.content or "")[:1000]
    result = await AiService.chat_deepseek(
        THEME_PROMPT,
        f"主题：{data.topic}\n内容：{content_snippet or '（未提供，根据主题推断）'}",
        temperature=0.7,
    )
    clean = re.sub(r'```(?:json)?|```', '', result).strip()
    match = re.search(r'\{.*\}', clean, re.DOTALL)
    if not match:
        return {"error": "AI 未返回有效 JSON（可能是模型输出格式漂移或上游报错）", "raw": clean[:500]}
    try:
        theme = json.loads(match.group())
    except Exception as e:
        return {"error": f"JSON 解析失败: {e}", "raw": clean[:500]}
    return {"theme": theme}


class ArticleRequest(BaseModel):
    topic: str = ""
    content: str = ""
    image_spec: str = ""  # 用户定义的图片清单（AI 生成模式）
    word_count: int = 800
    template_id: str = ""  # 参考模板 id（学过的公众号风格模板，可选）


class MyArticleRequest(BaseModel):
    article: str = ""  # 用户已写好的文章（新闻稿等）


class ReviseRequest(BaseModel):
    article: str = ""  # 当前文章
    instruction: str = ""  # 用户的修改意见


# 文章迭代修改：按用户意见调整 AI 生成的文章（保留配图位标记，可反复修改）
REVISE_PROMPT = """你是公众号文章写手。根据用户的修改意见，修改下面的文章。要求：
- 只修改意见相关的部分，其余内容尽量保留原文
- 【插图N】配图位标记必须原样保留（位置可随内容调整，但标记不能丢、不能新增）
- 保持公众号文章风格（段落清晰、节奏感、适合排版）
- 直接输出修改后的完整文章（不要解释、不要包裹）
"""


@router.post("/revise-article")
async def ai_revise_article(data: ReviseRequest):
    if not data.instruction or not data.article:
        return {"error": "缺少修改意见或文章内容"}
    result = await AiService.chat_deepseek(
        REVISE_PROMPT,
        f"当前文章：\n{data.article[:5000]}\n\n用户的修改意见：{data.instruction}",
        temperature=0.6,
    )
    article = result.strip()
    return {"article": article, "revised": True}


# 文章生成：AI 写全文 + 配图位标记（【插图N】描述）
WRITE_PROMPT = """你是公众号文章写手。根据主题和图片清单写一篇完整文章，要求：
- 结构：引言 → 正文（分段）→ 结尾升华
- 全文在需要配图的位置插入标记：【插图1】描述、【插图2】描述（与图片清单一一对应）
- **标记数量必须严格等于图片清单的行数**：清单有 N 行就只插 N 个标记（插图1 到 插图N），不要多插、不要少插、不要发明清单外的图
- 每个标记独占一行，描述与图片清单一致（如【插图1】活动全景照）
- 文章自然通顺，适合公众号阅读
- 只输出文章正文，不要标题、不要额外说明
图片清单（共 N 行 = N 张图，严格按此数量）：
{image_spec}
"""


@router.post("/generate-article")
async def ai_generate_article(data: ArticleRequest):
    from routes.templates import get_template_by_id, template_prompt_block
    tpl_block = template_prompt_block(get_template_by_id(data.template_id)) if data.template_id else ""
    user_msg = f"主题：{data.topic}\n补充内容：{data.content or '无'}"
    if tpl_block:
        user_msg += "\n\n" + tpl_block
    result = await AiService.chat_deepseek(
        WRITE_PROMPT.format(image_spec=data.image_spec or "（无图片要求）"),
        user_msg,
        temperature=0.75,
    )
    import re
    # 提取配图位清单
    image_list = re.findall(r'【插图\d+】\s*(.+)', result)
    return {"article": result.strip(), "image_list": [{"name": f"图{i+1}", "desc": m.strip()} for i, m in enumerate(image_list)]}


# 我的文章分析：提取配图位 + 图片来源说明（新闻稿场景）
MY_ARTICLE_PROMPT = """你是公众号编辑。分析用户提供的文章（可能是新闻稿/已写好的文章），输出：
1. 全文（保留原文，在应配图的位置插入标记：【插图N】图片用途说明）
2. 配图清单（每张图的用途、来源说明）
严格输出 JSON：
{{"article": "插入配图标记后的全文", "image_list": [{{"name": "图1", "desc": "图片用途", "source": "来源说明（如：活动现场拍摄/宣传资料）"}}]}}
规则：
- article 保留原文内容，在合适位置插入【插图N】标记
- image_list 每项含 desc（用途）+ source（来源说明）
- 只能输出 JSON
"""


@router.post("/analyze-article")
async def ai_analyze_article(data: MyArticleRequest):
    import json, re
    result = await AiService.chat_deepseek(
        MY_ARTICLE_PROMPT,
        f"文章内容：\n{data.article[:3000]}",
        temperature=0.3,
    )
    clean = re.sub(r'```(?:json)?|```', '', result).strip()
    match = re.search(r'\{.*\}', clean, re.DOTALL)
    if not match:
        return {"error": "AI 未返回有效 JSON（可能是模型输出格式漂移或上游报错）", "raw": clean[:500]}
    try:
        parsed = json.loads(match.group())
    except Exception as e:
        return {"error": f"JSON 解析失败: {e}", "raw": clean[:500]}
    return {"article": parsed.get("article", ""), "image_list": parsed.get("image_list", [])}


class AssembleRequest(BaseModel):
    article: str = ""
    theme: dict = {}  # 主题分析结果（colors/components/layout...）
    images: list = []  # [{name, url}]
    aesthetic: str = "平衡"  # 审美参数：简洁/平衡/华丽
    template_id: str = ""  # 参考学习模板 id（版式/组件参考，可选）



# 图文装配：主题分析（颜色/组件） + 文章（配图位） + 图片 → 带主题样式的完整 HTML
# 规则落地 HTML + DeepSeek 补样式细节（AI 给装配建议，规则保证结构合法）
ASSEMBLE_PROMPT = """你是公众号排版工程师。根据主题方案把文章装配成**带样式的完整 HTML**，要求：
- **顶层结构**：输出**多个平铺的 <section> 标签**（每个排版块一个 section），不要任何外层包裹容器（不要 <div> 包所有内容）
- 配色：严格使用主题方案的 colors（primary/secondary/accent/bg/text）
- 结构：引言卡 → 章节标题 → 正文段落 → 结尾签名区，每个都是独立 <section>，内联样式
- 配图位：图片列表**按顺序对应**【插图1】【插图2】...——第 1 张图对【插图1】，第 2 张对【插图2】，依此类推。把每个【插图N】替换为对应图片：<img src="对应图片URL" style="max-width:100%;border-radius:8px;margin:12px 0;">
- 如果某个【插图N】没有对应图片（图片列表数量不足），才留占位：<div style="padding:30px;text-align:center;background:#f5f5f5;border:2px dashed #ccc;border-radius:8px;color:#999;">图片占位：插图N描述</div>
- 图片列表数量 = 用户实际提供的图片数，不要额外发明图片
- 风格：贴合 layout（居中留白/卡片式等），组件参考 components（引言卡/章节标题/高亮等）
- 只输出 section 标签序列（不要 <html>/<head>/<body> 包裹）
主题方案：{theme_json}
图片列表（顺序对应插图号）：{images_json}
"""


@router.post("/assemble-article")
async def ai_assemble_article(data: AssembleRequest):
    import json
    from services.agent_assembler import assemble as agent_assemble, AESTHETIC_PROMPTS

    aesthetic = data.aesthetic if data.aesthetic in AESTHETIC_PROMPTS else "平衡"
    theme_components = ((data.theme or {}).get("components") or []) or []
    base_components = ["开头引言卡", "目录", "章节标题", "正文段落", "正文高亮", "引用块", "提示条", "列表", "图片容器", "分割线", "标签胶囊", "数据卡片", "结尾签名区", "END 结尾"]

    # ===== 审美 Agent 装配（组件库抽取 + AI 原创组件，两轮 DeepSeek）=====
    used_components = []
    generated_components = []
    try:
        html, theme_id, theme_label, used_components, gen_blocks = await agent_assemble(
            data.article, data.theme or {}, data.images or [], aesthetic, data.template_id or ""
        )
        generated_components = gen_blocks or []
    except Exception as e:
        # 降级：Agent 失败 → 回退直出逻辑（不阻塞用户）
        print(f"[agent-assembler] 降级回退: {e}")
        theme_json = json.dumps(data.theme or {}, ensure_ascii=False)[:1500]
        images_json = json.dumps([{"name": im.get("name", ""), "url": im.get("url", "")} for im in (data.images or [])], ensure_ascii=False)[:1000]
        result = await AiService.chat_deepseek(
            ASSEMBLE_PROMPT.format(theme_json=theme_json, images_json=images_json),
            f"文章内容：\n{data.article[:5000]}",
            temperature=0.4,
        )
        html = result.strip()
        import re as _re
        html = _re.sub(r'^```(?:html)?\s*', '', html)
        html = _re.sub(r'\s*```$', '', html)
        theme_id = None
        theme_label = None

    available = list(dict.fromkeys([*theme_components, *used_components, *base_components]))
    # 轻量微信兼容自检（不耗 AI）
    from services.agent_assembler import wechat_compat_check
    try:
        wx_issues = wechat_compat_check(html)
    except Exception:
        wx_issues = []
    return {
        "html": html.strip(),
        "available_components": available,
        "aesthetic": aesthetic,
        "theme_id": theme_id,
        "theme_label": theme_label,
        "used_components": used_components,
        "generated_components": generated_components,
        "wx_issues": wx_issues,
    }


class ApplyTemplateRequest(BaseModel):
    template_html: str = ""  # 排好版的模板 HTML（用户提供）
    article: str = ""  # 文章内容（可选）
    images: list = []  # [{name, url}]（可选）
    mode: str = "article_image"  # article_image(都给) / image_only(仅图片，模板自带文字) / article_only(仅文字)
    analysis: str = ""  # 结构分析结果（可选，来自 /apply-template/analyze）


# 模板套用：把文章文字套进用户提供的排好版 HTML 模板（保留模板全部样式，图片原样保留不处理）
APPLY_TEMPLATE_PROMPT = """你是公众号模板应用师。把文章内容**套进给定的模板 HTML**，输出套用后的完整 HTML。
要求：
- **保留模板的全部样式/结构**（这是用户排好的版，不要重新设计、不要简化）
- 微信兼容：保持原模板的 section 结构，不要外包一层 div
- **只替换文字**：把模板里的示例/占位文字替换为文章对应内容（标题→文章标题、正文→文章分段、结尾→文章结尾）；文章较长时按模板结构拆分填入（引言→正文分段→结尾），不要丢内容
- **图片全部原样保留**：模板里所有 <img> 及样式一概不动（不删除、不替换、不新增、不加任何提示文字）
- 只输出套用后的 HTML
"""


@router.post("/apply-template")
async def ai_apply_template(data: ApplyTemplateRequest):
    import json
    if not data.template_html:
        return {"error": "请提供模板 HTML"}
    tpl = data.template_html.strip()
    if len(tpl) > 30000:
        tpl = tpl[:30000]
        print("[apply-template] 模板超长已截断")
    user_msg = f"模板 HTML：\n{tpl}"
    if data.article:
        user_msg += f"\n\n文章内容：\n{data.article[:4000]}"
    result = await AiService.chat_deepseek(APPLY_TEMPLATE_PROMPT, user_msg, temperature=0.4, timeout=300)
    html = result.strip()
    import re as _re
    html = _re.sub(r'^```(?:html)?\s*', '', html)
    html = _re.sub(r'\s*```$', '', html)
    # 微信草稿箱/公众号复制来的图片可能带防盗链 → 自动下载到本地 uploads（预览可显示；发布时再传微信图库）
    html = await _download_remote_images(html)
    return {"html": html, "mode": "article_only"}


async def _download_remote_images(html: str) -> str:
    """把 HTML 里的远程图片（非本地 uploads）下载转存到本地，src 换成 /uploads/xxx；失败保留原 src"""
    import re as _re, hashlib, os, httpx as _httpx
    from config import UPLOAD_DIR
    if not html:
        return html

    def _srcs(m):
        return m.group(1)

    async def _replace(m):
        src = m.group(1)
        if not src or src.startswith('/') or src.startswith('data:'):
            return m.group(0)
        if 'localhost' in src or '127.0.0.1' in src:
            return m.group(0)
        try:
            fn = hashlib.md5(src.encode()).hexdigest()[:16] + '.png'
            dest = os.path.join(UPLOAD_DIR, fn)
            if not os.path.exists(dest):
                async with _httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
                    resp = await client.get(src, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36"})
                    if resp.status_code != 200:
                        return m.group(0)
                    os.makedirs(UPLOAD_DIR, exist_ok=True)
                    with open(dest, 'wb') as f:
                        f.write(resp.content)
            return f'<img src="/uploads/{fn}"{m.group(2)}'
        except Exception as e:
            print(f"[apply-template] 图片下载失败 {src[:60]}: {str(e)[:80]}")
            return m.group(0)

    async def _replace(m):
        src = m.group(1)
        if not src or src.startswith('/') or src.startswith('data:'):
            return m.group(0)
        if 'localhost' in src or '127.0.0.1' in src:
            return m.group(0)
        try:
            fn = hashlib.md5(src.encode()).hexdigest()[:16] + '.png'
            dest = os.path.join(UPLOAD_DIR, fn)
            if not os.path.exists(dest):
                async with _httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
                    resp = await client.get(src, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36"})
                    if resp.status_code != 200:
                        return m.group(0)
                    os.makedirs(UPLOAD_DIR, exist_ok=True)
                    with open(dest, 'wb') as f:
                        f.write(resp.content)
            return f'<img src="/uploads/{fn}"{m.group(2)}'
        except Exception as e:
            print(f"[apply-template] 图片下载失败 {src[:60]}: {str(e)[:80]}")
            return m.group(0)

    # re.sub 不支持 async 回调 → 手动遍历拼接
    pattern = _re.compile(r'<img\s+src="([^"]+)"([^>]*)>', _re.I)
    out_parts = []
    last = 0
    for m in pattern.finditer(html):
        out_parts.append(html[last:m.start()])
        out_parts.append(await _replace(m))
        last = m.end()
    out_parts.append(html[last:])
    return ''.join(out_parts)


ANALYZE_TEMPLATE_PROMPT = """你是公众号模板结构分析师。分析给定的模板 HTML（用户复制过来的完整排版），输出结构化分析。
1. **图片位**：模板中所有 <img> 或明显的图片占位区——描述位置（如：引言下方/正文中部/结尾）、当前是什么（真实图/占位图）、尺寸特征
2. **文字位**：标题区、副标题、正文段落、按钮/标签等占位文字区——描述位置和期望的内容类型
3. 结合文章内容（如果提供）给出建议：每个图片位建议放什么图（匹配文章哪一段）、每个文字位建议填什么
只输出 JSON：
{"image_spots": [{"position": "位置描述", "current": "占位图/真实图", "suggest": "建议放什么图/对应文章哪段"}], "text_spots": [{"position": "位置描述", "suggest": "建议填什么"}], "summary": "整体结论"}
"""


@router.post("/apply-template/analyze")
async def ai_analyze_template(data: ApplyTemplateRequest):
    """结构分析：模板图片位/文字位 → 建议（人工确认后套用）"""
    if not data.template_html:
        return {"error": "请提供模板 HTML"}
    tpl = data.template_html.strip()[:30000]
    user_msg = f"模板 HTML：\n{tpl}"
    if data.article:
        user_msg += f"\n\n文章内容：\n{data.article[:4000]}"
    result = await AiService.chat_deepseek(ANALYZE_TEMPLATE_PROMPT, user_msg, temperature=0.2, timeout=300)
    import re as _re, json as _json
    m = _re.search(r'\{.*\}', result, _re.S)
    if m:
        try:
            return _json.loads(m.group(0))
        except Exception:
            pass
    return {"raw": result}


class ImageGenerateRequest(BaseModel):
    prompt: str
    method: str = "auto"
    size: str = "1024x1024"
    count: int = 1


class ImageEditRequest(BaseModel):
    prompt: str
    image_url: str
    method: str = "auto"
    denoise: float = 0.7


class InpaintRequest(BaseModel):
    image_url: str
    mask_url: str
    prompt: str = ""
    denoise: float = 0.65


@router.post("/write")
async def ai_write(data: WriteRequest, db: Session = Depends(get_db)):
    style_map = {
        "通知公告": "语言简洁正式，条理清晰",
        "活动宣传": "有感染力，突出亮点和参与方式",
        "节日问候": "温馨真挚，有节日氛围",
        "新闻报道": "客观真实，时间地点人物事件要素齐全",
        "教育科普": "通俗易懂，适合青少年阅读",
    }
    style_guide = style_map.get(data.style, "通顺流畅")

    system_prompt = f"""你是一个学校公众号编辑。请根据要求写一篇推文。
风格：{data.style}
语气：{data.tone}
字数：约{data.word_count}字
写作风格：{style_guide}
要求：标题吸引人，正文分段清晰，每段不超过200字，适合微信公众号排版。
如果是通知类需包含时间地点参与方式等要素。
直接输出正文HTML（用p、h2、strong标签，不要完整html文档结构）。"""

    user_msg = f"主题：{data.topic}"
    if data.key_points:
        user_msg += f"\n\n要点：{data.key_points}"

    content = await AiService.chat_deepseek(system_prompt, user_msg, temperature=0.8)
    title = await AiService.chat_deepseek("你是公众号标题生成专家，输出简短有力的标题。",
                                          f"为以下文章生成标题：\n\n主题：{data.topic}", temperature=0.9)
    title = title.strip().strip('"').strip("'").strip('"')
    return {"title": title, "content": content}


@router.post("/generate-image")
async def ai_generate_image(data: ImageGenerateRequest):
    url = await AiService.generate_image_auto(data.prompt, method=data.method, size=data.size)
    return {"images": [_require_image_url(url)]}


@router.post("/edit-image")
async def ai_edit_image(data: ImageEditRequest):
    url = await AiService.edit_image_auto(
        prompt=data.prompt,
        image_url=data.image_url,
        denoise=data.denoise,
        method=data.method,
    )
    return {"image_url": _require_image_url(url)}


@router.post("/generate-full")
async def ai_generate_full(data: WriteRequest):
    content = await AiService.chat_deepseek(
        f"你是一个学校公众号编辑。风格：{data.style}，字数：约{data.word_count}字。直接输出正文HTML。",
        f"主题：{data.topic}", temperature=0.8)
    title = data.topic

    image_prompt_text = await AiService.chat_deepseek(
        "你是配图策划。根据文章内容推荐3个配图方案，给出图片描述。",
        f"文章主题：{data.topic}\n\n文章内容：{content[:500]}", temperature=0.7)

    from datetime import datetime
    rendered = TemplateService.render(data.template_id, {
        "title": title, "content": content,
        "date": datetime.now().strftime("%Y年%m月%d日"),
        "footer": "某某学校公众号", "emoji": "🎉",
    })
    return {"title": title, "content": content, "html": rendered, "image_suggestions": image_prompt_text}


@router.post("/filter-images")
async def ai_filter_image_suggestions(article_content: str, image_descriptions: list[str]):
    img_list = "\n".join(f"- {desc}" for desc in image_descriptions)
    prompt = f"""文章内容摘要：{article_content[:300]}
可用图片描述：
{img_list}
请选择最适合配图的图片，返回JSON：{{"selected_indices": [0, 2]}}"""

    result = await AiService.chat_deepseek("你是配图选择助手，严格输出JSON。", prompt, temperature=0.3)
    import json, re
    match = re.search(r"\{.*\}", result, re.DOTALL)
    if match:
        data = json.loads(match.group())
        indices = data.get("selected_indices", [])
        selected = [image_descriptions[i] for i in indices if i < len(image_descriptions)]
        return {"selected": selected}
    return {"selected": image_descriptions}


@router.post("/upscale-image")
async def ai_upscale_image(data: dict):
    url = await AiService.upscale_image(data.get("image_url", ""))
    return {"image_url": _require_image_url(url)}


@router.post("/auto-watermark")
async def ai_auto_watermark(data: dict):
    from services.watermark_service import detect_watermark_mask, get_comfyui_workflow
    import tempfile
    import httpx

    image_url = data.get("image_url", "")
    if not image_url:
        return {"error": "No image URL"}

    if image_url.startswith("/"):
        image_url = f"{self_base_url()}{image_url}"

    # 下载图片到临时文件
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(image_url)
            resp.raise_for_status()
            tmp.write(resp.content)
            tmp.close()

        # 自动检测水印生成蒙版
        mask_path = detect_watermark_mask(tmp.name)

        # LaMa 去水印
        result_url = await get_comfyui_workflow(tmp.name, mask_path)
        return {"image_url": result_url}
    finally:
        import os
        try:
            os.unlink(tmp.name)
        except Exception:
            pass


@router.post("/inpaint-image")
async def ai_inpaint_image(data: InpaintRequest):
    # 去水印/擦除用低 denoise，配合描述性 prompt 避免添加新物体
    prompt = data.prompt or "background texture, seamless fill, natural continuation, matching pattern"
    url = await AiService.inpaint_image(
        prompt=prompt,
        image_url=data.image_url,
        mask_url=data.mask_url,
        denoise=data.denoise,
    )
    return {"image_url": _require_image_url(url)}


@router.post("/generate-prompt")
async def ai_generate_prompt(data: dict):
    from services.ai_service import AiService
    description = data.get("description", "")
    mode = data.get("mode", "txt2img")
    if not description:
        return {"prompt": ""}
    
    if mode == "img2img":
        system_prompt = """你是一个AI图生图提示词专家。用户想在一张现有图片的基础上进行修改。
根据用户描述，生成适合Stable Diffusion图生图(img2img)的提示词。
要求：
- 描述要保留的原有元素（如人物、主体、构图等）
- 再用形容词描述要应用的修改（风格、颜色、光照、氛围等）
- 先写中文，再附英文关键词
- 50-120字"""
    else:
        system_prompt = "你是一个AI绘画提示词专家。根据用户描述生成适合Stable Diffusion的生图提示词。先写中文场景描述，再加英文关键词（风格、光线、色调、构图）。50-150字。"
    
    result = await AiService.chat_deepseek(system_prompt, description, temperature=0.8)
    return {"prompt": result.strip()}