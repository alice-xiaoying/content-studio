# -*- coding: utf-8 -*-
"""版面主题包（第 85 批起，第 86 批重写）—— 换的是**整套版面语言**

用户原话（两轮）：
  "你这个样式其实变化不大……秋天有枫叶开场，后面是插图、不同的图片排版；
   到冬天又是另一套插图和排版。每个插图和排版都不一样。"
  "变化特别大的那种，整体风格一看就看出来不一样，花纹也要非常多非常好。"

第 85 批只做了"同一骨架换卡片"，被毙。第 86 批拆成两层正交：

  花纹套 `deco_glyph.SETS`（8 组）
      → 决定**装饰语言**：秋天枫叶银杏、冬天雪花松枝、科技分子六边形…
        图形来自两处：手画的 28 枚（deco_glyph）+ 图标库采集的 276 件
        （deco_fetch 从 Iconify 各集拉下来的真矢量）
  版面包 `PACKS`（8 套）
      → 决定**版式结构**：封面画法 / 章头画法 / 正文排法 / 分隔线语汇

两者相乘 = "秋天的杂志封面" 与 "冬天的信笺"，而不是"蓝卡片和绿卡片"。

选包：AI 点名优先（白名单）→ 题材词缩候选 → 标题哈希轮转。
同一篇每次渲染稳定，不同篇自动换一套。
"""
from __future__ import annotations

import hashlib

from services import deco_glyph as G
from services.wechat_components import dd, rgba, shade, tint

PACKS = {
    "classic": {"label": "通稿", "desc": "声波线 + 浅底卡；最稳，通知/活动/通用",
                "tags": ["通用", "通知"]},
    "editorial": {"label": "杂志编辑", "desc": "大留白 + 巨大英文 + 左线大编号；正文无卡缩进",
                  "tags": ["深度", "科普", "评论"]},
    "scrapbook": {"label": "手账拼贴", "desc": "胶带 + 笔刷标题 + 米色纸卡；生活/故事/季节",
                  "tags": ["生活", "故事", "季节"]},
    "chronicle": {"label": "纪事长卷", "desc": "左侧短色条 + 竖线串章；正文沿竖线排",
                  "tags": ["纪实", "复盘", "访谈"]},
    "poster": {"label": "暗色海报", "desc": "满幅深色封面 + 反白巨字 + 色块编号章头",
               "tags": ["观点", "活动", "宣言"]},
    "letter": {"label": "信笺", "desc": "横格信纸 + 羽毛笔 + 落款印章；来信/随笔",
               "tags": ["来信", "随笔", "寄语"]},
    "archive": {"label": "档案", "desc": "卷宗标签 + 等宽小字 + 四角括号 + 虚线",
                "tags": ["报告", "档案", "白皮书"]},
    "gallery": {"label": "图册", "desc": "多图拼贴封面 + 图说章头；游记/影像/作品集",
                "tags": ["游记", "影像", "作品集"]},
}

ORDER = ["classic", "editorial", "scrapbook", "chronicle",
         "poster", "letter", "archive", "gallery"]

# 题材词 → 候选包（命中第一组就只用这组）
KEYWORD_PREF = [
    (("通知", "公告", "招募", "招聘", "典礼", "表彰", "喜报", "通报", "会议", "大赛",
      "报名", "放假", "开学", "迎新"), ("classic",)),
    (("报告", "白皮书", "年度", "季度", "数据", "复盘", "总结", "调研", "分析"),
     ("archive", "chronicle")),
    (("游记", "摄影", "影像", "作品集", "图集", "看展", "街拍", "镜头"),
     ("gallery", "scrapbook")),
    (("来信", "寄语", "随笔", "手记", "日记", "故事", "告别", "夏天", "秋天",
      "冬天", "春天", "海边", "生日", "遇见", "回忆", "味道"), ("letter", "scrapbook")),
    (("观点", "评论", "宣言", "为什么", "如何", "解读", "思考", "本质", "趋势"),
     ("poster", "editorial")),
    (("纪实", "访谈", "回顾", "时间线", "一周", "十年", "变迁", "亲历"), ("chronicle",)),
    (("原理", "科普", "深度", "数学", "物理", "算法", "猜想"), ("editorial",)),
]

