# -*- coding: utf-8 -*-
"""版式编译器 · 风格层（style model）

为什么要有这一层
----------------
`tree.py` 解决的是"**一模一样**"：结构逐节点等价，几何 0px 偏差。
但那只是下界——真做到一模一样，就退化成模板替换，不需要模型了。

用户要的是**风格**：大部分相似，一小部分不同。所以这一层不做复制，做**分布**：

    style = {
      词汇表 vocabulary : 有哪些组件（横幅/标题条/正文/卡片/图片组/分隔/署名）
      用法 usage        : 每种组件"怎么用颜色和间距"（主色当底还是当字色、圆角几档）
      区间 ranges       : 每个参数在语料里出现过的范围（间距 10~20、圆角 0/8/12、字号 15/16/17）
      组合 grammar      : 组件出现的顺序模式（封面→标题条→正文→卡片→图组→分隔→署名）
    }

实测依据（6 篇同账号推文）：主色出现了 **4 种**（#2487ba / #fb831c / #5f9cef / #ff8124），
但"主色用法"高度一致：标题条用主色填充、正文用深灰、浅底块用主色低透明度。
→ **风格是规则，不是色值。** 所以换一篇推文，颜色可以变，排布逻辑不变。

生成侧的产物不是 HTML，而是一份 **plan**（选哪些块 / 每种块用哪个 flavor / 参数取多少），
渲染仍然交给 tree.render()。这样"模型只做决策，代码保证版式"。
"""

from __future__ import annotations

import colorsys
import copy
import random
import re
from collections import Counter, defaultdict

from .styles import parse_style, _split_decl
from .tree import resolve

# ---------------------------------------------------------------- 颜色工具

def hex_to_hsl(h: str):
    h = (h or "").lstrip("#")
    if len(h) < 6:
        return None
    try:
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except Exception:
        return None
    hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
    return hh * 360, ss * 100, ll * 100


def hsl_to_hex(hh: float, ss: float, ll: float) -> str:
    r, g, b = colorsys.hls_to_rgb((hh % 360) / 360, ll / 100, ss / 100)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def shift_hue(hex_color: str, deg: float, sat_mul: float = 1.0, light_add: float = 0.0) -> str:
    hsl = hex_to_hsl(hex_color)
    if not hsl:
        return hex_color
    hh, ss, ll = hsl
    return hsl_to_hex(hh + deg, max(0, min(100, ss * sat_mul)), max(0, min(100, ll + light_add)))


def mix(a: str, b: str, t: float) -> str:
    """a→b 线性混合，t=0 得 a"""
    ca, cb = (a or "").lstrip("#"), (b or "").lstrip("#")
    if len(ca) < 6 or len(cb) < 6:
        return a
    out = []
    for i in (0, 2, 4):
        x = int(ca[i:i + 2], 16)
        y = int(cb[i:i + 2], 16)
        out.append(round(x + (y - x) * t))
    return "#%02x%02x%02x" % tuple(out)


# ---------------------------------------------------------------- 样式字符串操作

def get_decl(style: str, prop: str):
    for d in _split_decl(style or ""):
        if ":" not in d:
            continue
        k, v = d.split(":", 1)
        if k.strip().lower() == prop:
            return v.strip()
    return None


def set_decl(style: str, prop: str, value: str) -> str:
    """替换或追加一条声明，其余声明原样保留（顺序不乱）"""
    style = style or ""
    decls = _split_decl(style)
    out, done = [], False
    for d in decls:
        if ":" in d and d.split(":", 1)[0].strip().lower() == prop:
            out.append(f"{prop}: {value}")
            done = True
        else:
            out.append(d)
    if not done:
        out.append(f"{prop}: {value}")
    return "; ".join(out)


def del_decl(style: str, prop: str) -> str:
    return "; ".join(d for d in _split_decl(style or "")
                     if not (":" in d and d.split(":", 1)[0].strip().lower() == prop))


def scale_decl(style: str, props, factor: float) -> str:
    out = []
    for d in _split_decl(style or ""):
        if ":" not in d:
            out.append(d)
            continue
        k, v = d.split(":", 1)
        kk = k.strip().lower()
        if any(kk == p or kk.startswith(p) for p in props):
            vv = v.strip()
            try:
                num = float(vv.replace("px", "").strip())
                unit = "px" if vv.endswith("px") else ""
                out.append(f"{k.strip()}: {num * factor:g}{unit}")
                continue
            except Exception:
                pass
        out.append(d)
    return "; ".join(out)


