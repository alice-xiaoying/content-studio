# -*- coding: utf-8 -*-
"""内置工具集（第 77 批 P0）—— 把现有能力包成 Agent 可调用的工具。

全是薄包装，不重写业务逻辑。分四组：
  content  内容：规划/渲染/保真/审计
  quality  质量：对比度/排版/微信兼容（确定性，cost=0）
  vision   视觉：截图 + 审图（要花钱）
  editor   编辑：文章 CRUD / 块操作（破坏性的要确认）
"""
from __future__ import annotations

import asyncio
import json
import os

from services.agent_core.tools import REGISTRY, Tool
from services.agent_core import shell as SH

S = {"type": "string"}
B = {"type": "boolean"}
N = {"type": "number"}
A = {"type": "array", "items": S}


async def _build_plan(article: str, theme_id: str = "") -> str:
    """AI 出结构 JSON —— 这是要花钱的入口。必须 async：Agent 循环本身是异步的。"""
    from services import skeleton_prompt as SP
    from services.ai_service import AiService
    # 把插画目录一起给它：AI 是"看着目录点名"，不是靠关键词表猜。
    # 目录压缩过（每题材最多 12 件），全量约 2.5k 字，换掉的是"配错图"的返工。
    try:
        from services import illust_catalog as IC
        dirs = IC.brief(max_per_cat=12)
    except Exception:
        dirs = ""
    # 排版方法（第 93 批）：写作结构时就要守的十条。和 layout_rules 同源，
    # 改了阈值/做法这里自动跟着变，不会出现"文档一套、提示词另一套"。
    try:
        from services import illust_cover as _ICV
        _CP, LR = _ICV._load()
        how = LR.methods_brief()
    except Exception:
        how = ""
    user = (f"文章内容：\n{article}\n\n"
            + (f"【排版方法】写 sections 时就要守（不是渲染器的事）\n{how}\n\n" if how else "")
            + (f"【插画库目录】只能从这里点名（括号是中文注）\n{dirs}\n\n" if dirs else "")
            + "请按规则输出结构 JSON，并在 illust.picks 里点名你要的素材。")
    return await AiService.chat_deepseek(
        SP.PLAN_PROMPT, user, temperature=0.4,
        extra_params={"max_tokens": 16384}, function_name="ai_writing")


def _render(raw_plan: str, article: str = "", theme_id: str = "",
            image_urls: list | None = None) -> str:
    from services import skeleton_build as SB
    theme = {"theme_id": theme_id} if theme_id else {}
    html, rep = SB.build(raw_plan, SB.tokens_from_theme(theme),
                         article=article, theme=theme or None,
                         images=image_urls or [])
    if rep.get("error"):
        return json.dumps({"ok": False, "error": rep["error"]}, ensure_ascii=False)
    # 封面：plan.illust.picks 是 AI 从目录里点名的素材。点名了就画成一张图
    # 换掉封面区（只有一张图，塞错位置最多难看，不会把正文搞崩）。
    cover = None
    try:
        _p = json.loads(raw_plan) if isinstance(raw_plan, str) else raw_plan
        _ill = (_p or {}).get("illust") or {}
        _picks = _ill.get("picks") or []
        if _picks:
            from services import illust_cover as IC
            html, cover = IC.inject(
                html, _p.get("title") or "", picks=_picks,
                gesture=_ill.get("gesture") or "",
                domain=_ill.get("domain") or "",
                cat=_ill.get("cat") or "",
                sub=_p.get("sub") or "")
    except Exception as _e:
        cover = {"ok": False, "error": f"{type(_e).__name__}: {_e}"}
    # 排版规则体检：不阻断，只报。agent 看到 issues 自己决定要不要调
    # （字号档、行长、行高这些是渲染器定的，agent 改结构改不了它们）。
    layout = None
    try:
        from services import illust_cover as _IC
        layout = _IC.review(html)
        layout.pop("metrics", None)
    except Exception:
        pass
    return json.dumps({"ok": True, "html": html,
                       "sections": len((rep.get("plan") or {}).get("sections") or []),
                       "fidelity": (rep.get("fidelity") or {}).get("rate"),
                       "consistency": rep.get("consistency"),
                       "cover": cover, "layout": layout,
                       "bg": rep.get("bg")}, ensure_ascii=False)


def _quality(html: str) -> str:
    from services.agent_assembler import fix_contrast, wechat_compat_check
    from services import typography as TY
    h1, n1 = fix_contrast(html)
    _, n2 = fix_contrast(h1)
    h2, ty = TY.normalize(h1)
    issues = wechat_compat_check(h2)
    # 排版规则要在**字号收敛之后**跑：收敛前有 8–9 档野字号，
    # 那时候报"字阶太密"是在报渲染器的中间态，不是成品的问题。
    layout = None
    try:
        from services import illust_cover as _IC
        layout = _IC.review(h2)
        layout.pop("metrics", None)
    except Exception:
        pass
    return json.dumps({"ok": True, "html": h2,
                       "contrast_fixed": n1, "contrast_after": n2,
                       "font_sizes": ty.get("size_after"),
                       "wechat_issues": issues, "layout": layout},
                      ensure_ascii=False)


def _audit(html: str) -> str:
    from services import article_skeleton as ASK
    rep = ASK.audit_consistency(html)
    return json.dumps({"ok": True, "score": rep.get("_score"),
                       "font_styles": rep.get("_fs_styles"),
                       "color_styles": rep.get("_color_styles")},
                      ensure_ascii=False)


def _screenshot(html: str, out_dir: str = "") -> str:
    """渲染成截图，返回图片路径 —— Agent 的"眼睛"。"""
    import subprocess
    # 别写死 D:\content-studio：换机器、装到别的盘、跑发布包时这条路径不存在，
    # 截图会 100% 失败，而 screenshot 是 Agent 的强制步骤 —— 整条链路跟着断。
    _repo = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))))
    frontend = os.path.join(_repo, "frontend")
    work = out_dir or os.path.join(frontend, "..", "docs", "refs", "agent_tmp")
    os.makedirs(work, exist_ok=True)
    page = os.path.join(work, "preview.html")
    # 截图走 file://（render_slices.mjs 用真实路径加载），根绝对地址 /uploads/...
    # 在 file 协议下会指向 C:\uploads —— 图全是破的，视觉审查就成了看空框。
    # 这里把站内图片翻成本地绝对 file:// 地址再写盘。
    from config import UPLOAD_DIR
    up_uri = "file:///" + str(UPLOAD_DIR).replace("\\", "/").lstrip("/")
    html = html.replace('src="/uploads/', f'src="{up_uri}/')
    html = html.replace("src='/uploads/", f"src='{up_uri}/")
    html = html.replace('url(/uploads/', f'url({up_uri}/')
    with open(page, "w", encoding="utf-8") as f:
        f.write('<!DOCTYPE html><html><head><meta charset="utf-8">'
                '<style>body{margin:0;background:#EDEDED}'
                '#wx{width:640px;margin:0 auto;font-family:"PingFang SC",sans-serif;}'
                '</style></head><body><div id="wx">' + html +
                '</div></body></html>')
    prefix = os.path.join(work, "shot")
    r = subprocess.run(["node", os.path.join(frontend, "render_slices.mjs"),
                        page, prefix, "1500"],
                       capture_output=True, text=True, timeout=60)
    try:
        info = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return json.dumps({"ok": False, "error": r.stderr[:200]}, ensure_ascii=False)
    return json.dumps({"ok": True, "images": info.get("paths") or [],
                       "height": info.get("height")}, ensure_ascii=False)


def _list_articles() -> str:
    """列文章（只读，不花钱）。"""
    from database import SessionLocal
    from models import Article
    db = SessionLocal()
    try:
        rows = db.query(Article).filter(Article.status != "trash").limit(20).all()
        return json.dumps({"ok": True, "articles": [
            {"id": a.id, "title": a.title} for a in rows]}, ensure_ascii=False)
    finally:
        db.close()


def _unwrap_bing(url: str) -> str:
    """Bing 把结果外链包成 /ck/a?u=a1<base64url> —— 不拆包，全会被当站内链接丢掉。"""
    import base64
    from urllib.parse import parse_qs, urlparse
    try:
        if "bing.com/ck/a" not in url:
            return url
        u = (parse_qs(urlparse(url).query).get("u") or [""])[0]
        if not u.startswith("a1"):
            return url
        b = u[2:]
        b += "=" * (-len(b) % 4)
        real = base64.urlsafe_b64decode(b).decode("utf-8", "ignore")
        return real if real.startswith("http") else url
    except Exception:
        return url


