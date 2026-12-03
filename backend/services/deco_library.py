# -*- coding: utf-8 -*-
"""
素材库索引（Library Index）
============================

把采集到的素材整理成"可按需取用"的库：
  - 分类（不用视觉模型，只按几何+透明度规则，规则可解释、可复现）
  - 生成一份 catalog.json
  - 提供 pick() 接口：给主题色和用途，返回最合适的素材

分类规则（全部基于可测量的属性，不猜内容）：
  divider    宽高比 > 4，且高度 < 200      → 分割线/强调条
  icon       尺寸 ≤ 300 且透明率 > 0.10    → 图标/徽标（能当点缀）
  stamp      尺寸 ≤ 320 且透明度低         → 实心小图/印章
  illo       400~1200 且接近正方形         → 插画角色/场景
  band       宽 > 600 且高 < 220           → 横幅/引导条
  photo      其余大图                       → 照片（不当零件用）
  vector     svg                            → 矢量素材
"""
from __future__ import annotations
import json
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "data", "uploads", "deco", "collected")
INDEX = os.path.join(ROOT, "docs", "refs", "gzh", "parts_index.json")
CATALOG = os.path.join(ROOT, "docs", "refs", "gzh", "catalog.json")

# 微信正文素材的 URL 前缀（部署时改成静态目录映射）
DECO_URL = os.environ.get("DECO_URL_BASE", "/uploads/deco/collected")

# 能直接进版面的类别。badge（二维码/校徽/logo）永远不进。
USABLE = ("band", "ribbon", "icon", "shape", "deco_gif", "divider",
          "stamp", "vector", "plant", "ornament", "pattern", "rule")


def shape_feat(path: str) -> dict:
    """
    量三个几何特征（第 68 批新增，用于把"徽章/logo"和"花纹"分开）。

      fill  填充率 = 不透明像素 / 外接框面积
      cplx  轮廓复杂度 = 边界像素数 / √不透明面积
            · 正圆 ≈ 3.5，正方 ≈ 4，圆角矩形 ≈ 4~5
            · 枝叶/花束/星芒 多在 9~20
            **这是"徽章 vs 花纹"最硬的一条判据**：徽章外轮廓是封闭几何形，
            枝叶的外轮廓是碎边。
      hue_n 色相档数（12 档，每档 30°，只统计饱和度>0.18 的像素）

    返回 {} 表示读不了。
    """
    try:
        im = Image.open(path).convert("RGBA")
    except Exception:
        return {}
    im.thumbnail((128, 128))
    arr = np.asarray(im)
    a = arr[:, :, 3]
    m = a > 60
    area = int(m.sum())
    if area < 20:
        return {"fill": 0.0, "cplx": 0.0, "hue_n": 0, "area": area}

    ys, xs = np.nonzero(m)
    bh = int(ys.max() - ys.min() + 1)
    bw = int(xs.max() - xs.min() + 1)
    fill = area / max(1, bw * bh)

    er = m.copy()
    er[1:, :] &= m[:-1, :]
    er[:-1, :] &= m[1:, :]
    er[:, 1:] &= m[:, :-1]
    er[:, :-1] &= m[:, 1:]
    border = int((m & ~er).sum())
    cplx = border / (area ** 0.5)

    # 圆盘/圆环检测（第 68 批补）：校徽、公众号二维码、圆形 logo 的共同点是
    # **存在一个半径，使圆周上的不透明覆盖率高**。枝叶/花束任何半径都盖不满。
    hh_, ww_ = m.shape
    cy, cx = hh_ / 2.0, ww_ / 2.0
    ys2, xs2 = np.mgrid[0:hh_, 0:ww_]
    rr = np.sqrt((ys2 - cy) ** 2 + (xs2 - cx) ** 2)
    rmax = min(hh_, ww_) / 2.0
    ring = 0.0
    # ⚠️ 上限必须到 rmax：校徽/头像的圆往往**正好顶满**外接框（缩略后 r≈64），
    #    只扫到 0.98*rmax 会整个错过。步长 1、带宽 ±2.5 也试出来的。
    top = int(rmax) + 1
    for rad in range(int(rmax * 0.45), top):
        band = (rr > rad - 2.5) & (rr < rad + 2.5)
        if band.sum() == 0:
            continue
        ring = max(ring, float(m[band].mean()))

    rgb = arr[:, :, :3].astype(np.float32)
    mx = rgb.max(2)
    mn = rgb.min(2)
    sat = (mx - mn) / np.maximum(mx, 1)
    ok = m & (sat > 0.18) & (mx > 40)
    hue_n = 0
    hue = -1
    if int(ok.sum()) > 50:
        r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
        d = np.maximum(mx - mn, 1)
        hh = np.zeros_like(mx)
        c = mx == r
        hh[c] = ((g[c] - b[c]) / d[c]) % 6
        c = mx == g
        hh[c] = (b[c] - r[c]) / d[c] + 2
        c = mx == b
        hh[c] = (r[c] - g[c]) / d[c] + 4
        hb = (hh * 2).astype(int) % 12
        vals = hb[ok]
        hue_n = int(len(np.unique(vals)))
        # 主色相 = 12 档直方图的峰（用饱和度加权，避免浅灰底干扰）
        wgt = sat[ok]
        cnt = np.bincount(vals, weights=wgt, minlength=12)
        hue = int(cnt.argmax()) * 30 + 15

    return {"fill": round(float(fill), 3), "cplx": round(float(cplx), 2),
            "ring": round(ring, 3), "hue_n": hue_n, "hue": hue,
            "area": area, "bw": bw, "bh": bh}