# ---------------------------------------------------------------- 组件识别

def _num(style: dict, key, default=0.0):
    v = style.get(key)
    return float(v) if isinstance(v, (int, float)) else default


def _text(n: dict) -> str:
    s = n.get("x") or ""
    for c in n.get("c") or []:
        s += _text(c)
    return s


def _imgs(n: dict) -> int:
    c = 1 if n["t"] == "img" else 0
    for k in n.get("c") or []:
        c += _imgs(k)
    return c


def _maxdepth(n: dict) -> int:
    kids = n.get("c") or []
    return 1 + (max((_maxdepth(k) for k in kids), default=0) if kids else 0)


def slot_texts(tree: dict) -> list:
    """按阅读顺序收集所有文字片段"""
    out = []

    def walk(n):
        x = (n.get("x") or "").strip()
        if x:
            out.append(x)
        for c in n.get("c") or []:
            walk(c)
    walk(tree)
    return out


def _visible_kids(n: dict) -> list:
    out = []
    for k in n.get("c") or []:
        if k["t"] in ("script", "style", "mp-style-type"):
            continue
        s = k.get("s") or ""
        if "display: none" in s or "display:none" in s:
            continue
        out.append(k)
    return out


def flow_container(tree: dict) -> dict:
    """内容流容器：**孩子最多**的那一层（同层取最浅）

    踩过的坑：不能只"穿过单子节点的壳"——a2/a4 的根 div 有 2 个孩子（正文 section
    + 一个 display:none 的 mp-style-type），一路下来只能拿到 2 个"单元"，
    风格画像直接失真（6 篇里 5 篇只剩 2 个单元）。
    也不能无限下钻——a1 的第 3 层是装饰用 grid（12 张旋转图），会被当成 12 个块。
    正确做法：把不可见/样式表节点过滤掉，在有限深度内取"孩子数最多、且最浅"的容器。
    """
    best, best_key = tree, (0, 0)
    stack = [(tree, 0)]
    while stack:
        node, depth = stack.pop()
        if depth > 5:
            continue
        kids = _visible_kids(node)
        key = (len(kids), -depth)
        if key > best_key:
            best, best_key = node, key
        for k in kids:
            stack.append((k, depth + 1))
    return best


def _agg(n: dict, tokens: dict) -> dict:
    """把一个单元的**子树聚合**成风格特征

    踩过的坑：只看单元自身的 style 会漏掉一切——公众号里字号挂在 span 上、
    底色和圆角挂在里层 section 上，单元壳往往是个 `box-sizing:border-box` 空壳。
    实测：只看自身 → 圆角档、内边距档全是 None，标题一律被当成正文。
    """
    agg = {"radius": 0.0, "pad": 0.0, "border": 0.0, "bg": None,
           "sizes": Counter(), "weights": Counter(), "aligns": Counter(),
           "lh": Counter(), "margin_b": Counter(), "text_nodes": 0}
    stack = [n]
    while stack:
        cur = stack.pop()
        st = parse_style(resolve(cur.get("s") or "", tokens))
        bg = st.get("background-color")
        if bg and bg not in ("#ffffff", "rgba(0,0,0,0)", "transparent"):
            agg["bg"] = bg
        for k, v in st.items():
            if k.startswith("border-radius") and isinstance(v, (int, float)):
                agg["radius"] = max(agg["radius"], float(v))
            if k.startswith("padding") and isinstance(v, (int, float)):
                agg["pad"] = max(agg["pad"], float(v))
            if k.startswith("border") and k.endswith("-width") and isinstance(v, (int, float)):
                agg["border"] = max(agg["border"], float(v))
            if k == "margin-bottom" and isinstance(v, (int, float)):
                agg["margin_b"][float(v)] += 1
        direct = (cur.get("x") or "").strip()
        if direct:
            agg["text_nodes"] += 1
            if isinstance(st.get("font-size"), (int, float)):
                agg["sizes"][float(st["font-size"])] += 1
            if isinstance(st.get("font-weight"), (int, float)):
                agg["weights"][float(st["font-weight"])] += 1
            if st.get("text-align"):
                agg["aligns"][st["text-align"]] += 1
            if st.get("line-height"):
                agg["lh"][str(st["line-height"])] += 1
        for k in cur.get("c") or []:
            stack.append(k)
    return agg


