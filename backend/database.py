"""
数据库连接 + 迁移链

时间线（为什么长这样）：
- 2026-09 起：只有 `Base.metadata.create_all()`，建表够用但**不改已有表**。
- 2026-10-22 第一次加列（articles.background），当时写了段硬编码补丁：
      PRAGMA table_info(articles) → 没有就 ALTER TABLE ADD COLUMN
  这段能跑，但**加第二列就得再抄一遍**，且没有版本记录、无法回滚、中途失败无痕迹。
- 2026-10-22 晚第二次加列（articles.folder_id）时改成迁移链：
      migrations/001_baseline.sql、002_folders.sql ……
      每跑一个就在 schema_version 记一行，永远知道"这个库补到哪一步了"。

⚠️ 以后加字段的正确做法：
    1. 新建 `migrations/00N_说明.sql`（N 递增，三位数）
    2. 同时更新 `models/__init__.py` 里的模型定义
    3. **不要**再往这个文件里加 ALTER 补丁
"""

import sqlite3
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from config import DATABASE_URL

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False)

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
# sqlite:///D:\...\content_studio.db  →  D:\...\content_studio.db
DB_PATH = DATABASE_URL[len("sqlite:///"):] if DATABASE_URL.startswith("sqlite:///") else DATABASE_URL


class Base(DeclarativeBase):
    pass


def _split_sql(sql: str) -> list[str]:
    """
    把 .sql 文件拆成单条语句。
    只处理我们实际会写的东西（CREATE / ALTER / INSERT / UPDATE / CREATE INDEX）——
    **不要在这个项目里往迁移文件写触发器或存储过程**，那样按分号拆会拆坏。
    """
    lines = []
    for line in sql.splitlines():
        s = line.strip()
        if s.startswith("--"):          # 整行注释
            continue
        # 去掉行尾注释（我们的 SQL 里不会出现字符串内含 '--' 的情况）
        if " --" in line:
            line = line[: line.index(" --")]
        lines.append(line)
    body = "\n".join(lines)
    return [s.strip() for s in body.split(";") if s.strip()]


def run_migrations(verbose: bool = True) -> int:
    """
    按版本号顺序执行 migrations/*.sql 里尚未应用的部分，返回最终版本号。

    幂等设计：
    - schema_version 表不存在就建
    - 已应用的版本直接跳过
    - 单条语句撞 "already exists" / "duplicate column name" 时**忽略**
      （全新库由 create_all 建过表；老库可能已经手工补过列 —— 这两种情况都算"已是目标状态"）
    """
    if not MIGRATIONS_DIR.exists():
        return 0

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_version ("
            "  version INTEGER PRIMARY KEY,"
            "  applied_at TEXT,"
            "  note TEXT"
            ")"
        )
        conn.commit()

        current = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()[0]

        files = sorted(p for p in MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql"))
        for path in files:
            try:
                version = int(path.name[:3])
            except ValueError:
                continue
            if version <= current:
                continue

            sql = path.read_text(encoding="utf-8")
            for stmt in _split_sql(sql):
                try:
                    conn.execute(stmt)
                except sqlite3.OperationalError as e:
                    msg = str(e).lower()
                    if "already exists" in msg or "duplicate column name" in msg:
                        if verbose:
                            print(f"[migrate] {path.name}: 跳过（已是目标状态） {stmt[:60]}…")
                        continue
                    raise
            conn.commit()
            conn.execute(
                "INSERT INTO schema_version(version, applied_at, note) VALUES (?, ?, ?)",
                (version, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), path.stem),
            )
            conn.commit()
            current = version
            if verbose:
                print(f"[migrate] applied {path.name} → schema_version = {version}")

        return current
    finally:
        conn.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