def _web_search(query: str, limit: int = 5) -> str:
    """联网搜资料（第 78 批，84 批修解析）—— 抓 Bing 结果页的标题/摘要/链接。

    不依赖额外 API Key，复用项目已有的 httpx + Bing 路线（routes/scraper.py）。
    返回给 Agent 的是压缩后的文本，不是整页 HTML —— 省 token。

    第 84 批的坑：Bing 现在把**每一条结果的真实链接**都包在
    `bing.com/ck/a?u=a1<base64>` 里，旧代码把这类链接当"站内链接"过滤掉，
    于是搜索永远返回 0 条（模型以为自己查不到资料，就开始问用户要确认）。
    现在按 b_algo 结果块解析，并拆包还原真实地址。
    """
    import html as _html
    import re
    from urllib.parse import quote
    import httpx

    q = (query or "").strip()
    if not q:
        return json.dumps({"ok": False, "error": "查询为空"}, ensure_ascii=False)
    try:
        r = httpx.get(
            f"https://www.bing.com/search?q={quote(q)}&setlang=en&cc=us&count=20",
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                   "AppleWebKit/537.36 Chrome/120 Safari/537.36",
                     "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"},
            timeout=20, follow_redirects=True)
        if r.status_code != 200:
            return json.dumps({"ok": False, "error": f"搜索返回 {r.status_code}"},
                              ensure_ascii=False)
        page = r.text
    except Exception as e:
        return json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"},
                          ensure_ascii=False)

    def _txt(s: str) -> str:
        s = re.sub(r"<[^>]+>", " ", s or "")
        return re.sub(r"\s+", " ", _html.unescape(s)).strip()

    items, seen = [], set()
    # ① 按结果块切（最稳）：每条结果一个 <li class="b_algo">
    blocks = re.split(r'<li class="b_algo"', page)[1:]
    for blk in blocks:
        if len(items) >= limit:
            break
        m = re.search(r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>([\s\S]{0,300}?)</a>', blk)
        if not m:
            continue
        url = _unwrap_bing(_html.unescape(m.group(1)))
        title = _txt(m.group(2))
        if not url.startswith("http") or not title or url in seen:
            continue
        if any(x in url for x in ("bing.com", "microsoft.com/", "msn.com")):
            continue
        seen.add(url)
        p = re.search(r"<p[^>]*>([\s\S]{0,600}?)</p>", blk)
        snip = _txt(p.group(1))[:200] if p else ""
        items.append({"title": title[:120], "url": url, "snippet": snip})
    # ② 兜底：老式整页扫（Bing 又改版时才走这条）
    if not items:
        for m in re.finditer(
                r'<a[^>]+href="(https?://[^"]+)"[^>]*>([\s\S]{0,200}?)</a>', page):
            url = _unwrap_bing(_html.unescape(m.group(1)))
            title = _txt(m.group(2))
            if not title or url in seen or len(title) < 6:
                continue
            if any(x in url for x in ("bing.com", "microsoft.com", "msn.com",
                                      "go.microsoft", "windows.com")):
                continue
            seen.add(url)
            tail = re.sub(r"<[^>]+>", " ", page[m.end():m.end() + 400])
            items.append({"title": title[:120], "url": url,
                          "snippet": re.sub(r"\s+", " ", _html.unescape(tail)).strip()[:180]})
            if len(items) >= limit:
                break
    return json.dumps({"ok": True, "query": query, "count": len(items),
                       "results": items,
                       "note": "" if items else "没搜到结果：换英文/更短的关键词再试一次"},
                      ensure_ascii=False)


def _noop_answer(text: str = "") -> str:
    """answer 由循环直接截获（见 loop.py），这里只占位，保证工具可被注册/校验。"""
    return json.dumps({"ok": True}, ensure_ascii=False)


def _get_article(article_id: int, plain: bool = True) -> str:
    """读一篇文章的标题和正文（编辑器里的 content 是 HTML，默认剥成纯文本）。"""
    import re as _re
    from database import SessionLocal
    from models import Article
    db = SessionLocal()
    try:
        a = db.query(Article).filter(Article.id == int(article_id)).first()
        if not a:
            return json.dumps({"ok": False, "error": f"文章 {article_id} 不存在"},
                              ensure_ascii=False)
        content = a.content or ""
        if plain:
            content = _re.sub(r"<br\s*/?>", "\n", content)
            content = _re.sub(r"</(p|div|h\d|li|section)>", "\n", content)
            content = _re.sub(r"<[^>]+>", "", content)
            content = _re.sub(r"\n{3,}", "\n\n", content).strip()
        return json.dumps({"ok": True, "id": a.id, "title": a.title,
                           "status": a.status, "chars": len(content),
                           "content": content[:12000]}, ensure_ascii=False)
    finally:
        db.close()


def _deco_pick(category: str, hue: int = 210, n: int = 2, seed: int = 0) -> str:
    """按色相从素材库挑花纹/分隔线（只读，不花钱）。挑不满会如实返回空。"""
    from services import deco_library as DL
    cats = ("divider", "pattern", "plant", "ornament", "badge")
    cat = category if category in cats else "plant"
    try:
        items = DL.pick_by_hue(cat, int(hue), n=int(n), seed=int(seed) or 0)
    except Exception as e:
        return json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"},
                          ensure_ascii=False)
    return json.dumps({"ok": True, "category": cat, "count": len(items),
                       "items": [{"url": x.get("url_path"), "w": x.get("w"),
                                  "h": x.get("h")} for x in items],
                       "note": ("挑不满是正常的，说明该色相存货少；"
                                "不要硬凑，可改用代码画的花纹")}, ensure_ascii=False)


VISION_PROMPT = """这是一篇公众号推文的渲染截图（从上到下分屏）。请以排版审图员的角度看。
只输出 JSON：
{"issues":["最多3条，具体到哪一块（如"第一屏顶部图片是破图"）"],
 "next":{},"done":false}
注意：相邻两屏交界处被截掉一半的文字/图形是切片造成的，不算缺陷，不要报。
没有问题就 issues 为空、done 为 true。不要夸，不要重复我说过的话。"""


async def _vision_review(html: str, out_dir: str = "") -> str:
    """截图 + 视觉模型审稿 —— 一步拿到"人眼能看到的问题"（要花钱）。"""
    # _screenshot 内部是 subprocess.run(node)，最长 60s 的纯阻塞。工具是 async 的、
    # 直接被 await 在事件循环上，单 worker 下这 60s 里整个后端不响应
    # （编辑器保存超时、/api/health 挂起）。丢线程池。
    shot = json.loads(await asyncio.to_thread(_screenshot, html, out_dir))
    if not shot.get("ok"):
        return json.dumps(shot, ensure_ascii=False)
    paths = shot.get("images") or []
    if not paths:
        return json.dumps({"ok": False, "error": "没有截出图"}, ensure_ascii=False)
    from services.ai_service import AiService
    meta: dict = {}
    text = await AiService.chat_with_vision(
        system_prompt="你是严格的公众号排版审图员，只输出 JSON。",
        user_message=VISION_PROMPT, images=paths, meta=meta)
    import re as _re
    m = _re.search(r"\{[\s\S]*\}", text or "")
    try:
        obj = json.loads(m.group(0)) if m else {}
    except Exception:
        obj = {}
    if not obj:
        return json.dumps({"ok": False, "error": "视觉模型未给出有效判断",
                           "raw": (text or "")[:120], "images": paths},
                          ensure_ascii=False)
    return json.dumps({"ok": True,
                       "issues": [str(x)[:60] for x in (obj.get("issues") or [])][:3],
                       "done": bool(obj.get("done")),
                       "slices": len(paths)}, ensure_ascii=False)


async def _fetch_article(url: str, max_chars: int = 12000) -> str:
    """抓一篇网页/公众号文章的标题、正文、配图 —— 用户的"把这篇拿来排"入口。

    只做一次 GET + 正则切片，不引 readability 依赖；公众号正文在 #js_content 里，
    其余站点退化成"整页剥标签"，宁可多给一点也不报错。
    """
    import re as _re
    import html as _html
    from services.safe_url import safe_get, UnsafeURLError
    if not (url or "").startswith("http"):
        return json.dumps({"ok": False, "error": "需要一个 http(s) 链接"},
                          ensure_ascii=False)
    try:
        r = await safe_get(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                          "AppleWebKit/537.36 Chrome/120 Safari/537.36"})
        r.raise_for_status()
        page = r.text
    except UnsafeURLError as e:
        return json.dumps({"ok": False, "error": f"该地址不允许抓取：{e}"},
                          ensure_ascii=False)
    except Exception as e:
        return json.dumps({"ok": False, "error": f"抓取失败：{type(e).__name__}: {e}"},
                          ensure_ascii=False)

    # 标题：公众号 #activity-name，其它站 og:title / <title>
    title = ""
    for pat in (r'id="activity-name"[^>]*>([\s\S]{0,200}?)<',
                r'property="og:title"\s+content="([^"]{0,200})"',
                r"<title[^>]*>([\s\S]{0,200}?)</title>"):
        m = _re.search(pat, page)
        if m:
            title = _html.unescape(_re.sub(r"<[^>]+>", "", m.group(1))).strip()
            if title:
                break

    # 正文：从 js_content 起切到工具条/二维码之前；没有就整页
    body = page
    i = body.find('id="js_content"')
    if i > 0:
        body = body[i:]
        for end in ('id="js_pc_qr_code"', 'id="rich_media_tool"', "rich_media_area_extra"):
            j = body.find(end)
            if j > 200:
                body = body[:j]
    body = _re.sub(r"<(script|style)[\s\S]*?</\1>", " ", body, flags=_re.I)

    imgs = []
    for m in _re.finditer(r'<img[^>]+?(?:data-src|src)="(https?://[^"]+)"', body):
        u = _html.unescape(m.group(1))
        if u not in imgs and "qpic.cn" not in u[:8]:
            imgs.append(u)
    text = _re.sub(r"<br\s*/?>", "\n", body)
    text = _re.sub(r"</(p|div|section|h\d|li)>", "\n", text)
    text = _re.sub(r"<[^>]+>", "", text)
    text = _html.unescape(text)
    text = _re.sub(r"[ \t\u00a0]+", " ", text)
    text = _re.sub(r"\n{3,}", "\n\n", text).strip()
    return json.dumps({"ok": True, "url": url, "title": title,
                       "chars": len(text), "text": text[:int(max_chars)],
                       "images": imgs[:12],
                       "truncated": len(text) > int(max_chars)},
                      ensure_ascii=False)