def unit_kind(n: dict, tokens: dict, index: int, total: int, agg: dict | None = None) -> str:
    """组件类型（风格视角：只看形态与用法，不看内容主题）"""
    agg = agg or _agg(n, tokens)
    text = _text(n).strip()
    imgs = _imgs(n)
    size = agg["sizes"].most_common(1)[0][0] if agg["sizes"] else 0
    weight = agg["weights"].most_common(1)[0][0] if agg["weights"] else 400
    has_bg = bool(agg["bg"])
    style_src = n.get("s") or ""
    grid = "grid" in style_src or "flex" in style_src

    if imgs and len(text) < 6:
        if imgs >= 3 and grid:
            return "gallery"
        if grid or _maxdepth(n) > 5:
            return "decor"
        return "image"
    if not text and not imgs:
        return "spacer"
    if len(text) <= 30 and (size >= 18 or weight >= 700):
        return "title"
    if has_bg:
        return "callout" if len(text) <= 120 else "card"
    # 署名只能在"文章够长 + 位置靠后"时成立：
    # 旧条件 index >= total-4 在 total<=4 的短文里对**每个块**都成立，
    # 导致 2 段文字的极简文章全被当成署名（正文字号/行高/对齐一个都没套）。
    if len(text) <= 40 and total >= 6 and index >= total - 4:
        return "sign"
    if grid:
        return "composite"
    return "paragraph"


def unit_feat(n: dict, tokens: dict, index: int, total: int) -> dict:
    agg = _agg(n, tokens)
    kind = unit_kind(n, tokens, index, total, agg)
    gap = agg["margin_b"].most_common(1)[0][0] if agg["margin_b"] else 0.0
    return {
        "kind": kind,
        "bg": agg["bg"] or "",
        "has_bg": bool(agg["bg"]),
        "radius": round(agg["radius"], 1),
        "pad": round(agg["pad"], 1),
        "border": round(agg["border"], 1),
        "fs": (agg["sizes"].most_common(1)[0][0] if agg["sizes"] else 0.0),
        "fw": (agg["weights"].most_common(1)[0][0] if agg["weights"] else 400.0),
        "lh": (agg["lh"].most_common(1)[0][0] if agg["lh"] else None),
        "align": (agg["aligns"].most_common(1)[0][0] if agg["aligns"] else ""),
        "text_len": len(_text(n).strip()),
        "imgs": _imgs(n),
        "depth": _maxdepth(n),
        "margin_b": float(gap),
    }


def flow_units(tree: dict, tokens: dict) -> list:
    fc = flow_container(tree)
    # 必须和 flow_container 用同一把筛子（_visible_kids）：
    # 旧写法只排掉 script/style，于是 `display:none` 的 mp-style-type 之类也进了单元表，
    # 被 unit_kind 判成 spacer —— 画像里凭空多出"间隔块"，序列/转移统计全被污染。
    kids = _visible_kids(fc)
    total = len(kids)
    return [{"node": k, "feat": unit_feat(k, tokens, i, total)} for i, k in enumerate(kids)]


# ---------------------------------------------------------------- 风格画像

