from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from models import Article, Tag, Image
from pydantic import BaseModel
from datetime import datetime, timezone
from timeutil import iso_utc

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
    folder_id: int | None = None
    tags: list[str] | None = None


@router.get("")
def list_articles(folder_id: int | None = None, include_all: bool = True, db: Session = Depends(get_db)):
    """
    文章列表。
    - 默认 `include_all=True`：**忽略 folder_id，返回全部**（兼容所有老调用方和探针）。
    - `include_all=false&folder_id=3`：只返回该文件夹下的文章。
    - `include_all=false&folder_id=-1`：只返回未归类（folder_id IS NULL）的文章。
    """
    q = db.query(Article)
    if not include_all:
        if folder_id == -1:
            q = q.filter(Article.folder_id.is_(None))
        elif folder_id is not None:
            q = q.filter(Article.folder_id == folder_id)
    articles = q.order_by(Article.updated_at.desc()).all()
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
            "folder_id": a.folder_id,
            "tags": [t.name for t in a.tags],
            "updated_at": iso_utc(a.updated_at),
            "created_at": iso_utc(a.created_at),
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
        "folder_id": article.folder_id,
        "tags": [t.name for t in article.tags],
        "updated_at": iso_utc(article.updated_at),
        "created_at": iso_utc(article.created_at),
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
    # ⚠️ folder_id 不能用 `is not None` 判断：传 null 是"移回根级"这个合法意图。
    # 用 model_fields_set 区分"没传"和"明确传了 null"。
    if "folder_id" in data.model_fields_set:
        if data.folder_id is not None:
            from models import Folder
            if not db.query(Folder).filter(Folder.id == data.folder_id).first():
                raise HTTPException(404, "目标文件夹不存在")
        article.folder_id = data.folder_id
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
def delete_article(article_id: int, hard: bool = False, db: Session = Depends(get_db)):
    """
    默认软删除：文章移入废稿区（回收站），可恢复。

    `?hard=true` 是**真删**，只给自动化清理用（探针造完数据要彻底删掉，
    否则每跑一次废稿区就多一篇「未命名」）。UI 永远不带这个参数，
    用户的操作路径只能软删 —— 这是红线，别在界面上暴露硬删。
    """
    article = db.query(Article).filter(Article.id == article_id).first()
    if not article:
        raise HTTPException(404, "文章不存在")
    if hard:
        db.delete(article)
        db.commit()
        return {"message": "已彻底删除"}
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


# ════════════════════════════════════════════════
# HTML 导入（第 62 批 · 2026-11-29）
# ════════════════════════════════════════════════

class ImportHtmlRequest(BaseModel):
    html: str = ""
    title: str = ""
    # dry_run=True 只做清洗和体检，不落库（前端可先预览）
    dry_run: bool = False
    # 是否按顶层 section 拆成多个块（用于"存为一组组件"）
    split: bool = False


@router.post("/import-html")
def import_html(data: ImportHtmlRequest, db: Session = Depends(get_db)):
    """
    把外部 HTML（秀米/135/公众号后台扒出来的）导入成编辑器正文。

    为什么需要它：编辑器原来只能从空白页开始搭，用户已经排好的东西没法拿进来。

    清洗做什么（保守，只做安全的）：
      - 剥 html/body/div 外壳，只留平铺 section
      - 拆 <svg><foreignObject>（秀米拿它做等比容器，拆开内容才能编辑）
      - 删 1×1 占位 svg（实测 58 万字符的文件里有 109 个）
      - svg 背景容器 → section（svg 只为承载 background-image 时）
      - 去掉 3D transform / box-sizing 等无用属性
      - 删空壳 section
    不清洗什么：不改图片 URL、不重排结构、不改字号颜色。
    """
    from services import html_import as _hi

    raw = data.html or ""
    if not raw.strip():
        raise HTTPException(400, "HTML 内容为空")

    if len(raw) > 3_000_000:
        raise HTTPException(400, f"内容过大（{len(raw)//1000}KB），上限 3MB")

    cleaned, rep = _hi.clean(raw)
    if rep.get("error"):
        raise HTTPException(400, rep["error"])

    result = {"report": rep, "content": cleaned}

    if data.split:
        blocks = _hi.split_into_blocks(cleaned)
        result["blocks"] = blocks
        result["block_count"] = len(blocks)

    if not data.dry_run:
        title = (data.title or "").strip()
        if not title:
            # 从 HTML 里抓第一个像标题的文字
            import re as _re
            m = _re.search(r">([^<>]{2,40})<", cleaned)
            title = (m.group(1).strip() if m else "") or "导入的文章"
        art = Article(title=title[:80], content=cleaned, template_id=1)
        db.add(art)
        db.commit()
        db.refresh(art)
        result["id"] = art.id
        result["title"] = art.title

    return result
