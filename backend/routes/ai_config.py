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
from routes.settings import _mask

router = APIRouter(prefix="/api/ai-config", tags=["AI配置"])
ai_call_router = APIRouter(prefix="/api/ai", tags=["AI调用"])


class ModelPayload(BaseModel):
    id: str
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
    settings: Optional[Dict[str, Any]] = None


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


@router.post("/models")
async def create_model(p: ModelPayload):
    if reg.get_model(p.id):
        raise HTTPException(400, "模型 ID 已存在")
    reg.upsert_model(p.dict(exclude_none=True))
    return {"ok": True}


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
                text = await AiService.generate_image_siliconflow(prompt=req.prompt, size="1024x1024")
                ok = text.startswith("http")
                return {"ok": ok, "text": text[:200], "response": text[:200]}
            text = await AiService.chat_deepseek(
                system_prompt="你是连通性测试助手，只回复 OK",
                user_message=req.prompt, temperature=req.temperature, function_name=req.function_name,
            )
            ok = not text.startswith("[")
            return {"ok": ok, "text": text[:200], "response": text[:200]}
        provider, key, base, model = m["provider"], m["api_key"], m["base_url"], m["model_name"]

    if not key:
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
                api_key=key, base_url=base, size="1024x1024",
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