# 花纹套 → 素材库分类（采回来的件按这些分类存着）
SET_CAT = {
    "autumn": "autumn", "winter": "winter", "spring": "spring",
    "summer": "summer", "science": "tech", "culture": "culture",
    "business": "business", "life": "botanical",
}


def from_title(title: str) -> int:
    h = hashlib.md5((title or "untitled").encode("utf-8")).hexdigest()
    return int(h[:6], 16)


def pick(plan: dict, seed: int = 0) -> str:
    want = str(plan.get("pack") or "").strip()
    if want in PACKS:
        return want
    title = plan.get("title") or ""
    base = seed or from_title(title)
    cands = None
    for words, packs in KEYWORD_PREF:
        if any(w in title for w in words):
            cands = packs
            break
    cands = cands or ORDER
    return cands[base % len(cands)]


# ── 内部工具 ──────────────────────────────────────────

def _imgs(plan: dict, n: int = 3) -> list:
    out = []
    for s in plan.get("sections") or []:
        for b in s.get("blocks") or []:
            if b.get("type") in ("gallery", "image", "photo"):
                for u in (b.get("imgs") or b.get("images") or []):
                    if u and u not in out:
                        out.append(u)
            if len(out) >= n:
                return out[:n]
    return out[:n]


def _keys(t: dict, n: int = 6, *, cat: str = "") -> list:
    """本套素材池（按 seed 打散，同一篇稳定）。"""
    ck = "_asset_pool"
    if ck not in t:
        c = cat or SET_CAT.get(t.get("_gs") or "", "")
        pool = list(G.find(c)) if c else []
        if len(pool) < n:
            pool += [k for k in G.find("") if k not in pool]
        seed = int(t.get("_seed") or 0)
        pool.sort(key=lambda k: hashlib.md5(f"{k}{seed}".encode()).hexdigest())
        t[ck] = pool
    return (t.get(ck) or [])[:n]


def _a(t: dict, i: int, size: int, *, op: float = 1.0, rot: float = 0,
       style: str = "") -> str:
    """取素材池第 i 件，用本套主色内联；取不到就退回手画图形。"""
    keys = _keys(t, max(6, i + 1))
    c0 = G.colors(t)[0]
    if i < len(keys):
        return G.asset(keys[i], c0, size=size, opacity=op, rot=rot, style=style)
    return G.band(t, "lead", size=size, opacity=op)


def _a_light(t: dict, i: int, size: int, *, op: float = 1.0) -> str:
    """深色底上的素材：用本套最浅的一色（深图形压深底等于没有）。"""
    keys = _keys(t, max(6, i + 1))
    c2 = G.colors(t)[2]
    if i < len(keys):
        return G.asset(keys[i], c2, size=size, opacity=op)
    return G.band(t, "lead", size=size, opacity=op)


def _gl(t: dict, name: str, size: int, *, k: int = 0, op: float = 1.0,
        rot: float = 0) -> str:
    c = G.colors(t)
    return G.glyph(name, c[k % 3], size=size, c2=c[(k + 1) % 3],
                   opacity=op, rot=rot)


def _gname(t: dict, key: str, fallback: str) -> str:
    return ((t.get("_gset") or {}).get(key) or fallback)


def _cols(t: dict) -> tuple:
    return G.colors(t)


# ── 封面 ──────────────────────────────────────────────

