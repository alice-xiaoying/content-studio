# -*- coding: utf-8 -*-
"""数据备份 / 恢复（P4/S2，v3.1-upgrade-strategy.md §9 P4）

一键备份 = 把 `data/` 里的用户数据打成 zip：
  content_studio.db（经 sqlite backup API 取一致快照，兼容运行中有连接）
  uploads/（图片，ZIP_STORED 直存——已是压缩格式，再压只亏 CPU）
  settings.json / user_settings.json / learned_templates.json(.bak/.bak2)
  【不含】update_runtime.json、comfy_update_staging/、comfy_update_backup/、backups/ 自身

恢复 = 上传 zip → 校验 → 先把当前数据打"安全备份"（防恢复错包）→ 替换 → dispose 引擎。
替换后 SQLAlchemy 连接池已 recycle，无需重启即可读到新库；settings/user_settings 是
按请求读文件的，同样即时生效。UI 仍会提示重启（上传中的旧文件句柄等边缘情况）。

安全闸：
  - 下载只认 basename（禁路径穿越）
  - 解压前逐条校验 arcname（禁绝对路径 / .. / 盘符）
  - 恢复包根下必须有 content_studio.db，否则拒收
  - 包里没有 uploads/ 条目 → 绝不动现有 uploads（防"小备份"误删图片）
  - 包里要替换 uploads → 安全备份强制含图片（唯一的后悔药）
"""
import asyncio
import re
import shutil
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from config import DATA_DIR
from database import DB_PATH, engine

router = APIRouter(prefix="/api/backup", tags=["数据备份恢复"])

BACKUP_DIR = DATA_DIR / "backups"
_NAME_RE = re.compile(r"^[A-Za-z0-9._\-]{1,128}\.zip$")
_WIN_DRIVE = re.compile(r"^[A-Za-z]:")

# 随备份走的设置类文件（存在于 data/ 根）
_SETTING_FILES = ("settings.json", "user_settings.json")


def _ensure_dir():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def _ts() -> str:
    # 带微秒：同一秒内连点两次"创建备份"不会互相覆盖
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def _safe_arcname(name: str):
    """解压闸：返回规范化后的相对 arcname，不合法返回 None。"""
    if not name:
        return None
    first = name.replace("\\", "/").split("/")[0]
    if name.startswith(("/", "\\")) or _WIN_DRIVE.match(first):
        return None
    parts = []
    for p in name.replace("\\", "/").split("/"):
        if p in ("", "."):
            continue
        if p == "..":
            return None
        parts.append(p)
    return "/".join(parts) if parts else None


def _snapshot_db(tmp_path: Path) -> bool:
    """用 sqlite backup API 取一致快照（运行中有连接也安全）。返回是否产出了文件。"""
    src = Path(DB_PATH)
    if not src.exists():
        return False
    try:
        # as_uri() 做百分号编码（空格/中文路径也能开）；?mode=ro 只读快照不锁库
        s = sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True)
        d = sqlite3.connect(str(tmp_path))
        with s, d:
            s.backup(d)
        s.close()
        d.close()
        return True
    except Exception:
        # 快照失败（如库损坏）：退回裸拷贝，至少不丢文件
        try:
            shutil.copy2(src, tmp_path)
            return True
        except Exception:
            return False


def _zip_payload(zip_path: Path, include_uploads: bool) -> int:
    """打包用户数据位，返回 zip 字节数。"""
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        # db：一致快照
        tmp_db = zip_path.with_suffix(".db.tmp")
        if _snapshot_db(tmp_db):
            zf.write(tmp_db, "content_studio.db")
            tmp_db.unlink(missing_ok=True)
        # 设置类 json（含 learned_templates 全家）
        for f in sorted(DATA_DIR.glob("*.json")):
            if f.name in _SETTING_FILES or f.name.startswith("learned_templates"):
                zf.write(f, f.name)
        # 上传图片
        if include_uploads:
            up = DATA_DIR / "uploads"
            if up.is_dir():
                for p in sorted(up.rglob("*")):
                    if p.is_file():
                        zf.write(p, p.relative_to(DATA_DIR).as_posix())
    return zip_path.stat().st_size


@router.get("/list")
async def list_backups():
    _ensure_dir()
    files = []
    for p in sorted(BACKUP_DIR.glob("*.zip"), key=lambda x: x.stat().st_mtime, reverse=True):
        st = p.stat()
        files.append({
            "name": p.name,
            "size": st.st_size,
            "mtime": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        })
    return {"ok": True, "files": files}


