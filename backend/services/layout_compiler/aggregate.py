# -*- coding: utf-8 -*-
"""版式编译器 · 骨架聚合（consensus）

单篇的骨架 = 这一篇的排布；多篇的骨架 = **这个号的排布习惯**。
差别就是"分布"：同一位置可能出现的组件、哪些位置稳定、哪些可插可省。

做法（6 篇实测）：
  1. 每篇抽一条组件序列（flow_units 的 kind）
  2. 两两算 LCS 相似度 → 取**最像别人的那篇**当 medoid（中位样本，不是第一篇）
  3. 其余每篇用 LCS 对齐到 medoid：
       对齐上的位置 → 给这个位置的 kind 投一票
       没对齐的单元   → 记为"该位置之后可插入的可选块"
  4. 输出：
       positions[i] = {kind, support(0~1), alternatives{kind: 票数}}
       inserts[i]  = {kind: 出现篇数}
     support 高的位置就是"这个号的固定结构"，低的说明各篇不一样。

生成侧只从这套分布里采样，不会冒出新组件——这就是"风格"和"模板替换"的区别：
同一套结构分布，每次采出来的具体排布不同。
"""

from __future__ import annotations

from collections import Counter, defaultdict

from .style import flow_units


def seq_of(sk) -> list:
    return [u["feat"]["kind"] for u in flow_units(sk["tree"], sk.get("tokens") or {})]


def lcs(a: list, b: list):
    """最长公共子序列，返回 [(i, j)] 对齐对"""
    n, m = len(a), len(b)
    if not n or not m:
        return []
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            dp[i][j] = dp[i + 1][j + 1] + 1 if a[i] == b[j] else max(dp[i + 1][j], dp[i][j + 1])
    out, i, j = [], 0, 0
    while i < n and j < m:
        if a[i] == b[j]:
            out.append((i, j))
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    return out


def similarity(a: list, b: list) -> float:
    if not a or not b:
        return 0.0
    return round(2 * len(lcs(a, b)) / (len(a) + len(b)), 3)


def build(items) -> dict:
    """items = [(name, skeleton)] → consensus"""
    seqs = {name: seq_of(sk) for name, sk in items}
    if not seqs:
        return {}
    names = list(seqs)
    pair = {(a, b): similarity(seqs[a], seqs[b]) for a in names for b in names}
    medoid = max(names, key=lambda n: sum(pair[(n, o)] for o in names) - 1.0)
    base = seqs[medoid]

    votes = [Counter() for _ in base]
    inserts = [Counter() for _ in base]
    dropped = []          # medoid 里没被任何一篇对上的位置（说明它是特例）
    covered_by_doc = defaultdict(int)

    for n in names:
        s = seqs[n]
        if n == medoid:
            for i, k in enumerate(s):
                votes[i][k] += 1
            covered_by_doc[n] = len(s)
            continue
        aligns = lcs(s, base)
        used_i = {i for i, _ in aligns}
        used_j = {j for _, j in aligns}
        for i, j in aligns:
            votes[j][s[i]] += 1
        # 没对齐的单元：挂在它前面那个对齐位置之后
        last_j = -1
        for i, k in enumerate(s):
            if i in used_i:
                last_j = next(j for ii, j in aligns if ii == i)
                continue
            if last_j + 1 < len(inserts):
                inserts[last_j + 1][k] += 1
            elif last_j >= 0:
                inserts[last_j][k] += 1
        for j in range(len(base)):
            if j not in used_j:
                dropped.append(j)
        covered_by_doc[n] = len(aligns)

    n_docs = len(names)
    positions = []
    for i, k in enumerate(base):
        # ⚠️ 分母必须是**篇数**，不是"该位置的票数"：
        # 用票数会让"只有中位样本自己投票"的位置也显示支持度 1.00（实测 27 个位置全是 1.00，
        # 而其它 5 篇其实一个都没对齐到那里）。支持度应该回答"几成文章在这里有这个块"。
        positions.append({
            "index": i,
            "kind": k,
            "support": round(votes[i][k] / max(1, n_docs), 3),
            "votes": dict(votes[i]),
            "alternatives": {a: c for a, c in votes[i].items() if a != k},
        })

    return {
        "docs": n_docs,
        "names": names,
        "medoid": medoid,
        "medoid_seq": base,
        "positions": positions,
        "inserts": [dict(c) for c in inserts],
        "stability": round(sum(p["support"] for p in positions) / len(positions), 3) if positions else 0.0,
        "optional_inserts": sorted({k for c in inserts for k in c}),
        "pair_similarity": {f"{a}|{b}": v for (a, b), v in pair.items() if a < b},
        "unit_counts": {n: len(s) for n, s in seqs.items()},
    }


def describe(cons: dict) -> str:
    if not cons:
        return "（无数据）"
    lines = [f"{cons['docs']} 篇 · 中位样本 {cons['medoid']} · 结构稳定度 {cons['stability']}"]
    rows = []
    for p in cons["positions"]:
        alt = ",".join(f"{k}×{v}" for k, v in p["alternatives"].items()) or "-"
        rows.append(f"{p['index']:>2} {p['kind']:<10} 支持 {p['support']:.2f}  另选 {alt}")
    lines.append("\n".join(rows))
    if cons["optional_inserts"]:
        lines.append("可插入（各篇不同处）：" + "、".join(cons["optional_inserts"]))
    return "\n".join(lines)


def sample_plan(cons: dict, seed: int = 0) -> list:
    """按共识采样一条组件序列（用于生成）：支持度高的位置必留，低的按票数抽"""
    import random
    rnd = random.Random(seed)
    plan = []
    for p in cons["positions"]:
        pool = dict(p["votes"]) or {p["kind"]: 1}
        total = sum(pool.values())
        r = rnd.random() * total
        acc = 0
        for k, c in pool.items():
            acc += c
            if r <= acc:
                plan.append(k)
                break
        else:
            plan.append(p["kind"])
        for k, c in (cons["inserts"][p["index"]] or {}).items():
            if c / max(1, cons["docs"]) >= 0.5 and rnd.random() < 0.5:
                plan.append(k)
    return plan