def cover(pack: str, t: dict, plan: dict) -> str:
    """返回封面 HTML；空串 = 用回经典封面。"""
    d = dd(t)
    title = plan.get("title") or ""
    sub = plan.get("sub") or ""
    ghost = plan.get("ghost") or ""
    meta = plan.get("meta") or ""
    kicker = plan.get("kicker") or ""
    pad = d.pad
    c0, c1, c2 = _cols(t)

    # 杂志编辑：留白 + 巨大英文 + 细线 + 一角花纹
    if pack == "editorial":
        return (
            f'<section style="padding:60px {pad}px 24px;">'
            f'<section style="display:flex;align-items:center;margin-bottom:18px;">'
            f'<section style="font-size:10px;letter-spacing:5px;color:{c0};'
            f'text-transform:uppercase;font-weight:700;">'
            f'{kicker or meta or "FEATURE"}</section>'
            f'<section style="flex:1;height:1px;background:{tint(c0,.7)};'
            f'margin-left:12px;"></section>'
            f'<section style="line-height:0;padding-left:10px;">{_a(t, 0, 26, op=.85)}</section>'
            f'</section>'
            + (f'<section style="font-size:80px;font-weight:900;line-height:.82;'
               f'letter-spacing:-3px;color:{rgba(c0,.12)};margin:0 0 8px -4px;'
               f'white-space:nowrap;overflow:hidden;">{ghost}</section>' if ghost else "")
            + f'<section style="font-size:34px;font-weight:800;line-height:1.42;'
              f'letter-spacing:1.5px;color:{d.ink};">{title}</section>'
            + (f'<section style="border-top:1px solid {tint(c0,.45)};margin-top:24px;'
               f'padding-top:14px;font-size:12.5px;line-height:2.0;color:{d.muted};'
               f'letter-spacing:.8px;">{sub}</section>' if sub else "")
            + f'<section style="margin-top:26px;line-height:0;">'
              f'{G.row([_gname(t,"line","leaf"), _gname(t,"lead","leaf"), _gname(t,"line","leaf")], c0, size=15, gap=10, c2=c1, opacity=.8)}</section>'
            f'</section>'
        )

    # 手账拼贴：胶带 + 笔刷 + 小插图
    if pack == "scrapbook":
        from services import wechat_mag as MG
        return (
            f'<section style="padding:50px {pad}px 20px;text-align:center;">'
            f'<section style="margin-bottom:-8px;">{MG.tape(t, w=76, h=18, rot=-5)}</section>'
            f'<section style="display:inline-block;transform:rotate(-1.2deg);'
            f'-webkit-transform:rotate(-1.2deg);">{MG.brush_title(t, title, sub)}</section>'
            + f'<section style="margin-top:18px;line-height:0;">'
              f'{_a(t, 0, 46, op=.95)}{_a(t, 1, 34, op=.8, rot=-8)}'
              f'</section>'
            + (f'<section style="font-size:10px;letter-spacing:4px;color:{d.muted};'
               f'margin-top:10px;text-transform:uppercase;">{meta or ""}</section>'
               if meta else "")
            + f'</section>'
        )

    # 纪事长卷：左竖渐变条 + 编号
    if pack == "chronicle":
        return (
            f'<section style="padding:56px {pad}px 18px;">'
            f'<section style="display:flex;align-items:flex-start;">'
            f'<section style="flex:0 0 3px;width:3px;height:70px;'
            f'background:linear-gradient(180deg,{c0},{rgba(c0,.2)});'
            f'margin-right:16px;margin-top:4px;"></section>'
            f'<section style="flex:1;">'
            f'<section style="font-size:10px;letter-spacing:4px;color:{c0};'
            f'text-transform:uppercase;margin-bottom:10px;">'
            f'{kicker or meta or "CHRONICLE"}</section>'
            f'<section style="font-size:30px;font-weight:700;line-height:1.6;'
            f'letter-spacing:1.5px;color:{d.ink};">{title}</section>'
            + (f'<section style="margin-top:16px;font-size:12.5px;line-height:2.0;'
               f'letter-spacing:.6px;color:{d.muted};">{sub}</section>' if sub else "")
            + f'</section></section>'
            f'<section style="margin-top:18px;line-height:0;text-align:right;">'
            f'{_a(t, 0, 30, op=.55)}</section>'
            f'</section>'
        )

    # 暗色海报：满幅深色 + 反白巨字 + 角花
    if pack == "poster":
        dark = shade(c0, .76) if not d.dark else "#0F1418"
        return (
            f'<section style="background:{dark};padding:50px {pad}px 40px;">'
            f'<section style="display:flex;justify-content:space-between;'
            f'align-items:flex-start;">'
            f'<section style="line-height:0;">{_a_light(t, 0, 44, op=.92)}</section>'
            f'<section style="line-height:0;">{_gl(t, "dots", 26, k=2, op=.35)}</section>'
            f'</section>'
            f'<section style="font-size:10px;letter-spacing:5px;'
            f'color:{rgba("#FFFFFF",.6)};text-transform:uppercase;'
            f'margin:26px 0 14px;">{kicker or meta or "POSTER"}</section>'
            f'<section style="font-size:{38 if len(title) < 12 else 31}px;'
            f'font-weight:900;line-height:1.34;letter-spacing:3px;'
            f'color:#FFFFFF;">{title}</section>'
            + (f'<section style="margin-top:18px;font-size:13px;line-height:1.95;'
               f'letter-spacing:1px;color:{rgba("#FFFFFF",.7)};">{sub}</section>' if sub else "")
            + f'<section style="margin-top:26px;width:46px;height:3px;'
              f'background:{c1};"></section>'
            f'</section>'
        )

    # 信笺：横格纸 + 羽毛笔 + 印章
    if pack == "letter":
        rule = (f"repeating-linear-gradient(180deg,transparent 0 31px,"
                f"{rgba(c0,.15)} 31px 32px)")
        return (
            f'<section style="padding:42px {pad}px 8px;">'
            f'<section style="display:flex;justify-content:space-between;'
            f'align-items:flex-start;">'
            f'<section style="font-size:11px;letter-spacing:3px;color:{c0};'
            f'margin-top:4px;">{meta or "LETTER"}</section>'
            f'<section style="line-height:0;">{_gl(t, "quill", 30, k=1, op=.9, rot=8)}</section>'
            f'</section>'
            f'<section style="font-size:28px;font-weight:700;line-height:1.75;'
            f'letter-spacing:2px;color:{d.ink};margin-top:6px;">{title}</section>'
            f'<section style="height:16px;background-image:{rule};'
            f'background-size:100% 32px;"></section>'
            + (f'<section style="font-size:12.5px;line-height:2.0;color:{d.muted};'
               f'letter-spacing:.8px;">{sub}</section>' if sub else "")
            + f'<section style="border-bottom:1px solid {tint(c0,.55)};margin-top:12px;"></section>'
            f'</section>'
        )

    # 档案：卷宗号 + 四角括号 + 等宽小字
    if pack == "archive":
        # 卷宗号：plan.doc_no 可指定（模板/报告用真编号），否则按标题算一个稳定的
        fid = (str(plan.get("doc_no") or "").strip()
               or hashlib.md5((title or "x").encode()).hexdigest()[:8].upper())
        return (
            f'<section style="padding:40px {pad}px 16px;">'
            f'<section style="display:flex;align-items:center;">'
            f'<section style="background:{c0};color:#FFF;font-size:10px;'
            f'letter-spacing:3px;padding:5px 12px;">卷宗 · {fid}</section>'
            f'<section style="flex:1;border-bottom:1px dashed {tint(c0,.5)};'
            f'margin-left:10px;height:1px;"></section>'
            f'</section>'
            f'<section style="margin-top:20px;display:flex;">'
            f'<section style="line-height:0;padding-top:6px;">'
            f'{_gl(t, "bracket", 54, k=2, op=.55)}</section>'
            f'<section style="flex:1;padding:0 10px;font-size:27px;font-weight:800;'
            f'line-height:1.6;letter-spacing:1px;color:{d.ink};">{title}</section>'
            f'</section>'
            + (f'<section style="margin-top:14px;font-size:12px;line-height:1.9;'
               f'letter-spacing:.5px;color:{d.muted};'
               f'font-family:Consolas,Menlo,monospace;">{sub}</section>' if sub else "")
            + f'<section style="margin-top:14px;border-top:1px dashed '
              f'{tint(c0,.4)};padding-top:8px;font-size:9.5px;letter-spacing:2px;'
              f'color:{rgba(c0,.8)};font-family:Consolas,Menlo,monospace;">'
              f'FILE / {fid} / PAGE 01</section>'
            f'</section>'
        )

    # 图册：多图拼贴（有图用图，没图用大图案）
    if pack == "gallery":
        im = _imgs(plan, 3)
        if len(im) >= 2:
            def cell(u, h, w):
                return (f'<section style="display:inline-block;width:{w};'
                        f'vertical-align:top;padding:0 3px;box-sizing:border-box;">'
                        f'<img src="{u}" style="display:block;width:100%;height:{h}px;'
                        f'object-fit:cover;border-radius:3px;"></section>')
            half = "calc(50% - 6px)"
            grid = (f'<section style="font-size:0;line-height:0;margin:0 -3px;">'
                    f'{cell(im[0], 214, half)}{cell(im[1], 214, half)}</section>')
            if len(im) >= 3:
                grid += (f'<section style="margin-top:6px;">'
                         f'<img src="{im[2]}" style="display:block;width:100%;'
                         f'height:118px;object-fit:cover;border-radius:3px;"></section>')
        else:
            grid = (f'<section style="text-align:center;line-height:0;padding:12px 0 18px;">'
                    f'{G.glyph(_gname(t, "lead", "mountain"), c0, size=104, c2=c1, opacity=.9)}'
                    f'<section style="margin-top:10px;">'
                    f'{G.row([_gname(t, "line", "leaf")], c0, size=30, c2=c1, opacity=.55)}'
                    f'</section></section>')
        return (
            f'<section style="padding:32px {pad}px 16px;">{grid}'
            f'<section style="margin-top:18px;font-size:10px;letter-spacing:4px;'
            f'color:{c0};text-transform:uppercase;">{kicker or meta or "GALLERY"}</section>'
            f'<section style="margin-top:8px;font-size:30px;font-weight:800;'
            f'line-height:1.45;letter-spacing:1.5px;color:{d.ink};">{title}</section>'
            + (f'<section style="margin-top:12px;font-size:12.5px;line-height:2.0;'
               f'color:{d.muted};letter-spacing:.6px;">{sub}</section>' if sub else "")
            + f'</section>'
        )
    return ""


