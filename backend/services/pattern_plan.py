# -*- coding: utf-8 -*-
"""图组拍板器（第 72 批）

为什么要这个模块
----------------
72 批实测：同一条 PLAN_PROMPT 里写了 30 种 pattern，真模型只挑得出
`1-2` 和 `2x2` 两种 —— 30 选 1 的题，模型的先验永远是"格子里摆满"。
再问"为什么不用 arc / slide / hair"，等于问一个没做过排版的人要审美。

这跟整条产线的分工是矛盾的：
  AI 擅长读懂文章（分段、定章节、挑关键句），不擅长也不会做视觉决定。
  图组怎么摆，是纯视觉问题 —— 应该由代码拍板，AI 只提供"这一组有几张图"。

所以：AI 的输出被当作**意图**而不是**结论**。
  · 它显式选了特殊版式（异形/轮播/瘦框/胶片…）→ 尊重（受全篇配额约束）
  · 它选了普通网格（1/2/3/1-2/2x2/3x2）或没选 → 代码按张数+位置重挑

配额（用户原话："大部分都是正常形状的，很少有异形的"）
  · 异形组（arc/arch/window/strip/pair_arch）全篇 ≤ 1，给开篇现场照
  · 轮播（slide/slide_right/fade）全篇 ≤ 1，给中段的一组"过程/瞬间"
  · 其余全部走正常形状，且**同一篇里不重复同一个版式**

同一篇文章传同一个 seed，结果稳定（改稿不会让版面跳来跳去）。
"""
from __future__ import annotations

import re

# 槽位容量：给多少张图，这个版式正好用几张
CAP = {
    "1": 1, "hair": 1, "double": 1, "mat": 1, "offset": 1, "board": 1,
    "bleed": 1, "film": 1, "polaroid": 1,
    "2": 2, "1-1": 2, "pair": 2, "pair_arch": 2,
    "3": 3, "1-2": 3, "2-1": 3, "1-2h": 3, "tri": 3,
    "window": 3, "strip": 3,
    "2x2": 4, "1-3h": 4, "3-1h": 4,
    "collage": 5, "collage_overlap": 3,
    "arc": 5, "arch": 5,
    "3x2": 6,
}

# 特殊版式：AI 显式选了就尽量尊重（但受配额）
SHAPE = ("arc", "arch", "window", "strip", "pair_arch")
SLIDE = ("slide", "slide_right", "fade")
FRAMED = ("hair", "double", "mat", "offset", "board", "film", "polaroid", "bleed")
GENERIC = ("", "1", "2", "3", "1-2", "2x2", "3x2", "1-1", "2-1", "1-2h",
           "1-3h", "3-1h", "tri", "pair")

# 按张数的候选（顺序即偏好）。同一个 count 有多个候选 → 按 seed 轮换，
# 让不同文章拿到不同手势，但同一篇文章结果不变。
NORMAL = {
    1: ["hair", "board", "double", "mat"],
    2: ["1-1", "2", "pair"],
    3: ["1-2", "1-2h", "2-1"],
    4: ["2x2", "1-3h", "3-1h"],
    5: ["3x2"],        # 5 张没有 5 槽的正常版式，3x2 留一个空槽，比拆成 4+1 稳
    6: ["3x2"],
}
# 开篇那张（hero）优先用有"版面感"的。注意这里只放**正常形状** ——
# 异形由 plan_patterns 里的配额分支单独给，否则 seed 轮换会绕过配额。
HERO = {
    3: ["1-2", "1-2h", "2-1"],
    4: ["1-3h", "2x2"],
    5: ["3x2"],
    6: ["3x2"],
}


def _pick(cands: list[str], seed: int, used: set[str]) -> str:
    """按 seed 轮换，但优先挑"这篇还没用过"的版式。"""
    if not cands:
        return ""
    start = seed % len(cands)
    order = cands[start:] + cands[:start]
    for c in order:
        if c not in used:
            return c
    return order[0]


