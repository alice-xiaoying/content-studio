# -*- coding: utf-8 -*-
"""模板装配：把"底纹 + 插画簇 + 版式包 + 站位图"拼成可直接用的推文模板。

走的是**真实产线**（services.skeleton_build.build），不是另写一套渲染：
  1. 手写结构 JSON（plan）—— 与 AI 输出的格式完全一致
  2. build() 出 HTML（皮肤、版面包、分割线、保真校验全跑）
  3. 后处理三件事：
     a. 封面注入底纹（background-image，微信支持，不用 position）
     b. 封面下方插一条插画簇（素材库里同题材的元素现拼）
     c. 图片位换成站位图（【插图N】→ _ph/ph-*.png）
  4. 落盘 HTML + 截图（Edge 无头，640 宽）

用法:
  python tools/template_build.py                # 全部
  python tools/template_build.py --id autumn    # 单个
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from PIL import Image  # noqa: E402

import illust_cluster as C  # noqa: E402
import canvas as CV  # noqa: E402
import compose as CP  # noqa: E402
import poster as P  # noqa: E402
from services import illust_lib as L  # noqa: E402
from services import skeleton_build as SB  # noqa: E402

TPL = os.path.join(ROOT, "data", "illust", "templates")
ART = os.path.join(TPL, "_art")
PREV = os.path.join(TPL, "_preview")


# ------------------------------------------------------------------ 插画簇
def garland(cat, seed, w=1240, h=240, groups=3, per=(3, 2, 2), only=None,
            styles=None, color="", mode="cluster"):
    """插画带：素材库里同题材元素拼成 2~3 小簇（簇内叠压、簇间留白）。

    不用"均匀铺一排"——那是货架。三簇、每簇内错位叠压、大小三层，
    读起来才像设计过的花边。

    styles/color 由领域档案给：科学类要蚀刻/线框，且单色稿要染成靛蓝，
    不然一条插画带上会同时出现"粉彩苹果"和"黑线原子"。

    mode="row" 是给**知识类**用的：几何体叠压会糊成一团（圆环压二十面体，
    谁也认不出），所以改成"标本排列"——等距、不压、只做轻微高低差。
    叶子叠叶子和多面体叠多面体，不是一回事。
    """
    import math
    import random as _r
    files = L.pick(cat, 40, seed=seed, styles=styles, color=color)
    if only:
        # 同题材里再按主体筛一次：秋天想要的是叶子，不是南瓜和稻草人。
        # 只比第一个短横线之前的部分 —— 染色后的文件名还多带一个色号后缀。
        files = [f for f in files
                 if os.path.basename(f).split("__")[-1].split("-")[0] in only]
    if len(files) < 3:
        files = L.pick(cat, 7, seed=seed, styles=styles, color=color)
    if not files:
        return ""
    rnd = _r.Random(seed)
    sprites = []
    for f in files:
        im = Image.open(os.path.join(ROOT, f)).convert("RGBA")
        im.thumbnail((int(w * 0.42), int(h * 0.95)), Image.LANCZOS)
        sprites.append(im)
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    if mode == "row":
        n = min(len(sprites), 5)
        base = h * 0.74
        slot = w / n * 0.84          # 每格净宽：不按格宽算，最右边那个会被切掉
        for i in range(n):
            im = sprites[i]
            scale = min(base / max(1, im.size[1]), slot / max(1, im.size[0]))
            scale *= rnd.uniform(0.86, 1.0)
            tw, th = max(24, int(im.size[0] * scale)), max(24, int(im.size[1] * scale))
            sp = im.resize((tw, th), Image.LANCZOS)
            px = int(w * (i + 0.5) / n)
            py = int(h * 0.52 + rnd.uniform(-0.05, 0.05) * h)
            canvas.alpha_composite(sp, (px - tw // 2, py - th // 2))
        os.makedirs(ART, exist_ok=True)
        name = f"{cat}-{seed}-row.png"
        path = os.path.join(ART, name)
        canvas.save(path, optimize=True)
        return "data/illust/templates/_art/" + name

    gx = [0.5] if groups == 1 else [0.16, 0.5, 0.84][:groups]
    idx = 0
    for gi, cx in enumerate(gx):
        n = per[gi % len(per)]
        # 簇内从大到小，大件在后、小件压在前面
        base = h * (0.94 if groups == 1 else 0.86)
        for k in range(n):
            im = sprites[idx % len(sprites)]
            idx += 1
            scale = base / max(1, im.size[1]) * (1.0 - 0.22 * k) * rnd.uniform(0.9, 1.1)
            tw = max(24, int(im.size[0] * scale))
            th = max(24, int(im.size[1] * scale))
            sp = im.resize((tw, th), Image.LANCZOS)
            if rnd.random() < 0.5:
                sp = sp.transpose(Image.FLIP_LEFT_RIGHT)
            sp = sp.rotate(rnd.uniform(-14, 14), expand=True, resample=Image.BICUBIC)
            px = int(w * cx + rnd.uniform(-0.045, 0.045) * w + (k - 1) * 0.02 * w)
            py = int(h * 0.55 + rnd.uniform(-0.10, 0.10) * h + (k - 1) * 0.04 * h)
            canvas.alpha_composite(sp, (px - sp.size[0] // 2, py - sp.size[1] // 2))
    os.makedirs(ART, exist_ok=True)
    name = f"{cat}-{seed}-garland.png"
    path = os.path.join(ART, name)
    canvas.save(path, optimize=True)
    return "data/illust/templates/_art/" + name


def cluster(cat, seed, w=1240, h=300, n=7, mode="band", scale=(0.42, 0.58)):
    """旧接口保留：均匀铺开的元素带（做分割线底图时用）。"""
    files = L.pick(cat, 6, seed=seed)
    if not files:
        return ""
    sprites = [Image.open(os.path.join(ROOT, f)).convert("RGBA") for f in files]
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    canvas = C.place(canvas, sprites, seed=seed, n=n, mode=mode,
                     anchor_scale=scale, small_scale=(scale[0] * 0.6, scale[1] * 0.72))
    os.makedirs(ART, exist_ok=True)
    name = f"{cat}-{seed}-{mode}.png"
    path = os.path.join(ART, name)
    canvas.save(path, optimize=True)
    return "data/illust/templates/_art/" + name


# ------------------------------------------------------------------ HTML 后处理
def _first_section_span(html):
    """第一个顶层 <section> 的 [起, 止)。封面就是它。"""
    m = re.search(r"<section\b", html)
    if not m:
        return None
    i, depth, pos = m.start(), 0, m.start()
    while pos < len(html):
        o = html.find("<section", pos)
        c = html.find("</section>", pos)
        if c < 0:
            return None
        if 0 <= o < c:
            depth += 1
            pos = o + len("<section")
        else:
            depth -= 1
            pos = c + len("</section>")
            if depth == 0:
                return (i, pos)
    return None


def cover_span(html):
    """封面 = 顶层第一个 <section> 里的**第二个** <section>（decorate 也这么认）。"""
    outer = _first_section_span(html)
    if not outer:
        return None
    inner = html.find("<section", outer[0] + len("<section"))
    if inner < 0 or inner >= outer[1]:
        return None
    return _span_from(html, inner)


def _span_from(html, start):
    """从 start 处的 <section 起，返回匹配的 (起, 止)。"""
    depth, pos = 0, start
    while pos < len(html):
        o = html.find("<section", pos)
        c = html.find("</section>", pos)
        if c < 0:
            return None
        if 0 <= o < c:
            depth += 1
            pos = o + len("<section")
        else:
            depth -= 1
            pos = c + len("</section>")
            if depth == 0:
                return (start, pos)
    return None


def _set_bg(html, span, decls):
    """把 span 内那个 section 的 style 里所有 background* 换掉。

    必须**整段替换**而不是追加：skin 已在同一属性里写了
    background / background-image 径向渐变，后写的会盖掉先写的
    （第一版就是把底纹写在前面，结果被渐变吃掉了）。
    """
    i, j = span
    k = html.find('style="', i, j)
    if k < 0:
        return html
    e = html.find('"', k + 7)
    style = html[k + 7:e]
    keep = [d for d in style.split(";")
            if d.strip() and not d.strip().startswith(("background",))]
    new = ";".join(keep + ([""] if keep else []) ) + ";" + ";".join(decls)
    return html[:k + 7] + new + html[e:]


_EN_TAIL = re.compile(
    r'<section style="font-size:10px;line-height:1\.9;[^"]*text-align:center;[^"]*">'
    r'([^<]{2,40})</section>')


def strip_dup_en(html):
    """章节尾部那个重复的英文小标：同一句在文中已出现过，就删掉这一次。

    这是产线里已有的一处重复（章节头已经带了 en，章末又打一遍），
    模板要"直接可用"，这里先按"重复即删"处理，不动产线行为。
    """
    for m in list(_EN_TAIL.finditer(html))[::-1]:
        txt = m.group(1).strip()
        if txt and html.count(txt) > 1:
            html = html[:m.start()] + html[m.end():]
    return html


def decorate(html, *, cat, seed, cover_art="", texture="", paper="", art_h="100%",
             bg_css=""):
    """整页纸底 + 封面水洗 + 封面下插画簇。任何一步拿不到素材就跳过那一步。"""
    outer = _first_section_span(html)
    if not outer:
        return html, "no-cover"
    inner = html.find("<section", outer[0] + len("<section"))
    cover = _span_from(html, inner) if inner >= 0 and inner < outer[1] else None
    if not cover:
        return html, "no-cover"
    flags = []
    html = strip_dup_en(html)

    # 1) 整页底：皮肤给的是满幅径向渐变（长文整篇染色太重），换成纸底 + 顶部水洗。
    #    水洗必须和纸底挂在**同一个**元素上：挂封面会用封面边界把墨迹切出一条直线。
    decls = []
    imgs, sizes, reps, poss = [], [], [], []
    if texture and not bg_css:
        imgs.append(f"url('{L.url(texture, prefix='../')}')")
        sizes.append("100% auto")
        reps.append("no-repeat")
        poss.append("center top")
        flags.append("wash")
    if paper and not bg_css:
        imgs.append(f"url('{L.url(paper, prefix='../')}')")
        sizes.append("640px auto")
        reps.append("repeat")
        poss.append("left top")
        flags.append("paper")
    if bg_css:
        # 第 95 批：底色由 bg_rules 定（纯白 / 多色晕染）。它已经是完整的
        # background 声明，纸纹与水洗都不再叠 —— 叠上去就变成"渐变 + 花纹"，
        # 正式场合该干净的时候不干净。
        html = _set_bg(html, outer, [bg_css.rstrip(";")])
        flags.append("bg")
    elif imgs:
        decls = ["background:#FBFAF7",
                 "background-image:" + ",".join(imgs),
                 "background-size:" + ",".join(sizes),
                 "background-repeat:" + ",".join(reps),
                 "background-position:" + ",".join(poss)]
        html = _set_bg(html, outer, decls)

    # 3) 封面之后插一条插画簇（素材库同题材元素现拼）
    if cover_art:
        cover = _span_from(html, html.find("<section", outer[0] + len("<section")))
        if cover:
            frag = (f'<section style="padding:0 26px;margin:-14px 0 6px;line-height:0;'
                    f'text-align:center;">'
                    f'{L.img_tag(cover_art, prefix="../", w=art_h, style="margin:0 auto;")}'
                    f'</section>')
            html = html[:cover[1]] + frag + html[cover[1]:]
            flags.append("art")

    return html, "+".join(flags) or "plain"


# ------------------------------------------------------------------ 模板定义
def secs(title, body, *, gallery=0, quote=None, stats=None, note=None):
    """一段正文 + 可选图组/引用/数据。"""
    blocks = [{"type": "body", "paras": [body]}]
    if gallery:
        blocks.append({"type": "gallery",
                       "imgs": [f"【插图{g + 1}】" for g in range(gallery)],
                       "pattern": {1: "1", 2: "1-2", 3: "3", 4: "2x2"}[gallery]})
    if quote:
        blocks.append({"type": "quote", "title": quote[0], "lines": quote[1]})
    if stats:
        blocks.append({"type": "stats", "items": stats})
    if note:
        blocks.append({"type": "note", "text": note})
    return blocks


TEMPLATES = [
    {
        "id": "autumn-essay", "doc_no": "2026·10", "cat": "秋季", "pack": "scrapbook",
        "art": ["maple", "ginkgo", "oak", "branch", "acorn", "chestnut"],
        "title": "风把秋天吹到了窗台上",
        "sub": "一整个十月，我都在收集落叶",
        "ghost": "AUTUMN",
        "pick": ["ph-3x2", "ph-1x1"],
        "sections": [
            {"no": "01", "title": "第一片叶子落下时", "en": "THE FIRST LEAF", "head": "ghost",
             "blocks": secs("窗台", "十月的风一起来，窗台上就落了一层薄薄的金色。先是几片枫叶，"
                                    "后来是银杏。我蹲在那里一片一片捡，捡到手指发凉，"
                                    "才发现同一棵树上掉下来的叶子，竟然没有两片是一样的。",
                            gallery=2,
                            quote=("一片叶子的一生", ["从绿到黄，用了整个夏天；",
                                                     "从黄到落，只用一个傍晚。"]))},
            {"no": "02", "title": "把它们排成一条线", "en": "SORTED BY COLOR", "head": "tag",
             "blocks": secs("按颜色排开", "我把捡回来的叶子按颜色深浅排在桌上，从橙红到浅黄，"
                                          "像一条被拉长的秋天。中间那几片边缘卷起来的，是风最大的那天掉的。",
                            gallery=1,
                            note="叶子夹进书里，一个月后翻开还有味道。")},
            {"no": "03", "title": "秋天是一种可以收藏的季节", "en": "KEEP IT", "head": "stack",
             "blocks": secs("收进本子", "最后我挑了几片压在书里，顺手写下日期和地点。"
                                        "明年这个时候翻开，大概会想起今年站在树下抬头的那几分钟。")},
        ],
        "ending": {"title": "秋天会走，叶子留下", "body": "愿你也有一个可以慢慢收集的季节。",
                   "sign": "写于十月的最后一天", "word": "OCTOBER", "var": "tape"},
        "watermark": "AUTUMN",
    },
    {
        "id": "winter-market", "doc_no": "2026·12", "cat": "冬季", "pack": "classic",
        "art": ["snowflake", "pine-branch", "holly", "mitten", "wool-hat", "hot-cocoa"],
        "title": "冬日市集：三十个摊位的暖",
        "sub": "12 月 20 日 · 老城区钟楼广场",
        "kicker": "WINTER MARKET", "meta": "2026.12.20 — 12.22 · 每日 11:00—21:00",
        "pick": ["ph-16x9", "ph-3x2", "ph-1x1"],
        "sections": [
            {"no": "01", "title": "三天，三十个摊位", "en": "THIRTY STALLS", "head": "badge",
             "blocks": secs("开市", "从钟楼往南走五十米，就能闻到热红酒的味道。今年一共三十个摊位，"
                                    "手作、热食、旧书、花艺各占一片。摊位之间留了两米宽，"
                                    "推婴儿车也能慢慢逛完。",
                            gallery=1,
                            stats=[{"value": "30", "unit": "个", "label": "摊位"},
                                   {"value": "3", "unit": "天", "label": "开市时长"},
                                   {"value": "21", "unit": "点", "label": "每日收市"}])},
            {"no": "02", "title": "逛市集的顺序", "en": "HOW TO WALK", "head": "tag",
             "blocks": secs("路线", "建议从北口进：先买一杯热的，再往里走。手作区在中间，"
                                    "人多的时候容易堵，可以先去最里面的旧书摊，回头再逛。",
                            gallery=2,
                            quote=("一个小提醒", ["晚上七点后人最多，",
                                                  "想拍照的话，下午四点光线最好。"]))},
            {"no": "03", "title": "带上你的旧书", "en": "BRING A BOOK", "head": "stack",
             "blocks": secs("换书", "旧书摊可以以书换书，一本换一本，不限次数。去年有人用一本旧诗集换走了一整套连环画。",
                            gallery=1,
                            note="现场有热饮，自带杯子减两元。")},
        ],
        "ending": {"title": "灯亮起来的时候，冬天就没那么冷了",
                   "body": "十二月二十日，钟楼广场见。", "sign": "主办：老城区文化站",
                   "word": "WINTER", "var": "ticket"},
        "watermark": "WINTER",
    },
    {
        "id": "food-review", "doc_no": "食记-12", "cat": "食物", "pack": "archive",
        "art": ["croissant", "bread", "baguette", "coffee", "pretzel", "cookie"],
        "title": "这家面包店只卖六样东西",
        "sub": "排队四十分钟，值不值",
        "ghost": "BREAD",
        "pick": ["ph-1x1", "ph-4x3", "ph-1x1", "ph-3x2"],
        "sections": [
            {"no": "01", "title": "菜单只有六行", "en": "SIX ITEMS", "head": "badge",
             "blocks": secs("推门", "店里只有六样：原味可颂、巧克力可颂、酸种、牛奶吐司、"
                                   "肉桂卷、以及每天限量的那一款。柜台上没有价目表，"
                                   "价格写在收银台旁边的小黑板上。",
                            gallery=2)},
            {"no": "02", "title": "值得排的那一个", "en": "THE ONE", "head": "tag",
             "blocks": secs("酸种", "外壳敲起来是脆的，掰开里面有大孔，气孔边缘发亮。"
                                   "放凉了也好吃，第二天烤三分钟能回来八成。",
                            gallery=2,
                            quote=("店主的说法", ["面团要慢，急不得。",
                                                  "今天发的面，明天才进炉。"]),
                            note="下午两点后会补一次货，排队会短一些。")},
            {"no": "03", "title": "六样里我不推荐的两样", "en": "SKIP THESE", "head": "stack",
             "blocks": secs("实话", "肉桂卷偏甜，糖霜厚；牛奶吐司更适合做三明治，单吃没什么味道。"
                                   "如果只买一样，买酸种。")},
        ],
        "ending": {"title": "好吃的面包，值得等",
                   "body": "下次去，我想试试那款限量的。", "sign": "食记 · 第 12 期",
                   "word": "BREAD", "var": "card"},
        "watermark": "TASTE",
    },
    {
        "id": "tech-explain", "doc_no": "IMG-03", "cat": "数码", "pack": "editorial",
        "art": ["camera", "instant-camera", "lens", "tripod", "flashlight"],
        "title": "手机摄影的三个错觉",
        "sub": "你以为的清晰，可能只是锐化",
        "ghost": "SENSOR",
        "pick": ["ph-16x9", "ph-4x3", "ph-1x1"],
        "sections": [
            {"no": "01", "title": "像素高不等于画质好", "en": "MEGAPIXEL MYTH", "head": "ghost",
             "blocks": secs("数字的误导", "两亿像素听起来很唬人，但决定画质的首先是传感器面积和单像素进光量。"
                                        "同样尺寸的传感器，像素越密，单个像素越小，暗光下噪点越多。",
                            stats=[{"value": "1/1.3", "unit": "英寸", "label": "主摄传感器"},
                                   {"value": "50", "unit": "MP", "label": "实际输出像素"},
                                   {"value": "24", "unit": "mm", "label": "等效焦距"}])},
            {"no": "02", "title": "算法锐化会骗过眼睛", "en": "SHARPENING", "head": "tag",
             "blocks": secs("锐化", "很多手机在出图时会加一圈高对比边缘，第一眼很「清楚」，"
                                   "放大看却是白边和噪点。把图缩到手机屏幕大小，差别就没了。",
                            gallery=2,
                            quote=("一个笨办法", ["把照片放大到 200%，",
                                                  "看物体边缘有没有一圈亮线。"]))},
            {"no": "03", "title": "真正能提升画质的三件事", "en": "WHAT WORKS", "head": "stack",
             "blocks": secs("顺序", "一，擦干净镜头；二，光线不足时找支撑点；三，别用数码变焦，走两步。"
                                   "这三件比换手机便宜得多。", gallery=1)},
        ],
        "ending": {"title": "工具的上限，往往不是你的上限",
                   "body": "先把手里的机器用透。", "sign": "影像笔记", "word": "LIGHT",
                   "var": "card"},
        "watermark": "PHOTO",
    },
    {
        "id": "travel-log", "doc_no": "COAST-04", "cat": "出行", "pack": "chronicle",
        "art": ["sailboat", "anchor", "map", "compass", "binoculars", "lifebuoy"],
        "title": "在海边住了四天",
        "sub": "每天只做三件事：走路、吃饭、看潮水",
        "ghost": "COAST",
        "pick": ["ph-3x2", "ph-16x9", "ph-1x1", "ph-2x3"],
        "sections": [
            {"no": "01", "title": "第一天：找一条能走到海边的路", "en": "DAY ONE", "head": "wave",
             "blocks": secs("到镇", "小镇只有一条主街，尽头是码头。我住在街尾的二层，"
                                   "推开窗能看见桅杆。房东说，往东走十分钟有一片没人的沙滩。",
                            gallery=2)},
            {"no": "02", "title": "第二天：潮水退下去三百米", "en": "LOW TIDE", "head": "tag",
             "blocks": secs("退潮", "早上六点半，潮水退到最远。滩上全是贝壳和碎瓷片，"
                                   "有人拎着桶在捡。我走了很久，回头看见自己的脚印被浪抹平。",
                            gallery=2,
                            quote=("记在本子上的一句", ["海不记得你来过，",
                                                        "但你会记得海。"]))},
            {"no": "03", "title": "第四天：把行程删掉一半", "en": "DAY FOUR", "head": "stack",
             "blocks": secs("留白", "原本计划去三个地方，最后只去了一个。剩下的时间坐在防波堤上，"
                                   "看渔船回港。旅行里最值钱的部分，往往是没安排的那几个小时。")},
        ],
        "ending": {"title": "下次还来，不带计划", "body": "四天，够记住一个地方的潮汐。",
                   "sign": "海边手记", "word": "TIDE", "var": "ticket"},
        "watermark": "COAST",
    },
    {
        "id": "home-desk", "doc_no": "DESK-07", "cat": "家居", "pack": "letter",
        "art": ["basket", "plant-pot", "candle", "vase", "bookshelf", "stool"],
        "title": "把桌面清空的七个动作",
        "sub": "不用买收纳盒，先做减法",
        "ghost": "DESK",
        "pick": ["ph-3x2", "ph-1x1", "ph-4x3"],
        "sections": [
            {"no": "01", "title": "先把所有东西拿出来", "en": "EMPTY IT", "head": "badge",
             "blocks": secs("清空", "桌面之所以乱，是因为它替所有东西承担了「临时放置」的功能。"
                                   "把抽屉、笔筒、桌角全部清空，只留一张桌面。这一步最费时间，也最有效。",
                            gallery=1,
                            note="准备一个箱子当「待定区」，不确定的东西先放进去。")},
            {"no": "02", "title": "按使用频率分三堆", "en": "THREE PILES", "head": "tag",
             "blocks": secs("分堆", "每天用的、每周用的、几乎不用的。每天用的留在手边，"
                                   "每周用的进抽屉，几乎不用的装箱收起来。放一个月，没打开过的就可以处理了。",
                            gallery=2,
                            stats=[{"value": "7", "unit": "件", "label": "桌面常驻物品"},
                                   {"value": "1", "unit": "个", "label": "待定箱"},
                                   {"value": "30", "unit": "天", "label": "观察期"}])},
            {"no": "03", "title": "留一块空的地方", "en": "LEAVE IT EMPTY", "head": "stack",
             "blocks": secs("留白", "最后一定要留一块空桌面，什么也不放。它是桌面能保持整洁的原因——"
                                   "新东西进来时有地方临时落脚，你就不会随手一塞。", gallery=1)},
        ],
        "ending": {"title": "桌面空出来，脑子也会空出来",
                   "body": "从清空开始，不用买任何东西。", "sign": "整理手记", "word": "SPACE",
                   "var": "card"},
        "watermark": "ORDER",
    },
]


# ------------------------------------------------------------------ 装配
def build_one(tpl, shots=True, cover="poster", tag=""):
    # 领域档案：题材、画法、墨色、纸底一次all给定，不再散在各处猜
    prof = L.profile(tpl["title"])
    cat = tpl.get("cat") or prof["cat"]
    if cat != prof["cat"]:
        # 模板点名的题材可能不在路由给的领域里（"秋季"模板被路由成 life），
        # 配色/画法要按**真题材**所在的领域取，否则秋天用的是生活类的暖灰。
        sid = L.CAT_DOMAIN.get(cat, prof["domain"])
        d = L.DOMAINS.get(sid, {})
        prof = dict(prof, domain=sid, cat=cat,
                    ink=d.get("ink", prof["ink"]), paper=d.get("paper", prof["paper"]),
                    wash=d.get("wash", prof["wash"]),
                    wash_where=d.get("wash_where", prof["wash_where"]),
                    styles=list(d.get("styles", prof["styles"])), label=d.get("label", ""))
    prof["hero"] = list(L.HERO.get(cat, ()))
    # 不能用内置 hash()：Python 每个进程的字符串哈希都不同，同一模板会每次换版式
    seed = int(hashlib.md5(tpl["id"].encode()).hexdigest()[:6], 16) % 9999
    plan = {
        "cover_style": "report" if tpl.get("kicker") else "clean",
        "title": tpl["title"], "sub": tpl.get("sub", ""),
        "ghost": tpl.get("ghost", ""), "pack": tpl["pack"],
        "skin": {"name": SKIN_FOR.get(cat, "morandi"), "why": "题材"},
        "kicker": tpl.get("kicker", ""), "meta": tpl.get("meta", ""),
        "toc_pos": "none", "doc_no": tpl.get("doc_no", ""),
        "sections": tpl["sections"],
        "ending": tpl["ending"], "watermark": tpl["watermark"],
    }
    article = "\n".join(p for s in tpl["sections"] for b in s["blocks"]
                        for p in b.get("paras", []) + b.get("lines", []))
    imgs = [f"../_ph/{p}.png" for p in tpl["pick"]]
    # 每章第一个图组按顺序占用插图位
    html, rep = SB.build(json.dumps(plan, ensure_ascii=False),
                         SB.tokens_from_theme({}), article=article,
                         deco="auto", seed=seed, images=imgs, theme={})
    if not html:
        print(f"  !! {tpl_id(tpl)} 渲染失败 {rep.get('error')}")
        return None

    tex = L.bg(cat, family="wash", where=prof["wash_where"], seed=seed,
               hue=prof["wash"])
    items = L.pick_meta(cat, 14, seed=seed, styles=prof["styles"],
                        only=tpl.get("art") or None)
    cover_png, cover_raw = "", ""
    if cover == "compose":
        # 造型式封面：稀疏几件摆一个造型（见 compose.py 的六种手势）
        main = prof.get("wash") or "橙"
        cim, _ci = CP.compose(
            L.elements(cat), cat=cat, color=prof["ink"], w=900, h=1080,
            ink=prof["ink"], paper="#FBF7EE", keys=(main, CV.pair_key(main)),
            hero=prof.get("hero") or (), title=tpl["title"],
            sub=tpl.get("sub", ""),
            meta="　".join(x for x in (tpl.get("doc_no", ""), tpl.get("meta", "")) if x),
            folio="　".join(x for x in ("/ 01", prof.get("label", "")) if x),
            serif=(prof.get("domain") != "life"), seed=seed)
        if cim is not None:
            cover_png = CP.save(cim, "compose-" + tpl["id"] + tag)
            cover_raw = (f'<section style="margin:0;padding:0;line-height:0;'
                         f'font-size:0;"><img src="{L.url(cover_png)}" '
                         f'style="width:100%;display:block;margin:0;" /></section>')
    if cover == "wreath":
        # 花环式封面：底部晕染 + 一圈同题材的素材 + 中间的字
        main = prof.get("wash") or "橙"
        wim, _ = CV.wreath(
            L.elements(cat), cat=cat, color=prof["ink"], w=900, h=1080,
            ink=prof["ink"], paper="#FBF7EE", keys=(main, CV.pair_key(main)),
            title=tpl["title"], sub=tpl.get("sub", ""),
            meta="　".join(x for x in (tpl.get("doc_no", ""), tpl.get("meta", "")) if x),
            folio="　".join(x for x in ("/ 01", prof.get("label", "")) if x),
            serif=(prof.get("domain") != "life"), seed=seed)
        if wim is not None:
            cover_png = CV.save(wim, "wreath-" + tpl["id"] + tag)
            cover_raw = (f'<section style="margin:0;padding:0;line-height:0;'
                         f'font-size:0;"><img src="{L.url(cover_png)}" '
                         f'style="width:100%;display:block;margin:0;" /></section>')
    if not cover_png:
        par = P.art(items, w=900, h=620, ink=prof["ink"], paper="#FBFAF7",
                    hero=prof["hero"], seed=seed, wash=tex, wash_color=prof["ink"])
        cover_png = P.save(par, "cover-" + tpl["id"] + tag) if par is not None else ""
    art = "" if cover_png else garland(
        cat, seed, only=tpl.get("art"), styles=prof["styles"],
        color=prof["ink"], mode=prof.get("garland", "cluster"))
    html, flags = decorate(html, cat=cat, seed=seed, cover_art=art,
                           texture=tex, paper=L.paper(seed=seed, name=prof["paper"]))
    if cover_png:
        cp = cover_span(html)
        if cp:
            html = html[:cp[0]] + (cover_raw or P.cover_html(
                L.url(cover_png), ink=P._deep(prof["ink"]), title=tpl["title"],
                lead=tpl.get("sub", ""),
                meta="　".join(x for x in (tpl.get("doc_no", ""), tpl.get("meta", "")) if x),
                folio="　".join(x for x in ("/ 01", prof.get("label", "")) if x),
                serif=(prof.get("domain") == "science"))) + html[cp[1]:]
            flags += "+" + cover

    os.makedirs(TPL, exist_ok=True)
    out = os.path.join(TPL, tpl["id"] + tag + ".html")
    doc = ("<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
           f"<title>{tpl['title']}</title>"
           "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
           "<style>body{margin:0;background:#f2f0ec;}"
           "#wx{width:640px;margin:0 auto;background:#fff;}</style>"
           "</head><body><div id=\"wx\">" + html + "</div></body></html>")
    open(out, "w", encoding="utf-8").write(doc)
    pl = rep.get("plan") or {}
    pats = [b.get("pattern") for s in pl.get("sections", []) for b in s.get("blocks", [])
            if b.get("type") == "gallery"]
    print(f"  {tpl['id']:14s} {tpl['pack']:10s} {flags:12s} "
          f"gallery={pats} 保真={rep.get('fidelity', {}).get('rate')}")
    if shots:
        shoot(out, tpl["id"] + tag)
    return out


SKIN_FOR = {
    "秋季": "cream-warmth", "冬季": "mist-blue", "食物": "cream-warmth",
    "数码": "mist-blue", "出行": "olive-journal", "家居": "morandi",
}


def tpl_id(t):
    return t["id"]


def shoot(html_path, name):
    os.makedirs(PREV, exist_ok=True)
    js = os.path.join(ROOT, "frontend", "_cmp_slice.mjs")
    prefix = os.path.join(PREV, name)
    for f in os.listdir(PREV):
        if f.startswith(name + "_") and f.endswith(".png"):
            os.remove(os.path.join(PREV, f))
    r = subprocess.run(["node", js, html_path, prefix, "1400"],
                       cwd=os.path.join(ROOT, "frontend"),
                       capture_output=True, text=True, timeout=180)
    print("     shot:", (r.stdout or r.stderr).strip()[:80])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--id", default="")
    p.add_argument("--no-shot", action="store_true")
    p.add_argument("--cover", default="poster",
                   choices=["poster", "band", "wreath", "compose"])
    p.add_argument("--tag", default="", help="输出名后缀（同一模板做 A/B 用）")
    a = p.parse_args()
    tpls = [t for t in TEMPLATES if not a.id or a.id in t["id"]]
    print(f"素材库 {L.manifest()}")
    for t in tpls:
        build_one(t, shots=not a.no_shot, cover=a.cover, tag=a.tag)


if __name__ == "__main__":
    main()
