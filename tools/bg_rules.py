# -*- coding: utf-8 -*-
"""底色规则（第 95 批）
================================

用户的原话：
  「这个排版其实还涉及到一些底色的选择。一般而言有一些比较正式的、
    一些新闻通告的，就直接选白底就行，不用加任何花纹，底色全选白，
    然后直接往上打字。然后像一般有一些个别的场合有可能会用到红色、棕色、
    黄色，或者有些时候有一些比较清新的、做季节类的，会用到绿色。
    所以不同场合用到的底色也不太一样，它应该也涉及到一些规则的运用。
    而且你这个底色不能就是单纯的那种平铺，你得有点晕染那种变化。
    你单纯把底下给晕了不太一样，你可以选择多种颜色一起晕染，
    然后晕染出那种混合在一起那种底色。」

所以这个模块不是"再加一个颜色常量"，是三件事：

  1. **场合 → 底色**：正式/通告一律纯白（一个像素的花纹都不加）；
     暖场（纪念、旧事、秋）用红棕黄；清新（春、自然、健康）用绿；
     理性（数理、科技、冬）用靛青。AI 只点名 kind，色值由这里定。
  2. **多色晕染**，不是平铺、也不是"把底压暗一层"。三四种颜色各占一块、
     边缘互相洇开，最后混成一片 —— 单色加浓永远出不来这种层次。
  3. **能查**：`check()` 量纯度、色相数、明度起伏、硬边、条带、可读性。
     "看着还行"不是判据，数字才是。

配色不是拍脑袋：暖场取的是赭石—藤黄—熟褐（国画颜料里最稳的一组），
清新取汁绿—芽绿—藤黄，理性取花青—石青—雾蓝。都是**低饱和、高明度**，
因为底上要压黑字：底色的任务是"托住字"，不是"自己当主角"。
"""
from __future__ import annotations

import math
import random
import re

# ────────────────────────────────────────────────
# 一、场合 → 底色
# ────────────────────────────────────────────────
# base   ：铺底的那一层（最浅）
# colors ：参与晕染的颜色（顺序 = 从主到辅）
# layout ：默认的晕染位置（top/corner/bottom/band/edges），决定"从哪儿洇进来"
# ink    ：这个底上正文该用的墨色（浅底一律深墨；深底才反白）
KINDS = {
    "white": {
        "family": "multi",
        "label": "纯白·正式", "base": "#FFFFFF", "colors": [], "layout": "none",
        "ink": "#1A1A1A", "texture": False,
        "use": "新闻、通告、公告、声明、财报、招聘、讣告、公示 —— 一个字：干净",
    },
    "warm": {
        "family": "mono",
        "label": "暖·红棕黄", "base": "#FDFBF8",
        "colors": ["#B5432A", "#D9A02B", "#7A6A3A"],
        "layout": "top", "ink": "#1A1A1A", "texture": False,
        "use": "纪念、旧事、历史、人文、年节、秋 —— 有温度但不喧哗",
    },
    "fresh": {
        "family": "mono",
        "label": "清新·绿", "base": "#FAFCF8",
        "colors": ["#4A8E52", "#A8B444", "#7CA9A6"],
        "layout": "corner", "ink": "#1A1A1A", "texture": False,
        "use": "春、自然、山野、健康、生活 —— 透气，像刚下过雨",
    },
    "cool": {
        "family": "multi",
        "label": "理性·靛青", "base": "#F8FAFC",
        "colors": ["#2C6480", "#3E8F84", "#6E7B9E"],
        "layout": "top", "ink": "#1A1A1A", "texture": False,
        # 靛青本身更深，同一浓度比暖色暗一档 → 底水单独压一档，不然 B7 卡边。
        "recipe": {"ground": {"n": 4, "rx": (0.50, 0.72), "ry": (0.34, 0.48),
                              "a": (0.072, 0.108)}},
        "use": "数理、科学、工程、冬天、夜 —— 冷静，不冷清",
    },
    "blush": {
        "family": "multi",
        "label": "柔·粉调", "base": "#FEFBFA",
        "colors": ["#C46A83", "#E0A886", "#B9A25E"],
        "layout": "corner", "ink": "#1A1A1A", "texture": False,
        "use": "春季、花、情感、亲子、女性向 —— 软，但不甜腻",
    },
}

# ────────────────────────────────────────────────
# 一·五、风格 → 底色（第 96 批）
# ────────────────────────────────────────────────
# 用户的原话：
#   「不同的方式有不同的风格、不同样式。比如说黎曼猜想之类偏科技风、偏教学风的，
#    它那个风格和这种水墨风、偏可爱风或者偏日常的不太一样。就是说底色也要有
#    自己相应的风格，它不太可能是一样的，所以这个也要有一定的规则。」
#
# 「场合」和「风格」不是一回事，这是这一批的全部难点：
#
#   场合（KINDS） 回答「这是什么内容」——新闻、纪念、春天、数理。
#                 它决定**用不用颜色**：正式 = 白，其余 = 有色。
#   风格（STYLES）回答「这是谁做的」——实验室出的图、老师写的讲义、
#                 画家画的水墨、手账博主的贴纸、个人号的随手记。
#                 它决定**颜色怎么铺**：团多大、几个、边收不收、水痕看不看得见。
#
# 所以同是"数理内容"，科技风和教学风该是两种底：科技风是冷调小团多点、
# 边缘收得干净（像示波器底噪），教学风是米白纸上一条被晕开的荧光笔痕。
# 只换色号不换手法，读者分不出来 —— 那就是"同一张底换了个色"。
#
# recipe 就是"手法"：n 团数 / rx,ry 半径 / a 透明度 / rim 水痕概率 /
# rim_k 水痕放大倍数 / rim_a 水痕浓度 / grain 纸纹强度 / grain_f 纸纹颗粒。
# 场合没有 recipe，走 _DEFAULT_RECIPE（= 95 批那套参数，一个数都没动）。
# ground = 底水：几团极大极淡的色，负责"整页有没有色"；
# n/rx/ry/a = 色点：小而略浓，负责"看出几个颜色"。
# 只用其中一种必然二选一：色团大到能铺满，颜色就糊成一个；
# 小到能分开，页面上就漏白。湿画法本来就是两遍 —— 先铺水，再点色。
_DEFAULT_RECIPE = {"n": 5, "rx": (0.22, 0.36), "ry": (0.18, 0.30),
                   "a": (0.165, 0.265), "rim": 0.70,
                   "rim_k": (1.10, 1.35), "rim_a": (0.22, 0.38),
                   "grain": 3.2, "grain_f": 90,
                   "ground": {"n": 4, "rx": (0.50, 0.72), "ry": (0.34, 0.48),
                              "a": (0.102, 0.150)}}