def spread_galleries(plan: dict, *, min_total: int = 5, head: int = 5) -> list[str]:
    """
    把"一堆图全塞进同一个图组"拆开，散回各章。

    实测（72 批）：模型面对 7 张图，只建 **一个** gallery 全塞进去，
    后处理再补 4 张，最后是一块 3x2 九宫格 —— 整篇就一个图块堆在第一章，
    跟原文"每两三章配一组"完全不是一回事。

    原文的图本来就是按顺序散落在各章的（【插图1】…【插图7】），
    按顺序分回各章比堆在一处更接近原文，也不会打乱出现次序。
    """
    gs = _galleries(plan)
    if len(gs) != 1:
        return []                                   # 已经分开摆的，不动
    g = gs[0]
    n = g["n"]
    if n < min_total:
        return []
    secs = [s for s in plan.get("sections", []) if s.get("blocks")]
    if len(secs) < 3:
        return []

    imgs = [u for u in (g["b"].get("imgs") or []) if u]
    keep, rest = imgs[:head], imgs[head:]
    if not rest:
        return []

    # 剩下的按 2~3 张一组
    chunks: list[list[str]] = []
    while rest:
        k = 3 if len(rest) >= 5 else (2 if len(rest) >= 2 else 1)
        chunks.append(rest[:k])
        rest = rest[k:]

    # 落点：只在开篇那一章**之后**（图片往前挪，读者会看不懂）
    hero_s = g["s"]
    secs_all = plan.get("sections", [])
    try:
        hero_i = secs_all.index(hero_s)
    except ValueError:
        hero_i = 0
    later = {id(s) for s in secs_all[hero_i + 1:]}
    cand = [s for s in secs if id(s) in later]
    if not cand:
        cand = [s for s in secs if s is not hero_s]
    if not cand:
        return []
    step = max(1, len(cand) // len(chunks))
    spots = [cand[min(i * step, len(cand) - 1)] for i in range(len(chunks))]

    g["b"]["imgs"] = keep
    for chunk, sec in zip(chunks, spots):
        sec.setdefault("blocks", []).append({"type": "gallery", "imgs": chunk})
    return [f"图组 {n} 张堆在一处 → 开篇留 {len(keep)} 张，"
            f"另 {len(chunks)} 组散到其余章节（{len(imgs)} 张不丢）"]


def _split_big(plan: dict, cap: int = 6) -> list[str]:
    """
    一组超过 6 张就拆成两组。
    不改的话 `3x2` 只画 6 格，第 7 张往后静默消失 —— 这正是 66 批
    "六张图只摆四张也没人报错"的同一个坑，只是换了个地方复发。
    """
    out = []
    for s in plan.get("sections", []):
        blocks = s.get("blocks") or []
        i = 0
        while i < len(blocks):
            b = blocks[i]
            if isinstance(b, dict) and b.get("type") == "gallery":
                imgs = [u for u in (b.get("imgs") or []) if u]
                if len(imgs) > cap:
                    b["imgs"] = imgs[:cap]
                    rest = imgs[cap:]
                    nb = {"type": "gallery", "imgs": rest}
                    blocks.insert(i + 1, nb)
                    out.append(f"图组 {len(imgs)} 张 → 拆成 {cap}+{len(rest)}"
                               f"（一格只放 6 张，多的另起一组）")
                    i += 1
            i += 1
    return out


def _galleries(plan: dict):
    """按文档顺序取出所有图组，带上章节信息。"""
    out = []
    for si, s in enumerate(plan.get("sections", [])):
        for bi, b in enumerate(s.get("blocks", [])):
            if isinstance(b, dict) and b.get("type") == "gallery":
                n = len([u for u in (b.get("imgs") or []) if u])
                if n:
                    out.append({"s": s, "b": b, "n": n, "si": si, "bi": bi})
    return out


def _has_cap(b: dict) -> bool:
    return bool(str(b.get("cap") or "").strip())


def _upgrade(cur: str, n: int) -> str:
    """图变多了，版式装不下 → 换同族更大的，而不是一律降到 3x2。"""
    cap = CAP.get(cur, 0)
    if not cap or n <= cap:
        return cur
    if cur in SHAPE:
        # 异形组自带溢出处理（gallery 会把多出来的接一组网格），不换
        return cur
    if cur in FRAMED or cur in ("1", "2", "3", "1-1", "pair"):
        # 单图/双图版式在图变多时降级成正常组
        return NORMAL.get(n, ["3x2"])[0] if n in NORMAL else "3x2"
    # 普通网格：按新张数重选
    return NORMAL.get(n, ["3x2"])[0] if n in NORMAL else "3x2"


def plan_patterns(plan: dict, seed: int = 0, frame: str = "") -> list[str]:
    """
    就地改 plan 里每个 gallery 的 pattern，返回人话说明。
    在 apply_images / ensure_all_images **之后**调用（那时张数才是最终张数）。

    frame: 皮肤指定的单图框纸（第 73 批）。第一张单图用它，后面的才换变体 ——
           "统一为主，偶尔变化"。空则沿用原来的 seed 轮换。
    """
    issues: list[str] = spread_galleries(plan)
    issues += _split_big(plan)
    gs = _galleries(plan)
    if not gs:
        return issues

    used: set[str] = set()

    # 角色判定：开篇第一组"够大"的现场照；中段第一个 3~6 张的组给轮播。
    # 注意不能只认 gs[0] —— 第一组经常是两张小图，那样全篇就永远没有异形组。
    hero = next((g for g in gs if g["n"] >= 3), None)
    slide_at = None
    if len(gs) >= 2:
        for g in gs:
            if g is hero:
                continue
            if 3 <= g["n"] <= 6:
                slide_at = g
                break

    shape_budget = 1
    slide_budget = 1
    # 错落拼贴（第 74 批 C 批）：不是异形，但也不该满篇都是。
    # 长图里每章一组拼贴，我们收敛到全篇最多 2 组，给中段图组。
    collage_budget = 2

    for i, g in enumerate(gs):
        b, n = g["b"], g["n"]
        cur = str(b.get("pattern") or "").strip()

        # ① 超容量的先处理
        if cur and CAP.get(cur) and n > CAP[cur]:
            if cur in GENERIC:
                # 普通网格装不下：不用单独报，下面按张数+角色重挑
                cur = ""
            else:
                new = _upgrade(cur, n)
                issues.append(f'图组 {n} 张装不进 {cur} → {new}')
                cur = new

        # ② AI 显式选了特殊版式：尊重，但查配额
        if cur in SHAPE:
            if shape_budget > 0 and n <= CAP[cur]:
                shape_budget -= 1
                used.add(cur)
                b["pattern"] = cur
                continue
            new = _pick(HERO.get(n) or NORMAL.get(n) or ["3x2"], seed, used)
            issues.append(f"异形组超配额/槽数不符（{n} 张 {cur}）→ {new}")
            b["pattern"] = new
            used.add(new)
            continue

        if cur in SLIDE:
            if slide_budget > 0 and 2 <= n <= 6:
                slide_budget -= 1
                used.add(cur)
                b["pattern"] = cur
                continue
            new = _pick(NORMAL.get(n) or ["3x2"], seed, used)
            issues.append(f"轮播超配额/张数不符（{n} 张）→ {new}")
            b["pattern"] = new
            used.add(new)
            continue

        # ③ 单张：有图注 → 卡纸（图注要地方放）；否则细线框。
        #    第 73 批：**皮肤管框纸** —— AI 逐张挑的普通框（hair/double/mat/
        #    offset/board）一律统一成皮肤那一个。理由：用户要"风格一致"，
        #    一篇里一张细线框一张色纸框，照片墙看着就没设计。
        #    不覆盖的三种：`1`=信息图要求不裁不套框；film/polaroid/bleed
        #    是 AI 明确表达的内容意图（胶片/拍立得/出血），不是随手挑的框。
        if n == 1 and cur in FRAMED and cur not in ("bleed", "film", "polaroid"):
            if frame in FRAMED and cur != frame:
                issues.append(f"单图框 {cur} → {frame}（皮肤统一）")
            cur = ""

        if n == 1 and cur in GENERIC:
            # AI 写 "1" 往往是"信息图不要裁"的意思，别套框
            if cur == "1":
                b["pattern"] = "1"
                used.add("1")
                continue
            if _has_cap(b):
                base = ["board", "offset", "mat"]
            else:
                base = ["hair", "double", "mat", "offset"]
            pick = frame if frame in FRAMED else _pick(base, seed, used)
            b["pattern"] = pick
            used.add(pick)
            continue

        # ④ 其余（普通网格 / 没填）→ 代码拍板
        if cur in GENERIC:
            # 开篇那张：优先有版面感的；5 张直接上异形（配额还够的话）
            if g is hero:
                cands = HERO.get(n) or NORMAL.get(n) or ["3x2"]
                # 异形是"调味"：3 张的组三篇里只给一篇 window，
                # 5 张的组才稳定上异形（arc/arch 交替），否则每篇都异形就不像正经推文
                want_shape = (n == 5) or (n == 3 and seed % 3 == 0)
                if n >= 3 and shape_budget > 0 and want_shape and n in (3, 5):
                    shape = ("arc" if seed % 2 == 0 else "arch") if n == 5 else "window"
                    b["pattern"] = shape
                    used.add(shape)
                    shape_budget -= 1
                    issues.append(f"开篇 {n} 张 → {shape}（原文那种'一整块版面'）")
                    continue
                new = _pick(cands, seed, used)
            elif g is slide_at and slide_budget > 0 and 3 <= n <= 6:
                # 中段"过程/瞬间"组：轮播
                mode = ["slide", "fade", "slide_right"][seed % 3]
                b["pattern"] = mode
                used.add(mode)
                slide_budget -= 1
                issues.append(f"中段 {n} 张 → 轮播 {mode}（同场景多瞬间）")
                continue
            elif collage_budget > 0 and 2 <= n <= 5:
                # 错落拼贴：大小不等、负 margin 叠压 —— 对标长图的图组。
                # 放在"异形"和"轮播"之后，保证一篇里先有那两个特色位。
                # 两处拼贴必须用不同手势，否则同一篇里出现两次一样，
                # check_matrix 的"普通版式不重复"会报（[6,2,2] 实测踩到）。
                if "collage_overlap" in used:
                    mode = "collage"
                elif "collage" in used:
                    mode = "collage_overlap"
                else:
                    mode = "collage_overlap" if n == 2 else "collage"
                b["pattern"] = mode
                used.add(mode)
                collage_budget -= 1
                issues.append(f"{n} 张 → 错落拼贴 {mode}（长图那种不等边叠压）")
                continue
            else:
                new = _pick(NORMAL.get(n) or ["3x2"], seed, used)
                if cur and new != cur:
                    issues.append(f"{n} 张：{cur} → {new}（换一种手势）")
            b["pattern"] = new
            used.add(new)
            continue

        # ⑤ 不认识的 pattern：交给 gallery 的兜底（按张数自动选），但先纠正一次
        if cur not in CAP:
            new = _pick(NORMAL.get(n) or ["3x2"], seed, used)
            issues.append(f"未知版式 {cur} → {new}")
            b["pattern"] = new
            used.add(new)

    return issues


if __name__ == "__main__":
    import json
    demo = {"sections": [
        {"no": "01", "blocks": [{"type": "gallery", "imgs": ["a"] * 5,
                                 "pattern": "1-2", "cap": "布展"}]},
        {"no": "02", "blocks": [{"type": "gallery", "imgs": ["b"] * 4,
                                 "pattern": "2x2"}]},
        {"no": "03", "blocks": [{"type": "gallery", "imgs": ["c"] * 3,
                                 "pattern": "3"}]},
        {"no": "04", "blocks": [{"type": "gallery", "imgs": ["d"]}]},
    ]}
    for i in plan_patterns(demo, seed=0):
        print(" ·", i)
    print(json.dumps([[b.get("pattern") for b in s["blocks"]]
                      for s in demo["sections"]], ensure_ascii=False))
