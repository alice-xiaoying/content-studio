# -*- coding: utf-8 -*-
"""
骨架产线接口：规划 → 校验 → 渲染 → 自检
=========================================
把"AI 出结构"和"代码出样式"接起来。
"""
from __future__ import annotations
import json
import re

from . import article_skeleton as S

# 允许的块类型（白名单，防止 AI 自由发挥）
BLOCK_TYPES = {"body", "gallery", "quote", "divider", "columns", "stats", "steps",
               "note", "timeline", "pill"}

# 章节头的画法白名单 —— 必须与 article_skeleton.sec_head / wechat_components 一致。
# skew/rule 是老值，渲染时会映射成 stack/badge，保留是为了读旧 plan。
HEAD_KINDS = {"wave", "badge", "stack", "ghost", "tag", "part", "skew", "rule"}


def _quote_text(b: dict) -> str:
    """引文块取文本：老写法是 text，新写法是多行 lines。"""
    if b.get("text"):
        return b["text"]
    return "\n".join(b.get("lines") or [])


def parse_plan(raw: str) -> dict | None:
    """从 AI 输出里抠出 JSON（容忍 ```json 围栏、前后废话）。"""
    if not raw:
        return None
    s = raw.strip()
    # 去围栏
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    # 取第一个完整 JSON 对象
    i = s.find("{")
    if i < 0:
        return None
    depth, end = 0, None
    for k in range(i, len(s)):
        if s[k] == "{":
            depth += 1
        elif s[k] == "}":
            depth -= 1
            if depth == 0:
                end = k + 1
                break
    if end is None:
        return None
    try:
        return json.loads(s[i:end])
    except json.JSONDecodeError:
        return None