STYLES = {
    "tech": {
        "label": "科技·精密", "family": "multi", "base": "#F7FAFD",
        "colors": ["#1F5C8C", "#2C8F96", "#5B76AE"],
        "layout": "grid", "ink": "#14171C",
        # 小、多、匀、边收得紧：精度感来自"排布有规律 + 不洇开"。
        # 水痕几乎不出现 —— 那是手工纸的痕迹，不是仪器的。
        "recipe": {"n": 9, "rx": (0.17, 0.28), "ry": (0.15, 0.24),
                   "a": (0.135, 0.205), "rim": 0.35,
                   "rim_k": (1.06, 1.18), "rim_a": (0.12, 0.20),
                   "grain": 0.7, "grain_f": 64,
                   "ground": {"n": 4, "rx": (0.50, 0.70), "ry": (0.34, 0.46),
                              "a": (0.152, 0.212)}},
        "use": "数理、算法、工程、产品、方法论、硬件评测 —— 精确，不抒情",
        "see": "冷调、多点小团按网格散开、边缘干净；像屏幕底噪，不像水彩",
    },
    "edu": {
        "label": "教学·讲义", "family": "mono", "base": "#FDFCF7",
        "colors": ["#D2B23C", "#8FA85A", "#CF7F63"],
        "layout": "lines", "ink": "#1A1A1A",
        # 扁椭圆（ry 远小于 rx）+ 横向条带 = 荧光笔划过又被水晕开的那一条。
        # 团必须扁，否则一圆起来就变成"水彩"了。
        "recipe": {"n": 5, "rx": (0.24, 0.34), "ry": (0.055, 0.088),
                   "a": (0.170, 0.250), "rim": 0.55,
                   "rim_k": (1.08, 1.24), "rim_a": (0.16, 0.26),
                   "grain": 2.6, "grain_f": 96,
                   "ground": {"n": 4, "rx": (0.45, 0.64), "ry": (0.32, 0.44),
                              "a": (0.156, 0.230)}},
        "use": "教程、讲解、科普、读书笔记、方法论拆解 —— 像一份讲义",
        "see": "米白纸、横向扁色带、三色轮换；像划过的重点，不像装饰",
    },
    "ink": {
        "label": "水墨·宣纸", "family": "multi", "base": "#FAF8F3",
        "colors": ["#3A4750", "#2F6072", "#8B5E3C"],
        "layout": "frame", "ink": "#1A1A1A",
        # 大团、少、推到边上去（中间留白才是水墨），水痕必须强 ——
        # 「墨分五色」靠的就是水痕那圈沉积，没有它只是几块灰。
        "recipe": {"n": 5, "rx": (0.125, 0.195), "ry": (0.105, 0.165),
                   "a": (0.135, 0.225), "rim": 0.95,
                   "rim_k": (1.14, 1.42), "rim_a": (0.20, 0.32),
                   "grain": 4.4, "grain_f": 118,
                   "ground": {"n": 3, "rx": (0.44, 0.62), "ry": (0.30, 0.42),
                              "a": (0.168, 0.252)}},
        "use": "国风、历史、山水、茶、书画、节气、文人题材 —— 留白是正文",
        "see": "宣纸米色、墨在四边化开、中间留白；水痕清晰可见",
    },
    "cute": {
        "label": "可爱·粉彩", "family": "multi", "base": "#FFFCFB",
        "colors": ["#E189A4", "#86C7B4", "#E8C24E", "#B3A4D2"],
        "layout": "scatter", "ink": "#1A1A1A",
        # 多色、多团、小、散满整页；四色是刻意的 —— 糖果盒就是杂色的。
        "recipe": {"n": 12, "rx": (0.11, 0.18), "ry": (0.10, 0.16),
                   "a": (0.150, 0.225), "rim": 0.85,
                   "rim_k": (1.12, 1.30), "rim_a": (0.24, 0.40),
                   "grain": 0.0, "grain_f": 80,
                   "ground": {"n": 5, "rx": (0.44, 0.60), "ry": (0.30, 0.42),
                              "a": (0.174, 0.252)}},
        "use": "母婴、萌宠、手账、美食、少女向、轻松科普 —— 甜，但底色不能甜到发腻",
        "see": "粉/薄荷/鹅黄/藕荷四色小圆点撒满全页；干净，没有纸纹",
    },
    "daily": {
        "label": "日常·随手记", "family": "mono", "base": "#FCFBF6",
        "colors": ["#C7B08D", "#A9B49C", "#A3B0B4"],
        "layout": "bottom", "ink": "#1A1A1A",
        # 大、淡、沉在底部：读的时候几乎不觉得有底色，但截长图时下缘不是死白。
        # 团数刻意只有 6 —— 这一类的正确形态是"大片白 + 一点米"，不是铺满。
        # 加了上下平铺反而变成另一种东西（浅暖版的 cool）。
        "recipe": {"n": 6, "rx": (0.24, 0.36), "ry": (0.20, 0.32),
                   "a": (0.130, 0.200), "rim": 0.50,
                   "rim_k": (1.10, 1.28), "rim_a": (0.18, 0.30),
                   "grain": 2.2, "grain_f": 88,
                   "ground": {"n": 3, "rx": (0.52, 0.72), "ry": (0.38, 0.52),
                              "a": (0.186, 0.274)}},
        "use": "随笔、日记、个人号、生活记录、感想 —— 有纸感，没有设计感",
        "see": "米灰调、大团沉在下半部、几乎察觉不到；像一本旧本子的内页",
    },
}

# 场合 + 风格合起来才是"底色配方库"。
PALETTE = {}
PALETTE.update(KINDS)
PALETTE.update(STYLES)

# 风格 → 场合兜底：没给风格时，这几类内容默认该得到哪种风格。
# 只在"没点名"时用，不覆盖 AI 的选择。
STYLE_HINT = {
    "science": "tech", "business": "tech", "winter": "tech",
    "culture": "ink", "autumn": "ink", "spring": "cute",
    "summer": "edu", "life": "daily",
}

# 正式场合：只允许纯白。这不是"建议"，是硬约束 —— 新闻配一张晕染底
# 会把"这是条消息"的可信度直接削掉一半。
FORMAL = ("新闻", "通告", "公告", "通知", "声明", "公示", "财报", "年报",
          "决算", "招聘", "招标", "通报", "讣告", "启事", "说明", "简讯",
          "快讯", "白皮书", "制度", "办法", "条例", "公示")

# 领域 → 底色倾向（软）。只在中性领域之外给建议：生活/商务默认还是白。
DOMAIN_HINT = {
    "science": "cool", "winter": "cool", "culture": "warm", "autumn": "warm",
    "spring": "blush", "summer": "fresh", "life": "", "business": "",
}

# 关键词 → 底色。顺序有意义：正式词优先（"秋季招聘"是招聘，不是秋天）。
_WORDS = [
    ("white", FORMAL),
    ("warm", ("秋", "冬藏", "纪念", "往事", "故乡", "旧事", "历史", "年味",
              "团圆", "除夕", "中秋", "重阳", "缅怀", "父亲", "母亲", "老屋")),
    ("fresh", ("春", "夏", "山", "林", "草", "田野", "自然", "健康", "徒步",
               "清晨", "雨", "茶", "菜", "花园")),
    ("cool", ("数", "理", "猜想", "定理", "方程", "算法", "科学", "宇宙",
              "物理", "化学", "工程", "冬", "雪", "夜", "湖", "海", "桥")),
    ("blush", ("花", "爱", "温柔", "少女", "母亲", "春分", "樱花", "婚礼")),
]


