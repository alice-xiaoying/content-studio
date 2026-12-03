# -*- coding: utf-8 -*-
"""模板套用（确定性填充）

为什么重写这一层
----------------
旧实现是把"模板 HTML + 文章"整坨丢给 AI，让它"只替换文字、保留样式"。
实测这是**结构性错误**：模型一定会重写整份 HTML，于是样式丢、结构变、图片丢、
长模板被截断（30000 字符上限）—— 用户的原话是"文字套用得并不好"。

正确做法（本模块）：
    模板 → 编译器解析成树 → 取**文字槽位**（每个自带文字的节点 = 一个可填位置）
         → AI 只做一件事：把文章段落**映射到槽位编号**（返回 JSON，绝不碰 HTML）
         → 代码按映射写入 → 用原 token 渲染
于是：结构、样式、图片、父子关系 **一个字符都不动**，只有 `x`（文本）被替换。

溢出与空位
----------
真实模板的正文位是固定的（一篇推送就 8~12 个）。文章更长时不能丢内容：
把多出的段落**克隆一个正文槽位的节点**（同款样式）依次插在它后面，
并在返回里如实标注 `appended` —— 这是"排版不变、内容不丢"的唯一诚实做法。

槽位分类（保护位）
------------------
`sign` 署名行（出品/资料来源/责编/指导/文案/摄影/视觉…）、`tiny` 单字碎片（"。"/"1"）、
纯日期数字 —— 默认不让 AI 改（改了就是把人家的署名换成你的）。
"""
from __future__ import annotations

import inspect
import json
import re

from .layout_compiler import compile_article, render
from .layout_compiler.tree import text_slots

# 署名/版权行特征（这些位置属于模板作者，不该被替换）
_SIGN_PAT = re.compile(
    r"(出品|资料来源|文案|摄影|视觉|责编|指导|编辑|排版|审核|监制|校对|图片|来源)"
    r"|(\bI\b\s*[\u4e00-\u9fa5])", re.I)
_NUMERIC = re.compile(r"^[\s\d\.\-—:：/年月日第期版]+$")


def _classify(slot: dict) -> str:
    txt = (slot.get("text") or "").strip()
    n = slot.get("chars") or len(txt)
    if n <= 2:
        return "tiny"
    if _SIGN_PAT.search(txt):
        return "sign"
    if _NUMERIC.match(txt):
        return "meta"
    # 短标题（"精彩比赛"/"赛事安排"）——可换，但 AI 更容易乱填，单独标出来
    if n <= 6:
        return "heading"
    return "body"


def analyze(template_html: str) -> dict:
    """模板 → {skeleton, slots:[{i,path,tag,chars,text,kind}], fillable:[i...]}"""
    sk = compile_article(template_html)
    raw = text_slots(sk["tree"])
    slots = []
    for i, s in enumerate(raw):
        kind = _classify(s)
        slots.append({"i": i, "path": list(s["path"]), "tag": s["tag"],
                      "chars": s["chars"], "text": s["text"], "kind": kind})
    fillable = [s["i"] for s in slots if s["kind"] in ("body", "heading")]
    return {"skeleton": sk, "slots": slots, "fillable": fillable}


def _node_at(tree: dict, path) -> dict | None:
    """按 text_slots 的 path 取节点。

    ⚠️ text_slots 用 `walk([tree])` 遍历，根节点自己是 path=(0,)——
    也就是 path 以"[tree] 这个虚拟列表"为根，首元素恒为 0。
    直接拿 path 逐级下钻会多走一层（实测：parent 永远找不到，溢出段落静默丢失）。
    """
    n = tree
    for idx in list(path)[1:]:
        kids = n.get("c") or []
        if idx >= len(kids):
            return None
        n = kids[idx]
    return n


def _parent_at(tree: dict, path):
    """返回 (父节点, 在父里的下标)；根节点没有父，返回 (None, None)"""
    if not path or len(list(path)) < 2:
        return None, None
    parent = _node_at(tree, list(path[:-1]))
    return (parent, path[-1]) if parent is not None else (None, None)


def _set_text(tree: dict, path, text: str) -> bool:
    n = _node_at(tree, path)
    if n is None:
        return False
    n["x"] = text
    return True


