# -*- coding: utf-8 -*-
"""风格库 API：学（选维度）→ 存 profile → 套到新内容上生成

端点：
    GET  /api/style/facets               可选维度清单（含"能不能用"）
    POST /api/style/learn                {name, urls[] | htmls[], facets[]}
    GET  /api/style/profiles             列表
    GET  /api/style/profiles/{pid}       详情（含画像摘要）
    DELETE /api/style/profiles/{pid}     删除
    POST /api/style/compose              {profile_id, article_id | html, seed, facets[], retint}
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from database import SessionLocal
from models import Article
from routes.contentcraft import fetch_wechat_raw
from services import style_library as lib
from services.layout_compiler.facets import ALL_FACETS, FACETS

router = APIRouter(prefix="/api/style", tags=["style"])


class LearnReq(BaseModel):
    name: str = ""
    urls: list[str] = []
    htmls: list[str] = []
    labels: list[str] = []
    facets: list[str] | None = None


class ExtendReq(BaseModel):
    urls: list[str] = []
    htmls: list[str] = []
    labels: list[str] = []


class MergeReq(BaseModel):
    ids: list[str] = []
    name: str = ""


class ComposeReq(BaseModel):
    profile_id: str
    article_id: int | None = None
    html: str = ""
    seed: int = 0
    facets: list[str] | None = None
    retint: bool = True
    localize: bool = False


@router.get("/facets")
def facets():
    out = []
    for k in ALL_FACETS:
        meta = FACETS[k]
        out.append({"key": k, "label": meta["label"], "desc": meta["desc"],
                    "ready": meta["ready"]})
    return {"facets": out}


@router.get("/profiles")
def profiles():
    return {"profiles": lib.list_profiles()}


@router.get("/profiles/{pid}")
def profile_detail(pid: str):
    m = lib.get(pid)
    if not m:
        raise HTTPException(404, "风格不存在")
    return {"profile": lib.preview_doc(m), "raw_facets": m.get("facets")}


@router.delete("/profiles/{pid}")
def profile_delete(pid: str):
    return {"ok": lib.delete(pid)}


@router.post("/profiles/merge")
def profile_merge(req: MergeReq):
    """把互补的画像合并成一份（版式来自版式画像，文风来自文风画像）

    第 54 批：以前只有"二选一"——勾了版式就没有文风，勾了文风就没有版式。
    用户实际就是分两次学的，合并比"重学一遍六维"更省事，也不引入新的不确定性。
    """
    try:
        m = lib.merge(req.ids, req.name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"profile": {k: m.get(k) for k in ("id", "name", "facets", "created_at")},
            "merged_from": m.get("merged_from") or [],
            "preview": lib.preview_doc(m)}


async def _docs_from_urls(urls: list[str], prefix: str = "链接") -> list[tuple[str, str]]:
    """抓链接 → [(标题, 正文 HTML)]

    两个曾经在这里的坑（v0.1 一直没被人发现，因为 UI 走链接学习从没成功过）：
      ① `learn` / `extend_profile` 原来是同步 `def`，却调用 `async def fetch_wechat_raw`
         且没 await → 拿到的是 coroutine 对象，`len()` 直接 TypeError；
      ② `fetch_wechat_raw` 返回的是 **(title, content, background) 三元组**，
         原来当单个字符串用，即便加了 await 也会因为"不是字符串"而静默丢掉全部样本。
    标题必须往上传：编译器要靠它算 voice 维度的"标题长度中位"，丢标题等于这条维度失真。
    """
    out: list[tuple[str, str]] = []
    for i, u in enumerate(urls or []):
        u = (u or "").strip()
        if not u:
            continue
        try:
            title, content, _bg = await fetch_wechat_raw(u)
        except Exception as e:  # 网络/防盗链/已删除 都在这里
            raise HTTPException(400, f"抓取失败：{u[:60]} → {e}")
        out.append((title or f"{prefix}{i + 1}", content))
    return out


@router.post("/learn")
async def learn(req: LearnReq):
    docs: list[tuple[str, str]] = []
    if req.htmls:
        for i, h in enumerate(req.htmls):
            label = req.labels[i] if i < len(req.labels) else f"样本{i + 1}"
            docs.append((label, h))
    docs += await _docs_from_urls(req.urls)
    if not docs:
        raise HTTPException(400, "请至少给一个链接或一份 HTML")
    try:
        m = lib.learn(req.name, docs, req.facets)
    except Exception as e:
        raise HTTPException(400, str(e))
    return {"id": m["id"], "name": m["name"], "facets": m["facets"], "docs": len(docs),
            "preview": lib.preview_doc(m)}


@router.post("/profiles/{pid}/extend")
async def extend_profile(pid: str, req: ExtendReq):
    """追加样本并重学（保留 id / 名称 / 勾选维度）——画像是有损压缩，想更准就得多喂样本"""
    model = lib.get(pid)
    if not model:
        raise HTTPException(404, "风格不存在")
    docs = [(req.labels[i] if i < len(req.labels) else f"新增{i + 1}", h)
            for i, h in enumerate(req.htmls)]
    docs += await _docs_from_urls(req.urls, prefix="新增")
    if not docs:
        raise HTTPException(400, "没有新增样本")
    try:
        m = lib.extend(pid, docs)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "docs": len(m.get("sources") or []),
            "preview": lib.preview_doc(m)}


@router.post("/compose")
def compose_article(req: ComposeReq):
    model = lib.get(req.profile_id)
    if not model:
        raise HTTPException(404, "风格不存在")
    html = req.html or ""
    if req.article_id:
        db = SessionLocal()
        try:
            a = db.query(Article).filter(Article.id == req.article_id).first()
            if not a:
                raise HTTPException(404, "文章不存在")
            html = a.content or ""
        finally:
            db.close()
    if not html or len(html) < 50:
        raise HTTPException(400, "内容为空")
    try:
        r = lib.compose_article(html, model, seed=req.seed,
                                facets_on=req.facets, retint=req.retint,
                                localize=req.localize)
    except Exception as e:
        raise HTTPException(400, f"生成失败：{e}")
    r["profile"] = {"id": model["id"], "name": model["name"]}
    return r
