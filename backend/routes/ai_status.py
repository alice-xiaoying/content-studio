# -*- coding: utf-8 -*-
"""AI 工具状态：生图方式可用性（v2：云端可用性 = 开关 && (顶层 Key || 已配硅基模型)）"""
import httpx
from fastapi import APIRouter
from config import COMFYUI_DIR

router = APIRouter(prefix="/api/ai", tags=["AI 工具"])


@router.get("/status")
async def ai_status():
    from routes.settings import _load as _settings_load
    from services.model_registry import list_models

    methods = []

    # ComfyUI
    comfy_installed = bool(COMFYUI_DIR and (COMFYUI_DIR / "main.py").exists())
    comfy_ok = False
    if comfy_installed:
        try:
            r = httpx.get("http://127.0.0.1:8188/system_stats", timeout=2)  # ssrf-ok: 固定本机 ComfyUI，无外部输入
            comfy_ok = r.status_code == 200
        except Exception:
            comfy_ok = False
    if comfy_ok:
        methods.append({"id": "comfyui", "name": "本地 ComfyUI", "available": True,
                        "description": "运行中，免费快速"})
    else:
        methods.append({"id": "comfyui", "name": "本地 ComfyUI", "available": False,
                        "description": "已安装但未启动" if comfy_installed else "未安装 ComfyUI 插件"})

    # 云端（硅基流动等）：开关 && (顶层 Key || 已配置可用的硅基流动模型)
    d = _settings_load()
    sf_enabled = d.get('siliconflow_enabled', True)
    if isinstance(sf_enabled, str):
        sf_enabled = sf_enabled.lower() in ('true', '1', 'yes')
    top_key = bool(d.get('siliconflow_key'))
    has_sf_model = any(
        (m.get('provider') == 'siliconflow' and m.get('enabled', True) and m.get('api_key'))
        for m in list_models()
    )
    cloud_ok = bool(sf_enabled) and (top_key or has_sf_model)
    if cloud_ok:
        methods.append({"id": "cloud", "name": "云端生图（硅基流动）", "available": True,
                        "description": "可用，模型在 设置→云端AI模型 管理"})
    else:
        hint = '在 设置→云端AI模型 添加硅基流动生图模型并绑定到「云端生图」' if sf_enabled else '云端生图开关已关闭（设置页可开）'
        methods.append({"id": "cloud", "name": "云端生图（硅基流动）", "available": False,
                        "description": hint})

    default = next((m['id'] for m in methods if m['available']), 'comfyui')
    return {"methods": methods, "default": default}
