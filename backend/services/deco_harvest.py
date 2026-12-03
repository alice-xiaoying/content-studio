# -*- coding: utf-8 -*-
"""
链接发现器（第 68 批）
======================

用户的思路（原话）：
  "先找到一些个网页儿，就比如说先拿到一些推文的链接，再从链接入手，
   而不是直接去扒原网页的内容，重点是先拿到链接，然后从链接入手再去深化一下。"

所以本模块**只做一件事：把链接池扩起来**，不碰正文、不碰图片。
图片由 `deco_collect.py` 负责，分类由 `deco_library.py` 负责。

## 核心发现（2026-11-29 实测）

微信文章的 HTML 里若带"合集"，会暴露 `album_id`（19 位数字）。
拿到 `(biz, album_id)` 后，这个接口**不需要微信登录态**就能返回整个合集的文章列表：

    GET https://mp.weixin.qq.com/mp/appmsgalbum
        ?__biz=<biz>&action=getalbum&album_id=<album_id>&count=20&f=json

返回 `getalbum_resp.article_list[]`，每条带 `url / title / create_time / msgid / itemidx`。
翻页用 `begin_msgid=<最后一条msgid>&begin_itemidx=<最后一条itemidx>`，
`continue_flag=1` 表示还有下一页。

⚠️ 三个坑（都已踩过）：
  1. `album_id` 是 **19 位**，正则写成 `\\d{10,18}` 会被截断 → 接口返回 ret=10004。
     正确写法 `\\d{15,25}`。
  2. `__biz` 里的 `==` **不要** URL 编码，服务端认原样的 base64。
  3. `publictag`（话题页）需要 session，`profile_ext`（历史消息）会弹验证页，
     两条路都走不通 —— 只有 appmsgalbum 是开的。

## 用法

    python -m backend.services.deco_harvest --init     # 把已有 txt 灌进链接池
    python -m backend.services.deco_harvest --walk     # 扫种子 → 展开合集 → 扩充链接池
    python -m backend.services.deco_harvest --stat     # 看池子多大
    python -m backend.services.deco_harvest --feed     # 输出待采集的链接（给 deco_collect）
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.services.deco_collect import get   # noqa: E402

HERE = os.path.join(ROOT, "docs", "refs", "gzh")
POOL = os.path.join(HERE, "link_pool.json")

# 只认 http(s) 的微信文章；`#rd` 尾巴留着不影响
RE_ART = re.compile(r"^https?://mp\.weixin\.qq\.com/s[/?]")

# ★ 19 位，绝不能截断
RE_ALBUM = re.compile(r"""album_id['"]?\s*[:=]\s*['"]?(\d{15,25})""")

# 文章里自带的合集链接（含 biz），比裸 album_id 更有用
RE_ALBUM_LINK = re.compile(
    r"appmsgalbum\?(?:amp;)?__biz=([A-Za-z0-9=+/]+).{0,80}?album_id=(\d{15,25})")

RE_TITLE = re.compile(r'property="og:title"\s+content="([^"]+)"')
RE_BIZ = re.compile(r"__biz=([A-Za-z0-9=+/]+)")

ALBUM_API = ("https://mp.weixin.qq.com/mp/appmsgalbum"
             "?__biz={biz}&action=getalbum&album_id={aid}&count=20&f=json")


# ────────────────────────────────────────────────
# 池子
# ────────────────────────────────────────────────

def load_pool() -> dict:
    if os.path.exists(POOL):
        return json.load(open(POOL, encoding="utf-8"))
    return {"updated": "", "items": {}, "albums": {}}


