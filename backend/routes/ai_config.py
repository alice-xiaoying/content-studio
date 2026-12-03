# -*- coding: utf-8 -*-
"""云端 AI 总调度 REST（v2）
- /api/ai-config/*  模型注册表 + 功能绑定 CRUD（与前端面板一一对应）
- /api/ai/call      真实连通性测试（替代 DSH 时期不存在的假端点）
数据统一存 settings.json（见 services/model_registry.py），后端业务真正消费。
"""
import time
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, Any

from services import model_registry as reg
from routes.settings import _mask, mask_matches

router = APIRouter(prefix="/api/ai-config", tags=["AI配置"])
ai_call_router = APIRouter(prefix="/api/ai", tags=["AI调用"])


class ModelPayload(BaseModel):
    # id 可省略：面板"新建"时由后端生成（slug + 4 位随机），避免前端拼 id
    id: Optional[str] = None
    name: str
    provider: str
    model_name: str
    api_key: str = ""
    base_url: Optional[str] = None
    enabled: bool = True
    priority: int = 1
    parameters: Dict[str, Any] = {}
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class FunctionPayload(BaseModel):
    function_name: str
    display_name: Optional[str] = None
    available_models: Optional[list] = None
    default_model: Optional[str] = None


class ProbeRequest(BaseModel):
    provider: str
    base_url: Optional[str] = None
    api_key: str = ""
    model_name: str = ""
    prompt: str = "只回复两个字：连通"


class CallRequest(BaseModel):
    function_name: str = "ai_writing"
    prompt: str = "你好"
    model_id: Optional[str] = None
    temperature: float = 0.3


# ================= 模型注册表 =================

@router.get("/providers")
async def get_providers():
    return reg.PROVIDERS


@router.get("/models")
async def list_models():
    out = []
    for m in reg.list_models():
        mm = dict(m)
        if mm.get("api_key"):
            mm["api_key"] = _mask(mm["api_key"])
        out.append(mm)
    return out


@router.get("/models/{model_id}")
async def get_model(model_id: str):
    m = reg.get_model(model_id)
    if not m:
        raise HTTPException(404, "模型不存在")
    mm = dict(m)
    if mm.get("api_key"):
        mm["api_key"] = _mask(mm["api_key"])
    return mm


@router.put("/models/{model_id}")
async def update_model(model_id: str, p: ModelPayload):
    if not reg.get_model(model_id):
        raise HTTPException(404, "模型不存在")
    reg.upsert_model(p.dict(exclude_none=True))
    return {"ok": True}


@router.delete("/models/{model_id}")
async def delete_model(model_id: str):
    if not reg.delete_model(model_id):
        raise HTTPException(404, "模型不存在")
    # 删除时顺手解绑：否则功能表里的 default_model 还指着已删模型，
    # UI 会一直显示"绑定的模型已删除"，路由也只能靠回落兜底
    # ⚠️ 2026-11-28 F7：**两个地方都要清**。原来只清 default_model，漏了
    # `available_models`（回落链）—— 里面留着的孤儿 id 正是第 47 批
    # "AI 写文章节点必失败"的根因（回落链指向已删模型，主模型一失败就无路可退，
    # 只剩 TransportError，还不可重试）。删模型时必须把回落链里的同一个 id 摘掉。
    for f in reg.list_functions():
        patch = {}
        if f.get("default_model") == model_id:
            patch["default_model"] = ""
        avail = f.get("available_models") or []
        if model_id in avail:
            patch["available_models"] = [x for x in avail if x != model_id]
        if patch:
            reg.update_function_config(f["function_name"], patch)
    return {"ok": True}


# ================= 功能绑定 =================

@router.get("/functions")
async def list_functions():
    return reg.list_functions()


@router.get("/functions/{function_name}")
async def get_function(function_name: str):
    f = reg.get_function_config(function_name)
    if not f:
        raise HTTPException(404, "功能不存在")
    return f


@router.put("/functions/{function_name}")
async def update_function(function_name: str, p: FunctionPayload):
    if not reg.update_function_config(function_name, p.dict(exclude_none=True)):
        raise HTTPException(404, "功能不存在")
    return {"ok": True}


@router.get("/functions/{function_name}/available-models")
async def available_models(function_name: str):
    return reg.available_models_for(function_name)


# ================= 真实连通性测试 =================

