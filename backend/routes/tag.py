from fastapi import APIRouter, Depends, Body
from sqlalchemy.orm import Session
from database import get_db
from models import Tag, Image, Article
from pydantic import BaseModel

router = APIRouter(prefix="/api/tags", tags=["标签"])


@router.get("")
def list_tags(category: str = "", db: Session = Depends(get_db)):
    query = db.query(Tag).order_by(Tag.name)
    if category:
        query = query.filter(Tag.category == category)
    return [{"id": t.id, "name": t.name, "category": t.category} for t in query.all()]


@router.post("")
def create_tag(name: str = Body(...), category: str = "general", db: Session = Depends(get_db)):
    existing = db.query(Tag).filter(Tag.name == name).first()
    if existing:
        return {"id": existing.id, "message": "标签已存在"}
    tag = Tag(name=name, category=category)
    db.add(tag)
    db.commit()
    db.refresh(tag)
    return {"id": tag.id, "message": "创建成功"}


@router.delete("/{tag_id}")
def delete_tag(tag_id: int, db: Session = Depends(get_db)):
    tag = db.query(Tag).filter(Tag.id == tag_id).first()
    if not tag:
        return {"message": "标签不存在"}
    db.delete(tag)
    db.commit()
    return {"message": "删除成功"}


@router.get("/stats")
def tag_stats(db: Session = Depends(get_db)):
    """标签统计（用于标签云展示）"""
    tags = db.query(Tag).all()
    result = []
    for t in tags:
        img_count = len(t.images)
        art_count = len(t.articles)
        if img_count + art_count > 0:
            result.append({
                "name": t.name,
                "category": t.category,
                "image_count": img_count,
                "article_count": art_count,
                "total": img_count + art_count,
            })
    result.sort(key=lambda x: x["total"], reverse=True)
    return result