def validate(plan: dict) -> tuple[dict, list]:
    """
    结构校验 + 自动修补。返回 (修好的 plan, 问题列表)。
    宁可自动修，也不要整篇重跑 —— 重跑一次要 2 分钟。
    """
    issues = []
    if not isinstance(plan, dict):
        return {}, ["plan 不是对象"]

    # 必需字段
    for k, dv in (("kicker", ""), ("title", ""), ("sub", ""),
                  ("meta", ""), ("ghost", ""), ("watermark", "")):
        if not plan.get(k):
            plan[k] = dv

    secs = plan.get("sections") or []
    if not isinstance(secs, list):
        secs = []
        issues.append("sections 不是数组")
    # 章节写成字符串数组（["一、背景","二、赛程"]）是 AI 最常见的格式抖动。
    # 以前这些元素会在下面 s.get("head") 处 AttributeError，整条骨架链崩掉、
    # 静默退回整篇 LLM 直出；就算不崩也会被丢掉，正文全空。
    # 这里收成"只有标题的章节"——至少章节结构在，正文由后续补。
    fixed = []
    for s in secs:
        if isinstance(s, dict):
            fixed.append(s)
        elif isinstance(s, str) and s.strip():
            fixed.append({"title": s.strip(), "paras": []})
            issues.append(f"章节「{s.strip()[:12]}」是字符串 → 已按标题收下")
    if fixed and len(fixed) != len(secs):
        issues.append(f"sections 混用类型：{len(secs)} 项里保留 {len(fixed)} 项")
    secs = fixed
    plan["sections"] = secs

    # 章节数（第 75 批）：段数由用户的文章决定，不再硬截到 5。
    # 用户原话："用户给出了几段，就根据文章去分段"。只有 AI 自己写、
    # 一段都没有时才提示 —— 那是缺内容，不是段数超标。
    if len(secs) < 1:
        issues.append("没有章节")

    # head 统一（取出现最多的那个）
    # ⚠️ 白名单必须和渲染器支持的种类**完全一致**。第 66 批之前这里写死成
    # ("skew","rule")，组件库新增的 wave/badge/stack/ghost/tag/part 全被判非法、
    # 一律回落成 skew —— 于是 AI 输出什么都是同一个章节头，"新组件接不进产线"。
    # ⚠️ 只取 dict 章节：AI 有时把 sections 写成字符串数组
    # （["一、背景","二、赛程"]，合法 JSON），`s.get` 会 AttributeError
    # 把整条骨架链炸掉，前端只看到"降级成普通文本"。
    heads = [s.get("head") for s in secs
             if isinstance(s, dict) and s.get("head") in HEAD_KINDS]
    default_head = max(set(heads), key=heads.count) if heads else "wave"
    if len(set(heads)) > 1:
        issues.append(f"head 混用 {set(heads)} → 统一为 {default_head}")

    clean_secs = []
    for i, s in enumerate(secs, 1):
        if not isinstance(s, dict):
            continue
        title = (s.get("title") or "").strip()
        if not title:
            issues.append(f"第 {i} 章缺 title，丢弃")
            continue
        no = str(s.get("no") or f"{i:02d}").strip()
        if not re.fullmatch(r"\d{1,2}", no):
            no = f"{i:02d}"
        blocks = []
        gcount = 0
        for b in (s.get("blocks") or []):
            if not isinstance(b, dict):
                continue
            ty = b.get("type")
            if ty not in BLOCK_TYPES:
                issues.append(f"第 {i} 章有非法块类型 {ty}，丢弃")
                continue
            if ty == "gallery":
                gcount += 1
                if gcount > 1:
                    issues.append(f"第 {i} 章图组 > 1，丢弃多余的")
                    continue
                if not b.get("imgs"):
                    continue
            if ty == "body":
                paras = [p for p in (b.get("paras") or []) if str(p).strip()]
                if not paras:
                    continue
                b["paras"] = paras
            elif ty in ("columns", "stats", "steps"):
                items = [x for x in (b.get("items") or []) if isinstance(x, dict)]
                # 按类型校验必需字段
                if ty == "stats":
                    items = [x for x in items if str(x.get("value","")).strip()]
                elif ty == "columns":
                    items = [x for x in items if str(x.get("title","")).strip()]
                elif ty == "steps":
                    items = [x for x in items if str(x.get("title","")).strip()]
                if len(items) < 2:
                    issues.append(f"第 {i} 章 {ty} 项数不足 2，丢弃")
                    continue
                b["items"] = items[:4]
            elif ty == "note":
                if not str(b.get("text","")).strip():
                    continue
            blocks.append(b)
        if not blocks:
            issues.append(f"第 {i} 章没有有效块，补一个空正文")
            blocks = [{"type": "body", "paras": ["（本节内容待补）"]}]
        clean_secs.append({"no": no, "title": title,
                           "en": (s.get("en") or "").strip(),
                           "head": s.get("head") if s.get("head") in HEAD_KINDS else default_head,
                           "blocks": blocks})
    plan["sections"] = clean_secs

    # 确保有 quote / divider（节奏）
    all_types = {b["type"] for s in clean_secs for b in s["blocks"]}
    if "quote" not in all_types:
        issues.append("全篇没有 quote（引文），建议补")
    if "divider" not in all_types:
        issues.append("全篇没有 divider（分隔）")
        # 自动补：在第二个章节末尾加一条
        if len(clean_secs) >= 2:
            clean_secs[1]["blocks"].append({"type": "divider", "style": "rule"})

    # toc 对齐（第 67 批：默认根本不做目录 —— 真实推送前面没有 01/02/03/04）
    toc_pos = (plan.get("toc_pos") or "none").strip().lower()
    if toc_pos == "none":
        if plan.get("toc"):
            issues.append("toc_pos=none：已丢弃目录（原文没有目录就不该凭空加）")
        plan["toc"] = []
    else:
        toc = plan.get("toc") or []
        if len(toc) != len(clean_secs):
            issues.append(f"toc {len(toc)} 条 ≠ 章节 {len(clean_secs)} 个 → 按章节重建")
        plan["toc"] = [{"no": s["no"], "title": s["title"]} for s in clean_secs]

    # ending
    e = plan.get("ending")
    if not isinstance(e, dict) or not (e.get("title") or "").strip():
        plan["ending"] = {"title": "写在最后", "body": "", "sign": ""}
        issues.append("ending 缺失 → 用默认")
    return plan, issues


