# -*- coding: utf-8 -*-
"""矢量素材采集（第 86 批）—— 从开放图标库拉真矢量，落到本地素材库

为什么要接外部库
----------------
用户 2026-11-30："网页版的 AI 说有些网站可以直接调，有免费 API……你可以先去
网上调取或者搜集一波，或者看看 GitHub 上有没有矢量插画库。"

手画的图形（`deco_glyph.py` 28 枚）再怎么写，数量上不去；要做到"花纹非常多、
复杂一个数量级"，只能接现成的矢量库。

三条渠道都实测过（2026-11-30，本机）
------------------------------------
  raw.githubusercontent.com   SSL CERTIFICATE_VERIFY_FAILED     ✗
  cdn.jsdelivr.net            SSL UNEXPECTED_EOF                ✗
  api.github.com              SSL CERTIFICATE_VERIFY_FAILED     ✗
  upload.wikimedia.org        403（无 UA）                       ✗
  api.iconify.design          图标单件 200；**/collection 429**（retry-after 3309s）  △
  registry.npmmirror.com      **全部 200**                      ✓

所以主通道走**国内 npm 镜像**：`@iconify-json/<set>` 包里就是一个 `icons.json`，
包含该集全部图标（名字 + path 体 + 宽高）与 `info.json`（作者 / 许可 / 来源）。
一次下载拿到整集，不用接口、不限流、还能离线复跑。

为什么是这几个集
----------------
  game-icons  4134 件  CC BY 3.0   唯一"有装饰画感"的集（枫叶/橡叶/月桂冠/麦穗/雪花…）
  tabler      6630 件  MIT         线条干净，做结构件（框/角/箭头/书签）
  lucide      2000+ 件 ISC         同上，风格略圆润
  ph          9000+ 件 MIT         同上，粗细档多
  mdi         7400 件  Apache-2.0  符号最全（图表/商务/记号）
  pepicons     428 件  CC BY 4.0   手绘感，配手账/信笺

CC-BY 的两套（game-icons / pepicons）**必须署名**：manifest 里逐件记
`need_credit`，用到它们的文章末尾会自动带一行素材署名（可关）。

产物
----
  data/deco_svg/_src/<prefix>.tgz      原始包（离线复跑用）
  data/deco_svg/<prefix>/<name>.svg    规范化单件（只留 viewBox）
  data/deco_svg/manifest.json          清单：分类 / 集 / 许可 / 作者 / 是否需署名
"""
from __future__ import annotations

import io
import json
import os
import re
import tarfile

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "data", "deco_svg")
SRC = os.path.join(ROOT, "_src")
MANIFEST = os.path.join(ROOT, "manifest.json")
NPM = "https://registry.npmmirror.com/@iconify-json"

SETS = {
    "game-icons": {"license": "CC BY 3.0", "by": "GameIcons",
                   "site": "https://game-icons.net", "credit": True},
    "tabler": {"license": "MIT", "by": "Paweł Kuna",
               "site": "https://tabler.io/icons", "credit": False},
    "lucide": {"license": "ISC", "by": "Lucide",
               "site": "https://lucide.dev", "credit": False},
    "ph": {"license": "MIT", "by": "Phosphor Icons",
           "site": "https://phosphoricons.com", "credit": False},
    "mdi": {"license": "Apache 2.0", "by": "Pictogrammers",
            "site": "https://pictogrammers.com/library/mdi", "credit": False},
    "pepicons": {"license": "CC BY 4.0", "by": "CyCraft",
                 "site": "https://pepicons.com", "credit": True},
}

