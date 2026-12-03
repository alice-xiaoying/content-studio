# -*- coding: utf-8 -*-
"""模型注册表 + 功能绑定解析层（v2 总调度核心）
------------------------------------------------
数据存于 backend/settings.json（与旧 Key 配置同仓，单一事实来源），
通过 routes.settings._load/_save 读写（自动加密/解密 api_key）。

本模块是"后端真正消费"的入口：AiService 各功能在发起调用前，
先查"该功能绑定了哪个模型"，没有绑定则回落旧默认行为。
"""
from routes.settings import _load, _save, mask_matches

# 6 大功能（与前端面板一一对应）
# ⚠️ 曾经每个功能都带一个 "settings": {}（温度/生图尺寸/重绘强度…）。
# 那套字段**全仓没有任何读取方** —— 面板里转了、存了、后端从不看，是纯假控件
# （第 29 批收掉 UI，第 39 批把字段本身也删了）。要加"按功能调参"，
# 请加在**模型**的 parameters 上，并在调用方真的读它。
DEFAULT_FUNCTIONS = {
    "ai_writing": {"display_name": "AI写作"},
    "image_generation": {"display_name": "云端生图"},
    "image_editing": {"display_name": "AI修图"},
    "agent_assistant": {"display_name": "Agent助手"},
    "ai_analysis": {"display_name": "AI分析"},
    "ai_workflow": {"display_name": "AI工作流"},
    "layout_review": {"display_name": "版面审图（视觉）"},
}