def build(raw_plan: str, tokens: dict, article: str = "",
          deco: str = "auto", seed: int = 0,
          images: list | None = None,
          theme: dict | None = None,
          token_overrides: dict | None = None,
          cover_band: bool = False) -> tuple[str, dict]:
    """一步到位：解析 → 校验 → 皮肤 → 换图 → 去重 → 保真 → 渲染 → 自检。

    deco: none/auto/rich —— 装饰强度（分割线、点缀）
    seed: 决定"用哪一套分割线"，同一篇文章传同一个值就稳定
    images: 【插图1..N】对应的真图 URL，**必须在 render 之前**换掉
    theme: 传了才启用皮肤层（第 73 批）。不传则完全沿用传入的 tokens，
           老调用方零影响。
    token_overrides: 第 76 批增量迭代用 —— 皮肤之后盖上这一轮的视觉参数，
                     **不重出结构、不改文字**。累积迭代时逐轮传入即可。
    cover_band: 封面末尾是不是一条**色带**（`--cover poster` 那种：图 + 压在
                图上的标题色块）。是的话正文不再加局部块 —— 两块深色只隔半屏，
                读者看到的是两道杠。第 99 批。
    """
    plan = parse_plan(raw_plan)
    if plan is None:
        return "", {"error": "JSON 解析失败"}
    plan, issues = validate(plan)

    # ── 皮肤（第 73 批）──────────────────────────────────────────
    # AI 只点名（plan.skin = "red-white"），色值和版式手势由代码定。
    # 颜色仍以 theme 显式给的为准 —— theme 管颜色，skin 管手势，两者正交。
    # ★ 第 86 批修正：以前写成 `if theme is not None:` —— 而 Agent 链路在没有
    #   主题时传的就是 None，于是整段皮肤逻辑被跳过，全篇落到 tokens 里的默认
    #   青绿 "#018B71"。这就是"每篇看起来都一样"的根之一。
    #   现在永远跑皮肤：没人指定主题时，按**花纹套的色族**借一套最接近的皮肤
    #   （秋天→暖红、冬天→冷蓝、科技→青灰），颜色仍由代码定、AI 改不了。
    if True:
        try:
            from services import skin as _SK
            _th = theme or {}
            _explicit = bool(str(_th.get("theme_id") or _th.get("theme") or "").strip())
            _ai_skin = _SK._ai_name(plan)
            if not _explicit:
                # 皮肤的**版式手势**照 AI 点的用（head/frame/texture），
                # 但**配色**由花纹套定 —— 否则"秋天"的文章还是雾蓝底，
                # 用户看到的就是"篇篇一样"。
                from services import deco_glyph as _G0
                from services.wechat_components import lum as _lum, tint as _tint
                if not seed:
                    seed = _LP_seed(plan.get("title") or "")
                _gs0 = _G0.set_for(plan.get("title") or "", seed)
                _pal = _G0.SETS[_gs0]["pal"]
                _sk0 = dict(_SK.resolve(_th, plan))
                _sk0["accent"] = _pal[0]
                _sk0["accent2"] = _tint(_pal[1], .5)
                # 底色只在"浅底皮肤"上换 —— 暗底皮肤的 ink 是浅色，
                # 换成浅底会变成浅字浅底，整篇看不见。
                try:
                    if _lum(_sk0.get("bg") or "#FFFFFF") > .55:
                        _sk0["bg"] = _tint(_pal[2], .88)
                except Exception:
                    pass
                _sk0["_why"] = f"花纹套 {_gs0}｜{_pal[0]}（版式借 {_sk0.get('id')}）"
                sk = _SK.apply_colors(_sk0, _th)
            else:
                sk = _SK.apply_colors(_SK.resolve(_th, plan), _th)
            tokens = _SK.tokens(sk)
            _o = _SK.opts(sk)
            tokens["_head"] = _o["head"]
            tokens["_frame"] = _o["frame"]
            tokens["_skin"] = _o["skin"]
            tokens["_breath"] = _o["breath"]
            tokens["_head_family"] = _o["head_family"]
            tokens["_section_frame"] = _o["section_frame"]
            # 章节头由皮肤拍板，全篇只能一种。AI 逐个章节填 head 是"乱"的源头，
            # 这里统一掉，后面的 validate 警告和实际渲染才对得上。
            for _s in plan.get("sections") or []:
                _s["head"] = _o["head"]
            issues.append(f"皮肤：{sk.get('name')}｜{sk.get('_why')}")
        except Exception as _e:
            # 皮肤是锦上添花，绝不能让它把整篇干掉
            issues.append(f"皮肤解析失败，沿用传入令牌：{_e}")

    # 增量迭代的视觉参数盖在皮肤之后（第 76 批）。
    # 只接受已知的视觉键，防止外部把正文/结构塞进来。
    if token_overrides:
        for _k in ("_head", "_frame", "_breath", "_head_family",
                   "_section_frame", "pattern"):
            if _k in token_overrides:
                tokens[_k] = token_overrides[_k]

    # 章节标记行（"PART 2 比赛规划"）不能出现在正文里 —— 那是章节头
    n_part = strip_part_lines(plan)
    if n_part:
        issues.append(f"删掉 {n_part} 处混进正文的章节标记行")

    # 署名行（出品丨/责编丨…）交给结尾区，别混在正文里
    n_sign = move_signoff(plan)
    if n_sign:
        issues.append(f"把 {n_sign} 处署名行移到结尾")

    # 换图：早于渲染。晚一步画出来的就是空位，替换救不回来。
    if images:
        plan = apply_images(plan, images)
        n_img = ensure_all_images(plan, images)
        if n_img:
            issues.append(f"补上 {n_img} 张漏用的图")

    # 图组拍板（72 批）：AI 只提供"这一组几张图"，怎么摆由代码定。
    # 实测模型在 30 种 pattern 里只会挑 1-2 / 2x2，异形和轮播一次都不选。
    from services import pattern_plan as _pp
    issues.extend(_pp.plan_patterns(plan, seed=seed,
                                   frame=tokens.get("_frame") or ""))

    # 版面主题包（85 批）：整体换版面语言（封面/章头/正文排法/花纹），
    # 不是换颜色。seed 缺省时按标题派生 —— 同一篇稳定，不同篇轮换。
    from services import layout_pack as _LP
    if not seed:
        seed = _LP.from_title(plan.get("title") or "")
    _pack = _LP.pick(plan, seed)
    tokens["_pack"] = _pack
    tokens["_seed"] = seed
    # 第 99 批：封面自带色带 → 正文不许再加局部块（见 article_bg._plate_tokens）。
    # 必须写在皮肤之后：_SK.tokens() 会整个换掉 tokens，早写就被冲掉了。
    tokens["_cover_band"] = bool(cover_band)
    issues.append(f"版面：{_LP.PACKS[_pack]['label']}（{_LP.PACKS[_pack]['desc']}）")

    # 花纹套（86 批）：决定装饰语言与配色族（秋天枫叶银杏 / 冬天雪花松枝…）。
    # 图形来自 deco_glyph（手画 28 枚）+ data/deco_svg（采集的 276 件矢量）。
    from services import deco_glyph as _GL
    _gs = _GL.apply(tokens, plan, seed=seed)
    issues.append(f"花纹：{_GL.SETS[_gs]['label']}（{_gs}）")

    # 底色（95 批）：场合 → 纯白 / 暖 / 清新 / 理性 / 柔。
    # AI 可以在 plan.bg.kind 点名，但它点错了会被摁回去：
    # 标题里带"通告/公告/财报…"的，一律纯白，不给任何晕染。
    _bg = {}
    try:
        from services import article_bg as _AB
        _bg = _AB.apply(tokens, plan, seed=seed)
        if _bg.get("note"):
            issues.append(_bg["note"])
    except Exception as _e:
        issues.append(f"底色规则未生效（沿用皮肤底）：{_e}")

    # 正文版式按章轮换（85 批）：以前每章都是同一张浅底卡，用户说"单一"。
    from services import variety as _VY
    issues.extend(_VY.apply(plan, tokens, seed=seed))

    # 节奏（第 74 批 D 批）：每章补固定的收气零件（三点/色板点/英文轨）。
    # 在 validate 之后插 raw 块 —— validate 会丢掉白名单外的类型。
    if tokens.get("_breath"):
        from services import rhythm as _RH
        issues.extend(_RH.apply(plan, tokens, seed=seed))

    # 去重：AI 爱把一句精彩的既放正文又放引文 → 只保留引文
    n_dup = dedupe_plan(plan)
    if n_dup:
        issues.append(f"删掉 {n_dup} 处正文/引文重复")

    # 保真：漏的段**补回去**（不是只报警）
    fid = {}
    if article:
        art = strip_pic_marks(article)     # 图位不是文字
        n_fake = drop_invented_quotes(plan, art)
        if n_fake:
            issues.append(f"删掉 {n_fake} 处原文里没有的引文（AI 自造）")
        fid = check_fidelity(art, plan)
        if fid["missing"]:
            n_add = backfill_missing(art, plan)
            if n_add:
                issues.append(f"漏 {len(fid['missing'])} 段 → 已补回 {n_add} 段")
            fid = check_fidelity(art, plan)
            if fid["missing"]:
                issues.append(f"仍有 {len(fid['missing'])} 段未能补回（覆盖率 {fid['rate']:.0%}）")

    html, stats = S.render(plan, tokens, deco=deco, seed=seed)
    cons = S.audit_consistency(html)
    return html, {
        "issues": issues,
        "stats": stats,
        "fidelity": fid,
        "consistency": cons["_score"],
        "worst_role": cons.get("_worst"),
        "roles": {k: v for k, v in cons.items() if not k.startswith("_")},
        "plan": plan,
        "bg": {"kind": _bg.get("kind"), "label": _bg.get("label"),
               "ok": (_bg.get("report") or {}).get("ok"),
               "issues": [(i["id"], i["note"]) for i in
                          ((_bg.get("report") or {}).get("issues") or [])]},
    }