def save_pool(p: dict):
    p["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    json.dump(p, open(POOL, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def norm(u: str) -> str:
    """去掉 #rd / 尾部空白，统一 http→https，便于去重。"""
    u = u.strip().split("#")[0]
    u = u.replace("http://mp.weixin.qq.com", "https://mp.weixin.qq.com")
    return u


def add(p: dict, url: str, **meta) -> bool:
    """加一条链接。返回是否为新链接。"""
    u = norm(url)
    if not RE_ART.match(u):
        return False
    it = p["items"].get(u)
    if it:
        # 已有：补齐空字段，不改 state
        for k, v in meta.items():
            if v and not it.get(k):
                it[k] = v
        return False
    p["items"][u] = {"src": "", "title": "", "ts": 0, "biz": "",
                     "state": "new", **meta}
    return True


def biz_of(u: str) -> str:
    m = RE_BIZ.search(u)
    return m.group(1) if m else ""


# ────────────────────────────────────────────────
# 合集展开
# ────────────────────────────────────────────────

def album_articles(biz: str, album_id: str, *, max_pages: int = 10,
                   delay: float = 1.0, verbose: bool = True):
    """
    把一个合集里的文章全拉出来（只读 JSON，不下载正文）。
    返回 (articles, info)。articles = [{url,title,ts,msgid,itemidx}]
    """
    arts, info = [], {}
    begin_mid, begin_idx = "", ""
    for page in range(max_pages):
        api = ALBUM_API.format(biz=biz, aid=album_id)
        if begin_mid:
            api += f"&begin_msgid={begin_mid}&begin_itemidx={begin_idx}"
        try:
            raw = get(api, timeout=25)
        except Exception as e:
            if verbose:
                print(f"      ! 请求失败 {type(e).__name__}")
            break
        try:
            d = json.loads(raw)
        except Exception:
            break
        ret = (d.get("base_resp") or {}).get("ret")
        if ret != 0:
            if verbose:
                print(f"      ! ret={ret}（album_id 可能不对）")
            break
        r = d.get("getalbum_resp") or {}
        if not info:
            info = r.get("base_info") or {}
        batch = r.get("article_list") or []
        if not batch:
            break
        for a in batch:
            # ⚠️ 少数合集返回的 article_list 是字符串（url 或空串），不是对象。
            #    实测（2026-11-29）：遇到就先当链接用，拿不到标题也不影响采图。
            if not isinstance(a, dict):
                if isinstance(a, str) and RE_ART.match(norm(a)):
                    arts.append({"url": norm(a), "title": "", "ts": 0,
                                 "msgid": "", "itemidx": "1"})
                continue
            arts.append({"url": norm(a.get("url", "")),
                         "title": a.get("title", ""),
                         "ts": int(a.get("create_time") or 0),
                         "msgid": a.get("msgid", ""),
                         "itemidx": a.get("itemidx", "1")})
        if str(r.get("continue_flag")) != "1":
            break
        # 翻页锚点：以「最后一条有效文章」为准，避免 batch[-1] 是字符串
        tail = [a for a in arts if a.get("msgid")]
        if not tail:
            break
        begin_mid, begin_idx = tail[-1]["msgid"], tail[-1]["itemidx"] or "1"
        time.sleep(delay)
    return arts, info


def scan_albums(html: str):
    """从一篇文章 HTML 里扫出 (biz, album_id)。"""
    out = []
    for biz, aid in RE_ALBUM_LINK.findall(html):
        out.append((biz, aid))
    if not out:
        # 退路：只有 album_id 没有 biz，就用文章自己的 biz
        m = RE_BIZ.search(html)
        if m:
            for aid in RE_ALBUM.findall(html):
                out.append((m.group(1), aid))
    # 去重保序
    seen, res = set(), []
    for x in out:
        if x not in seen:
            seen.add(x)
            res.append(x)
    return res


# ────────────────────────────────────────────────
# 主流程
# ────────────────────────────────────────────────

def init_from_files(*names) -> int:
    p = load_pool()
    n = 0
    for fn in names:
        path = os.path.join(HERE, fn)
        if not os.path.exists(path):
            continue
        for line in open(path, encoding="utf-8"):
            if add(p, line, src=f"file:{fn}", state="new"):
                n += 1
    save_pool(p)
    return n


def walk(*, rounds: int = 1, max_seed: int = 40, max_albums: int = 30,
         delay: float = 1.2, verbose: bool = True) -> dict:
    """
    扫种子（抓正文只为拿 album_id）→ 展开合集 → 新链接回灌。
    自动跳过已扫描的种子，可反复跑。
    """
    p = load_pool()
    stat = {"seeds": 0, "albums_new": 0, "albums_done": 0, "links_new": 0}

    for rd in range(rounds):
        todo = [u for u, it in p["items"].items() if it.get("state") == "new"]
        todo = todo[:max_seed]
        if not todo:
            break
        if verbose:
            print(f"\n── 第 {rd + 1} 轮：扫 {len(todo)} 篇种子 ──")

        for u in todo:
            it = p["items"][u]
            try:
                html = get(u, timeout=30)
            except Exception as e:
                it["state"] = "fail"
                if verbose:
                    print(f"  × {norm(u)[-24:]} {type(e).__name__}")
                continue
            if "环境异常" in html[:4000] or len(html) < 20000:
                it["state"] = "blocked"
                if verbose:
                    print(f"  × {norm(u)[-24:]} 被拦（验证页）")
                continue

            m = RE_TITLE.search(html)
            if m and not it.get("title"):
                it["title"] = m.group(1)
            it["biz"] = it.get("biz") or biz_of(html) or biz_of(u)
            it["state"] = "scanned"
            stat["seeds"] += 1

            albums = scan_albums(html)
            if verbose and albums:
                print(f"  · {it['title'][:26] or norm(u)[-16:]}  合集 {len(albums)}")

            for biz, aid in albums:
                key = f"{biz}:{aid}"
                if key in p["albums"] and p["albums"][key].get("done"):
                    continue
                if stat["albums_done"] >= max_albums:
                    break
                arts, info = album_articles(biz, aid, delay=delay, verbose=verbose)
                p["albums"][key] = {
                    "biz": biz, "album_id": aid, "done": True,
                    "name": info.get("title", ""), "nickname": info.get("nickname", ""),
                    "count": len(arts), "checked": time.strftime("%Y-%m-%d %H:%M"),
                }
                stat["albums_done"] += 1
                n_new = 0
                for a in arts:
                    if add(p, a["url"], src=f"album:{info.get('nickname') or biz}",
                           title=a["title"], ts=a["ts"]):
                        n_new += 1
                stat["links_new"] += n_new
                if verbose:
                    print(f"      合集「{info.get('title','')[:18]}」"
                          f" {len(arts)} 篇（新增 {n_new}）"
                          f" @{info.get('nickname','')}")
            time.sleep(delay)

        save_pool(p)

    save_pool(p)
    return stat


def stat() -> dict:
    p = load_pool()
    items = p["items"]
    by_state, by_src = {}, {}
    for it in items.values():
        by_state[it.get("state", "?")] = by_state.get(it.get("state", "?"), 0) + 1
        s = (it.get("src") or "").split(":")[0] or "?"
        by_src[s] = by_src.get(s, 0) + 1
    return {"links": len(items), "state": by_state, "src": by_src,
            "albums": len(p["albums"]),
            "articles_in_albums": sum(a.get("count", 0) for a in p["albums"].values())}


def feed(*, only_new: bool = True, limit: int = 0):
    """输出待采集链接（一行一条），直接喂给 deco_collect --file。"""
    p = load_pool()
    out = [u for u, it in p["items"].items()
           if (not only_new or it.get("state") in ("new", "scanned"))
           and it.get("state") != "blocked"]
    out.sort(key=lambda u: -(p["items"][u].get("ts") or 0))
    if limit:
        out = out[:limit]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", action="store_true", help="把已有 txt 灌进池子")
    ap.add_argument("--walk", action="store_true", help="扫种子并展开合集")
    ap.add_argument("--stat", action="store_true", help="统计")
    ap.add_argument("--feed", action="store_true", help="列出待采集链接")
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--max-seed", type=int, default=40)
    ap.add_argument("--max-albums", type=int, default=30)
    ap.add_argument("--delay", type=float, default=1.2)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()

    if a.init:
        n = init_from_files("urls.txt", "czfh_urls.txt", "batch2_urls.txt")
        print(f"新增种子 {n}")
    if a.walk:
        s = walk(rounds=a.rounds, max_seed=a.max_seed,
                 max_albums=a.max_albums, delay=a.delay)
        print("\n结果:", json.dumps(s, ensure_ascii=False))
    if a.feed:
        us = feed(limit=a.limit)
        print("\n".join(us))
        print(f"# 共 {len(us)} 条", file=sys.stderr)
    if a.stat or not any([a.init, a.walk, a.feed]):
        print(json.dumps(stat(), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