@router.post("/create")
def create_backup(include_uploads: bool = Form(True)):
    """同步 def（不是 async）：打包 1.7GB 是纯阻塞活。

    `async def` 会跑在事件循环上，单 worker 下整个后端在打包期间
    完全不响应（编辑器自动保存超时、图片 404、/api/health 挂起），
    前端先超时，用户再点一次就变成两份大包同时压。
    同步路由由 FastAPI 丢进线程池，事件循环不受影响。
    """
    _ensure_dir()
    name = f"cs-backup-{_ts()}.zip"
    path = BACKUP_DIR / name
    try:
        size = _zip_payload(path, include_uploads)
    except Exception as e:
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"打包失败：{e}")
    return {
        "ok": True,
        "file": name,
        "size": size,
        "include_uploads": include_uploads,
        "message": f"备份完成：{name}（{size / 1024 / 1024:.1f} MB）",
    }


@router.get("/download")
async def download_backup(name: str):
    if not _NAME_RE.match(name or ""):
        raise HTTPException(status_code=400, detail="非法文件名")
    path = BACKUP_DIR / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="备份不存在")
    return FileResponse(str(path), filename=name, media_type="application/zip")


@router.post("/restore")
async def restore_backup(file: UploadFile = File(...)):
    _ensure_dir()
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="只接受 .zip 备份文件")

    # ① 落地上传的 zip
    up = BACKUP_DIR / f"upload-{_ts()}.zip"
    try:
        with open(up, "wb") as f:
            while True:
                chunk = await file.read(1024 * 1024 * 8)
                if not chunk:
                    break
                f.write(chunk)
    except Exception as e:
        up.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"接收文件失败：{e}")

    # ② 校验：是 zip、根下有 db、无穿越条目；并探明它是否带 uploads
    try:
        with zipfile.ZipFile(up) as zf:
            names = zf.namelist()
            if "content_studio.db" not in names:
                raise HTTPException(status_code=400, detail="备份包内没有 content_studio.db，不是有效备份")
            bad = [n for n in names if _safe_arcname(n) is None]
            if bad:
                raise HTTPException(status_code=400, detail=f"包含非法路径条目：{bad[0]}")
            has_uploads = any(n.startswith("uploads/") for n in names)
    except HTTPException:
        up.unlink(missing_ok=True)
        raise
    except Exception as e:
        up.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"无法解析 zip：{e}")

    # ③ 安全备份（先保命再恢复）。要替换 uploads 才含图片——那是唯一的后悔药；
    #    不碰 uploads 的恢复没必要花双倍时间/空间去保它。
    safety_name = f"pre-restore-{_ts()}.zip"
    safety = BACKUP_DIR / safety_name
    try:
        # 同步打包 —— 丢线程池，别把事件循环钉住（见 create_backup 注释）
        await asyncio.to_thread(_zip_payload, safety, has_uploads)
    except Exception as e:
        safety.unlink(missing_ok=True)
        up.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"安全备份失败，已中止恢复：{e}")

    # ④ 先让连接池丢掉旧库句柄，再动文件。
    #    顺序不能反：Windows 上旧连接持着 db 句柄时替换/截断文件，
    #    在途请求可能把缓存页写进旧 inode → 丢写甚至损坏。
    try:
        engine.dispose()
    except Exception:
        pass

    # ⑤ 替换：包里带 uploads 才整目录替换（回到备份时点）；不带则原样保留
    def _extract() -> None:
        if has_uploads:
            shutil.rmtree(DATA_DIR / "uploads", ignore_errors=True)
        with zipfile.ZipFile(up) as zf:
            for info in zf.infolist():
                arc = _safe_arcname(info.filename)
                if arc is None or info.is_dir():
                    continue
                target = DATA_DIR / arc
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)

    try:
        # 解压几万个文件同样是纯阻塞活，同样丢线程池
        await asyncio.to_thread(_extract)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"解压替换失败（可用 {safety_name} 恢复）：{e}")

    # ⑥ 补迁移。备份可能来自更老的版本（schema_version 更低）：
    #    只 dispose 不跑迁移，articles.folder_id 这类后加的列就不存在，
    #    文章列表/详情直接 500，而接口还告诉用户"无需重启"。
    migrated = 0
    try:
        from database import run_migrations
        migrated = int(await asyncio.to_thread(run_migrations, False) or 0)
    except Exception as e:
        print(f"[backup] 恢复后补迁移失败（不影响数据本身）：{e}")

    up.unlink(missing_ok=True)
    return {
        "ok": True,
        "safety": safety_name,
        "has_uploads": has_uploads,
        "migrated": migrated,
        "message": f"已从备份恢复（安全备份：{safety_name}）。建议重启应用",
    }