def pick_kind(title: str = "", domain: str = "", explicit: str = "") -> str:
    """决定用哪种底色。explicit（AI 点名的 kind）优先，其次标题词，最后领域。"""
    e = (explicit or "").strip().lower()
    if e in KINDS:
        return e
    t = title or ""
    for kind, words in _WORDS:
        if any(w in t for w in words):
            # 正式词命中就锁白，任何暖/绿都不许覆盖它
            return kind
    d = DOMAIN_HINT.get((domain or "").strip().lower(), "")
    return d or "white"


# ────────────────────────────────────────────────
# 二、晕染：一块一块的色，从边上洇进来
# ────────────────────────────────────────────────
# 位置比例是"构图"，不是随机数：同一个 kind 每次都得是同一种洇法，
# 只是抖动一点 —— 否则每篇的底色都像换了个设计师。

def _layout_boxes(layout: str, rnd: random.Random, n: int = 5) -> list:
    """返回 [(cx, cy)]，单位是画布比例（可以超出 0–1，让色从画面外进来）。

    n 只对 grid / scatter 生效（这两种是"按数量排布"），
    其余构图是"按位置构图"，数量固定 5，多了就挨着已有的点抖一下。
    """
    j = lambda a=0.06: rnd.uniform(-a, a)
    if layout == "grid":
        # 网格 = 精度感。抖动压到 ±0.02：排列要看得出来是"排"过的。
        # 行数由 n 决定，**按页长排**：一篇 3000px 的文章只排 3 行，
        # 行距就有 800px，中间全是死白 —— 那不是"精密"，那是"漏了"。
        cols = 3
        rows = max(2, int(round(n / float(cols))))
        pts = []
        for r in range(rows):
            for c in range(cols):
                pts.append((round((c + 0.5) / cols, 3) + rnd.uniform(-0.02, 0.02),
                            round((r + 0.5) / rows * 1.20 - 0.10, 3)
                            + rnd.uniform(-0.02, 0.02)))
        rnd.shuffle(pts)
        return [(cx, cy) for cx, cy in pts[:n]]
    if layout == "scatter":
        # 分层随机：九宫格每格丢一个，格内乱走。纯随机会挤成一坨、
        # 留出半边空白 —— 那是"漏了"，不是"散"。
        k = 4 if n > 9 else 3
        cells = [(r, c) for r in range(k) for c in range(k)]
        rnd.shuffle(cells)
        pts = []
        for r, c in cells[:n]:
            pts.append(((c + rnd.uniform(0.12, 0.88)) / k,
                        (r + rnd.uniform(0.12, 0.88)) / k))
        return pts
    if layout == "top":
        # 从顶上一路散到 0.78：一篇三五千像素的文章，如果颜色全挤在第一屏，
        # 往下读就是一张白纸 —— 那不叫"整篇底色"，叫"顶部横幅"。
        base = [(0.18 + j(), 0.02 + j(0.04)), (0.52 + j(), -0.05 + j(0.03)),
                (0.86 + j(), 0.09 + j(0.04)), (0.30 + j(), 0.40 + j(0.05)),
                (0.78 + j(), 0.74 + j(0.05))]
    elif layout == "corner":
        base = [(0.02 + j(0.04), 0.02 + j(0.04)), (0.26 + j(), 0.14 + j()),
                (0.08 + j(0.04), 0.34 + j()), (0.96 + j(0.04), 0.92 + j(0.04)),
                (0.72 + j(), 0.80 + j())]
    elif layout == "bottom":
        base = [(0.12 + j(), 0.98 + j(0.03)), (0.45 + j(), 1.04 + j(0.03)),
                (0.82 + j(), 1.00 + j(0.03)), (0.30 + j(), 0.78 + j()),
                (0.70 + j(), 0.82 + j())]
    elif layout == "band":
        base = [(0.10 + j(), 0.42 + j(0.04)), (0.50 + j(), 0.50 + j(0.04)),
                (0.90 + j(), 0.46 + j(0.04)), (0.28 + j(), 0.62 + j()),
                (0.72 + j(), 0.34 + j())]
    elif layout == "edges":
        base = [(0.00 + j(0.03), 0.10 + j()), (1.00 + j(0.03), 0.30 + j()),
                (0.20 + j(), 1.00 + j(0.03)), (0.86 + j(), 0.96 + j(0.03)),
                (0.50 + j(), 0.06 + j(0.03))]
    elif layout == "lines":
        # 一行一笔。叠在一起就是棕色污渍 —— 黄+绿+珊瑚相加必然是脏。
        # 行距 0.18 大于扁椭圆的短轴，三笔才分得开。
        base = [(0.34 + j(0.05), 0.24 + j(0.02)), (0.58 + j(0.05), 0.42 + j(0.02)),
                (0.32 + j(0.05), 0.60 + j(0.02)), (0.60 + j(0.05), 0.78 + j(0.02)),
                (0.44 + j(0.05), 0.90 + j(0.02))]
    elif layout == "frame":
        # 四边内收 3%：色**在**边上化开，但中心仍落在画面里。
        # 一律用 edges（中心 = 0 或 1）会让大半团跑到画外，只剩一个颜色
        # 进得来 —— 量出来是单色，看着像"漏了"。留白靠半径，不靠出界。
        base = [(0.03 + j(0.03), 0.06 + j(0.03)), (0.97 + j(0.03), 0.20 + j()),
                (0.06 + j(0.03), 0.94 + j(0.03)), (0.94 + j(0.03), 0.84 + j()),
                (0.52 + j(), 0.04 + j(0.03))]
    else:
        return []
    if n <= len(base):
        return base[:n]
    # 要的团比构图点多：不是"在旁边挤一个"，而是**整排往下挪半页**再画一遍。
    # 挤在旁边的结果是一坨浓、一坨白；隔半页重来一遍，长图才有连续的底。
    out = list(base)
    while len(out) < n:
        i = len(out)
        cx, cy = base[i % len(base)]
        band = i // len(base)
        out.append((cx + rnd.uniform(-0.06, 0.06),
                    (cy + band * 0.52) % 1.0 + rnd.uniform(-0.03, 0.03)))
    return out


