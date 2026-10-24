from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from models import Image, Tag
from services.image_service import ImageService
from services.ai_service import AiService
from pydantic import BaseModel

from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, Body
from sqlalchemy.orm import Session
from database import get_db
from models import Image, Tag
from services.image_service import ImageService
from services.ai_service import AiService
from pydantic import BaseModel
import httpx

from services.safe_url import safe_get, UnsafeURLError

router = APIRouter(prefix="/api/images", tags=["图片"])


class FetchUrlRequest(BaseModel):
    url: str


@router.post("/fetch-url")
async def fetch_url_image(req: FetchUrlRequest, db: Session = Depends(get_db)):
    """下载外链图片到本地（解决粘贴 HTML 时防盗链外链不显示）

    ⚠️ 安全（第29批会审补）：这条是 **和 /api/contentcraft/proxy-image 同级的 SSRF 入口**，
    而且更危险——它把内容**回读**给用户。原来只查 http(s) 前缀 + `follow_redirects=True`
    直连，恶意文章里的 `<img src="http://127.0.0.1:8188/view?...">` 会被抓成本地图片；
    非图片时返回 `非图片响应: <content-type>` 又是个服务指纹 oracle。
    现在统一走 `safe_get()`（预检 + 每跳复检 + 禁 https→http 降级）。
    """
    url = (req.url or "").strip()
    if not url.startswith("http://") and not url.startswith("https://"):
        raise HTTPException(400, "仅支持 http(s) 外链")
    try:
        resp = await safe_get(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
            "Referer": "https://mp.weixin.qq.com/",
        })
        resp.raise_for_status()
        content = resp.content
        ct = resp.headers.get("content-type", "")
        if not ct.startswith("image/"):
            raise HTTPException(400, f"非图片响应: {ct}")
        # 从 URL 或 content-type 推断扩展名
        ext_map = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif", "image/webp": ".webp"}
        ext = ext_map.get(ct, ".jpg")
        name = url.split("/")[-1].split("?")[0][:40] or "remote"
        if not name.lower().endswith((".jpg", ".png", ".gif", ".webp")):
            name += ext
        info = ImageService.save_upload(content, name)
        img = Image(filename=info["filename"], original_name=info["original_name"],
                    filepath=info["filepath"], width=info["width"], height=info["height"],
                    file_size=info["file_size"], mime_type=info["mime_type"], source="remote")
        db.add(img)
        db.commit()
        db.refresh(img)
        return {"id": img.id, "url": f"/uploads/{info['filename']}", "width": info["width"], "height": info["height"]}
    except HTTPException:
        raise
    except UnsafeURLError as e:
        raise HTTPException(400, f"该图片地址不允许抓取：{e}")
    except Exception as e:
        raise HTTPException(502, f"下载外链图片失败: {e}")


class ImageFilterRequest(BaseModel):
    criteria: str
    image_ids: list[int] | None = None


@router.get("")
def list_images(
    tag: str = "",
    source: str = "",
    search: str = "",
    db: Session = Depends(get_db),
):
    query = db.query(Image).order_by(Image.created_at.desc())
    if tag:
        query = query.filter(Image.tags.any(Tag.name == tag))
    if source:
        query = query.filter(Image.source == source)
    if search:
        query = query.filter(Image.ai_description.contains(search) | Image.original_name.contains(search))

    images = query.all()
    return [
        {
            "id": img.id,
            "filename": img.filename,
            "original_name": img.original_name,
            "filepath": img.filepath,
            "thumbnail_path": img.thumbnail_path,
            "width": img.width,
            "height": img.height,
            "file_size": img.file_size,
            "mime_type": img.mime_type,
            "source": img.source,
            "description": img.ai_description,
            "tags": [t.name for t in img.tags],
            "created_at": img.created_at.isoformat(),
        }
        for img in images
    ]


@router.get("/{image_id}")
def get_image(image_id: int, db: Session = Depends(get_db)):
    """获取单张图片信息"""
    img = db.query(Image).filter(Image.id == image_id).first()
    if not img:
        raise HTTPException(404, "图片不存在")
    return {
        "id": img.id,
        "filename": img.filename,
        "original_name": img.original_name,
        "filepath": img.filepath,
        "width": img.width,
        "height": img.height,
        "file_size": img.file_size,
        "mime_type": img.mime_type,
        "source": img.source,
        "description": img.ai_description,
        "tags": [t.name for t in img.tags],
        "created_at": img.created_at.isoformat(),
    }


@router.post("/upload")
async def upload_image(
    file: UploadFile = File(...),
    tags: str = Form(""),
    db: Session = Depends(get_db),
):
    """上传图片"""
    try:
        content = await file.read()
        info = ImageService.save_upload(content, file.filename)
    except ValueError as e:
        raise HTTPException(400, str(e))

    img = Image(
        filename=info["filename"],
        original_name=info["original_name"],
        filepath=info["filepath"],
        width=info["width"],
        height=info["height"],
        file_size=info["file_size"],
        mime_type=info["mime_type"],
        source="upload",
    )

    if tags:
        for tag_name in tags.split(","):
            tag_name = tag_name.strip()
            if tag_name:
                tag = db.query(Tag).filter(Tag.name == tag_name).first()
                if not tag:
                    tag = Tag(name=tag_name)
                    db.add(tag)
                img.tags.append(tag)

    db.add(img)
    db.commit()
    db.refresh(img)
    return {"id": img.id, "url": f"/uploads/{info['filename']}", "width": info["width"], "height": info["height"], "message": "上传成功"}


@router.post("/ai-analyze/{image_id}")
async def ai_analyze(image_id: int, db: Session = Depends(get_db)):
    """AI 分析图片内容并自动打标签"""
    img = db.query(Image).filter(Image.id == image_id).first()
    if not img:
        raise HTTPException(404, "图片不存在")

    description = await AiService.analyze_image(img.filepath)
    img.ai_description = description

    # 提取标签
    import re
    tag_matches = re.findall(r"[#＃](\w+)", description)
    for tag_name in tag_matches[:5]:
        tag = db.query(Tag).filter(Tag.name == tag_name).first()
        if not tag:
            tag = Tag(name=tag_name, category="ai")
            db.add(tag)
        if tag not in img.tags:
            img.tags.append(tag)

    db.commit()
    return {"description": description, "message": "分析完成"}


@router.delete("/{image_id}")
def delete_image(image_id: int, db: Session = Depends(get_db)):
    img = db.query(Image).filter(Image.id == image_id).first()
    if not img:
        raise HTTPException(404, "图片不存在")
    ImageService.delete_file(img.filepath)
    db.delete(img)
    db.commit()
    return {"message": "删除成功"}


@router.post("/ai-filter")
async def ai_filter(data: ImageFilterRequest, db: Session = Depends(get_db)):
    """AI 根据条件筛选图片"""
    query = db.query(Image)
    if data.image_ids:
        query = query.filter(Image.id.in_(data.image_ids))
    images = query.all()

    img_list = [
        {
            "id": img.id,
            "filename": img.original_name,
            "description": img.ai_description,
            "tags": [t.name for t in img.tags],
        }
        for img in images
    ]

    if not img_list:
        return {"images": []}

    selected = await AiService.filter_images(img_list, data.criteria)
    return {"images": selected}