@ai_call_router.post("/call")
async def test_call(req: CallRequest):
    """按功能绑定（或指定 model_id）真实发起一次最小调用，验证 Key/模型可用。
    文字功能：chat 一问一答；图片功能：走图片提供商短提示生图（或校验凭据）。
    """
    from services.ai_service import AiService

    if req.model_id:
        m = reg.get_model(req.model_id)
        if not m:
            raise HTTPException(404, "模型不存在")
        provider, key, base, model = m.get("provider"), m.get("api_key"), m.get("base_url"), m.get("model_name")
    else:
        m = reg.resolve_model(req.function_name)
        if not m:
            # 无绑定：用旧默认链路测试
            if req.function_name == "image_generation":
                text = await AiService.generate_image_siliconflow(prompt=req.prompt)
                ok = text.startswith("http")
                return {"ok": ok, "text": text[:200], "response": text[:200]}
            text = await AiService.chat_deepseek(
                system_prompt="你是连通性测试助手，只回复 OK",
                user_message=req.prompt, temperature=req.temperature, function_name=req.function_name,
            )
            ok = not text.startswith("[")
            return {"ok": ok, "text": text[:200], "response": text[:200]}
        provider, key, base, model = m["provider"], m["api_key"], m["base_url"], m["model_name"]

    if not key and not reg.key_optional(provider or ""):
        return {"ok": False, "text": "[未配置 API Key] 请在模型编辑中填写", "response": ""}

    if provider == "comfyui":
        from services.comfyui_client import ComfyUIClient
        if await ComfyUIClient.is_available():
            return {"ok": True, "text": "本地 ComfyUI 运行中，模型: " + (model or "自动"), "response": "ok"}
        return {"ok": False, "text": "[本地 ComfyUI 未运行] 请先启动 ComfyUI 插件", "response": ""}

    # 图片类功能：绑定模型是生图模型，测试走真实生图（短提示），不能拿 chat 接口测
    if req.function_name in ("image_generation", "image_editing"):
        import time as _time
        _t0 = _time.time()
        try:
            url = await AiService.generate_image_siliconflow(
                prompt="测试生成：一只红色气球（连通性测试）", model=model,
                api_key=key, base_url=base,
            )
            ms = int((_time.time() - _t0) * 1000)
            ok = url.startswith("http")
            return {"ok": ok,
                    "text": f"[生图连通正常] {provider} / {model} 耗时 {ms}ms 已出图" if ok
                    else f"[生图失败 {ms}ms] {url[:300]}",
                    "response": "", "ms": ms}
        except Exception as e:
            return {"ok": False, "text": f"[测试失败] {type(e).__name__}: {str(e)[:180]}", "response": "", "ms": -1}

    import time as _time
    _t0 = _time.time()
    try:
        text = await AiService.chat_with_provider(
            provider=provider, api_key=key, base_url=base, model_name=model,
            system_prompt="你是连通性测试助手，请用不超过20个字确认已连通并说明你是什么模型",
            user_message=req.prompt, temperature=req.temperature,
        )
        ms = int((_time.time() - _t0) * 1000)
        ok = not text.startswith("[")
        head = (text or "").strip()[:200]
        label = f"[连通正常] {provider} / {model} 耗时 {ms}ms —— {head}" if ok else f"[调用失败 {ms}ms] {head}"
        return {"ok": ok, "text": label[:500], "response": label[:500], "ms": ms}
    except Exception as e:
        return {"ok": False, "text": f"[测试失败] {type(e).__name__}: {str(e)[:180]}", "response": "", "ms": -1}


# ================= 面板专用：一次性拉全量状态 =================

@router.get("/state")
async def state():
    """面板首屏只打这一个接口：供应商预设 + 已存模型（脱敏）+ 功能绑定 + 真实生效情况"""
    models = []
    for m in reg.list_models():
        mm = dict(m)
        if mm.get("api_key"):
            mm["api_key"] = _mask(mm["api_key"])
            mm["has_key"] = True
        else:
            mm["has_key"] = False
        models.append(mm)

    # D7：每个功能「当前真正生效的是哪个模型 / 怎么选出来的」由后端算，
    # 不要在面板里用 default_model + available_models 自己推一遍——
    # 那套推法跟真正路由（resolve_model）容易分叉，面板就会"说一套做一套"。
    funcs = reg.list_functions()
    for f in funcs:
        f.update(reg.resolve_with_source(f["function_name"]))
        # 该功能绑定的模型 id 列表（面板画"谁在生效"用）
        f["bound_ids"] = [x for x in (f.get("available_models") or [])] + (
            [f["default_model"]] if f.get("default_model") else [])

    return {
        "providers": reg.PROVIDERS,
        "defaults": reg.DEFAULT_BASE_URLS,
        "models": models,
        "functions": funcs,
        "usage": _usage_summary(),
    }


def _usage_summary():
    """用量概况；模块缺失/文件损坏时返回空结构，不让面板整体挂掉"""
    try:
        from services import ai_usage
        return ai_usage.summary()
    except Exception:
        return {"total": 0, "today": {}, "by_model": {}, "last_error": None}


@router.get("/usage")
async def usage():
    """D13：调用量 / 失败数 / 最近一次错误类型（面板显示，不涉密）"""
    return _usage_summary()


