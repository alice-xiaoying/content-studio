# -*- coding: utf-8 -*-
"""插画 / 底纹素材库（第 87 批）—— 排版产线取素材的统一入口。

两类资产，各一个索引：
  data/illust/index.json        1100+ 张透明底插画元素（30 题材 / 13 画法）
  data/illust/tex/manifest.json  105 张底纹（纸基/水墨/格子/渐变/笔触/噪点）

对外只暴露四件事：
  profile(text)       标题/正文 → 领域档案（题材族 + 画法 + 墨色 + 纸底）
  cat_for(title)      标题 → 题材（决定用哪族底纹、哪组元素）
  bg(cat, ...)        题材 → 底纹相对路径
  pick(cat, n, seed)  题材 → n 张**不同主体**的元素（同一 seed 稳定）
  img(path, ...)      生成 <img> 片段

路径一律是**项目相对路径**（data/illust/...）。谁用谁负责换成自己那套 URL
（独立模板用 ../，上传后走 /uploads/，线上走绝对地址）。

—— 第 88 批：**领域层** ——
以前只有一个"生活插画库"，于是黎曼猜想那篇也被配上枫叶和咖啡杯。
现在题材分成八个领域（与 deco_glyph.SETS 同名同色），
每个领域自带：可用题材、画法偏好、墨色（用于给单色线稿上色）、纸底与墨韵。
"""
from __future__ import annotations

import hashlib
import json
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ILL = os.path.join(ROOT, "data", "illust")
IDX = os.path.join(ILL, "index.json")
TEX = os.path.join(ILL, "tex", "manifest.json")

# 题材 → 墨色（底纹用什么颜色洇）
CAT_HUE = {
    "秋季": "橙", "冬季": "靛蓝", "春季": "粉", "夏季": "青",
    "果蔬": "橙", "厨房": "橙", "食物": "橙", "家居": "茶",
    "纸品": "茶", "文具": "靛蓝", "数码": "靛蓝", "服饰": "紫",
    "出行": "青", "运动健康": "墨绿", "乐器": "紫", "玩具": "粉",
    "工具": "灰", "植物": "墨绿", "宠物": "黄", "装饰": "紫",
    "节庆": "朱红", "春节": "朱红", "教育": "靛蓝", "职场": "灰",
    "数理": "靛蓝", "天文": "靛蓝", "化学生物": "青", "科学仪器": "靛蓝",
    "工程": "灰", "学术": "茶",
}

# 标题关键词 → 题材（按顺序匹配，先具体后笼统）
# ★ 知识类排在最前：它们最具体，被"读书/总结/随笔"这种笼统词抢走就白做了
CAT_WORDS = [
    # ---- 知识类（第 88 批）----
    ("数理", ("数学", "几何", "方程", "定理", "猜想", "素数", "黎曼", "微积分",
             "概率", "拓扑", "公式", "维度", "无穷", "数论", "函数")),
    ("天文", ("天文", "宇宙", "星座", "星空", "行星", "月相", "银河", "彗星",
             "日食", "望远镜", "轨道", "星系")),
    ("化学生物", ("化学", "分子", "原子", "细胞", "基因", "DNA", "蛋白", "物种",
                "生物", "细菌", "病菌", "化石", "标本", "酶")),
    ("科学仪器", ("仪器", "显微镜", "实验器材", "测量", "钟摆", "放大镜", "天秤")),
    ("工程", ("工程", "机械", "齿轮", "桥梁", "桥", "拱", "塔", "承重", "材料",
             "电路", "制造", "建筑", "结构", "力")),
    ("学术", ("读书", "书单", "文献", "论文", "思想", "哲学", "人文", "历史",
             "经典", "学者", "考据", "古籍", "博物馆")),
    # ---- 生活类 ----
    ("秋季", ("秋", "枫", "落叶", "银杏", "霜降", "白露", "立秋")),
    ("冬季", ("冬", "雪", "圣诞", "小雪", "大雪", "冬至", "寒")),
    ("春季", ("春", "樱", "花季", "清明", "谷雨", "立春")),
    ("夏季", ("夏", "荷", "蝉", "大暑", "小暑", "立夏")),
    ("食物", ("食谱", "菜谱", "烘焙", "咖啡", "甜品", "早餐", "美食", "吃")),
    ("果蔬", ("水果", "蔬菜", "苹果", "橙子", "莓")),
    ("厨房", ("厨房", "锅", "做饭", "灶")),
    ("文具", ("文具", "笔记", "手账", "本子", "笔")),
    ("纸品", ("信", "邮票", "明信片", "火漆", "贺卡", "邮")),
    ("数码", ("手机", "电脑", "科技", "数码", "相机", "芯片", "AI", "算法")),
    ("服饰", ("穿搭", "衣", "时尚", "毛衣", "鞋", "包")),
    ("出行", ("旅行", "出行", "火车", "飞机", "地图", "露营", "城市")),
    ("运动健康", ("运动", "健身", "跑步", "瑜伽", "健康", "睡", "药")),
    ("乐器", ("音乐", "吉他", "钢琴", "乐器", "歌")),
    ("玩具", ("玩具", "童年", "积木", "熊", "游戏")),
    ("工具", ("工具", "修", "DIY", "装")),
    ("植物", ("植物", "花", "盆栽", "园艺", "绿植", "草")),
    ("宠物", ("猫", "狗", "宠物", "毛孩子")),
    ("家居", ("家居", "家", "房间", "收纳", "沙发", "窗台")),
    ("职场", ("职场", "工作", "汇报", "效率", "团队")),
    ("教育", ("学习", "考试", "课", "教育", "书单", "读书")),
    ("节庆", ("节", "新年", "生日", "中秋", "端午", "元宵", "国庆")),
    ("装饰", ("总结", "回顾", "观点", "随笔")),
]

