# -*- coding: utf-8 -*-
"""皮肤（skin）：把"风格"落成一组可执行的参数
================================================

为什么要这一层
--------------
第 72 批之后，骨架链路已经能稳定产出结构正确的文章，但**长相只有一套**：
同一套章节头、同一套框纸，只换颜色。用户要的是"AI 说这篇是红的，
就给我红的版式"，而不只是把绿换成红。

试过但走不通的做法
------------------
让 AI 直接写十六进制色（"#DC2626"）。结果是每篇偏一点：今天荧光红、
明天砖红，同一篇里章节头和引文块还不同色。**颜色一自由，全篇就不统一。**

所以这里定的规矩是（对应用户"只能试一把"）：
  · **AI 只做选择，不做创作** —— 只能从有限清单里点名，不能给自由值。
  · 点了名就一定能渲染出来 —— `resolve()` 永不返回空，最差回落默认皮肤。
  · 色值由代码写死，AI 改不了 —— 它没法把红色写成荧光红。

两层职责分开（这是关键设计，不要混）
------------------------------------
  颜色（accent/bg/ink）  = 主题（theme）的事，用户选了什么就用什么
  版式手势（head/frame/texture） = 皮肤（skin）的事

为什么分开：主题色是用户/上游定的，AI 不该覆盖；而版式手势是纯视觉判断，
AI 比代码更懂"这篇是活动还是随笔"。两者正交，各管一段，不会互相打架。

所以可能出现"红白的版式 + 雾蓝的色"——这是允许的，也是想要的：
`stack`（错位块）、`ghost`（描边大数字）配任何色都成立。
"""
from __future__ import annotations

import colorsys

# ────────────────────────────────────────────────
# 皮肤清单
# ────────────────────────────────────────────────
# 字段说明：
#   accent    主色（编号徽章、分割线、小标题）
#   accent2   辅助色（浅色块底、边框）—— 必须是同色系浅色，不能是撞色
#   bg / ink  底色与正文色
#   head      章节头画法（wave/badge/stack/ghost/tag/part），**全篇统一一种**
#   frame     单图默认框纸（hair/double/mat/offset/board/film/polaroid）
#   texture   整篇底纹（""=不铺 / glow/dots/grid/stripes/wave）
#   tags      给 AI 看的适用场景，读者看不出这些字
#
# 配色全部取自真实主题库（data/theme_profiles.json 的 primary + accents），
# 不是自己配的 —— 这些组合在真实推文里被验证过。
SKINS: dict[str, dict] = {
    "graphite-minimal": {
        "name": "石墨极简", "accent": "#F97316", "accent2": "#F1EFE8",
        "bg": "#F7F5F0", "ink": "#1A1A1A",
        "head": "wave", "frame": "hair", "texture": "",
        "tags": ["极简", "设计", "观点", "专业", "通用"],
        "desc": "最稳的一套，什么题材都不出错；正式、克制",
    },
    "red-white": {
        "name": "红白", "accent": "#DC2626", "accent2": "#FEE2E2",
        "bg": "#FBF3F1", "ink": "#1A1A1A",
        "head": "stack", "frame": "hair", "texture": "",
        "tags": ["活动", "通知", "招募", "党建", "节日", "喜庆", "比赛"],
        "desc": "热闹但不花：错位色块章节头 + 细线框照片",
    },
    "mist-blue": {
        "name": "雾蓝", "accent": "#7C9EB2", "accent2": "#DEE7EC",
        "bg": "#F7FAFC", "ink": "#1A1A1A",
        "head": "badge", "frame": "mat", "texture": "glow",
        "tags": ["技术", "理性", "清爽", "教程", "原理", "产品"],
        "desc": "冷静的蓝灰：左对齐徽章 + 浅蓝卡纸框",
    },
    "morandi": {
        "name": "莫兰迪", "accent": "#B5828C", "accent2": "#EEF3F6",
        "bg": "#FAF4EF", "ink": "#1A1A1A",
        "head": "ghost", "frame": "double", "texture": "glow",
        "tags": ["低饱和", "柔和", "生活", "高级", "女性", "散文"],
        "desc": "灰粉 + 暖白：描边大数字 + 双线框，安静有质感",
    },
    "mono-black": {
        "name": "墨黑", "accent": "#111827", "accent2": "#E5E7EB",
        "bg": "#F4F5F7", "ink": "#1A1A1A",
        "head": "ghost", "frame": "offset", "texture": "",
        "tags": ["强对比", "潮流", "个性", "设计", "品牌"],
        "desc": "黑白高反差：描边数字 + 右下错位色条",
    },
    "cream-warmth": {
        "name": "奶油暖调", "accent": "#E8A87C", "accent2": "#EDD5B8",
        "bg": "#FFF8F2", "ink": "#1A1A1A",
        "head": "wave", "frame": "polaroid", "texture": "glow",
        "tags": ["温暖", "祝福", "情感", "节日", "生日", "新年", "中秋"],
        "desc": "暖橘 + 奶油底：居中声波 + 拍立得白框",
    },
    "emerald-tech": {
        "name": "翡翠科技", "accent": "#10B981", "accent2": "#D1FAE5",
        "bg": "#F2F8F5", "ink": "#1A1A1A",
        "head": "part", "frame": "board", "texture": "",
        "tags": ["科技", "产品", "发布", "增长", "商业"],
        "desc": "发布会感：PART 编号 + 卡纸框带图注",
    },
    "olive-journal": {
        "name": "橄榄手记", "accent": "#ED7B2F", "accent2": "#B17816",
        "bg": "#F6F2E9", "ink": "#1A1A1A",
        "head": "part", "frame": "film", "texture": "",
        "tags": ["杂志", "内刊", "深度", "文化", "纪实", "特写"],
        "desc": "杂志内页：PART 编号 + 胶片框，纪实感强",
    },
    "data-infographic": {
        "name": "数据看板", "accent": "#0891B2", "accent2": "#06B6D4",
        "bg": "#F0F6F8", "ink": "#1A1A1A",
        "head": "badge", "frame": "hair", "texture": "dots",
        "tags": ["数据", "报告", "复盘", "指标", "分析", "周报"],
        "desc": "青蓝 + 点阵底：徽章章节头，理性不冷",
    },
    "terminal": {
        "name": "终端", "accent": "#3FB950", "accent2": "#21262D",
        "bg": "#0D1117", "ink": "#E6EDF3",
        "head": "tag", "frame": "offset", "texture": "grid",
        "tags": ["科技", "极客", "暗色", "命令行", "开发", "开发者"],
        "desc": "暗底绿字：轻量标签头 + 网格底纹",
    },
}

