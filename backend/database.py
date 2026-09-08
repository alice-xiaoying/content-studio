from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from config import DATABASE_URL

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


# 轻量迁移：老库补新列（articles.background）——SQLite create_all 不会给已存在表加列
try:
    with engine.connect() as conn:
        cols = [r[1] for r in conn.execute(text("PRAGMA table_info(articles)"))]
        if "background" not in cols:
            conn.execute(text("ALTER TABLE articles ADD COLUMN background VARCHAR(200) DEFAULT ''"))
            conn.commit()
except Exception:
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