def blobs(spec: dict) -> list:
    """配方 → 具体的色团列表（CSS 与预览图共用这一份，才不会两边不一致）。

    一块"水"不止一团色：中间是化开的芯，边上还有一圈沉积的水痕。
    只有芯，颜色是模糊的圆斑；加上水痕，才像颜料在纸上停下来的那条边。
    水痕的**强弱**是风格的一部分：水墨必须有，科技风几乎不该有。
    """
    layout = spec.get("layout") or "none"
    if layout == "none" or not spec.get("colors"):
        return []
    rc = spec.get("recipe") or _DEFAULT_RECIPE
    rnd = random.Random(int(spec.get("seed") or 0) * 31 + sum(map(ord, spec["kind"])))
    cols = spec["colors"]
    # 团数必须**向上取整到颜色数的倍数**：5 团配 3 色，第三个颜色只分到
    # 一团，稍一重叠就被吃掉 —— 120 个 seed 里有 21 次塌成单色。
    n0 = int(rc.get("n", 5))
    n = max(len(cols), int(round(n0 / float(len(cols)) + 0.49)) * len(cols))
    boxes = _layout_boxes(layout, rnd, n)
    rx0, rx1 = rc.get("rx", (0.30, 0.55))
    ry0, ry1 = rc.get("ry", (0.24, 0.46))
    a0, a1 = rc.get("a", (0.165, 0.265))
    rim_p = float(rc.get("rim", 0.70))
    k0, k1 = rc.get("rim_k", (1.10, 1.35))
    ra0, ra1 = rc.get("rim_a", (0.22, 0.38))
    # 颜色要轮着用，而且**每个颜色都得有分量**：否则换个 seed 就变成
    # 一片绿里带一点黄，读者看到的还是"一个颜色"。轮完一遍再从头来。
    out = []
    # 一、铺底水：纵向等分，每团换一个颜色。它只负责"这页不是白纸"，
    #    所以极淡（0.04–0.07），也不参与下面的色量配平。
    gr = rc.get("ground") or {}
    gn = int(gr.get("n", 0))
    if gn and layout != "none":
        gx = (0.30, 0.70, 0.24, 0.76, 0.50)
        for i in range(gn):
            gcy = (i + 0.5) / gn * 1.10 - 0.05
            gcx = gx[i % len(gx)] + rnd.uniform(-0.07, 0.07)
            out.append({"cx": round(gcx, 3), "cy": round(gcy, 3),
                        "rx": round(rnd.uniform(*gr["rx"]), 3),
                        "ry": round(rnd.uniform(*gr["ry"]), 3),
                        "color": cols[i % len(cols)],
                        "alpha": round(rnd.uniform(*gr["a"]), 3),
                        "rim": False, "ground": True})
    # 二、点色
    for i, (cx, cy) in enumerate(boxes):
        c = cols[i % len(cols)]
        # 半径彼此错开，并且常常大到"中心在画面外"—— 只让一段弧进来，
        # 读者就不会看到"一个圆"，看到的是"一片洇进来的色"。
        # 半径不能大过间距：团与团全压在一起，最后画的那个颜色会吃掉整片，
        # 量出来就是"只有一个色相"。留出各自的芯，混色才看得见。
        rx = rnd.uniform(rx0, rx1)
        ry = rnd.uniform(ry0, ry1)
        a = rnd.uniform(a0, a1) * (1.12 if i == 0 else 1.0)
        out.append({"cx": round(cx, 3), "cy": round(cy, 3),
                    "rx": round(rx, 3), "ry": round(ry, 3),
                    "color": c, "alpha": round(a, 3), "rim": False})
        # 水痕：比芯略大一圈、很淡，只在边界附近有浓度
        if rnd.random() < rim_p:
            out.append({"cx": round(cx + rnd.uniform(-0.05, 0.05), 3),
                        "cy": round(cy + rnd.uniform(-0.05, 0.05), 3),
                        "rx": round(rx * rnd.uniform(k0, k1), 3),
                        "ry": round(ry * rnd.uniform(k0, k1), 3),
                        "color": c, "alpha": round(a * rnd.uniform(ra0, ra1), 3),
                        "rim": True})
    # 按"色量"（透明度 × 面积）配平：三色混调里最怕一色吃掉八成
    spot = [b for b in out if not b.get("ground")]
    mass = {}
    for b in spot:
        mass[b["color"]] = mass.get(b["color"], 0.0) + b["alpha"] * b["rx"] * b["ry"]
    if len(mass) >= 2:
        tgt = sum(mass.values()) / float(len(mass))
        for b in spot:
            k = (tgt / max(1e-6, mass[b["color"]])) ** 0.45
            b["alpha"] = round(min(0.32, max(0.05, b["alpha"] * k)), 3)
    return out


def spec(kind: str = "", *, title: str = "", domain: str = "",
         explicit: str = "", seed: int = 0, layout: str = "",
         style: str = "") -> dict:
    """一次定稿：配方 + 色 + 色团。给 CSS、预览、检查共用。

    优先级，从高到低：
      风格 style（AI 点名的画风）> 场合 explicit（AI 点名的 kind）
      > 标题词 > 领域倾向 > 纯白

    风格比场合高，因为风格是"版面怎么说话"，场合只是"内容属于什么类"。
    一篇讲谷雨的文章，`ink` 风格比 `fresh` 场合更接近读者对成品的样子；
    但正式锁稿是硬约束，任何风格都压不住 —— 见 check() 的 B1。
    """
    st = (style or "").strip().lower()
    # 正式锁稿压得住风格：通告/财报配一张水墨底，就是把"公告"写成了"散文"。
    # 这条必须是代码判，不能指望模型自己记得不填 style。
    formal = any(w in (title or "") for w in FORMAL)
    if st in STYLES and not formal:
        p = st
        sp_style = st
    else:
        p = pick_kind(title, domain, explicit or kind)
        sp_style = ""
    base = dict(PALETTE[p])
    sp = {"kind": p, "style": sp_style, "label": base["label"], "base": base["base"],
          "colors": list(base["colors"]), "ink": base["ink"],
          "layout": layout or base["layout"], "seed": int(seed or 0),
          "use": base["use"], "see": base.get("see", ""),
          "recipe": {**_DEFAULT_RECIPE, **(base.get("recipe") or {})},
          "_domain": domain or "",
          "_formal": any(w in (title or "") for w in FORMAL)}
    sp["blobs"] = blobs(sp)
    return sp


def pick_style(title: str = "", domain: str = "", explicit: str = "") -> str:
    """只推风格，不配色。给"用户没点名、但想知道该是什么画风"的场景用。"""
    e = (explicit or "").strip().lower()
    if e in STYLES:
        return e
    if any(w in (title or "") for w in FORMAL):
        return ""          # 正式稿不该有画风
    t = title or ""
    for st, words in _STYLE_WORDS:
        if any(w in t for w in words):
            return st
    return STYLE_HINT.get((domain or "").strip().lower(), "")


# 标题词 → 风格。顺序有意义：教学词在科技词前面 ——
# 「黎曼猜想的通俗讲法」要的是讲义，不是论文插图。
_STYLE_WORDS = [
    ("edu", ("教程", "入门", "讲清", "通俗", "怎么", "如何", "指南", "笔记",
             "十讲", "一课", "拆解", "理解", "看懂", "原理", "为什么")),
    ("tech", ("算法", "模型", "架构", "系统", "工程", "评测", "产品", "接口",
              "版本", "性能", "数据", "AI", "算力", "芯片")),
    ("ink", ("山水", "节气", "茶", "书画", "诗词", "古", "禅", "庭院", "墨",
             "谷雨", "清明", "中秋", "重阳")),
    ("cute", ("萌", "宠", "猫", "手账", "甜品", "少女", "亲子", "宝宝", "治愈")),
    ("daily", ("随笔", "日记", "碎念", "记录", "感想", "周记", "我的一天")),
]