# ────────────────────────────────────────────────
# 主题 → 令牌（配色沿用现有 theme，不新增配置）
# ────────────────────────────────────────────────

def _LP_seed(title: str) -> int:
    """标题 → 稳定 seed（和 layout_pack.from_title 同一算法，不引循环依赖）。"""
    import hashlib as _h
    return int(_h.md5((title or "untitled").encode("utf-8")).hexdigest()[:6], 16)


def tokens_from_theme(theme: dict) -> dict:
    c = (theme or {}).get("colors") or {}
    accent = c.get("primary") or c.get("accent") or "#018B71"
    accent2 = c.get("secondary") or c.get("border") or "#E5E5E5"
    bg = c.get("bg") or "#FFFFFF"
    ink = c.get("text") or "#1A1A1A"
    # 整篇底纹（第 67 批）：主题里可以点名 dots/grid/stripes/glow/wave，
    # 留空则按底色自动（有色底 → glow 顶部光弧，白底 → 不铺纹理）。
    pattern = (theme.get("pattern") or c.get("pattern")
               or c.get("texture") or "")
    strength = theme.get("pattern_strength", c.get("pattern_strength", 1.0))
    try:
        strength = float(strength)
    except Exception:
        strength = 1.0
    return S.tokens(accent=accent, accent2=accent2, bg=bg, ink=ink,
                    pattern=pattern, pattern_strength=strength)

