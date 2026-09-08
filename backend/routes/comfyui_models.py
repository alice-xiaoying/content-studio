"""ComfyUI 模型管理 API — 动态发现可用模型"""
from fastapi import APIRouter
from pydantic import BaseModel
from services.comfyui_client import ComfyUIClient
from routes.settings import _load, _save
from config import COMFYUI_DIR

router = APIRouter(prefix="/api/comfyui", tags=["ComfyUI 模型管理"])


@router.get("/models")
async def list_all_models():
    """获取所有可用模型（checkpoint + upscale + 本地扫描 fallback）"""
    result = {
        "checkpoints": await ComfyUIClient.list_checkpoints(),
        "upscale": await ComfyUIClient.list_upscale_models(),
    }
    # 如果 API 查询返回空，补充本地扫描结果
    if not result["checkpoints"]:
        result["checkpoints"] = await ComfyUIClient._scan_local_checkpoints()
    return result


@router.get("/models/checkpoints")
async def list_checkpoints():
    """仅 checkpoint 模型（动态发现；ComfyUI 未运行则扫描本地目录）"""
    models = await ComfyUIClient.list_checkpoints()
    if not models:
        models = await ComfyUIClient._scan_local_checkpoints()
    return {"models": models, "count": len(models)}


@router.get("/models/upscale")
async def list_upscale_models():
    """仅放大模型"""
    models = await ComfyUIClient.list_upscale_models()
    return {"models": models, "count": len(models)}


@router.get("/status")
async def comfyui_status():
    """ComfyUI 服务状态"""
    available = await ComfyUIClient.is_available()
    return {
        "available": available,
        "status": "运行中" if available else "未运行",
        "url": "http://127.0.0.1:8188",
        "comfyui_dir": str(COMFYUI_DIR) if COMFYUI_DIR else "",
    }


class ComfyUISettingsRequest(BaseModel):
    default_checkpoint: str = ""


@router.get("/settings")
async def get_comfyui_settings():
    d = _load()
    return {"default_checkpoint": d.get("comfyui_default_checkpoint") or ""}


@router.post("/settings")
async def save_comfyui_settings(data: ComfyUISettingsRequest):
    """保存默认 checkpoint（后端真正消费：生图未指定模型时优先用它）"""
    d = _load()
    d["comfyui_default_checkpoint"] = (data.default_checkpoint or "").strip()
    _save(d)
    return {"ok": True}