def _slug(text: str) -> str:
    import re as _re
    s = _re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s or "model"


@router.post("/models")
async def create_model(p: ModelPayload):
    data = p.dict(exclude_none=True)
    if not data.get("id"):
        # slug + 4 位随机，保证唯一且可读
        import uuid as _uuid
        base = _slug(f"{p.provider}-{p.model_name or p.name}")[:36]
        data["id"] = f"{base}-{_uuid.uuid4().hex[:4]}"
    if reg.get_model(data["id"]):
        raise HTTPException(400, "模型 ID 已存在")
    data.setdefault("enabled", True)
    data.setdefault("priority", 1)
    data.setdefault("parameters", {})
    reg.upsert_model(data)
    return {"ok": True, "id": data["id"]}


class ModelPatch(BaseModel):
    name: Optional[str] = None
    provider: Optional[str] = None
    model_name: Optional[str] = None
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    enabled: Optional[bool] = None
    priority: Optional[int] = None
    parameters: Optional[Dict[str, Any]] = None


@router.patch("/models/{model_id}")
async def patch_model(model_id: str, p: ModelPatch):
    """部分更新：开关、优先级、单个字段都能改，不用回传整份配置"""
    cur = reg.get_model(model_id)
    if not cur:
        raise HTTPException(404, "模型不存在")
    patch = {k: v for k, v in p.dict(exclude_none=True).items()}
    if "api_key" in patch and mask_matches(patch["api_key"], cur.get("api_key") or ""):
        patch.pop("api_key")           # 前端回传的是掩码，不覆盖真 Key
    # 只留真正变了的字段：失焦即存会对同一模型反复 PATCH，全等时别重写 settings.json
    patch = {k: v for k, v in patch.items() if cur.get(k) != v}
    if not patch:
        return {"ok": True, "unchanged": True}
    merged = dict(cur)
    merged.update(patch)
    reg.upsert_model(merged)
    return {"ok": True}


# ================= 真实探测：验证 / 拉模型列表 =================

@router.post("/models/{model_id}/verify")
async def verify_model(model_id: str, p: Optional[ProbeRequest] = None):
    """用**已保存**的配置做一次真实最小调用；只是试一下不落库"""
    from services import ai_probe

    m = reg.get_model(model_id)
    if not m:
        raise HTTPException(404, "模型不存在")
    key = m.get("api_key") or ""
    if p and p.api_key and not mask_matches(p.api_key, key):
        key = p.api_key

    # 生图模型不能拿聊天接口测：FLUX 这类模型在 /chat/completions 上不存在 → 必 404
    prov = m.get("provider")
    mname = (m.get("model_name") or "").lower()
    if prov == "comfyui":
        from services.comfyui_client import ComfyUIClient
        up = await ComfyUIClient.is_available()
        return {"ok": up, "model_id": model_id,
                "message": "本地 ComfyUI 运行中" if up else "本地 ComfyUI 未运行（请先在面板启动）"}
    image_like = any(t in mname for t in ("flux", "kolors", "sdxl", "stable-diffusion",
                                          "image", "dall-e", "wan2", "hunyuan"))
    if prov == "siliconflow" and image_like:
        # 只验证凭据，不实际出图（生图要额度，配置面板不该默默扣钱）
        r = ai_probe.list_models(prov, m.get("base_url"), key)
        r["model_id"] = model_id
        if r.get("ok"):
            r["message"] = "凭据有效（生图模型未实际生成，避免扣额度）"
        return r

    r = ai_probe.verify(prov, m.get("base_url"), key,
                        m.get("model_name"), (p.prompt if p else "只回复两个字：连通"))
    r["model_id"] = model_id
    return r


@router.post("/probe")
async def probe(p: ProbeRequest):
    """面板里的"拉取模型列表 / 试连"——用**未保存**的输入直接测"""
    from services import ai_probe

    if p.model_name:
        r = ai_probe.verify(p.provider, p.base_url, p.api_key, p.model_name, p.prompt)
    else:
        r = ai_probe.list_models(p.provider, p.base_url, p.api_key)
    return r


@router.get("/models/{model_id}/remote")
async def remote_models(model_id: str):
    """按已保存配置拉该供应商的模型列表"""
    from services import ai_probe

    m = reg.get_model(model_id)
    if not m:
        raise HTTPException(404, "模型不存在")
    return ai_probe.list_models(m.get("provider"), m.get("base_url"), m.get("api_key") or "")


class FunctionPatch(BaseModel):
    display_name: Optional[str] = None
    available_models: Optional[list] = None
    default_model: Optional[str] = None


@router.patch("/functions/{function_name}")
async def patch_function(function_name: str, p: FunctionPatch):
    if not reg.update_function_config(function_name, p.dict(exclude_none=True)):
        raise HTTPException(404, "功能不存在")
    return {"ok": True}