# ── 章节头 ─────────────────────────────────────────────

def head(pack: str, t: dict, sec: dict, plan: dict) -> str:
    d = dd(t)
    no = str(sec.get("no") or "")
    title = sec.get("title") or ""
    en = sec.get("en") or ""
    pad = d.pad
    c0, c1, c2 = _cols(t)

    if pack == "editorial":
        return (
            f'<section style="padding:46px {pad}px 2px;">'
            f'<section style="display:flex;align-items:flex-end;">'
            f'<section style="font-size:46px;font-weight:900;line-height:.86;'
            f'color:{rgba(c0,.2)};letter-spacing:-2px;padding-right:14px;">{no}</section>'
            f'<section style="flex:1;border-bottom:1px solid {tint(c0,.6)};padding-bottom:7px;">'
            f'<section style="font-size:19px;font-weight:800;letter-spacing:1px;'
            f'color:{d.ink};line-height:1.5;">{title}</section>'
            + (f'<section style="font-size:9px;letter-spacing:3px;color:{d.muted};'
               f'text-transform:uppercase;margin-top:4px;">{en}</section>' if en else "")
            + f'</section></section></section>'
        )

    if pack == "scrapbook":
        from services import wechat_mag as MG
        return (
            f'<section style="padding:36px {pad}px 2px;text-align:center;">'
            f'<section style="line-height:0;margin-bottom:2px;">'
            f'{_gl(t, _gname(t, "line", "leaf"), 18, k=1, op=.7)}</section>'
            f'<section style="display:inline-block;transform:rotate(-1deg);'
            f'-webkit-transform:rotate(-1deg);">{MG.brush_title(t, title, en)}</section>'
            + (f'<section style="margin-top:8px;">{MG.rule_label(t, no)}</section>'
               if no else "")
            + f'</section>'
        )

    if pack == "chronicle":
        return (
            f'<section style="padding:38px {pad}px 4px;">'
            f'<section style="display:table;width:100%;">'
            f'<section style="display:table-cell;width:52px;vertical-align:top;">'
            f'<section style="width:1px;height:100%;min-height:44px;'
            f'background:{tint(c0,.55)};margin:0 auto;"></section></section>'
            f'<section style="display:table-cell;vertical-align:top;">'
            f'<section style="font-size:10px;letter-spacing:3px;color:{rgba(c0,.9)};'
            f'text-transform:uppercase;">{en or ("PART " + no)}</section>'
            f'<section style="font-size:20px;font-weight:700;letter-spacing:1px;'
            f'line-height:1.6;color:{d.ink};margin-top:4px;">{title}</section>'
            f'</section></section></section>'
        )

    if pack == "poster":
        return (
            f'<section style="padding:42px {pad}px 2px;">'
            f'<section style="display:flex;align-items:stretch;">'
            f'<section style="flex:0 0 46px;width:46px;height:46px;background:{c0};'
            f'text-align:center;line-height:46px;font-size:17px;font-weight:900;'
            f'color:#FFFFFF;">{no}</section>'
            f'<section style="flex:1;padding-left:14px;border-bottom:2px solid {c0};">'
            f'<section style="font-size:21px;font-weight:900;letter-spacing:2px;'
            f'line-height:1.5;color:{d.ink};">{title}</section>'
            + (f'<section style="font-size:9px;letter-spacing:3px;color:{d.muted};'
               f'text-transform:uppercase;margin-bottom:4px;">{en}</section>' if en else "")
            + f'</section></section></section>'
        )

    if pack == "letter":
        return (
            f'<section style="padding:34px {pad}px 2px;">'
            f'<section style="line-height:0;text-align:left;">'
            f'{_gl(t, _gname(t, "line", "plum"), 16, k=1, op=.85)}'
            f'<section style="display:inline-block;vertical-align:middle;'
            f'font-size:10px;letter-spacing:4px;color:{rgba(c0,.8)};'
            f'margin-left:8px;">{("第 " + no + " 封") if no else ""}</section></section>'
            f'<section style="font-size:21px;font-weight:700;letter-spacing:2px;'
            f'line-height:1.7;color:{d.ink};margin-top:4px;">{title}</section>'
            f'<section style="border-bottom:1px solid {tint(c0,.5)};margin-top:6px;"></section>'
            f'</section>'
        )

    if pack == "archive":
        return (
            f'<section style="padding:34px {pad}px 4px;">'
            f'<section style="border-top:3px solid {c0};padding-top:10px;">'
            f'<section style="display:table;width:100%;">'
            f'<section style="display:table-cell;width:34px;vertical-align:top;'
            f'font-size:10px;font-weight:700;color:{c0};'
            f'font-family:Consolas,Menlo,monospace;">{no}</section>'
            f'<section style="display:table-cell;vertical-align:top;">'
            f'<section style="font-size:19px;font-weight:800;letter-spacing:.5px;'
            f'line-height:1.55;color:{d.ink};">{title}</section>'
            + (f'<section style="font-size:9px;letter-spacing:2.5px;color:{d.muted};'
               f'text-transform:uppercase;margin-top:4px;'
               f'font-family:Consolas,Menlo,monospace;">{en}</section>' if en else "")
            + f'<section style="margin-top:8px;border-bottom:1px dashed '
              f'{tint(c0,.4)};"></section>'
            f'</section></section></section></section>'
        )

    if pack == "gallery":
        return (
            f'<section style="padding:32px {pad}px 2px;">'
            f'<section style="display:table;width:100%;">'
            f'<section style="display:table-cell;width:8px;vertical-align:top;">'
            f'<section style="width:8px;height:8px;background:{c0};margin-top:9px;"></section>'
            f'</section>'
            f'<section style="display:table-cell;vertical-align:top;padding-left:10px;">'
            f'<section style="font-size:9px;letter-spacing:4px;color:{rgba(c0,.85)};'
            f'text-transform:uppercase;">{en or ("NO." + no)}</section>'
            f'<section style="font-size:21px;font-weight:800;letter-spacing:1.5px;'
            f'line-height:1.55;color:{d.ink};margin-top:3px;">{title}</section>'
            f'</section></section></section>'
        )
    return ""