# ── 领域层 ────────────────────────────────────────────────────────
# 领域 id 与 deco_glyph.SETS 完全同名（autumn/winter/spring/summer/science/
# culture/business/life），这样配色只有一处在管：花纹套给主色，这里只是
# 把同一个色拿去给单色线稿上色。两边各写一套色，必然越跑越远。
DOMAINS = {
    "science": {
        "label": "理性/科学",
        "cats": ("数理", "天文", "化学生物", "科学仪器", "工程"),
        "styles": ("etching", "schematic", "wire", "glyph", "diagram", "line"),
        "ink": "#2C6480", "paper": "paper-mist", "wash": "靛蓝", "wash_where": "top",
        "garland": "row",
    },
    "culture": {
        "label": "人文/学术",
        "cats": ("学术", "文房", "纸品", "装饰"),
        "styles": ("woodcut", "etching", "line", "silhouette"),
        "ink": "#8C3A2B", "paper": "paper-xuan", "wash": "茶", "wash_where": "corner",
    },
    "business": {
        "label": "商务/职场",
        "cats": ("行业", "数码", "工具"),
        "styles": ("glyph", "line", "geometric", "schematic"),
        "ink": "#1E3A5C", "paper": "paper-mist", "wash": "靛蓝", "wash_where": "corner",
        "garland": "row",
    },
    "life": {
        "label": "日常/生活",
        "cats": ("生活", "家居", "厨房", "文具", "玩具", "服饰", "出行",
                 "运动健康", "乐器", "宠物", "植物", "食物", "果蔬"),
        "styles": ("flat", "doodle", "pastel", "paper", "geometric"),
        "ink": "#C97B4E", "paper": "paper-oat", "wash": "橙", "wash_where": "top",
    },
    "autumn": {
        "label": "秋季", "cats": ("秋季",), "styles": ("flat", "paper", "doodle", "silhouette"),
        "ink": "#B4451F", "paper": "paper-oat", "wash": "橙", "wash_where": "top",
    },
    "winter": {
        "label": "冬季", "cats": ("冬季",), "styles": ("line", "flat", "geometric", "paper"),
        "ink": "#4F7691", "paper": "paper-mist", "wash": "青", "wash_where": "corner",
    },
    "spring": {
        "label": "春季", "cats": ("春季",), "styles": ("pastel", "flat", "doodle", "paper"),
        "ink": "#D2708C", "paper": "paper-blush", "wash": "粉", "wash_where": "top",
    },
    "summer": {
        "label": "夏季", "cats": ("夏季",), "styles": ("flat", "geometric", "paper", "doodle"),
        "ink": "#1F8A7A", "paper": "paper-sage", "wash": "青", "wash_where": "top",
    },
}

