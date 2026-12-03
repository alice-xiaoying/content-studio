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
                        "description": "可用，模型在 设置 →「AI 模型」管理"})
    else:
        hint = ('在 设置 →「AI 模型」添加硅基流动生图模型并绑定到「云端生图」' if sf_enabled
                else '云端生图开关已关闭（设置 →「生图后端」可开）')
        methods.append({"id": "cloud", "name": "云端生图（硅基流动）", "available": False,
                        "description": hint})

    # 一键抠图（SAM2）：D9 —— 入口必须能看见"能不能用"，别等点了才报错
    sam_ok, sam_desc, sam_detail = _sam_status()
    methods.append({"id": "sam", "name": "一键抠图（SAM2）", "available": sam_ok,
                    "description": sam_desc, "detail": sam_detail})

    default = next((m['id'] for m in methods if m['available']), 'comfyui')
    return {"methods": methods, "default": default}


def _sam_status():
    """返回 (可用, 一句话说明, 排查细节)。

    三个条件缺一不可：装了 sam2 包 / 有 torch / 有权重文件。
    分开检测是为了告诉用户"到底缺哪一步"——只说"不可用"等于没说。
    """
    import importlib.util
    from pathlib import Path

    has_torch = importlib.util.find_spec("torch") is not None
    has_sam2 = importlib.util.find_spec("sam2") is not None
    ckpt = Path(__file__).resolve().parent.parent / "models" / "sam" / "sam2_hiera_base_plus.pt"
    has_ckpt = ckpt.exists()

    detail = {
        "torch": has_torch,
        "sam2": has_sam2,
        "checkpoint": has_ckpt,
        "checkpoint_path": str(ckpt),
        "size_mb": round(ckpt.stat().st_size / 1048576, 1) if has_ckpt else 0,
    }
    if not has_torch:
        return False, "缺 PyTorch：一键抠图依赖本地推理环境", detail
    if not has_sam2:
        return False, "缺 sam2 包：pip install sam2 后重启后端", detail
    if not has_ckpt:
        return False, "缺权重文件：需下载 sam2_hiera_base_plus.pt 放到 models/sam/", detail
    return True, f"可用（权重 {detail['size_mb']} MB）", detail
