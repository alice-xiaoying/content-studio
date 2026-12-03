"""时间序列化的单一口径（第 57 批 F6）。

背景：`models` 里的 `created_at/updated_at` 是 `Column(DateTime)`（**不带 timezone**），
写入的是 `datetime.now(timezone.utc)` —— SQLite 存下来就丢了 tzinfo。
旧代码直接 `.isoformat()` → `"2026-11-27T18:36:47"`（**没有 Z、没有偏移**），
浏览器 `new Date()` 会按**本地时间**解析 → 北京时间比 UTC 快 8 小时，
于是列表/回收站/图库的时间整体显示成 8 小时前（凌晨 0~8 点编辑的文章会显示成"昨天"）。

统一规定：**接口出口一律带时区**（naive 当作 UTC，输出 `Z` 结尾的 ISO 串）。
前端用 `new Date()` 解析即可拿到正确的本地时间。
"""

from datetime import datetime, timezone


def iso_utc(dt: datetime | None) -> str | None:
    """datetime → 带时区的 ISO 字符串（naive 视为 UTC，输出以 Z 结尾）。"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