# 领域没写明时的兜底顺序：只在中性领域里轮换，**绝不轮到四季**
# —— 一座桥为什么不会塌，不该被配成"冬日"。季节只能由内容词决定。
_DOMAIN_ORDER = ("life", "culture", "business")

_idx = None
_tex = None


def _load():
    global _idx, _tex
    if _idx is None:
        try:
            _idx = json.load(open(IDX, encoding="utf-8"))
        except Exception:
            _idx = {"cats": {}}
    if _tex is None:
        try:
            _tex = json.load(open(TEX, encoding="utf-8"))
        except Exception:
            _tex = {"items": []}
    return _idx, _tex


def cats() -> list:
    idx, _ = _load()
    return sorted(idx.get("cats", {}).keys())


CAT_DOMAIN = {
    "秋季": "autumn", "冬季": "winter", "春季": "spring", "夏季": "summer",
    "数理": "science", "天文": "science", "化学生物": "science",
    "科学仪器": "science", "工程": "science",
    "学术": "culture", "文房": "culture", "纸品": "culture", "装饰": "culture",
    "行业": "business", "数码": "business", "工具": "business",
}


def _first_cat(text: str, allow=None) -> str:
    s = text or ""
    have = set(cats())
    for cat, words in CAT_WORDS:
        if allow and cat not in allow:
            continue
        if cat in have and any(w in s for w in words):
            return cat
    return ""


def domain_for(text: str = "") -> str:
    """标题/正文 → 领域 id（与 deco_glyph.SETS 同名）。

    先按题材词定（最准），没题材词再交给花纹套的题材词，
    最后才按标题哈希轮换 —— 同一篇稳定，不同篇不至于永远同一个领域。
    """
    cat = _first_cat(text)
    if cat:
        return CAT_DOMAIN.get(cat, "life")
    # 题材词没命中，再看花纹套那套题材词（数学/文化/商务/生活）
    s = text or ""
    try:
        from . import deco_glyph
        for words, sets in deco_glyph._KW:
            if any(w in s for w in words):
                if sets[0] in DOMAINS:
                    return sets[0]
                break
    except Exception:
        pass
    h = int(hashlib.md5((text or "x").encode("utf-8")).hexdigest()[:6], 16)
    return _DOMAIN_ORDER[h % len(_DOMAIN_ORDER)]


def profile(text: str = "", want: str = "") -> dict:
    """一篇稿子的素材档案：领域 / 题材 / 画法 / 墨色 / 纸底 / 墨韵。

    产线只要拿这一个 dict，就不该再自己猜"该配什么图"。
    want 是 AI 点名的领域（plan.domain，白名单内才认），跟 plan.pack 一个道理：
    AI 只点名，色值和画法由代码定，它写不出"#2C6480"这种越界的东西。
    """
    sid = want if want in DOMAINS else domain_for(text)
    d = DOMAINS.get(sid) or DOMAINS["life"]
    have = set(cats())
    dcats = [c for c in d["cats"] if c in have]
    cat = _first_cat(text, allow=set(dcats)) or (dcats[0] if dcats else "")
    if not cat:
        cat = _first_cat(text)
    return {
        "domain": sid, "label": d["label"], "cat": cat,
        "cats": dcats, "styles": list(d["styles"]),
        "ink": d["ink"], "paper": d["paper"],
        "wash": d["wash"], "wash_where": d["wash_where"],
        "garland": d.get("garland", "cluster"),
        "hero": list(HERO.get(cat, ())),
    }


