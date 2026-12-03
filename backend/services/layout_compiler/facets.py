# -*- coding: utf-8 -*-
"""版式编译器 · 风格维度（facets）

为什么要拆维度
--------------
"颜色算不算风格"没有统一答案：
  · 发秋天系列 → 金黄/棕/橙红就是风格本身
  · 发日常推文 → 颜色只是品牌色，换不换无所谓
所以不该由代码替用户决定，而应该**让用户勾选要学什么**。

六个维度，彼此正交（各自提取、各自生效、各自验收）：

    color       配色：主色/浅底/正文色 + 用色位置（标题条填充？浅底块？分隔线？）
    typography  字：字号阶梯、字重、行高、字距、正文对齐
    layout      排布节奏：段距、内边距、圆角、图片通栏/内缩
    skeleton    骨架：组件词汇（卡片/横幅/引用/图组…）+ 组合顺序
    motion      动效：逐字出现、淡入、位移动画（**当前只能部分还原**，见下）
    voice       文章风格：标题句式、段落长度、符号/emoji 习惯（产出提示词，不参与渲染）

各维度的现状与边界（诚实标注）：

    color      ✅ 可学可用。注意：横幅是图片，色相被素材锁住 → 只能同族微调，或换素材
    typography ✅ 可学可用（字号/行高/对齐）
    layout     ✅ 可学可用（段距/内边距/圆角/图片处理）
    skeleton   ✅ 可学可用（组件分布 + 组合序列；新内容按分布重组）
    motion     ⚠️ 只能学"有没有动效"，做不出效果——微信动效靠 <style> 里的 @keyframes，
               我们的编译产物只保留内联样式，keyframes 在编译时被丢弃（tree.py SKIP_TAGS）
    voice      ◻️ 不渲染，只产出画像文本，交给写作模型当约束（标题≤24字、段长 40~120 字等）
"""

from __future__ import annotations

from collections import Counter

from .aggregate import sample_plan
from .style import (_agg, _text, _visible_kids, build_profile, color_coherence,
                    flow_units, hex_to_hsl, hsl_to_hex, mix, sample_layout)

FACETS = {
    "color": {
        "label": "配色",
        "desc": "主色/浅底/正文色，以及主色用在哪里（标题条填充、浅底块、分隔线）",
        "ready": True,
    },
    "typography": {
        "label": "字体",
        "desc": "字号阶梯、行高、字距、正文对齐",
        "ready": True,
    },
    "layout": {
        "label": "排布节奏",
        "desc": "段距、内边距、圆角、图片通栏或内缩",
        "ready": True,
    },
    "skeleton": {
        "label": "骨架",
        "desc": "组件词汇（卡片/横幅/引用/图组）与组合顺序",
        "ready": True,
    },
    "motion": {
        "label": "动效",
        "desc": "逐字出现、淡入、位移；需要保留 @keyframes 才能真正复现",
        "ready": False,
    },
    "voice": {
        "label": "文章风格",
        "desc": "标题句式、段落长度、用语与符号习惯；产出给写作模型的约束，不参与排版",
        "ready": True,
    },
}

ALL_FACETS = tuple(FACETS)


# ---------------------------------------------------------------- 单篇：读出现有取值

