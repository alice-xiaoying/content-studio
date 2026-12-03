# -*- coding: utf-8 -*-
"""把库里已有的旧文按**领域素材档案**重排一遍（同一段文字，换一套版面语言）。

为什么要这个工具：光看素材缩略图看不出"合不合适"，要拿真文章试。
它读 content_studio.db 里那篇文章的正文 HTML，把标题/小标题/段落抽出来，
重新走 services.skeleton_build.build()（真产线），再按 illust_lib.profile()
给的领域档案：换纸底、换墨韵、换画法、给单色线稿上墨色。

用法:
  python tools/render_article.py --id 233
  python tools/render_article.py --id 233 --pack editorial --out data/illust/templates/_demo
"""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from services import illust_lib as L  # noqa: E402
from services import skeleton_build as SB  # noqa: E402

import canvas as CV  # noqa: E402
import compose as CP  # noqa: E402
import poster as P  # noqa: E402
import template_build as T  # noqa: E402

DB = os.path.join(ROOT, "data", "content_studio.db")
PH = os.path.join(ROOT, "data", "illust", "templates", "_ph")

_LEAF = re.compile(r'<section style="([^"]*)">([^<]{1,400})</section>')


def parse(content: str) -> dict:
    """从成品 HTML 里抽标题/副题/小节。

    判据只用字号（这是产线自己写的 inline style）：
      54px = 幽灵字，32px = 标题，20px = 小标题，14px = 正文，10px = 英文小标
    """
    items = []
    for m in _LEAF.finditer(content or ""):
        st, txt = m.group(1), m.group(2).strip()
        f = re.search(r"font-size:(\d+)px", st)
        if not f:
            continue
        items.append((int(f.group(1)), txt))

    title = next((t for s, t in items if 30 <= s < 48), "")
    ghost = next((t for s, t in items if s >= 48), "")
    sub = ""
    for i, (s, t) in enumerate(items):
        if 30 <= s < 48:
            for s2, t2 in items[i + 1:]:
                if s2 >= 20:
                    break
                if s2 >= 13 and len(t2) >= 6:
                    sub = t2
                    break
            break

    secs, cur = [], None
    for s, t in items:
        if s >= 30 or s >= 48:
            continue
        if s == 20:
            cur = {"title": t, "paras": [], "en": "", "no": ""}
            secs.append(cur)
            continue
        if cur is None:
            continue
        if s == 10:
            if not cur["en"]:
                cur["en"] = t
            continue
        if s <= 12 and re.fullmatch(r"\d{1,2}", t):
            if not cur["no"]:
                cur["no"] = t
            continue
        if len(t) >= 8:
            cur["paras"].append(t)

    secs = [s for s in secs if s["paras"]]
    return {"title": title, "sub": sub, "ghost": ghost, "sections": secs}