def _append_after(tree: dict, path, text: str) -> bool:
    """在 path 之后插入一个同款节点（克隆样式/标签，只换文字），用于承接溢出的段落"""
    parent, idx = _parent_at(tree, path)
    if parent is None:
        return False
    src = _node_at(tree, path)
    if src is None:
        return False
    clone = {k: v for k, v in src.items() if k in ("t", "a", "s")}
    clone["x"] = text
    kids = parent.setdefault("c", [])
    kids.insert(idx + 1, clone)
    return True


_BLOCK_TAG = re.compile(r"(?i)</?(p|div|section|br|li|tr|h[1-6]|blockquote|article|figure)[^>]*>")


def normalize_article(text: str) -> str:
    """把「文章」统一成纯文本段落（

 分隔）

    为什么必须有：调用方可能直接把**整篇 HTML** 当文章丢进来（工作流里 write 节点
    产出的可能是 HTML；用户也可能粘一段源码）。若只做 `re.sub("<[^>]+>","")`，
    页面里的 <script> 内容会变成"正文"，模型会拿到 `try{var ua=navigator...` 这种鬼东西，
    填充结果看着成功、实际一个字都不是文章。实测即如此。
    """
    t = text or ""
    if "<" not in t:
        return t.strip()
    t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", t)
    t = re.sub(r"(?is)<!--.*?-->", " ", t)
    t = _BLOCK_TAG.sub("\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    lines = [re.sub(r"[ \t\u3000]+", " ", ln).strip() for ln in t.split("\n")]
    parts = [ln for ln in lines if ln]
    return "\n\n".join(parts)


def build_prompt(slots: list, article: str, limit_slots: int = 90) -> tuple[str, str]:
    """给模型的槽位清单 + 文章；要求只回 JSON 映射"""
    fillable = [s for s in slots if s["kind"] in ("body", "heading")][:limit_slots]
    lines = []
    for s in fillable:
        t = (s["text"] or "").replace("\n", " ")[:70]
        lines.append(f'{{"i":{s["i"]},"tag":"{s["tag"]}","chars":{s["chars"]},"kind":"{s["kind"]}","text":{json.dumps(t, ensure_ascii=False)}}}')
    system = (
        "你是公众号排版套用助手。用户给一份**已排好版**的模板（只给你它每个文字位的编号和当前文字），"
        "以及一篇新文章。你的任务只有一个：把新文章的内容**分配到这些文字位上**。\n"
        "硬性规则：\n"
        "1. 只能使用给定的编号 i，不要发明新编号；\n"
        "2. text 必须是**纯文本**（禁止任何 HTML 标签、禁止换行符、禁止加引号说明）；\n"
        "3. 必须按文章顺序填，保持内容完整，不要写「示例」「此处填…」这类占位；\n"
        "4. 一个位只放一段话，长度接近该位的 chars（±80%），长了就截到语义完整处；\n"
        "5. kind=heading 的位用来放小标题（4~10 字），kind=body 的位放正文段落；\n"
        "6. 宁可少填几个位，也不要把一句话拆碎或把不相干内容硬塞；\n"
        "7. 只输出 JSON：{\"assignments\":[{\"i\":0,\"text\":\"...\"}],\"note\":\"\"}\n"
    )
    user = ("模板文字位（按视觉顺序）：\n" + "\n".join(lines)
            + "\n\n新文章内容：\n" + (article or "")[:6000])
    return system, user


def apply_assignments(sk: dict, slots: list, assignments: list,
                      append_overflow: bool = True) -> dict:
    """按映射写入；多出的段落克隆同款节点追加"""
    by_i = {s["i"]: s for s in slots}
    tree = sk["tree"]
    filled, rejected = [], []
    overflow_paras: list[str] = []
    last_body_path = None

    for a in assignments or []:
        try:
            i = int(a.get("i"))
        except Exception:
            continue
        s = by_i.get(i)
        if not s:
            rejected.append({"i": a.get("i"), "why": "编号不存在"})
            continue
        if s["kind"] not in ("body", "heading"):
            rejected.append({"i": i, "why": f"{s['kind']} 位受保护"})
            continue
        text = str(a.get("text") or "").strip()
        if not text:
            continue
        # 模型偶尔仍会夹 HTML：一律剥标签，避免把模板结构写坏
        text = re.sub(r"<[^>]+>", "", text).strip()
        # 一个位放多段 → 第一段进原位，其余排队溢出（不丢内容）
        paras = [p.strip() for p in re.split(r"\n{2,}|\r?\n", text) if p.strip()]
        if not paras:
            continue
        _set_text(tree, s["path"], paras[0])
        filled.append(i)
        if s["kind"] == "body":
            last_body_path = s["path"]
        overflow_paras.extend(paras[1:])

    appended = 0
    if append_overflow and overflow_paras and last_body_path:
        # 倒序插在同一个锚点后（保证最终顺序与文章一致）
        anchor = list(last_body_path)
        for p in reversed(overflow_paras):
            if _append_after(tree, anchor, p):
                appended += 1

    return {"filled": filled, "rejected": rejected,
            "appended": appended, "overflow_left": 0 if appended else len(overflow_paras)}


def coverage(article: str, sk: dict) -> dict:
    """验收：文章字符有多少真的进了结果（防止"看着成了但内容丢了一半"）

    ⚠️ 传进来的 article 可能是**整篇 HTML**（工作流就是把 HTML 丢进来的）。
    不先剥标签的话，切出来的 12 字片段全是 `<section style=...` 这种，
    覆盖率会假低到 0.002 —— 看着像"一个字都没填进去"。
    """
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", article or "")
    raw = re.sub(r"<[^>]+>", " ", raw)
    art = re.sub(r"\s+", "", raw)
    out = re.sub(r"<[^>]+>", "", render(sk))
    out = re.sub(r"\s+", "", out)
    if not art:
        return {"article_chars": 0, "placed_ratio": None}
    # 逐段命中：文章按句切成 12 字片段，看有多少片段出现在结果里
    segs = [art[i:i + 12] for i in range(0, len(art), 12)]
    hit = sum(1 for s in segs if s and s in out)
    return {"article_chars": len(art), "segments": len(segs), "hit": hit,
            "placed_ratio": round(hit / max(1, len(segs)), 3)}


async def run(template_html: str, article: str, ai_json,
              append_overflow: bool = True) -> dict:
    """主入口。ai_json(system, user) -> 文本（同步或 async 均可）

    ⚠️ `ai_json` 在路由里是 `async def`（要 await AiService.chat_deepseek）。
    本函数早期是同步的，直接 `raw = ai_json(...)` 拿到的是 **coroutine 对象**，
    后面 `re.search(..., raw)` 立刻 TypeError —— 整个 exact 通路永远降级，
    面板上却只说"已降级为 AI 重写"，看不出真正原因。
    这里统一 `inspect.isawaitable` 兼容，两种回调都能用。
    """
    an = analyze(template_html)
    article = normalize_article(article)   # 传进来可能是 HTML，先取正文
    system, user = build_prompt(an["slots"], article)
    raw = ai_json(system, user) if ai_json else ""
    if inspect.isawaitable(raw):
        raw = await raw
    raw = raw or ""
    assignments = []
    note = ""
    if raw:
        m = re.search(r"\{[\s\S]*\}", raw)
        if m:
            try:
                parsed = json.loads(m.group(0))
                assignments = parsed.get("assignments") or []
                note = str(parsed.get("note") or "")[:200]
            except Exception:
                assignments = []
    res = apply_assignments(an["skeleton"], an["slots"], assignments, append_overflow)
    ok = bool(res["filled"])
    # 失败时**不回**未填充的模板 HTML：回一份"原样模板"会被调用方当成套用结果，
    # 用户看到"成功但文字没变"，比直接报错更难查。
    html = render(an["skeleton"]) if ok else ""
    cov = coverage(article, an["skeleton"]) if ok else {"article_chars": 0, "placed_ratio": None}
    return {
        "html": html,
        "method": "exact" if ok else "failed",
        "slots_total": len(an["slots"]),
        "slots_fillable": len(an["fillable"]),
        "slots_filled": len(res["filled"]),
        "appended": res["appended"],
        "rejected": res["rejected"][:10],
        "coverage": cov,
        "note": note,
        "warnings": ([] if ok else ["模型没有返回可用的槽位映射"]),
    }