def _wechat_check(html: str) -> str:
    """发公众号前的体检：会掉什么、动画还剩几个能播。

    共享的 wechat_compat_check 只查 div 包裹/style 标签/语义标签，
    真正会"发出去就变形"的几条（absolute、clip-path、gap、data URI）
    这些年在项目里踩了个遍，这里一并查出来，否则 Agent 拿着"通过"去交付。
    """
    import re as _re
    from services.agent_assembler import wechat_compat_check
    try:
        issues = list(wechat_compat_check(html) or [])
    except Exception as e:
        return json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"},
                          ensure_ascii=False)
    h = html or ""
    if _re.search(r"position\s*:\s*(absolute|fixed)", h, _re.I):
        issues.append("用了 position:absolute/fixed（微信会错位或直接掉）")
    if _re.search(r"clip-path", h, _re.I):
        issues.append("用了 clip-path（微信与编辑器会吞掉整块）")
    if _re.search(r"display\s*:\s*flex[^;\"]*;", h, _re.I) and _re.search(r"[;\"]\s*gap\s*:", h, _re.I):
        issues.append("flex 用了 gap（微信不支持，改 padding/margin）")
    if _re.search(r'(src|href)="data:', h, _re.I):
        issues.append("有 data: URI 图片（微信不显示，要换成图床地址）")
    anims = len(_re.findall(r"<animate(Transform|Motion)?\b", h, _re.I))
    if anims:
        issues.append(f"含 {anims} 个 SMIL 动画（微信可能剥掉，剥掉会停在第一帧）")
    return json.dumps({"ok": True, "issues": issues, "pass": not issues,
                       "anims": anims}, ensure_ascii=False)


def _localize_uploads(html: str) -> str:
    """把 file:///…/uploads/… 换回站内 /uploads/…（2026-12-04 验收发现）。

    截图链路会把 /uploads/ 临时改写成 file:// 绝对路径（file 协议下根地址会指错盘），
    但 Agent 有时把「看到的那份 HTML」直接交给 save_article → 文章里就存进了
    file:///D:/content-studio/data/uploads/...。微信/导出时浏览器一律拒绝加载
    （Not allowed to load local resource），图就是破的。
    """
    import re as _re
    return _re.sub(r"file:///[^\"'()\s]*?/uploads/", "/uploads/", html or "")


def _save_article(title: str, html: str, status: str = "draft") -> str:
    """把成品存进文章库（草稿），返回 id —— 让 Agent 的产出能留在产品里。"""
    from database import SessionLocal
    from models import Article
    html = _localize_uploads(html)
    if not (html or "").strip():
        return json.dumps({"ok": False, "error": "内容为空，不存"}, ensure_ascii=False)
    db = SessionLocal()
    try:
        a = Article(title=(title or "AI 生成的推文")[:250], content=html,
                    status=status if status in ("draft", "published") else "draft")
        db.add(a)
        db.commit()
        db.refresh(a)
        return json.dumps({"ok": True, "id": a.id, "title": a.title,
                           "chars": len(html)}, ensure_ascii=False)
    finally:
        db.close()


def _list_images(keyword: str = "", limit: int = 12) -> str:
    """在本地素材库里按文件名找图（配图用），返回可直接写进 HTML 的地址。"""
    from database import SessionLocal
    from models import Image
    db = SessionLocal()
    try:
        q = db.query(Image)
        if keyword:
            like = f"%{keyword}%"
            q = q.filter((Image.original_name.like(like)) | (Image.filename.like(like)))
        rows = q.order_by(Image.id.desc()).limit(max(1, min(int(limit), 30))).all()
        out = []
        for im in rows:
            fp = (im.filepath or "").replace("\\", "/")
            # 存的是相对路径就补成 /uploads/xxx，渲染层能直接用
            url = fp if fp.startswith(("http", "/")) else "/" + fp.lstrip("/")
            out.append({"id": im.id, "name": im.original_name or im.filename,
                        "url": url, "w": im.width, "h": im.height})
        return json.dumps({"ok": True, "count": len(out), "images": out},
                          ensure_ascii=False)
    finally:
        db.close()


def _wiki_image(topic: str, lang: str = "en") -> str:
    """拿某个人/某个概念的**权威首图**（维基百科条目首图，第 84 批）。

    为什么单开一个工具：web_images 搜"Riemann"能搜出一堆 19 世纪人物照，
    哪张是本人都不知道 —— 实测就这么把一张陌生人照片配成了黎曼。
    人物/名物这种"必须是本人"的图，走百科条目首图，身份跟着条目走，不会错。
    """
    import hashlib
    from urllib.parse import quote

    import httpx

    q = (topic or "").strip()
    if not q:
        return json.dumps({"ok": False, "error": "没给条目名"}, ensure_ascii=False)
    ua = {"User-Agent": "ContentStudio/2.x (article illustration; contact: local)"}
    langs = [lang] if lang in ("zh", "en") else ["zh", "en"]
    if langs == ["zh"]:
        langs = ["zh", "en"]
    tried = []
    for lg in langs:
        try:
            r = httpx.get(f"https://{lg}.wikipedia.org/api/rest_v1/page/summary/"
                          f"{quote(q.replace(' ', '_'))}",
                          headers=ua, timeout=20, follow_redirects=True)
            if r.status_code != 200:
                tried.append(f"{lg}:{r.status_code}")
                continue
            d = r.json()
            src = ((d.get("originalimage") or {}).get("source")
                   or (d.get("thumbnail") or {}).get("source") or "")
            if not src:
                tried.append(f"{lg}:无首图")
                continue
            from config import UPLOAD_DIR
            dest = os.path.join(UPLOAD_DIR, "agent", "webimg")
            os.makedirs(dest, exist_ok=True)
            img = httpx.get(src, headers=ua, timeout=25, follow_redirects=True)
            if img.status_code != 200 or len(img.content) < 5000:
                tried.append(f"{lg}:图下载失败")
                continue
            ext = "png" if ".png" in src.lower() else "jpg"
            h = hashlib.sha1(img.content).hexdigest()[:16]
            fp = os.path.join(dest, f"{h}.{ext}")
            if not os.path.isfile(fp):
                with open(fp, "wb") as f:
                    f.write(img.content)
            from PIL import Image
            with Image.open(fp) as im:
                w, hh = im.size
                im.verify()
            return json.dumps({
                "ok": True, "topic": d.get("title") or q, "lang": lg,
                "url": f"/uploads/agent/webimg/{h}.{ext}", "w": w, "h": hh,
                "ratio": round(w / hh, 2),
                "what": (d.get("description") or "")[:120],
                "extract": (d.get("extract") or "")[:220],
                "page": (d.get("content_urls") or {}).get("desktop", {}).get("page", ""),
                "note": "这是该条目首图，身份跟着条目走；正文里请按条目名写图注。",
            }, ensure_ascii=False)
        except Exception as e:
            tried.append(f"{lg}:{type(e).__name__}")
            continue
    return json.dumps({"ok": False, "error": f"没找到条目首图（{'，'.join(tried)}）",
                       "hint": ("本机可能连不上维基百科。别在这上面耗："
                                "人物照就别用了，改用 web_images('英文关键词') 找示意图"
                                "（函数图/零点图/公式排版），see_image 看过再用。")},
                      ensure_ascii=False)


