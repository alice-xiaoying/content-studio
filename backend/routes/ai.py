import asyncio
import json as _json
import os
import re

from fastapi import APIRouter, HTTPException, File, UploadFile
from fastapi.responses import Response
from services.ai_service import AiService, self_base_url
from services.safe_url import safe_get, UnsafeURLError
from config import UPLOAD_DIR
from pathlib import Path
from pydantic import BaseModel

router = APIRouter(prefix="/api/ai", tags=["AI 工具"])


# 配置类提示的固定前缀 —— AiService 找不到模型/Key 时把提示包在 [] 里**当正文**返回。
# 前端会原样把它写进编辑器（用户看到一篇"[未配置…]"的文章 = 静默失败），
# 所以所有"文本结果"出口都要先过这道判别，命中就改成 {"error": ...}。
_CONFIG_NOTICE_PREFIXES = (
    "[未配置", "[请先配置", "[云端生图未配置", "[云端生图未绑定模型", "[云端生图已关闭",
    "[云端修图未配置", "[云端修图已关闭", "[AI修图未绑定模型",
    "[绑定错误", "[本地 ComfyUI 不可用", "[ComfyUI 不可用",
    # D10：调用失败也在此列 —— 401/402/429/超时 的消息同样不能当正文
    # （AiService.fail() 统一产出这个前缀）
    "[AI 调用失败", "[调用失败",
)


def _is_config_notice(text: str) -> bool:
    t = (text or "").strip()
    if not t.startswith("["):
        return False
    return any(t.startswith(p) for p in _CONFIG_NOTICE_PREFIXES)


def _notice_text(text: str) -> str:
    """"[前缀] 后面的说明" → "前缀：后面的说明"

    注意不能用 strip("[]")：它只剥首尾字符，而 "[A] B" 的 "]" 在中间，
    会留下半个方括号（曾出现 "未配置可用的 AI 模型] 请到…"）。
    """
    t = (text or "").strip()
    if t.startswith("["):
        t = t[1:]
    if "]" in t:
        head, _, tail = t.partition("]")
        return (head.strip() + "：" + tail.strip()).strip("：") if tail.strip() else head.strip()
    return t.strip()


def _notice_error(text: str) -> dict:
    """把配置类提示转成前端能识别的错误结构（节点会显示红字，而不是当正文）"""
    return {"error": _notice_text(text), "article": "", "image_list": [],
            "style": {"id": "", "name": "", "voice_applied": False}}



class WriteRequest(BaseModel):
    topic: str = ""
    style: str = "通知公告"
    tone: str = "正式"
    word_count: int = 800
    key_points: str = ""
    template_id: int = 1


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
- **bg 写"整篇底色"，不要一律写 #FFFFFF**：约七成真实推文是"主色的极浅色铺底 + 白卡片"，
  例如主色 #2F6FD0 → bg 写 #DDEAF8 / #EAF2FB。只有极简、报纸风、纯文字号才用 #FFFFFF。
  （产线会按 bg 深浅自动决定正文画白卡还是淡色块，浅底比白底更像成品。）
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
    if _is_config_notice(clean):
        return {"error": _notice_text(clean), "raw": ""}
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
    # 第 48 批：默认 1800（旧 800 且提示词压根没用它 → 出来只有 300-500 字，用户嫌太短）
    word_count: int = 1800
    style_profile_id: str = ""  # 风格库画像 id（voice 维度 → 写作约束，可选）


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
    if _is_config_notice(article):
        return {"error": _notice_text(article), "article": "", "revised": False}
    return {"article": article, "revised": True}


# 文章生成：AI 写全文 + 配图位标记（【插图N】描述）
# ⚠️ 第 48 批（2026-11-08）：用户复报"生成出来特别短、公众号就这么一点"。
# 旧提示词**只字未提篇幅**，word_count 参数收了也没用 → 模型默认写 300-500 字就收尾。
# 现在把字数/小节数/每段字数写成硬约束，并明确"不许用空话凑数、要补具体细节"。
WRITE_PROMPT = """你是资深公众号文章写手。根据主题和图片清单写一篇**完整、有分量**的文章，要求：
- **第一行只写标题**：12~26 个字，具体、有信息量（不要"浅谈""略论"这种空标题，不要「标题：」前缀，不要引号），
  空一行之后再开始写正文。标题会单独存起来，不算正文字数。
- **篇幅（硬要求）**：正文 {word_count} 字以上（含标点，宁多勿少），分 5-8 个小节；{para_rule}。
  达不到字数就继续加小节/加段落，补**具体内容**（场景、动作、对话、时间线、数字、细节），**绝不允许用空话套话重复凑数**。
  写完后自己数一遍：明显少于 {word_count} 字就继续写。
- **结构**：引言（从一个具体场景/细节切入，不要"随着…的发展"这类腔调）→ 3-5 个小节，每节一个小标题 + 明确观点 + 具体例证 → 结尾（回扣开头，留一句能被读者记住的话）
- **公众号阅读节奏**：短段落、长短句交替；一句一行的排比慎用；不要通篇大词
- 小标题直接写成一行纯文本（如「一、走廊的倒影」）。**绝对不要 # 号、不要 markdown 语法**（`#`/`**`/`- ` 一律不许出现，出现即不合格）
- 全文在需要配图的位置插入标记：【插图1】描述、【插图2】描述（与图片清单一一对应）
- **标记数量必须严格等于图片清单的行数**：清单有 N 行就只插 N 个标记（插图1 到 插图N），不要多插、不要少插、不要发明清单外的图
- 每个标记独占一行，描述与图片清单一致（如【插图1】活动全景照）
- 标记要放在**相关段落之后**，不要堆在文章最开头，也不要放在最后当附件
- 只输出文章正文（含小标题），不要标题、不要解释、不要包裹代码块
图片清单（共 N 行 = N 张图，严格按此数量）：
{image_spec}
"""


def _style_voice_block(profile_id: str) -> tuple[str, str, dict]:
    """风格库画像 → 写作约束文本（voice 维度）

    这是「学习库 ≈ 加速 LoRA」的落点：AI 生成不挂画像也能写，但偏向大；
    挂上画像后把"这个号的标题多长、段落多长、爱用什么句式"作为硬约束喂进去，
    输出自然收敛到该账号的写法（不改变事实内容，只改语气与节奏）。
    返回 (约束文本, 画像名, voice 原始数据) —— 第三项给正文段落规则用（第 54 批）。
    """
    if not profile_id:
        return "", "", {}
    try:
        from services import style_library as slib
        model = slib.get(profile_id)
        if not model:
            return "", "", {}
        hint = slib.voice_hint(model)
        voice = ((model.get("model") or {}).get("facets") or {}).get("voice") or {}
        if not hint:
            return "", "", voice
        return "【写作风格约束（学习自实际公众号）】\n" + hint, (model.get("name") or ""), voice
    except Exception as e:
        print(f"[style-voice] 读取画像失败 {profile_id}: {e}")
        return "", "", {}


def _strip_md_text(text: str) -> str:
    """去掉模型漏出来的 markdown 记号（#/###/**/```/- ），保留纯文本与换行。

    为什么放在代码里：提示词已经明说"不许 # 号"，但模型仍会写 `### 走廊的倒影`。
    公众号编辑器里 `###` 会原样显示成正文，用户看到就是"排版很糙"。
    这里做确定性兜底，不依赖模型自觉。
    """
    out = []
    for line in str(text or "").splitlines():
        ln = line.rstrip()
        ln = re.sub(r"^\s{0,3}#{1,6}\s*", "", ln)          # 标题井号
        ln = re.sub(r"^\s{0,3}[-*+]\s+", "", ln)            # 列表符号
        ln = ln.replace("**", "").replace("__", "").replace("`", "")
        out.append(ln)
    return "\n".join(out).strip()