# ────────────────────────────────────────────────
# 内容保真：防漏段、防重复
# ────────────────────────────────────────────────

def _norm(s: str) -> str:
    return re.sub(r"[\s\u3000·、，。；：！？\"'（）()\[\]「」『』—…\-]", "", s or "")


def _bigrams(s: str) -> set:
    t = _norm(s)
    return {t[i:i+2] for i in range(len(t)-1)} if len(t) > 1 else {t}


# ────────────────────────────────────────────────
# 图片位：【插图N】必须在**渲染之前**换成真 URL
# ────────────────────────────────────────────────
#
# 第 66 批的坑（考试暴露的）：
#   assemble 里是"先 render 再 re.sub 替换 URL"。
#   可 pic() 在 render 时看 src 是不是 URL 来决定出图还是出空位，
#   那个顺序下它永远看到的是【插图1】→ 永远画空位，
#   替换只改了空位旁边的文字，图一张没出来。
#
# 所以：换图必须发生在 render 之前，属于"装配"而不是"后处理"。

_PIC = re.compile(r"【插图\s*(\d+)】")


def strip_pic_marks(s: str) -> str:
    """去掉图位标记。用于保真比对：图位不是文字，不该算"漏段"。"""
    return _PIC.sub("", s or "")


def is_pic_only(s: str) -> bool:
    """整段只有一个（或几个）图位标记 —— 这是图位，不是正文。"""
    return bool(s) and not strip_pic_marks(s).strip()


def apply_images(plan: dict, images: list) -> dict:
    """
    把计划里的【插图N】换成 images[N-1]，就地改 plan。

    两点必须做对：
      1. 正文段落里"只有图位"的整段删掉（它本来是图，被 AI 误当段落了）；
         混在文字里的标记只剥标记、留文字。
      2. gallery.imgs / timeline.items[].img 这类**图字段**才替换成 URL，
         正文文字里绝不留 URL（否则屏幕上会出现一串 http://…）。
    """
    if not images:
        return plan

    def url(k: int) -> str:
        return images[k - 1] if 1 <= k <= len(images) else ""

    def one(s: str) -> str:
        return _PIC.sub(lambda m: url(int(m.group(1))), s)

    def walk(o, key=""):
        if isinstance(o, str):
            if key == "paras":                  # 正文：只剥标记，绝不写 URL
                return strip_pic_marks(o).strip()
            return one(o)                        # 图字段：换成真 URL
        if isinstance(o, list):
            out = []
            for x in o:
                if key == "paras" and isinstance(x, str) and is_pic_only(x):
                    continue                     # 纯图位段 → 删
                v = walk(x, key)
                if key == "paras" and isinstance(v, str) and not v:
                    continue
                out.append(v)
            return out
        if isinstance(o, dict):
            return {k: walk(v, k) for k, v in o.items()}
        return o

    plan = walk(plan, "")
    for s in plan.get("sections", []):
        for b in s.get("blocks", []):
            if b.get("type") == "body":
                b["paras"] = [p for p in (b.get("paras") or []) if p.strip()]
    return plan