def classify(p: dict) -> str:
    """
    分类规则（全部可测量、可复现）。**透明率是第一判据**。

    实测结论（第 61 批，来自"材子风华"）：
      真正的装饰件 = 透明底（飘带/星芒/圆标/页眉条），trans 常 > 0.2
      照片 = 无透明，1080x720 这种相机比例
      整页联版 = 无透明，750x1371 / 800x1228 这种接近页比例
    """
    k = p.get("kind", "")
    w, h, tr = p.get("w", 0), p.get("h", 0), p.get("trans", 0)
    if k == "svg":
        return "vector"
    if not w or not h:
        return "unknown"
    if k == "gif":
        return "anim" if tr < 0.2 else "deco_gif"

    aspect = w / h
    fill = p.get("fill")
    cplx = p.get("cplx")
    hue_n = p.get("hue_n") or 0

    # ⓪ 徽章 / logo / 二维码 / 校徽 —— **不能用**（第 68 批新增）
    #    两条判据，命中任一即可：
    #    a) 圆盘/圆环：存在一个半径，圆周覆盖率 ≥0.8（校徽、公众号头像、二维码）
    #    b) 封闭几何轮廓：近方 + 高填充 + 低复杂度
    ring = p.get("ring") or 0.0
    if tr >= 0.05 and fill is not None and cplx is not None:
        if ring >= 0.62 and 0.80 <= aspect <= 1.25 and max(w, h) <= 1200:
            return "badge"
        if (0.78 <= aspect <= 1.28 and fill >= 0.55 and cplx <= 6.0
                and 120 <= max(w, h) <= 1000):
            return "badge"

    # ⓪ 花草 / 装饰 —— 外轮廓碎
    #    ★ 细长条优先：真实推文里最常见、最有用的是"横向花枝分隔线"
    #      （宽 400~700、高 30~120、透明底）。这批素材里 plant 一大半其实是它，
    #      先判 divider 才不会把好料埋进 plant 里。
    if tr >= 0.05 and aspect >= 5 and max(w, h) <= 900:
        if k == "png" or k == "gif":
            # h<30 的几乎是一条线（视觉上接近空白），和"有花有叶的带"分开
            return "divider" if h >= 30 else "rule"
    if tr >= 0.12 and cplx is not None:
        if (cplx >= 14 and fill is not None and fill <= 0.45
                and 1.05 <= aspect <= 3.0):
            return "pattern"      # 点阵/碎花底纹（多个小件组成一张图）
        if cplx >= 9 and hue_n >= 3:
            return "plant"        # 多色花叶（最能拼底纹的那类）
        if cplx >= 7:
            return "ornament"     # 单色星芒/云纹/回纹/线条

    # ① 有透明底 → 一定是可用的装饰件，按形状细分
    if tr >= 0.18:
        if aspect > 3.5 and h < 220:
            return "band"          # 页眉条/引导条
        if aspect > 2 and w > 500:
            return "ribbon"        # 飘带
        if w <= 340 and h <= 340:
            return "icon"          # 星芒/圆标/小图标
        if 340 < max(w, h) <= 1300:
            return "shape"         # 大色块/大片装饰
    # ② 无透明的大图 → 照片或整页联版
    if w >= 700 and h >= 850 and tr < 0.05:
        return "page"
    if max(w, h) > 900 and tr < 0.05:
        return "photo"
    if max(w, h) > 500 and tr < 0.05:
        return "photo"
    # ③ 小而无透明 → 实心小图（印章/图标）
    if w <= 300 and h <= 300:
        return "stamp"
    # ④ 细长条。关键：**只有 png 且带透明**才算分割线；
    #    jpg 的细长条基本是"文字截图/照片条"，贴上去就是一块脏图。
    if aspect > 4 and h < 200:
        if k == "png" and tr >= 0.05:
            return "divider"
        return "photo_strip"
    return "other"