@router.post("/generate-article")
async def ai_generate_article(data: ArticleRequest):
    voice_block, style_name, voice = _style_voice_block(data.style_profile_id)
    user_msg = f"主题：{data.topic}\n补充内容：{data.content or '无'}"
    # 段落规则：挂了含文风的画像就以画像为准（学习库的意义就在这）
    # —— 否则系统提示里"每段 90~180 字"会把"短段落、快节奏"的文风直接顶掉。
    para_rule = "每个小节 2-4 段，每段 90-180 字"
    _pl = (voice or {}).get("para_len") or {}
    if _pl.get("median"):
        para_rule = (f"每个小节 2-4 段；**段落长度以【写作风格约束】为准**"
                     f"（该号段落长度中位 {_pl.get('median')} 字，最长不超过 {_pl.get('max') or '不限'} 字），"
                     f"宁可多分段、别写大段")
    # 旧「模板库」的 tpl_block 已于第 29 批随 template_id 一并下线；
    # 它是从 v2.0 起就残留的引用（NameError: tpl_block），每次都让本接口 500。
    # 模板能力现在走「风格画像」（voice_block / assemble 的 compose_article），不要再加回来。
    if voice_block:
        user_msg += "\n\n" + voice_block
    # 字数夹取：太小写不出公众号的体量，太大必然触发截断/超时
    try:
        wc = int(data.word_count or 0)
    except Exception:
        wc = 0
    wc = min(4000, max(600, wc or 1800))
    result = await AiService.chat_deepseek(
        WRITE_PROMPT.format(image_spec=data.image_spec or "（无图片要求）", word_count=wc,
                            para_rule=para_rule),
        user_msg,
        temperature=0.75,
    )
    # 铁律「绝不静默失败」：没配模型 / 没 Key 时 AiService 返回的是 "[未配置…]" 文本，
    # 不拦就会被当成文章正文写进编辑器。这里改成 error，让节点显示红字。
    if _is_config_notice(result):
        return _notice_error(result)
    import re
    # 第 48 批：模型仍可能漏出 markdown（### / **），代码兜底清掉，别让用户看到井号
    result = _strip_md_text(result)
    # 第 54 批 B1：把首行标题拆出来（提示词要求第一行写标题）。
    # 判据保守：6~40 字、不以句末标点结尾、不含「：」以外的冒号腔调 —— 不像标题就不拆，
    # 宁可继续用「AI 生成文章」也不要把正文第一句当标题。
    title = ""
    _lines = result.splitlines()
    if _lines:
        _first = _lines[0].strip().strip('「」“”"\'')
        if 6 <= len(_first) <= 40 and _first[-1:] not in "。！？!?，,；;":
            title = _first
            result = "\n".join(_lines[1:]).lstrip()
    # 提取配图位清单
    image_list = re.findall(r'【插图\d+】\s*(.+)', result)
    return {"article": result.strip(), "title": title,
            "image_list": [{"name": f"图{i+1}", "desc": m.strip()} for i, m in enumerate(image_list)],
            "style": {"id": data.style_profile_id, "name": style_name,
                      "voice_applied": bool(voice_block)}}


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
    if _is_config_notice(clean):
        return {"error": _notice_text(clean), "raw": ""}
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
    style_profile_id: str = ""  # 风格库画像 id；给了就在装配后用编译器统一版式
    style_seed: int = 0
    # 第 55 批 C3：装饰动画（确定性模板 + SMIL，不再等模型"自己想到动效"）
    animate: bool = False
    title: str = ""        # 横幅用的标题（写作节点产出）
    sign_text: str = ""    # 落款文案（可空，用标题兜底）
    # 第 59 批：骨架模式 —— AI 只出结构 JSON，代码渲染（同类元素只有一种画法）
    mode: str = "skeleton"   # "skeleton"（推荐） | "free"（旧的 AI 自由发挥） | "agent"（第 78 批：Agent 内循环）
    agent_budget: float = 2.0   # agent 模式的模型调用预算（元）
    agent_turns: int = 12       # agent 模式的最大轮次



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
    # 第 49 批：装配内部是「总预算 380s + 每次尝试硬 deadline」，这里只做外层兜底 400s
    # （< 前端 fetch 420s）。超时/调用失败**不再**发第三次 LLM 兜底 —— 那正是超时的放大器。
    from services.agent_assembler import ASSEMBLE_BUDGET as _ASM_BUDGET
    import time as _t_asm
    _asm_deadline = _t_asm.monotonic() + _ASM_BUDGET
    used_components = []
    generated_components = []
    asm_warn = ""
    assemble_timed_out = False

    # ===== 第 78 批 P3：Agent 模式（内循环）====================
    # 老流程（skeleton/free）一行都不动；只有显式 mode="agent" 才走这里。
    # Agent 自己做：搜资料 → 出结构 → 渲染 → 闸门 → 看图 → 交付。
    if (getattr(data, "mode", "") or "") == "agent":
        import tempfile as _tf
        from services.agent_core.loop import AgentCore
        from services.agent_core.tools import REGISTRY as _REG
        from services.agent_core import builtin_tools as _BT  # noqa: F401
        # 日志存在项目 data/ 下（升级不覆盖区），前端可轮询看事件流
        from config import DATA_DIR
        import time as _t_run
        _work = os.path.join(str(DATA_DIR), "agent_runs",
                             _t_run.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(_work, exist_ok=True)
        _images = [u if isinstance(u, str) else (u.get("url") or "")
                   for u in (data.images or [])]
        _agent = AgentCore(budget=float(data.agent_budget or 2.0),
                           max_turns=int(data.agent_turns or 12))
        _res = await asyncio.wait_for(
            _agent.run(data.title or "把文章做成公众号推文",
                       article=data.article or "", images=_images,
                       workdir=_work), timeout=_ASM_BUDGET + 20.0)
        if not _res.get("html"):
            return {"error": "Agent 没能产出 HTML，请查看事件日志",
                    "html": "", "mode": "agent", "method": "agent",
                    "agent": _res}
        # 让 Agent 产出接着走下面的确定性出厂链（对比度/保真/微信兼容），
        # 不因为换了驱动就绕过质量闸门。
        html = _res["html"]
        skel_info = {"mode": "agent", "steps": _res.get("steps"),
                     "guard": _res.get("guard"),
                     "session": _res.get("session"),
                     "session_path": _res.get("session_path")}
        theme_id = theme_label = None
        gen_blocks = []
        asm_warn = f"Agent 内循环 {_res.get('steps')} 步 / 花费 {_res.get('guard',{}).get('spent')} 元"
        print(f"[agent-route] 完成 {_res.get('steps')} 步 / "
              f"{_res.get('guard',{}).get('spent')} 元 / HTML {len(html)} 字", flush=True)
    if (getattr(data, "mode", "") or "") != "agent":
        try:
            if (getattr(data, "mode", "skeleton") or "skeleton") == "skeleton":
                # 骨架模式：AI 只出结构 JSON，代码渲染。同类元素只有一种画法。
                from services.agent_assembler import assemble_by_skeleton as _by_skel
                html, skel_rep = await asyncio.wait_for(
                    _by_skel(data.article, data.theme or {}, data.images or [],
                             deadline=_asm_deadline),
                    timeout=_ASM_BUDGET + 20.0,
                )
                skel_info = skel_rep
                theme_id, theme_label = None, None
                gen_blocks, asm_warn = [], ""
                if skel_rep.get("issues"):
                    asm_warn = "骨架：" + "；".join(skel_rep["issues"][:3])
            else:
                html, theme_id, theme_label, used_components, gen_blocks, asm_warn = await asyncio.wait_for(
                    agent_assemble(data.article, data.theme or {}, data.images or [], aesthetic),
                    timeout=_ASM_BUDGET + 20.0,
                )
                skel_info = {}
            generated_components = gen_blocks or []
        except (asyncio.TimeoutError, TimeoutError):
            assemble_timed_out = True
        except Exception as e:
            if "调用失败" in str(e) or "未配置" in str(e):
                # 模型欠费/限流/没绑定：再发一次也是同样的错，直接回给用户，别拖 120s
                return {"error": str(e), "html": "", "mode": "article_only", "method": "agent"}
            assemble_timed_out = False
            # 降级：Agent 失败 → 回退直出逻辑（不阻塞用户）
            print(f"[agent-assembler] 降级回退: {e}")
            theme_json = json.dumps(data.theme or {}, ensure_ascii=False)[:1500]
            images_json = json.dumps([{"name": im.get("name", ""), "url": im.get("url", "")} for im in (data.images or [])], ensure_ascii=False)[:1000]
            result = await AiService.chat_deepseek(
                ASSEMBLE_PROMPT.format(theme_json=theme_json, images_json=images_json),
                f"文章内容：\n{data.article[:5000]}",
                temperature=0.4,
                # 降级直出也吃同一个预算：预算已耗尽时立刻返回失败文案，不再额外拖 90s
                timeout=90.0,
                deadline=_asm_deadline,
            )
            html = result.strip()
            if _is_config_notice(html):
                return {"error": _notice_text(html), "html": "", "mode": "article_only", "method": "rewrite"}
            import re as _re
            html = _re.sub(r'^```(?:html)?\s*', '', html)
            html = _re.sub(r'\s*```$', '', html)
            theme_id = None
            theme_label = None

    if assemble_timed_out:
        return {
            "error": "装配超时：模型响应太慢（长文装配要整篇 HTML，慢时段可达数分钟）。已到总预算上限就停止了，"
                     "不是白等 —— 可以①再试一次（换到空闲时段）②把「审美」改成「简洁」（块少、输出短）"
                     "③到设置里给「AI写作」换一个更快的模型。",
            "html": "", "mode": "article_only", "method": "timeout",
        }

    available = list(dict.fromkeys([*theme_components, *used_components, *base_components]))
    # 第 48 批：配图**默认不裁剪**（用户：「先整张放上去，裁不裁我自己定」）。
    # AI 爱写 height:NNNpx + object-fit:cover 填图片槽位 → 比例不一致就把原图切掉。
    # 这里代码级归一化：img 一律 max-width:100%;height:auto，父级去掉钉死高度/overflow。
    try:
        from services.agent_assembler import normalize_images as _normalize_images
        html = _normalize_images(html)
    except Exception as e:
        print(f"[assemble-image] 图片归一化失败，保留原样: {e}")

    # ===== 对比度自愈（2026-11-28）=====
    # 实测：暗色主题（终端风）把 #d4d4d4 的正文色用到白底 section 上 → 对比度 1.48:1，
    # 手机上几乎看不见。这是"提示词管不住"的典型问题，用代码兜：逐层维护背景栈，
    # 文字色与背景对比度 < 3:1 就地同色相调整明暗，不改变设计意图（色相不变）。
    contrast_fixed = 0
    try:
        from services.agent_assembler import fix_contrast as _fix_contrast
        html, contrast_fixed = _fix_contrast(html)
        if contrast_fixed:
            print(f"[assemble-contrast] 修正 {contrast_fixed} 处低对比度文字", flush=True)
    except Exception as e:
        print(f"[assemble-contrast] 对比度自愈失败，保留原样: {e}")

    # ===== 绝对定位装饰件安全化（2026-11-28）=====
    # 实测：AI 爱用 `position:absolute;right:-6px;top:-20px` 放大号水印编号做
    # "编号压在标题背后"的高级感。微信会吃掉 position:absolute → 编号掉回文档流，
    # 压住标题或溢出到相邻块（03 极简那篇 7 处，标题被吃掉一半）。
    abs_fixed = 0
    try:
        from services import typography as _typo_abs
        html, abs_fixed = _typo_abs._strip_absolute(html)
        if abs_fixed:
            print(f"[assemble-absolute] 清掉 {abs_fixed} 处微信不支持的绝对定位装饰", flush=True)
    except Exception as e:
        print(f"[assemble-absolute] 处理失败，保留原样: {e}")

    # ===== 排版规范化（2026-11-28）=====
    # 实测 6 篇真实成品的通病：字号档位一大堆（04 有 19 种，含 9.5/11.5/12.5/13.5 半像素档）、
    # 纵向间距 2/3/5/6/7/9/13px 乱跳、正文最小 12px。结构是 AI 的强项，**一致性必须代码兜**。
    typing_info = {}
    try:
        from services import typography as _typo
        html, typing_info = _typo.normalize(html)
        if typing_info:
            print(f"[assemble-typo] 字号 {typing_info.get('size_before')}→{typing_info.get('size_after')}"
                  f" 正文 {typing_info.get('body_size')}px 行高吸 {typing_info.get('lh_snapped')}"
                  f" 间距吸 {typing_info.get('space_snapped')}", flush=True)
    except Exception as e:
        # 静默吞掉会让"排版没生效"永远查不出来（实测 04 那篇 line 141 IndexError，
        # 前端只看到 typography=None，直到对比截图才发现字号 19 级）。回给前端留痕。
        import traceback as _tb
        print(f"[assemble-typo] 排版规范化失败，保留原样: {e}")
        _tb.print_exc()
        typing_info = {"error": f"{type(e).__name__}: {e}"}

    # ===== 第 53 批 A2：装配完整性守恒（代码闸门，不靠提示词自觉）=====
    # 输入文章汉字数 vs 输出剥标签汉字数 → 保留率；逐段窗口匹配找出「没进 HTML 的段落」，
    # 按主题配色生成朴素 section 补回（AI 负责美，代码负责全）。
    # 截断态同样要走：先修骨架（repair_truncated）再回填 —— 只提示"可能不全"等于让半篇文章过关。
    retention_info = {}
    try:
        from services import retention as _ret
        from services.agent_assembler import _html_truncated as _html_truncated_safe
        was_truncated = bool(html) and _html_truncated_safe(html)
        if data.article and html:
            if was_truncated:
                # 断尾先修骨架（砍半个标签 + 补齐未闭合 section），否则回填内容会掉进未闭合块里
                html = _ret.repair_truncated(html)
                print("[assemble-retention] 输出被截断 → 已补齐 section 骨架，转入原文回填", flush=True)
            retention_info = _ret.audit(data.article, html)
            miss = retention_info["missing_count"]
            paras = max(1, retention_info["paragraphs"])
            # 截断 = 模型确实没写出来，缺多少都要按原文补全（否则用户拿到的是残篇）；
            # 没截断却大面积对不上，说明是一次彻底改写，补原文会造成重复 → 只告警不补。
            allow_all = was_truncated
            if miss and (allow_all or miss <= max(2, int(paras * 0.5))):
                new_html, binfo = _ret.backfill(data.article, html, data.theme or {},
                                                retention_info["missing"])
                if binfo.get("appended"):
                    html = new_html
                    retention_info = _ret.audit(data.article, html)
                    retention_info["backfilled"] = binfo["appended"]
                    retention_info["skipped_present"] = binfo.get("skipped_present", 0)
                    # 回填了哪些段（每段前 30 字）：前端/排查都靠它，别只给个数字
                    retention_info["backfilled_texts"] = [t[:30] for t in (binfo.get("texts") or [])]
                    print(f"[assemble-retention] 补回 {binfo['appended']} 段，"
                          f"保留率 {retention_info['rate']:.0%}", flush=True)
                    if was_truncated:
                        asm_warn = (f"模型输出被截断，已按原文补齐 {binfo['appended']} 段"
                                    "（补的内容是朴素正文；想要更好版式可把「审美」改成「简洁」重跑）")
            elif miss:
                retention_info["note"] = f"{miss}/{paras} 段与原文差异过大，未自动补回（建议重跑）"
                print(f"[assemble-retention] 缺失 {miss}/{paras} 段过多，跳过回填（非截断→疑似整篇重写）", flush=True)
            rate = retention_info.get("rate", 1.0)
            if retention_info.get("missing_count"):
                retention_info["recheck"] = _ret.audit(data.article, html)["missing_count"]
            if rate < _ret.RETENTION_WARN:
                _ret_note = f"装配保留率 {rate:.0%}" + (
                    f"（已补回 {retention_info.get('backfilled')} 段）" if retention_info.get("backfilled") else "")
                asm_warn = (asm_warn + "；" if asm_warn else "") + _ret_note
    except Exception as e:
        print(f"[assemble-retention] 校验失败（不影响装配结果）: {e}")
    # ===== 几何语汇验收（第 58 批 · 2026-11-28）=====
    # 实测参考长图（秀米/135 级）与 AI 输出的根本差异在**几何构造**而非配色字号：
    # 参考图用斜切色带/双层错位垫底/出血水印/跨栏叠压，AI 输出 90%+ 是等宽矩形垂直堆叠。
    # 提示词只能"建议"，模型经常偷懒，所以这里做确定性兜底：缺哪个手法就补哪个。
    geo_info = {}
    try:
        from services import geometry_enforce as _geo
        _c = (getattr(data, "theme", None) or {}).get("colors") or {}
        _accent = _c.get("primary") or _c.get("accent") or "#018B71"
        _accent2 = _c.get("secondary") or "#EDD5AF"
        _wm = (getattr(data, "title", "") or "").strip()[:12]
        if not _wm:
            for _ln in (data.article or "").splitlines():
                _ln = _ln.strip().strip("#*·—- ").strip()
                if 4 <= len(_ln) <= 24:
                    _wm = _ln
                    break
        html, geo_info = _geo.enforce(html, accent=_accent, accent2=_accent2,
                                     watermark_word=_wm)
        if geo_info.get("actions"):
            print(f"[assemble-geometry] 几何手法 {geo_info['kinds_before']}→"
                  f"{geo_info['kinds_after']} 种：{'、'.join(geo_info['actions'])}", flush=True)
            # 新注入的色带是"白字压色块"，没经过前面的对比度自愈 → 补跑一遍
            try:
                from services.agent_assembler import fix_contrast as _fc2
                html, _cf2 = _fc2(html)
                if _cf2:
                    contrast_fixed = (contrast_fixed or 0) + _cf2
                    print(f"[assemble-geometry] 色带补跑对比度，修正 {_cf2} 处", flush=True)
            except Exception as _e2:
                print(f"[assemble-geometry] 色带对比度复检失败: {_e2}")
    except Exception as e:
        print(f"[assemble-geometry] 几何补全失败，保留原样: {e}")

    # ===== 冗余段去重（2026-11-28）=====
    # 实测：AI 爱把一段结论"既做成卡片结论条、又留一个正文段落"，
    # 读者看到的就是同一句话说两遍。这里按二元组覆盖率查重，删掉后一份。
    dedupe_info = {"removed": 0}
    try:
        from services import retention as _ret_dd
        html, _dd = _ret_dd.dedupe_repeated(html)
        dedupe_info["removed"] = _dd
        if _dd:
            print(f"[assemble-dedupe] 删掉 {_dd} 处重复段落", flush=True)
    except Exception as e:
        print(f"[assemble-dedupe] 去重失败，保留原样: {e}")

    # 轻量微信兼容自检（不耗 AI）
    from services.agent_assembler import wechat_compat_check
    try:
        wx_issues = wechat_compat_check(html)
    except Exception:
        wx_issues = []
    # 装配的完整性告警（输出被截断）放在最前面：前端 WorkflowNode 用 wxIssues 那一行显示
    if asm_warn:
        wx_issues = [asm_warn, *(wx_issues or [])]

    # ===== 挂风格画像：用**编译器**把 AI 装出来的版式统一到学过的画像上 =====
    # 这一步是确定性的（量入量出），失败不影响主流程 —— AI 装配结果原样返回。
    style_info = {"id": data.style_profile_id, "applied": [], "note": ""}
    if data.style_profile_id:
        try:
            from services import style_library as slib
            prof = slib.get(data.style_profile_id)
            if not prof:
                style_info["note"] = "画像不存在，已跳过"
            else:
                on = [k for k, v in (prof.get("facets") or {}).items() if v and k != "voice"]
                if not on:
                    style_info["note"] = "这份画像没有可用的版式维度（只有文风），已跳过排版"
                else:
                    r = slib.compose_article(html, prof, seed=data.style_seed, facets_on=on)
                    if r.get("html"):
                        html = r["html"]
                        style_info["applied"] = r.get("applied") or []
                        style_info["plan"] = r.get("plan") or {}
                        style_info["metrics"] = r.get("metrics") or {}
                        style_info["note"] = f"已按「{prof.get('name')}」统一版式"
        except Exception as e:
            print(f"[assemble-style] 画像套用失败，保留 AI 原版式: {e}")
            style_info["note"] = f"画像套用失败（{type(e).__name__}），已保留 AI 原版式"

    # ===== 第 55 批 C3：装饰动画（确定性 SMIL 模板，不等模型"自己想到动效"）=====
    # 为什么放在画像套用之后：模板用主题色，而画像可能改配色；套完再插才能和最终版式一致。
    # 为什么用模板不用 LLM：微信白名单太窄（无 id / 无跨元素触发 / 无 CSS），
    # 模型写的 SMIL 十有八九被洗掉，而且每次不一样、无法验收。
    anim_info = {"requested": bool(data.animate), "inserted": [], "anim_alive": 0, "note": ""}
    if data.animate:
        try:
            from services import anim_templates as _anim
            _title = (data.title or "").strip()
            if not _title:
                # 兜底：从正文首行取一段当标题（AI 有时把标题混在正文里）
                _first = ""
                for _ln in (data.article or "").splitlines():
                    _ln = _ln.strip().strip("#*·—- ").strip()
                    if 4 <= len(_ln) <= 30:
                        _first = _ln
                        break
                _title = _first
            new_html, inserted = _anim.inject(
                html, data.theme or {}, title=_title,
                sign_text=(data.sign_text or "").strip() or _title,
            )
            if inserted:
                html = new_html
                anim_info["inserted"] = inserted
        except Exception as e:
            print(f"[assemble-anim] 装饰动画插入失败，保留无动画版本: {e}")
            anim_info["note"] = f"动画插入失败（{type(e).__name__}），已保留无动画版本"

    # ===== 第 55 批 C1：微信体检（只报告、不破坏）=====
    # 这里**不**把清洗后的 HTML 换掉：编辑器里 CSS 动画是能看的，用户在本地预览
    # 需要它；真正的清洗只发生在「发到公众号」那一刻（routes/wechat.py import-draft）。
    wx_report = {}
    try:
        from services import wechat_sanitize as _wxs
        wx_report = _wxs.sanitize(html)["report"]
        anim_info["anim_alive"] = int(wx_report.get("anim_alive") or 0)
        if data.animate and not anim_info["anim_alive"]:
            anim_info["note"] = "已请求动画但输出里没有可播的 SMIL 节点"
            wx_issues = [*wx_issues, "动画没有生效：未找到 SMIL 节点（可能是装配输出结构异常）"]
        elif wx_report.get("downgraded"):
            # 动画正常时不再往告警里塞一条"好消息"（卡片上已有「可播 N」的 chip）
            _dg_total = sum(d["count"] for d in wx_report["downgraded"])
            wx_issues = [*wx_issues, f"发到公众号会掉 {_dg_total} 处 CSS 动画（微信只支持 SMIL）"]
    except Exception as e:
        print(f"[assemble-wx] 微信体检失败: {e}")

    return {
        "html": html.strip(),
        "available_components": available,
        "aesthetic": aesthetic,
        "theme_id": theme_id,
        "theme_label": theme_label,
        "used_components": used_components,
        "generated_components": generated_components,
        "wx_issues": wx_issues,
        "wx_report": wx_report,
        "anim": anim_info,
        "retention": retention_info,
        "style": style_info,
        "contrast_fixed": contrast_fixed,
        "typography": typing_info,
        "geometry": geo_info,
        "skeleton": locals().get("skel_info") or {},
        "dedupe": dedupe_info,
        "absolute_fixed": abs_fixed,
    }


@router.get("/component-memory")
async def ai_component_memory(theme: str = ""):
    """AI 自主设计并沉淀下来的原创组件（可复用资产）。

    用户要的是「AI 能自主开发组件」——这里能看到它到底攒下了什么：
    每个组件的用途、section 数、被用了几次。按主题过滤可选。
    """
    from services import component_memory as cmem
    data = cmem._load()
    items = [v for v in data.values() if not theme or v.get("theme") == theme]
    items.sort(key=lambda x: (int(x.get("hits") or 1), x.get("updated_at") or 0), reverse=True)
    return {
        "stats": cmem.stats(),
        "items": [{
            "key": v.get("key"),
            "theme": v.get("theme"),
            "purpose": v.get("purpose"),
            "sections": v.get("sections"),
            "chars": v.get("chars"),
            "hits": v.get("hits"),
            "updated_at": v.get("updated_at"),
        } for v in items[:100]],
    }


@router.get("/themes")
async def ai_list_themes():
    """全部可选视觉主题（23 套）：中文名 / 用途标签 / 调性 / 真实主色 / 组件数

    装配时 AI 会从这份菜单里自己挑主题（轮0），前端也可用它做主题选择器。
    """
    from services.agent_assembler import list_themes, AESTHETIC_PROMPTS
    return {
        "themes": list_themes(),
        "aesthetics": list(AESTHETIC_PROMPTS.keys()),
    }


class ApplyTemplateRequest(BaseModel):
    template_html: str = ""  # 排好版的模板 HTML（用户提供）
    article: str = ""  # 文章内容（可选）
    images: list = []  # [{name, url}]（可选）
    mode: str = "article_image"  # article_image(都给) / image_only(仅图片，模板自带文字) / article_only(仅文字)
    analysis: str = ""  # 结构分析结果（可选，来自 /apply-template/analyze）
    # exact=编译器确定性填充（默认，结构与样式 0 改动）；rewrite=AI 全量重写（旧路径，仅降级/对照）
    strategy: str = "exact"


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
    """模板套用

    strategy="exact"（默认）→ **确定性填充**：编译器取出模板的文字槽位，AI 只回
        「哪段文字填哪个槽」的映射，代码按映射写入。结构/样式/图片一个字符都不动，
        覆盖率可验收（services/template_fill.py）。
    strategy="rewrite"     → 旧的全量重写（AI 重写整份 HTML）。只作为降级/对照保留：
        实测它必然改坏样式、丢图片、超长模板被截断 —— 这就是"文字套得不好"的根因。
    映射失败或覆盖率过低时自动降级到 rewrite，并在返回值里说明降级原因。
    """
    import json
    if not data.template_html:
        return {"error": "请提供模板 HTML"}

    strategy = (data.strategy or "exact").lower()
    if strategy == "exact" and data.article.strip():
        from services import template_fill as tf

        async def _ai_json(system, user):
            return await AiService.chat_deepseek(system, user, temperature=0.2, timeout=300,
                                                 function_name="ai_workflow")

        try:
            r = await tf.run(data.template_html, data.article, _ai_json)
        except Exception as e:
            print(f"[apply-template] exact 失败，降级 rewrite: {e}")
            r = {"method": "failed", "warnings": [f"exact 失败：{type(e).__name__}"],
                 "coverage": {}, "html": ""}
        if r.get("method") == "exact" and r.get("html"):
            html = await _download_remote_images(r["html"])
            cov = (r.get("coverage") or {}).get("placed_ratio")
            return {"html": html, "mode": "article_only", "method": "exact",
                    "slots_total": r["slots_total"], "slots_fillable": r["slots_fillable"],
                    "slots_filled": r["slots_filled"], "appended": r["appended"],
                    "coverage": cov, "rejected": r["rejected"], "note": r["note"],
                    "warnings": r["warnings"] + ([
                        f"文章较长：模板只有 {r['slots_fillable']} 个文字位，"
                        f"多出的 {r['appended']} 段按同款样式追加在正文末尾"] if r.get("appended") else [])}
        print(f"[apply-template] exact 未成功（{r.get('warnings')}）→ 降级 rewrite")
        fallback_note = "；".join(r.get("warnings") or []) or "映射失败"
    else:
        fallback_note = ""

    tpl = data.template_html.strip()
    if len(tpl) > 30000:
        tpl = tpl[:30000]
        print("[apply-template] 模板超长已截断")
    user_msg = f"模板 HTML：\n{tpl}"
    if data.article:
        user_msg += f"\n\n文章内容：\n{data.article[:4000]}"
    result = await AiService.chat_deepseek(APPLY_TEMPLATE_PROMPT, user_msg, temperature=0.4, timeout=300)
    html = result.strip()
    if _is_config_notice(html):
        return {"error": _notice_text(html), "html": "", "mode": "article_only", "method": "rewrite"}
    import re as _re
    html = _re.sub(r'^```(?:html)?\s*', '', html)
    html = _re.sub(r'\s*```$', '', html)
    # 微信草稿箱/公众号复制来的图片可能带防盗链 → 自动下载到本地 uploads（预览可显示；发布时再传微信图库）
    html = await _download_remote_images(html)
    return {"html": html, "mode": "article_only", "method": "rewrite",
            "warnings": ([f"已降级为 AI 全量重写（{fallback_note}）"] if fallback_note else [])}


# 整标签匹配 + 标签内单独找属性。旧实现是 `<img\s+src="..."`：
# **只认「src 紧跟 img」且双引号**，而公众号草稿里的图是
# `<img class="rich_pages wxw-img" data-ratio="0.66" src="https://mmbiz.qpic.cn/…">`
# ——属性顺序一变就整篇一张图都不本地化（防盗链 → 套用模板后预览全裂，且没有任何报错）。
_IMG_TAG = re.compile(r'<img\b[^>]*>', re.I)
# `(?<![-\w])` 不能省：`\bsrc` 在 `data-src="…"` 里也成立（`-` 是非单词字符），
# 会把懒加载地址当成真 src 就地改写，图片反而彻底不显示。
_ATTR_SRC = re.compile(r'''(?<![-\w])(\bsrc\s*=\s*)(["'])(.*?)\2''', re.I | re.S)
_ATTR_DATA_SRC = re.compile(r'''(\bdata-src\s*=\s*)(["'])(.*?)\2''', re.I | re.S)
_IMG_EXTS = {'.png': '.png', '.jpg': '.jpg', '.jpeg': '.jpg', '.gif': '.gif',
             '.webp': '.webp', '.bmp': '.bmp'}
_CT_EXTS = (('image/png', '.png'), ('image/jpeg', '.jpg'), ('image/jpg', '.jpg'),
            ('image/gif', '.gif'), ('image/webp', '.webp'), ('image/bmp', '.bmp'))


def _img_ref(tag: str):
    """标签里的图地址 → (属性名, 地址)。优先 src，缺失/空值时退 data-src（懒加载写法）"""
    m = _ATTR_SRC.search(tag)
    if m and m.group(3).strip():
        return 'src', m.group(3).strip()
    m = _ATTR_DATA_SRC.search(tag)
    if m and m.group(3).strip():
        return 'data-src', m.group(3).strip()
    return None


def _img_ext(src: str, content_type: str = '') -> str:
    """按 URL 后缀定扩展名，拿不到就看 Content-Type。

    旧实现一律存成 .png：JPEG 字节配 image/png 头，浏览器能嗅探出来，
    但后续上传公众号图库/二次处理会按 png 解析失败。
    """
    import os as _os
    path = (src or '').split('?')[0].split('#')[0]
    ext = _os.path.splitext(path)[1].lower()
    if ext in _IMG_EXTS:
        return _IMG_EXTS[ext]
    ct = (content_type or '').lower()
    for k, v in _CT_EXTS:
        if k in ct:
            return v
    return '.png'


async def _download_remote_images(html: str) -> str:
    """把 HTML 里的远程图片（非本地 uploads）下载转存到本地，src 换成 /uploads/xxx；失败保留原 src"""
    import hashlib, os
    from config import UPLOAD_DIR
    if not html:
        return html

    def _local(src: str) -> bool:
        return (not src) or src.startswith('/') or src.startswith('data:') or src.startswith('blob:')

    async def _fetch(src: str):
        # 第29批会审补（SSRF 同族）：原来只有一句 "localhost/127.0.0.1 就跳过" 的字符串判断，
        # 挡不住 10.x / 192.168.x / 169.254.169.254 / [::ffff:127.0.0.1] 等写法 ——
        # 而这段会对 AI 生成/模板 HTML 里的**每一个** <img src> 发请求（攻击面很大）。
        # 统一走 safe_get：内网/回环/元数据地址直接拒绝（保留原 src，不阻断整篇生成）。
        try:
            resp = await safe_get(src, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36"})
            if resp.status_code != 200 or not resp.content:
                return None
            fn = hashlib.md5(src.encode()).hexdigest()[:16] + _img_ext(src, resp.headers.get('content-type', ''))
            dest = os.path.join(UPLOAD_DIR, fn)
            if not os.path.exists(dest):
                os.makedirs(UPLOAD_DIR, exist_ok=True)
                with open(dest, 'wb') as f:
                    f.write(resp.content)
            return f'/uploads/{fn}'
        except UnsafeURLError:
            return None   # 内网/非法地址：保留原 URL（前端显示不出来也不会连内网）
        except Exception as e:
            print(f"[apply-template] 图片下载失败 {src[:60]}: {str(e)[:80]}")
            return None

    # ① 收集唯一远程地址（同一张图在页面里可能出现多次）② 并发下载（原实现串行 await，
    #    一篇 10 图的模板要串 10 个网络往返）③ 再回写
    want = []
    for m in _IMG_TAG.finditer(html):
        ref = _img_ref(m.group(0))
        if ref and not _local(ref[1]) and ref[1] not in want:
            want.append(ref[1])
    if not want:
        return html
    got = await asyncio.gather(*[_fetch(s) for s in want], return_exceptions=True)
    mapping = {s: r for s, r in zip(want, got) if isinstance(r, str) and r}

    def _swap(m):
        tag = m.group(0)
        ref = _img_ref(tag)
        if not ref:
            return tag
        attr, src = ref
        new = mapping.get(src)
        if not new:
            return tag
        if attr == 'src':
            out = _ATTR_SRC.sub(lambda mm: f'{mm.group(1)}{mm.group(2)}{new}{mm.group(2)}', tag, count=1)
            # 同时把 data-src 摘掉：公众号草稿里的图常是 `src="占位" data-src="真实地址"`，
            # 我们把 src 换成本地图后，data-src 还留着微信 CDN 地址（含防盗链参数）。
            # 一旦宿主按 data-src 懒加载，就会越过本地图去请求微信 → 又是"此图来自微信公众平台"。
            # 本地图已经在 src 上了，data-src 只剩风险，没有用途。
            if _ATTR_DATA_SRC.search(out):
                out = _ATTR_DATA_SRC.sub(lambda mm: f'{mm.group(1)}{mm.group(2)}{new}{mm.group(2)}', out, count=1)
            return out
        # 命中 data-src：懒加载写法必须补一个真 src，否则微信/浏览器不显示
        m2 = _ATTR_SRC.search(tag)
        if m2 and not m2.group(3).strip():
            return _ATTR_SRC.sub(lambda mm: f'{mm.group(1)}{mm.group(2)}{new}{mm.group(2)}', tag, count=1)
        return tag[:-1].rstrip() + f' src="{new}">'

    return _IMG_TAG.sub(_swap, html)


ANALYZE_TEMPLATE_PROMPT = """你是公众号模板结构分析师。分析给定的模板 HTML（用户复制过来的完整排版），输出结构化分析。
1. **图片位**：模板中所有 <img> 或明显的图片占位区——描述位置（如：引言下方/正文中部/结尾）、当前是什么（真实图/占位图）、尺寸特征
2. **文字位**：标题区、副标题、正文段落、按钮/标签等占位文字区——描述位置和期望的内容类型
3. 结合文章内容（如果提供）给出建议：每个图片位建议放什么图（匹配文章哪一段）、每个文字位建议填什么
只输出 JSON：
{"image_spots": [{"position": "位置描述", "current": "占位图/真实图", "suggest": "建议放什么图/对应文章哪段"}], "text_spots": [{"position": "位置描述", "suggest": "建议填什么"}], "summary": "整体结论"}
"""


@router.post("/write")
async def ai_write(data: WriteRequest):
    # 第 58 批：这里原本挂 `db: Session = Depends(get_db)` 但整个函数不用库
    # —— 每次请求白开一个 session（写完不关，靠 GC）。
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
    if _is_config_notice(content):
        return {"error": _notice_text(content), "title": "", "content": ""}
    title = await AiService.chat_deepseek("你是公众号标题生成专家，输出简短有力的标题。",
                                          f"为以下文章生成标题：\n\n主题：{data.topic}", temperature=0.9)
    title = title.strip().strip('"').strip("'").strip('"')
    # 标题是**第二次**调用，正文成功不代表它也成功（限流/欠费常只打到第二次）：
    # 不拦就会把 "[AI 调用失败：429…]" 当成文章标题存进库。退回正文首行。
    if _is_config_notice(title) or not title:
        title = ""
        for _ln in content.splitlines():
            _t = re.sub(r'<[^>]+>', '', _ln).strip()
            if 6 <= len(_t) <= 40:
                title = _t
                break
    return {"title": title, "content": content}


@router.post("/auto-watermark")
async def ai_auto_watermark(data: dict):
    from services.watermark_service import detect_watermark_mask, get_comfyui_workflow
    import tempfile
    import httpx

    image_url = data.get("image_url", "")
    if not image_url:
        return {"error": "No image URL"}

    # ⚠️ 安全（第29批会审补）：`image_url` 是客户端可传的任意地址，原来 httpx 直连 →
    # 又一条 SSRF 入口（把内网返回的内容当图片处理再返回结果）。
    # 分两种来源，**本机资源不走 safe_get**（否则会被"内网拒绝"误伤）：
    #   ① `/uploads/...`：直接读盘（最快，也不产生自发 HTTP）
    #   ② 其它本机 API（如 `/api/images/{id}/raw`）：自访问 self_base_url，可信
    #   ③ 外链：走 safe_get（预检 + 每跳复检 + 体积上限）
    img_bytes = None
    if image_url.startswith("/"):
        rel = image_url.split("?")[0].split("#")[0].lstrip("/")
        if rel.startswith("uploads/"):
            try:
                img_bytes = (Path(UPLOAD_DIR) / rel[len("uploads/"):]).read_bytes()
            except Exception:
                img_bytes = None
        if img_bytes is None:
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.get(f"{self_base_url()}{image_url}")
                r.raise_for_status()
                img_bytes = r.content
    else:
        try:
            r = await safe_get(image_url)
            r.raise_for_status()
            img_bytes = r.content
        except UnsafeURLError as e:
            raise HTTPException(400, f"图片地址不允许抓取：{e}")

    # 写临时文件
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    try:
        tmp.write(img_bytes)
        tmp.close()

        # 自动检测水印生成蒙版
        mask_path = detect_watermark_mask(tmp.name)
        if not mask_path:
            # 没检出蒙版就等于没有可擦的区域：直接 500/None 会让前端拿到空 url 再去 fetch(null)
            return {"error": "没有检测到水印区域（这张图可能本来就没有水印，或水印太淡）"}

        # LaMa 去水印
        result_url = await get_comfyui_workflow(tmp.name, mask_path)
        if not result_url:
            # ComfyUI 离线/排队超时：契约是给 error 字段，不是给 null
            return {"error": "去水印失败：本地 ComfyUI 没有返回图片（检查 ComfyUI 是否已启动）"}
        return {"image_url": result_url}
    except HTTPException:
        raise
    except Exception as e:
        print(f"[auto-watermark] 失败: {e}")
        return {"error": f"去水印失败：{type(e).__name__}（检查 ComfyUI 是否已启动）"}
    finally:
        import os
        try:
            os.unlink(tmp.name)
        except Exception:
            pass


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
    if _is_config_notice(result):
        return {"error": _notice_text(result), "prompt": ""}
    return {"prompt": result.strip()}

# ==================== Agent 会话事件流（第 78 批 P3）====================
@router.get("/agent-sessions")
async def list_agent_sessions():
    """列出最近的 Agent 运行会话，供前端展示时间线。"""
    from config import DATA_DIR
    root = os.path.join(str(DATA_DIR), "agent_runs")
    if not os.path.isdir(root):
        return {"sessions": []}
    out = []
    for name in sorted(os.listdir(root), reverse=True)[:20]:
        p = os.path.join(root, name, "agent_session.json")
        if not os.path.isfile(p):
            continue
        try:
            d = _json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        # 顺带带上花费/步数/是否完成，前端历史列表要显示（读不到就留空）
        guard, done = {}, False
        sp = os.path.join(root, name, "state.json")
        if os.path.isfile(sp):
            try:
                st = _json.load(open(sp, encoding="utf-8"))
                guard = st.get("guard") or {}
                done = bool(st.get("done"))
            except Exception:
                pass
        out.append({"id": name, "goal": d.get("goal") or "",
                    "events": len(d.get("events") or []),
                    "cost": guard.get("spent"), "turn": guard.get("turn"),
                    "done": done,
                    "stop": d.get("stop")})
    return {"sessions": out}


@router.get("/agent-session/{session_id}")
async def get_agent_session(session_id: str):
    """读某次运行的完整事件流（append-only 日志，可回放）。

    前端可在装配进行中轮询这个端点，实时展示 Agent 的思考/调工具/结果。
    """
    from config import DATA_DIR
    # 防路径穿越：只允许时间戳目录名
    if not re.fullmatch(r"\d{8}-\d{6}", session_id):
        raise HTTPException(400, "会话 id 格式不对")
    p = os.path.join(str(DATA_DIR), "agent_runs", session_id, "agent_session.json")
    if not os.path.isfile(p):
        raise HTTPException(404, "会话不存在")
    try:
        return _json.load(open(p, encoding="utf-8"))
    except Exception as e:
        raise HTTPException(500, f"读取会话失败：{e}")


# ==================== 内化 Agent 对话（第 79 批 P4）====================
class AgentChatRequest(BaseModel):
    goal: str = ""
    article: str = ""          # 有正文 = 要它做推文；空 = 问答/巡检
    images: list = []          # 附件图片（/uploads/... 或 http），也是排版配图池
    docs: list = []            # 附件文档（Word/PDF/Excel/PPT）解析后的 {name,chars,text,kind}
    budget: float = 0          # 0 = 按 effort 预设（前端不再自己拍）
    turns: int = 0             # 0 = 按 effort 预设
    effort: str = "standard"   # fast / standard / deep（思考推理等级）
    session_id: str = ""       # 本轮运行目录（前端自己生成，用来轮询实时事件流）
    thread_id: str = ""        # 会话 id：多轮对话共用一个，空则按 session_id 新建
    history: list = []         # 兼容老调用方；有 thread 时以后端落盘的为准


# 思考等级 → (预算, 轮次)。deep 给更多轮次和预算，因为它会先想再动手。
EFFORT_PRESET = {
    "fast": {"auto": (0.6, 6), "article": (1.5, 10)},
    "standard": {"auto": (1.0, 8), "article": (2.0, 12)},
    "deep": {"auto": (2.4, 18), "article": (3.0, 16)},
}


def _effort_limits(effort: str, mode: str, budget: float, turns: int) -> tuple[float, int]:
    e = effort if effort in EFFORT_PRESET else "standard"
    b, t = EFFORT_PRESET[e][mode if mode in ("auto", "article") else "auto"]
    return (float(budget) if float(budget or 0) > 0 else b,
            int(turns) if int(turns or 0) > 0 else t)


@router.post("/agent-chat")
async def agent_chat(data: AgentChatRequest):
    """工作室助手：替代外接 CowAgent（9899）。

    与装配节点的区别：这里路径完全交给模型（mode=auto），
    它自己决定是查文章、搜资料，还是从头做一篇推文。
    """
    goal = (data.goal or "").strip()
    article = data.article or ""
    # 只发文件/图片（没打字）也要能用
    _docs = [d for d in (data.docs or []) if isinstance(d, dict) and (d.get("text") or "").strip()]
    if not goal and not article and _docs:
        goal = "看看这份文档，说说里面讲了什么"
    # 只发图片（没打字）也要能用：当成"看看这几张图"
    if not goal and not article and (data.images or []):
        goal = "看看这几张图，告诉我里面是什么、能不能用"
    if not goal and not article:
        raise HTTPException(400, "请给一个目标或粘贴正文")
    from services.agent_core.loop import AgentCore
    from config import DATA_DIR
    import time as _t
    # 有正文就按"做推文"跑（确定性四步强推），否则当通用助手。
    # 只看长度会误判：195 字的短文 + "把这篇排成推文" 也属于做推文。
    _kw = ("排版", "排成", "排一篇", "推文", "做成", "公众号", "重排")
    # 发来的是文档 + 说"排成推文"：文档正文就是原文，别让它空着去猜
    if not article and _docs and any(k in goal for k in _kw):
        article = str(_docs[0].get("text") or "")[:60000]
    _is_article_task = len(article) > 200 or (
        len(article.strip()) >= 40 and any(k in goal for k in _kw))
    mode = "article" if _is_article_task else "auto"
    budget, turns = _effort_limits(data.effort, mode, data.budget, data.turns)
    # 会话目录名：前端给了就用它（好让它在跑的时候轮询事件流），否则服务器自己取时间戳
    sid = data.session_id if re.fullmatch(r"\d{8}-\d{6}", data.session_id or "") else ""
    work = os.path.join(str(DATA_DIR), "agent_runs", sid or _t.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(work, exist_ok=True)
    _images = [u if isinstance(u, str) else (u.get("url") or "")
               for u in (data.images or [])]

    # ── 会话线程：这是"刷新/重启还在"的关键 ─────────────────
    # 上下文必须在 add_user 之前取，否则本轮目标会重复出现两遍。
    from services.agent_core.thread import Thread
    tid = data.thread_id if re.fullmatch(r"\d{8}-\d{6}", data.thread_id or "") else ""
    th = Thread.get_or_create(tid or os.path.basename(work), title=goal)
    memory_block = th.context() if th.messages else ""
    th.add_user(goal or "把文章做成公众号推文", article, images=_images, docs=_docs)

    # 「逐条确认」档：上一轮助手询问"是否执行"，这一轮用户回复"同意/可以/安装"
    # 就是明确授权。只对 exec 组工具生效，且提示词要求只做问过的那件事。
    # 不这么做的话，用户点了头，模型还会再问一遍 —— 实测连问两轮，活干不下去。
    _APPROVE = re.compile(
        r"^\s*(可以|同意|确认|好|行|嗯|ok|okay|yes|装吧|安装吧|执行吧|开始吧|"
        r"就这么办|按这个来|按上面的来|批准|那就(装|执行|开始|按)|就(装|执行|开始)吧)",
        re.I)
    approved = bool(_APPROVE.match(goal or ""))
    agent = AgentCore(budget=budget, max_turns=turns, mode=mode,
                      effort=data.effort or "standard", approved=approved)
    try:
        res = await asyncio.wait_for(
            agent.run(goal or "把文章做成公众号推文", article=article,
                      images=_images, docs=_docs, workdir=work,
                      history=[h for h in (data.history or [])
                               if isinstance(h, dict)][-8:],
                      memory_block=memory_block,
                      # 比路由层 400s 早 20s 收手，留出"把半成品交出去"的时间
                      deadline_s=380.0), timeout=400.0)
    except asyncio.TimeoutError:
        # 超时也要落盘：下次能看见"这轮没跑完"，还能从检查点续
        try:
            th.add_assistant(answer="（超时中断，可从检查点继续）",
                             run=os.path.basename(work), mode=mode,
                             stopped="timeout")
        except Exception:
            pass
        return {"ok": False, "error": "Agent 超时（400s）",
                "session_id": os.path.basename(work),
                "thread_id": th.id, "resumable": True}

    # 把这一轮写进会话（成品 HTML 单独落文件）
    try:
        th.add_assistant(
            answer=res.get("answer") or "",
            html=res.get("html") or "",
            run=os.path.basename(work), mode=mode,
            cost=(res.get("guard") or {}).get("spent") or 0,
            steps=res.get("steps") or 0,
            tools=[t.get("action") for t in (res.get("trace") or [])][:10],
            stopped=((res.get("stopped") or {}).get("reason") or ""))
    except Exception as e:
        print(f"[agent] 会话落盘失败：{e}")

    return {
        # 以前无条件 True：AgentCore.run 崩了（html="" answer="" stopped=crash）
        # 前端仍显示"成功但什么都没说"，用户以为是自己没说清楚。
        "ok": bool(res.get("ok", True)),
        "error": res.get("error") or "",
        "mode": mode,
        "session_id": os.path.basename(work),
        "thread_id": th.id,
        "thread_title": th.data.get("title") or "",
        "answer": res.get("answer") or "",
        "html": res.get("html") or "",
        "steps": res.get("steps"),
        "cost": (res.get("guard") or {}).get("spent"),
        "events": res.get("session") or [],
        "trace": res.get("trace") or [],
        "stopped": res.get("stopped"),
    }


@router.post("/agent-resume")
async def agent_resume(data: AgentChatRequest):
    """续跑：从 state.json 接着干（超时/断线/服务重启后的急救入口）。"""
    from services.agent_core.loop import AgentCore
    from config import DATA_DIR
    if not re.fullmatch(r"\d{8}-\d{6}", data.session_id or ""):
        raise HTTPException(400, "会话 id 格式不对")
    work = os.path.join(str(DATA_DIR), "agent_runs", data.session_id)
    try:
        res = await asyncio.wait_for(
            AgentCore.resume(work, budget=float(data.budget or 1.0),
                             max_turns=int(data.turns or 8),
                             effort=data.effort or "standard"),
            timeout=400.0)
    except FileNotFoundError:
        raise HTTPException(404, "这个会话没有检查点，无法续跑")
    except asyncio.TimeoutError:
        return {"ok": False, "error": "续跑超时", "session_id": data.session_id,
                "resumable": True}
    # 续跑完把这一轮补进会话（同一 run 更新，不新增一条）
    tid = data.thread_id if re.fullmatch(r"\d{8}-\d{6}", data.thread_id or "") else ""
    if tid:
        try:
            from services.agent_core.thread import Thread
            th = Thread.load(tid)
            if th:
                th.upsert_assistant_by_run(
                    data.session_id,
                    answer=res.get("answer") or "",
                    html=res.get("html") or "",
                    cost=(res.get("guard") or {}).get("spent") or 0,
                    steps=res.get("steps") or 0,
                    stopped=((res.get("stopped") or {}).get("reason") or ""))
        except Exception:
            pass
    return {"ok": True, "session_id": data.session_id, "thread_id": tid or None,
            "answer": res.get("answer") or "", "html": res.get("html") or "",
            "steps": res.get("steps"),
            "cost": (res.get("guard") or {}).get("spent"),
            "events": res.get("session") or []}


@router.get("/agent-memory")
async def agent_memory():
    """工作室记忆：跑过的任务 + 学到的版式经验 + 明确记下的事实 + 会话统计。"""
    from services.agent_core.memory import LongMemory
    from services.agent_core import thread as _th
    m = LongMemory()
    runs = [{"goal": it.get("key"), "t": it.get("t"),
             **(it.get("value") or {})} for it in m.recent_runs(8)]
    layouts = [{"key": it.get("key"), "value": it.get("value"),
                "hits": it.get("hits"), "t": it.get("t")}
               for it in m.recall("layout", top=8)]
    facts = [{"key": it.get("key"), "value": it.get("value"),
              "kind": it.get("kind"), "t": it.get("t")}
             for it in m.facts(20)]
    return {"runs": runs, "layouts": layouts, "facts": facts,
            "threads": _th.stats(), "count": len(m.items)}


class AgentSaveRequest(BaseModel):
    title: str = ""
    html: str = ""


@router.post("/agent-save")
async def agent_save(data: AgentSaveRequest):
    """把助手产出的 HTML 存成文章草稿（前端"存草稿"按钮）。"""
    from services.agent_core import builtin_tools as _BT
    r = _json.loads(_BT._save_article(data.title or "AI 生成的推文", data.html))
    if not r.get("ok"):
        raise HTTPException(400, r.get("error") or "保存失败")
    return r


# ==================== 附件 / 用量统计 / 文件权限（第 81 批）====================
@router.post("/agent-upload")
async def agent_upload(file: UploadFile = File(...)):
    """助手对话里的图片附件：落进 uploads/agent/<日期>/，返回可直接引用的地址。

    不建图片库记录 —— 这是"发给助手看的图"，不是素材。用户要留着用再入库。
    """
    import hashlib
    import time as _t
    content = await file.read()
    if not content:
        raise HTTPException(400, "空文件")
    if len(content) > 12 * 1024 * 1024:
        raise HTTPException(400, "图片太大（上限 12MB）")
    name = file.filename or "image.png"
    ext = os.path.splitext(name)[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"):
        ext = ".png"
    w = h = 0
    try:
        from io import BytesIO
        from PIL import Image as _PIL
        with _PIL.open(BytesIO(content)) as probe:
            probe.verify()          # 只验"是不是真图片"，不信后缀
        with _PIL.open(BytesIO(content)) as probe:
            w, h = probe.size
    except Exception:
        raise HTTPException(400, "不是有效的图片文件")
    day = _t.strftime("%Y%m%d")
    d = os.path.join(str(UPLOAD_DIR), "agent", day)
    os.makedirs(d, exist_ok=True)
    fn = hashlib.sha1(content).hexdigest()[:14] + ext
    with open(os.path.join(d, fn), "wb") as f:
        f.write(content)
    return {"ok": True, "url": f"/uploads/agent/{day}/{fn}", "name": name,
            "bytes": len(content), "w": w, "h": h}


@router.post("/agent-upload-doc")
async def agent_upload_doc(file: UploadFile = File(...)):
    """助手对话里的文档附件（第 82 批）：Word/PDF/Excel/PPT/文本 → 解析成正文。

    为什么在服务端解析：浏览器拿不到 PDF/Office 的正文，让模型"读文件"又得
    知道路径。这里存一份原件（方便回溯）+ 返回纯文本，对话里直接当上下文。
    """
    import hashlib
    import time as _t
    from services.agent_core import fsguard
    content = await file.read()
    if not content:
        raise HTTPException(400, "空文件")
    if len(content) > 25 * 1024 * 1024:
        raise HTTPException(400, "文件太大（上限 25MB）")
    name = file.filename or "文档"
    ext = os.path.splitext(name)[1].lower()
    # 老 .doc/.xls/.ppt 也收：本机 Office 能转 PDF，再抽文本/看页图。
    if ext not in (".docx", ".doc", ".pdf", ".xlsx", ".xlsm", ".xls", ".pptx", ".ppt",
                   ".txt", ".md", ".markdown", ".csv", ".tsv", ".json",
                   ".png", ".jpg", ".jpeg", ".webp"):
        raise HTTPException(400, f"暂不支持 {ext or '这种'} 文件；支持 Word/PDF/Excel/PPT/文本/图片")
    day = _t.strftime("%Y%m%d")
    d = os.path.join(str(UPLOAD_DIR), "agent", "docs", day)
    os.makedirs(d, exist_ok=True)
    fn = hashlib.sha1(content).hexdigest()[:14] + ext
    full = os.path.join(d, fn)
    with open(full, "wb") as f:
        f.write(content)
    got = fsguard.extract_attachment(full, max_chars=40000)
    source = "text"
    ocr_pages = 0
    # 抽不出文本层（扫描件 / 图片版 Word / 老格式）→ 像人一样逐页看图读。
    # 这是第 83 批的核心：文档不只是"一串字节"，它首先是一页页能看的画面。
    if not got.get("ok") and (got.get("need_vision") or ext in
                              (".doc", ".xls", ".ppt", ".png", ".jpg", ".jpeg", ".webp")):
        from services.agent_core import docvision
        v = await docvision.read_vision(full, max_pages=6)
        if v.get("ok"):
            got = {"ok": True, "kind": v.get("kind") or ext.lstrip("."),
                   "chars": v.get("chars"), "text": v.get("text"),
                   "truncated": False}
            source = "vision"
            ocr_pages = len(v.get("pages") or [])
        else:
            got = {"ok": False,
                   "error": (got.get("error", "") + "；" +
                             str(v.get("error") or "")).strip("；")}
    if not got.get("ok"):
        try:
            os.remove(full)
        except OSError:
            pass
        raise HTTPException(400, got.get("error") or "解析失败")
    return {"ok": True, "name": name, "kind": got.get("kind"),
            "chars": got.get("chars"), "truncated": got.get("truncated"),
            "text": got.get("text"), "path": full, "source": source,
            "ocr_pages": ocr_pages,
            "url": f"/uploads/agent/docs/{day}/{fn}", "bytes": len(content)}


@router.get("/agent-usage")
async def agent_usage(days: int = 30):
    """用量统计（后台）：总花费、按天、按模式、工具榜、最近几轮。

    用户拍板"计费不要显示到每段对话上"，所以前端只在 设置 → 工作室助手 里看。
    """
    from services.agent_core import usage as _usage
    return _usage.summary(days=days)


@router.get("/agent-fs-perm")
async def agent_fs_perm():
    """助手文件权限（第 82 批：三档 read / scoped / full + 授权目录）。"""
    from services.agent_core import fsguard
    perm = fsguard.load_perm()
    return {"ok": True, "level": perm["level"], "levels": fsguard.LEVEL_INFO,
            "exec": perm.get("exec", "ask"), "exec_levels": fsguard.EXEC_INFO,
            "read": perm["read"], "write": perm["write"],
            "sandbox": fsguard.SANDBOX}


class AgentPermRequest(BaseModel):
    level: str = ""            # read / scoped / full；空=不改
    exec: str = ""             # off / ask / auto；空=不改
    read: list = []
    write: list = []


@router.post("/agent-fs-perm")
async def set_agent_fs_perm(data: AgentPermRequest):
    """改权限档位/授权目录。只校验"是不是存在的文件夹"，不替用户创建。"""
    from services.agent_core import fsguard
    bad = []
    read = [p for p in (data.read or []) if str(p).strip()]
    write = [p for p in (data.write or []) if str(p).strip()]
    for p in read + write:
        if not os.path.isdir(os.path.expanduser(str(p))):
            bad.append(str(p))
    if bad:
        raise HTTPException(400, "这些路径不是已存在的文件夹：" + "、".join(bad[:3]))
    cur = fsguard.load_perm()
    lv = data.level if data.level in fsguard.LEVELS else cur["level"]
    ev = data.exec if data.exec in fsguard.EXEC_LEVELS else cur.get("exec", "ask")
    perm = fsguard.save_perm({"level": lv, "exec": ev, "read": read, "write": write})
    return {"ok": True, "level": perm["level"], "levels": fsguard.LEVEL_INFO,
            "exec": perm.get("exec", "ask"), "exec_levels": fsguard.EXEC_INFO,
            "read": perm["read"], "write": perm["write"]}


# ==================== 自升级（第 82 批：带快照与自动回滚）====================
@router.get("/agent-upgrade")
async def agent_upgrade_status():
    from services import selfupgrade
    return selfupgrade.status()


class UpgradeBegin(BaseModel):
    label: str = ""


class UpgradeFile(BaseModel):
    path: str
    content: str


class UpgradeValidate(BaseModel):
    build: bool = False


class UpgradeRollback(BaseModel):
    id: str = ""


@router.post("/agent-upgrade/begin")
async def agent_upgrade_begin(data: UpgradeBegin):
    from services import selfupgrade
    return selfupgrade.begin(data.label)


@router.post("/agent-upgrade/file")
async def agent_upgrade_file(data: UpgradeFile):
    from services import selfupgrade
    r = selfupgrade.put(data.path, data.content)
    if not r.get("ok"):
        raise HTTPException(400, r.get("error") or "写入暂存失败")
    return r


@router.post("/agent-upgrade/validate")
async def agent_upgrade_validate(data: UpgradeValidate):
    from services import selfupgrade
    return selfupgrade.validate(build=bool(data.build))


@router.post("/agent-upgrade/apply")
async def agent_upgrade_apply():
    from services import selfupgrade
    r = selfupgrade.apply()
    if not r.get("ok"):
        raise HTTPException(400, r.get("error") or "升级失败")
    return r


@router.post("/agent-upgrade/rollback")
async def agent_upgrade_rollback(data: UpgradeRollback):
    from services import selfupgrade
    r = selfupgrade.rollback(data.id)
    if not r.get("ok"):
        raise HTTPException(400, r.get("error") or "回滚失败")
    return r


# ==================== 会话线程（第 80 批：大记忆 / 会话管理）====================
@router.get("/agent-threads")
async def list_agent_threads(q: str = "", archived: int = 0, limit: int = 60):
    """会话列表（按更新时间倒序，置顶优先）。q 搜索标题/摘要/正文。

    archived: 0=只看进行中（默认） / 1=全部 / 2=只看归档。
    """
    from services.agent_core import thread as _th
    mode = max(0, min(2, int(archived or 0)))
    return {"threads": _th.list_threads(q=q, limit=max(1, min(200, limit)),
                                        include_archived=mode >= 1,
                                        only_archived=mode == 2),
            "stats": _th.stats()}


@router.get("/agent-threads/{thread_id}")
async def get_agent_thread(thread_id: str):
    """读一个会话的完整消息（刷新页面/换设备/重启后靠它恢复）。"""
    from services.agent_core import thread as _th
    if not _th.valid_id(thread_id):
        raise HTTPException(400, "会话 id 格式不对")
    t = _th.Thread.load(thread_id)
    if not t:
        raise HTTPException(404, "会话不存在")
    return {"id": t.id, "data": t.data, "messages": t.messages}


@router.get("/agent-threads/{thread_id}/html/{idx}")
async def get_thread_msg_html(thread_id: str, idx: int):
    """按需拉某一轮产出的成品 HTML（不塞进会话 json，避免越滚越大）。"""
    from services.agent_core import thread as _th
    t = _th.Thread.load(thread_id)
    if not t:
        raise HTTPException(404, "会话不存在")
    html = t.msg_html(idx)
    if not html:
        raise HTTPException(404, "这一轮没有成品")
    return {"html": html}


class ThreadPatchRequest(BaseModel):
    title: str = ""
    archived: bool | None = None
    pinned: bool | None = None


@router.patch("/agent-threads/{thread_id}")
async def patch_agent_thread(thread_id: str, data: ThreadPatchRequest):
    """重命名 / 归档 / 置顶。"""
    from services.agent_core import thread as _th
    t = _th.Thread.load(thread_id)
    if not t:
        raise HTTPException(404, "会话不存在")
    if data.title:
        t.rename(data.title)
    if data.archived is not None:
        t.archive(bool(data.archived))
    if data.pinned is not None:
        t.set_pinned(bool(data.pinned))
    return {"ok": True, "thread": t.brief()}


@router.delete("/agent-threads/{thread_id}")
async def delete_agent_thread(thread_id: str):
    """删除会话（含消息与成品文件）。前端必须二次确认。"""
    from services.agent_core import thread as _th
    t = _th.Thread.load(thread_id)
    if not t:
        raise HTTPException(404, "会话不存在")
    t.delete()
    return {"ok": True, "deleted": thread_id}


class ThreadBulkRequest(BaseModel):
    ids: list[str] = []
    action: str = "archive"      # archive / unarchive / pin / unpin / delete


@router.post("/agent-threads/bulk")
async def bulk_agent_threads(data: ThreadBulkRequest):
    """批量归档 / 恢复 / 置顶 / 取消置顶 / 删除。单次最多 50 条。"""
    from services.agent_core import thread as _th
    action = (data.action or "").strip().lower()
    if action not in {"archive", "unarchive", "pin", "unpin", "delete"}:
        raise HTTPException(400, "不支持的批量操作")
    ids = list(dict.fromkeys(i for i in data.ids if _th.valid_id(i)))[:50]
    done: list[str] = []
    for tid in ids:
        t = _th.Thread.load(tid)
        if not t:
            continue
        if action == "archive":
            t.archive(True)
        elif action == "unarchive":
            t.archive(False)
        elif action == "pin":
            t.set_pinned(True)
        elif action == "unpin":
            t.set_pinned(False)
        else:
            t.delete()
        done.append(tid)
    return {"ok": True, "action": action, "done": done}


@router.get("/agent-threads/{thread_id}/export")
async def export_agent_thread(thread_id: str, format: str = "md"):
    """导出会话为 Markdown / JSON（浏览器直接下载，不落新文件）。"""
    from services.agent_core import thread as _th
    t = _th.Thread.load(thread_id)
    if not t:
        raise HTTPException(404, "会话不存在")
    if format == "json":
        body = _json.dumps({"id": t.id, "meta": t.data,
                            "messages": t.messages}, ensure_ascii=False, indent=2)
        media, ext = "application/json", "json"
    else:
        import time
        def _ts(v) -> str:
            try:
                return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(v)))
            except Exception:
                return ""
        lines = ["# " + str(t.data.get("title") or "未命名对话"), ""]
        lines.append("> 导出时间：%s · 消息 %d 条 · 累计花费 ¥%.3f" % (
            time.strftime("%Y-%m-%d %H:%M"), len(t.messages),
            float(t.data.get("cost") or 0)))
        if t.data.get("archived"):
            lines.append("> 状态：已归档")
        lines.append("")
        for m in t.messages:
            when = _ts(m.get("ts"))
            if m.get("role") == "user":
                lines += ["## 用户 · " + when, "", str(m.get("text") or ""), ""]
            else:
                lines += ["## 助手 · " + when, "", str(m.get("answer") or "") or "（本轮未给文字结论）", ""]
                if m.get("html_chars"):
                    lines += ["> 本轮生成了 %s 字的成品；在工作室助手打开原会话即可预览。" % m["html_chars"], ""]
        if t.data.get("summary"):
            lines += ["---", "", "## 历史摘要", "", str(t.data["summary"]), ""]
        body = "\n".join(lines)
        media, ext = "text/markdown", "md"
    safe_name = re.sub(r"[^A-Za-z0-9_-]", "", thread_id) or "thread"
    return Response(content=body, media_type=media + "; charset=utf-8",
                    headers={"Content-Disposition":
                             'attachment; filename="%s.%s"' % (safe_name, ext)})


class ForgetRequest(BaseModel):
    kind: str = "fact"        # fact / pref / layout
    key: str = ""


@router.post("/agent-forget")
async def agent_forget(data: ForgetRequest):
    """忘掉一条长期记忆（用户在"记忆"面板里点 ×）。"""
    from services.agent_core.memory import LongMemory
    m = LongMemory()
    n = m.forget(data.kind or "fact", data.key or "")
    return {"ok": True, "removed": n, "count": len(m.items)}