def _para_key(p: str) -> str:
    """
    比对用的段落键。两件事：
      1. 剥图位标记（【插图1】不是文字）
      2. 剥 "PART 3" 这种章节号前缀 —— 原文里它和标题同一行，
         而标题已经进了 section.title，留着前缀会永远匹配不上，
         于是每章都被判"漏段"、再被补回正文，屏幕上就多出一行 "PART 3 历届风采"。
    """
    p = strip_pic_marks(p).strip()
    q = re.sub(r"^(?:PART|Part|part)\s*\d+\s*[·、.．|丨:：\-\s]*", "", p).strip()
    return q or p


def _plan_texts(plan: dict) -> list:
    """计划里所有**可见文字**，用于"这段原文有没有被用上"的判定。"""
    got = []
    for s in plan.get("sections", []):
        for k in ("title", "en"):
            if s.get(k):
                got.append(str(s[k]))
        for b in s.get("blocks", []):
            ty = b.get("type")
            if ty == "body":
                got.extend(b.get("paras") or [])
            elif ty == "quote":
                qt = _quote_text(b)
                if qt:
                    got.append(qt)
            elif ty in ("steps", "columns", "timeline", "stats"):
                for it in b.get("items") or []:
                    for k, v in it.items():
                        if k != "img" and isinstance(v, str):
                            got.append(v)
            elif ty in ("note", "pill", "raw"):
                if b.get("text"):
                    got.append(str(b["text"]))
    for it in plan.get("toc") or []:
        if isinstance(it, dict) and it.get("title"):
            got.append(str(it["title"]))
    for k in ("title", "sub", "meta", "kicker"):
        if plan.get(k):
            got.append(str(plan[k]))
    if plan.get("ending", {}).get("body"):
        got.append(plan["ending"]["body"])
    if plan.get("ending", {}).get("sign"):
        got.append(str(plan["ending"]["sign"]))
    return got


_PART_LINE = re.compile(
    r"^\s*(?:PART|Part|part)\s*\d+\s*[·、.．|丨:：\-—]*\s*(.*)$")


def strip_part_lines(plan: dict) -> int:
    """
    删掉正文里混进来的 "PART 1 比赛流程" 这类章节标记行。

    原文里章节号（PART 3）和标题（历届辩论风采）经常是同一行、独立成段。
    AI 一边把它当章节标题（section.title），一边又原样抄进 body.paras，
    屏幕上就会在漂亮的章节头下面再出现一行一模一样的字。

    只在"剩下的文字能对上某个章节标题"时才删 —— 否则宁可留着，
    也不要把正文里正常出现的 "part" 字样砍掉。
    """
    titles = [_norm(s.get("title") or "") for s in plan.get("sections", [])]
    titles = [t for t in titles if t]
    n = 0
    for s in plan.get("sections", []):
        for b in s.get("blocks", []):
            if b.get("type") != "body":
                continue
            keep = []
            for p in b.get("paras") or []:
                m = _PART_LINE.match(p)
                if m:
                    rest = _norm(m.group(1))
                    if rest and any(rest in t or t in rest for t in titles):
                        n += 1
                        continue
                keep.append(p)
            b["paras"] = keep
        s["blocks"] = [b for b in s["blocks"]
                       if b.get("type") != "body" or (b.get("paras") or [])]
    return n


def ensure_all_images(plan: dict, images: list) -> int:
    """
    给几张就用几张。

    第 66 批考试暴露：原文给了 6 张现场照，AI 只摆了 4 张（2x2 刚好放满就停了），
    剩下 2 张没人用，也没人报错 —— 因为保真度只比文字，不管图。
    这里按"已出现在图块里的 URL"求差集，把漏的补进照片组（≥2 张的那个 gallery）。
    """
    if not images:
        return 0
    used = set()
    for s in plan.get("sections", []):
        for b in s.get("blocks", []):
            if b.get("type") == "gallery":
                used |= {u for u in (b.get("imgs") or []) if u}
            elif b.get("type") == "timeline":
                for it in b.get("items") or []:
                    if isinstance(it, dict) and it.get("img"):
                        used.add(it["img"])
    miss = [u for u in images if u not in used]
    if not miss:
        return 0

    target = None
    for s in plan.get("sections", []):          # 优先补进"照片组"
        for b in s.get("blocks", []):
            if b.get("type") == "gallery" and len(b.get("imgs") or []) >= 2:
                target = b
    if target is None:                          # 没有照片组就新建一个
        for s in plan.get("sections", []):
            if s.get("blocks"):
                target = {"type": "gallery", "imgs": [], "pattern": "3x2"}
                s["blocks"].append(target)
                break
    if target is None:
        return 0

    target["imgs"] = list(target.get("imgs") or []) + miss
    # 第 72 批：**不再按张数覆写 pattern**。
    # 老代码在这里无条件 `target["pattern"] = {1:"1",2:"2",...}`，
    # 结果 AI 选的 arc/slide/hair 只要图数对不上就被打回 3x2 ——
    # 异形组在流程里一次都活不下来。多出来的图由 gallery() 自己接一组网格，
    # 版式怎么选交给 pattern_plan.plan_patterns()。
    return len(miss)