def build():
    if not os.path.exists(INDEX):
        raise SystemExit("没有 parts_index.json，先跑 services.deco_collect")
    raw = json.load(open(INDEX, encoding="utf-8"))

    items = []
    for p in raw:
        q = dict(p)
        # 几何特征每次重算（1236 张约 12 秒），保证与文件同步
        q.update(shape_feat(os.path.join(LIB, p["file"])))
        cat = classify(q)
        url = f"{DECO_URL}/{p['file']}"
        items.append({**q, "cat": cat, "url_path": url,
                      "usable": cat in USABLE})

    usable = [x for x in items if x["usable"]]
    by = {}
    for x in usable:
        by.setdefault(x["cat"], []).append(x)

    hue_bins = {}
    for x in usable:
        if x.get("hue", -1) >= 0:
            k = x["hue"] // 30 * 30
            hue_bins[k] = hue_bins.get(k, 0) + 1

    catalog = {
        "total": len(items),
        "usable": len(usable),
        "by_cat": {k: len(v) for k, v in sorted(by.items())},
        "by_hue": dict(sorted(hue_bins.items())),
        "url_base": DECO_URL,
        "items": items,
    }
    json.dump(catalog, open(CATALOG, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(f"素材 {len(items)} 个，可用 {len(usable)} 个")
    for k, v in sorted(by.items()):
        print(f"  {k:9s} {len(v):3d}")
    print("  色相分布:", {f"{k}°": v for k, v in sorted(hue_bins.items())})
    print(f"→ {CATALOG}")
    return catalog


# ────────────────────────────────────────────────
# 取用接口
# ────────────────────────────────────────────────

_cache = None


def load() -> dict:
    global _cache
    if _cache is None:
        if not os.path.exists(CATALOG):
            build()
        _cache = json.load(open(CATALOG, encoding="utf-8"))
    return _cache


def _hue_dist(a: int, b: int) -> int:
    d = abs(int(a) - int(b)) % 360
    return min(d, 360 - d)


def pick_by_hue(cat: str, hue: int, *, tol: int = 45, n: int = 2,
                seed: int = 0) -> list:
    """
    按色相挑素材：主题色是蓝的，就挑蓝/青的花纹。

    tol 是容许的色相差（度）。挑不满 n 个会自动放宽到 90°，再不够就返回
    能挑到的 —— **不静默返回空**，调用方可以据此决定"用代码画代替"。

    色相来自 shape_feat 的 12 档直方图峰值（每档 30°），所以 hue 其实是
    15/45/75… 这种值。传主题色的真实色相进来也行，会自动就近。
    """
    items = [x for x in load()["items"]
             if x["cat"] == cat and x["usable"] and x.get("hue", -1) >= 0]
    if not items:
        return []
    for lim in (tol, 90, 180):
        cand = [x for x in items if _hue_dist(x["hue"], hue) <= lim]
        if len(cand) >= n or lim == 180:
            cand.sort(key=lambda x: (_hue_dist(x["hue"], hue),
                                     -x.get("trans", 0)))
            if seed:
                import random
                rnd = random.Random(seed)
                head = cand[:max(n * 3, n)]
                rnd.shuffle(head)
                cand = head + cand[max(n * 3, n):]
            return cand[:n]
    return []


def hue_histogram(cat: str = "") -> dict:
    """看看库里各色相有多少现货 —— 用来判断"这套配色有没有料"。"""
    bins = {}
    for x in load()["items"]:
        if not x["usable"] or x.get("hue", -1) < 0:
            continue
        if cat and x["cat"] != cat:
            continue
        k = x["hue"] // 30 * 30
        bins[k] = bins.get(k, 0) + 1
    return dict(sorted(bins.items()))


def pick(cat: str, n: int = 1, *, max_w: int = 0, seed: int = 0) -> list:
    """
    取某类素材。seed 用于"同一篇文章每次取同一批"（可复现）。
    返回 [{file, url_path, w, h}]
    """
    items = [x for x in load()["items"] if x["cat"] == cat and x["usable"]]
    if max_w:
        items = [x for x in items if x["w"] <= max_w] or items
    # 质量优先：透明率高的更适合当装饰（不做裁剪，但选图要选对）
    items.sort(key=lambda x: (-x.get("trans", 0), x.get("bytes", 0)))
    if not items:
        return []
    # 稳定的伪随机：按 seed 偏移起点
    st = seed % len(items)
    return (items[st:] + items[:st])[:n]


def pick_divider(n: int = 1, *, seed: int = 0) -> list:
    """
    专取"能当分割线用"的素材。

    实测：严格按 aspect>4 判 divider 只剩 2 个（大量细长图其实是照片条）。
    真正好看的分割线在 band 里（690x24 透明95% 那种），所以合并两类，
    并要求透明率 ≥ 0.6 —— 否则贴上去是一块脏色块。
    """
    items = divider_pool()
    if not items:
        return []
    st = seed % len(items)
    return (items[st:] + items[:st])[:n]


def divider_pool() -> list:
    """所有"能当分割线用"的候选（按质量排序）。"""
    # 收紧到"真正像分割线"的：高度 <=48（再高就是飘带/装饰块，会占一大块版面），
    # 且长宽比 > 5（横向拉伸），透明 >=0.6（不是脏色块）。
    # 实测这条能把 119 个候选收敛到 50+ 个真正可用的线。
    items = [x for x in load()["items"]
             if x["cat"] in ("divider", "band", "rule")
             and x["usable"]
             and 0 < x.get("h", 0) <= 48
             and x["w"] / max(1, x["h"]) > 5
             and x.get("trans", 0) >= 0.6]
    items.sort(key=lambda x: (-x.get("trans", 0), x.get("bytes", 0)))
    return items


# ────────────────────────────────────────────────
# 分割线"成套"：一篇文章只用一套风格
# ────────────────────────────────────────────────

def _needle(path: str):
    """
    量一条线长什么样：厚度分布 + 是否有中央图形 + 颜色倾向。

    用极简的特征提取，因为目的是**把相似的归到一组**，
    不是精确识别图案。
    """
    try:
        im = Image.open(path).convert("RGBA")
    except Exception:
        return None
    im.thumbnail((160, 40))
    w, h = im.size
    if w < 8 or h < 3:
        return None
    px = im.load()

    # 逐列统计"不透明像素数" → 得到厚度轮廓
    cols = []
    rgb_sum = [0, 0, 0]
    n_col = 0
    for x in range(w):
        cnt = 0
        for y in range(h):
            r, g, b, a = px[x, y]
            if a > 60:
                cnt += 1
                rgb_sum[0] += r
                rgb_sum[1] += g
                rgb_sum[2] += b
                n_col += 1
        cols.append(cnt)

    ink = [c for c in cols if c > 0]
    if not ink:
        return None

    thick = sum(ink) / len(ink) / max(1, h)      # 平均厚度占比
    cover = len(ink) / w                        # 横向覆盖率
    # 中央是否更粗（有中心图形）
    mid = cols[w // 3: w * 2 // 3]
    edge = cols[: w // 5] + cols[-w // 5:]
    mid_avg = sum(mid) / max(1, len(mid))
    edge_avg = sum(edge) / max(1, len(edge)) if edge else 0
    has_center = mid_avg > edge_avg * 1.6 + 1

    if n_col:
        r, g, b = rgb_sum[0] / n_col, rgb_sum[1] / n_col, rgb_sum[2] / n_col
        lum = (r * 299 + g * 587 + b * 114) / 1000
        sat = (max(r, g, b) - min(r, g, b)) / max(1, max(r, g, b))
        # 色相
        mx, mn = max(r, g, b), min(r, g, b)
        if mx == mn:
            hue = 0
        elif mx == r:
            hue = (60 * ((g - b) / (mx - mn)) + 360) % 360
        elif mx == g:
            hue = 60 * ((b - r) / (mx - mn)) + 120
        else:
            hue = 60 * ((r - g) / (mx - mn)) + 240
    else:
        lum, sat, hue = 0, 0, 0

    return {
        "thick": round(thick, 2),      # 粗/细
        "cover": round(cover, 2),      # 通栏/断续
        "center": has_center,          # 有无中央图形
        "lum": round(lum),             # 明暗
        "sat": round(sat, 2),          # 彩度
        "hue": round(hue),             # 色相（0-360），用于"同色系"约束
        "rgb": (round(r), round(g), round(b)),
    }


def divider_sets(min_size: int = 2) -> list:
    """
    把分割线按视觉特征聚类成"套"。

    用户的要求："从上到下用的是一样的，或者相近的也可以。
    一会儿这个风格，一会儿那个风格，能好看吗？"

    所以需要先有"套"的概念：一套 = 视觉上是一家人的几条线。
    聚类维度（够用即可）：厚度档 × 有无中央图形 × 彩度档。
    """
    pool = divider_pool()
    groups = {}
    for p in pool:
        f = _needle(os.path.join(LIB, p["file"]))
        if not f:
            continue
        thick_band = "thin" if f["thick"] < 0.22 else ("mid" if f["thick"] < 0.5 else "thick")
        sat_band = "mono" if f["sat"] < 0.18 else "color"
        key = (thick_band, f["center"], sat_band)
        groups.setdefault(key, []).append({**p, "_f": f})

    # 只保留成员 ≥ min_size 的套（单条的"套"没法统一，反而变成随机）
    sets = []
    for key, members in groups.items():
        if len(members) < min_size:
            continue
        members.sort(key=lambda x: (-x.get("trans", 0), x.get("bytes", 0)))
        sets.append({
            "key": key,
            "style": f"{key[0]}-{'center' if key[1] else 'plain'}-{key[2]}",
            "members": members,
            "size": len(members),
        })
    # 大套优先（选择更多 = 更容易全篇不重样）
    sets.sort(key=lambda s: -s["size"])
    return sets


def pick_divider_set(seed: int = 0, *, min_size: int = 2) -> dict:
    """
    给一篇文章选**一套**分割线。同一篇里所有分隔都用这套里的成员。

    这是解决"乱七八糟"的关键：不是每次都独立随机取一条，
    而是先定一套，再在套内换着用（同风格，观感统一）。

    进一步收紧（用户反馈"一会儿这个风格一会儿那个"）：
    套内再按**主色色相**收窄 —— 同一套里黄星+红花+金宝石混着也难看。
    只保留与套内主色最接近的那几条。
    """
    sets = divider_sets(min_size=min_size)
    if not sets:
        pool = divider_pool()
        return {"key": None, "style": "mixed", "members": pool, "size": len(pool)} if pool else {}

    chosen = sets[seed % len(sets)]
    members = chosen["members"]

    # ① 找套内"主色"：色相直方图取众数（以 30° 为桶）
    from collections import Counter
    buckets = Counter()
    for m in members:
        f = m.get("_f") or {}
        if f.get("sat", 0) > 0.15:          # 只对彩色的算色相
            buckets[int(f.get("hue", 0)) // 30 * 30] += 1
    if buckets:
        main_hue, _ = buckets.most_common(1)[0]
        # ② 只留色相相近（±60°）或接近中性灰的
        def near(m):
            f = m.get("_f") or {}
            if f.get("sat", 0) <= 0.15:     # 灰/黑/白，跟任何颜色都不冲突
                return True
            h = f.get("hue", 0)
            diff = abs(h - main_hue)
            return min(diff, 360 - diff) <= 60
        narrowed = [m for m in members if near(m)]
        # 收窄后至少留 2 条，否则保持原样（宁可风格多，不要只剩一条）
        if len(narrowed) >= 2:
            members = narrowed

    out = dict(chosen)
    out["members"] = members
    out["size"] = len(members)
    return out


def divider_sequence(seed: int = 0, *, main_n: int = 3, alt_n: int = 1) -> list:
    """一篇里的分割线**顺序**：主用一种，偶尔换一次。

    用户定的口径（第 73 批）："一篇文章里不可能拿好几种分割线，
    最多两种到三种到顶了，四种五种就很难看。"

    所以不再是"套内取 6 条轮着换"——那等于全篇出现 6 种线。
    现在是 `[主,主,主,备]` 循环：读者看到的 80% 是同一条线，
    偶尔换的那条只用来标记"换场"（章末收束、结尾前）。

    取的是同一套（pick_divider_set 已按色相收窄到 ±18°），
    所以"主"和"备"本来就同族，不会一条金花环一条绿藤蔓。
    """
    st = pick_divider_set(seed)
    ms = st.get("members") or []
    if not ms:
        return []
    main = ms[0]
    alt = ms[1] if len(ms) > 1 else main
    seq = [main] * max(1, int(main_n))
    if alt != main and alt_n > 0:
        seq += [alt] * int(alt_n)
    return seq


def divider_set_plan(seed: int = 0, n: int = 3) -> list:
    """
    给一篇文章预先分好"第 1 条用哪张、第 2 条用哪张…"。

    这样做的好处：渲染时不再各自随机，全篇的线从一开始就定死了，
    保证从头到尾都是同一套（这是"统一"的机制保证，不是碰运气）。
    """
    st = pick_divider_set(seed)
    members = st.get("members") or []
    if not members:
        return []
    # ★ 收紧色相：聚类给的"一套"是 ±60°，但读者眼里 金(45°) 和 绿(75°) 就是两套。
    #   实测同一篇里出现"金色花环 + 绿色藤蔓"，一眼就能看出不是一套。
    #   以第一条为基准收到 ±18°，剩不到 3 条再放宽到 ±35°。
    def _hue(p):
        h = p.get("hue")
        return None if h is None or h < 0 else h

    base = _hue(members[0])
    if base is None:
        # 第一条是无彩色（hue=-1）：别把金色的塞进来，中性就一路中性到底
        neutral = [p for p in members if _hue(p) is None]
        if len(neutral) >= 3:
            members = neutral
    else:
        def _dist(a, b):                       # 色相要按圆环算：345° 离 45° 只有 60°
            d = abs(a - b) % 360
            return min(d, 360 - d)

        ranked = sorted(members, key=lambda p: _dist(_hue(p), base)
                        if _hue(p) is not None else 999)
        best = None
        for tol in (18, 35):
            tight = [p for p in ranked if _hue(p) is not None
                     and _dist(_hue(p), base) <= tol]
            if len(tight) >= 3:
                best = tight
                break
            if len(tight) >= 2 and best is None:
                best = tight
        if best:
            members = best
    # 套内均匀取 n 条（不重复，不够就循环）
    if len(members) <= n:
        return members
    step = len(members) / n
    return [members[int(i * step)] for i in range(n)]


def img_tag(p: dict, *, h: int = 0, style: str = "") -> str:
    """把素材包成 <img>。微信兼容：只用 src + style。

    第 75 批修复：原来固定用 `url_path`（本地 `/uploads/...`），
    本地浏览器靠 dev server 能取到，但**导出到公众号后这个路径不存在**
    → 显示破图图标（用户实测反馈"图片没扒下来"的真因）。
    现在优先用采集时记录的原始 mmbiz 绝对地址，只有没有原始地址时才回落本地。
    """
    dim = f"height:{h}px;" if h else ""
    src = p.get("url") or p.get("url_path") or ""
    return (f'<img src="{src}" style="{dim}display:block;'
            f'border:0;max-width:100%;{style}"/>')


if __name__ == "__main__":
    build()