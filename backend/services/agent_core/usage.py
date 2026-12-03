# -*- coding: utf-8 -*-
"""助手用量统计（第 81 批）—— 计费从对话里搬到后台。

用户拍板："计费另算，不用显示到每段对话上，可放到设置之类的后台统计中。"
所以这里只做一件事：把散在各处的花费汇总成一个人能看懂的表。

数据来源两个，**按 run 去重**（否则同一轮会被算两遍）：
  1. `data/agent_threads/*/thread.json` —— 对话里每轮的成本/步数/模式/时间
  2. `data/agent_runs/*/state.json` —— 装配节点里跑的 Agent（没有对话线程的那种）

成本口径与前端原来的 `guard.spent` 一致（模型调用按 token 估 + 花钱工具标价）。
"""
from __future__ import annotations

import json
import os
import time

from config import DATA_DIR
from services.agent_core import thread as _th


def _day(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts or 0))


def _scan_runs(seen: set[str]) -> list[dict]:
    """补上"没有对话线程"的 Agent 运行（装配节点里跑的）。"""
    out = []
    root = os.path.join(str(DATA_DIR), "agent_runs")
    if not os.path.isdir(root):
        return out
    for name in os.listdir(root):
        if name in seen or not _th.valid_id(name):
            continue
        p = os.path.join(root, name, "state.json")
        if not os.path.isfile(p):
            continue
        try:
            d = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        task = d.get("task") or {}
        guard = d.get("guard") or {}
        out.append({"run": name, "goal": str(task.get("goal") or "")[:80],
                    "cost": float(guard.get("spent") or 0),
                    "steps": int((d.get("turn") or 0)),
                    "mode": d.get("mode") or "article",
                    "ok": bool(d.get("done")), "ts": float(d.get("t") or 0)})
    return out


def summary(days: int = 30) -> dict:
    days = max(1, min(365, int(days or 30)))
    since = time.time() - days * 86400
    per_day: dict[str, dict] = {}
    by_mode: dict[str, int] = {}
    tools: dict[str, int] = {}
    recent: list[dict] = []
    seen: set[str] = set()
    cost = steps = turns = 0
    ok_turns = 0

    for b in _th.list_threads(q="", limit=10 ** 6, include_archived=True):
        t = _th.Thread.load(b["id"])
        if not t:
            continue
        for m in t.messages:
            if m.get("role") != "assistant":
                continue
            seen.add(str(m.get("run") or ""))
            ts = float(m.get("ts") or 0)
            c = float(m.get("cost") or 0)
            st = int(m.get("steps") or 0)
            cost += c
            steps += st
            turns += 1
            if not m.get("stopped") and (m.get("answer") or m.get("html_chars")):
                ok_turns += 1
            if ts >= since:
                d = per_day.setdefault(_day(ts), {"date": _day(ts), "cost": 0.0, "turns": 0})
                d["cost"] = round(d["cost"] + c, 4)
                d["turns"] += 1
            mode = m.get("mode") or "auto"
            by_mode[mode] = by_mode.get(mode, 0) + 1
            for tl in (m.get("tools") or []):
                if tl:
                    tools[str(tl)] = tools.get(str(tl), 0) + 1
            recent.append({"t": ts, "goal": b["title"], "thread": b["id"],
                           "cost": round(c, 3), "steps": st, "mode": mode,
                           "ok": not m.get("stopped"), "answer": str(m.get("answer") or "")[:60]})

    for r in _scan_runs(seen):
        cost += r["cost"]
        steps += r["steps"]
        turns += 1
        if r["ok"]:
            ok_turns += 1
        if r["ts"] >= since:
            d = per_day.setdefault(_day(r["ts"]), {"date": _day(r["ts"]), "cost": 0.0, "turns": 0})
            d["cost"] = round(d["cost"] + r["cost"], 4)
            d["turns"] += 1
        by_mode[r["mode"]] = by_mode.get(r["mode"], 0) + 1
        recent.append({"t": r["ts"], "goal": r["goal"] or "（装配节点）", "thread": "",
                       "cost": round(r["cost"], 3), "steps": r["steps"],
                       "mode": r["mode"], "ok": r["ok"], "answer": ""})

    # 补齐没有花费的日子 —— 前端画柱状图时空白日也要有位置
    series = []
    today = time.time()
    for i in range(days - 1, -1, -1):
        key = _day(today - i * 86400)
        got = per_day.get(key) or {"cost": 0.0, "turns": 0}
        series.append({"date": key, "cost": round(float(got["cost"]), 4),
                       "turns": int(got["turns"])})

    recent.sort(key=lambda x: -(x["t"] or 0))
    top_tools = sorted(tools.items(), key=lambda kv: -kv[1])[:10]
    return {
        "ok": True,
        "days": days,
        "total": {
            "cost": round(cost, 3),
            "turns": turns,
            "steps": steps,
            "threads": len({b["id"] for b in _th.list_threads(q="", limit=10 ** 6,
                                                             include_archived=True)}),
            "messages": (_th.stats().get("messages") or 0),
            "ok_turns": ok_turns,
            "avg_cost": round(cost / turns, 3) if turns else 0.0,
            "avg_steps": round(steps / turns, 1) if turns else 0.0,
            "window_cost": round(sum(x["cost"] for x in series), 3),
        },
        "by_day": series,
        "by_mode": [{"mode": k, "turns": v} for k, v in
                     sorted(by_mode.items(), key=lambda kv: -kv[1])],
        "tools": [{"name": k, "n": v} for k, v in top_tools],
        "recent": recent[:20],
    }
