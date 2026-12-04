# -*- coding: utf-8 -*-
"""会话线程（第 80 批）—— 对话落盘，刷新页面 / 重启电脑都还在。

## 为什么要有这一层

第 79 批把 Agent 装进了产品，但**对话本身没有落盘**：
- 前端 `messages` 是内存里的 `ref`，刷新即失忆；
- 每次发送都新开一个 `data/agent_runs/<ts>/` 目录，同一次对话的多轮散在不同目录里，串不起来；
- 模型每轮只能看到前端传的"最近 8 条"，前端一刷新就归零。

DSH（DeepSeek Harness）的做法可以对照：
- `~/.dsh/sessions/<cwd 编码>/session-<uuid>/session.jsonl`：append-only，逐行 JSON，
  还切成 zstd 帧压缩；头一行是会话元数据（cwd / origin / parentSession / title）。
- 会话事件类型里有 `session/title-llm-request`（自动起标题）、`compaction/summarize/prune/truncate`
  （上下文压缩）、`step/start`、`tool/call`、`approval/asked`……
- 另有 `workspace.json` 注册表 + `dsh-session-archive` 归档目录。

我们不需要 zstd 分帧（一次对话才几十条消息），但要解决的是同一件事：
**会话要有身份、要能列出来、要能接着聊、要能被压缩、要能在重启后恢复。**

## 存储结构

    data/agent_threads/<id>/thread.json     元数据 + 消息（不含 HTML 正文）
    data/agent_threads/<id>/msg-<n>.html    第 n 条助手消息的成品（大文本单独放）
    data/agent_threads/<id>/thread.json.tmp 原子写的临时文件

id 与 run 目录同构（`YYYYMMDD-HHMMSS`），但目录分开：
`agent_threads/` 是对话，`agent_runs/` 是单次执行（事件流 + 检查点）。
一条 thread 里存多轮，每轮 `run` 字段指回它的事件流目录。

## 压缩

DSH 用 LLM 摘要素压上下文。我们对话短、且用户明确要求省成本，所以：
- 条数 ≤ `KEEP_FULL`（默认 12）时**不压缩**，全部原文给模型；
- 超过时把最早的 `len - KEEP_RECENT` 条压成"规则摘要"（用户原话 + 助手结论各截一段），
  落进 `summary`，并用 `summary_upto` 记住压到第几条 —— 幂等，重复调用不会二次压缩。
- 真需要 LLM 摘要时调 `summarize_with_llm()`，默认不开。
"""
from __future__ import annotations

import json
import os
import re
import time

ROOT = ""   # 见 _resolve_root()：优先用 config.DATA_DIR（支持 CS_DATA_DIR 覆盖/绿色版）


def _resolve_root() -> str:
    """数据目录跟着 config 走 —— 硬编码 D:\\content-studio 换机器就废。"""
    try:
        from config import DATA_DIR          # noqa: PLC0415
        root = os.path.join(str(DATA_DIR), "agent_threads")
    except Exception:
        here = os.path.abspath(__file__)
        base = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.dirname(here))))       # backend/services/agent_core/x.py → 仓库根
        root = os.path.join(base, "data", "agent_threads")
    os.makedirs(root, exist_ok=True)
    return root


ROOT = _resolve_root()

MAX_MESSAGES = 400          # 单会话消息上限，超了从最老的压进摘要
KEEP_FULL = 12              # 不压缩的阈值（条）
KEEP_RECENT = 6             # 压缩后保留原文的最近条数
ID_RE = re.compile(r"^\d{8}-\d{6}$")


def valid_id(tid: str) -> bool:
    """只认时间戳格式 —— 同时挡住路径穿越。"""
    return bool(ID_RE.match(tid or ""))


def _now() -> float:
    return time.time()


def _clip(s, n: int) -> str:
    s = "" if s is None else str(s)
    s = s.strip().replace("\r", "")
    return s if len(s) <= n else s[:n].rstrip() + "…"