def read_doc(sk) -> dict:
    """把一篇作品里各维度的**实际取值**读出来（用于"不学的维度保持原样"）"""
    toks = sk.get("tokens") or {}
    units = flow_units(sk["tree"], toks)
    feats = [u["feat"] for u in units]

    def mode(vals, default=None):
        vals = [v for v in vals if v not in (None, "", 0, 0.0)]
        return Counter(vals).most_common(1)[0][0] if vals else default

    sizes = Counter()
    radii = Counter()
    pads = Counter()
    gaps = Counter()
    aligns = Counter()
    weights = Counter()
    for f in feats:
        if f["fs"]:
            sizes[f["fs"]] += 1
        # 只取"容器级"的档位：50px 是胶囊标签的圆角、2px 是装饰间距，
        # 拿它们当卡片圆角/段距会把卡片刷成胶囊、段落贴死
        if 0 < f["radius"] <= 24:
            radii[f["radius"]] += 1
        if 3 <= f["pad"] <= 30:
            pads[f["pad"]] += 1
        if 6 <= f["margin_b"] <= 40:
            gaps[f["margin_b"]] += 1
        if f["align"]:
            aligns[f["align"]] += 1

    color = (toks.get("color") or {})
    return {
        "color": {
            "accent": color.get("accent"),
            "surface": color.get("surface"),
            "text": color.get("text"),
            "accent_soft": color.get("accent_soft"),
        },
        "typography": {
            "body": (toks.get("type") or {}).get("body") or mode(sizes, 15),
            "align_body": mode(aligns, "justify"),
        },
        "layout": {
            "gap": mode(gaps, 12),
            "pad": mode(pads, 12),
            "radius": mode(radii, 0),
            "img_inset": 0,
            "img_radius": 0,
        },
        "skeleton": {
            "kinds": [f["kind"] for f in feats],
            "units": len(feats),
        },
    }


# ---------------------------------------------------------------- 多篇：各维度画像