# 各题材里"当主体撑得住台面"的那几件（按优先级）。
# 没有这张表会怎样：秋季排版挑到"蘑菇"当封面主体（它长宽比接近 1、够实心，
# 排版算法的那个评分正好偏爱它），而这篇讲的是收集落叶。
HERO = {
    "秋季": ("maple", "ginkgo", "oak", "branch", "acorn", "chestnut", "reed"),
    "冬季": ("snow", "pine", "snowman", "mitten", "scarf", "mug"),
    "春季": ("cherry", "sakura", "sprout", "tulip", "kite", "rain"),
    "夏季": ("lotus", "sun", "watermelon", "fan", "cicada", "ice"),
    "数理": ("icosahedron", "trefoil", "mobius", "torus", "hypercube",
             "dodecahedron", "solids", "octahedron"),
    "天文": ("ringed", "orbit", "crescent", "eclipse", "armillary", "sun", "star"),
    "化学生物": ("dna", "molecule", "cell", "neuron", "flask", "microscope"),
    "科学仪器": ("microscope", "telescope", "armillary", "astrolabe", "prism", "pendulum"),
    "工程": ("turbine", "truss", "arch", "propeller", "circuit", "spring"),
    "学术": ("book", "open", "quill", "globe", "laurel", "scroll", "compass"),
}


def cat_for(text: str, fallback: str = "") -> str:
    """标题/正文 → 最贴近的题材；一个都不中返回 fallback。"""
    cat = _first_cat(text)
    if cat:
        return cat
    return fallback


def elements(cat: str = "", tone: str = "", style: str = "") -> list:
    idx, _ = _load()
    out = []
    for c, info in idx.get("cats", {}).items():
        if cat and c != cat:
            continue
        for it in info.get("items", []):
            if tone and it.get("tone") != tone:
                continue
            if style and it.get("style") != style:
                continue
            out.append(it)
    return out


# ── 单色线稿上色 ────────────────────────────────────────────────
# 蚀刻/线框/符号都只有墨色，直接摆上去是"黑线"，跟科学类那套靛蓝对不上。
# 这里按亮度重算 alpha（浅的地方更透），再统一染色 —— 白晕也一起消掉了。
_TINT = os.path.join(ILL, "_tint")


