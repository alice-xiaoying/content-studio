# -*- coding: utf-8 -*-
"""
公众号装饰素材采集器（只抓，不切）
==================================

用户的明确要求（第 61 批）：
  "这些个小图片一般来说都是整个的，而不是你要动刀去切的。
   你只需要把它们抓取下来就可以。"

所以本模块**绝不做任何裁剪**：
  - 不 crop、不 trim、不改尺寸、不重绘
  - 原样下载 → 校验能解码 → 原字节存盘 → 记元数据

为什么不做裁剪：
  素材在公众号后台里本来就是设计师导出的完整小图（带留白边距，
  那留白是设计的一部分）。裁掉留白反而破坏它的视觉节奏。
  之前那版用了 getbbox() 裁透明边，是错的，已移除。

判据只看"这张图是什么"，不看"能不能改"：
  - 排除 1px 占位符、1080 宽联版长条、照片
  - 记录真实像素与透明率，供后续按需挑选
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.request

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "docs", "refs", "gzh", "raw")
LIB = os.path.join(ROOT, "data", "uploads", "deco", "collected")
INDEX = os.path.join(ROOT, "docs", "refs", "gzh", "parts_index.json")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
HEAD = {"User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,image/*,*/*",
        "Referer": "https://mp.weixin.qq.com/"}

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

EXCLUDE = re.compile(
    r"(qrcode|qr_code|avatar|headimg|reward|zan_|赞赏|"
    r"gzh_qr|follow_|guide_|share_|cover_)", re.I)


def get(url, timeout=30, binary=False):
    req = urllib.request.Request(url, headers=HEAD)
    with opener.open(req, timeout=timeout) as r:
        data = r.read()
    return data if binary else data.decode("utf-8", "ignore")


# ────────────────────────────────────────────────
# 1. 从文章里找所有素材 URL
# ────────────────────────────────────────────────

def extract_assets(html: str):
    """返回 [(url, hint)]。hint 仅作格式提示，不用于取舍。"""
    i = html.find("js_content")
    body = html[i:] if i > 0 else html

    out = []
    for m in re.finditer(r"<img\b[^>]*>", body, re.I):
        t = m.group(0)
        src = re.search(r'data-src="([^"]+)"', t) or re.search(r'src="([^"]+)"', t)
        if not src:
            continue
        u = src.group(1)
        if not u.startswith("http") or EXCLUDE.search(u):
            continue
        if not re.search(r"(mmbiz|mmecoa)\.qpic\.cn", u):
            continue
        out.append((u, "img"))
    for m in re.finditer(r'url\("?(https?://[^")]+qpic\.cn[^")]*)"?\)', body):
        u = m.group(1)
        if not EXCLUDE.search(u):
            out.append((u, "bg"))

    seen, res = set(), []
    for u, h in out:
        k = u.split("?")[0]
        if k in seen:
            continue
        seen.add(k)
        res.append((u, h))
    return res


# ────────────────────────────────────────────────
# 2. 只做"体检"，不动内容
# ────────────────────────────────────────────────

def probe(path: str):
    """返回 (格式, w, h, 透明率, 平均亮度)。只读。"""
    try:
        im = Image.open(path)
        fmt = (im.format or "").lower()
        im = im.convert("RGBA")
    except Exception:
        return None
    w, h = im.size
    px = im.load()
    step = max(1, min(w, h) // 60)
    n = tr = 0
    lum = 0.0
    for y in range(0, h, step):
        for x in range(0, w, step):
            r, g, b, a = px[x, y]
            n += 1
            if a < 30:
                tr += 1
            else:
                lum += (r * 299 + g * 587 + b * 114) / 1000
    return fmt, w, h, tr / max(1, n), (lum / max(1, n - tr) if n > tr else 0.0)


def why_reject(w, h):
    """只排除明显不是素材的。返回原因或 None。"""
    if w < 8 or h < 8:
        return "太小(占位符)"
    if w > 1400 or h > 1400:
        return "太大(联版/照片)"
    # 1080 宽的超长条 = 整页被切片，不是零件
    if w >= 1000 and h / max(1, w) > 3:
        return "联版长条"
    if h >= 1000 and w / max(1, h) > 3:
        return "联版长条"
    return None


# ────────────────────────────────────────────────
# 3. 主流程
# ────────────────────────────────────────────────

def process_article(url: str, art_id: str | None = None, verbose=True):
    os.makedirs(RAW, exist_ok=True)
    os.makedirs(LIB, exist_ok=True)
    art_id = art_id or hashlib.md5(url.encode()).hexdigest()[:8]

    try:
        html = get(url)
    except Exception as e:
        return {"url": url, "error": f"{type(e).__name__}: {e}", "parts": []}

    title = ""
    m = re.search(r'property="og:title"\s+content="([^"]+)"', html)
    if m:
        title = m.group(1)

    assets = extract_assets(html)
    if verbose:
        print(f"\n[{art_id}] {title[:44] or '(无标题)'}  候选素材 {len(assets)}")

    kept, rejected = [], {}
    for i, (u, hint) in enumerate(assets):
        low = u.lower()
        if "_svg" in low or low.endswith(".svg"):
            ext = "svg"
        elif "_png" in low or low.endswith(".png"):
            ext = "png"
        elif "_gif" in low or low.endswith(".gif"):
            ext = "gif"
        else:
            ext = "jpg"

        fn = f"{art_id}_{i:03d}.{ext}"
        raw_p = os.path.join(RAW, fn)
        if not os.path.exists(raw_p):
            try:
                open(raw_p, "wb").write(get(u, binary=True))
            except Exception:
                rejected["下载失败"] = rejected.get("下载失败", 0) + 1
                continue

        if ext == "svg":
            if b"<svg" not in open(raw_p, "rb").read(400):
                rejected["伪装svg"] = rejected.get("伪装svg", 0) + 1
                continue
            dst = os.path.join(LIB, fn)
            if not os.path.exists(dst):
                open(dst, "wb").write(open(raw_p, "rb").read())
            kept.append({"file": fn, "kind": "svg", "w": 0, "h": 0,
                         "trans": 1.0, "lum": 0, "bytes": os.path.getsize(dst),
                         "url": u, "art": art_id, "art_title": title[:60]})
            if verbose:
                print(f"    [{i:03d}] svg   {os.path.getsize(dst)//1024:4d}KB → 收")
            continue

        info = probe(raw_p)
        if not info:
            rejected["无法解码"] = rejected.get("无法解码", 0) + 1
            continue
        fmt, w, h, trans, lum = info
        why = why_reject(w, h)
        if why:
            rejected[why] = rejected.get(why, 0) + 1
            continue

        # ★ 原样复制：不裁剪、不缩放、不重编码
        dst = os.path.join(LIB, fn)
        if not os.path.exists(dst):
            open(dst, "wb").write(open(raw_p, "rb").read())
        kept.append({"file": fn, "kind": fmt, "w": w, "h": h,
                     "trans": round(trans, 3), "lum": round(lum),
                     "bytes": os.path.getsize(dst),
                     "url": u, "art": art_id, "art_title": title[:60]})
        if verbose:
            print(f"    [{i:03d}] {fmt:4s} {w:4d}x{h:<4d} 透明{trans*100:3.0f}% "
                  f"{os.path.getsize(dst)//1024:4d}KB → 收")

    if verbose and rejected:
        print(f"  排除: {rejected}")
    return {"url": url, "title": title, "parts": kept, "rejected": rejected}


def main():
    args = sys.argv[1:]
    urls = []
    if args and args[0] == "--file":
        for line in open(args[1], encoding="utf-8"):
            u = line.strip()
            if u.startswith("http"):
                urls.append(u)
    elif args and args[0] == "--url":
        urls = [args[1]]
    else:
        print("用法: --file urls.txt | --url <url>")
        return

    old = json.load(open(INDEX, encoding="utf-8")) if os.path.exists(INDEX) else []
    done = {x.get("art") for x in old}

    new = []
    for u in urls:
        aid = hashlib.md5(u.encode()).hexdigest()[:8]
        if aid in done:
            print(f"跳过已采集 {aid}")
            continue
        r = process_article(u, aid)
        new.extend(r.get("parts") or [])
        time.sleep(0.8)

    json.dump(old + new, open(INDEX, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(f"\n新增 {len(new)}；库内共 {len(old)+len(new)} → {LIB}")


if __name__ == "__main__":
    main()