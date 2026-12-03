# -*- coding: utf-8 -*-
"""节奏（第 74 批 D 批）：每章固定的收气零件，由代码补，不由 AI 选。

为什么需要这一层
----------------
对标 5 张长图时发现：它们的"规整感"不是来自对齐，而是来自**每章都有
一模一样的收气零件**：

  D 篇（冬天邂逅）：章头 → 拼贴 → 正文 → ●●● → 英文小段 → 带框照片
  C 篇（冬日浪漫）：小标题 → 正文 → 图组 → 四个色板点 → 小标题 → …

AI 每次现选块顺序，结果每章节奏都不同；而长图是"同一套节奏重复 3 次"。
所以这里的代码只做一件事：**在每个正文块后插入固定的收气零件**。
它不改任何原文、不改图、不改 AI 的段落分配 —— 只补零件。

为什么用 raw 块而不是直接改 HTML
--------------------------------
build() 里 validate() 已经跑完了（raw 不在 BLOCK_TYPES 白名单里，
validate 会丢），所以在 validate 之后插入 raw 是安全的。
好处是 plan 和 HTML 一致，能直接在 plan 上断言"每章都有零件"。
"""
from __future__ import annotations


def apply(plan: dict, t: dict, *, seed: int = 0) -> list[str]:
    """就地给每章最后一个正文块后插入收气零件，返回人话说明。

    breath: dots / palette / en —— 由皮肤定（skin.opts()["breath"]）。
    """
    from services import wechat_components as WC

    breath = str(t.get("_breath") or "dots")
    secs = plan.get("sections") or []
    if not secs:
        return []

    n_added = 0
    for s in secs:
        blocks = s.get("blocks") or []
        # 找最后一个正文块的位置。没有正文就放在末尾。
        at = -1
        for i, b in enumerate(blocks):
            if isinstance(b, dict) and b.get("type") == "body":
                at = i
        pos = at + 1 if at >= 0 else len(blocks)

        html = ""
        if breath == "palette":
            html = WC.palette_dots(t, 4)
        elif breath == "en":
            # 章头已有的英文小轨在正文后再出现一次 —— D 篇就是这么写的：
            # 章头下面一行英文，正文结束后再来一段更淡的英文。
            en = str(s.get("en") or "").strip()
            html = WC.en_line(t, en) + WC.breath_dots(t, 3)
        else:
            html = WC.breath_dots(t, 3)

        if not html:
            continue
        blocks.insert(pos, {"type": "raw", "html": html})
        s["blocks"] = blocks
        n_added += 1

    return [f"节奏：{n_added} 章各补一处 {breath} 收气零件"] if n_added else []
