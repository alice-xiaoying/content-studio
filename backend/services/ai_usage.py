# -*- coding: utf-8 -*-
"""AI 调用量统计（D13）——用量真的落盘，面板才谈得上"配额告警"。

为什么要单独一个文件而不是塞进 settings.json：
- settings.json 是**用户配置**，每次面板失焦即存都会整体重写；
  把高频写入的计数放进去，会让配置文件的写放大到几十倍（还容易和保存撞车）。
- 用量是**追加型**数据，JSONL 天然合适；本地单机场景几千条以内，读全量聚合也就几毫秒。

存储：`data/ai_usage.jsonl`，一行一条：
    {"ts": 1699…, "fn": "ai_writing", "model": "<id>", "provider": "deepseek",
     "ok": true, "ms": 1234, "tokens": 1234, "err": null}

设计取舍：
- **只留最近 MAX_LINES 条**：文件无限长会让面板越用越慢，且用户并不需要永久账本。
- 记录本身**不含 prompt / 返回内容**，只有元数据，避免把文章正文写进日志。
- 任何异常都吞掉：统计失败绝不能让一次正常的 AI 调用失败。
"""
import json
import threading
import time
from datetime import datetime
from pathlib import Path

from config import DATA_DIR

USAGE_FILE: Path = DATA_DIR / "ai_usage.jsonl"
MAX_LINES = 5000
_lock = threading.Lock()


def record(function: str = "", model_id: str = "", provider: str = "",
           ok: bool = True, ms: int = 0, tokens: int | None = None,
           error_kind: str | None = None) -> None:
    """记一次调用。永不抛异常。"""
    row = {
        "ts": int(time.time()),
        "fn": function or "",
        "model": model_id or "",
        "provider": provider or "",
        "ok": bool(ok),
        "ms": int(ms or 0),
        "tokens": int(tokens) if tokens else None,
        "err": error_kind or None,
    }
    try:
        line = json.dumps(row, ensure_ascii=False)
        with _lock:
            with open(USAGE_FILE, "a", encoding="utf-8") as f:
                f.write(line + "\n")
            _trim_if_needed()
    except Exception:
        pass


def _trim_if_needed() -> None:
    """超过 MAX_LINES 就砍掉前一半（调用方已持锁）。"""
    try:
        if not USAGE_FILE.exists():
            return
        # 先按行数快速判断，避免每次都读全文件
        with open(USAGE_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()
        if len(lines) <= MAX_LINES:
            return
        keep = lines[-(MAX_LINES // 2):]
        with open(USAGE_FILE, "w", encoding="utf-8") as f:
            f.writelines(keep)
    except Exception:
        pass


def _iter_rows():
    try:
        if not USAGE_FILE.exists():
            return
        with open(USAGE_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except Exception:
                    continue
    except Exception:
        return


def summary() -> dict:
    """给面板的聚合结果：总量 / 今日 / 按模型 / 最近一次错误。"""
    today0 = int(datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    total = 0
    today_calls = today_fails = today_tokens = 0
    by_model: dict[str, dict] = {}
    last_error = None

    for r in _iter_rows():
        total += 1
        mid = r.get("model") or "(未绑定)"
        b = by_model.setdefault(mid, {"calls": 0, "fails": 0, "today_calls": 0,
                                      "tokens": 0, "last_error": None, "last_ts": 0,
                                      "provider": r.get("provider") or ""})
        b["calls"] += 1
        b["tokens"] += int(r.get("tokens") or 0)
        if r.get("ts", 0) >= today0:
            b["today_calls"] += 1
            today_calls += 1
            today_tokens += int(r.get("tokens") or 0)
        if not r.get("ok"):
            b["fails"] += 1
            if r.get("ts", 0) >= today0:
                today_fails += 1
            if r.get("err"):
                b["last_error"] = r["err"]
                if last_error is None or r.get("ts", 0) >= last_error.get("ts", 0):
                    last_error = {"kind": r["err"], "model": mid,
                                  "ts": r.get("ts", 0), "provider": r.get("provider") or ""}
        b["last_ts"] = max(b["last_ts"], int(r.get("ts") or 0))

    return {
        "total": total,
        "today": {"calls": today_calls, "fails": today_fails, "tokens": today_tokens},
        "by_model": by_model,
        "last_error": last_error,
    }