# ── 正文 ──────────────────────────────────────────────

def body(pack: str, t: dict, paras: list, *, lead: bool = False) -> str:
    d = dd(t)
    pad = d.pad
    fs = (t.get("fs") or {}).get("body", 15)
    c0, c1, c2 = _cols(t)
    ps = [p for p in (paras or []) if p and p.strip()]

    if pack == "editorial":
        out = []
        for i, p in enumerate(ps):
            size = fs + 1.5 if (lead and i == 0) else fs
            out.append(f'<section style="font-size:{size}px;line-height:2.05;'
                       f'letter-spacing:.9px;color:{d.ink};text-align:justify;'
                       f'text-indent:2em;margin-bottom:6px;">{p}</section>')
        return (f'<section style="padding:12px {pad}px 4px;">' + "".join(out)
                + f'<section style="height:1px;background:{tint(c0,.8)};'
                  f'margin:14px 0 2px;"></section></section>')

    if pack == "scrapbook":
        from services import wechat_mag as MG
        inner = "".join(
            f'<section style="font-size:{fs}px;line-height:1.95;letter-spacing:.7px;'
            f'color:{d.card_ink};text-align:justify;margin-bottom:12px;">{p}</section>'
            for p in ps)
        return (
            f'<section style="padding:12px {pad}px;">'
            f'<section style="background:#FFFDF6;border:1px solid {tint("#E9D9B8",.2)};'
            f'border-radius:4px;padding:22px 20px 12px;'
            f'box-shadow:1px 2px 0 {rgba("#000000",.05)};">'
            f'<section style="text-align:right;margin:-30px -6px 6px 0;">'
            f'{MG.tape(t, w=44, h=13, rot=8)}</section>{inner}</section></section>'
        )

    if pack == "chronicle":
        inner = "".join(
            f'<section style="font-size:{fs}px;line-height:2.0;letter-spacing:.7px;'
            f'color:{d.ink};text-align:justify;margin-bottom:13px;">{p}</section>'
            for p in ps)
        return (
            f'<section style="padding:8px {pad}px 4px 0;display:table;width:100%;">'
            f'<section style="display:table-cell;width:26px;vertical-align:top;">'
            f'<section style="width:1px;height:100%;background:{tint(c0,.65)};'
            f'margin:6px auto 0;"></section></section>'
            f'<section style="display:table-cell;vertical-align:top;">{inner}</section>'
            f'</section>'
        )

    if pack == "poster":
        out = []
        for i, p in enumerate(ps):
            size = fs + 2 if (lead and i == 0) else fs
            out.append(
                f'<section style="display:flex;padding:0 {pad}px 0 {max(4, pad - 10)}px;'
                f'margin-bottom:14px;">'
                f'<section style="flex:0 0 3px;width:3px;background:{rgba(c0,.55)};'
                f'margin-right:12px;"></section>'
                f'<section style="flex:1;font-size:{size}px;line-height:1.95;'
                f'letter-spacing:.8px;color:{d.ink};text-align:justify;">{p}</section>'
                f'</section>')
        return "".join(out)

    if pack == "letter":
        out = "".join(
            f'<section style="font-size:{fs}px;line-height:2.1;letter-spacing:1px;'
            f'color:{d.ink};text-align:justify;margin-bottom:16px;">{p}</section>'
            for p in ps)
        return (f'<section style="padding:6px {pad}px 2px;">{out}'
                f'<section style="text-align:right;line-height:0;'
                f'padding:10px 0 4px;">{_gl(t, "seal", 26, k=0, op=.55)}</section>'
                f'</section>')

    if pack == "archive":
        out = "".join(
            f'<section style="font-size:{fs}px;line-height:1.95;letter-spacing:.4px;'
            f'color:{d.ink};text-align:justify;margin-bottom:12px;">{p}</section>'
            for p in ps)
        return (f'<section style="padding:8px {pad}px 4px;">'
                f'<section style="border-left:2px solid {tint(c0,.5)};'
                f'padding-left:14px;">{out}</section></section>')

    if pack == "gallery":
        out = []
        for i, p in enumerate(ps):
            size = fs + 1 if (lead and i == 0) else fs
            out.append(f'<section style="font-size:{size}px;line-height:2.0;'
                       f'letter-spacing:.9px;color:{d.ink};text-align:justify;'
                       f'margin-bottom:14px;">{p}</section>')
        return f'<section style="padding:10px {pad}px 2px;">{"".join(out)}</section>'
    return ""