def build_profile(items: list) -> dict:
    """items = [(name, skeleton), ...] → 风格画像"""
    kinds = Counter()
    feats_by_kind = defaultdict(list)
    seqs = {}
    fonts = Counter()
    radii = Counter()
    pads = Counter()
    gaps = Counter()
    accents = {}

    for name, sk in items:
        toks = sk.get("tokens") or {}
        accents[name] = (toks.get("color") or {}).get("accent")
        units = flow_units(sk["tree"], toks)
        seq = []
        for u in units:
            f = u["feat"]
            kinds[f["kind"]] += 1
            feats_by_kind[f["kind"]].append(f)
            seq.append(f["kind"])
            if f["fs"]:
                fonts[f["fs"]] += 1
            radii[f["radius"]] += 1
            pads[f["pad"]] += 1
            if f["margin_b"]:
                gaps[f["margin_b"]] += 1
        seqs[name] = seq

    def rng(counter):
        vals = [v for v, n in counter.items() if v]
        if not vals:
            return {}
        vals.sort()
        return {"min": vals[0], "max": vals[-1], "median": vals[len(vals) // 2],
                "values": sorted(set(vals)), "dist": dict(counter)}

    # 组件"用法"：同一种 kind 在不同篇里用什么底色/对齐/圆角
    usage = {}
    for k, rows in feats_by_kind.items():
        usage[k] = {
            "count": len(rows),
            "bg_ratio": round(sum(1 for r in rows if r["has_bg"]) / len(rows), 2),
            "radius": sorted({r["radius"] for r in rows}),
            "pad": sorted({r["pad"] for r in rows}),
            "align": dict(Counter(r["align"] for r in rows)),
            "fs": sorted({r["fs"] for r in rows if r["fs"]}),
            "fw": sorted({r["fw"] for r in rows}),
            "avg_len": round(sum(r["text_len"] for r in rows) / len(rows)),
        }

    # 组合语法：相邻组件类型转移
    trans = Counter()
    for seq in seqs.values():
        for a, b in zip(seq, seq[1:]):
            trans[(a, b)] += 1

    return {
        "docs": [n for n, _ in items],
        "accents": accents,
        "kinds": dict(kinds),
        "kinds_present": sorted(kinds),
        "usage": usage,
        "sequence": seqs,
        "transitions": [{"from": a, "to": b, "n": n} for (a, b), n in trans.most_common(20)],
        "ranges": {"font_size": rng(fonts), "radius": rng(radii),
                   "padding": rng(pads), "gap": rng(gaps)},
        "unit_counts": {n: len(s) for n, s in seqs.items()},
    }


def summarize(profile: dict) -> str:
    r = profile["ranges"]
    lines = []
    lines.append(f"语料 {len(profile['docs'])} 篇，共 {sum(profile['kinds'].values())} 个流单元，"
                 f"{len(profile['kinds'])} 种组件")
    lines.append("组件分布：" + "、".join(f"{k}×{v}" for k, v in
                                     sorted(profile["kinds"].items(), key=lambda x: -x[1])))
    lines.append(f"字号档：{r['font_size'].get('values')}")
    lines.append(f"圆角档：{r['radius'].get('values')}")
    lines.append(f"内边距档：{r['padding'].get('values')}")
    lines.append(f"段间距档：{r['gap'].get('values')}")
    lines.append("主色（同账号却各不相同）：" + "、".join(
        f"{k}={v}" for k, v in profile["accents"].items()))
    return "\n".join(lines)


# ---------------------------------------------------------------- 变体：风格参数

def sample_layout(profile: dict, seed: int = 0, recipe: str = "balanced",
                  anchor_accent: str = "#2487ba") -> dict:
    """从画像里**采样一套排布**（同一篇内容，每次采出来的排布不同）

    注意：这里**不含颜色**。按产品定义，颜色不属于风格——
    只要整体协调（不冷暖对冲、不撞色），换成什么色都行。
    所以颜色单独作为 `color` 参数放在最后，只受"协调性"约束，不受语料约束。
    """
    rnd = random.Random(seed)
    r = profile["ranges"]
    fonts = [v for v in (r["font_size"].get("values") or []) if 12 <= v <= 18] or [15]
    radii = [v for v in (r["radius"].get("values") or []) if 0 <= v <= 24] or [8]
    pads = [v for v in (r["padding"].get("values") or []) if 3 <= v <= 30] or [12]
    gaps = [v for v in (r["gap"].get("values") or []) if 2 <= v <= 40] or [12]

    # 颜色：不参与风格指标。这里只做"协调"选择——
    #   色相在装饰图色相 ±40° 内（再远就会和横幅图冷暖对冲，除非换素材）
    #   明度/饱和度保持在同一档
    anchor_hsl = hex_to_hsl(anchor_accent) or (210, 60, 45)
    hue_shift = {"balanced": rnd.choice([0, 12, -12, 24]),
                 "warm": rnd.choice([20, 30, 38]),
                 "cool": rnd.choice([-20, -30, -38])}.get(recipe, 0)
    accent = hsl_to_hex(anchor_hsl[0] + hue_shift,
                        max(35, min(80, anchor_hsl[1] * rnd.choice([0.95, 1.0, 1.08]))),
                        max(30, min(60, anchor_hsl[2] + rnd.choice([-4, 0, 4]))))

    return {
        "recipe": recipe,
        "seed": seed,
        # ---- 排布（属于风格，会被量） ----
        "body": rnd.choice(fonts),
        "radius": rnd.choice(radii),
        "pad": rnd.choice(pads),
        "gap": rnd.choice(gaps),
        "line_height": rnd.choice([1.75, 1.85, 1.95, 2.05]),
        "align_body": rnd.choice(["justify", "justify", "left"]),
        "card_mode": rnd.choice(["none", "group", "group"]),
        # 每几张连续正文并成一张卡。0 = 不拆（旧行为：一整段正文合成一张大卡）。
        # 真实值是"按共识算出来的典型段数"，见 facets.make_layout 的 skeleton 分支。
        "card_chunk": 0,
        "divider": rnd.choice(["none", "line", "chip"]),
        "divider_every": rnd.choice([5, 6, 7]),
        "img_inset": rnd.choice([0, 0, 3]),      # 0=通栏，3=左右各 3%
        "img_radius": rnd.choice([0, 0, rnd.choice(radii)]),
        # ---- 颜色（自由参数，不属于风格） ----
        "color": {
            "accent": accent,
            "accent_soft": mix(accent, "#ffffff", 0.25),
            "surface": mix(accent, "#ffffff", 0.93),
            "text": "#3e3e3e",
        },
    }


def color_coherence(colors: dict, anchor: str | None = None) -> dict:
    """颜色协调性（**与语料无关**：只问"整体打不打架"）

    三条硬约束：
      1. 主色只有一个（浅色底必须是它的浅化，不能是另一套色）
      2. 冷暖一致（和装饰图锚点色相相差 ≤ 60°）
      3. 文字对底色有足够对比
    """
    accent = colors.get("accent") or "#000000"
    surface = colors.get("surface") or "#ffffff"
    text = colors.get("text") or "#000000"
    ha, hs, hl = hex_to_hsl(accent) or (0, 0, 0)
    anx = hex_to_hsl(anchor) if anchor else None
    hue_gap = None
    if anx:
        d = abs(ha - anx[0])
        hue_gap = round(min(d, 360 - d), 1)

    # 浅色底是否就是主色的浅化（色相接近）
    hsrf = hex_to_hsl(surface)
    surf_ok = True
    if hsrf and hsrf[1] > 8:
        d2 = abs(ha - hsrf[0])
        surf_ok = min(d2, 360 - d2) <= 25

    def lum(h):
        # WCAG 相对亮度：必须做 sRGB 反伽马，否则亮色底会被算成低对比
        c = h.lstrip("#")
        ch = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        lin = [(x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4) for x in ch]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    contrast = round((max(lum(text), lum(surface)) + 0.05) /
                     (min(lum(text), lum(surface)) + 0.05), 2)
    return {
        "accent_hue": round(ha, 1),
        "anchor_hue": round(anx[0], 1) if anx else None,
        "hue_gap": hue_gap,
        "warm_cool_ok": (hue_gap is None) or hue_gap <= 60,
        "surface_is_tint": surf_ok,
        "text_contrast": contrast,
        "contrast_ok": contrast >= 4.5,
        "ok": surf_ok and ((hue_gap is None) or hue_gap <= 60) and contrast >= 4.5,
    }


# ---------------------------------------------------------------- 字号收敛（第 54 批 B2）

# 现场问题：装配后正文区出现 9/10/11/12/14/15/19/20px 共 8 档字号，
# 装饰小字和正文混在同一视觉层里，读起来"花"。AI 的内联样式无法靠提示词收敛，
# 只能在渲染前做确定性归并：把 **>=12px 的文字字号** 吸到以画像正文字号为核心的 4 级阶梯上。
# <12px 一律视为装饰（角标/水印/注脚）原样保留 —— 把它们抬到正文大小反而会破坏设计。
TYPE_SNAP_MIN = 12.0


def type_ladder(body: float):
    b = float(body or 15)
    steps = sorted({max(11.0, round(b - 3, 1)), round(b, 1), round(b + 5, 1), round(b + 10, 1)})
    return steps


def _snap_font_size(val, ladder):
    try:
        v = float(val)
    except (TypeError, ValueError):
        return None
    if v < TYPE_SNAP_MIN:
        return None
    best = min(ladder, key=lambda x: abs(x - v))
    return best if abs(best - v) >= 0.5 else None


def converge_type(tree: dict, body: float):
    """把树里写死的文字字号吸到 4 级阶梯（正文/小一号/大一号/标题），返回 (改动数, 阶梯)"""
    ladder = type_ladder(body)
    changed = 0

    def walk(n):
        nonlocal changed
        s = n.get("s")
        if s:
            m = re.search(r"font-size\s*:\s*([0-9.]+)px", s, re.I)
            if m:
                new = _snap_font_size(m.group(1), ladder)
                if new is not None:
                    n["s"] = re.sub(r"(font-size\s*:\s*)[0-9.]+px",
                                    lambda mm: f"{mm.group(1)}{new:g}px", s, count=1, flags=re.I)
                    changed += 1
        for c in n.get("c") or []:
            walk(c)

    walk(tree)
    return changed, ladder


# ---------------------------------------------------------------- 变体：重组

def _clone(n: dict) -> dict:
    return copy.deepcopy(n)



def _restyle_paragraph(n: dict, L: dict) -> dict:
    """正文：字号/行高/对齐/段距按采样值重写，其余声明原样保留"""
    s = n.get("s") or ""
    s = set_decl(s, "font-size", "{{type.body}}")
    s = set_decl(s, "line-height", f"{L['line_height']:g}")
    s = set_decl(s, "text-align", L["align_body"])
    s = set_decl(s, "margin-bottom", f"{L['gap']:g}px")
    s = set_decl(s, "color", "{{color.text}}")
    n["s"] = s
    return n


def _wrap_card(children: list, L: dict) -> dict:
    """把若干连续正文包成卡片——这是语料里真实存在的组织方式（a2/a5 有 card×8）"""
    pad = L["pad"]
    return {
        "t": "section",
        "s": (f"background-color: {{{{color.surface}}}}; border-radius: {L['radius']:g}px; "
              f"padding: {pad:g}px {pad + 2:g}px; margin: 0px 0px {L['gap']:g}px 0px; "
              f"box-sizing: border-box;"),
        "c": children,
    }


def _divider_node(L: dict, mode: str) -> dict:
    """栏间分隔——语料里两种形态：细线（a4）与短色块"""
    if mode == "chip":
        return {"t": "section",
                "s": f"margin: {L['gap']:g}px 0px; text-align: center; line-height: 0;",
                "c": [{"t": "section",
                       "s": ("display: inline-block; width: 46px; height: 4px; "
                             "border-radius: 2px; background-color: {{color.accent}};")}]}
    return {"t": "section",
            "s": (f"margin: {L['gap']:g}px 0px; height: 1px; "
                  f"background-color: {{{{color.accent_soft}}}}; line-height: 0;")}


def _restyle_image(n: dict, L: dict) -> dict:
    """图片处理：通栏 or 内缩，圆角按采样值（语料里 a2/a4 是 width:90% 内缩）"""
    s = n.get("s") or ""
    if L["img_inset"]:
        s = set_decl(s, "width", f"{100 - L['img_inset'] * 2}%")
        s = set_decl(s, "margin-left", f"{L['img_inset']}%")
        s = set_decl(s, "margin-right", f"{L['img_inset']}%")
    if L["img_radius"]:
        s = set_decl(s, "border-radius", f"{L['img_radius']:g}px")
        s = set_decl(s, "overflow", "hidden")
    s = set_decl(s, "margin-bottom", f"{L['gap']:g}px")
    n["s"] = s
    return n


def _restyle_container(n: dict, L: dict) -> dict:
    """卡片/色块：圆角、内边距、段距按采样值"""
    s = n.get("s") or ""
    s = set_decl(s, "border-radius", f"{L['radius']:g}px")
    s = set_decl(s, "padding", f"{L['pad']:g}px {L['pad'] + 2:g}px")
    s = set_decl(s, "margin-bottom", f"{L['gap']:g}px")
    n["s"] = s
    return n


def compose(source_sk: dict, profile: dict, L: dict) -> dict:
    """把一篇的**内容**按采样到的**排布**重排，返回新的 skeleton

    动三件事，全都在"排布"范畴：
      1. 组织：连续正文是否合并成卡片；栏间是否加分隔
      2. 节奏：字号/行高/段距/内边距/圆角/图片内缩，取语料观测区间内的值
      3. 颜色：自由参数（不在风格指标内），只保证整体协调
    内容（文字、图片、顺序）一律不动。
    """
    tree = _clone(source_sk["tree"])
    toks = source_sk.get("tokens") or {}
    units = flow_units(tree, toks)
    fc = flow_container(tree)

    new_kids, para_buf = [], []
    groups = 0

    def flush():
        nonlocal para_buf, groups
        if not para_buf:
            return
        if L["card_mode"] != "group":
            new_kids.extend(para_buf)
            para_buf = []
            return
        # 按 card_chunk 切块：语料里"几张正文一张卡"是有习惯的（实测这个号是 2 段一卡），
        # 早期实现把整段连续正文包成一张大卡 —— 那是"合并"，不是"按共识重排"。
        chunk = int(L.get("card_chunk") or 0)
        if chunk < 2:
            if len(para_buf) >= 2:
                new_kids.append(_wrap_card(para_buf, L))
                groups += 1
            else:
                new_kids.extend(para_buf)
        else:
            for i in range(0, len(para_buf), chunk):
                part = para_buf[i:i + chunk]
                if len(part) >= 2:
                    new_kids.append(_wrap_card(part, L))
                    groups += 1
                else:
                    new_kids.extend(part)
        para_buf = []

    for i, u in enumerate(units):
        n, f = u["node"], u["feat"]
        kind = f["kind"]

        if kind == "paragraph":
            para_buf.append(_restyle_paragraph(_clone(n), L))
            continue
        flush()

        if kind in ("card", "callout"):
            new_kids.append(_restyle_container(_clone(n), L))
        elif kind in ("image", "gallery"):
            new_kids.append(_restyle_image(_clone(n), L))
            # divider_every 是采样出来的节奏参数（5/6/7），旧代码这里却写死 6 ——
            # 采到的值只写进 layout_plan 给人看，实际没生效（"看着能调、其实不调"）。
            every = int(L.get("divider_every") or 6)
            if L["divider"] != "none" and i and i % every == 0:
                new_kids.append(_divider_node(L, L["divider"]))
        elif kind == "sign":
            m = _clone(n)
            m["s"] = set_decl(m.get("s") or "", "margin-top", f"{L['gap']:g}px")
            new_kids.append(m)
        elif kind == "title":
            if L["divider"] != "none" and i > 0:
                new_kids.append(_divider_node(L, L["divider"]))
            new_kids.append(_clone(n))
        else:
            new_kids.append(_clone(n))
    flush()

    fc.pop("x", None)          # 原容器若有前导文本，重排后会变成孤立空白
    fc["c"] = new_kids

    out = copy.deepcopy(source_sk)
    out["tree"] = tree
    c = L["color"]
    # ⚠️ 必须**合并**而不是替换：原文里可能有 text_muted/accent_soft 等别的 token，
    # 直接换掉会让它们变成未解析的 {{...}} 写进 HTML（无效 CSS，静默失效）。
    new_tokens = copy.deepcopy(toks)
    colors = dict(new_tokens.get("color") or {})
    colors.update({"text": c["text"], "accent": c["accent"],
                   "accent_soft": c["accent_soft"], "surface": c["surface"]})
    if c.get("border"):
        colors["border"] = c["border"]
    new_tokens["color"] = colors
    types = dict(new_tokens.get("type") or {})
    types.update({"body": L["body"], "heading": L["body"] + 5})
    new_tokens["type"] = types
    out["tokens"] = new_tokens
    # 字号收敛：AI 遗留的 8 档字号 → 以正文字号为核心的 4 级阶梯（只动 >=12px 的文字）
    snapped, ladder = converge_type(tree, L["body"])
    out["layout_plan"] = {
        "recipe": L["recipe"], "seed": L["seed"],
        "body": L["body"], "line_height": L["line_height"], "align_body": L["align_body"],
        "radius": L["radius"], "pad": L["pad"], "gap": L["gap"],
        "card_mode": L["card_mode"], "card_chunk": L.get("card_chunk", 0),
        "divider": L["divider"], "divider_every": L.get("divider_every"),
        "img_inset": L["img_inset"], "img_radius": L["img_radius"],
        "units_before": len(units), "units_after": len(new_kids),
        "cards_created": groups,
        "consensus": L.get("consensus"),
        "accent": c["accent"],
        "type_ladder": ladder,
        "type_snapped": snapped,
    }
    return out