def _rgb(h: str):
    h = (h or "#000000").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def css(spec: dict, fade_top: int = 0) -> str:
    """整篇外层 section 的 style。纯白只给 background，多一个字符都不给。

    fade_top：封面图是**不透明**的，它盖住了页面最上面的 768px。页面渐变在
    那里照样在算，一过封面底边就露出"比封面深一档"的颜色 —— 一条横向接缝。
    给一个从底色渐变到透明的顶层，把晕染推迟到封面下方 200px 才开始，
    接缝就看不出来了。没有封面时传 0（第一屏就该有色）。
    """
    if spec["kind"] == "white" or not spec.get("blobs"):
        return "background:#FFFFFF;padding:0;"
    layers = []
    if fade_top:
        r, g, b = _rgb(spec["base"])
        layers.append(
            "linear-gradient(to bottom, rgba(%d,%d,%d,1) 0px, "
            "rgba(%d,%d,%d,1) %dpx, rgba(%d,%d,%d,0) %dpx)"
            % (r, g, b, r, g, b, int(fade_top), r, g, b, int(fade_top) + 280))
    for b in spec["blobs"]:
        r, g, bl = _rgb(b["color"])
        a = b["alpha"]
        # 半径用 px（按 640 版心折算）：公众号一篇 5000px 高，用百分比画圆
        # 会被纵向拉成 2000px 的"雾带"，第一屏之外全是一个颜色。
        # 位置仍用百分比（上/下/角要跟着整页走）。
        head = ("radial-gradient(ellipse %dpx %dpx at %d%% %d%%, "
                % (round(b["rx"] * 640 * 2), round(b["ry"] * 640 * 2),
                   round(b["cx"] * 100), round(b["cy"] * 100)))
        if b.get("rim"):
            layers.append(head + "rgba(%d,%d,%d,0) 34%%, rgba(%d,%d,%d,%.3f) 62%%, "
                          "rgba(%d,%d,%d,0) 92%%)"
                          % (r, g, bl, r, g, bl, a, r, g, bl))
        else:
            layers.append(head + "rgba(%d,%d,%d,%.3f) 0%%, rgba(%d,%d,%d,0) 74%%)"
                          % (r, g, bl, a, r, g, bl))
    return ("background:%s;background-image:%s;background-repeat:no-repeat;"
            "padding:0;" % (spec["base"], ",".join(layers)))


# ────────────────────────────────────────────────
# 三、预览渲染（跟 CSS 同一份色团，用来量、用来给人看）
# ────────────────────────────────────────────────

