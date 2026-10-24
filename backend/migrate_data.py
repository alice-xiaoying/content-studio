# -*- coding: utf-8 -*-
"""P1 一次性数据迁移：旧布局 backend/ 下的用户数据 → data/（v3.1-upgrade-strategy.md §4）。

背景：P1 之前 db / uploads / settings.json / learned_templates 都在 backend/（程序目录）里，
任何"下载覆盖程序"的升级都会冲掉用户数据。本模块在**每次启动时**执行（幂等），
把旧布局数据搬到 data/（两域升级都永不触碰的用户数据区）。

安全设计（铁律）：
1. 只在"源存在 且 目标不存在"时搬；目标已存在 → 跳过并告警（绝不覆盖，宁可留双份人工决断）；
2. 先复制到 .tmp-migrating 临时名 → 逐文件 sha256 校验 → 通过才 os.replace 正式改名；
3. 校验失败 → 删临时副本，保留源不动，应用照常启动（最坏情况=继续用旧布局的数据）；
4. 源仅在正式改名成功后删除；删源前外部整包备份已由操作者完成（P1 实施记录见策略文档 §13）；
5. 任何异常只打印不抛出——迁移失败不能拦住应用启动。

迁移清单：
  backend/content_studio.db(+ -journal/-wal/-shm)  → data/content_studio.db
  backend/uploads/                                 → data/uploads/
  backend/settings.json                            → data/settings.json
  backend/data/learned_templates.json(.bak/.bak2)  → data/learned_templates.json*
  （backend/data/ 下的 component_catalog 等只读种子数据是"程序"的一部分，不迁，随代码发）
"""

import hashlib
import os
import shutil
import sqlite3
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent

# 延迟 import config，避免循环（config 不 import 本模块，但保持显式依赖方向清晰）
try:
    from config import DATA_DIR
except Exception:  # pragma: no cover - 极端情况：config 坏了，退回默认根
    DATA_DIR = PROJECT_ROOT / "data"


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _migrate_file(src: Path, dst: Path, verbose=True) -> bool:
    """单文件迁移：复制→校验→替换→删源。返回是否发生了迁移。"""
    if not src.exists():
        return False
    if dst.exists():
        print(f"[migrate-data] 目标已存在，跳过（请人工确认保留哪份）：{dst}")
        return False
    tmp = dst.with_name(dst.name + ".tmp-migrating")
    try:
        shutil.copy2(src, tmp)
        if _sha256(tmp) != _sha256(src):
            raise IOError(f"sha256 不一致：{src}")
        os.replace(tmp, dst)
        src.unlink()
        if verbose:
            print(f"[migrate-data] 已迁移 {src.name} → {dst}")
        return True
    except Exception as e:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        print(f"[migrate-data][WARN] {src.name} 迁移失败（源保留不动，应用继续启动）：{e}")
        return False


def _tree_signature(root: Path):
    """目录签名：{相对路径: (size, sha256)}，用于搬前搬后逐文件核对。"""
    sig = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            sig[p.relative_to(root).as_posix()] = (p.stat().st_size, _sha256(p))
    return sig


def _migrate_tree(src: Path, dst: Path, verbose=True) -> bool:
    """目录树迁移：整树复制到临时名→逐文件核对→替换→删源。返回是否发生了迁移。"""
    if not src.exists():
        return False
    if dst.exists() and any(dst.iterdir()):
        print(f"[migrate-data] 目标已存在且非空，跳过（请人工确认保留哪份）：{dst}")
        return False
    tmp = dst.with_name(dst.name + ".tmp-migrating")
    try:
        if tmp.exists():
            shutil.rmtree(tmp)
        shutil.copytree(src, tmp)
        a, b = _tree_signature(src), _tree_signature(tmp)
        if a != b:
            raise IOError(f"目录树校验不一致：{src}（{len(a)} → {len(b)} 个文件）")
        if dst.exists():
            shutil.rmtree(dst)
        os.replace(tmp, dst)
        shutil.rmtree(src)
        if verbose:
            print(f"[migrate-data] 已迁移 {src.name}/（{len(b)} 个文件）→ {dst}")
        return True
    except Exception as e:
        if tmp.exists():
            try:
                shutil.rmtree(tmp)
            except OSError:
                pass
        print(f"[migrate-data][WARN] {src.name}/ 迁移失败（源保留不动，应用继续启动）：{e}")
        return False


def migrate_legacy_data(verbose=True) -> dict:
    """执行一次性迁移（幂等）。返回 {'migrated': [...], 'skipped': [...]}。"""
    report = {"migrated": [], "skipped": []}
    if not DATA_DIR.exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 1) SQLite 主库（连同可能的 journal/wal/shm sidecar 一起搬，避免丢未提交事务）
    db_src = BACKEND_DIR / "content_studio.db"
    if db_src.exists():
        if _migrate_file(db_src, DATA_DIR / "content_studio.db", verbose):
            report["migrated"].append("content_studio.db")
        else:
            report["skipped"].append("content_studio.db")
        for suffix in ("-journal", "-wal", "-shm"):
            side = BACKEND_DIR / f"content_studio.db{suffix}"
            if side.exists():
                _migrate_file(side, DATA_DIR / f"content_studio.db{suffix}", verbose)

    # 2) uploads/（1.7GB 级，逐文件 sha256 核对后整树替换）
    if _migrate_tree(BACKEND_DIR / "uploads", DATA_DIR / "uploads", verbose):
        report["migrated"].append("uploads/")
    elif (BACKEND_DIR / "uploads").exists():
        report["skipped"].append("uploads/")

    # 3) settings.json（AI Key / 模型注册表——用户数据）
    s_src = BACKEND_DIR / "settings.json"
    if s_src.exists():
        if _migrate_file(s_src, DATA_DIR / "settings.json", verbose):
            report["migrated"].append("settings.json")
        else:
            report["skipped"].append("settings.json")

    # 4) 学习库 learned_templates（含 .bak/.bak2 双代备份）
    for name in ("learned_templates.json", "learned_templates.json.bak", "learned_templates.json.bak2"):
        src = BACKEND_DIR / "data" / name
        if src.exists():
            if _migrate_file(src, DATA_DIR / name, verbose):
                report["migrated"].append(name)
            else:
                report["skipped"].append(name)

    if verbose and not report["migrated"] and not report["skipped"]:
        print("[migrate-data] 无旧布局数据需要迁移（data/ 已就位或全新安装）")
    return report


if __name__ == "__main__":
    # 独立运行（P1 实施时用）：python migrate_data.py
    r = migrate_legacy_data()
    print("迁移报告:", r)
    # 快速自检：data/ 下 db 可开、表可读
    db = DATA_DIR / "content_studio.db"
    if db.exists():
        con = sqlite3.connect(db)
        n = con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        con.close()
        print(f"自检: {db} 可打开，共 {n} 张表")
