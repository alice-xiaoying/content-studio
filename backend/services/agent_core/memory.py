# -*- coding: utf-8 -*-
"""Agent 记忆（第 77 批 P2）—— 短期任务状态 + 长期经验。

借鉴 CowAgent 的 MemoryManager：
  · 短期：当前任务的状态（原文、plan、html、设计状态、工具结果）
  · 长期：跨任务经验（哪种改法有效、什么主题用什么皮肤），落 data/ 下
  · 时间衰减：30 天半衰期，旧经验权重自动降低
  · 只记"判断"不记"正文" —— 省 token，也避免把用户内容写进记忆库

长期记忆文件：data/agent_memory.json（升级不覆盖区）
"""
from __future__ import annotations

import json
import math
import os
import time

def _default_path() -> str:
    """跟着 config.DATA_DIR 走（支持 CS_DATA_DIR 覆盖 / 绿色版换盘）。

    以前硬编码 D:\\content-studio\\data\\agent_memory.json：换机器、装到别的盘、
    或者用绿色版启动，记忆会**静默丢失**（文件写不到，_load 静默返回空）。
    """
    try:
        from config import DATA_DIR          # noqa: PLC0415
        return os.path.join(str(DATA_DIR), "agent_memory.json")
    except Exception:
        here = os.path.abspath(__file__)
        base = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.dirname(here))))
        return os.path.join(base, "data", "agent_memory.json")


DATA = _default_path()
HALF_LIFE_DAYS = 30.0


class TaskMemory:
    """短期：一次任务内的状态。Agent 每次观察都从这里取。"""

    def __init__(self, goal: str = ""):
        self.goal = goal
        self.state: dict = {}
        self.tool_history: list[dict] = []
        self.trace: list[dict] = []

    def set(self, k: str, v) -> None:
        self.state[k] = v

    def get(self, k: str, default=None):
        return self.state.get(k, default)

    def record_tool(self, name: str, args: dict, result: dict) -> None:
        self.tool_history.append({
            "name": name,
            "args_hash": _hash_args(args),
            "ok": bool(result.get("ok", True)),
            "t": time.time(),
        })
        if len(self.tool_history) > 200:
            self.tool_history = self.tool_history[-200:]

    def record_step(self, turn: int, thought: str, action: str, result: str) -> None:
        self.trace.append({"turn": turn, "thought": str(thought)[:160],
                           "action": action, "result": str(result)[:300]})

    def summary(self, limit: int = 6) -> str:
        """给模型看的压缩摘要 —— 不喂全部历史，省钱。"""
        lines = [f"任务：{self.goal}"]
        # 从零写一篇时，模型必须知道正文写到哪了（只报字数，不重复正文）
        _art = (self.state.get("article") or "")
        _stage = []
        if _art:
            _stage.append(f"正文 {len(_art)} 字")
            if self.state.get("article_title"):
                _stage.append(f"标题「{self.state['article_title']}」")
        if self.state.get("raw_plan"):
            _stage.append("结构 ✓")
        if self.state.get("html"):
            _stage.append("HTML ✓")
        if self.state.get("_saved"):
            _stage.append("已入库")
        if self.state.get("picked_images"):
            _stage.append(f"确认配图 {len(self.state['picked_images'])} 张")
        if _stage:
            lines.append("  进度：" + " · ".join(_stage))
        for k in ("sections", "fidelity", "font_sizes", "design"):
            if k in self.state:
                lines.append(f"  {k}: {str(self.state[k])[:80]}")
        recent = self.trace[-limit:]
        if recent:
            lines.append("最近步骤：")
            for t in recent:
                lines.append(f"  #{t['turn']} {t['action']} → {t['result'][:70]}")
        return "\n".join(lines)

    def snapshot(self) -> dict:
        """可落盘的检查点：断线/超时/崩了之后能接着跑（见 loop.resume）。"""
        keep = dict(self.state)
        return {"goal": self.goal, "state": keep,
                "trace": self.trace[-40:],
                "tool_history": self.tool_history[-40:]}

    @classmethod
    def from_snapshot(cls, d: dict) -> "TaskMemory":
        m = cls(d.get("goal") or "")
        m.state = dict(d.get("state") or {})
        m.trace = list(d.get("trace") or [])
        m.tool_history = list(d.get("tool_history") or [])
        return m