_SIGN = re.compile(
    r"(出品|责编|校审|文案|视觉|资料来源|图文|编辑|排版|审核|监制|摄影)\s*[丨|｜]")


def move_signoff(plan: dict) -> int:
    """
    把文末的署名行（"出品丨新闻宣传中心 文案丨邢思勰 …"）从正文里拿出来，
    交给结尾区做落款。

    不这么做的话，它会变成某个章节 body 里的一段 —— 前面刚讲完活动安排，
    下面突然出现一行"出品丨…"，而且被套在浅色正文块里，一看就是机器放的。
    """
    found = []
    for s in plan.get("sections", []):
        for b in s.get("blocks", []):
            if b.get("type") != "body":
                continue
            keep = []
            for p in b.get("paras") or []:
                if len(p) <= 240 and _SIGN.search(p):
                    found.append(p.strip())
                    continue
                keep.append(p)
            b["paras"] = keep
        s["blocks"] = [b for b in s["blocks"]
                       if b.get("type") != "body" or (b.get("paras") or [])]
    if not found:
        return 0
    e = plan.setdefault("ending", {})
    old = (e.get("sign") or "").strip()
    # 拼接时去重：AI 常把"公众号名"既写进 ending.sign、又留在正文署名段里，
    # 直接拼会出现两遍"材子风华"。
    parts = []
    for x in ([old] if old else []) + found:
        for y in str(x).split(" / "):
            y = y.strip()
            if y and y not in parts:
                parts.append(y)
    e["sign"] = " / ".join(parts)
    return len(found)


def drop_invented_quotes(plan: dict, article: str, th: float = 0.70) -> int:
    """
    删掉"原文里没有"的引文块。

    第 66 批考试暴露：AI 会为了排版好看自己写一句金句
    （原文只有"辩以弘思，言探真知"，它补了一句"以辩会友，以思求真"）。
    保真度查不出来 —— 保真只管"原文有没有漏"，不管"有没有多"。
    可这种自造句发出去就是事实性错误，所以整块删掉：
    宁可少一块装饰，也不要替作者说一句他没说过的话。
    """
    src = [p for p in re.split(r"§\d+|(?:\r?\n){2,}", strip_pic_marks(article))
           if p and p.strip()]
    art = _bigrams(_norm("".join(src)))
    if not art:
        return 0
    n = 0
    for s in plan.get("sections", []):
        keep = []
        for b in s.get("blocks", []):
            if b.get("type") != "quote":
                keep.append(b)
                continue
            g = _bigrams(_quote_text(b))
            if not g or len(g & art) / len(g) >= th:
                keep.append(b)
            else:
                n += 1
        s["blocks"] = keep
    return n


def check_fidelity(article: str, plan: dict) -> dict:
    """
    对比原文与骨架里的文字：
      - 漏段：原文某段在骨架里找不到（二元组覆盖率 < 0.8）
      - 重复：两个块的内容高度重叠（小集合覆盖率 >= 0.85）
    """
    got = _plan_texts(plan)
    all_text = _norm("".join(got))
    all_grams = _bigrams(all_text)

    # 分段（原文以 §N 或空行分隔）；纯图位段不算段落；剥掉 "PART N" 前缀
    paras = [p.strip() for p in re.split(r"§\d+|(?:\r?\n){2,}", article)
             if p and p.strip()]
    paras = [_para_key(p) for p in paras]
    paras = [p for p in paras if p and not is_pic_only(p)]
    missing = []
    for p in paras:
        g = _bigrams(p)
        if not g:
            continue
        hit = len(g & all_grams) / len(g)
        if hit < 0.80:
            missing.append({"text": p[:40], "coverage": round(hit, 2)})

    # 重复检测
    dup = []
    for i in range(len(got)):
        for j in range(i + 1, len(got)):
            a, b = _bigrams(got[i]), _bigrams(got[j])
            if not a or not b:
                continue
            shared = len(a & b)
            cover = shared / min(len(a), len(b))
            if shared >= 8 and cover >= 0.85:
                dup.append({"a": got[i][:30], "b": got[j][:30], "cover": round(cover, 2)})

    return {
        "paras": len(paras),
        "covered": len(paras) - len(missing),
        "rate": round((len(paras) - len(missing)) / max(1, len(paras)), 2),
        "missing": missing,
        "duplicates": dup[:5],
        "dup_count": len(dup),
    }


