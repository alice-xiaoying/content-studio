"""
文章文件夹 API（2026-10-22 用户拍板：只做「分类」+「命名」）

设计边界（刻意不做的事）：
- 不做颜色标记、不做权限、不做"智能文件夹"（按标签/日期自动聚合）
- 不做拖拽排序的复杂规则：sort 字段只在"新建"时追加到末尾，用户拖动重排走 PATCH
- 删除策略：**子文件夹递归删除，里面的文章移回根级（folder_id = NULL），绝不删文章**

为什么删除要递归删子文件夹而不是"提升到父级"：
用户的心智是"我把这个分类删了"，如果子文件夹突然冒到上一级，会更困惑。
文章才是用户的资产，文件夹只是分类标签 —— 所以文章保住、文件夹干净删掉。
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel

from database import get_db
from models import Article, Folder

router = APIRouter(prefix="/api/folders", tags=["文件夹"])


class FolderCreate(BaseModel):
    name: str = "新建文件夹"
    parent_id: int | None = None


class FolderUpdate(BaseModel):
    name: str | None = None
    parent_id: int | None = None
    sort: int | None = None
    # ⚠️ 需要区分"没传 parent_id"和"传了 null（移到根级）"，
    # 用 model_fields_set 判断（见下方 update_folder）。


def _all_folders(db: Session) -> list[Folder]:
    return db.query(Folder).order_by(Folder.sort, Folder.id).all()


def _would_cycle(db: Session, folder_id: int, new_parent_id: int | None) -> bool:
    """把 folder 移到 new_parent 下面会不会成环（自己移到自己子孙里）。"""
    if new_parent_id is None:
        return False
    if new_parent_id == folder_id:
        return True
    seen = set()
    cur = new_parent_id
    while cur is not None:
        if cur in seen:          # 数据里已经有环，别再走下去
            return True
        seen.add(cur)
        parent = db.query(Folder.parent_id).filter(Folder.id == cur).first()
        if not parent:
            return False
        cur = parent[0]
        if cur == folder_id:
            return True
    return False


def _counts(db: Session) -> tuple[dict[int, int], dict[int, int]]:
    """
    返回 (直接文章数, 递归文章数)。

    ⚠️ 递归总数必须用**真正的后序遍历**算。
    第一版写的是"对每个文件夹把直接数累加到父级，跑两遍兜住任意顺序"——
    两遍就重复加了一次，A 下有 1 篇 + 子文件夹 1 篇，结果算出 3。
    """
    direct: dict[int, int] = {}
    for (fid,) in db.query(Article.folder_id).filter(Article.folder_id.isnot(None)).all():
        direct[fid] = direct.get(fid, 0) + 1

    folders = _all_folders(db)
    children_of: dict[int | None, list[int]] = {}
    for f in folders:
        children_of.setdefault(f.parent_id, []).append(f.id)

    memo: dict[int, int] = {}
    visiting: set[int] = set()      # 防脏数据成环导致无限递归

    def calc(fid: int) -> int:
        if fid in memo:
            return memo[fid]
        if fid in visiting:
            return 0
        visiting.add(fid)
        total = direct.get(fid, 0)
        for child in children_of.get(fid, []):
            total += calc(child)
        visiting.discard(fid)
        memo[fid] = total
        return total

    total = {f.id: calc(f.id) for f in folders}
    return direct, total


@router.get("")
def list_folders(db: Session = Depends(get_db)):
    """平铺返回，前端自己组树（和 LayersPanel 的扁平渲染一致，避免后端递归逻辑和前端重复）。"""
    direct, total = _counts(db)
    return [
        {
            "id": f.id,
            "name": f.name,
            "parent_id": f.parent_id,
            "sort": f.sort or 0,
            "article_count": direct.get(f.id, 0),    # 直接挂在这个文件夹下的文章数
            "total_count": total.get(f.id, 0),       # 含所有子文件夹的文章数
        }
        for f in _all_folders(db)
    ]


@router.post("")
def create_folder(payload: FolderCreate, db: Session = Depends(get_db)):
    name = (payload.name or "").strip() or "新建文件夹"
    if payload.parent_id is not None:
        if not db.query(Folder).filter(Folder.id == payload.parent_id).first():
            raise HTTPException(404, "父文件夹不存在")

    # 追加到同级末尾
    sibling_max = (
        db.query(Folder.sort)
        .filter(Folder.parent_id.is_(None) if payload.parent_id is None else Folder.parent_id == payload.parent_id)
        .order_by(Folder.sort.desc())
        .first()
    )
    next_sort = (sibling_max[0] + 1) if sibling_max and sibling_max[0] is not None else 0

    folder = Folder(name=name[:100], parent_id=payload.parent_id, sort=next_sort)
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return {"id": folder.id, "name": folder.name, "parent_id": folder.parent_id, "sort": folder.sort}


@router.patch("/{folder_id}")
def update_folder(folder_id: int, payload: FolderUpdate, db: Session = Depends(get_db)):
    """改名 / 移动到别的文件夹 / 调整排序。只传关心的字段即可。"""
    folder = db.query(Folder).filter(Folder.id == folder_id).first()
    if not folder:
        raise HTTPException(404, "文件夹不存在")

    fields = payload.model_fields_set

    if "name" in fields and payload.name is not None:
        folder.name = payload.name.strip()[:100] or "新建文件夹"

    if "parent_id" in fields:
        new_parent = payload.parent_id
        if new_parent is not None:
            if not db.query(Folder).filter(Folder.id == new_parent).first():
                raise HTTPException(404, "目标文件夹不存在")
            if _would_cycle(db, folder_id, new_parent):
                raise HTTPException(400, "不能把文件夹移动到它自己或它的子文件夹里")
        folder.parent_id = new_parent

    if "sort" in fields and payload.sort is not None:
        folder.sort = payload.sort

    db.commit()
    return {"ok": True, "id": folder.id, "name": folder.name, "parent_id": folder.parent_id, "sort": folder.sort}


@router.delete("/{folder_id}")
def delete_folder(folder_id: int, db: Session = Depends(get_db)):
    """
    删除文件夹：**递归删子文件夹，文章全部移回根级**（不删文章）。
    返回受影响的文章数，前端可以提示"3 篇文章已移回未归类"。
    """
    folder = db.query(Folder).filter(Folder.id == folder_id).first()
    if not folder:
        raise HTTPException(404, "文件夹不存在")

    # 收集自己和所有子孙
    all_folders = _all_folders(db)
    children_of: dict[int | None, list[int]] = {}
    for f in all_folders:
        children_of.setdefault(f.parent_id, []).append(f.id)

    doomed: list[int] = []
    stack = [folder_id]
    while stack:
        cur = stack.pop()
        doomed.append(cur)
        stack.extend(children_of.get(cur, []))

    moved = db.query(Article).filter(Article.folder_id.in_(doomed)).update(
        # ⚠️ 显式把 updated_at 赋给自己，阻止 SQLAlchemy 的 onupdate 刷新它。
        # 分类不是"编辑"—— 列表按 updated_at 倒序排，若刷新会让文章无故跳到最前面。
        {Article.folder_id: None, Article.updated_at: Article.updated_at},
        synchronize_session=False,
    )
    db.query(Folder).filter(Folder.id.in_(doomed)).delete(synchronize_session=False)
    db.commit()
    return {"ok": True, "deleted_folders": len(doomed), "moved_articles": moved}


@router.post("/move-articles")
def move_articles(payload: dict, db: Session = Depends(get_db)):
    """
    批量把文章放进文件夹（或移回根级，folder_id = null）。
    body: { "article_ids": [1,2], "folder_id": 3 | null }
    """
    ids = payload.get("article_ids") or []
    if not isinstance(ids, list) or not ids:
        raise HTTPException(400, "article_ids 不能为空")
    target = payload.get("folder_id", None)
    if target is not None and not db.query(Folder).filter(Folder.id == target).first():
        raise HTTPException(404, "目标文件夹不存在")

    n = db.query(Article).filter(Article.id.in_(ids)).update(
        # 同上：改文件夹不算编辑，别动 updated_at
        {Article.folder_id: target, Article.updated_at: Article.updated_at},
        synchronize_session=False,
    )
    db.commit()
    return {"ok": True, "moved": n}