# ── 花纹 / 分隔 / 署名 ─────────────────────────────────

def _band(t: dict, *, size: int = 20, hair: bool = True,
          tint_p: float = .55) -> str:
    """一条"细线 — 素材 — 图形 — 素材 — 细线"的装饰带。

    单个图形孤零零挂在章头下面像贴纸；两边收细线、三件不同大小排开，
    才像杂志的装饰规则线（rule ornament）。
    """
    c0, c1, c2 = _cols(t)
    keys = _keys(t, 4)
    left = G.asset(keys[0], c0, size=size, opacity=.9) if keys else ""
    mid = G.glyph(_gname(t, "line", "leaf"), c1, size=max(8, int(size * .52)),
                  c2=c0, opacity=.8)
    right = (G.asset(keys[1], c2, size=max(10, int(size * .8)), opacity=.85)
             if len(keys) > 1 else "")
    line = f'<section style="flex:1;height:1px;background:{rgba(c0,tint_p)};"></section>'
    pad = f'<section style="width:{int(size * .5)}px;line-height:0;"></section>'
    return (f'<section style="display:flex;align-items:center;'
            f'{"padding:0 4px;" if hair else ""}">'
            f'{line if hair else ""}{pad if hair else ""}'
            f'{left}{pad}{mid}{pad}{right}'
            f'{pad if hair else ""}{line if hair else ""}'
            f'</section>')