def _web_images(query: str, n: int = 4, min_w: int = 500) -> str:
    """联网找配图（第 84 批）—— 搜真图、下原图、验尺寸，返回站内地址。

    用户原话："自己写文章，自己去网上找图"。以前只有 list_images（本地素材库），
    写新题时库里没对应图，Agent 只能空着。这里补上"去网上找"这条腿。

    只抓不切：原字节落盘，不裁剪不重编码（跟素材库同一条铁律）。
    拿不准版权/相关性时宁可少给 —— 返回里带 origin，方便交代图从哪来。
    """
    import hashlib
    import re
    from urllib.parse import quote, urlparse

    import httpx

    q = (query or "").strip()
    if not q:
        return json.dumps({"ok": False, "error": "查询为空"}, ensure_ascii=False)
    want = max(1, min(int(n or 4), 8))
    try:
        r = httpx.get(
            f"https://www.bing.com/images/search?q={quote(q)}&form=HDRSC2"
            "&first=1&setlang=en&cc=us",
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                   "AppleWebKit/537.36 Chrome/120 Safari/537.36"},
            timeout=25, follow_redirects=True)
        if r.status_code != 200:
            return json.dumps({"ok": False, "error": f"搜图返回 {r.status_code}"},
                              ensure_ascii=False)
        page = r.text
    except Exception as e:
        return json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"},
                          ensure_ascii=False)

    # 结果藏在 m="{&quot;murl&quot;:&quot;...&quot;}" 里；两种转义都要认
    cands, seen = [], set()
    for m in re.finditer(r'"murl":"(https?:\\?/\\?/[^"]+?)"', page):
        u = m.group(1).replace("\\/", "/")
        if u not in seen:
            seen.add(u)
            cands.append(u)
    for m in re.finditer(r'murl&quot;:&quot;(https?:.*?)&quot;', page):
        u = m.group(1).replace("\\/", "/")
        if u not in seen:
            seen.add(u)
            cands.append(u)
    if not cands:
        return json.dumps({"ok": True, "query": q, "count": 0, "images": [],
                           "note": "没搜到图（可能被拦了）；换英文关键词再试，或干脆不配图。"},
                          ensure_ascii=False)

    from config import UPLOAD_DIR
    dest = os.path.join(UPLOAD_DIR, "agent", "webimg")
    os.makedirs(dest, exist_ok=True)
    ua = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 Chrome/120 Safari/537.36"}
    try:
        from PIL import Image
    except Exception:
        return json.dumps({"ok": False, "error": "没有 PIL，无法验图"},
                          ensure_ascii=False)

    out, tried = [], 0
    for u in cands:
        if len(out) >= want or tried >= want * 4:
            break
        tried += 1
        host = urlparse(u).netloc
        try:
            resp = httpx.get(u, headers={**ua, "Referer": f"https://{host}/"},
                             timeout=20, follow_redirects=True)
            if resp.status_code != 200 or len(resp.content) < 8000:
                continue
            if len(resp.content) > 8 * 1024 * 1024:
                continue
            h = hashlib.sha1(resp.content).hexdigest()[:16]
            ct = (resp.headers.get("content-type") or "").lower()
            ext = ("png" if "png" in ct else "webp" if "webp" in ct
                   else "gif" if "gif" in ct else "jpg")
            fp = os.path.join(dest, f"{h}.{ext}")
            if not os.path.isfile(fp):
                with open(fp, "wb") as f:
                    f.write(resp.content)
            with Image.open(fp) as im:
                w, hh = im.size
                im.verify()
            if w < int(min_w) or hh < 300:
                continue
            out.append({"url": f"/uploads/agent/webimg/{h}.{ext}",
                        "w": w, "h": hh, "ratio": round(w / hh, 2),
                        "origin": u, "host": host,
                        "license_note": "网络原图，未核实版权；商用请自行确认"})
        except Exception:
            continue
    return json.dumps({"ok": True, "query": q, "count": len(out), "images": out,
                       "note": ("这些是站内地址（/uploads/...），可直接放进 image_urls。"
                                "配图前用 see_image 看一眼，确认画的就是文章讲的，"
                                "别把无关图塞进正文；宁缺毋滥。")},
                      ensure_ascii=False)


async def _see_image(url: str, question: str = "") -> str:
    """真正"看见"一张图（第 81 批）。

    以前只有 vision_review 能看图，而且必须先渲染 HTML 截图 —— 用户直接发来的
    图片助手根本没法看。这里走同一条视觉通道（chat_with_vision），
    支持 http 地址 / /uploads 相对路径 / 本地绝对路径 / data URI。
    """
    from services.ai_service import AiService
    src = (url or "").strip()
    if not src:
        return json.dumps({"ok": False, "error": "没给图片地址"}, ensure_ascii=False)
    # /uploads/... 是"站内地址"，不是文件系统路径。视觉通道按文件读，
    # 所以这里先翻成绝对路径 —— 否则它会把相对路径当不存在，图片被静默丢掉，
    # 模型只会回答"没看到图"（这个坑必须在这里堵住）。
    if src.startswith("/uploads/"):
        from config import UPLOAD_DIR
        # 先 realpath 再比前缀：`/uploads/../../backend/config.py` 这种
        # 能靠 `..` 钻出上传目录，而这条路**不经过 fsguard**（权限档、敏感
        # 名单都不管），内容会直接送进视觉 API。出了界就当"没有这张图"。
        base = os.path.realpath(str(UPLOAD_DIR))
        rel = src[len("/uploads/"):].replace("/", os.sep)
        cand = os.path.realpath(os.path.join(base, rel))
        if (cand == base or cand.startswith(base + os.sep)) and os.path.isfile(cand):
            src = cand
    q = (question or "").strip() or "描述这张图的内容；如果有文字，把关键文字读出来。"
    if not src.startswith(("http", "data:")) and not os.path.isfile(src):
        return json.dumps({"ok": False, "error": f"图片文件不存在：{src}"},
                          ensure_ascii=False)
    try:
        text = await AiService.chat_with_vision(
            "你是排版助手的眼睛。看图说话，简短、具体，不臆造没画出来的东西。",
            q, [src], function_name="layout_review", timeout=90)
    except Exception as e:
        return json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"},
                          ensure_ascii=False)
    if not text:
        return json.dumps({"ok": False,
                           "error": "视觉模型没返回内容：可能没配支持图片输入的模型"
                                    "（设置 → AI 模型 → 勾「支持图片输入」）"},
                          ensure_ascii=False)
    return json.dumps({"ok": True, "url": src, "description": text.strip()[:2000]},
                      ensure_ascii=False)


async def _doc_read(path: str, pages: str = "", question: str = "",
                    max_pages: int = 3) -> dict:
    """逐页看文档：权限 → 渲染页图 → 视觉读出来（第 83 批）。"""
    from services.agent_core import fsguard, docvision
    abs_p, err = fsguard.resolve(path, "read")
    if err:
        return {"ok": False, "error": err}
    return await docvision.read_vision(abs_p, pages=pages, max_pages=max_pages,
                                       question=question)


async def _see_doc(path: str, pages: str = "", question: str = "",
                   max_pages: int = 3) -> str:
    r = await _doc_read(path, pages=pages, question=question,
                        max_pages=max(1, min(8, int(max_pages or 3))))
    return json.dumps(r, ensure_ascii=False)


async def _read_file(path: str, start: int = 0, max_chars: int = 20000,
                     pages: str = "") -> str:
    """读正文；抽不出文字就自动改成"看页图"（跟人读扫描件一样）。"""
    from services.agent_core import fsguard
    r = fsguard.read_text(path, start=int(start or 0),
                          max_chars=int(max_chars or 20000))
    if r.get("ok"):
        out = dict(r)
        out["source"] = "text"
        if out.get("kind") in ("pdf", "docx", "pptx", "xlsx"):
            out["hint"] = "这份文件有文本层，已直接读出。要看版式/表格/图片，用 see_doc 看页图。"
        return json.dumps(out, ensure_ascii=False)
    if not r.get("need_vision"):
        return json.dumps(r, ensure_ascii=False)
    # 抽不出文字（扫描件 / 图片版 Word / 全是图的 PPT）→ 自己看页图
    v = await _doc_read(path, pages=pages, max_pages=3)
    if v.get("ok"):
        return json.dumps({
            "ok": True, "path": r.get("path") or path, "kind": v.get("kind"),
            "source": "vision", "pages_read": len(v.get("pages") or []),
            "total_pages": v.get("total"), "chars": v.get("chars"),
            "text": v.get("text"),
            "hint": ("这份文件没有文本层，我改成逐页看图读的。"
                     "页数多的话用 see_doc 指定页码继续看。"),
        }, ensure_ascii=False)
    return json.dumps({"ok": False,
                       "error": (r.get("error", "") + "；" +
                                 (v.get("error") or "").strip("；")).strip("；")},
                      ensure_ascii=False)


def _list_dir(path: str, limit: int = 60) -> str:
    from services.agent_core import fsguard
    return json.dumps(fsguard.list_dir(path, limit=int(limit or 60)),
                      ensure_ascii=False)


def _find_files(pattern: str, root: str = "", limit: int = 20) -> str:
    from services.agent_core import fsguard
    return json.dumps(fsguard.find_files(pattern, root, limit=int(limit or 20)),
                      ensure_ascii=False)


def _write_file(path: str, content: str, overwrite: bool = False) -> str:
    from services.agent_core import fsguard
    return json.dumps(fsguard.write_text(path, content, overwrite=bool(overwrite)),
                      ensure_ascii=False)


