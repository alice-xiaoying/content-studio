# -*- coding: utf-8 -*-
"""素材目录（第 92 批）—— 把 1106 张插画整理成**给 AI 看的目录**。

为什么要有这一层
----------------
上一版用 `illust_lib.profile(title)` 拿关键词把标题映射到题材：
"雪"→冬季、"黎曼"→数理。这条路能跑，但它是**我替 AI 做了选择**，
而素材的语义远比关键词表宽：一张"书"可以配读书、可以配论文、可以配
"知识付费"，也可以配"旧书店的下午"；关键词表永远漏。

用户要的是：AI 自己把目录调出来，看着目录挑。
所以这里只做两件事，不做判断：

  digest(domain/cat)  目录本体（题材 → 物件名 + 中文注 + 画法 + 是否单色）
  brief(domain)       压成一段紧凑文本，塞进 PLAN_PROMPT（AI 一次调用就能选）
  resolve(names)      把 AI 点的名解析成渲染能用的 items（找不到的如实报）

分辨率原则：**目录给全，选择权给 AI，校验权在代码**。
AI 点 `maple` 就一定是枫叶；点错名、点到不存在的，`resolve` 会明确报出来，
不会静默换成别的东西（"配什么用什么"）。
"""
from __future__ import annotations

from . import illust_lib as L

# 难词中文注（只注 AI 可能不认识的，maple/apple 这种不用注）。
# 有中文注，模型点名的准确率明显高：armillary 不注就是"某个环"。
CN = {
    # 秋/冬/春/夏
    "acorn": "橡果", "chestnut": "栗子", "ginkgo": "银杏叶", "oak": "橡树叶",
    "reed": "芦苇", "wheat": "麦穗", "persimmon": "柿子", "pinecone": "松果",
    "scarecrow": "稻草人", "thermos": "保温杯", "branch": "枝条",
    "holly": "冬青", "mitten": "手套", "scarf": "围巾", "sled": "雪橇",
    "gingerbread": "姜饼人", "hot-cocoa": "热可可", "ice-skate": "冰鞋",
    "pine-branch": "松枝", "candy-cane": "拐杖糖", "fireplace": "壁炉",
    "cherry-blossom": "樱花", "cherry-branch": "樱枝", "daisy": "雏菊",
    "dandelion": "蒲公英", "ladybug": "瓢虫", "flower-pot": "花盆",
    "lotus": "荷花", "palm-leaf": "棕榈叶", "hand-fan": "折扇",
    "float-ring": "游泳圈", "beach-umbrella": "沙滩伞", "lemonade": "柠檬水",
    # 生活
    "cushion": "靠垫", "desk-scene-1": "书桌一角", "headphone": "耳机",
    "alarm-clock": "闹钟", "coffee-cup": "咖啡杯", "envelope": "信封",
    "binder-clip": "长尾夹", "label-tag": "标签牌", "ink-pad": "印泥",
    "fountain-pen": "钢笔", "ink-brush": "毛笔", "ink-stone": "砚台",
    "pen-holder": "笔筒", "push-pin": "图钉", "paper-clip": "回形针",
    "bookmark": "书签", "hole-punch": "打孔器", "glue-stick": "胶棒",
    "paint-brush": "画笔", "palette": "调色盘", "crayon": "蜡笔",
    # 食物
    "baguette": "法棍", "bubble-tea": "奶茶", "croissant": "可颂",
    "beetroot": "甜菜根", "bell-pepper": "甜椒", "asparagus": "芦笋",
    "colander": "滤盆", "cutting-board": "砧板", "cup-saucer": "杯碟",
    "freezer-box": "保鲜盒", "chopsticks": "筷子",
    # 出行 / 工具 / 数码
    "binoculars": "望远镜", "compass": "罗盘", "anchor": "锚",
    "beach-ball": "沙滩球", "truss": "桁架", "cam": "凸轮",
    "crank": "曲柄", "pulley": "滑轮", "bearing": "轴承",
    "pipe-elbow": "弯管", "antenna": "天线", "hinge": "合页",
    "level": "水平尺", "drill": "电钻", "bolt": "螺栓", "nail": "钉子",
    "padlock": "挂锁", "axe": "斧头", "bucket": "水桶", "ladder": "梯子",
    "earbuds": "无线耳机", "gamepad": "手柄", "hard-drive": "硬盘",
    "flashlight": "手电",
    # 科学 / 学术
    "armillary": "浑天仪", "astrolabe": "星盘", "trefoil": "三叶结",
    "mobius": "莫比乌斯环", "hypercube": "超立方体", "icosahedron": "二十面体",
    "dodecahedron": "十二面体", "octahedron": "八面体", "torus": "环面",
    "cube-frame": "立方骨架", "slide-rule": "计算尺", "dividers": "分规",
    "protractor": "量角器", "abacus": "算盘", "caliper": "卡尺",
    "gyroscope": "陀螺仪", "pendulum": "摆", "barometer": "气压计",
    "hourglass": "沙漏", "magnifier": "放大镜", "balance": "天平",
    "beaker": "烧杯", "burette": "滴定管", "flask": "烧瓶",
    "benzene": "苯环", "ammonite": "菊石", "leaf-veins": "叶脉",
    "cell": "细胞", "dna": "DNA", "neuron": "神经元",
    "observatory": "天文台", "orbit-path": "轨道", "ringed-planet": "土星",
    "crescent-moon": "新月", "constellation": "星座", "globe-grid": "经纬球",
    "eclipse": "日食", "dish": "天线锅",
    "open-book": "摊开的书", "book-stack": "书堆", "oil-lamp": "油灯",
    "loupe": "放大镜", "laurel": "月桂", "compass-rose": "罗盘玫瑰",
    "quill": "羽毛笔", "scroll": "卷轴",
    # 装饰
    "bracket": "括号装饰", "bubble": "气泡", "dot-cluster": "点簇",
    "flower-spray": "花枝", "arrow": "箭头", "banner": "旗帜",
    "feather": "羽毛",
}


