# -*- coding: utf-8 -*-
"""组件生成长记忆（Component Memory）

目标（用户原话）：让 **AI 自主开发组件、设计组件**，而且用完还能沉淀。

现状缺口
--------
`agent_assembler` 的 `generate` 轨道只是**提示词里的一句话**：
AI 在轮2 现场设计一个原创组件 → 写进 HTML → 装配结束就**丢了**。
下次同样的用途又要重新设计，且质量不稳定（同题两次差别大）。

这里补三件事
------------
1. **收编**：把装配结果里属于"原创组件"的那段 section 切出来，存进 `components_generated.json`
   （按 用途标签 + 结构指纹 去重，记录命中次数）。
2. **复用**：装配轮1 的组件目录里，把历史原创组件也列进去（标注「原创沉淀」），
   让 AI 可以像用库组件一样用它 —— 这是"越用越会"的最小闭环。
3. **质检**：入库前跑结构体检（section 数 / 颜色数 / 尺寸 / 微信兼容），
   不合格的不入库（避免把坏组件沉淀成资产）。

存储
----
`data/components_generated.json`：{ "<key>": {...,"html": "...", "hits": n} }
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time

from config import DATA_DIR

STORE = os.path.join(str(DATA_DIR), "components_generated.json")
MAX_KEEP = 400          # 上限，超过按"最近使用"淘汰，防止无限膨胀


def _load() -> dict:
    if not os.path.exists(STORE):
        return {}
    try:
        with open(STORE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(d: dict):
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STORE)


# ── 结构指纹 ────────────────────────────────────────────────
def _shape_sig(html: str) -> str:
    """结构指纹：section 数 + 视觉特征组合 + 颜色集合（不含具体文字）

    用于判断"这个组件是不是已经收过类似的"，而不是逐字节比对
    （同一次装配的文字会变，但骨架相同）。
    """
    secs = len(re.findall(r"<section\b", html, re.I))
    feats = sorted({
        f for f, pat in (
            ("bg", r"background\s*:"),
            ("grad", r"linear-gradient|radial-gradient"),
            ("radius", r"border-radius"),
            ("shadow", r"box-shadow"),
            ("border", r"border(?:-top|-bottom|-left|-right)?\s*:"),
            ("flex", r"display\s*:\s*flex"),
            ("grid", r"display\s*:\s*grid"),
        ) if re.search(pat, html, re.I)
    })
    cols = sorted({c.upper() for c in re.findall(r"#([0-9A-Fa-f]{6})\b", html)})
    raw = f"{secs}|{','.join(feats)}|{','.join(cols)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


# ── 入库质检 ────────────────────────────────────────────────
def _audit(html: str) -> tuple:
    """返回 (通过?, 原因)。不合格的组件不进库。"""
    if not html or "<section" not in html.lower():
        return False, "无 section"
    opens = len(re.findall(r"<section\b", html, re.I))
    closes = len(re.findall(r"</section\s*>", html, re.I))
    if opens != closes:
        return False, f"section 未闭合({opens}/{closes})"
    if opens > 40:
        return False, f"section 过多({opens})"
    if re.search(r"<div[\s>]", html, re.I):
        return False, "含 div（微信会丢样式）"
    if re.search(r"<style[\s>]|class=", html, re.I):
        return False, "含 style 标签或 class"
    txt = re.sub(r"<[^>]+>", "", html).strip()
    if len(txt) < 4:
        return False, "无文字内容"
    cols = {c.upper() for c in re.findall(r"#([0-9A-Fa-f]{6})\b", html)}
    if len(cols) > 12:
        return False, f"颜色过多({len(cols)})，像整篇文章而不是一个组件"
    return True, "ok"


def save_component(html: str, theme: str, purpose: str, tags: list | None = None) -> dict | None:
    """收编一个原创组件。同一骨架已存在 → 只增加 hits，不重复存。"""
    html = (html or "").strip()
    ok, why = _audit(html)
    if not ok:
        return None
    sig = _shape_sig(html)
    d = _load()
    now = time.time()
    for key, item in d.items():
        if item.get("sig") == sig and item.get("theme") == theme:
            item["hits"] = int(item.get("hits") or 1) + 1
            item["updated_at"] = now
            _save(d)
            return item
    key = f"{theme}-{sig}"
    item = {
        "key": key,
        "sig": sig,
        "theme": theme,
        "purpose": (purpose or "").strip()[:120],
        "tags": [t for t in (tags or []) if t][:8],
        "html": html,
        "sections": len(re.findall(r"<section\b", html, re.I)),
        "chars": len(re.sub(r"<[^>]+>", "", html)),
        "hits": 1,
        "created_at": now,
        "updated_at": now,
    }
    d[key] = item
    if len(d) > MAX_KEEP:
        for k in sorted(d, key=lambda x: d[x].get("updated_at") or 0)[: len(d) - MAX_KEEP]:
            d.pop(k, None)
    _save(d)
    return item


def list_for_theme(theme: str, limit: int = 8) -> list:
    """该主题下历史沉淀的原创组件（按命中次数 + 新鲜度排序）"""
    d = _load()
    items = [v for v in d.values() if v.get("theme") == theme]
    items.sort(key=lambda x: (int(x.get("hits") or 1), x.get("updated_at") or 0), reverse=True)
    return items[:limit]


def menu_text(theme: str, limit: int = 6) -> str:
    """给轮1 看的「历史原创组件」清单（AI 可以像库组件一样选它）"""
    items = list_for_theme(theme, limit)
    if not items:
        return ""
    lines = []
    for it in items:
        p = (it.get("purpose") or "").replace("\n", " ")[:60]
        lines.append(f"- 原创沉淀·{it['key'][-6:]}（用过 {it.get('hits')} 次）：{p}")
    return "\n".join(lines)


def stats() -> dict:
    d = _load()
    by_theme = {}
    for v in d.values():
        by_theme[v.get("theme") or "?"] = by_theme.get(v.get("theme") or "?", 0) + 1
    return {"total": len(d), "by_theme": by_theme}


# ── 从装配结果里切出「原创组件」段落 ──────────────────────────
def split_generated(html: str, plan_sections: list) -> list:
    """按规划里的 generate 块，从装配结果里切出对应的顶层 section 串。

    做法：把 HTML 切成顶层 section 列表，再按"顺序 + 内容相似度"对上
    plan 里的 generate 项（AI 基本按规划顺序输出，用文本重合度兜底）。
    """
    tops = _top_sections(html)
    if not tops:
        return []
    gens = [p for p in (plan_sections or []) if str(p.get("source") or "") == "generate"]
    if not gens:
        return []
    out = []
    used = set()
    for g in gens:
        purpose = str(g.get("purpose") or "")
        design = str(g.get("design") or "")
        probe = _norm(purpose + design)
        best_i, best_score = -1, 0.0
        for i, sec in enumerate(tops):
            if i in used:
                continue
            txt = _norm(re.sub(r"<[^>]+>", "", sec))
            if not txt:
                continue
            score = _overlap(probe, txt)
            if score > best_score:
                best_score, best_i = score, i
        if best_i >= 0 and best_score > 0.04:
            used.add(best_i)
            out.append({"html": tops[best_i], "purpose": purpose, "design": design})
    return out


def _top_sections(html: str) -> list:
    """切出顶层 section（按深度扫描，返回每个顶层块的完整 HTML）"""
    out, depth, start = [], 0, None
    for m in re.finditer(r"<(/?)section\b[^>]*>", html, re.I):
        if m.group(1) == "/":
            depth -= 1
            if depth == 0 and start is not None:
                out.append(html[start:m.end()])
                start = None
        else:
            if depth == 0:
                start = m.start()
            depth += 1
    if start is not None:
        out.append(html[start:])
    return out


def _norm(s: str) -> str:
    return re.sub(r"[\s，。、；：！？…—·“”‘’（）()《》\"'*#\-｜|]", "", s or "")


def _overlap(a: str, b: str) -> float:
    """a 的字符 bigram 有多少出现在 b 里（0~1）"""
    if len(a) < 2 or len(b) < 2:
        return 0.0
    ba = {a[i:i + 2] for i in range(len(a) - 1)}
    bb = {b[i:i + 2] for i in range(len(b) - 1)}
    return len(ba & bb) / len(ba)