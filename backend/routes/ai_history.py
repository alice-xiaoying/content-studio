from timeutil import iso_utc
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from models import AiGenerationHistory
from pydantic import BaseModel
from datetime import datetime, timezone
from pathlib import Path
import logging
import uuid
from config import UPLOAD_DIR
from services.safe_url import safe_get

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ai-history", tags=["AI 生成历史"])


class HistoryCreate(BaseModel):
    prompt: str
    image_url: str = ""
    model: str = ""
    size: str = ""
    tool_type: str = ""


@router.get("")
def list_history(db: Session = Depends(get_db)):
    records = db.query(AiGenerationHistory).order_by(AiGenerationHistory.created_at.desc()).limit(100).all()
    return [
        {
            "id": r.id,
            "prompt": r.prompt,
            "image_url": f"/uploads/{Path(r.local_path).name}" if r.local_path else r.image_url,
            "local_path": r.local_path,
            "model": r.model,
            "size": r.size,
            "tool_type": r.tool_type or "",
            "created_at": iso_utc(r.created_at),
        }
        for r in records
    ]


@router.post("")
async def save_history(data: HistoryCreate, db: Session = Depends(get_db)):
    """保存 AI 生成历史（并自动下载图片到本地）

    ⚠️ 安全（第29批会审补）：`image_url` 是**客户端可传的任意地址**，原来 httpx 直连 +
    follow_redirects=True → 又一条 SSRF 入口（能把内网返回的内容落到 uploads/ 再读出来）。
    现在统一走 safe_get（预检 + 每跳复检 + 体积上限）；失败就退回"只存远程 URL"的旧行为。
    """
    local_path = None

    # 尝试下载到本地
    try:
        resp = await safe_get(data.image_url)
        if resp.status_code == 200:
            ext = "png"
            filename = f"ai_{uuid.uuid4().hex}.{ext}"
            save_dir = Path(UPLOAD_DIR)
            save_dir.mkdir(exist_ok=True)
            filepath = save_dir / filename
            filepath.write_bytes(resp.content)
            local_path = str(filepath)
    except Exception as e:
        logger.warning("ai-history 图片本地化跳过（%s）：%s", data.image_url[:80], e)  # 下载失败就用远程 URL

    record = AiGenerationHistory(
        prompt=data.prompt,
        image_url=data.image_url,
        local_path=local_path,
        model=data.model,
        size=data.size,
        tool_type=data.tool_type,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "id": record.id,
        "prompt": record.prompt,
        "image_url": data.image_url if not local_path else f"/uploads/{Path(local_path).name}",
        "created_at": iso_utc(record.created_at),
    }


@router.delete("/{history_id}")
def delete_history(history_id: int, db: Session = Depends(get_db)):
    record = db.query(AiGenerationHistory).filter(AiGenerationHistory.id == history_id).first()
    if not record:
        raise HTTPException(404, "记录不存在")
    # 如果本地有文件也删掉
    if record.local_path:
        try:
            Path(record.local_path).unlink()
        except Exception:
            pass
    db.delete(record)
    db.commit()
    return {"message": "删除成功"}