def _hash_args(args: dict) -> str:
    import hashlib
    s = json.dumps(args or {}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.md5(s.encode()).hexdigest()[:8]


class LongMemory:
    """长期：跨任务经验。只存结构化判断，不存正文。"""

    def __init__(self, path: str = DATA):
        self.path = path
        self.items: list[dict] = []
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self.path):
            return
        try:
            self.items = json.load(open(self.path, encoding="utf-8")) or []
        except Exception:
            self.items = []

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.items[-500:], f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    def remember(self, kind: str, key: str, value, *, score: float = 1.0) -> None:
        """记一条经验。同 key 覆盖，避免越堆越多。"""
        now = time.time()
        for it in self.items:
            if it.get("kind") == kind and it.get("key") == key:
                it.update(value=value, score=score, t=now,
                          hits=it.get("hits", 0) + 1)
                self.save()
                return
        self.items.append({"kind": kind, "key": key, "value": value,
                           "score": score, "t": now, "hits": 1})
        self.save()

    def recall(self, kind: str, key: str = "", top: int = 3) -> list[dict]:
        now = time.time()
        out = []
        for it in self.items:
            if it.get("kind") != kind:
                continue
            age_days = (now - float(it.get("t") or now)) / 86400
            decay = math.pow(0.5, age_days / HALF_LIFE_DAYS)
            hit_boost = min(1.5, 1.0 + 0.1 * int(it.get("hits") or 0))
            if key and key not in str(it.get("key") or ""):
                continue
            out.append((decay * hit_boost * float(it.get("score") or 1), it))
        out.sort(key=lambda x: -x[0])
        return [it for _, it in out[:top]]

    def prompt_hint(self, kind: str = "layout", *, limit: int = 3,
                    budget: int = 300) -> str:
        """把长期记忆压成几行提示，直接拼进观察里。

        kind 可以是单个，也可以传列表（"跑过什么 + 用户偏好"一起给）。
        以前只喂 layout，而 layout 只有渐进迭代才写 —— 等于模型什么都看不到。
        """
        kinds = [kind] if isinstance(kind, str) else list(kind)
        lines: list[str] = []
        used = 0
        for k in kinds:
            hits = self.recall(k, top=limit)
            if not hits:
                continue
            head = {"layout": "排版经验", "fact": "已知事实",
                    "pref": "用户偏好", "run": "上次做过"}.get(k, k)
            block = []
            for h in hits:
                k, v = str(h.get("key") or ""), h.get("value")
                if isinstance(v, dict):
                    # 结构化经验（版式：chapter/fidelity…）转成人话，别把 dict repr 塞给模型
                    v = "、".join(f"{kk} {vv}" for kk, vv in list(v.items())[:4]
                                  if vv not in (None, ""))
                v = str(v or "")
                # key 是 value 的前缀时不重复念两遍（事实类记忆常这样）
                text = f"  · {v}" if (not k or v.startswith(k)) else f"  · {k}: {v}"
                text = text[:100]
                if used + len(text) > budget:
                    break
                block.append(text)
                used += len(text)
            if block:
                lines.append(f"{head}：")
                lines.extend(block)
        return "\n".join(lines)

    # ── 事实 / 偏好（第 80 批：能被人话讲出来的那部分）───────────
    def remember_fact(self, text: str, *, kind: str = "fact",
                      key: str = "") -> None:
        """记一条稳定事实（"公众号偏暗色""标题习惯用三段式"）。

        与 run 记录的区别：run 是流水账（自动写），fact 是**下次该遵守的**。
        """
        t = (text or "").strip()
        if len(t) < 4:
            return
        self.remember(kind, (key or t)[:40], t[:200], score=1.2)

    def facts(self, n: int = 20) -> list[dict]:
        out = []
        for k in ("fact", "pref"):
            out.extend(self.recall(k, top=n))
        out.sort(key=lambda x: -float(x.get("t") or 0))
        return out[:n]

    def forget(self, kind: str, key: str = "") -> int:
        """删掉一条记忆。key 为空时删该 kind 的全部（谨慎用）。"""
        n = 0
        keep = []
        for it in self.items:
            hit = it.get("kind") == kind and (not key or it.get("key") == key)
            if hit:
                n += 1
            else:
                keep.append(it)
        if n:
            self.items = keep
            self.save()
        return n

    # ── 跨任务：跑过什么、栽在哪（第 79 批）─────────────────────
    def remember_run(self, goal: str, *, mode: str, steps: int, cost: float,
                     ok: bool, tools: list[str] | None = None,
                     error: str = "") -> None:
        """一次任务一行。只存判断，不存正文 —— 省空间也避免把用户内容写进记忆。"""
        self.items.append({
            "kind": "run", "key": (goal or "")[:40],
            "value": {"mode": mode, "steps": steps, "cost": round(cost, 3),
                      "ok": bool(ok), "tools": (tools or [])[:8],
                      "error": (error or "")[:120]},
            "score": 1.0, "t": time.time(), "hits": 1})
        self.save()

    def recent_runs(self, n: int = 3) -> list[dict]:
        runs = [it for it in self.items if it.get("kind") == "run"]
        runs.sort(key=lambda x: -float(x.get("t") or 0))
        return runs[:n]