def _first_line(s: str, n: int = 40) -> str:
    for line in (s or "").split("\n"):
        line = line.strip().lstrip("#·-* ").strip()
        if line:
            return _clip(line, n)
    return ""


class Thread:
    """一次对话（多轮）。每轮 = 一次 AgentCore.run。"""

    def __init__(self, tid: str, data: dict | None = None):
        self.id = tid
        self.dir = os.path.join(ROOT, tid)
        self.data = data or {
            "id": tid, "title": "", "created": _now(), "updated": _now(),
            "archived": False, "pinned": False,
            "summary": "", "summary_upto": 0,
            "messages": [], "cost": 0.0, "turns": 0,
        }

    # ── 读写 ───────────────────────────────────────────────
    @property
    def path(self) -> str:
        return os.path.join(self.dir, "thread.json")

    @classmethod
    def create(cls, tid: str, title: str = "") -> "Thread":
        t = cls(tid)
        if title:
            t.data["title"] = _clip(title, 60)
        t.save()
        return t

    @classmethod
    def load(cls, tid: str) -> "Thread | None":
        if not valid_id(tid):
            return None
        p = os.path.join(ROOT, tid, "thread.json")
        if not os.path.isfile(p):
            return None
        try:
            d = json.load(open(p, encoding="utf-8"))
        except Exception:
            return None
        d.setdefault("messages", [])
        d.setdefault("summary", "")
        d.setdefault("summary_upto", 0)
        return cls(tid, d)

    @classmethod
    def get_or_create(cls, tid: str, title: str = "") -> "Thread":
        t = cls.load(tid) if tid else None
        if t:
            return t
        return cls.create(tid or time.strftime("%Y%m%d-%H%M%S"), title)

    def save(self) -> None:
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)          # 原子替换，读的人不会读到半个 JSON

    # ── 消息 ───────────────────────────────────────────────
    @property
    def messages(self) -> list[dict]:
        return self.data["messages"]

    def add_user(self, text: str, article: str = "",
                 images: list | None = None,
                 docs: list | None = None) -> dict:
        msg = {"role": "user", "text": _clip(text, 4000), "ts": _now(),
               "article_chars": len(article or "")}
        if images:
            # 只存地址不存图本身；前面几条足够说明"这轮发了什么图"
            msg["images"] = [str(u) for u in images[:6]]
        if docs:
            # 文档正文可能几万字，不进会话文件；只留名字/字数，正文当轮用完即弃
            msg["docs"] = [{"name": str((d or {}).get("name") or "文档")[:80],
                            "chars": int((d or {}).get("chars") or 0)}
                           for d in docs[:6] if isinstance(d, dict)]
        self.messages.append(msg)
        if not self.data.get("title"):
            # 规则起标题（DSH 是单独发一次 LLM 请求；我们省这笔钱，用首句）
            self.data["title"] = _first_line(text) or "新对话"
        self._touch()
        return msg

    def add_assistant(self, *, answer: str = "", html: str = "", run: str = "",
                      cost: float = 0.0, mode: str = "auto", steps: int = 0,
                      tools: list | None = None, error: str = "",
                      stopped: str = "") -> dict:
        n = len(self.messages)
        html_ref = ""
        if html:
            # 成品单独存文件：thread.json 保持小而快，前端要预览再按需拉
            fname = f"msg-{n}.html"
            try:
                os.makedirs(self.dir, exist_ok=True)
                with open(os.path.join(self.dir, fname), "w", encoding="utf-8") as f:
                    f.write(html)
                html_ref = fname
            except Exception:
                html_ref = ""
        msg = {"role": "assistant", "answer": _clip(answer, 6000), "ts": _now(),
               "html_file": html_ref, "html_chars": len(html or ""),
               "run": run or "", "cost": round(float(cost or 0), 4),
               "mode": mode, "steps": int(steps or 0),
               "tools": (tools or [])[:10], "error": _clip(error, 200),
               "stopped": stopped or ""}
        self.messages.append(msg)
        self.data["cost"] = round(float(self.data.get("cost") or 0) + float(cost or 0), 4)
        self.data["turns"] = int(self.data.get("turns") or 0) + 1
        self._touch()
        self.compact()
        return msg

    def upsert_assistant_by_run(self, run: str, **kw) -> dict:
        """续跑（agent-resume）用：同一轮补完就更新，别把一轮记成两条。"""
        html = kw.pop("html", "") or ""
        for i, m in enumerate(self.messages):
            if m.get("role") == "assistant" and m.get("run") == run:
                if html:
                    fname = f"msg-{i}.html"
                    try:
                        os.makedirs(self.dir, exist_ok=True)
                        with open(os.path.join(self.dir, fname), "w", encoding="utf-8") as f:
                            f.write(html)
                        m["html_file"] = fname
                        m["html_chars"] = len(html)
                    except Exception:
                        pass
                for k in ("answer", "cost", "steps", "error", "stopped", "mode"):
                    if k in kw and kw[k] is not None:
                        m[k] = kw[k]
                m["ts"] = _now()
                m["resumed"] = True
                # 续跑只补差额，别把已经记过的花费再加一遍
                old = 0.0
                try:
                    old = float(m.get("cost") or 0)
                except Exception:
                    old = 0.0
                new = float(kw.get("cost") or 0)
                if new > old:
                    self.data["cost"] = round(
                        float(self.data.get("cost") or 0) + (new - old), 4)
                self._touch()
                return m
        return self.add_assistant(html=html, run=run, **kw)

    def msg_html(self, n: int) -> str:
        """按消息下标取成品 HTML（前端点"预览"时才拉）。"""
        if n < 0 or n >= len(self.messages):
            return ""
        f = self.messages[n].get("html_file") or ""
        if not f:
            return ""
        p = os.path.join(self.dir, f)
        try:
            return open(p, encoding="utf-8").read()
        except Exception:
            return ""

    # ── 压缩（对照 DSH 的 compaction）───────────────────────
    def compact(self, force: bool = False) -> bool:
        """把最早的消息压成摘要。幂等：靠 summary_upto 记住压到哪。"""
        msgs = self.messages
        upto = int(self.data.get("summary_upto") or 0)
        pending = len(msgs) - upto
        if pending <= (0 if force else KEEP_FULL):
            return False
        cut = len(msgs) - KEEP_RECENT
        if cut <= upto:
            return False
        lines = [self.data.get("summary")] if self.data.get("summary") else []
        i = upto
        while i < cut:
            m = msgs[i]
            if m.get("role") == "user":
                lines.append(f"· 用户：{_clip(m.get('text'), 120)}")
            else:
                head = _first_line(m.get("answer") or "", 60)
                bits = []
                if head:
                    bits.append(head)
                if m.get("html_chars"):
                    bits.append(f"出了 {m.get('html_chars')} 字成品")
                if m.get("error"):
                    bits.append(f"失败：{_clip(m.get('error'), 40)}")
                if bits:
                    lines.append("· 助手：" + "，".join(bits))
            i += 1
        self.data["summary"] = _clip("\n".join([x for x in lines if x]), 2000)
        self.data["summary_upto"] = cut
        # 消息本身也做硬上限，防止几十轮后 json 无限长
        if len(msgs) > MAX_MESSAGES:
            drop = len(msgs) - MAX_MESSAGES
            self.data["messages"] = msgs[drop:]
            self.data["summary_upto"] = max(0, int(self.data["summary_upto"]) - drop)
        self.save()
        return True

    def context(self, *, recent: int = 6, chars: int = 2200) -> str:
        """给模型看的多轮上下文（摘要 + 最近几轮）。空会话返回空串。"""
        if not self.messages:
            return ""
        parts = []
        if self.data.get("summary"):
            parts.append("【更早的对话摘要】\n" + self.data["summary"])
        tail = self.messages[-recent:]
        if tail:
            lines = ["【最近几轮】"]
            for m in tail:
                if m.get("role") == "user":
                    lines.append("用户：" + _clip(m.get("text"), 220))
                else:
                    body = _clip(m.get("answer") or _first_line(m.get("answer") or ""), 260)
                    if not body and m.get("html_chars"):
                        body = f"（生成了 {m.get('html_chars')} 字成品）"
                    if body:
                        lines.append("你：" + body)
            parts.append("\n".join(lines))
        out = "\n\n".join(parts)
        return out[:chars]

    # ── 元数据 ─────────────────────────────────────────────
    def _touch(self) -> None:
        self.data["updated"] = _now()
        self.save()

    def rename(self, title: str) -> None:
        self.data["title"] = _clip(title, 60) or "未命名对话"
        self._touch()

    def set_pinned(self, on: bool) -> None:
        self.data["pinned"] = bool(on)
        self._touch()

    def archive(self, on: bool = True) -> None:
        self.data["archived"] = bool(on)
        self._touch()

    def delete(self) -> None:
        """整目录删除（含成品 html）。调用方负责二次确认。"""
        import shutil
        if os.path.isdir(self.dir):
            shutil.rmtree(self.dir, ignore_errors=True)

    # ── 列表 / 搜索 ────────────────────────────────────────
    def brief(self) -> dict:
        d = self.data
        return {"id": self.id, "title": d.get("title") or "未命名对话",
                "created": d.get("created"), "updated": d.get("updated"),
                "archived": bool(d.get("archived")), "pinned": bool(d.get("pinned")),
                "messages": len(d.get("messages") or []),
                "turns": d.get("turns") or 0,
                "cost": round(float(d.get("cost") or 0), 3),
                "summary": _clip(d.get("summary"), 120)}