def paint(spec: dict, w: int = 640, h: int = 900):
    """按色团画一张近似 CSS 结果的底图（线性衰减，跟 radial-gradient 一致）。

    半径必须和 css() 同口径：css 里写的是 `rx * 640 * 2` 个 px（半轴），
    预览图按 w 等比缩，所以这里也是 `rx * w * 2`。
    早先这里少了那个 2，预览画的团只有实机的一半大 —— 于是"预览看着留白"
    "实测很干净"，而截图上早糊成一片。量具和实物差一倍，量什么都没意义。
    """
    import numpy as np
    from PIL import Image
    arr = np.ones((h, w, 3), np.float32) * np.array(_rgb(spec["base"]), np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for b in spec.get("blobs") or []:
        cx, cy = b["cx"] * w, b["cy"] * h
        # 两个半轴都按**幅宽**折算：css() 里写的是 rx/ry 各乘 640*2，
        # 竖径也按页宽算（否则圆会被页高拉成雾带）。这里必须同口径，
        # 用 h 算竖径会让示意图上的团比实机高两三倍 —— 图上很足、截图很白。
        rx, ry = max(1.0, b["rx"] * w * 2), max(1.0, b["ry"] * w * 2)
        d = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
        if b.get("rim"):
            # 环形水痕：38% 起、62% 最浓、88% 消失
            a = np.exp(-((d - 0.62) / 0.19) ** 2) * b["alpha"]
        else:
            # CSS: rgba(...,a) 0% → rgba(...,0) 74%，即半径的 0.74 处归零
            a = np.clip(1.0 - d / 0.74, 0.0, 1.0) * b["alpha"]
        col = np.array(_rgb(b["color"]), np.float32)
        arr = arr * (1 - a[..., None]) + col * a[..., None]
    # 纸的细纹：低频、极轻。**不能用逐像素随机**——那是噪点，
    # 放大后是脏，量出来还会被当成"硬边 / 条带"。
    # 强度是风格的一部分：宣纸有颗粒，屏幕上没有（cute.tech 都是 0）。
    rc = spec.get("recipe") or _DEFAULT_RECIPE
    g = float(rc.get("grain", 3.2))
    if spec["kind"] != "white" and spec.get("blobs") and g > 0:
        gf = max(8, int(rc.get("grain_f", 90)))
        rnd = np.random.RandomState(int(spec.get("seed") or 0) + 5)
        small = rnd.rand(h // gf + 2, w // gf + 2).astype(np.float32) - 0.5
        mott = np.array(Image.fromarray(((small + 0.5) * 255).astype(np.uint8))
                        .resize((w, h), Image.BICUBIC), np.float32) / 255.0 - 0.5
        arr += (mott * g)[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


# ────────────────────────────────────────────────
# 四、规则
# ────────────────────────────────────────────────
# 风格的手法签名：每种风格"必须像它自己"。
# 这不是审美判断，是**回归护栏**：将来谁把 ink 的 layout 改回 band，
# 扁平度立刻掉出去，判红 —— 而不是等发出去被人说"这不是水墨"。
#   flat ：平均 ry/rx。教学风必须扁（横条），其余接近圆
#   rim  ：水痕团占比。水墨/可爱要高（手工感），科技要低（仪器感）
#   n    ：总团数。可爱风要多而小，其余少
#   grav ：色量的纵向重心。日常风沉在下面
STYLE_SIG = {
    # 区间全部由 12 个 seed 实测定上下界，再留一格余量 —— 不是拍出来的。
    # n 只数色点（底水不算）。区间宽是因为水痕出现次数本身带随机。
    #       扁平度            水痕占比         团数         纵向重心
    "tech":  {"flat": (0.72, 1.05), "rim": (0.00, 0.50), "n": (7, 18),  "grav": (0.38, 0.62)},
    "edu":   {"flat": (0.14, 0.40), "rim": (0.00, 0.60), "n": (4, 14),  "grav": (0.48, 0.68)},
    "ink":   {"flat": (0.75, 1.12), "rim": (0.36, 0.58), "n": (7, 14),  "grav": (0.32, 0.60)},
    "cute":  {"flat": (0.76, 1.08), "rim": (0.32, 0.56), "n": (16, 28), "grav": (0.38, 0.68)},
    "daily": {"flat": (0.68, 1.08), "rim": (0.08, 0.48), "n": (5, 14),  "grav": (0.72, 1.00)},
}


def signature(spec: dict) -> dict:
    """从色团本身算出"手法签名"。确定性，不掺测量噪声。

    团数只数**色点**：底水是每个配方都有的（3–5 团），算进去只会把区间撑大。
    """
    bs = [b for b in (spec.get("blobs") or []) if not b.get("ground")]
    if not bs:
        return {"flat": 1.0, "rim": 0.0, "n": 0, "grav": 0.5}
    fl = [b["ry"] / max(1e-6, b["rx"]) for b in bs]
    rims = [b for b in bs if b.get("rim")]
    wsum = sum(b["alpha"] * b["rx"] * b["ry"] for b in bs) or 1e-6
    grav = sum(b["alpha"] * b["rx"] * b["ry"] * b["cy"] for b in bs) / wsum
    return {"flat": round(sum(fl) / len(fl), 3),
            "rim": round(len(rims) / float(len(bs)), 3),
            "n": len(bs), "grav": round(grav, 3)}


def style_matrix(specs: dict = None) -> list:
    """五种风格两两之间的距离。B12 的判据：不能有两种风格长得像。

    特征向量必须同时含**颜色**和**分布**：
      · 色相族数 / 色相跨度 / 明度起伏 / 彩度 —— 读者看到什么颜色
      · 扁平度 / 纵向重心 —— 读者看到颜色落在哪儿
    只比颜色会误判：科技风（冷蓝铺满）和教学风（米白三条横笔）的色相统计
    很接近，但一眼就是两回事。少了后两维，距离只有 0.19，判成"太像"。
    """
    sts = list(STYLES)
    specs = specs or {st: spec(style=st, seed=3) for st in sts}
    vec = {}
    for st in sts:
        m = measure(specs[st])
        s = signature(specs[st])
        vec[st] = (m["hue_fams"] / 6.0, m["hue_std"] / 120.0,
                   m["lum_std"] / 0.040, m["sat_mean"] / 0.10,
                   s["flat"] / 1.10, s["grav"] / 1.0)
    out = []
    for i in range(len(sts)):
        for k in range(i + 1, len(sts)):
            a, b = vec[sts[i]], vec[sts[k]]
            d = math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))
            out.append({"a": sts[i], "b": sts[k], "dist": round(d, 3),
                        "ok": d >= 0.35})
    return out


RULES = {
    "B1": {"group": "bg", "name": "场合配底",
           "why": "底色是第一个被看见的信号：新闻配晕染底，读者先怀疑它是不是广告",
           "limit": "正式/通告类必须纯白；其余按内容倾向选暖/清新/理性/柔"},
    "B2": {"group": "bg", "name": "白底要真白",
           "why": "白底上任何花纹、渐变、网点都会在手机上显成脏 —— 正式感的来源就是不加工",
           "limit": "纯白：所有像素 255，无色团、无纹理、无背景图"},
    "B3": {"group": "bg", "name": "多色参与",
           "why": "单一颜色调浓只是\"压暗\"，出不来晕染的层次；混合才有深浅冷暖",
           "limit": "有色底至少 2 个色相族参与，次要色相面积 ≥7%"},
    "B4": {"group": "bg", "name": "不能平铺",
           "why": "整片同色 = 一块色卡；晕染要有明度起伏才像纸上的水",
           "limit": "明度标准差 0.008–0.090（8 位制 2–23）"},
    "B5": {"group": "bg", "name": "色相要有跨度",
           "why": "同色相不同浓淡仍然是一种颜色；混色要能看出第二第三个方向",
           "limit": "色相圆标准差 ≥8°；平均饱和度 ≤0.30"},
    "B6": {"group": "bg", "name": "过渡无硬边",
           "why": "晕染的边界是渐隐的；出现硬边就成了\"色块拼接\"",
           "limit": "相邻像素明度跳变 ≤0.02（不出现可见边）"},
    "B7": {"group": "bg", "name": "底要托得住字",
           "why": "底色再美也是背景；正文区域一暗，读三行就累",
           "limit": "正文区 5% 分位亮度 ≥0.74；与墨色对比度 ≥7:1"},
    "B8": {"group": "bg", "name": "无灰阶断层",
           "why": "渐变在低比特屏上会分层，一层一层像横纹；断层是相邻像素直接跳档",
           "limit": "横向扫描线相邻两级的最大跳变 ≤2/255"},
    "B9": {"group": "bg", "name": "四季与内容对得上",
           "why": "春天配焦糖色、冬天配嫩绿，读者第一眼就觉得不对",
           "limit": "春→柔/清新；夏→清新；秋→暖；冬→理性（提示级）"},
    "B10": {"group": "bg", "name": "风格只用自己的色",
            "why": "科技风用了水墨的赭石，就成了\"科技感的国画\"——两头不靠",
            "limit": "声明了 style 的底，配色必须与该风格的色板完全一致"},
    "B11": {"group": "bg", "name": "风格的手法要对得上",
            "why": "同是冷色，小团网格和横向色带是两种东西；只换色号读者分不出",
            "limit": "扁平度/水痕占比/团数/纵向重心落在该风格的签名区间内"},
    "B12": {"group": "bg", "name": "五种风格彼此可辨",
            "why": "两种风格长得差不多，等于只有四种；\"不一样\"必须是量得出来的",
            "limit": "任意两风格的特征距离 ≥0.20（色相数/跨度/明度起伏/彩度）"},
}

METHODS = [
    {"id": "G1", "name": "正式即留白", "src": "版式设计·克制原则",
     "do": "通告、新闻、财报这类内容，底色只有一个正确答案：白。不加纹理、不加渐变、"
           "不加角落枝叶 —— 读者要判断的是信息本身，不是版式", "rules": ["B1", "B2"]},
    {"id": "G2", "name": "湿画法（wet-on-wet）", "src": "水彩技法",
     "do": "先把纸打湿再上色，颜色自己在纸上跑开、在边界停下来。"
           "代码里的等价物：多个大半径低透明度的色团，边缘互相重叠", "rules": ["B3", "B6"]},
    {"id": "G3", "name": "三色混调", "src": "伊顿《色彩艺术》",
     "do": "两块颜色相加会脏，三块反而稳：主色定调、辅色给方向、第三色做过渡。"
           "底色用 3 色，任何两色的重叠处都由第三色接住", "rules": ["B3", "B5"]},
    {"id": "G4", "name": "高明度低饱和", "src": "WCAG + 印刷底色惯例",
     "do": "底色的明度保持在 0.85 以上、饱和度 0.3 以下；想让底色\"有颜色\"，"
           "靠色相不靠浓度", "rules": ["B5", "B7"]},
    {"id": "G5", "name": "色不过三", "src": "CRAP·重复 & 60-30-10",
     "do": "底色只用一个色族（暖/清新/理性/柔），别把绿和红同时铺上去；"
           "强调色仍然只留给标题和数字", "rules": ["B1", "B9"]},
]


def methods_brief(max_items: int = 5) -> str:
    out = []
    for m in METHODS[:max_items]:
        out.append("· %s（%s）：%s" % (m["name"], m["src"], m["do"]))
    return "\n".join(out)


def _hue(rgb):
    r, g, b = [v / 255.0 for v in rgb]
    mx, mn = max(r, g, b), min(r, g, b)
    d = mx - mn
    if d < 1e-6:
        return 0.0, 0.0
    if mx == r:
        h = ((g - b) / d) % 6
    elif mx == g:
        h = (b - r) / d + 2
    else:
        h = (r - g) / d + 4
    return h * 60.0, d


def _lab(a):
    """sRGB(0–255) → CIELAB。L 0–100，a/b 约 -128..127。"""
    import numpy as np
    c = np.asarray(a, np.float32) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]], np.float32)
    xyz = c @ m.T
    xyz = xyz / np.array([0.95047, 1.0, 1.08883], np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    L = 116.0 * f[..., 1] - 16.0
    A = 500.0 * (f[..., 0] - f[..., 1])
    B = 200.0 * (f[..., 1] - f[..., 2])
    return np.stack([L, A, B], axis=-1)


def _lum(rgb):
    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(rgb[0]) + 0.7152 * f(rgb[1]) + 0.0722 * f(rgb[2])


def measure(spec: dict, img=None, w: int = 640, h: int = 900) -> dict:
    """量一张底：纯度、色相分布、明度起伏、硬边、条带、可读性。"""
    import numpy as np
    if img is None:
        img = paint(spec, w, h)
    a = np.asarray(img.convert("RGB"), np.float32)
    L = (0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]) / 255.0
    # 正文区（中间 76%）与整幅分开量：边上可以浓，字底下不行
    hh, ww = L.shape
    core = L[int(hh * 0.08):int(hh * 0.92), int(ww * 0.12):int(ww * 0.88)]

    # 色相分布：不能用 sRGB 的 H。低透明度的薄色叠在近白底上，sRGB 的 H 会被
    # 底色拉平（一片蓝全算成同一个色相），量出来永远是"一种颜色"。
    # 正确做法是看**像素相对底色的方向**：ΔLab 的 (a,b) 就是颜料加进来的方向，
    # 与加了多少无关 —— 三块颜色混没混，看的就是这三个方向分不分得开。
    lab = _lab(a)
    lab0 = _lab(np.array([_rgb(spec["base"])], np.float32))[0]
    da = lab[..., 1] - lab0[1]
    db = lab[..., 2] - lab0[2]
    wgt = np.sqrt(da * da + db * db)[::3, ::3]
    ang = (np.degrees(np.arctan2(db[::3, ::3], da[::3, ::3])) + 360) % 360
    keep = wgt > 1.5
    hs = ang[keep]
    ws = wgt[keep]
    bins = np.zeros(12, np.float32)
    for hdeg, wt in zip(hs, ws):
        bins[int(hdeg // 30) % 12] += wt
    share = bins / max(1e-6, bins.sum())
    # 逐像素色相族：用来抓"整片只剩一个颜色"，但它对**混合**很敏感 ——
    # 三个颜色叠在一处，每个像素都是平均值，逐像素看就是同一个方向。
    # 所以真正判"有没有多个颜色参与"要用下面 hue_cell（区域均值）。
    fams = int((share >= 0.07).sum())
    if ws.size:
        rad = np.deg2rad(hs)
        c = float((np.cos(rad) * ws).sum() / ws.sum())
        sn = float((np.sin(rad) * ws).sum() / ws.sum())
        hue_std = math.degrees(math.sqrt(max(0.0, -2 * math.log(max(1e-6, math.hypot(c, sn))))))
    else:
        hue_std = 0.0

    # 区域均值方向：切成 6×6 格，每格只看它自己那一块偏哪个方向。
    # 单色压暗 → 每格方向一致（漂移小）；三色晕染 → 有的格偏青、有的偏赭。
    # 这才是"这片底是不是混出来的"的正确量法 —— 与像素级平均无关。
    gy, gx = 6, 6
    cells_a, cells_b, cells_w = [], [], []
    ch, cw = hh // gy, ww // gx
    for r in range(gy):
        for cc in range(gx):
            sl = (slice(r * ch, (r + 1) * ch), slice(cc * cw, (cc + 1) * cw))
            ma, mb = float(da[sl].mean()), float(db[sl].mean())
            mag = math.hypot(ma, mb)
            if mag > 0.8:                       # 这块根本没上色就不要
                cells_a.append(ma); cells_b.append(mb); cells_w.append(mag)
    if len(cells_a) >= 4:
        ang_c = [(math.degrees(math.atan2(b, a)) + 360) % 360
                 for a, b in zip(cells_a, cells_b)]
        tw = np.array(cells_w, np.float32)
        rad = np.deg2rad(ang_c)
        cc_ = float((np.cos(rad) * tw).sum() / tw.sum())
        ss_ = float((np.sin(rad) * tw).sum() / tw.sum())
        cell_std = math.degrees(math.sqrt(max(0.0, -2 * math.log(max(1e-6, math.hypot(cc_, ss_))))))
        bins2 = np.zeros(12, np.float32)
        for hd, wt in zip(ang_c, cells_w):
            bins2[int(hd // 30) % 12] += wt
        sh2 = bins2 / max(1e-6, bins2.sum())
        cell_fams = int((sh2 >= 0.15).sum())
    else:
        cell_std, cell_fams = 0.0, 0
    # 饱和度用 Lab 的彩度（C*/50 ≈ "有多艳"），比 HSV 的 S 稳
    sat = float(np.sqrt(lab[..., 1] ** 2 + lab[..., 2] ** 2).mean() / 50.0)

    # 硬边：先过 3×3 均值再取 99.9 分位。
    # 直接取"相邻像素最大跳变"量到的是浏览器渐变抖色（1.2 倍屏下隔行交替），
    # 那不是硬边，是渲染噪声 —— 眼睛看不见的东西不该判红。
    def _blur(x):
        p = np.pad(x, 1, mode="edge")
        return (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]
                + p[1:-1, 1:-1] * 5) / 9.0
    lb = _blur(L)
    gx = np.percentile(np.abs(np.diff(lb, axis=1)), 99.9) if ww > 1 else 0.0
    gy = np.percentile(np.abs(np.diff(lb, axis=0)), 99.9) if hh > 1 else 0.0

    # 断层：横线上相邻像素直接跳几档（1 档是 8 位量化的正常现象）
    scan = np.round(L[hh // 3, :] * 255).astype(int)
    steps = int(np.abs(np.diff(scan)).max()) if ww > 1 else 0

    p5 = float(np.percentile(core, 5))
    ink = spec.get("ink") or "#1A1A1A"
    li = _lum(_rgb(ink))
    # 深底反白时，要看的是"底最亮的地方"跟浅色字之间够不够
    bg_ref = float(np.percentile(core, 95)) if li > 0.5 else p5
    contrast = (max(bg_ref, li) + 0.05) / (min(bg_ref, li) + 0.05)
    metrics_bg_ref = bg_ref

    return {
        "kind": spec["kind"],
        "is_white": spec["kind"] == "white",
        "pure_white": float(a.min()),
        "lum_mean": round(float(L.mean()), 4),
        "lum_std": round(float(L.std()), 4),
        "core_p5": round(p5, 4), "bg_ref": round(metrics_bg_ref, 4),
        "core_p95": round(float(np.percentile(core, 95)), 4),
        "hue_fams": fams,
        "hue_std": round(hue_std, 2),
        "hue_cell_std": round(cell_std, 2),
        "hue_cell_fams": cell_fams,
        "sat_mean": round(sat, 3),
        "edge_jump": round(float(max(gx, gy)), 4),
        "steps": steps,
        "contrast": round(contrast, 2),
        "colors": list(spec.get("colors") or []),
        "blobs": len(spec.get("blobs") or []),
    }


def check(spec: dict, img=None, w: int = 640, h: int = 900) -> dict:
    """按 B1–B9 判。返回 {ok, issues, metrics, advice}。"""
    m = measure(spec, img, w, h)
    issues = []

    def ok(rid, val, note="", soft=False):
        return {"id": rid, "rule": RULES[rid]["name"], "ok": False, "soft": soft,
                "value": val, "note": note, "limit": RULES[rid]["limit"]}

    k = spec["kind"]
    if k == "white":
        # B2 纯白：一个杂色像素都不该有
        if m["pure_white"] < 254 or m["lum_std"] > 0.004 or m["hue_fams"] > 0:
            issues.append(ok("B2", round(m["pure_white"], 1),
                             "白底不纯（最低 %d｜明度起伏 %.3f）"
                             % (m["pure_white"], m["lum_std"])))
    else:
        fam = PALETTE[k].get("family", "multi")
        # 单色系配方（暖/清新/讲义/日常）本来就把三个色放在同一段色相里，
        # 要求"两个色相族"是在拿多色系的尺子量它 —— 量出来永远不合格。
        # 它们该守的是"有没有层次"（B4 明度起伏 + B5 色相漂移），不是颜色个数。
        if fam == "multi" and m["hue_fams"] < 2:
            issues.append(ok("B3", m["hue_fams"],
                             "只有 %d 个色相参与 —— 这是单色压暗，不是混合晕染"
                             % m["hue_fams"]))
        span = 8.0 if fam == "multi" else 4.5
        if m["sat_mean"] > 0.30:
            issues.append(ok("B5", m["sat_mean"], "底色太艳，会抢正文"))
        elif m["hue_std"] < span:
            issues.append(ok("B5", m["hue_std"],
                             "色相跨度只有 %.0f°，看着还是一种颜色（下限 %.1f°）"
                             % (m["hue_std"], span)))
        if m["lum_std"] < 0.008:
            issues.append(ok("B4", m["lum_std"], "明度几乎是平的 —— 是块色卡"))
        elif m["lum_std"] > 0.090:
            issues.append(ok("B4", m["lum_std"], "起伏过大，像脏了"))
        if m["edge_jump"] > 0.02:
            issues.append(ok("B6", m["edge_jump"], "出现了可见硬边（色块拼接感）"))
        if m["steps"] > 2:
            issues.append(ok("B8", m["steps"], "出现 %d 级灰阶断层" % m["steps"]))
        if m["core_p5"] < 0.74 or m["contrast"] < 7:
            issues.append(ok("B7", m["contrast"],
                             "正文区最暗处亮度 %.2f，对比度只有 %.1f:1"
                             % (m["core_p5"], m["contrast"])))
    # B1 / B9：场合
    if spec.get("_formal") and k != "white":
        issues.append(ok("B1", k, "正式/通告类被配了有色底"))
    # B10 / B11：风格
    st = spec.get("style") or ""
    if st in STYLES:
        want = set(c.upper() for c in STYLES[st]["colors"])
        got = set(c.upper() for c in (spec.get("colors") or []))
        if want != got:
            issues.append(ok("B10", "、".join(sorted(got - want)) or "缺色",
                             "%s 风格混进了别的色板" % st))
        sig = signature(spec)
        band = STYLE_SIG.get(st) or {}
        bad = []
        for key, label in (("flat", "扁平度"), ("rim", "水痕占比"),
                           ("n", "团数"), ("grav", "纵向重心")):
            lo, hi = band.get(key, (None, None))
            if lo is None:
                continue
            v = sig.get(key)
            if v < lo or v > hi:
                bad.append("%s %.2f 不在 %.2f–%.2f" % (label, v, lo, hi))
        if bad:
            issues.append(ok("B11", sig["flat"], "手法跑偏：" + "；".join(bad)))
    hint = DOMAIN_HINT.get((spec.get("_domain") or "").lower(), "")
    if hint and not st and k not in (hint, "white"):
        issues.append(ok("B9", k, "这个领域通常用 %s，这里是 %s" % (hint, k), soft=True))

    hard = [i for i in issues if not i.get("soft")]
    bad = {i["id"] for i in hard}
    advice = [{"id": x["id"], "do": x["do"]} for x in METHODS if bad & set(x["rules"])]
    return {"ok": not hard, "issues": issues, "metrics": m, "advice": advice,
            "hard": len(hard), "soft": len(issues) - len(hard)}


def review_html(html: str) -> dict:
    """从成品 HTML 里读外层底色，判"白底有没有偷偷加东西"。"""
    m = re.search(r'<section style="([^"]*background[^"]*)"', html or "")
    st = m.group(1) if m else ""
    bg = re.search(r"background\s*:\s*(#[0-9A-Fa-f]{3,6})", st)
    has_img = "background-image" in st
    grad = "gradient" in st
    return {"ok": not (bg and bg.group(1).upper() == "#FFFFFF" and (has_img or grad)),
            "style": st[:300], "has_image": has_img, "has_gradient": grad,
            "bg": bg.group(1) if bg else ""}


def sheet(path: str = "_bg_sheet.png", w: int = 300, h: int = 210,
          which: str = "kinds") -> str:
    """底色对照图（给人看，不给机器）。which = kinds / styles / all。"""
    from PIL import Image, ImageDraw
    if which == "styles":
        ids = list(STYLES)
    elif which == "all":
        ids = list(KINDS) + list(STYLES)
    else:
        ids = list(KINDS)
    pad, top, cap = 12, 26, 40
    img = Image.new("RGB", (len(ids) * (w + pad) + pad, h + top + pad + cap),
                    (250, 249, 245))
    d = ImageDraw.Draw(img)
    for i, k in enumerate(ids):
        sp = spec(k, seed=3) if k in KINDS else spec(style=k, seed=3)
        im = paint(sp, w, h)
        x = pad + i * (w + pad)
        img.paste(im, (x, top))
        d.text((x, 8), "%s · %s" % (k, PALETTE[k]["label"]), fill=(30, 30, 30))
        r = check(sp)
        d.text((x, top + h + 6),
               "ok" if r["ok"] else ",".join(i["id"] for i in r["issues"]),
               fill=(30, 110, 80) if r["ok"] else (170, 40, 40))
        if k in STYLES:
            s = signature(sp)
            d.text((x, top + h + 20),
                   "扁%.2f 痕%.2f 团%d 重%.2f" % (s["flat"], s["rim"], s["n"], s["grav"]),
                   fill=(110, 110, 110))
    img.save(path)
    return path
