# -*- coding: utf-8 -*-
"""版式编译器 · 素材层（assets）

为什么需要这一层
----------------
颜色本来可以随便改，但实际被**图片**锁死了：横幅、装饰角、光斑都是位图，
主色一改就跟图打架（蓝底配橙字）。所以"想发秋天系列就得换素材"，
而不是硬把主色改成橙。

两种解法，这一层都提供：

  1. `retint(sk, deg)` —— 给**装饰性**素材加 `filter: hue-rotate(deg)`
     照片不动（动照片会毁画质/肤色），只转装饰图与横幅 → 主色可以真正自由
  2. `replace(sk, slot_id, url)` —— 精确替换某个素材槽位（换成自己的图）

槽位识别靠"流单元"的形态：
    decor / composite（装饰网格）  → decor
    前两个 image 单元且很宽        → banner
    gallery / 其它 image           → photo（真实照片，默认不重着色）
"""

from __future__ import annotations

import copy
import re

from .style import flow_units

URL_RE = re.compile(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", re.I)
BG_IMG = re.compile(r"background-image\s*:\s*([^;]+)", re.I)


def _walk(n, path=()):
    yield path, n
    for i, c in enumerate(n.get("c") or []):
        yield from _walk(c, path + (i,))


def _has_bg_url(node) -> bool:
    return "background-image" in (node.get("s") or "")


def _bg_url(node):
    m = BG_IMG.search(node.get("s") or "")
    if not m:
        return ""
    u = URL_RE.search(m.group(1))
    return u.group(1) if u else ""


def _path_of(tree, target):
    """按对象身份找路径（槽位 id 必须能从树根解析，否则替换会改错节点）"""
    for path, n in _walk(tree):
        if n is target:
            return path
    return ()


def slots(sk) -> list:
    """列出所有素材槽位（图片 + 背景图），带角色判定

    角色判据（实测 a1 调出来的）：
      · 一个单元里 ≥3 张图且几乎没有文字、嵌套还很深 → decor（装饰网格/角标）
      · 第一个带图的单元（靠前）→ banner
      · 其余 → photo（真实照片，默认不重着色：转色相会毁肤色）
    """
    tree = sk["tree"]
    toks = sk.get("tokens") or {}
    units = flow_units(tree, toks)

    roles = []
    seen_banner = False
    for i, u in enumerate(units):
        f = u["feat"]
        kind, imgs, tlen = f["kind"], f["imgs"], f["text_len"]
        if imgs >= 3 and tlen < 12:
            roles.append("decor")
            continue
        if kind in ("decor", "composite"):
            roles.append("decor")
            continue
        if imgs and not seen_banner and i <= 6:
            seen_banner = True
            roles.append("banner")
            continue
        roles.append("photo")

    out = []
    for ui, u in enumerate(units):
        role = roles[ui]
        base = _path_of(tree, u["node"])
        for path, n in _walk(u["node"], base):
            if n["t"] == "img":
                out.append({
                    "id": "img:%s" % ".".join(map(str, path)),
                    "kind": "img",
                    "path": list(path),
                    "role": role,
                    "src": (n.get("a") or {}).get("src", ""),
                    "w": (n.get("a") or {}).get("width"),
                    "h": (n.get("a") or {}).get("height"),
                })
            elif _has_bg_url(n):
                out.append({
                    "id": "bg:%s" % ".".join(map(str, path)),
                    "kind": "bg",
                    "path": list(path),
                    "role": role,
                    "src": _bg_url(n),
                    "w": None, "h": None,
                })
    return out


def summary(sk) -> dict:
    s = slots(sk)
    by_role = {}
    for x in s:
        by_role[x["role"]] = by_role.get(x["role"], 0) + 1
    return {"total": len(s), "by_role": by_role,
            "tintable": by_role.get("decor", 0) + by_role.get("banner", 0)}


def _node_at(tree, path):
    cur = tree
    for i in path:
        kids = cur.get("c") or []
        if i >= len(kids):
            return None
        cur = kids[i]
    return cur


def _add_decl(style: str, prop: str, value: str) -> str:
    from .style import set_decl
    return set_decl(style or "", prop, value)


def unit_roles(sk) -> list:
    """按流单元判定角色（decor / banner / photo）——素材可能藏在 svg、背景图、img 里，
    所以判定必须落在**单元**上，而不是单个 <img> 上。"""
    units = flow_units(sk["tree"], sk.get("tokens") or {})
    roles, seen_banner = [], False
    for i, u in enumerate(units):
        f = u["feat"]
        imgs, tlen = f["imgs"], f["text_len"]
        has_decor_art = imgs >= 2 or (imgs >= 1 and tlen < 8) or f["kind"] in ("decor", "composite")
        if f["kind"] in ("decor", "composite") or (imgs >= 3 and tlen < 12):
            roles.append("decor")
        elif has_decor_art and not tlen and i <= 8 and not seen_banner:
            seen_banner = True
            roles.append("banner")
        elif imgs and not seen_banner and i <= 6 and tlen < 8:
            seen_banner = True
            roles.append("banner")
        elif imgs >= 3 and tlen < 12:
            roles.append("decor")
        else:
            roles.append("photo")
    return units, roles


DECOR_EXT = ("png", "gif", "webp")


def _is_decor_art(node) -> bool:
    """装饰素材判定：svg / 带背景图 / png-gif 图片

    ⚠️ 不能用"单元角色"来判：实测 a1 的顶部描边是**流容器外面的** svg 画出来的
    （路径 (0,1,12,0)，不属于任何流单元），按单元着色等于没做（像素差 0.008%）。
    真正的判别信号是素材本身：装饰件几乎都是 svg / png / gif，
    真实照片是 jpg。转 jpg 会毁肤色，所以默认跳过。
    """
    if node["t"] == "__raw":
        return True
    if node["t"] == "img":
        src = ((node.get("a") or {}).get("src") or "").lower()
        if "wx_fmt=jpeg" in src or "mmbiz_jpg" in src or src.endswith(".jpg"):
            return False
        return any(k in src for k in ("wx_fmt=png", "wx_fmt=gif", "mmbiz_png",
                                      "mmbiz_gif", ".png", ".gif"))
    return _has_bg_url(node)


def _photo_paths(sk) -> list:
    """照片所在单元的路径前缀——这些位置下的图**不许**被重着色

    为什么不能只按格式判断：实测 a2 有 4 张、a5 有 3 张**内容照片是 PNG**，
    按"png=装饰"一刀切会把它们 hue-rotate 掉，肤色直接毁。
    """
    units, roles = unit_roles(sk)
    return [_path_of(sk["tree"], u["node"]) for u, r in zip(units, roles) if r == "photo"]


def retint(sk, deg: float, include_photos: bool = False, strength: float = 1.0):
    """把装饰性素材转色相（svg / 背景图 / png-gif），照片默认不动

    这样主色可以真正自由（比如发秋天系列用橙红），而装饰件跟着走，不会冷暖对冲。
    返回 (新 skeleton, 受影响节点数)。
    """
    if abs(deg) < 1:
        return sk, 0
    out = copy.deepcopy(sk)
    filt = f"hue-rotate({deg:g}deg)"
    if strength != 1.0:
        filt += f" saturate({strength:g})"
    photo_paths = [] if include_photos else _photo_paths(sk)

    def in_photo(path) -> bool:
        return any(path[:len(p)] == p for p in photo_paths)

    n = 0
    for path, node in _walk(out["tree"]):
        if include_photos or _is_decor_art(node):
            if in_photo(path):
                continue           # 照片区不动（即使它是 png）
            node["s"] = _add_decl(node.get("s") or "", "filter", filt)
            n += 1
    return out, n


def replace(sk, slot_id: str, url: str):
    """精确替换一个素材槽位"""
    out = copy.deepcopy(sk)
    kind = slot_id.split(":", 1)[0]
    path = [int(x) for x in slot_id.split(":", 1)[1].split(".")]
    node = _node_at(out["tree"], path)
    if not node:
        return sk, False
    if kind == "img":
        node.setdefault("a", {})["src"] = url
    else:
        s = node.get("s") or ""
        s = re.sub(BG_IMG, f"background-image: url('{url}')", s)
        node["s"] = s
    return out, True


def report(sk) -> dict:
    s = slots(sk)
    return {
        "total": len(s),
        "by_role": {r: sum(1 for x in s if x["role"] == r) for r in ("banner", "decor", "photo")},
        "samples": [{"id": x["id"], "role": x["role"], "src": (x["src"] or "")[:70]} for x in s[:6]],
    }


# ---------------------------------------------------------------- 本地化 + 真实像素重着色

def _ext_of(url: str, content_type: str = "") -> str:
    u = (url or "").lower()
    for k, e in (("wx_fmt=gif", ".gif"), ("wx_fmt=png", ".png"), ("wx_fmt=jpeg", ".jpg"),
                 ("wx_fmt=jpg", ".jpg"), ("wx_fmt=webp", ".webp")):
        if k in u:
            return e
    for e in (".gif", ".png", ".jpg", ".jpeg", ".webp", ".svg"):
        if u.split("?")[0].endswith(e):
            return ".jpg" if e == ".jpeg" else e
    if "jpeg" in content_type:
        return ".jpg"
    if "png" in content_type:
        return ".png"
    return ".png"


def localize(sk, subdir: str, referer: str = "https://mp.weixin.qq.com/",
             deg: float = 0.0, only_decoration: bool = True):
    """把外链素材下载到本地，并（可选）用真实像素做色相平移

    为什么必须本地化：
      · mmbiz.qpic.cn 有防盗链，别人打开/离线时全是空白
      · CSS `filter: hue-rotate()` 是近似（旋转后饱和度会漂），照片边缘也会发脏
    真实像素平移：转 HSV → H 平移 deg/360 → 转回，只作用于装饰件（照片不动）。
    """
    import hashlib
    import io
    import os

    import httpx
    from PIL import Image

    from config import UPLOAD_DIR

    out_dir = os.path.join(UPLOAD_DIR, "style", subdir)
    os.makedirs(out_dir, exist_ok=True)
    photo_prefix = _photo_paths(sk) if only_decoration else []
    stats = {"downloaded": 0, "cached": 0, "failed": 0, "tinted": 0}

    def in_photo(path):
        return any(path[:len(p)] == p for p in photo_prefix)

    client = httpx.Client(timeout=20, trust_env=False, follow_redirects=True,
                          headers={"Referer": referer,
                                   "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    try:
        for path, node in list(_walk(sk["tree"])):
            if node["t"] == "img":
                url = (node.get("a") or {}).get("src") or ""
            elif _has_bg_url(node):
                url = _bg_url(node)
            else:
                continue
            if not url or url.startswith("/uploads/"):
                continue
            key = hashlib.md5(url.encode("utf-8", "ignore")).hexdigest()[:12]
            try:
                r = client.get(url)
                if r.status_code != 200 or not r.content:
                    stats["failed"] += 1
                    continue
                ext = _ext_of(url, r.headers.get("content-type", ""))
                name = key + ext
                fp = os.path.join(out_dir, name)
                if os.path.exists(fp):
                    stats["cached"] += 1
                else:
                    with open(fp, "wb") as f:
                        f.write(r.content)
                    stats["downloaded"] += 1

                # 装饰件做真实像素平移，输出 _tint 版本（照片跳过滤镜，保持原样）
                if deg and not in_photo(path) and ext != ".gif":
                    tname = f"{key}-h{int(deg)}{ext if ext != '.svg' else '.png'}"
                    tpath = os.path.join(out_dir, tname)
                    if not os.path.exists(tpath):
                        try:
                            im = Image.open(fp).convert("RGB")
                            h, s, v = im.convert("HSV").split()
                            h = h.point(lambda x: (x + int(deg / 360 * 255)) % 255)
                            Image.merge("HSV", (h, s, v)).convert("RGB").save(tpath)
                            stats["tinted"] += 1
                        except Exception:
                            tpath = fp
                    name = tname
                rel = f"/uploads/style/{subdir}/{name}"
                if node["t"] == "img":
                    node.setdefault("a", {})["src"] = rel
                else:
                    import re as _re
                    node["s"] = _re.sub(BG_IMG, f"background-image: url('{rel}')", node.get("s") or "")
            except Exception:
                stats["failed"] += 1
    finally:
        client.close()
    return sk, stats