def build_profiles(items) -> dict:
    """items = [(name, skeleton)] → {base, facets:{...}, consensus}

    ⚠️ consensus 必须在这里一起给出：`make_layout` 的骨架分支读的就是它。
    早期只在 style_library.learn 里单独算一次 aggregate.build，导致
    直接用 build_profiles 的调用方（scripts/lc_facets.py 等验收脚本）
    拿到的是**没有 consensus 的画像** → card_mode 永远 none、骨架维度等于没生效，
    而生产环境却是正常的 —— 两条代码路径悄悄不一致，脚本测不出真行为。
    """
    base = build_profile(items)
    try:
        from .aggregate import build as _build_consensus
        consensus = _build_consensus(items)
    except Exception:
        consensus = {}

    # 配色画像：调色板 + 用色位置
    palettes = {}
    for name, sk in items:
        c = (sk.get("tokens") or {}).get("color") or {}
        palettes[name] = {k: c.get(k) for k in ("text", "accent", "accent_soft", "surface", "border")}
    hues = []
    for p in palettes.values():
        h = hex_to_hsl(p.get("accent") or "")
        if h:
            hues.append(round(h[0], 1))
    spread = 0.0
    if len(hues) >= 2:
        lo, hi = min(hues), max(hues)
        spread = round(min(hi - lo, 360 - (hi - lo)), 1)

    # 字体画像：字号阶梯
    size_hist = Counter()
    for name, sk in items:
        toks = sk.get("tokens") or {}
        for u in flow_units(sk["tree"], toks):
            if u["feat"]["fs"]:
                size_hist[u["feat"]["fs"]] += 1

    # 文章风格画像：标题/段长/符号
    titles, paras, marks = [], [], Counter()
    for name, sk in items:
        t = (sk.get("source") or {}).get("title") or ""
        if t:
            titles.append(len(t))
        texts = [s for s in (sk.get("slots") or []) if s["chars"] >= 10]
        paras.extend(s["chars"] for s in texts)
        full = "".join((u.get("x") or "") for u in [sk["tree"]])
        for ch in "丨|｜·—、，。！？【】":
            if ch in full:
                marks[ch] += 1

    def stat(v):
        if not v:
            return {}
        v = sorted(v)
        return {"min": v[0], "median": v[len(v) // 2], "max": v[-1]}

    return {
        "base": base,
        "consensus": consensus,
        "facets": {
            "color": {
                "palettes": palettes,
                "accent_hues": hues,
                "hue_spread": spread,
                "note": "同账号主色并不统一（%d° 跨度）→ 配色可以自由换，但浅底必须是主色的浅化" % spread,
            },
            "typography": {
                "size_scale": sorted(size_hist),
                "size_hist": dict(size_hist),
                "line_height": base["ranges"]["font_size"],
            },
            "layout": {
                "gap": base["ranges"]["gap"],
                "pad": base["ranges"]["padding"],
                "radius": base["ranges"]["radius"],
            },
            "skeleton": {
                "kinds": base["kinds"],
                "transitions": base["transitions"],
                "unit_counts": base["unit_counts"],
            },
            "motion": {
                "supported": False,
                "reason": "动效靠 <style> 内 @keyframes；编译产物只留内联样式，keyframes 被跳过",
            },
            "voice": {
                "title_len": stat(titles),
                "para_len": stat(paras),
                "symbols": dict(marks),
            },
        },
    }


# ---------------------------------------------------------------- 组合：按勾选的维度生成

def make_layout(profile: dict, source_sk, learn, seed: int = 0,
                recipe: str = "balanced", force_accent: str | None = None) -> dict:
    """按**勾选的维度**决定每个参数从哪来

    没勾的维度 → 沿用源作品的取值（"这个维度我不想学"）
    勾了的维度 → 从语料分布里采样
    """
    base = profile["base"]
    src = read_doc(source_sk)
    L = sample_layout(base, seed=seed, recipe=recipe,
                      anchor_accent=(src["color"] or {}).get("accent") or "#2487ba")

    # 先从源作品回填，再按勾选覆盖 —— 这样"没学的维度"天然保持原样
    L["body"] = src["typography"]["body"]
    L["align_body"] = src["typography"]["align_body"]
    L["gap"] = src["layout"]["gap"]
    L["pad"] = src["layout"]["pad"]
    L["radius"] = src["layout"]["radius"]
    L["img_inset"] = src["layout"]["img_inset"]
    L["img_radius"] = src["layout"]["img_radius"]
    L["card_mode"] = "none"
    L["divider"] = "none"
    L["color"] = {
        "accent": src["color"]["accent"] or "#2487ba",
        "accent_soft": src["color"]["accent_soft"] or "#d4effd",
        "surface": src["color"]["surface"] or "#ffffff",
        "text": src["color"]["text"] or "#3e3e3e",
    }

    sampled_color = dict(L["color"])     # 采样得到的颜色（学配色时用）
    learned = []

    if "color" in learn:
        # "学配色"学到的是**用法**（浅底=主色浅化、正文中性），不是某个固定色号。
        # 色相：只在原色相 ±40° 内采样 —— 因为横幅/装饰是图片，色相被素材锁住，
        # 跨色相（蓝底配橙字）就是冷暖对冲。真要大改色必须换素材（下一步做素材槽位）。
        src_hue = (hex_to_hsl((src["color"] or {}).get("accent") or "") or (200, 60, 45))[0]
        shift = [-32, -24, -14, 14, 24, 32][seed % 6]
        base_hsl = hex_to_hsl((src["color"] or {}).get("accent") or "") or (200, 60, 45)
        acc = hsl_to_hex(src_hue + shift,
                         max(35, min(85, base_hsl[1] * (1.0 + 0.06 * ((seed % 3) - 1)))),
                         max(28, min(62, base_hsl[2] + 3 * ((seed % 3) - 1))))
        L["color"] = {
            "accent": acc,
            "accent_soft": mix(acc, "#ffffff", 0.25),
            "surface": mix(acc, "#ffffff", 0.93),
            "text": src["color"]["text"] or "#3e3e3e",
        }
        learned.append("color")
    if force_accent:
        # 反例：强行跨色相，用来验证"协调护栏"真的会拦
        L["color"] = {"accent": force_accent,
                      "accent_soft": mix(force_accent, "#ffffff", 0.25),
                      "surface": mix(force_accent, "#ffffff", 0.93),
                      "text": src["color"]["text"] or "#3e3e3e"}
    if "typography" in learn:
        scale = [s for s in (profile["facets"]["typography"]["size_scale"] or []) if 13 <= s <= 18] or [15]
        L["body"] = scale[seed % len(scale)]
        learned.append("typography")
    if "layout" in learn:
        # 只在"能用在容器上"的档位里采：语料里还有 50px（胶囊标签）和 2px 段距，
        # 直接采样会把卡片刷成胶囊、段落贴死 —— 这些值属于别的组件，不属于正文排布
        bands = {"gap": (6, 40), "pad": (3, 30), "radius": (0, 24)}
        for key in ("gap", "pad", "radius"):
            lo, hi = bands[key]
            vals = [v for v in (base["ranges"]["gap" if key == "gap" else
                                      "padding" if key == "pad" else "radius"].get("values") or [])
                    if lo <= v <= hi]
            if vals:
                L[key] = vals[seed % len(vals)]
        learned.append("layout")
    if "skeleton" in learn:
        # ⚠️ 骨架必须由**共识**驱动，而不是拍脑袋固定给值。
        # 早期版本是写死 card_mode="group" + 按种子选分隔，
        # 而 aggregate.build() 算出来的 positions/inserts 从来没被读过 —— 等于"聚了个寂寞"。
        cons = profile.get("consensus") or {}
        positions = cons.get("positions") or []
        card_support = max([p["support"] for p in positions
                            if p["kind"] in ("card", "callout")] or [0.0])
        # 超过 1/4 的样本在这里用了卡片/色块 → 才允许把正文包成卡片
        L["card_mode"] = "group" if card_support >= 0.25 else "none"
        inserts = cons.get("optional_inserts") or []
        # 栏间分隔的存在感由"各篇不同处插了什么"决定，没有就不硬加
        L["divider"] = "chip" if "composite" in inserts else ("line" if "decor" in inserts else "none")

        # ===== 真正"按共识排序列" =====
        # 1) 采一条目标组件序列（positions 按票数抽，高热位置留、低热位置换近义）；
        #    这就是 aggregate.sample_plan —— 它写好了但从没被调用过，等于骨架只在原序列上套壳。
        plan = sample_plan(cons, seed=seed) if positions else []
        # 2) 卡片分块：中文排版里"几张正文一张卡"是习惯。从中位样本里量出连续正文段的典型长度，
        #    只允许 2~3（再大就退回"一整段一张大卡"的旧行为）。
        runs, cur = [], 0
        for k in (cons.get("medoid_seq") or []):
            if k == "paragraph":
                cur += 1
            elif cur:
                runs.append(cur)
                cur = 0
        if cur:
            runs.append(cur)
        # 只看"≥2 段的连续正文"——长度为 1 的段是"两张大块之间的过渡段"，
        # 把它们算进中位数会把典型值拉成 1（实测 [2,1,1,1,3,...] 中位=1，于是永远走旧行为）。
        grouped = [r for r in runs if r >= 2]
        typical = sorted(grouped)[len(grouped) // 2] if grouped else 0
        if L["card_mode"] == "group" and grouped:
            # 这个号有时 2 段一卡、有时 3 段一卡 → 在观测到的区间里按 seed 取，
            # 于是"同一种子稳定、不同种子排布不同"，而不是整段正文糊成一张大卡。
            lo = max(2, min(3, min(grouped)))
            hi = max(lo, min(3, max(grouped)))
            L["card_chunk"] = lo + (seed % (hi - lo + 1))
        else:
            L["card_chunk"] = 0
        L["consensus"] = {"card_support": card_support, "inserts": inserts,
                          "stability": cons.get("stability"),
                          "typical_paragraph_run": typical,
                          "plan": plan[:40]}
        learned.append("skeleton")

    L["learned"] = learned
    L["skipped"] = [f for f in ALL_FACETS if f not in learned]
    return L


# ---------------------------------------------------------------- 验收：从渲染结果反读

def audit(html: str) -> dict:
    """反读渲染结果：文本实际用的颜色/字号 + 结构用的圆角/内边距/段距

    为什么文本单独用 text_runs：整页 style 里混着大量装饰用的字号（8px/11px/50px 圆角），
    直接统计会被装饰淹没。字体/配色这两维要量的是**读者真正读到的文字**。
    """
    from .verify import text_runs
    try:
        runs = text_runs(html)
    except Exception:
        runs = []
    tcolors, tsizes = Counter(), Counter()
    body_sizes = Counter()
    for r in runs:
        if r[0] == "text":
            if r[2]:
                tcolors[str(r[2]).lower()] += 1
            if r[3]:
                tsizes[r[3]] += 1
                # 第 54 批 B2：正文（>=30 字的长文本）单独统计字号档位。
                # 全量 text_sizes 混着装饰小字，永远收敛不了；验收要看的是"读到的正文几档"。
                if len(r[1] or "") >= 30:
                    body_sizes[r[3]] += 1
    base = _audit_styles(html)
    # 未解析的 {{token}} 会变成无效 CSS 且不报错 —— 必须在验收里显式抓出来
    base["unresolved"] = html.count("{{")
    base["text_colors"] = dict(tcolors)
    base["text_sizes"] = dict(tsizes)
    base["body_text_sizes"] = dict(body_sizes)
    base["text_runs"] = sum(1 for r in runs if r[0] == "text")
    return base


def _audit_styles(html: str) -> dict:
    """反读渲染结果的样式分布（颜色 / 字号 / 圆角 / 内边距 / 段距）"""
    import re
    colors, sizes, radii, pads, gaps = Counter(), Counter(), Counter(), Counter(), Counter()
    for m in re.finditer(r'style="([^"]*)"', html):
        st = {}
        for d in m.group(1).split(";"):
            if ":" in d:
                k, v = d.split(":", 1)
                st[k.strip().lower()] = v.strip()
        for k, v in st.items():
            if k == "color" or k.endswith("-color"):
                if v.startswith("#"):
                    colors[v.lower()] += 1
            elif k == "font-size":
                mm = re.match(r"([\d.]+)px", v)
                if mm:
                    sizes[float(mm.group(1))] += 1
            elif k.startswith("border-radius"):
                mm = re.match(r"([\d.]+)px", v)
                if mm:
                    radii[float(mm.group(1))] += 1
            elif k == "padding" or k.startswith("padding-"):
                for part in v.split():
                    mm = re.match(r"([\d.]+)px", part)
                    if mm:
                        pads[float(mm.group(1))] += 1
            elif k in ("margin-bottom", "margin"):
                mm = re.match(r"([\d.-]+)px", v)
                if mm and float(mm.group(1)) > 0:
                    gaps[float(mm.group(1))] += 1
    low = []
    for m in re.finditer(r'style="([^"]*)"', html):
        st = {}
        for d in m.group(1).split(";"):
            if ":" in d:
                k, v = d.split(":", 1)
                st[k.strip().lower()] = v.strip()
        fg, bg = st.get("color"), st.get("background-color")
        if fg and bg and fg.startswith("#") and bg.startswith("#"):
            r = _contrast(fg, bg)
            if r is not None and r < 3.0:
                low.append({"fg": fg, "bg": bg, "ratio": round(r, 2)})
    return {"colors": dict(colors), "sizes": dict(sizes), "radii": dict(radii),
            "pads": dict(pads), "gaps": dict(gaps),
            "distinct_colors": len(colors),
            "low_contrast": low[:6], "low_contrast_n": len(low)}


def _lum(hex_color: str) -> float | None:
    c = (hex_color or "").lstrip("#")
    if len(c) < 6:
        return None
    try:
        ch = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    except Exception:
        return None
    lin = [(x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4) for x in ch]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(fg: str, bg: str) -> float | None:
    a, b = _lum(fg), _lum(bg)
    if a is None or b is None:
        return None
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)