def _shot_page(url: str = "", article_id=0, width: int = 1440,
               selector: str = "", full: bool = False) -> str:
    """截"用户此刻看到的页面"（第 82 批）—— 编辑器 / 文章预览 / 设置页。

    和 screenshot 的区别：screenshot 是把一段 HTML 渲染成图（排版审查用）；
    shot_page 是打开真实站点截图，能看见图片有没有加载、布局有没有错位、
    面板有没有被裁掉 —— 这些只有"真的打开一次"才知道。
    """
    import subprocess
    import time as _t
    from config import DATA_DIR
    base = os.environ.get("CS_SELF_URL") or "http://127.0.0.1:8000"
    u = (url or "").strip()
    if not u:
        aid = str(article_id or "").strip()
        u = f"{base}/?open={aid}&sgdebug=1" if aid else base + "/"
    if not u.startswith("http"):
        return json.dumps({"ok": False, "error": "url 必须是 http(s) 地址"},
                          ensure_ascii=False)
    out = os.path.join(str(DATA_DIR), "agent_shots", _t.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(out, exist_ok=True)
    prefix = os.path.join(out, "page")
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))), "frontend", "agent_page_shot.mjs")
    try:
        r = subprocess.run(["node", script, u, prefix, str(int(width or 1440)),
                            selector or "", "1" if full else "0"],
                           capture_output=True, text=True, timeout=120)
    except Exception as e:
        return json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"},
                          ensure_ascii=False)
    line = (r.stdout or "").strip().splitlines()[-1:] or [""]
    try:
        info = json.loads(line[0])
    except Exception:
        return json.dumps({"ok": False, "error": (r.stderr or r.stdout or "")[-300:]},
                          ensure_ascii=False)
    info["url"] = u
    if info.get("ok"):
        info["next"] = "用 see_image 看这些图（url 传绝对路径）"
    return json.dumps(info, ensure_ascii=False)


async def _wechat_inspect(url: str, max_chars: int = 6000) -> str:
    """读一篇公众号的"细节"（第 82 批）：不只是正文，还有它怎么排的。

    fetch_article 给的是"标题 + 正文 + 图片"，够拿来重排；
    这个工具给的是"这篇长什么样"：作者/时间/字数/段落数/图数/视频音频/
    字号与颜色分布/结构小标题。模仿排版前先看这个。
    """
    import re as _re
    import html as _html
    import time as _t
    from services.safe_url import safe_get, UnsafeURLError
    if not (url or "").startswith("http"):
        return json.dumps({"ok": False, "error": "需要一个 http(s) 链接"},
                          ensure_ascii=False)
    try:
        r = await safe_get(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                          "AppleWebKit/537.36 Chrome/120 Safari/537.36"})
        r.raise_for_status()
        page = r.text
    except UnsafeURLError as e:
        return json.dumps({"ok": False, "error": f"该地址不允许抓取：{e}"},
                          ensure_ascii=False)
    except Exception as e:
        return json.dumps({"ok": False, "error": f"抓取失败：{type(e).__name__}: {e}"},
                          ensure_ascii=False)

    def pick(*pats):
        for p in pats:
            m = _re.search(p, page, _re.S)
            if m:
                v = _html.unescape(_re.sub(r"<[^>]+>", "", m.group(1))).strip()
                if v:
                    return v
        return ""

    title = pick(r'id="activity-name"[^>]*>([\s\S]{0,300}?)<',
                 r'property="og:title"\s+content="([^"]{0,300})"',
                 r"<title[^>]*>([\s\S]{0,300}?)</title>")
    account = pick(r'id="js_name"[^>]*>([\s\S]{0,80}?)<',
                   r'property="og:article:author"\s+content="([^"]{0,80})"')
    author = pick(r'id="js_author_name"[^>]*>([\s\S]{0,80}?)<')
    # 发布时间：新版是 var ct = "1699..."；老版有 #publish_time
    ts = 0
    m = _re.search(r'var\s+ct\s*=\s*"(\d{9,13})"', page) or \
        _re.search(r'ct\s*=\s*"(\d{9,13})"', page)
    if m:
        ts = int(m.group(1))
        if ts > 10 ** 12:
            ts //= 1000
    publish = _t.strftime("%Y-%m-%d %H:%M", _t.localtime(ts)) if ts else \
        pick(r'id="publish_time"[^>]*>([\s\S]{0,40}?)<')

    body = page
    i = body.find('id="js_content"')
    if i > 0:
        body = body[i:]
        for end in ('id="js_pc_qr_code"', 'id="rich_media_tool"', "rich_media_area_extra"):
            j = body.find(end)
            if j > 200:
                body = body[:j]
    plain = _re.sub(r"<(script|style)[\s\S]*?</\1>", " ", body, flags=_re.I)
    plain = _re.sub(r"<br\s*/?>", "\n", plain)
    plain = _re.sub(r"</(p|div|section|h\d|li|blockquote)>", "\n", plain)
    plain = _re.sub(r"<[^>]+>", "", plain)
    plain = _html.unescape(plain)
    plain = _re.sub(r"[ \t\u00a0]+", " ", plain)
    plain = _re.sub(r"\n{3,}", "\n\n", plain).strip()
    chars = len(_re.sub(r"\s", "", plain))
    paras = [x.strip() for x in plain.split("\n") if len(x.strip()) >= 12]
    imgs = []
    for m in _re.finditer(r'<img[^>]+?(?:data-src|src)="(https?://[^"]+)"', body):
        u = _html.unescape(m.group(1))
        if u not in imgs:
            imgs.append(u)
    stats = {
        "chars": chars,
        "paragraphs": len(paras),
        "images": len(imgs),
        "videos": len(_re.findall(r'class="video_iframe"|mpvideo|video_iframe', body)),
        "audio": len(_re.findall(r"\bmpvoice\b", body)),
        "tables": len(_re.findall(r"<table\b", body, _re.I)),
        "svg": len(_re.findall(r"<svg\b", body, _re.I)),
        "animations": len(_re.findall(r"<animate(Transform|Motion)?\b", body, _re.I)),
    }
    fs = {}
    for m in _re.finditer(r"font-size\s*:\s*([\d.]+)(px|em|rem)", body, _re.I):
        k = f"{m.group(1)}{m.group(2)}"
        fs[k] = fs.get(k, 0) + 1
    colors = {}
    for m in _re.finditer(r"(?:color|background(?:-color)?)\s*:\s*(#[0-9a-fA-F]{3,8})", body):
        k = m.group(1).lower()
        colors[k] = colors.get(k, 0) + 1
    # 结构：加粗短句 / 小标题，最多 8 条（模仿时知道它分了几章）
    outline = []
    for m in _re.finditer(r"<(?:strong|h1|h2|h3|b)\b[^>]*>([\s\S]{1,60}?)</(?:strong|h1|h2|h3|b)>", body, _re.I):
        t = _html.unescape(_re.sub(r"<[^>]+>", "", m.group(1))).strip()
        t = _re.sub(r"\s+", " ", t)
        if 2 <= len(t) <= 30 and t not in outline:
            outline.append(t)
        if len(outline) >= 8:
            break
    tips = []
    if stats["videos"] or stats["audio"]:
        tips.append("含视频/音频：微信正文里套 iframe，复制到编辑器会掉，需要单独插入")
    if stats["animations"]:
        tips.append(f"含 {stats['animations']} 个 SMIL 动画：微信可能剥掉，剥掉停第一帧")
    if stats["images"] and stats["paragraphs"]:
        tips.append(f"平均每 {max(1, stats['paragraphs'] // stats['images'])} 段一张图")
    if chars and len(imgs):
        tips.append(f"图文字比约 1 张 / {max(1, chars // len(imgs))} 字")
    return json.dumps({
        "ok": True, "url": url, "title": title, "account": account,
        "author": author, "publish": publish,
        "stats": stats,
        "font_sizes": sorted(fs.items(), key=lambda x: -x[1])[:6],
        "colors": sorted(colors.items(), key=lambda x: -x[1])[:6],
        "outline": outline,
        "images": imgs[:12],
        "tips": tips,
        "text": plain[:int(max_chars)],
        "truncated": len(plain) > int(max_chars),
    }, ensure_ascii=False)


# ---------------- 自升级（第 82 批）----------------
def _up_status() -> str:
    from services import selfupgrade as U
    return json.dumps(U.status(), ensure_ascii=False)


def _up_begin(label: str = "") -> str:
    from services import selfupgrade as U
    return json.dumps(U.begin(label), ensure_ascii=False)


def _up_write(path: str, content: str) -> str:
    from services import selfupgrade as U
    return json.dumps(U.put(path, content), ensure_ascii=False)


def _up_read(path: str) -> str:
    from services import selfupgrade as U
    return json.dumps(U.stage_read(path), ensure_ascii=False)


def _up_validate(build: bool = False) -> str:
    from services import selfupgrade as U
    return json.dumps(U.validate(build=bool(build)), ensure_ascii=False)


def _up_apply(force: bool = False) -> str:
    from services import selfupgrade as U
    return json.dumps(U.apply(force=bool(force)), ensure_ascii=False)


def _up_rollback(id: str = "") -> str:
    from services import selfupgrade as U
    return json.dumps(U.rollback(id), ensure_ascii=False)