# 关键词 → 分类。名字（去 -1/-2/outline 后缀）命中即算。
CATS = {
    "autumn": ("秋", ["maple", "oak", "oak-leaf", "acorn", "chestnut", "wheat",
                      "leaf", "fallen-leaf", "pumpkin", "mushroom", "branch",
                      "clover", "tree"]),
    "winter": ("冬", ["snow", "snowflake", "icicle", "frost", "pine", "tree-pine",
                      "evergreen", "moon", "star", "fire", "mountain"]),
    "spring": ("春", ["cherry", "blossom", "tulip", "rose", "sprout", "seedling",
                      "butterfly", "flower", "lotus", "plant"]),
    "summer": ("夏", ["sun", "wave", "palm", "coral", "shell", "beach", "water",
                      "fish", "cloud"]),
    "botanical": ("草木", ["fern", "bamboo", "vine", "cactus", "herb", "tree",
                           "wreath", "laurel", "flourish", "sprig", "grass"]),
    "frame": ("框", ["frame", "corner", "border", "divider", "bracket", "crop",
                     "square", "scan", "focus"]),
    "stationery": ("文具", ["paperclip", "tape", "stamp", "pin", "envelope",
                            "feather", "quill", "scroll", "bookmark", "clip",
                            "pencil", "notebook", "pen"]),
    "tech": ("科技", ["circuit", "chip", "atom", "molecule", "hexagon", "gear",
                      "cpu", "network", "binary", "terminal", "code", "radar"]),
    "business": ("商务", ["chart", "arrow-up", "target", "coin", "trophy", "medal",
                          "briefcase", "graph", "trending", "flag", "scale"]),
    "culture": ("人文", ["yin-yang", "cloud", "mountain", "lantern", "pagoda",
                         "dragon", "crown", "laurel", "temples"]),
    "mark": ("记号", ["sparkle", "star", "asterisk", "dot", "diamond", "burst",
                      "spark", "plus", "circle-dashed", "line"]),
    "celebration": ("庆典", ["gift", "cake", "balloon", "confetti", "party",
                             "award", "ribbon", "banner", "trophy", "firework"]),
    "education": ("学识", ["book", "graduation", "brain", "lightbulb", "flask",
                           "microscope", "pencil", "school", "certificate"]),
    "travel": ("行旅", ["map", "compass", "luggage", "plane", "camera", "globe",
                        "tent", "binoculars", "signpost"]),
    "weather": ("天气", ["cloud", "rain", "wind", "rainbow", "lightning", "sunrise",
                         "sunset", "fog", "thermometer", "umbrella"]),
}

MAX_PER_CAT = 18          # 每类最多留几件（同名最多 2 种画法）
_TIMEOUT = 120
_TAIL = re.compile(r"[-_](\d+|outline|alt|filled|bold|duotone|thin|light|"
                   r"regular|sharp|round|fill|stroke|outlined)$")
# 这些是"状态变体"（禁用/划线/报错），不是花纹，进库只会拖后腿
_JUNK = re.compile(r"(^|[-_])(off|slash|x|cancel|remove|delete|error|alert|"
                   r"warning|disabled|filled-box)$")


# ── 取整集 ────────────────────────────────────────────

def _download(prefix: str) -> str:
    """下整集 tgz 到本地（有就复用）。返回路径。"""
    import httpx
    os.makedirs(SRC, exist_ok=True)
    p = os.path.join(SRC, f"{prefix}.tgz")
    if os.path.isfile(p) and os.path.getsize(p) > 20000:
        return p
    meta = httpx.get(f"{NPM}/{prefix}", timeout=40, follow_redirects=True).json()
    ver = meta["dist-tags"]["latest"]
    tar_url = meta["versions"][ver]["dist"]["tarball"]
    r = httpx.get(tar_url, timeout=_TIMEOUT, follow_redirects=True)
    r.raise_for_status()
    with open(p, "wb") as f:
        f.write(r.content)
    return p


def load_set(prefix: str) -> dict:
    """返回 {icons, width, height, info}；整包读进内存（tabler ~6600 条）。"""
    p = _download(prefix)
    tf = tarfile.open(p)
    try:
        d = json.load(tf.extractfile("package/icons.json"))
        try:
            info = json.load(tf.extractfile("package/info.json"))
        except Exception:
            info = {}
    finally:
        tf.close()
    return {"icons": d.get("icons") or {}, "aliases": d.get("aliases") or {},
            "width": d.get("width") or 24, "height": d.get("height") or 24,
            "info": info}


def _base(name: str) -> str:
    n = name.lower()
    for _ in range(3):
        n = _TAIL.sub("", n)
    return n


def pick(names, cat: str) -> list:
    """按关键词挑件，短名优先（maple-leaf 优于 maple-leaf-11）。"""
    kws = CATS[cat][1]
    hit = []
    for n in names:
        if _JUNK.search(n.lower()):
            continue
        b = _base(n)
        for k in kws:
            if b == k:
                hit.append((0, len(n), n))
                break
            if k in b:
                hit.append((1, len(b), n))
                break
    hit.sort()
    return [n for _a, _b, n in hit[:MAX_PER_CAT * 4]]


def norm(ic: dict, dw: float, dh: float) -> str:
    w = ic.get("width") or dw or 24
    h = ic.get("height") or dh or 24
    body = ic.get("body") or ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {h:g}">'
            f'{body}</svg>')


# ── 主流程 ────────────────────────────────────────────

