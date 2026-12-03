# -*- coding: utf-8 -*-
"""内循环（第 76 批）：让 AI 看产出 → 提修改意见 → 代码执行。

用户的方法论
------------
"AI 一次性写不出那么长那么好的推文模板，只能先做大概框架，再写框架里的内容。
 但它能在一轮对话里循环去看、去对照、去改进 —— 给流程加一个内循环应该能解决问题。"

关键设计（不要改错）
--------------------
AI 擅长**判断**，不擅长**一次性产出长 HTML**。所以内循环里 AI 只做一件事：
看"体检报告 + 结构摘要"，判断哪里还不行，输出**修改建议 JSON**。

哪些交给 AI 判断、哪些交给代码
------------------------------
· 代码算硬指标：字号档数、破图数、保真率、一致性分、章数、图组版式。
· AI 判断软问题：重复感（每章同词同位置）、节奏单调、图文配比失衡、
  组件风格不统一 —— 这些是"看着像 AI 做的"的真正来源。

**AI 不能直接改 HTML、不能改分段、不能改色值** —— 这三条是用户反复强调的
"AI 提议、代码拍板"。改什么由白名单 `ALLOWED` 决定，AI 说了也不执行。

失败策略：AI 调用失败/超时/输出非法 → 返回空建议，用原产出。绝不阻塞主流程。
"""
from __future__ import annotations

import json
import re
import time

ALLOWED = {"ghost", "head_family", "frame", "breath", "sections", "toc_pos"}

PROMPT = """你是公众号排版审查员。看一份产出的"体检报告 + 结构摘要"，找出最像 AI 模板痕迹的问题。

只输出 JSON，格式：
{{"issues":["问题1","问题2"],"changes":{{"字段名":"新值"}}}}

`changes` 只能包含下面这些字段，值必须来自给定选项：
- ghost: 一个≤12字母的英文词（用于封面/章头幽灵大字）。目前每章都用同一个词、同一个位置，
  如果报告里 repeated_head=true，换一个更贴文章主题的词。
- head_family: ghost / tab / hanzi（章节头家族）
- frame: hair / double / mat / offset / board / film / polaroid / sleeve（单图框纸）
- breath: dots / palette / en（章末收气零件）
- toc_pos: none / top

硬规则：
1. **不要建议改章节数、不要改正文、不要改配色、不要写 HTML**。
2. 最多提 2 条 changes；没问题就给空对象（两个花括号中间不写东西）。
3. issues 用中文，每条≤20字，说清"哪里像模板"。

体检报告：
{report}

结构摘要：
{summary}
"""


def _summary(plan: dict) -> str:
    """给 AI 看的结构摘要 —— 只给判断需要的信息，不喂整篇 HTML（太贵）。"""
    out = []
    out.append(f"标题：{plan.get('title') or ''}")
    secs = plan.get("sections") or []
    out.append(f"章节数：{len(secs)}")
    for s in secs:
        types = [b.get("type") for b in (s.get("blocks") or [])]
        pats = [b.get("pattern") for b in (s.get("blocks") or [])
                if b.get("type") == "gallery"]
        out.append(f"  {s.get('no')} {s.get('title')} en={s.get('en') or ''} "
                   f"块={'/'.join(types)} 图组={'/'.join(p for p in pats if p)}")
    return "\n".join(out)


def _report(html: str, rep: dict, plan: dict) -> dict:
    """硬指标由代码算，AI 拿到的就是数，不用它数数。"""
    fs = set(re.findall(r"font-size:\s*([\d.]+)px", html))
    secs = plan.get("sections") or []
    # 章头重复：所有章的英文轨都一样 + 章节数≥3 → 判定重复感强
    ens = [str(s.get("en") or "").strip() for s in secs]
    repeated = len(secs) >= 3 and len(set(x for x in ens if x)) <= 1
    return {
        "章节数": len(secs),
        "字号档数": len(fs),
        "一致性分": rep.get("consistency"),
        "保真率": (rep.get("fidelity") or {}).get("rate"),
        "图组版式": [b.get("pattern") for s in secs for b in (s.get("blocks") or [])
                 if b.get("type") == "gallery"],
        "repeated_head": repeated,
        "破图路径": html.count("/uploads/"),
    }


async def refine(html: str, rep: dict, plan: dict, *, article: str = "",
                 meta: dict | None = None, enabled: bool = True) -> dict:
    """跑一轮审查。返回 {"issues": [...], "changes": {...}}，失败返回空。

    注意：**不在这里改 html/plan** —— 只返回建议，由调用方按白名单决定。
    """
    if not enabled or not html or not plan:
        return {"issues": [], "changes": {}}
    r = _report(html, rep, plan)
    # 硬指标已经全绿且无重复感时不打扰模型（省钱省时）
    if r["字号档数"] <= 6 and not r["破图路径"] and not r["repeated_head"]:
        return {"issues": [], "changes": {}, "skipped": "指标已达标"}

    from services.ai_service import AiService
    user = PROMPT.format(report=json.dumps(r, ensure_ascii=False),
                         summary=_summary(plan))
    t0 = time.monotonic()
    try:
        raw = await AiService.chat_deepseek(
            "你是严格的排版审查员，只输出 JSON，不解释。", user,
            temperature=0.3, timeout=60, deadline=None,
            meta=meta or {}, extra_params={"max_tokens": 2048},
        )
    except Exception as e:
        return {"issues": [], "changes": {}, "error": f"审查调用失败：{e}"}

    try:
        m = re.search(r"\{[\s\S]*\}", raw or "")
        obj = json.loads(m.group(0)) if m else {}
    except Exception:
        return {"issues": [], "changes": {}, "error": "审查返回非法 JSON"}

    changes = {k: v for k, v in (obj.get("changes") or {}).items()
               if k in ALLOWED and isinstance(v, str)}
    issues = [str(x)[:40] for x in (obj.get("issues") or [])][:3]
    return {"issues": issues, "changes": changes,
            "elapsed": round(time.monotonic() - t0, 1)}
