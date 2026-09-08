from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from models import Article, Tag, Image
from pydantic import BaseModel
from datetime import datetime, timezone

router = APIRouter(prefix="/api/articles", tags=["文章"])


class ArticleCreate(BaseModel):
    title: str = "未命名"
    content: str = ""
    template_id: int = 1
    tags: list[str] = []


class ArticleUpdate(BaseModel):
    title: str | None = None
    subtitle: str | None = None
    content: str | None = None
    author: str | None = None
    template_id: int | None = None
    cover_image_id: int | None = None
    cover_media_id: str | None = None
    background: str | None = None
    tags: list[str] | None = None


@router.get("")
def list_articles(db: Session = Depends(get_db)):
    articles = db.query(Article).order_by(Article.updated_at.desc()).all()
    return [
        {
            "id": a.id,
            "title": a.title,
            "subtitle": a.subtitle or "",
            "summary": a.summary,
            "status": a.status,
            "template_id": a.template_id,
            "author": a.author or "",
            "cover_image_id": a.cover_image_id,
            "cover_media_id": a.cover_media_id or "",
            "tags": [t.name for t in a.tags],
            "updated_at": a.updated_at.isoformat(),
            "created_at": a.created_at.isoformat(),
        }
        for a in articles
    ]


@router.get("/{article_id}")
def get_article(article_id: int, db: Session = Depends(get_db)):
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(404, "文章不存在")
    # 获取封面图 URL
    cover_url = None
    if article.cover_image_id:
        cover_img = db.query(Image).filter(Image.id == article.cover_image_id).first()
        if cover_img:
            cover_url = cover_img.filepath
    return {
        "id": article.id,
        "title": article.title,
        "subtitle": article.subtitle or "",
        "content": article.content,
        "summary": article.summary,
        "author": article.author or "",
        "status": article.status,
        "template_id": article.template_id,
        "cover_image_id": article.cover_image_id,
        "cover_url": ("/" + cover_url) if cover_url and not cover_url.startswith("/") else cover_url,
        "cover_media_id": article.cover_media_id or "",
        "background": article.background or "",
        "tags": [t.name for t in article.tags],
        "updated_at": article.updated_at.isoformat(),
        "created_at": article.created_at.isoformat(),
    }


@router.post("")
def create_article(data: ArticleCreate, db: Session = Depends(get_db)):
    art = Article(title=data.title, content=data.content, template_id=data.template_id)
    for tag_name in data.tags:
        tag = db.query(Tag).filter(Tag.name == tag_name).first()
        if not tag:
            tag = Tag(name=tag_name)
            db.add(tag)
        art.tags.append(tag)
    db.add(art)
    db.commit()
    db.refresh(art)
    return {"id": art.id, "message": "创建成功"}


@router.put("/{article_id}")
def update_article(article_id: int, data: ArticleUpdate, db: Session = Depends(get_db)):
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(404, "文章不存在")

    if data.title is not None:
        article.title = data.title
    if data.content is not None:
        article.content = data.content
    if data.subtitle is not None:
        article.subtitle = data.subtitle
    if data.author is not None:
        article.author = data.author
    if data.cover_image_id is not None:
        article.cover_image_id = data.cover_image_id
    if data.cover_media_id is not None:
        article.cover_media_id = data.cover_media_id
    if data.background is not None:
        article.background = data.background
    if data.template_id is not None:
        article.template_id = data.template_id
    if data.tags is not None:
        article.tags.clear()
        for tag_name in data.tags:
            tag = db.query(Tag).filter(Tag.name == tag_name).first()
            if not tag:
                tag = Tag(name=tag_name)
                db.add(tag)
            article.tags.append(tag)

    article.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "更新成功"}


@router.delete("/{article_id}")
def delete_article(article_id: int, db: Session = Depends(get_db)):
    """软删除：文章移入废稿区（回收站），可恢复"""
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(404, "文章不存在")
    article.status = "trash"
    article.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "已移入废稿"}


@router.post("/{article_id}/restore")
def restore_article(article_id: int, db: Session = Depends(get_db)):
    """从废稿区恢复文章"""
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(404, "文章不存在")
    article.status = "draft"
    article.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "已恢复"}


@router.delete("/{article_id}/purge")
def purge_article(article_id: int, db: Session = Depends(get_db)):
    """彻底删除（不可恢复）"""
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(404, "文章不存在")
    db.delete(article)
    db.commit()
    return {"message": "已彻底删除"}


@router.post("/{article_id}/publish")
def publish_article(article_id: int, db: Session = Depends(get_db)):
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(404, "文章不存在")
    article.status = "published"
    article.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "发布成功"}