def _cn(base: str) -> str:
    return CN.get(base, "")


def digest(domain: str = "", cat: str = "", max_per_cat: int = 14) -> dict:
    """目录本体：领域 → 题材 → 物件。

    每个物件只给渲染时**真的影响选择**的信息：
    中文名（认得出）、有几种画法（能否成套）、是否单色（要不要染色）。
    尺寸/文件路径不给 —— 那是代码的事，给 AI 只是噪音。
    """
    idx, _ = L._load()
    cats = idx.get("cats", {})
    dom = None
    if domain and domain in L.DOMAINS:
        dom = L.DOMAINS[domain]
    out = []
    for cname in sorted(cats):
        if cat and cname != cat:
            continue
        if dom and cname not in dom["cats"]:
            continue
        info = cats[cname]
        agg = {}
        for it in info.get("items", []):
            b = it.get("base") or ""
            if not b:
                continue
            a = agg.setdefault(b, {"base": b, "cn": _cn(b),
                                   "styles": [], "tones": set(), "n": 0})
            if it.get("style") and it["style"] not in a["styles"]:
                a["styles"].append(it["style"])
            if it.get("tone"):
                a["tones"].add(it["tone"])
            a["n"] += 1
        items = sorted(agg.values(), key=lambda x: (-x["n"], x["base"]))
        if max_per_cat and len(items) > max_per_cat:
            keep = items[:max_per_cat]
            rest = len(items) - len(keep)
        else:
            keep, rest = items, 0
        out.append({
            "cat": cname,
            "items": [{"base": x["base"], "cn": x["cn"], "n": x["n"],
                       "styles": x["styles"],
                       "mono": set(x["tones"]) <= {"mono"}} for x in keep],
            "more": rest,
        })
    return {"ok": True, "cat": cat, "domain": domain,
            "cats": out, "total_cats": len(out)}


