-- 002 · 文章文件夹（分类用的嵌套树）
--
-- 用户 2026-10-22 拍板：
--   "文章列表可以建文件夹……文件夹只有一个功能就是分类，然后可以对文件夹进行命名……
--    跟嵌套树差不多，竖着打开，展开之后底下有几篇文章，还可以在里面嵌套一些文件夹。"
--
-- 设计上刻意**只做两件事**：分类（parent_id 嵌套）+ 命名（name）。
-- 不加颜色标记、不加权限、不加"智能文件夹"——那些会让这个功能从"够用"变成"要维护"。
--
-- 幂等说明：迁移执行器会忽略 "already exists" / "duplicate column name"，
-- 所以全新库（create_all 已经建过 folders 表）和老板（需要补列）都能安全跑。

CREATE TABLE IF NOT EXISTS folders (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  name        VARCHAR(100) NOT NULL DEFAULT '新建文件夹',
  parent_id   INTEGER REFERENCES folders(id),
  sort        INTEGER NOT NULL DEFAULT 0,
  created_at  DATETIME
);

CREATE INDEX IF NOT EXISTS ix_folders_parent_id ON folders(parent_id);

-- 文章归到哪个文件夹；NULL = 未归类（显示在根级）
ALTER TABLE articles ADD COLUMN folder_id INTEGER REFERENCES folders(id);