DEFAULT = "graphite-minimal"


def get(name: str) -> dict | None:
    """按 id 取皮肤（拷贝，调用方改不脏原表）。"""
    sk = SKINS.get(str(name or "").strip())
    return dict(sk, id=str(name).strip()) if sk else None


def menu() -> str:
    """给 AI 看的皮肤菜单（一行一套）。"""
    lines = []
    for k, v in SKINS.items():
        lines.append(f"- `{k}`｜{v['name']}｜{'/'.join(v['tags'][:5])}｜{v['desc']}")
    return "\n".join(lines)


# ────────────────────────────────────────────────
# 解析：把主题 + AI 建议收成一套确定的皮肤
# ────────────────────────────────────────────────

_HEX_OK = set("0123456789abcdefABCDEF")


def _is_hex(s) -> bool:
    s = str(s or "")
    return len(s) == 7 and s[0] == "#" and set(s[1:]) <= _HEX_OK


def _hue(c: str) -> float:
    """十六进制 → 色相角度（0~360）；灰色返回 -1。"""
    try:
        r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
        h, l, s = colorsys.rgb_to_hls(r, g, b)
        return -1.0 if s < 0.08 else h * 360
    except Exception:
        return -1.0


def _nearest(hex_color: str) -> dict:
    """色相最接近的那套皮肤（只借版式手势，不借色）。"""
    want = _hue(hex_color)
    if want < 0:
        return dict(SKINS[DEFAULT], id=DEFAULT)
    best, best_d = DEFAULT, 999.0
    for k, v in SKINS.items():
        h = _hue(v["accent"])
        if h < 0:
            continue
        d = min(abs(h - want), 360 - abs(h - want))
        if d < best_d:
            best, best_d = k, d
    return dict(SKINS[best], id=best)


def _ai_name(plan: dict | None) -> str:
    """AI 给的建议（容忍 skin 写成字符串或对象）。"""
    sk = (plan or {}).get("skin")
    if isinstance(sk, dict):
        return str(sk.get("name") or sk.get("id") or "").strip()
    return str(sk or "").strip()