def dedupe_plan(plan: dict) -> int:
    """
    把"同一段内容出现两次"干掉，**保留更结构化的那一份**。

    第 66 批考试暴露：AI 会把"着装 / 初赛辩题"既写成正文段落，
    又做成一个 columns 块 —— 屏幕上连着读两遍。
    所以重复对象不只是引文，还包括 columns / steps / note 这些块。
    """
    removed = 0
    for s in plan.get("sections", []):
        others = []
        for b in s.get("blocks", []):
            ty = b.get("type")
            if ty == "quote":
                if _quote_text(b):
                    others.append(_quote_text(b))
            elif ty in ("columns", "steps", "timeline"):
                for it in b.get("items") or []:
                    for k in ("title", "text", "label"):
                        if isinstance(it.get(k), str) and len(it[k]) >= 12:
                            others.append(it[k])
            elif ty == "note" and b.get("text"):
                others.append(str(b["text"]))
        if not others:
            continue
        qgrams = [_bigrams(q) for q in others]
        for b in s.get("blocks", []):
            if b.get("type") != "body":
                continue
            keep = []
            for p in b.get("paras") or []:
                pg = _bigrams(p)
                dup = False
                for qg in qgrams:
                    if not pg or not qg:
                        continue
                    shared = len(pg & qg)
                    if shared >= 8 and shared / min(len(pg), len(qg)) >= 0.85:
                        dup = True
                        break
                if dup:
                    removed += 1
                else:
                    keep.append(p)
            b["paras"] = keep
        # 清掉空 body
        s["blocks"] = [b for b in s["blocks"]
                       if b.get("type") != "body" or (b.get("paras") or [])]
    return removed


def backfill_missing(article: str, plan: dict, min_cov: float = 0.80) -> int:
    """
    把漏掉的原文段落补回去（而不是只报警）。

    实测（第 59 批）：AI 常把一段拆成两半——前半做正文、后半做引文，
    结果前半整段丢了。所以必须在渲染前把漏的段落按原顺序补到**相近位置**。

    策略：漏的段落插到它的前一段所在章节的末尾；
          找不到前一段就插到第一章开头。
    """
    if not article or not plan.get("sections"):
        return 0

    # 原文分段（保留顺序）；同样要剥图位与 PART 前缀
    src = [p.strip() for p in re.split(r"§\d+|(?:\r?\n){2,}", article) if p and p.strip()]
    src = [_para_key(p) for p in src]
    src = [p for p in src if p and not is_pic_only(p)]
    # 现有内容（正文段落，按章节顺序）
    def flat_items(pl):
        out = []
        for si, s in enumerate(pl["sections"]):
            for bi, b in enumerate(s.get("blocks", [])):
                if b.get("type") == "body":
                    for pi, p in enumerate(b.get("paras") or []):
                        out.append((si, bi, pi, p))
                elif b.get("type") == "quote":
                    out.append((si, bi, -1, _quote_text(b)))
        return out

    items = flat_items(plan)
    # "这段用上了吗"要看计划里全部可见文字（含章节标题），
    # 否则原文的 "PART 3 历届风采" 会因为标题不算在 items 里被判漏、补进正文。
    all_grams = _bigrams(_norm("".join(_plan_texts(plan))))

    added = 0
    for idx, para in enumerate(src):
        pg = _bigrams(para)
        if not pg:
            continue
        if len(pg & all_grams) / len(pg) >= min_cov:
            continue
        # 找这一段的"前一相邻段"落在哪个章节
        target_si = 0
        for back in range(idx - 1, -1, -1):
            bg = _bigrams(src[back])
            if not bg:
                continue
            # 在前一段里找一个覆盖率最高的位置
            best_si, best_cov = None, 0.0
            for si, bi, pi, txt in items:
                tg = _bigrams(txt)
                if not tg:
                    continue
                cov = len(bg & tg) / len(bg)
                if cov > best_cov:
                    best_si, best_cov = si, cov
            if best_cov >= 0.6:
                target_si = best_si
                break
        # 插到该章节最后一个 body 块；没有就新建
        sec = plan["sections"][target_si]
        bodies = [b for b in sec.get("blocks", []) if b.get("type") == "body"]
        if bodies:
            bodies[-1]["paras"].append(para)
        else:
            sec.setdefault("blocks", []).insert(0, {"type": "body", "paras": [para]})
        added += 1
        # 更新索引，避免同段重复补
        all_grams |= pg
        items = flat_items(plan)

    return added
