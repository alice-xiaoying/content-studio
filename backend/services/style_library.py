# -*- coding: utf-8 -*-
"""风格库（style library）：把「学什么」落盘成可复用的 profile，并提供生成入口

设计要点
--------
1. **一份 profile 存 6 个维度的画像 + 勾选状态**：
       facets = {color: true, layout: true, skeleton: false, ...}
   "不勾"不是没数据，而是生成时不采样它（沿用目标文章自己的取值）。

2. **学到的是分布，不是样本**：
       profile["model"]["base"]      组件词汇 / 用法 / 参数区间 / 组合序列
       profile["model"]["consensus"] 跨篇聚合出的"主骨架 + 支持度 + 可选插入"
       profile["motion"]             采集到的 @keyframes（这批语料 0 个）
   生成时从分布里采样，所以同一份 profile 每次出的排布都不同。

3. **颜色可以自由，但要协调**：
       accent 变化超过 20° 时，自动把装饰件（svg/png/gif）按同样角度重着色，
       照片不动 —— 否则蓝横幅配橙字就是冷暖对冲。
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import uuid

from config import DATA_DIR

from .layout_compiler import (aggregate, assets, audit, build_profiles,
                              compile_article, make_layout, render)
from .layout_compiler.facets import ALL_FACETS, FACETS
from .layout_compiler.style import (color_coherence, compose, flow_units,
                                    hex_to_hsl)
from .layout_compiler.motion import summary as motion_summary

DIR = DATA_DIR / "style_profiles"
SAMPLES = DATA_DIR / "style_samples"


# ---------------------------------------------------------------- 存取

def _path(pid: str) -> str:
    return str(DIR / f"{pid}.json")


def _ensure():
    os.makedirs(DIR, exist_ok=True)


def list_profiles() -> list:
    _ensure()
    out = []
    for fn in sorted(os.listdir(DIR)):
        if not fn.endswith(".json"):
            continue
        p = DIR / fn
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            continue
        facets = d.get("facets") or {}
        mf = ((d.get("model") or {}).get("facets") or {})
        v = mf.get("voice") or {}
        # 第 54 批：前端要能一眼看出「这份画像能干什么」——
        # 以前只显示篇数，用户挂了一份 voice=False 的画像，以为写作会被影响，其实一点没生效。
        voice_ready = bool(facets.get("voice")) and bool(
            v.get("title_len") or v.get("para_len") or v.get("prose"))
        layout_ready = any(bool(facets.get(k)) for k in ("color", "typography", "layout", "skeleton"))
        out.append({
            "id": d.get("id"), "name": d.get("name"),
            "created_at": d.get("created_at"),
            "facets": facets,
            "docs": len(d.get("sources") or []),
            "stability": (d.get("model") or {}).get("_stability"),
            "kinds": (d.get("model") or {}).get("_kinds") or {},
            "motion": (d.get("motion") or {}).get("count", 0),
            "assets": (d.get("assets") or {}).get("by_role") or {},
            "voice_ready": voice_ready,
            "layout_ready": layout_ready,
            "dims": [k for k in ("color", "typography", "layout", "skeleton", "motion", "voice")
                     if facets.get(k)],
        })
    out.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    return out


def get(pid: str) -> dict | None:
    p = _path(pid)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save(model: dict) -> dict:
    _ensure()
    tmp = _path(model["id"]) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(model, f, ensure_ascii=False)
    os.replace(tmp, _path(model["id"]))
    return model


def delete(pid: str) -> bool:
    p = _path(pid)
    ok = False
    if os.path.exists(p):
        os.remove(p)
        ok = True
    # 样本原文也要一起清：否则 data/style_samples 会留下一堆孤儿目录
    sd = SAMPLES / pid
    if os.path.isdir(sd):
        import shutil
        shutil.rmtree(sd, ignore_errors=True)
    return ok


# ---------------------------------------------------------------- 合并

MERGE_ORDER = ("color", "typography", "layout", "skeleton", "motion", "voice")


def merge(ids: list, name: str = "") -> dict:
    """把几份互补画像合并成一份（默认：版式骨架来自版式画像 + 文风来自文风画像）

    为什么需要：实际学习时用户常常分成两次学 —— 一次只勾版式（排版准）、一次只勾文风
    （语气准）。以前只能二选一，等于"要么好看要么像自己写的"。
    合并规则（确定性，不做任何再学习）：
      · base / consensus / stats（版式载体）取**版式维度最多**的那份，保证 compose 能跑；
      · 每个维度若有别的画像带它的数据，就用那份的（文风取 voice 那份的 title_len/para_len/prose）；
      · facets 取并集，sources 叠加，方便追溯。
    """
    import copy
    models = []
    for pid in ids or []:
        m = get(str(pid))
        if not m:
            raise ValueError(f"画像不存在：{pid}")
        models.append(m)
    if len(models) < 2:
        raise ValueError("至少选两份画像才能合并")

    def _layout_score(m):
        f = m.get("facets") or {}
        return sum(1 for k in ("color", "typography", "layout", "skeleton") if f.get(k))

    carrier = max(models, key=_layout_score)
    merged = copy.deepcopy(carrier)
    merged["id"] = uuid.uuid4().hex[:10]
    merged["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    merged["name"] = (name or "").strip() or ("合并：" + " + ".join(m.get("name") or m["id"] for m in models))

    facets = {}
    for k in MERGE_ORDER:
        facets[k] = any(bool((m.get("facets") or {}).get(k)) for m in models)
    merged["facets"] = facets

    mfacets = merged.setdefault("model", {}).setdefault("facets", {})
    for k in MERGE_ORDER:
        if not facets[k]:
            continue
        for m in models:
            if not (m.get("facets") or {}).get(k):
                continue
            src = ((m.get("model") or {}).get("facets") or {}).get(k)
            if src:
                mfacets[k] = copy.deepcopy(src)
                break

    seen, sources = set(), []
    for m in models:
        for s in (m.get("sources") or []):
            key = (s.get("label"), s.get("title"), s.get("chars"))
            if key in seen:
                continue
            seen.add(key)
            sources.append(s)
    merged["sources"] = sources
    # 合并产物的可信度按"最弱的那份"算，别让 UI 显示成很稳
    stabs = [(m.get("model") or {}).get("_stability") for m in models]
    stabs = [x for x in stabs if isinstance(x, (int, float))]
    if stabs and isinstance(merged.get("model"), dict):
        merged["model"]["_stability"] = round(min(stabs), 3)
    merged["merged_from"] = [{"id": m["id"], "name": m.get("name")} for m in models]
    return save(merged)


# ---------------------------------------------------------------- 学习

def _samples_dir(pid: str) -> str:
    d = SAMPLES / pid
    os.makedirs(d, exist_ok=True)
    return str(d)


def save_samples(pid: str, docs: list) -> int:
    """把样本原文落盘

    为什么必须存：画像里的统计（组件分布/区间/共识）都是**有损压缩**，
    想"再学一批新样本"或"复核为什么学成这个样"，没有原文就只能从头再来。
    """
    d = _samples_dir(pid)
    n = 0
    for label, html in docs:
        h = hashlib.md5(html.encode("utf-8", "ignore")).hexdigest()[:10]
        path = os.path.join(d, f"{h}.html")
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
        n += 1
    return n


def load_samples(pid: str) -> list:
    d = SAMPLES / pid
    out = []
    if not os.path.isdir(d):
        return out
    for i, fn in enumerate(sorted(os.listdir(d))):
        if fn.endswith(".html"):
            with open(os.path.join(d, fn), encoding="utf-8") as f:
                out.append((f"s{i + 1}", f.read()))
    return out


def learn(name: str, docs: list, facets_enabled=None, pid: str | None = None) -> dict:
    """docs = [(label, html)] → profile

    至少要 1 篇；≥3 篇才算得出"结构稳定度"（同一位置几成文章都有这个块）。
    """
    docs = [(lbl, h) for lbl, h in docs if h and len(h) > 200]
    if not docs:
        raise ValueError("没有可用的样本（html 太短或为空）")

    import re as _re

    def _title(h: str) -> str:
        for pat in (r"var msg_title\s*=\s*[\"']([^\"']+)",
                    r'<meta property="og:title" content="([^"]+)"',
                    r"<title>([^<]*)</title>"):
            m = _re.search(pat, h)
            if m:
                return m.group(1).strip()
        return ""

    def _label_title(label: str) -> str:
        """样本 label 可能是真标题（抓链接时传进来的），也可能是占位名（样本1/新增2/链接3/旧0）。"""
        lab = (label or "").strip()
        if not lab or _re.match(r"^(样本|新增|链接|旧|a|s)\s*\d+$", lab):
            return ""
        return lab

    items = []
    for label, h in docs:
        # 标题必须取文章真标题：之前拿样本 label（"a1"）当标题，
        # 导致 voice 画像里"标题中位 2 字"这种荒唐结论。
        # 抓链接的场景正文片段里没有 og:title，所以 label 若是真标题就兜底用它。
        items.append((label, compile_article(h, title=_title(h) or _label_title(label))))

    built = build_profiles(items)
    cons = built.get("consensus") or aggregate.build(items)   # build_profiles 已经算过，别重复 LCS
    mot = {"keyframes": {}, "count": 0}
    for _lbl, sk in items:
        m = sk.get("motion") or {}
        if (m.get("count") or 0) > mot["count"]:
            mot = m

    # base 里带每篇的序列，体积大且不属于"风格"，剔掉只留统计
    base = built["base"]
    base_slim = {k: v for k, v in base.items() if k != "sequence"}

    enabled = {k: True for k in ALL_FACETS}
    if facets_enabled is not None:
        enabled = {k: (k in set(facets_enabled)) for k in ALL_FACETS}
    # 不可用的维度强制关掉（motion 没采到 keyframes 就学不了）
    enabled["motion"] = bool(mot.get("count")) and enabled.get("motion", False)
    # voice 不参与渲染，但画像（标题长度/段长/符号 + 文字描述）会喂给写作模型，
    # 所以它按用户勾选来，不再强制关闭。默认全勾时也是开的。
    enabled["voice"] = bool(enabled.get("voice", True))

    model = {
        "id": pid or uuid.uuid4().hex[:10],
        "name": (name or "未命名风格").strip()[:40],
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "facets": enabled,
        "facets_meta": {k: {"label": v["label"], "ready": v["ready"]} for k, v in FACETS.items()},
        "sources": [{"label": lbl, "chars": len(h),
                     "title": (dict(items).get(lbl) or {}).get("source", {}).get("title", "")}
                    for lbl, h in docs],
        "model": {"base": base_slim,
                  "facets": built["facets"],
                  "consensus": cons,
                  "_stability": cons.get("stability"),
                  "_kinds": base.get("kinds")},
        "motion": {"keyframes": mot.get("keyframes") or {}, "count": mot.get("count", 0)},
        "assets": assets.report(items[0][1]) if items else {},
        "stats": {"docs": len(items),
                  "units": sum(len(flow_units(sk["tree"], sk.get("tokens") or {}))
                               for _l, sk in items)},
    }
    save_samples(model["id"], docs)
    m = save(model)
    return m


def extend(pid: str, extra_docs: list) -> dict:
    """追加样本并重学：保留 id / 名称 / 已勾选维度，样本合并去重"""
    model = get(pid)
    if not model:
        return {}
    old = load_samples(pid)
    # 老 profile（样本落盘功能上线前建的）没有原文，此时"追加"会把原来的样本静默丢掉，
    # 画像是重算的 → 数据直接变味。宁可报错让用户重建。
    if not old and (model.get("sources") or []):
        raise ValueError("这个风格创建于「样本落盘」功能之前，没有原文可合并；"
                         "追加会丢掉原样本。请用原链接新建一份，或先删除后重建。")
    merged = [(f"旧{i}", h) for i, (_l, h) in enumerate(old)]
    merged += [(lbl, h) for lbl, h in extra_docs if h]
    if not merged:
        return model
    facets_on = [k for k, v in (model.get("facets") or {}).items() if v]
    new = learn(model.get("name") or "未命名", merged, facets_on, pid=pid)
    new["created_at"] = model.get("created_at") or new.get("created_at")
    new["extended_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    return save(new)


# ---------------------------------------------------------------- 生成

def _hue_delta(a: str, b: str) -> float:
    ha, hb = hex_to_hsl(a), hex_to_hsl(b)
    if not ha or not hb:
        return 0.0
    d = (hb[0] - ha[0] + 540) % 360 - 180
    return round(d, 1)


def compose_article(article_html: str, model: dict, seed: int = 0,
                    facets_on=None, retint: bool = True,
                    localize: bool = False) -> dict:
    """把一篇**新内容**套上 profile 的风格，返回 {html, plan, metrics}"""
    sk = compile_article(article_html)
    on = set(facets_on if facets_on is not None else
             [k for k, v in (model.get("facets") or {}).items() if v])

    # 请求了但这份画像**根本无法生效**的维度，不能算进 applied —— 否则面板显示"已应用动效"，
    # 实际一个字都没动（motion 无 keyframes）。
    # voice 不算 unavailable：它本来就不进渲染，价值在写作阶段（voice_hint 喂给写作模型），
    # 把它算成"已跳过"会让用户以为文风没生效。
    available = {"motion": bool((model.get("motion") or {}).get("count"))}
    unavailable = sorted(f for f in on if f in available and not available[f])
    on = {f for f in on if f not in unavailable}
    prompt_only = sorted(f for f in on if f == "voice")
    render_on = {f for f in on if f != "voice"}

    src_color = (sk.get("tokens") or {}).get("color") or {}
    L = make_layout(model["model"], sk, render_on, seed=seed)

    deg = 0.0
    if "color" in render_on and retint:
        deg = _hue_delta(src_color.get("accent") or "#2487ba", L["color"]["accent"])
        if abs(deg) >= 20:
            sk, n = assets.retint(sk, deg)
            L["retinted"] = n

    out = compose(sk, model["model"]["base"], L)
    out["motion"] = model.get("motion") or sk.get("motion") or {}

    # 素材本地化（可选）：外链防盗链/离线会空白；顺便用真实像素平移替代 CSS 滤镜
    asset_stats = None
    if localize:
        out, asset_stats = assets.localize(out, f"{model['id']}-{seed}", deg=deg)

    html = render(out)

    a = audit(html)
    co = color_coherence(L["color"], src_color.get("accent") or "#2487ba")
    return {
        "html": html,
        "plan": out.get("layout_plan") or {},
        "applied": sorted(render_on | ({"voice"} if prompt_only else set())),
        "prompt_only": prompt_only,
        "unavailable": unavailable,
        "skipped": sorted(set(ALL_FACETS) - on - set(unavailable)),
        "color": {"accent": L["color"]["accent"], "retint_deg": deg,
                  "coherence": co},
        "assets": asset_stats,
        "metrics": {
            "unresolved": a["unresolved"],
            "low_contrast": a["low_contrast_n"],
            "text_sizes": a["text_sizes"],
            "body_text_sizes": a.get("body_text_sizes") or {},
            "body_size_steps": len(a.get("body_text_sizes") or {}),
            "distinct_text_colors": len(a["text_colors"]),
            "palette_coverage": _palette_cov(a["text_colors"], L["color"]),
        },
    }


def _palette_cov(text_colors: dict, color: dict):
    """文本用色覆盖。极简文章正文没有显式颜色时是**分母为 0**，不应显示 0%（像失败了）"""
    if not text_colors:
        return None
    allowed = {str(color.get(k, "")).lower() for k in ("accent", "surface", "text")}
    allowed |= {"#ffffff", "#000000"}
    total = sum(text_colors.values()) or 1
    return round(sum(n for c, n in text_colors.items() if c in allowed) / total, 3)


def voice_hint(model: dict) -> str:
    """把"文章风格"画像翻译成**可直接喂给写作模型**的约束

    voice 维度不参与渲染（字体排布由编译器管），它的价值全在这段文字上：
    告诉模型"这个号的标题多长、段多长、爱用什么符号"，比笼统说"模仿风格"有用得多。

    两种来源并存：
      · 统计量（title_len / para_len / symbols）—— 编译器量出来的，稳定；
      · 文字描述（prose）—— 旧学习库用 AI 提炼的"标题句式/写作特征/结构骨架"，
        以及平时人写的备注。两者互补：统计量给硬约束，描述给语气与套路。
    """
    v = ((model.get("model") or {}).get("facets") or {}).get("voice") or {}
    tl, pl = v.get("title_len") or {}, v.get("para_len") or {}
    syms = v.get("symbols") or {}
    prose = v.get("prose") or {}
    lines = []
    if tl.get("median") and tl["median"] >= 8:
        lines.append(f"标题控制在 {max(12, tl['min'])}~{tl['max']} 字（中位 {tl['median']}），"
                     f"用「丨/｜」这类分隔符点缀栏目名")
    if pl.get("median"):
        lines.append(f"段落长度中位 {pl['median']} 字，最长不超过 {pl['max']} 字；"
                     f"短段落多、节奏快，避免大段连续文字")
    if syms:
        top = "、".join(k for k, _n in sorted(syms.items(), key=lambda x: -x[1])[:4])
        lines.append(f"常用标点/符号：{top}")
    # 旧学习库迁过来的文字描述（有则用，长度截断防止把 prompt 撑爆）
    for key, label in (("title_style", "标题写法"),
                       ("writing_style", "写作特征"),
                       ("structure", "结构骨架"),
                       ("opening_formula", "开头句式"),
                       ("closing_formula", "结尾句式")):
        val = (prose.get(key) or "").strip()
        if val:
            lines.append(f"{label}：{val[:300]}")
    if not lines:
        return ""
    lines.append("不要写总结式结尾；不要用『首先/其次/总之』这类连接词堆叠")
    return "\n".join(lines)


def preview_doc(model: dict, max_width: int = 420) -> str:
    """把 profile 的画像转成一段人能读的摘要（给前端展示）"""
    m = model.get("model") or {}
    base = m.get("base") or {}
    cons = m.get("consensus") or {}
    kinds = base.get("kinds") or {}
    rng = base.get("ranges") or {}
    return {
        "name": model.get("name"),
        "facets": model.get("facets") or {},
        "docs": len(model.get("sources") or []),
        "units": (model.get("stats") or {}).get("units"),
        "kinds": kinds,
        "ranges": {k: (v or {}).get("values") for k, v in rng.items()},
        "stability": cons.get("stability"),
        "medoid": cons.get("medoid"),
        "positions": [{"kind": p["kind"], "support": p["support"]}
                      for p in (cons.get("positions") or [])][:40],
        "motion": (model.get("motion") or {}).get("count", 0),
        "assets": (model.get("assets") or {}).get("by_role") or {},
        "sources": model.get("sources") or [],
        "voice_hint": voice_hint(model),
    }