def brief(domain: str = "", max_per_cat: int = 12) -> str:
    """压成一段文本塞进 PLAN_PROMPT —— 让 AI 在一次调用里就能点名。"""
    d = digest(domain=domain, max_per_cat=max_per_cat)
    lines = []
    for c in d["cats"]:
        names = []
        for it in c["items"]:
            names.append(it["base"] + (f"({it['cn']})" if it["cn"] else ""))
        more = f" 等 {len(names) + c['more']} 件" if c["more"] else ""
        lines.append(f"{c['cat']}：" + "、".join(names) + more)
    return "\n".join(lines)


def resolve(names, cat: str = "", per: int = 1,
            prefer_styles=(), by_style: bool = False) -> dict:
    """AI 点的名 → 渲染 items。**找不到就报，不静默替换**。

    names 可以写 `maple`、`秋季/maple`、`枫叶`（中文注也能认）。
    per: 每个物件取几张（同一物件不同画法，用于"一套叶子"的场合）。
    by_style=True: 每个物件**每种画法各取一张**（最多 per 种）——
      给"选一套画法"留出余地。只按文件名取前 N 张的话，
      同一个物件的 N 张常常全落在同一种画法上，上层就没得选。
    """
    if isinstance(names, str):
        names = [x for x in names.replace("，", ",").split(",") if x.strip()]
    names = [str(x).strip() for x in (names or []) if str(x).strip()]
    if not names:
        return {"ok": False, "error": "没有点名任何素材",
                "items": [], "missing": []}

    # 全局找，**不按 cat 限死**：AI 完全可能给"秋天 + 一本书"，
    # 这是它的判断，不该被题材表否决。cat 只用来在同名素材里优先。
    by_base, by_cn = {}, {}
    for it in L.elements(""):
        by_base.setdefault(it.get("base") or "", []).append(it)
        cn = CN.get(it.get("base") or "")
        if cn:
            by_cn.setdefault(cn, []).append(it)

    items, missing, hits = [], [], []
    for nm in names:
        want_cat = ""
        if "/" in nm:
            want_cat, nm = nm.rsplit("/", 1)
        pool = by_base.get(nm) or by_cn.get(nm) or []
        if want_cat:
            pool = [x for x in pool if x.get("cat") == want_cat] or pool
        if not pool:
            # 前缀匹配兜底（`snow` → snowflake/snowman），但**要说出来**
            pool = [x for k, v in by_base.items() if k.startswith(nm) for x in v]
            if pool:
                hits.append(f"{nm}→{pool[0].get('base')}")
        if not pool:
            missing.append(nm)
            continue
        # 画法偏好在前；同分时用文件名稳定排序，保证同一篇可复现
        def _rank(x):
            st = x.get("style") or ""
            pr = prefer_styles.index(st) if st in prefer_styles else len(prefer_styles)
            same_cat = 0 if (not cat or x.get("cat") == cat) else 1
            tone = 0 if x.get("tone") == "color" else 1
            return (same_cat, pr, tone, x.get("file") or "")
        picked = sorted(pool, key=_rank)
        if by_style:
            # 一种画法只留一张（该画法里最靠前的那张），上限 per 种
            seen_st, uniq = set(), []
            for x in picked:
                st = x.get("style") or ""
                if st in seen_st:
                    continue
                seen_st.add(st)
                uniq.append(x)
            picked = uniq[:max(1, per)] if per and per > 0 else uniq
        else:
            picked = picked[:max(1, per)]
        items.extend(picked)

    if not items:
        return {"ok": False, "error": "点名的素材一件都不在库里",
                "items": [], "missing": missing}
    return {"ok": True, "items": items, "missing": missing,
            "fuzzy": hits,
            "mono": sum(1 for x in items if x.get("tone") == "mono"),
            "cats": sorted({x.get("cat") for x in items if x.get("cat")})}