def build(limit: int = MAX_PER_CAT, verbose: bool = True) -> dict:
    os.makedirs(ROOT, exist_ok=True)
    man = {}
    if os.path.isfile(MANIFEST):
        try:
            man = json.load(open(MANIFEST, encoding="utf-8")).get("items") or {}
        except Exception:
            man = {}

    # 全局挑件（两遍）：先只读名录定清单，再按集取图形落盘。
    # 规则：同类同名（base）最多留 2 种画法 —— 一种实心插画（game-icons）、
    # 一种线条（tabler/lucide/ph/mdi）。再多就是重复，不是多样。
    PRI = ["game-icons", "tabler", "lucide", "ph", "mdi", "pepicons"]
    names_by = {}
    for prefix in PRI:
        if prefix not in SETS:
            continue
        try:
            s = load_set(prefix)
        except Exception as e:
            if verbose:
                print(f"[skip] {prefix}: {type(e).__name__} {e}")
            continue
        names_by[prefix] = sorted(s["icons"])
        if verbose:
            print(f"[load] {prefix}: {len(names_by[prefix])} 件")

    # 配额：插画集（game-icons）占一半，其余线条集分摊 —— 不然第一顺位
    # 会把整类占满，出来全是"实心小图"，又没有轻线条，反倒单调。
    QUOTA = {"game-icons": max(4, limit // 2), "tabler": 3, "lucide": 2,
             "ph": 2, "mdi": 2, "pepicons": 2}
    # 配额：插画集（game-icons）占一半，其余线条集分摊 —— 不然第一顺位
    # 会把整类占满，出来全是"实心小图"，又没有轻线条，反倒单调。
    QUOTA = {"game-icons": max(4, limit // 2), "tabler": 3, "lucide": 2,
             "ph": 2, "mdi": 2, "pepicons": 2}
    chosen: dict[str, dict[str, list]] = {}
    for cat in CATS:
        seen = {}
        for prefix in PRI:
            quota = QUOTA.get(prefix, 2)
            took = 0
            for name in pick(names_by.get(prefix, []), cat):
                if took >= quota:
                    break
                bn = _base(name)
                if seen.get(bn, 0) >= 2:
                    continue
                seen[bn] = seen.get(bn, 0) + 1
                chosen.setdefault(prefix, {}).setdefault(cat, []).append(name)
                took += 1

    total = 0
    for prefix, bycat in chosen.items():
        s = load_set(prefix)
        d = os.path.join(ROOT, prefix)
        os.makedirs(d, exist_ok=True)
        meta = SETS[prefix]
        info = s["info"] or {}
        lic = (info.get("license") or {}) if isinstance(info, dict) else {}
        for cat, arr in bycat.items():
            for name in arr:
                ic = s["icons"].get(name)
                if not ic:
                    continue
                key = f"{prefix}:{name}"
                p = os.path.join(d, f"{name}.svg")
                if not os.path.isfile(p):
                    with open(p, "w", encoding="utf-8") as f:
                        f.write(norm(ic, s["width"], s["height"]))
                    total += 1
                if key not in man:
                    man[key] = {
                        "key": key, "prefix": prefix, "name": name,
                        "base": _base(name), "cat": cat,
                        "cat_label": CATS[cat][0],
                        "file": f"{prefix}/{name}.svg",
                        "w": ic.get("width") or s["width"],
                        "h": ic.get("height") or s["height"],
                        "license": meta["license"],
                        "spdx": lic.get("spdx") or "",
                        "author": meta["by"],
                        "need_credit": meta["credit"],
                        "source": meta["site"],
                    }
        if verbose:
            print(f"[ok] {prefix}: +{total} 件")

    json.dump({"_note": "由 deco_fetch.py 采集；版权归各集作者，许可见 items[*].license",
               "items": man}, open(MANIFEST, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    if verbose:
        print(f"[done] 共 {len(man)} 件 → {ROOT}")
    return man


def stat() -> dict:
    if not os.path.isfile(MANIFEST):
        return {"total": 0, "by_cat": {}, "by_prefix": {}, "credit": 0}
    items = json.load(open(MANIFEST, encoding="utf-8")).get("items") or {}
    by_cat, by_pre, credit = {}, {}, 0
    for it in items.values():
        by_cat[it["cat"]] = by_cat.get(it["cat"], 0) + 1
        by_pre[it["prefix"]] = by_pre.get(it["prefix"], 0) + 1
        credit += 1 if it.get("need_credit") else 0
    return {"total": len(items), "by_cat": by_cat, "by_prefix": by_pre,
            "credit": credit}


if __name__ == "__main__":
    import sys
    if "--stat" in sys.argv:
        print(json.dumps(stat(), ensure_ascii=False, indent=2))
    else:
        build()
        print(json.dumps(stat(), ensure_ascii=False, indent=2))