def make_plan(doc: dict, *, pack: str, seed: int) -> dict:
    secs = []
    for i, s in enumerate(doc["sections"]):
        paras = s["paras"]
        blocks = []
        # 每节一段正文，图组插在第一节和最后一节，中间留纯文字（长文节奏）
        blocks.append({"type": "body", "paras": ["".join(paras[:2]) or paras[0]]})
        if i == 0 or i == len(doc["sections"]) - 1:
            n = 2 if i == 0 else 1
            blocks.append({"type": "gallery",
                           "imgs": [f"../_ph/ph-{'3x2' if i == 0 else '1x1'}.png"] * n,
                           "pattern": {1: "1", 2: "1-2"}[n]})
        rest = paras[2:] or paras[1:]
        if rest:
            blocks.append({"type": "body", "paras": ["".join(rest[:3])]})
        secs.append({"no": s["no"] or f"{i + 1:02d}", "title": s["title"],
                     "en": s["en"] or s["title"][:0] + "NOTE", "head": "auto",
                     "blocks": blocks})
    return {
        "title": doc["title"], "sub": doc["sub"], "ghost": doc["ghost"],
        "pack": pack, "toc_pos": "none", "doc_no": "SCI-01",
        "sections": secs,
        "ending": {"title": "读到这里，问题还在那里",
                   "body": "一个被问清楚的问题，本身就是进展。",
                   "sign": "编者按", "word": "", "var": "card"},
        "watermark": "",
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--id", type=int, required=True)
    p.add_argument("--pack", default="editorial")
    p.add_argument("--domain", default="", help="强制领域（默认按标题路由）")
    p.add_argument("--out", default=os.path.join(ROOT, "data", "illust", "templates"))
    p.add_argument("--no-shot", action="store_true")
    p.add_argument("--tag", default="", help="输出名后缀，同一篇要对比两版时必须给")
    p.add_argument("--picks", default="",
                   help="AI 点名的素材，逗号分隔（maple,ginkgo / 中文注也认）")
    p.add_argument("--gesture", default="", help="ring/hero/corner/shelf/...，可空")
    p.add_argument("--drop-gallery", action="store_true",
                   help="去掉内文图组（图框按照片设计，插画会被裁角）")
    p.add_argument("--inline-art", action="store_true",
                   help="内文图位用插画生成（不再用灰色占位框）")
    p.add_argument("--bg", default="auto",
                   choices=["auto", "white", "warm", "fresh", "cool", "blush"],
                   help="底色：auto 按标题/领域判；white 正式纯白；其余为多色晕染")
    p.add_argument("--style", default="",
                   choices=["", "tech", "edu", "ink", "cute", "daily"],
                   help="底色风格：tech 科技/edu 讲义/ink 水墨/cute 粉彩/daily 随手记；"
                        "给了就压过 --bg")
    p.add_argument("--plate", default="auto",
                   choices=["auto", "none", "dots", "lattice", "grid", "scan",
                            "ruled", "glow", "molecule", "circuit", "contour",
                            "constellation"],
                   help="局部底纹块：auto 按风格定；none 不做；其余点名一种纹样")
    p.add_argument("--cover", default="poster",
                   choices=["poster", "band", "wreath", "compose"],
                   help="封面用海报构图（默认）还是旧的插画带")
    a = p.parse_args()

    con = sqlite3.connect(DB)
    row = con.execute("select title,content from articles where id=?", (a.id,)).fetchone()
    if not row:
        print("no article", a.id)
        return
    doc = parse(row[1])
    print(f"《{doc['title']}》 {len(doc['sections'])} 节 "
          f"{sum(len(s['paras']) for s in doc['sections'])} 段")

    prof = L.profile(doc["title"])
    if a.domain:
        prof = dict(prof, domain=a.domain, **{k: v for k, v in
                                             L.DOMAINS[a.domain].items() if k != "cats"})
        prof["cats"] = [c for c in L.DOMAINS[a.domain]["cats"] if c in set(L.cats())]
        prof["cat"] = prof["cats"][0]
    print("  领域:", prof["label"], prof["domain"], "｜题材:", prof["cat"],
          "｜画法:", ",".join(prof["styles"][:4]), "｜墨色:", prof["ink"])

    seed = int(hashlib.md5(doc["title"].encode()).hexdigest()[:6], 16) % 9999

    import bg_rules as BG
    bsp = BG.spec(kind="" if a.bg == "auto" else a.bg, title=doc["title"],
                  domain=prof["domain"], seed=seed, style=a.style)
    brep = BG.check(bsp)
    print("  底色:", bsp["label"], "（%s｜%d 色）" %
          (bsp["style"] or bsp["kind"], len(bsp["colors"])),
          "通过" if brep["ok"] else
          " / ".join("%s %s" % (i["id"], i["note"]) for i in brep["issues"] if not i.get("soft")))
    plan = make_plan(doc, pack=a.pack, seed=seed)
    # --style / --bg 只改了这里算出来的 bsp，没写进 plan —— 产线 inside build()
    # 读到的是 plan.bg，于是"打印说科技风、实际还是默认底"。命令行和 Agent
    # 必须走同一条入口，否则本地看到的和线上永远差一截。
    plan.setdefault("bg", {})
    if a.style:
        plan["bg"]["style"] = a.style
    if a.bg != "auto":
        plan["bg"]["kind"] = a.bg
    if a.plate and a.plate != "auto":
        plan["bg"]["plate"] = a.plate
    if a.drop_gallery:
        # 图组框是按"照片"设计的（object-fit:cover + 异形圆角）。插画塞进去
        # 会被裁掉边角，还不如不放 —— 宁可少一组图，不要一组切坏的图。
        for _s in plan["sections"]:
            _s["blocks"] = [b for b in _s["blocks"] if b.get("type") != "gallery"]
    article = "\n".join(p for s in plan["sections"] for b in s["blocks"]
                        for p in b.get("paras", []))
    imgs = [] if a.drop_gallery else ["../_ph/ph-3x2.png", "../_ph/ph-1x1.png"]
    if a.inline_art:
        # 内文图位不放假占位框：按**实际图位数**逐张画（一张不留），
        # 否则没喂到的槽位会退回灰色"建议尺寸"框，比不放图更难看。
        picks = [x.strip() for x in (a.picks or "").replace("，", ",").split(",") if x.strip()]
        # 图位在 plan 里是"gallery 块"，块里可能 1 张也可能 2–3 张。
        # 按块数备图；`apply_images` 会按顺序把图塞进每个槽，
        # 少给一张就会有一格退回灰色占位框。
        n_slot = 0
        for _s in plan.get("sections") or []:
            for _b in _s.get("blocks") or []:
                if _b.get("type") == "gallery":
                    n_slot += len(_b.get("imgs") or []) or 1
        n_slot = max(1, n_slot)
        gests = ("field", "stack", "corner", "field", "stack")
        # 图组按 object-fit:cover 裁切（368×340 / 274×340 / 118×150…）。
        # 出图用正方形、物件只占中间 72% 宽：任何裁切都切不到主体。
        sizes = ((800, 800), (800, 800), (800, 800), (800, 800), (800, 800))
        made = []
        for i in range(n_slot):
            grp = [picks[(i + k) % len(picks)] for k in range(min(3, len(picks)))] \
                if picks else []
            iw, ih = sizes[i % len(sizes)]
            im, _ii = CP.inline(L.elements(prof["cat"]), cat=prof["cat"],
                                color=prof["ink"], w=iw, h=ih, ink=prof["ink"],
                                paper=bsp["base"], picks=grp, n=min(3, len(grp)),
                                style=(prof.get("styles") or [""])[0],
                                seed=seed + i + 3)
            if im is not None:
                made.append(L.url(CP.save(im, f"inline-{a.id}-{a.tag or 'x'}-{i}")))
        if made:
            imgs = made
    html, rep = SB.build(json.dumps(plan, ensure_ascii=False),
                         SB.tokens_from_theme({}), article=article,
                         deco="auto", seed=seed, images=imgs, theme={},
                         # 99 批：poster 封面 = 图 + 压在图上的一条标题色带，
                         # 那条带子已经是"头"上的那一块了，正文不要再加。
                         cover_band=(a.cover == "poster"))
    if not html:
        print("渲染失败", rep.get("error"))
        return

    tex = L.bg(prof["cat"], family="wash", where=prof["wash_where"], seed=seed,
               hue=prof["wash"])
    items = L.pick_meta(prof["cat"], 14, seed=seed, styles=prof["styles"])
    poster_art, cover_raw = "", ""
    if a.cover == "compose":
        main = prof.get("wash") or "橙"
        picks = [x.strip() for x in (a.picks or "").replace("，", ",").split(",") if x.strip()]
        cimg, _ci = CP.compose(
            L.elements(prof["cat"]), cat=prof["cat"], color=prof["ink"],
            w=900, h=1080, ink=prof["ink"], paper=bsp["base"],
            keys=(main, CV.pair_key(main)), hero=prof.get("hero") or (),
            picks=picks, gesture=a.gesture,
            title=doc["title"], sub=doc["sub"] or "", meta="2026 · 12　第 233 期",
            folio="/ 01　" + prof["label"],
            serif=(prof["domain"] != "life"), seed=seed)
        if cimg is not None:
            import layout_rules as _LR
            _r = _LR.check_cover(_ci)
            _hard = [i for i in _r["issues"] if not i.get("soft")]
            print("排版规则：", "通过" if _r["ok"] else
                  " / ".join(f"{i['id']} {i['note']}" for i in _hard),
                  "｜成套:", (_ci.get("harmony") or {}).get("style") or "-",
                  "｜提示:", len(_r["issues"]) - len(_hard),
                  ("｜构图:" + _ci["gesture_swap"]) if _ci.get("gesture_swap") else "")
            if _ci.get("missing"):
                print("点不到（已跳过，未替换）：", "、".join(_ci["missing"]))
        if cimg is not None:
            poster_art = CP.save(cimg, f"compose-{a.id}-{a.tag or 'x'}")
            cover_raw = (f'<section style="margin:0;padding:0;line-height:0;'
                         f'font-size:0;"><img src="{L.url(poster_art)}" '
                         f'style="width:100%;display:block;margin:0;" /></section>')
    if a.cover == "wreath":
        # 花环式：底部晕染 + 一圈不同形状的素材 + 中间的字（一张整图）
        main = prof.get("wash") or "橙"
        wimg, _wi = CV.wreath(
            L.elements(prof["cat"]), cat=prof["cat"], color=prof["ink"],
            w=900, h=1080, ink=prof["ink"], paper=bsp["base"],
            keys=(main, CV.pair_key(main)), title=doc["title"],
            sub=doc["sub"] or "", meta="2026 · 12　第 233 期",
            folio="/ 01　" + prof["label"],
            serif=(prof["domain"] != "life"), seed=seed)
        if wimg is not None:
            poster_art = CV.save(wimg, f"wreath-{a.id}-{a.tag or 'x'}")
            cover_raw = (f'<section style="margin:0;padding:0;line-height:0;'
                         f'font-size:0;"><img src="{L.url(poster_art)}" '
                         f'style="width:100%;display:block;margin:0;" /></section>')
    elif a.cover == "poster":
        # 封面 = 图版位图 + 色板 + 真文字（不用"排一行"的插画带）
        img = P.art(items, w=900, h=620, ink=prof["ink"], paper="#FBFAF7",
                    hero=prof["hero"], seed=seed, wash=tex, wash_color=prof["ink"])
        if img is not None:
            poster_art = P.save(img, f"cover-{a.id}")
    art = "" if poster_art else T.garland(
        prof["cat"], seed, styles=prof["styles"],
        color=prof["ink"], mode=prof.get("garland", "cluster"))
    html, flags = T.decorate(html, cat=prof["cat"], seed=seed, cover_art=art,
                             texture=tex, paper=L.paper(seed=seed, name=prof["paper"]),
                             bg_css=BG.css(bsp, fade_top=740 if poster_art else 0))
    if poster_art:
        cp = T.cover_span(html)
        if cp:
            cover = cover_raw or P.cover_html(
                L.url(poster_art), ink=P._deep(prof["ink"]), title=doc["title"],
                lead=doc["sub"] or "", meta="2026 · 12　第 233 期",
                folio="/ 01　" + prof["label"], serif=(prof["domain"] == "science"))
            html = html[:cp[0]] + cover + html[cp[1]:]
            flags += "+" + a.cover

    if a.inline_art and imgs and not imgs[0].startswith("../_ph/"):
        # 原文里的图位自带 `_ph/` 占位地址，apply_images 只换【插图N】标记，
        # 换不掉已经写死的 src。这里按出现顺序，把剩下所有占位图替换成
        # 刚画的那几张（循环用），正文里不再留一个灰框。
        _k = [0]

        def _sub(m):
            u = imgs[_k[0] % len(imgs)]
            _k[0] += 1
            return 'src="%s"' % u
        html = re.sub(r'src="\.\./_ph/[^"]+"', _sub, html)
        # 图组框用 object-fit:cover 裁切（给照片用的）。插画本来四周有留白，
        # 裁掉的是"空气"，但物件会被切边 —— 换成 contain，图完整、框还在。
        html = re.sub(r'(<img src="[^"]*(?:inline-|_poster/)[^"]*"[^>]*?)'
                      r'object-fit:cover', r'\1object-fit:contain', html)
        print("  内文插图:", len(imgs), "张，替换占位", _k[0], "处")

    os.makedirs(a.out, exist_ok=True)
    name = f"rebuild-{a.id}" + (f"-{a.tag}" if a.tag else "")
    out = os.path.join(a.out, name + ".html")
    doc_html = ("<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
                f"<title>{doc['title']}</title>"
                "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
                "<style>body{margin:0;background:#f2f0ec;}"
                "#wx{width:640px;margin:0 auto;background:#fff;}</style>"
                "</head><body><div id=\"wx\">" + html + "</div></body></html>")
    open(out, "w", encoding="utf-8").write(doc_html)
    print("  ->", os.path.relpath(out, ROOT), "|", flags)
    if not a.no_shot:
        T.shoot(out, name)
    return out


if __name__ == "__main__":
    main()
