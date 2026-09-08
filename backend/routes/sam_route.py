"""
SAM2 交互式分割 API
- 实时交互：缓存图片编码，每次只跑 decoder（~50ms）
"""
import io
import base64
import logging
import hashlib

import numpy as np
from PIL import Image
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import httpx

from services.sam_service import (
    get_model,
    segment_and_overlay,
    clear_embed_cache,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/sam", tags=["SAM 分割"])


class InteractiveSegmentRequest(BaseModel):
    """实时交互分割请求"""
    image_url: str
    points: list[list[float]] = []   # [[x1,y1], [x2,y2], ...]
    labels: list[int] = []           # [1, 0, ...]  1=前景(绿), 0=背景(红)
    box: list[float] | None = None   # [x1, y1, x2, y2] 可选
    multimask: bool = True


# 图片下载缓存
_image_cache: dict[str, np.ndarray] = {}
_image_cache_lock = logging.getLogger(__name__ + ".cache")


async def _get_image(image_url: str) -> np.ndarray:
    """下载/缓存图片"""
    if image_url in _image_cache:
        return _image_cache[image_url]

    if image_url.startswith("/"):
        full_url = f"http://127.0.0.1:8000{image_url}"
    else:
        full_url = image_url

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(full_url)
            resp.raise_for_status()
    except Exception as e:
        raise HTTPException(400, f"图片下载失败: {e}")

    img = Image.open(io.BytesIO(resp.content))
    if img.mode != "RGB":
        img = img.convert("RGB")
    arr = np.array(img)

    # 缓存
    _image_cache[image_url] = arr
    return arr


@router.post("/interactive")
async def api_interactive_segment(data: InteractiveSegmentRequest):
    """
    实时交互分割（核心接口）
    
    第一次调用：上传图片 → 编码图片（~2s）→ 分割 → 返回结果
    后续调用：只跑 decoder（~50ms）→ 返回结果
    
    前端每次点击/拖框后调用此接口即可。
    """
    get_model()  # 确保模型已加载

    image = await _get_image(data.image_url)

    box = None
    if data.box:
        box = [data.box[0], data.box[1], data.box[2], data.box[3]]

    result = segment_and_overlay(
        image=image,
        image_url=data.image_url,
        points=data.points,
        labels=data.labels,
        box=box,
        multimask=data.multimask,
    )

    return {
        "success": True,
        **result,
    }


@router.post("/clear-cache")
async def api_clear_cache():
    """清除所有缓存（图片、图片编码）"""
    _image_cache.clear()
    clear_embed_cache()
    return {"success": True, "message": "缓存已清除"}


@router.post("/warmup")
async def api_warmup():
    """预热 SAM 模型（预加载到 GPU）"""
    get_model()
    return {"success": True, "message": "模型已预热"}
