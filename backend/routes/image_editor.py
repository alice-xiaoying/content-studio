from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from PIL import Image as PILImage, ImageDraw, ImageFont
from pathlib import Path
import uuid
from config import UPLOAD_DIR

router = APIRouter(prefix="/api/image-editor", tags=["图片编辑"])


class CropRequest(BaseModel):
    filepath: str
    x: int
    y: int
    width: int
    height: int


class ResizeRequest(BaseModel):
    filepath: str
    width: int
    height: int
    keep_ratio: bool = True


class TextOverlayRequest(BaseModel):
    filepath: str
    text: str
    x: int = 10
    y: int = 10
    font_size: int = 24
    color: str = "#ffffff"


class RotateRequest(BaseModel):
    filepath: str
    degrees: float  # 90, 180, -90 etc.


SAVE_DIR = Path(UPLOAD_DIR)
SAVE_DIR.mkdir(exist_ok=True)


def _open_image(filepath: str) -> PILImage.Image:
    p = Path(filepath)
    if not p.exists():
        raise HTTPException(404, "图片文件不存在")
    return PILImage.open(p)


def _save_result(img: PILImage.Image, original_path: str) -> str:
    """保存编辑后的图片，返回新路径"""
    ext = Path(original_path).suffix or ".png"
    new_name = f"edit_{uuid.uuid4().hex}{ext}"
    new_path = SAVE_DIR / new_name
    img.save(new_path)
    return str(new_path)


@router.post("/crop")
def crop_image(data: CropRequest):
    img = _open_image(data.filepath)
    cropped = img.crop((data.x, data.y, data.x + data.width, data.y + data.height))
    new_path = _save_result(cropped, data.filepath)
    return {"filepath": new_path, "width": cropped.width, "height": cropped.height}


@router.post("/resize")
def resize_image(data: ResizeRequest):
    img = _open_image(data.filepath)
    if data.keep_ratio:
        img.thumbnail((data.width, data.height), PILImage.LANCZOS)
    else:
        img = img.resize((data.width, data.height), PILImage.LANCZOS)
    new_path = _save_result(img, data.filepath)
    return {"filepath": new_path, "width": img.width, "height": img.height}


@router.post("/rotate")
def rotate_image(data: RotateRequest):
    img = _open_image(data.filepath)
    rotated = img.rotate(data.degrees, expand=True, fillcolor=(255, 255, 255))
    new_path = _save_result(rotated, data.filepath)
    return {"filepath": new_path, "width": rotated.width, "height": rotated.height}


@router.post("/add-text")
def add_text(data: TextOverlayRequest):
    img = _open_image(data.filepath).convert("RGBA")
    overlay = PILImage.new("RGBA", img.size, (255, 255, 255, 0))
    draw = ImageDraw.Draw(overlay)

    try:
        font = ImageFont.truetype("msyh.ttc", data.font_size)
    except Exception:
        try:
            font = ImageFont.truetype("simhei.ttf", data.font_size)
        except Exception:
            font = ImageFont.load_default()

    # 解析颜色
    color_str = data.color.lstrip("#")
    r, g, b = int(color_str[0:2], 16), int(color_str[2:4], 16), int(color_str[4:6], 16)

    draw.text((data.x, data.y), data.text, font=font, fill=(r, g, b, 255))
    result = PILImage.alpha_composite(img, overlay).convert("RGB")
    new_path = _save_result(result, data.filepath)
    return {"filepath": new_path}


@router.post("/info")
def image_info(filepath: str):
    """获取图片基本信息"""
    try:
        img = _open_image(filepath)
        return {
            "filepath": filepath,
            "width": img.width,
            "height": img.height,
            "mode": img.mode,
            "format": img.format,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"无法读取图片: {str(e)}")