def resolve(theme: dict | None = None, plan: dict | None = None) -> dict:
    """定下这一篇用哪套皮肤。

    优先级（与用户的直觉一致：人选的 > AI 选的 > 默认）：
      ① theme.theme_id 点名，且在清单里   → 用（前端主题选择器 = 人的选择）
      ② plan.skin.name 点名，且在清单里   → 用（AI 看完成稿后的判断）
      ③ theme 给了自定义主色但没点名皮肤 → 按色相借最近一套的版式
      ④ 都没有                          → 默认石墨极简

    **永远返回一套有效皮肤**，绝不返回 None —— "绝不静默失败"。
    颜色仍以 theme 显式给的为准（see `apply_colors`）。
    """
    th = theme or {}

    tid = str(th.get("theme_id") or th.get("theme") or "").strip()
    if tid in SKINS:
        return dict(SKINS[tid], id=tid, _why=f"主题指定 {tid}")

    ai = _ai_name(plan)
    if ai in SKINS:
        return dict(SKINS[ai], id=ai, _why=f"AI 选型 {ai}")

    c = th.get("colors") or {}
    pri = c.get("primary") or c.get("accent") or th.get("primary") or ""
    if _is_hex(pri):
        sk = _nearest(pri)
        return dict(sk, _why=f"自定义主色 {pri}，版式借 {sk['id']}")

    return dict(SKINS[DEFAULT], id=DEFAULT, _why="未指定，回落默认")


def apply_colors(sk: dict, theme: dict | None = None) -> dict:
    """把主题里显式给的色盖到皮肤上（颜色归主题，版式归皮肤）。"""
    c = (theme or {}).get("colors") or {}
    out = dict(sk)
    for src, dst in (("primary", "accent"), ("accent", "accent"),
                     ("secondary", "accent2"), ("border", "accent2"),
                     ("bg", "bg"), ("background", "bg"),
                     ("text", "ink"), ("ink", "ink")):
        v = c.get(src)
        if _is_hex(v):
            out[dst] = v
    return out


def tokens(sk: dict) -> dict:
    """皮肤 → 渲染令牌（走 article_skeleton.tokens，不另造一套字号间距）。"""
    from services import article_skeleton as _S
    return _S.tokens(accent=sk.get("accent") or "#F97316",
                     accent2=sk.get("accent2") or "#F1EFE8",
                     bg=sk.get("bg") or "#FFFFFF",
                     ink=sk.get("ink") or "#1A1A1A",
                     pattern=sk.get("texture") or "",
                     pattern_strength=1.0)


# 每章末尾的"收气零件"。参考长图靠它制造规整感：
#   C 篇（冬日浪漫）图组后是 4 个色板点；D 篇（冬天邂逅）正文后是三点 + 英文轨。
# 皮肤只决定用哪一种，位置与数量由代码固定 —— 不让 AI 每次现选。
_BREATH = {
    "graphite-minimal": "dots", "red-white": "palette", "mist-blue": "en",
    "morandi": "dots", "mono-black": "dots", "cream-warmth": "palette",
    "emerald-tech": "en", "olive-journal": "en", "data-infographic": "dots",
    "terminal": "en",
}


# 章头家族（第 74 批 B 批）：3 个家族对标 5 张长图里反复出现的章头。
_HEAD_FAMILY = {
    "graphite-minimal": "ghost", "olive-journal": "ghost", "emerald-tech": "ghost",
    "mono-black": "ghost", "terminal": "ghost",
    "red-white": "tab", "mist-blue": "tab", "cream-warmth": "tab",
    "morandi": "hanzi", "data-infographic": "hanzi",
}

# 章级外框：杂志/散文类有（对标 A/B 篇），信息/科技类保持散块（对标 C/D 篇）。
_SECTION_FRAME = {
    "graphite-minimal": True, "red-white": True, "olive-journal": True,
    "morandi": True, "cream-warmth": True,
    "mist-blue": False, "mono-black": False, "emerald-tech": False,
    "data-infographic": False, "terminal": False,
}


def opts(sk: dict) -> dict:
    """皮肤 → 渲染手势（build/render 直接吃）。"""
    return {"head": sk.get("head") or "wave",
            "frame": sk.get("frame") or "hair",
            "skin": sk.get("id") or DEFAULT,
            "breath": _BREATH.get(sk.get("id") or DEFAULT, "dots"),
            "head_family": _HEAD_FAMILY.get(sk.get("id") or DEFAULT, "ghost"),
            "section_frame": _SECTION_FRAME.get(sk.get("id") or DEFAULT, False),
            "skin_name": sk.get("name") or ""}