def ornament(pack: str, t: dict, seed: int = 0) -> str:
    """章节头下的花纹带。返回空串 = 交给默认那套。"""
    d = dd(t)
    pad = d.pad
    c0, c1, c2 = _cols(t)
    try:
        if pack == "poster":
            # 海报：不要细线，只留三件压一行（克制）
            f = G.row([_gname(t, "lead", "sparkle"), _gname(t, "line", "dots"),
                       _gname(t, "lead", "sparkle")], c0, size=13, gap=14,
                      c2=c1, opacity=.85)
        elif pack == "archive":
            f = G.row(["dots"], c0, size=12, c2=c1, opacity=.4)
        else:
            f = _band(t, size=20 if pack != "scrapbook" else 24,
                      hair=(pack in ("editorial", "chronicle", "letter", "gallery")))
    except Exception:
        return ""
    if not f:
        return ""
    return (f'<section style="padding:8px {pad}px 2px;text-align:center;'
            f'line-height:0;">{f}</section>')


def divider(pack: str, t: dict, seed: int = 0) -> str:
    """章节之间的分隔：每套语汇不同（细线/撕纸/短条/花枝/点阵）。"""
    d = dd(t)
    pad = d.pad
    c0, c1, c2 = _cols(t)
    if pack == "editorial":
        return (f'<section style="padding:6px {pad}px;">'
                f'<section style="height:1px;background:{rgba(c0,.35)};"></section>'
                f'</section>')
    if pack == "scrapbook":
        return (f'<section style="padding:8px {pad}px;text-align:center;line-height:0;">'
                f'{G.strip("torn", c0, opacity=.5)}</section>')
    if pack == "poster":
        return (f'<section style="padding:10px {pad}px;">'
                f'<section style="width:36px;height:3px;background:{c0};"></section>'
                f'</section>')
    if pack == "letter":
        return (f'<section style="padding:10px {pad}px;text-align:center;line-height:0;">'
                f'{G.row([_gname(t, "lead", "plum")], c0, size=14, c2=c1, opacity=.5)}'
                f'</section>')
    if pack == "archive":
        return (f'<section style="padding:8px {pad}px;">'
                f'<section style="border-top:1px dashed {rgba(c0,.4)};"></section>'
                f'</section>')
    if pack == "gallery":
        return (f'<section style="padding:8px {pad}px;text-align:center;line-height:0;">'
                f'{G.row(["dots"], c0, size=12, c2=c1, opacity=.45)}</section>')
    if pack == "chronicle":
        return (f'<section style="padding:8px {pad}px 8px 0;">'
                f'<section style="margin-left:26px;height:1px;'
                f'background:{rgba(c0,.3)};"></section></section>')
    return ""


def credit(t: dict) -> str:
    """用到 CC-BY 素材时文末的一行署名（不打断阅读，但合规）。"""
    keys = t.get("_asset_pool") or []
    try:
        line = G.credit_line(keys)
    except Exception:
        line = ""
    if not line:
        return ""
    d = dd(t)
    return (f'<section style="padding:18px {d.pad}px 10px;">'
            f'<section style="font-size:9px;line-height:1.8;color:{d.muted};'
            f'letter-spacing:.4px;">{line}</section></section>')