def _illust_catalog(domain: str = "", cat: str = "", max_per_cat: int = 14) -> str:
    """素材目录：题材 → 物件名（带中文注）。AI 自己看目录点名。"""
    from services import illust_catalog as IC
    return json.dumps(IC.digest(domain=domain, cat=cat,
                                max_per_cat=int(max_per_cat)), ensure_ascii=False)


def _illust_cover(title: str, picks="", gesture: str = "", domain: str = "",
                  cat: str = "", sub: str = "", seed: int = 0) -> str:
    """按 AI 点名的素材画一张封面，返回 URL + 排版规则体检。"""
    from services import illust_cover as IC
    names = picks if isinstance(picks, list) else \
        [x for x in str(picks).replace("，", ",").split(",") if x.strip()]
    r = IC.cover(title, picks=names, gesture=gesture, domain=domain,
                 cat=cat, sub=sub, seed=int(seed or 0))
    return json.dumps(r, ensure_ascii=False, default=str)


def _layout_review(html: str, board: int = 640) -> str:
    """正文排版体检：24 条规则 + "该怎么改"（确定性、不花钱、可反复调）。"""
    from services import illust_cover as IC
    rep = IC.review(html, int(board or 640))
    rep.get("metrics", {}).pop("para_lens", None)     # 逐段字数，给机器看的
    return json.dumps(rep, ensure_ascii=False)


def _layout_fix(html: str, board: int = 640) -> str:
    """按规则**改稿**：段距归一、小标题上下留白、中文标点。返回新 HTML + 改了什么。"""
    from services import illust_cover as IC
    r = IC.fix(html or "", int(board or 640))
    return json.dumps(r, ensure_ascii=False)


def _bg_check(kind: str = "", title: str = "", domain: str = "",
              seed: int = 0, style: str = "", plate: str = "") -> str:
    """查一种底色合不合格（纯白有没有杂色 / 有色底是不是多色晕染 / 字压不压得住）。

    style 与 kind 二选一，style 优先：tech/edu/ink/cute/daily 决定"画风"，
    kind（white/warm/fresh/cool/blush）决定"配不配有颜色"。
    """
    from services import article_bg as AB
    return json.dumps(AB.check(kind, title, domain, int(seed or 0), style, plate),
                      ensure_ascii=False)