def tinted(file: str, color: str = "") -> str:
    """把单色元素染成 color（十六进制）；带缓存，重复调用不重复算。"""
    if not file or not color:
        return file
    if not file.startswith("data/"):
        return file
    src = os.path.join(ROOT, file)
    if not os.path.exists(src):
        return file
    try:
        os.makedirs(_TINT, exist_ok=True)
        name = os.path.basename(file).rsplit(".", 1)[0] + "-" + color.lstrip("#") + ".png"
        dst = os.path.join(_TINT, name)
        if os.path.exists(dst):
            return os.path.relpath(dst, ROOT).replace("\\", "/")
        from PIL import Image
        import numpy as np
        im = Image.open(src).convert("RGBA")
        arr = np.array(im).astype(np.float32)
        lum = arr[:, :, :3].mean(axis=2) / 255.0
        # 只有真正的墨色留下；灰度排线／纸底残影／投影按亮度快速衰减
        # （指数小了会留下一层灰雾，蚀刻版画拼成插画带就成了"一团墨"）
        f = np.clip((0.88 - lum) / 0.42, 0.0, 1.0) ** 2.2
        arr[:, :, 3] = arr[:, :, 3] * f
        rgb = [int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
        arr[:, :, 0], arr[:, :, 1], arr[:, :, 2] = rgb[0], rgb[1], rgb[2]
        Image.fromarray(arr.clip(0, 255).astype(np.uint8)).save(dst)
        return os.path.relpath(dst, ROOT).replace("\\", "/")
    except Exception:
        return file


def pick_meta(cat: str, n: int = 3, seed: int = 0, tone: str = "",
              styles=None, color: str = "", only=None) -> list:
    """同 `pick`，但返回条目本身（带 base/style/tone），供构图层用。

    海报里"一块图版混两种画法"是致命的：蚀刻是密排线、线框是疏线，
    摆在一起就像两个来源的素材硬拼。要按 style 选件就得知道 style。
    """
    pool = elements(cat, tone=tone)
    # 指定了题材就**只在该题材里挑**：以前不够数就拿别的题材补，
    # 结果"出行"里混进莲花和沙发，插画带跟文章对不上。
    if not cat and len(pool) < n:
        pool += [e for e in elements("", tone=tone) if e not in pool]
    if only:
        sub = [e for e in pool if e["base"] in set(only)]
        pool = sub or pool
    rnd = random.Random(seed)
    rnd.shuffle(pool)
    if styles:
        # 按领域给的**先后**排：排在前的画法先用（科学类先蚀刻/线框，不用粉彩）
        rank = {s: i for i, s in enumerate(styles)}
        pool.sort(key=lambda it: rank.get(it.get("style"), 99))
    seen, out = set(), []
    for it in pool:
        if it["base"] in seen:
            continue
        seen.add(it["base"])
        m = dict(it)
        m["file"] = tinted(it["file"], color) if it.get("tone") == "mono" else it["file"]
        out.append(m)
        if len(out) >= n:
            break
    return out


def pick(cat: str, n: int = 3, seed: int = 0, tone: str = "",
         styles=None, color: str = "", only=None) -> list:
    """同一题材里挑 n 个**不同主体**的元素（同名变体只取一个），同 seed 稳定。

    styles 给了就先在偏好画法里挑，不够再退到全题材 —— 这样科学类拿到的
    是蚀刻/线框，而不是粉彩水果。color 给了就把单色稿染成该墨色。
    """
    return [m["file"] for m in pick_meta(cat, n, seed=seed, tone=tone,
                                         styles=styles, color=color, only=only)]


def textures(family: str = "", hue: str = "") -> list:
    _, tx = _load()
    out = []
    for it in tx.get("items", []):
        if family and it.get("family") != family:
            continue
        if hue and hue not in it["id"]:
            continue
        out.append(it)
    return out


def bg(cat: str = "", *, family: str = "ink", where: str = "", dark: bool = False,
       seed: int = 0, hue: str = "") -> str:
    """题材 → 底纹文件（项目相对路径）。挑不到就返回空串，*调用方必须自己兜底*。"""
    hue = hue or CAT_HUE.get(cat, "橙")
    cands = [t for t in textures(family) if hue in t["id"]]
    if where:
        cands = [t for t in cands if where in t["id"]] or cands
    if dark:
        cands = [t for t in cands if "dark" in t["id"]] or cands
    else:
        cands = [t for t in cands if "dark" not in t["id"]]
    if not cands:
        cands = textures(family)
    if not cands:
        return ""
    cands.sort(key=lambda t: hashlib.md5((t["id"] + str(seed)).encode()).hexdigest())
    return cands[0]["file"]


def paper(dark: bool = False, seed: int = 0, name: str = "") -> str:
    """中性纸底（正文/卡片用，不带颜色倾向）。name 给定时用它（profile 指定的纸）。"""
    _, tx = _load()
    items = tx.get("items", [])
    if name:
        for t in items:
            if t["id"] == name:
                return t["file"]
    kinds = ("paper-ink",) if dark else ("paper-xuan", "paper-oat", "paper-recycle")
    cands = [t for t in items if any(t["id"].startswith(k) for k in kinds)]
    if not cands:
        return ""
    cands.sort(key=lambda t: hashlib.md5((t["id"] + str(seed)).encode()).hexdigest())
    return cands[0]["file"]


def url(path: str, prefix: str = "../") -> str:
    """项目相对路径 → 相对当前 HTML 的路径（模板默认放在 data/illust/templates/）。"""
    return prefix + path.replace("data/illust/", "")


def img_tag(path: str, *, prefix: str = "../", w: str = "100%", style: str = "",
            alt: str = "") -> str:
    if not path:
        return ""
    p = url(path, prefix) if not path.startswith(("http", "//", "/")) else path
    return (f'<img src="{p}" alt="{alt}" '
            f'style="display:block;width:{w};{style}">')


def bg_css(path: str, prefix: str = "../", *, size: str = "cover",
           pos: str = "center") -> str:
    if not path:
        return ""
    p = url(path, prefix) if not path.startswith(("http", "//", "/")) else path
    return (f"background-image:url('{p}');background-size:{size};"
            f"background-position:{pos};background-repeat:no-repeat;")


def manifest() -> dict:
    idx, tx = _load()
    return {"elements": idx.get("count", 0), "cats": len(idx.get("cats", {})),
            "textures": tx.get("count", 0)}