# 支持的提供商（含本地）
# 字段说明（给"模型配置面板"用）：
#   base_url  默认基址，面板预填、可改
#   models    常用模型标识，下拉可选、也可手填
#   docs      去哪个页面申请 Key（面板上给"获取 Key"链接）
#   listable  是否支持 GET /v1/models 拉取模型列表
#   kind      chat=聊天文本 / image=生图
#   local     跑在本机（面板用「云端 / 本地」分组，并给出连通性检查提示）
#   key_optional  可以不填 Key（本地推理服务通常不校验；填了也照常带上）
PROVIDERS = [
    # ---------------- 云端 ----------------
    {"id": "deepseek", "name": "DeepSeek", "description": "深度求索官方 API", "chat": True, "image": False,
     "base_url": "https://api.deepseek.com", "listable": True, "kind": "chat",
     "docs": "https://platform.deepseek.com/api_keys",
     "models": ["deepseek-chat", "deepseek-reasoner"]},
    {"id": "siliconflow", "name": "硅基流动", "description": "DeepSeek 文本 + Qwen 系列生图/修图",
     "chat": True, "image": True, "base_url": "https://api.siliconflow.cn",
     "listable": True, "kind": "chat", "docs": "https://cloud.siliconflow.cn/account/ak",
     "models": ["deepseek-ai/DeepSeek-V3", "Qwen/Qwen2.5-72B-Instruct",
                "Qwen/Qwen2.5-VL-72B-Instruct", "black-forest-labs/FLUX.1-schnell"]},
    {"id": "openai", "name": "OpenAI", "description": "GPT 系列模型", "chat": True, "image": False,
     "base_url": "https://api.openai.com", "listable": True, "kind": "chat",
     "docs": "https://platform.openai.com/api-keys",
     "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "o4-mini"]},
    {"id": "anthropic", "name": "Anthropic", "description": "Claude 系列模型", "chat": True, "image": False,
     "base_url": "https://api.anthropic.com", "listable": True, "kind": "chat",
     "docs": "https://console.anthropic.com/settings/keys",
     "models": ["claude-3-5-sonnet-latest", "claude-3-5-haiku-latest"]},
    # ---------------- 本地语言模型（无需 Key） ----------------
    {"id": "ollama", "name": "Ollama", "description": "本地跑开源模型（Qwen/Llama/DeepSeek 蒸馏版）",
     "chat": True, "image": False, "base_url": "http://127.0.0.1:11434",
     "listable": True, "kind": "chat", "local": True, "key_optional": True,
     "docs": "https://ollama.com/download",
     "models": ["qwen2.5:7b", "qwen2.5:14b", "llama3.1:8b", "deepseek-r1:7b"]},
    {"id": "lmstudio", "name": "LM Studio", "description": "本地图形化推理（OpenAI 兼容服务）",
     "chat": True, "image": False, "base_url": "http://127.0.0.1:1234",
     "listable": True, "kind": "chat", "local": True, "key_optional": True,
     "docs": "https://lmstudio.ai/", "models": []},
    {"id": "llamacpp", "name": "llama.cpp", "description": "llama-server（GGUF 量化）",
     "chat": True, "image": False, "base_url": "http://127.0.0.1:8080",
     "listable": True, "kind": "chat", "local": True, "key_optional": True,
     "docs": "https://github.com/ggml-org/llama.cpp", "models": []},
    {"id": "vllm", "name": "vLLM", "description": "本地高吞吐推理服务",
     "chat": True, "image": False, "base_url": "http://127.0.0.1:8000",
     "listable": True, "kind": "chat", "local": True, "key_optional": True,
     "docs": "https://docs.vllm.ai/", "models": []},
    {"id": "cowagent", "name": "CowAgent", "description": "本地 Agent 助手", "chat": True, "image": False,
     "base_url": "http://localhost:9899", "listable": False, "kind": "chat",
     "local": True, "key_optional": True, "docs": "", "models": ["cowagent"]},
    {"id": "comfyui", "name": "本地 ComfyUI", "description": "本地生图（checkpoint 需自行下载）",
     "chat": False, "image": True, "base_url": "http://127.0.0.1:8188", "listable": False,
     "kind": "image", "local": True, "key_optional": True, "docs": "", "models": []},
    # ---------------- 其它 ----------------
    {"id": "custom", "name": "自定义（OpenAI 兼容）", "description": "任何兼容 /v1/chat/completions 的服务",
     "chat": True, "image": False, "base_url": "", "listable": True, "kind": "chat",
     "key_optional": True, "docs": "", "models": []},
]


def provider_meta(provider: str) -> dict:
    for p in PROVIDERS:
        if p["id"] == provider:
            return p
    return {}


def is_local(provider: str) -> bool:
    return bool(provider_meta(provider).get("local"))


def key_optional(provider: str) -> bool:
    """该提供商是否允许空 Key。

    本地推理服务（Ollama / LM Studio / llama.cpp / vLLM）默认不校验 Key，
    早期这里一刀切要求 Key → 本地模型永远报「未填写 API Key」，等于接不进来。
    """
    return bool(provider_meta(provider).get("key_optional"))

# 各供应商默认基址（面板预填 / 调用兜底）
# ⚠️ 这个常量曾被"替换 PROVIDERS 块"时连带删掉，导致 /api/ai-config/state 500 —— 改动时留意。
DEFAULT_BASE_URLS = {p["id"]: (p.get("base_url") or "") for p in PROVIDERS if p.get("base_url")}

# 协议分流由 ai_service.chat_with_provider 按 provider 判断（anthropic / cowagent 特殊，
# 其余一律走 OpenAI 兼容 /v1/chat/completions）。原来这里的 _CHAT_COMPAT/_ANTHROPIC/_COWAGENT
# 三个常量没有任何读取方 —— 留着会让后来人以为改了它就改了路由，已删除。


# ================= 模型注册表 CRUD =================

def list_models() -> list:
    return _load().get("models") or []


def _save_models(models):
    d = _load()
    d["models"] = models
    _save(d)


def get_model(model_id: str) -> dict or None:
    for m in list_models():
        if m.get("id") == model_id:
            return m
    return None


def upsert_model(model: dict) -> bool:
    models = list_models()
    existing = [m for m in models if m.get("id") == model.get("id")]
    if existing:
        idx = models.index(existing[0])
        # 前端回传掩码时保留原 key
        old_key = existing[0].get("api_key") or ""
        if model.get("api_key") and mask_matches(model["api_key"], old_key):
            model["api_key"] = old_key
        models[idx] = model
    else:
        models.append(model)
    _save_models(models)
    return True


def delete_model(model_id: str) -> bool:
    models = list_models()
    before = len(models)
    models = [m for m in models if m.get("id") != model_id]
    _save_models(models)
    return len(models) < before


# ================= 功能绑定 =================

def list_functions() -> list:
    d = _load()
    funcs = d.get("functions") or {}
    out = []
    for name, meta in DEFAULT_FUNCTIONS.items():
        f = funcs.get(name) or {}
        out.append({
            "function_name": name,
            "display_name": f.get("display_name") or meta["display_name"],
            "available_models": f.get("available_models") or [],
            "default_model": f.get("default_model") or "",
        })
    return out


def get_function_config(function_name: str) -> dict or None:
    for f in list_functions():
        if f["function_name"] == function_name:
            return f
    return None


def update_function_config(function_name: str, payload: dict) -> bool:
    if function_name not in DEFAULT_FUNCTIONS:
        return False
    d = _load()
    funcs = d.get("functions") or {}
    cur = funcs.get(function_name) or {}
    if "display_name" in payload:
        cur["display_name"] = payload["display_name"]
    if "available_models" in payload:
        cur["available_models"] = payload["available_models"]
    if "default_model" in payload:
        cur["default_model"] = payload.get("default_model") or ""
    # 老配置里可能还存着 settings（假控件时代的残留）→ 顺手清掉，避免"以为它还生效"
    cur.pop("settings", None)
    funcs[function_name] = cur
    d["functions"] = funcs
    _save(d)
    return True


# ================= 解析层（AiService 消费入口）=================

def _is_enabled(m) -> bool:
    return bool(m.get("enabled", True))


def _brief(m: dict) -> dict:
    """统一对外结构（AiService 只认这几个字段）"""
    return {
        "id": m.get("id"),
        "name": m.get("name"),
        "provider": m.get("provider"),
        "model_name": m.get("model_name"),
        "api_key": m.get("api_key") or "",
        "base_url": m.get("base_url") or "",
        # 面板里填的生成参数必须真正下发；早期没带上 → UI 填了 temperature 也不生效（假功能）
        "parameters": m.get("parameters") or {},
        "priority": m.get("priority") or 1,
        # 第 76 批：模型是否支持图片输入（对应面板上的"支持图片输入"勾选）。
        # 没有这个标记，视觉审查会挑到纯文本模型 → 图片被当 URL 文字，白忙。
        "supports_vision": bool(m.get("supports_vision", False)),
    }


def _candidates(function_name: str) -> list:
    """按解析优先级返回候选模型（去重、只留启用）：
       1) 显式默认绑定（面板里选的那个）
       2) 「可回落」里勾选的模型，按 priority 升序 → id

    priority 必须真的参与路由，否则面板上的 P1/P2 就是摆设。
    """
    f = get_function_config(function_name) or {}
    out, seen = [], set()

    mid = f.get("default_model") or ""
    m = get_model(mid) if mid else None
    if m and _is_enabled(m):
        out.append(m)
        seen.add(m.get("id"))

    cands = []
    for aid in (f.get("available_models") or []):
        am = get_model(aid)
        if am and _is_enabled(am) and am.get("id") not in seen:
            cands.append(am)
    cands.sort(key=lambda x: (x.get("priority") or 1, x.get("id") or ""))
    out.extend(cands)
    return out


def resolve_model(function_name: str) -> dict or None:
    """解析某功能实际使用的模型；无绑定/全是停用 → None。"""
    c = _candidates(function_name)
    return _brief(c[0]) if c else None


def resolve_candidates(function_name: str) -> list:
    """降级链：主模型失败（欠费/限流/超时）时按顺序试下一个。

    这也是"多 Key"的落地方式——同一个服务商建两条模型记录（各带一条 Key），
    都勾进同一功能的「可回落」，就能自动轮着用，不必给单条记录塞 Key 数组。
    """
    return [_brief(m) for m in _candidates(function_name)]


def resolve_with_source(function_name: str) -> dict:
    """给面板用：当前到底用哪个模型 + 它是怎么被选中的（D7 生效来源常显）"""
    f = get_function_config(function_name) or {}
    c = _candidates(function_name)
    if not c:
        return {"resolved": None, "source": "none", "source_text": "未绑定", "candidate_count": 0}
    m = c[0]
    if (f.get("default_model") or "") == m.get("id"):
        src, txt = "default", "默认绑定"
    else:
        src, txt = "fallback", "候选回落（按优先级）"
    r = _brief(m)
    r.pop("api_key", None)          # 只给面板看，不带 Key
    return {"resolved": r, "source": src, "source_text": txt, "candidate_count": len(c)}


def available_models_for(function_name: str) -> list:
    """返回某功能可选模型的摘要列表（绑定面板下拉用）"""
    models = list_models()
    out = []
    for m in sorted(models, key=lambda x: (x.get("priority") or 1, x.get("id") or "")):
        if _is_enabled(m):
            out.append({
                "id": m.get("id"),
                "name": m.get("name"),
                "provider": m.get("provider"),
                "model_name": m.get("model_name"),
            })
    return out


def normalize_base(provider: str, base_url: str) -> str:
    """给出用于 OpenAI 兼容 /chat/completions 的基址（不含 /v1 则补）"""
    base = (base_url or DEFAULT_BASE_URLS.get(provider, "")).rstrip("/")
    if base and not base.endswith("/v1"):
        base += "/v1"
    return base