def register_all() -> None:
    """注册全部内置工具。重复调用是幂等的。"""
    if REGISTRY.names():
        return

    REGISTRY.add(Tool(
        "build_plan", "根据文章生成结构 JSON（不写 HTML）。用户分几段就分几章。",
        {"article": {**S, "description": "原文，可带 §N 分段"},
         "theme_id": {**S, "description": "可选皮肤 id"}},
        lambda article, theme_id="": _build_plan(article, theme_id),
        cost=0.5, group="content", timeout=300))

    REGISTRY.add(Tool(
        "render_article", "把结构 JSON 渲染成公众号 HTML，返回保真率和一致性。",
        {"raw_plan": S, "article": {**S, "description": "原文，用于保真校验"},
         "theme_id": S, "image_urls": A},
        _render, cost=0, group="content", timeout=180))

    REGISTRY.add(Tool(
        "quality_gate", "确定性出厂闸门：对比度/字号收敛/微信兼容。必做，不花钱。",
        {"html": S}, _quality, cost=0, group="quality", timeout=120))

    REGISTRY.add(Tool(
        "audit_layout", "检查排版一致性：字号档数、颜色档数、统一度评分。",
        {"html": S}, _audit, cost=0, group="quality", timeout=120))

    REGISTRY.add(Tool(
        "screenshot", "把 HTML 渲染切成多屏截图，返回图片路径供视觉审查。",
        {"html": S, "out_dir": S}, _screenshot, cost=0, group="vision", timeout=120))

    REGISTRY.add(Tool(
        "web_search", "联网搜资料。返回标题/摘要/链接的压缩结果，不给整页 HTML。",
        {"query": {**S, "description": "搜索关键词"},
         "limit": {**N, "description": "返回条数，默认 5"}},
        lambda query, limit=5: _web_search(query, int(limit)),
        cost=0, group="research", timeout=60))

    REGISTRY.add(Tool(
        "list_articles", "列出最近的文章标题和 id（只读）。",
        {}, _list_articles, cost=0, group="editor"))

    # ── 第 79 批：通用助手 + 深度手脚 ──────────────────────────
    REGISTRY.add(Tool(
        "get_article", "按 id 读一篇文章的标题和正文（默认剥成纯文本）。",
        {"article_id": {**N, "description": "文章 id"},
         "plain": {**B, "description": "是否剥 HTML，默认 true"}},
        lambda article_id, plain=True: _get_article(int(article_id), bool(plain)),
        cost=0, group="editor"))

    REGISTRY.add(Tool(
        "deco_pick", "按色相从素材库挑花纹/分隔线/植物图，返回图片地址。挑不满会如实说明。",
        {"category": {**S, "description": "divider/pattern/plant/ornament/badge"},
         "hue": {**N, "description": "主题色色相 0-360"},
         "n": {**N, "description": "要几个，默认 2"},
         "seed": {**N, "description": "同一篇用同一个 seed 保证可复现"}},
        lambda category, hue=210, n=2, seed=0: _deco_pick(
            category, int(hue), int(n), int(seed)),
        cost=0, group="editor"))

    REGISTRY.add(Tool(
        "vision_review", "截图后交给视觉模型审稿，返回最多 3 条具体问题。要花钱，别反复调。",
        {"html": S, "out_dir": S}, _vision_review, cost=0.2, group="vision",
        timeout=240))

    # ── 第 92 批：素材由 AI 点，规则由代码判 ─────────────────
    REGISTRY.add(Tool(
        "illust_catalog",
        "看插画素材目录：每个题材有哪些物件（带中文注）、几种画法、是否单色。"
        "配图前先调它，不要凭空猜库里有什么。",
        {"domain": {**S, "description": "autumn/winter/spring/summer/science/culture/business/life，可空"},
         "cat": {**S, "description": "只看某个题材，可空（看全部）"},
         "max_per_cat": {**N, "description": "每个题材最多列几件，默认 14"}},
        lambda domain="", cat="", max_per_cat=14: _illust_catalog(
            domain, cat, int(max_per_cat)),
        cost=0, group="editor"))

    REGISTRY.add(Tool(
        "illust_cover",
        "用你点名的素材画一张封面（本地绘制，不花钱），返回图片地址和排版规则体检。"
        "picks 写素材名（maple/ginkgo，或中文注），不要写颜色和位置 —— 那些由代码定。",
        {"title": {**S, "description": "封面主标题"},
         "picks": {**A, "description": "点名的素材名数组，2–6 个"},
         "gesture": {**S, "description": "ring/hero/grid/corner/shelf/hanging/drift/stack/field，可空"},
         "domain": {**S, "description": "领域 id，可空（按标题自动判）"},
         "cat": {**S, "description": "题材，可空"},
         "sub": {**S, "description": "副标题，可空"},
         "seed": {**N, "description": "同一篇用同一个 seed"}},
        lambda title, picks="", gesture="", domain="", cat="", sub="", seed=0:
            _illust_cover(title, picks, gesture, domain, cat, sub, int(seed)),
        cost=0, group="editor", timeout=90))

    REGISTRY.add(Tool(
        "layout_review",
        "排版规则体检：行长（每行字数）/行高/字阶梯/段距/对齐/颜色数/对比度。"
        "确定性，不花钱，可以反复调。",
        {"html": S, "board": {**N, "description": "正文版心宽度，默认 640"}},
        lambda html, board=640: _layout_review(html, int(board)),
        cost=0, group="quality", timeout=60))

    REGISTRY.add(Tool(
        "layout_fix",
        "按排版规则改稿（不只是检查）：正文段距归一并吸附 4px 网格、"
        "小标题上留白补到 ≥ 下留白 1.4 倍、中文句里的半角标点转全角。"
        "返回改后的 HTML 和修改清单，并重新体检。改不出来会如实说明。",
        {"html": S, "board": {**N, "description": "正文版心宽度，默认 640"}},
        lambda html, board=640: _layout_fix(html, int(board)),
        cost=0, group="quality", timeout=60))

    REGISTRY.add(Tool(
        "bg_check",
        "底色体检：纯白有没有杂色、有色底是不是真的多色晕染（色相数/明度起伏/"
        "硬边/断层）、风格手法对不对（扁平度/水痕/团数/重心）、正文压不压得住。"
        "返回可直接用的 CSS 与不合格原因。不花钱，可反复调；"
        "正式内容（新闻/通告/财报）只能是白底。",
        {"style": {**S, "description": "tech/edu/ink/cute/daily，可空；画风，优先于 kind"},
         "kind": {**S, "description": "white/warm/fresh/cool/blush，可空（按标题推）"},
         "plate": {**S, "description": "局部块：dots/lattice/grid/scan/ruled/none，可空（按风格定）"},
         "title": {**S, "description": "文章标题，用来判断场合"},
         "domain": {**S, "description": "science/culture/life/… 可空"},
         "seed": {**N, "description": "同一篇用同一个 seed，晕染位置稳定"}},
        lambda kind="", title="", domain="", seed=0, style="", plate="":
            _bg_check(kind, title, domain, int(seed), style, plate),
        cost=0, group="quality", timeout=60))

    REGISTRY.add(Tool(
        "answer", "把给人看的最终结论交出去，循环随即结束。问答/巡检类任务必调。",
        {"text": {**S, "description": "给人看的结论，短句要点式，不要 JSON"}},
        _noop_answer, cost=0, group="chat"))

    # 从零写一篇时，正文由模型自己写；长文分段交，别赌单次 token 上限。
    # 真正落盘在 loop.py 里截获（这里只占位，保证工具可注册/可校验）。
    REGISTRY.add(Tool(
        "draft", "写正文（从零写一篇时用）：一段一段交，append=true 表示接着上一段写。"
                 "写完交给 build_plan，不用再重复传正文。",
        {"text": {**S, "description": "这一段正文（纯文本，可带小标题）"},
         "append": {**B, "description": "接着上一段追加，默认 false（覆盖）"},
         "title": {**S, "description": "文章标题，第一段时给"}},
        _noop_answer, cost=0, group="chat"))

    # ── 覆盖面的最后几块：抓原创、体检、入库、配图 ────────────
    REGISTRY.add(Tool(
        "fetch_article", "抓一个网址（公众号/网页）的标题、正文和配图，用于'把这篇拿来排'。",
        {"url": {**S, "description": "http(s) 链接"},
         "max_chars": {**N, "description": "正文最多返回多少字，默认 12000"}},
        lambda url, max_chars=12000: _fetch_article(url, int(max_chars)),
        cost=0, group="research", timeout=60))

    REGISTRY.add(Tool(
        "wechat_check", "公众号发布体检：列出会掉的效果/动画、不兼容写法。",
        {"html": S}, _wechat_check, cost=0, group="quality", timeout=120))

    REGISTRY.add(Tool(
        "save_article", "把成品存进文章库（默认草稿），返回文章 id。",
        {"title": S, "html": S,
         "status": {**S, "description": "draft（默认）或 published"}},
        lambda title, html, status="draft": _save_article(title, html, status),
        cost=0, group="editor", timeout=60))

    REGISTRY.add(Tool(
        "list_images", "在本地素材库里按文件名找图，返回可直接写进 HTML 的地址。",
        {"keyword": {**S, "description": "文件名关键词，可空"},
         "limit": {**N, "description": "返回条数，默认 12"}},
        lambda keyword="", limit=12: _list_images(keyword, int(limit)),
        cost=0, group="editor"))

    REGISTRY.add(Tool(
        "web_images", "联网找真图（本地素材库没有时用）。下载原图、验过尺寸，"
                      "返回站内地址，可直接放进 render_article 的 image_urls。",
        {"query": {**S, "description": "搜图关键词；中文搜不到就换英文"},
         "n": {**N, "description": "要几张，默认 4，最多 8"},
         "min_w": {**N, "description": "最小宽度，默认 500"}},
        lambda query, n=4, min_w=500: _web_images(query, int(n), int(min_w)),
        cost=0, group="editor", timeout=90))

    REGISTRY.add(Tool(
        "wiki_image", "取某个条目（人/概念/事物）的维基百科首图 —— 人物肖像、名物"
                      "这种必须是本人的图走它，身份不会认错。",
        {"topic": {**S, "description": "条目名，英文全名最准，如 Bernhard Riemann"},
         "lang": {**S, "description": "zh 或 en，默认 en"}},
        lambda topic, lang="en": _wiki_image(topic, lang),
        cost=0, group="editor", timeout=60))

    # ── 第 81 批：看图 + 读写电脑文件（用户明确要"手脚"）────────
    REGISTRY.add(Tool(
        "see_image", "看一张图片的内容（用户发来的图、素材图、截图都行）。"
                     "想知道图里画了什么/写了什么字就调它，不要凭空猜。",
        {"url": {**S, "description": "图片地址：/uploads/... 或 http 或本地绝对路径"},
         "question": {**S, "description": "想问什么，可空"}},
        _see_image, cost=0.05, group="vision", timeout=120))

    REGISTRY.add(Tool(
        "list_dir", "列一个文件夹里有什么（只读）。路径不在可读范围会明确报错。",
        {"path": {**S, "description": "文件夹绝对路径，如 D:\\资料"},
         "limit": {**N, "description": "最多几条，默认 60"}},
        lambda path, limit=60: _list_dir(path, int(limit)),
        cost=0, group="files", timeout=30))

    REGISTRY.add(Tool(
        "read_file", "读电脑上的文件正文：文本、Word(.docx)、PDF、Excel(.xlsx)、PPT(.pptx) 都行；"
                     "大文件用 start 分段读。**扫描件/图片版会自动改成看页图**，不用另外操作。",
        {"path": {**S, "description": "文件绝对路径"},
         "start": {**N, "description": "从第几个字符开始，默认 0"},
         "max_chars": {**N, "description": "最多读多少字，默认 20000"},
         "pages": {**S, "description": "自动看图时读哪几页，如 1-3；空=前 3 页"}},
        _read_file,
        cost=0, group="files", timeout=240))

    REGISTRY.add(Tool(
        "see_doc", "像人一样逐页看文档：Word/PPT/Excel 先转成页面图，再由视觉读出来，"
                   "返回文字（含表格）。扫描件、图文混排、复杂表格、要看版式时用它。"
                   "一页一次视觉调用，默认最多 3 页，别一次要 10 页。",
        {"path": {**S, "description": "文件绝对路径"},
         "pages": {**S, "description": "页码，如 1-3 / 2,5；空=前几页"},
         "question": {**S, "description": "想重点看什么（如\"把这张表读出来\"），可空"},
         "max_pages": {**N, "description": "最多看几页，默认 3，上限 8"}},
        _see_doc, cost=0.06, group="files", timeout=420))

    REGISTRY.add(Tool(
        "find_files", "按文件名关键词或 *.md 这样的模式找文件（最多 3 层，只读）。",
        {"pattern": {**S, "description": "关键词或 *.md"},
         "root": {**S, "description": "从哪个文件夹找，默认沙箱目录"},
         "limit": {**N, "description": "最多几条，默认 20"}},
        lambda pattern, root="", limit=20: _find_files(
            pattern, root, int(limit)),
        cost=0, group="files", timeout=40))

    REGISTRY.add(Tool(
        "write_file", "把内容写成电脑上的文件（只允许写授权目录，覆盖前自动 .bak 备份）。"
                      "默认只写 data/agent_workspace；要写别处请让用户去设置里加目录。",
        {"path": {**S, "description": "目标文件绝对路径"},
         "content": {**S, "description": "完整文件内容"},
         "overwrite": {**B, "description": "文件已存在时是否覆盖，默认 false"}},
        lambda path, content, overwrite=False: _write_file(
            path, content, bool(overwrite)),
        cost=0, group="files", timeout=30))

    # ── 第 82 批：看真实页面 / 读公众号细节 / 自升级 ──────────
    REGISTRY.add(Tool(
        "shot_page", "截用户此刻看到的页面（编辑器/文章/设置页），返回图片路径。"
                     "要判断页面有没有错位、图有没有加载，就先截这张，再用 see_image 看。",
        {"url": {**S, "description": "要截的地址，空=工作室首页；一般给 article_id 即可"},
         "article_id": {**N, "description": "要打开的文章 id，可空"},
         "width": {**N, "description": "视口宽度，默认 1440"},
         "selector": {**S, "description": "只截某个元素（如 #wx），可空"},
         "full": {**B, "description": "是否整页截图，默认 false（只截一屏）"}},
        lambda url="", article_id=0, width=1440, selector="", full=False: _shot_page(
            url, article_id, int(width), selector, bool(full)),
        cost=0, group="vision", timeout=150))

    REGISTRY.add(Tool(
        "wechat_inspect", "读一篇公众号的细节：标题/作者/时间/字数/段落数/图数/视频音频/"
                          "字号与颜色分布/结构小标题。模仿排版前先看这个。",
        {"url": {**S, "description": "公众号文章链接"},
         "max_chars": {**N, "description": "正文最多返回多少字，默认 6000"}},
        lambda url, max_chars=6000: _wechat_inspect(url, int(max_chars)),
        cost=0, group="research", timeout=60))

    REGISTRY.add(Tool(
        "upgrade_status", "看自升级状态：当前版本、暂存文件、待重启的升级、可回滚的快照。",
        {}, _up_status, cost=0, group="admin", timeout=20))

    REGISTRY.add(Tool(
        "upgrade_begin", "开始一次自升级（只写暂存，不动线上）。用户明确要求改代码时才用。",
        {"label": {**S, "description": "这次升级做什么，一句话"}},
        lambda label="": _up_begin(label), cost=0, group="admin", timeout=20))

    REGISTRY.add(Tool(
        "upgrade_write", "把改好的文件写进升级暂存区（只允许 backend/、frontend/src/、VERSION.txt）。",
        {"path": {**S, "description": "仓库相对路径，如 backend/services/x.py"},
         "content": {**S, "description": "完整文件内容"}},
        lambda path, content: _up_write(path, content),
        cost=0, group="admin", timeout=30))

    REGISTRY.add(Tool(
        "upgrade_read", "读一个文件（暂存优先，没有就读线上），改代码前先读。",
        {"path": {**S, "description": "仓库相对路径"}},
        lambda path: _up_read(path), cost=0, group="admin", timeout=30))

    REGISTRY.add(Tool(
        "upgrade_validate", "校验暂存：Python 编译 / JS 语法 / 可选前端构建。没过不许 apply。",
        {"build": {**B, "description": "改了前端是否顺带跑一次构建，默认 false（慢）"}},
        lambda build=False: _up_validate(bool(build)),
        cost=0, group="admin", timeout=480))

    REGISTRY.add(Tool(
        "upgrade_apply", "校验通过后落盘：先快照再覆盖，挂启动哨兵；起不来会自动回滚。",
        {"force": {**B, "description": "跳过校验直接落盘（只在明确知道原因时用）"}},
        lambda force=False: _up_apply(bool(force)),
        cost=0, group="admin", timeout=120))

    REGISTRY.add(Tool(
        "upgrade_rollback", "回滚到某次升级前的快照（空=最近一次），代码还原后需重启。",
        {"id": {**S, "description": "快照 id，空=最近一次"}},
        lambda id="": _up_rollback(id), cost=0, group="admin", timeout=60))

    # ── 第 100 批：真的动手（执行命令 / 跑脚本 / 起服务 / 查环境）────────
    # 用户明确要"所有 Agent 都有的基础能力"：不能只会读文件和写字，
    # 要能装插件、配路径、启 ComfyUI、查端口。安全边界在 shell.py：
    # 三档权限（off/ask/auto）+ 危险命令硬拦 + 超时收进程树。
    REGISTRY.add(Tool(
        "run_command",
        "在这台电脑上执行一条命令（Windows 默认 cmd，也可 shell=powershell/bash）。"
        "装插件、git clone、启动脚本、查端口、看目录都用它。"
        "只读命令（dir / git status / pip list / nvidia-smi）可直接跑；"
        "会修改系统的命令在「逐条确认」档会返回 need_confirm，须先取得用户同意。"
        "命令输出只回头尾，完整日志在返回的 log 路径里。",
        {"command": {**S, "description": "完整命令行，如 pip install -r requirements.txt"},
         "cwd": {**S, "description": "工作目录绝对路径，默认项目根目录"},
         "timeout": {**N, "description": "超时秒数，默认 120，上限 900"},
         "shell": {**S, "description": "cmd / powershell / bash，默认按系统"},
         "confirm": {**B, "description": "用户已明确同意时才传 true"}},
        lambda command, cwd="", timeout=120, shell="", confirm=False:
            SH.run_command(command, cwd, int(timeout), shell, bool(confirm)),
        cost=0, group="exec", timeout=0, cache=False))

    REGISTRY.add(Tool(
        "run_python",
        "跑一段 Python 代码（默认用项目 .venv）。算数、验 import、清洗数据、"
        "调库都行。要跑别的环境（比如秋叶 ComfyUI）就显式给 python 解释器路径。",
        {"code": {**S, "description": "完整 Python 源码"},
         "cwd": {**S, "description": "工作目录，默认项目根目录"},
         "python": {**S, "description": "解释器路径，默认项目 venv 的 python"},
         "timeout": {**N, "description": "超时秒数，默认 120"},
         "confirm": {**B, "description": "用户已明确同意时才传 true"}},
        lambda code, cwd="", python="", timeout=120, confirm=False:
            SH.run_python(code, cwd, int(timeout), bool(confirm), python),
        cost=0, group="exec", timeout=0, cache=False))

    REGISTRY.add(Tool(
        "pip_install",
        "安装 Python 包（默认装进项目 venv，也可指定别的 python）。"
        "国内网络慢就传 index_url 走镜像（如 https://pypi.tuna.tsinghua.edu.cn/simple）。"
        "返回 pip 输出的头尾；装完最好再用 run_python 验一次 import。",
        {"packages": {"type": "array", "items": S,
                      "description": "包名数组，如 [\"requests\", \"pillow\"]"},
         "python": {**S, "description": "装到哪个解释器，默认项目 venv"},
         "index_url": {**S, "description": "镜像地址，可空"},
         "upgrade": {**B, "description": "是否加 --upgrade"},
         "timeout": {**N, "description": "超时秒数，默认 600"},
         "confirm": {**B, "description": "用户已明确同意时才传 true"}},
        lambda packages, python="", index_url="", upgrade=False,
               timeout=600, confirm=False:
            SH.pip_install(packages, python, index_url, bool(upgrade),
                           int(timeout), bool(confirm)),
        cost=0, group="exec", timeout=0, cache=False))

    REGISTRY.add(Tool(
        "start_process",
        "启动一个常驻服务（ComfyUI、dev server、本地 API），立刻返回进程 id 和日志路径。"
        "不要用 run_command 起常驻服务 —— 它会一直等不到结束。"
        "起来后会先等 wait 秒，若秒退会直接给你日志里的报错。",
        {"command": {**S, "description": "启动命令，如 python main.py --lowvram"},
         "cwd": {**S, "description": "服务所在目录（绝对路径）"},
         "shell": {**S, "description": "cmd / powershell / bash，默认按系统"},
         "wait": {**N, "description": "启动后等几秒看有没有秒退，默认 3"},
         "confirm": {**B, "description": "用户已明确同意时才传 true"}},
        lambda command, cwd="", shell="", wait=3, confirm=False:
            SH.start_process(command, cwd, float(wait), bool(confirm), shell),
        cost=0, group="exec", timeout=90, cache=False))

    REGISTRY.add(Tool(
        "list_processes", "列出助手起过的服务：id、pid、是否还活着、日志路径。",
        {}, SH.list_processes, cost=0, group="exec", timeout=20, cache=False, ttl=2))

    REGISTRY.add(Tool(
        "process_output", "看某个常驻服务的日志尾部（排错先看它）。",
        {"id": {**S, "description": "start_process 返回的进程 id，如 p1"},
         "tail": {**N, "description": "看最后多少字，默认 4000"}},
        lambda id, tail=4000: SH.process_output(id, int(tail)),
        cost=0, group="exec", timeout=20, cache=False))

    REGISTRY.add(Tool(
        "stop_process", "停掉助手起过的服务（连子进程一起收）。",
        {"id": {**S, "description": "进程 id，如 p1"},
         "confirm": {**B, "description": "用户已明确同意时才传 true"}},
        lambda id, confirm=False: SH.stop_process(id, bool(confirm)),
        cost=0, group="exec", timeout=60, cache=False))

    REGISTRY.add(Tool(
        "check_port", "查本机端口通不通（ComfyUI 8188、工作室 8000）。服务起没起先看这个。",
        {"port": {**N, "description": "端口号"},
         "host": {**S, "description": "默认 127.0.0.1"}},
        lambda port, host="127.0.0.1": SH.check_port(int(port), host),
        cost=0, group="exec", timeout=15, cache=False, ttl=3))

    REGISTRY.add(Tool(
        "sysinfo", "看这台机器的环境：系统/CPU/Python/项目解释器/显卡/git/node/磁盘/"
                   "ComfyUI 指针。配环境前先调它，别猜。",
        {}, SH.sysinfo, cost=0, group="exec", timeout=60, cache=False, ttl=60))

    REGISTRY.add(Tool(
        "open_url", "用系统默认浏览器打开一个地址（看 ComfyUI 界面、本地服务）。",
        {"url": {**S, "description": "http/https 地址"}},
        lambda url: SH.open_url(url), cost=0, group="exec", timeout=20, cache=False))

    REGISTRY.add(Tool(
        "http_request", "调一个 HTTP 接口（验本地服务、查 API、看返回）。"
                        "GET 直接执行；POST/PUT/DELETE 在「逐条确认」档须先取得用户同意。",
        {"url": {**S, "description": "完整地址"},
         "method": {**S, "description": "GET/POST/PUT/PATCH/DELETE，默认 GET"},
         "headers": {"type": "object", "description": "请求头，可空"},
         "body": {**S, "description": "原始请求体，可空"},
         "json_body": {"type": "object", "description": "JSON 请求体，可空"},
         "timeout": {**N, "description": "超时秒数，默认 20"},
         "confirm": {**B, "description": "用户已明确同意时才传 true"}},
        lambda url, method="GET", headers=None, body="", json_body=None,
               timeout=20, confirm=False:
            SH.http_request(url, method, headers, body, json_body,
                            int(timeout), bool(confirm)),
        cost=0, group="exec", timeout=150, cache=False))

    REGISTRY.add(Tool(
        "get_time", "看今天的日期、时间和星期（写文章引时间前先核准）。",
        {}, SH.get_time, cost=0, group="exec", timeout=5, cache=False, ttl=30))


register_all()
