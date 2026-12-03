# -*- coding: utf-8 -*-
"""Agent 会话日志（第 78 批）—— 借鉴 DeepSeek Harness 的 append-only 事件流。

DeepSeek 的做法：模型看到的一切都写进同一份日志（turn/start、step/start、
assistant/message、tool/call、tool/result、turn/end），恢复/回放/分叉都靠它。

我们这里做轻量版：
  · append-only，每条事件带序号、时间、阶段
  · 可导出 JSON 供前端时间线展示 / 事后回放
  · sticky 停止原因：一旦 max_tokens / blocked 触发，后续正常步不能覆盖
"""
from __future__ import annotations

import json
import os
import time
from typing import Any


class Session:
    def __init__(self, goal: str = "", path: str = ""):
        self.goal = goal
        self.events: list[dict] = []
        self._seq = 0
        self._stop: dict | None = None       # sticky 停止原因
        # 第 79 批：给路径就每条事件都落盘（tmp+replace 原子替换），
        # 前端据此轮询看"正在调哪个工具"—— 否则 80 秒里只有一个转圈。
        self.path = path

    def append(self, kind: str, **data: Any) -> dict:
        self._seq += 1
        ev = {"seq": self._seq, "t": round(time.time(), 3),
              "kind": kind, **data}
        self.events.append(ev)
        self._flush()
        return ev

    def _flush(self) -> None:
        if not self.path:
            return
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"goal": self.goal, "events": self.events,
                           "stop": self._stop}, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except Exception:
            pass     # 日志写不进去不能拖垮任务本身

    def stop_with(self, reason: str, **data: Any) -> None:
        """sticky：第一次设置的停止原因保留，不被后续覆盖。

        注意：**不能**用 `reason=` 作为关键字传（会与本参数撞名，
        实测直接 TypeError 把整个请求打成 500）。补充说明走其它字段名。
        """
        if self._stop is None:
            self._stop = {"reason": reason, **data}
            self.append("agent/stop", reason=reason, **data)

    @property
    def stopped(self) -> dict | None:
        return self._stop

    def timeline(self, limit: int | None = None) -> list[dict]:
        evs = self.events if limit is None else self.events[-limit:]
        # 前端要用的字段都带上：只给 kind 的话，事件流里看不出"调了哪个工具"
        # （P3 的工作流节点用 action，P4 的助手面板用 tool/choice）。
        cols = ("tool", "choice", "chars", "cached", "fallback", "blocked", "turn", "ms", "args")
        out = []
        for e in evs:
            item = {"seq": e["seq"], "t": e.get("t"), "kind": e["kind"],
                    "action": e.get("tool") or e.get("name") or "",
                    "ok": e.get("ok"), "reason": e.get("reason")}
            for k in cols:
                if k in e:
                    item[k] = e[k]
            out.append(item)
        return out

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"goal": self.goal, "events": self.events,
                       "stop": self._stop}, f, ensure_ascii=False, indent=1)

    @classmethod
    def load(cls, path: str) -> "Session":
        d = json.load(open(path, encoding="utf-8"))
        s = cls(d.get("goal") or "")
        s.events = d.get("events") or []
        s._seq = max((e.get("seq") or 0) for e in s.events) if s.events else 0
        s._stop = d.get("stop")
        return s

    @classmethod
    def open(cls, path: str, goal: str = "") -> "Session":
        """有旧日志就接着写（续跑），没有就新建。"""
        if path and os.path.isfile(path):
            try:
                s = cls.load(path)
                s.path = path
                if goal:
                    s.goal = goal
                return s
            except Exception:
                pass
        return cls(goal, path=path)
