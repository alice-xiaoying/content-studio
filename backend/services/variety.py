# -*- coding: utf-8 -*-
"""版式节奏（第 85 批）—— 让同一篇里的正文"不是一个模子刻出来的"。

用户反馈（2026-11-30）：
  "单一……只能用到一些个低端的场合，正式场合还稍微有点欠缺，
   你可以再让 agent 多收集一点版式和花纹，要多样性。"

问题出在哪
----------
`article_skeleton.render()` 里每个 body 块都写死 `WC.body_card(t, paras, tone=0)`。
于是三章的正文是**三张一模一样的浅底白卡**，只有文字不同 —— 远看就是同一块
灰底反复出现，像文件不像文章。组件库里其实备了三种正文层（tone 0/1/2：
细线白卡 / 四层色条卡 / 左竖线），只是一直没用上。

这一层只做一件事：**由代码给每章分配一种正文版式**，相邻章不重样，
整篇最多出现三种（再多就乱）。AI 不参与 —— 让它选必然忽左忽右。

约定
----
· 第 1 章永远用 tone 0（最克制的细线白卡）：开头要让人先读到字。
· 相邻章 tone 不同；n>=4 时按 1/2 交替，n<=3 时从候选序里按 seed 取。
· 显式写了 `tone` 的 body 块尊重原值（留给手工微调/增量迭代）。
"""
from __future__ import annotations


def _sequence(n: int, seed: int) -> list[int]:
    """给 n 章生成 tone 序列：首章 0，相邻不重复，整篇不超过 3 种。"""
    if n <= 0:
        return []
    if n == 1:
        return [0]
    if n == 2:
        return [0, 1 + (seed % 2)]
    if n == 3:
        # 首章克制，二三章拉开/收敛两种走法
        pats = [(0, 1, 2), (0, 2, 1), (0, 1, 0), (0, 2, 0)]
        return list(pats[seed % len(pats)])
    seq = [0]
    a, b = 1, 2
    for i in range(1, n):
        seq.append(a if i % 2 else b)
    return seq


def apply(plan: dict, t: dict | None = None, *, seed: int = 0) -> list[str]:
    """就地给每章打上 `_tone`，返回一句人话说明（进 build 的 issues）。"""
    secs = [s for s in (plan.get("sections") or []) if isinstance(s, dict)]
    if not secs:
        return []

    # 版面主题包不是"经典包"时，章法/花纹由 layout_pack 整套负责，
    # 这里只统一给一篇的导语（首章第一段放大），不再叠 tone/hero/ornament，
    # 否则两套机制互相覆盖，出来的还是四不像。
    pack = (t or {}).get("_pack") or "classic"
    if pack != "classic":
        for b in (secs[0].get("blocks") or []):
            if isinstance(b, dict) and b.get("type") == "body":
                b["_lead"] = True
                break
        return [f"版面包 {pack}：章法/花纹随包走，正文只保留导语"]
    seq = _sequence(len(secs), int(seed) % 997)
    for s, tone in zip(secs, seq):
        s["_tone"] = tone
        for b in (s.get("blocks") or []):
            if isinstance(b, dict) and b.get("type") == "body":
                b.setdefault("_tone", tone)
    # 导语：首章第一段放大一档（杂志开篇导语），全篇只有这一处。
    if secs:
        for b in (secs[0].get("blocks") or []):
            if isinstance(b, dict) and b.get("type") == "body":
                b["_lead"] = True
                break

    notes = []
    names = {0: "细线白卡", 1: "色条卡", 2: "竖线卡"}
    used = "/".join(names.get(x, str(x)) for x in dict.fromkeys(seq))
    notes.append(f"正文版式按章轮换：{used}（相邻章不重样）")

    # 花纹口：整篇只用一个种类（统一），但按 seed 换一种（跨篇多样）。
    # 素材库图标是默认；代码画的花纹不依赖图片、不涉版权，配色跟着皮肤走。
    orn = ["asset", "sprig", "ruyi", "flower", "dots", "row"][int(seed) % 6]
    plan["_ornament"] = orn
    orn_name = {"asset": "素材库图标", "sprig": "叶簇", "ruyi": "如意云头",
                "flower": "小花", "dots": "散点", "row": "花枝"}[orn]
    notes.append(f"花纹口：{orn_name}（全篇统一，按篇轮换）")

    # 章法：三章以上，挑"中间那一章"做整幅框式章（顶部主色条 + 细框 + 淡底）。
    # 这是正式排版里最常用的"翻页感"，但全篇只能一处 —— 多了就吵。
    hero_at = None
    if len(secs) >= 3:
        cands = list(range(1, len(secs)))          # 不放在第一章
        hero_at = cands[int(seed) % len(cands)]
        secs[hero_at]["_hero"] = True
        notes.append(f"第 {hero_at + 1} 章用整幅框式章（全篇一处，做节奏断点）")
    return notes
