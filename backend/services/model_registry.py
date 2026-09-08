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
DEFAULT_FUNCTIONS = {
    "ai_writing": {"display_name": "AI写作", "settings": {}},
    "image_generation": {"display_name": "云端生图", "settings": {}},
    "image_editing": {"display_name": "AI修图", "settings": {}},
    "agent_assistant": {"display_name": "Agent助手", "settings": {}},
    "ai_analysis": {"display_name": "AI分析", "settings": {}},
    "ai_workflow": {"display_name": "AI工作流", "settings": {}},
}

# 支持的提供商（含本地 ComfyUI 伪提供商）
PROVIDERS = [
    {"id": "deepseek", "name": "DeepSeek", "description": "深度求索官方 API", "chat": True, "image": False},
    {"id": "siliconflow", "name": "硅基流动", "description": "DeepSeek 文本 + Qwen 系列生图/修图", "chat": True, "image": True},
    {"id": "openai", "name": "OpenAI", "description": "GPT 系列模型", "chat": True, "image": False},
    {"id": "anthropic", "name": "Anthropic", "description": "Claude 系列模型", "chat": True, "image": False},
    {"id": "cowagent", "name": "CowAgent", "description": "本地 Agent 助手", "chat": True, "image": False},
    {"id": "comfyui", "name": "本地 ComfyUI", "description": "本地生图（checkpoint 需自行下载）", "chat": False, "image": True},
]

DEFAULT_BASE_URLS = {
    "deepseek": "https://api.deepseek.com",
    "siliconflow": "https://api.siliconflow.cn",
    "openai": "https://api.openai.com",
    "anthropic": "https://api.anthropic.com",
    "cowagent": "http://localhost:9899",
}

# OpenAI 兼容聊天端点需要拼 /v1/chat/completions 的提供商
_CHAT_COMPAT = {"deepseek", "siliconflow", "openai"}
# 特殊协议
_ANTHROPIC = "anthropic"
_COWAGENT = "cowagent"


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
            "settings": f.get("settings") or {},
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
    if "settings" in payload:
        cur["settings"] = payload["settings"]
    funcs[function_name] = cur
    d["functions"] = funcs
    _save(d)
    return True


# ================= 解析层（AiService 消费入口）=================

def _is_enabled(m) -> bool:
    return bool(m.get("enabled", True))


def resolve_model(function_name: str) -> dict or None:
    """解析某功能绑定的模型配置；无绑定或模型无效返回 None。
    返回统一结构: {provider, model_name, api_key, base_url, id, name}
    """
    f = get_function_config(function_name)
    mid = (f or {}).get("default_model") or ""
    m = get_model(mid) if mid else None
    if not m or not _is_enabled(m):
        # 未显式设默认：自动取「可用模型」里的第一个已启用模型（面板只勾了可用也能立刻生效）
        avail = (f or {}).get("available_models") or []
        for aid in avail:
            am = get_model(aid)
            if am and _is_enabled(am):
                m = am
                break
    if not m or not _is_enabled(m):
        return None
    return {
        "id": m.get("id"),
        "name": m.get("name"),
        "provider": m.get("provider"),
        "model_name": m.get("model_name"),
        "api_key": m.get("api_key") or "",
        "base_url": m.get("base_url") or "",
    }


def available_models_for(function_name: str) -> list:
    """返回某功能可选模型的摘要列表（绑定面板下拉用）"""
    models = list_models()
    out = []
    for m in models:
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