def list_threads(q: str = "", *, limit: int = 60,
                 include_archived: bool = False,
                 only_archived: bool = False) -> list[dict]:
    """按更新时间倒序列会话。q 命中标题、摘要或消息正文。

    include_archived / only_archived 组合出三种视图：
      默认          → 只看进行中
      include=True  → 全部（进行中 + 归档，搜索时可跨归档）
      only=True     → 只看归档（归档页）
    """
    if not os.path.isdir(ROOT):
        return []
    names = [n for n in os.listdir(ROOT) if valid_id(n)]
    out: list[dict] = []
    for n in names:
        t = Thread.load(n)
        if not t:
            continue
        is_archived = bool(t.data.get("archived"))
        if only_archived and not is_archived:
            continue
        if is_archived and not include_archived and not only_archived:
            continue
        b = t.brief()
        if q:
            hay = (b["title"] + " " + (t.data.get("summary") or "") + " " +
                   " ".join(str(m.get("text") or m.get("answer") or "")[:200]
                            for m in t.messages[-40:]))
            if q.lower() not in hay.lower():
                continue
        out.append(b)
    out.sort(key=lambda x: (-1 if x["pinned"] else 0, -(x["updated"] or 0)))
    return out[:limit]


def stats() -> dict:
    """会话总数 / 归档数 / 总花费（给"记忆"页抬头用）。"""
    if not os.path.isdir(ROOT):
        return {"total": 0, "archived": 0, "cost": 0.0, "messages": 0}
    total = archived = messages = 0
    cost = 0.0
    for n in os.listdir(ROOT):
        if not valid_id(n):
            continue
        t = Thread.load(n)
        if not t:
            continue
        total += 1
        if t.data.get("archived"):
            archived += 1
        messages += len(t.messages)
        cost += float(t.data.get("cost") or 0)
    return {"total": total, "archived": archived,
            "messages": messages, "cost": round(cost, 3)}
