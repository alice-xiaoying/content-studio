# -*- coding: utf-8 -*-
"""
内容匠中转：从公众号链接导入文章
流程：前端给 URL → 调内容匠 fetch-article（http://127.0.0.1:3001）拿解析后的 HTML
      → 处理图片（下载到本地 / 失败走代理，杜绝防盗链 403 裂图）→ 返回 { title, html }
"""
import asyncio
import html
import os
import re
import time
import urllib.parse
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

from services.image_service import ImageService
from services.safe_url import UnsafeURLError, safe_basename, safe_get, is_wechat_url

router = APIRouter(prefix="/api/contentcraft", tags=["contentcraft"])

# 内容匠服务地址（npm run dev，端口 3001）
CONTENTCRAFT_URL = "http://127.0.0.1:3001"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
REFERER = "https://mp.weixin.qq.com/"
# 手机微信 UA：直接抓 mp.weixin.qq.com 原文（内容匠的 HTML 是视觉还原的二手结构，嵌套被拆碎）
WX_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.49"
EXT_MAP = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif", "image/webp": ".webp"}

# 图片代理内存缓存（url → (media_type, bytes, ts)）
_proxy_cache = {}
_PROXY_TTL = 60 * 60  # 1 小时


def normalize_img_url(src: str) -> str:
    """协议相对（//mmbiz...）补 https；非 http(s) 返回 ''"""
    s = (src or "").strip()
    if s.startswith("//"):
        return "https:" + s
    if s.startswith("http://") or s.startswith("https://"):
        return s
    return ""


@router.get("/proxy-image")
async def proxy_image(url: str):
    """图片代理：下载外链图片返回字节流（解决微信图床防盗链 403），带内存缓存。

    休整批 A1（P0 SSRF）：原来只校验 http(s) 前缀，恶意文章里的图片 URL 可把本端点
    当任意 URL 取回器探测内网（8188/3001/9899…）。现走 safe_url.safe_get：
    预检（协议白名单+IP 公网校验）+ follow_redirects=False 手工重定向循环（每跳复检）。
    """
    norm = normalize_img_url(url)
    if not norm:
        raise HTTPException(400, "无效图片 URL")
    hit = _proxy_cache.get(norm)
    if hit and time.time() - hit[2] < _PROXY_TTL:
        return Response(content=hit[1], media_type=hit[0])
    try:
        resp = await safe_get(norm, headers={"User-Agent": UA, "Referer": REFERER})
        resp.raise_for_status()
        ct = resp.headers.get("content-type", "image/jpeg")
        if not ct.startswith("image/"):
            raise HTTPException(400, f"非图片响应: {ct}")
        _proxy_cache[norm] = (ct, resp.content, time.time())
        if len(_proxy_cache) > 200:
            _proxy_cache.clear()
        return Response(content=resp.content, media_type=ct)
    except UnsafeURLError as e:
        raise HTTPException(400, f"图片 URL 未通过安全校验：{e}")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, f"图片代理失败: {e}")


async def download_one(sem: asyncio.Semaphore, norm: str):
    """下载单张外链图片到本地，返回本地 URL；失败返回 None。

    休整批 A1（P0 SSRF）：不再复用外部 client（其 follow_redirects 由调用方配置、
    无拦截点），统一走 safe_get（预检 + 手工重定向循环，每跳复检）。
    """
    async with sem:
        try:
            resp = await safe_get(norm, headers={"User-Agent": UA, "Referer": REFERER})
            resp.raise_for_status()
            ct = resp.headers.get("content-type", "")
            if not ct.startswith("image/"):
                return None
            ext = EXT_MAP.get(ct, ".jpg")
            # A1 连带（DSH 指出）：文件名原样取自 URL 字面量，清洗防路径穿越
            name = safe_basename(norm)
            if not name.lower().endswith((".jpg", ".png", ".gif", ".webp")):
                name += ext
            info = ImageService.save_upload(resp.content, name)
            return f"/uploads/{info['filename']}"
        except Exception as e:
            # 调试日志：下载失败原因
            try:
                with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_dl_debug.log"), "a", encoding="utf-8") as f:
                    f.write(f"{type(e).__name__}: {e} | {norm[:100]}\n")
            except Exception:
                pass
            return None


# 内容匠代理 URL 前缀（插件把图片替换成自己的代理；相对路径或带 127.0.0.1:3001  origin）
_CC_PROXY_RE = re.compile(r'^(?:https?://127\.0\.0\.1:3001)?/api/proxy-image\?url=([^&"\']+)', re.I)


def unwrap_cc_proxy(u: str) -> str:
    """内容匠代理 URL → 解出内层真实图片 URL；非代理 URL 原样返回。

    休整批 A2：替代原来只认 `src="..."` 两种写法的还原正则——那两条漏
    CSS `url("..")/url('..')/url(..)/url(&quot;..&quot;)` 背景图变体。
    现在下载前统一过这里（src/背景图/实体引号全覆盖，因为提取正则已把外层
    引号剥掉，这里只认前缀）。url= 值到 & 前截断：内容匠代理的 width 等参数
    不属于微信 URL（HTML 里的 &amp; 未反转义时 & 同样在截断位）。
    """
    m = _CC_PROXY_RE.match((u or "").strip())
    if m:
        return urllib.parse.unquote(m.group(1))
    return u


class ImportRequest(BaseModel):
    url: str


async def fetch_wechat_raw(url: str):
    """直接抓取微信原文 HTML（原始 js_content 结构，原汁原味），返回 (title, content)"""
    url = (url or '').strip()
    # 纵深防御（第29批会审补）：调用方已用 is_wechat_url 判过，但这里也过 safe_get ——
    # 万一将来有别的调用点直接传 URL，也不会变成内网探测器。
    resp = await safe_get(url, headers={"User-Agent": WX_UA})
    resp.raise_for_status()
    html = resp.text
    # 提取 js_content（微信正文容器，后面紧跟 <script）
    m = re.search(r'<div[^>]*id="js_content"[^>]*>(.*?)</div>\s*<script', html, re.S)
    if not m:
        m = re.search(r'<div[^>]*id="js_content"[^>]*>(.*)', html, re.S)
    if not m or len(m.group(1).strip()) < 50:
        raise RuntimeError("未提取到文章正文（可能需要验证或链接已失效）")
    content = m.group(1)
    # 标题
    tm = re.search(r'<h1[^>]*class="rich_media_title"[^>]*>(.*?)</h1>', html, re.S)
    if not tm:
        tm = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
    title = re.sub(r'<[^>]+>', '', tm.group(1)).strip() if tm else "微信文章"
    # 整体背景：js_content 容器 style 背景 → 否则正文第一个 section（全文容器）背景
    background = ""
    js_tag = re.search(r'<div[^>]*id="js_content"[^>]*>', html)
    if js_tag:
        bg = re.search(r'background(?:-color)?\s*:\s*[^;"]+', js_tag.group(0), re.I)
        if bg and 'transparent' not in bg.group(0) and 'none' not in bg.group(0):
            background = bg.group(0).split(':', 1)[1].strip()
    if not background:
        first_sec = re.search(r'<section[^>]*background[^>]*>', content)
        if first_sec:
            bg = re.search(r'background(?:-color)?\s*:\s*[^;"]+', first_sec.group(0), re.I)
            if bg and 'transparent' not in bg.group(0) and 'none' not in bg.group(0):
                background = bg.group(0).split(':', 1)[1].strip()
    return title, content, background


@router.post("/import")
async def import_article(req: ImportRequest):
    url = (req.url or "").strip()
    if not url.startswith("http://") and not url.startswith("https://"):
        raise HTTPException(400, "链接无效，请输入 http(s) 开头的公众号文章链接")

    # 1) 微信链接：优先直接抓原文（原始嵌套结构，比内容匠的视觉还原版更适合转积木）
    #    休整批 A1（SSRF）：原来用域名子串匹配判断微信链接，
    #    `http://mp.weixin.qq.com.evil.com/` 这类攻击域名会误入直抓分支（后端直连攻击者主机）。
    #    改 hostname 精确匹配（含子域）。
    title = None
    content = None
    background = ""
    # 会审补（2026-10-25）：判断收口到 services.safe_url.is_wechat_url —— 全仓唯一实现，
    # 避免"contentcraft 精确 / library 子串"这种分叉（子串会让 mp.weixin.qq.com.evil.com 命中）。
    if is_wechat_url(url):
        try:
            title, content, background = await fetch_wechat_raw(url)
        except Exception:
            content = None  # 降级内容匠

    # 2) 降级/非微信链接：调内容匠抓取解析
    if content is None:
        try:
            async with httpx.AsyncClient(timeout=45, follow_redirects=True) as client:
                resp = await client.get(f"{CONTENTCRAFT_URL}/api/fetch-article", params={"url": url})
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as e:
            raise HTTPException(502, f"内容匠服务不可用（请先启动内容匠: cd 目录 && npm run dev）：{e}")
        if "error" in data:
            raise HTTPException(502, f"内容匠解析失败: {data['error']}")
        title = data.get("title") or "导入文章"
        content = data.get("content") or ""

    # 2) 图片处理：优先 data-src（微信懒加载，真实 URL 在 data-src，img 无 src 属性）
    #    + CSS 背景图（background/background-image: url(...)）→ 解代理包装 → 归一化 → 并发下载
    #    （休整批 A2：内容匠代理的还原从"两条 src 正则"改为下载前统一 unwrap_cc_proxy，
    #      CSS url(..)/实体引号变体不再漏网）
    data_srcs = re.findall(r'<img\b[^>]*?\bdata-src\s*=\s*["\']([^"\']+)["\']', content, re.I)
    plain_srcs = re.findall(r'<img\b[^>]*?\bsrc\s*=\s*["\']([^"\']+)["\']', content, re.I)
    bg_urls = re.findall(r'background(?:-image)?\s*:\s*url\((?:&quot;|["\'])?(.*?)(?:&quot;|["\'])?\)', content, re.I)
    srcs = data_srcs + [s for s in plain_srcs if s not in data_srcs] + [s for s in bg_urls if s not in data_srcs and s not in plain_srcs]
    unique = list(dict.fromkeys(srcs))  # 去重保序
    sem = asyncio.Semaphore(5)
    downloaded = 0
    proxied = 0
    local_map = {}  # 原始 URL → 本地/代理 URL
    try:
        for raw in unique:
            # A2：先解内容匠代理包装再归一化；&amp;/&quot; 等实体反转义
            norm = normalize_img_url(html.unescape(unwrap_cc_proxy(raw)))
            if not norm:
                continue
            local = await download_one(sem, norm)
            if local:
                new_src = local
                downloaded += 1
            else:
                # 下载失败 → 走图片代理（前端加载时后端转取，防 403）
                new_src = f"/api/contentcraft/proxy-image?url={urllib.parse.quote(norm, safe='')}"
                proxied += 1
            local_map[raw] = new_src
    except Exception:
        pass

    # 替换：data-src img 重建（微信懒加载 img 无 src，必须把 data-src 转成 src 才显示）
    def rebuild_img(m):
        tag = m.group(0)
        ds = m.group(1)
        local = local_map.get(ds)
        if not local:
            return tag
        # 删占位 src（负向后行：不碰 data-src 里的 src）
        tag = re.sub(r'(?<![\-\w])src\s*=\s*["\'][^"\']*["\']', '', tag)
        # data-src → src=本地
        return tag.replace(f'data-src="{ds}"', f'src="{local}"')
    content = re.sub(r'<img\b[^>]*?\bdata-src="([^"]+)"[^>]*>', rebuild_img, content)
    # 普通 src 替换（无 data-src 的图）
    for raw, new_src in local_map.items():
        content = content.replace(f'src="{raw}"', f'src="{new_src}"').replace(f"src='{raw}'", f"src='{new_src}'")
        # CSS 背景图替换（url("...") / url('...') / url(...) / url(&quot;...&quot;) 实体引号 四种写法）
        content = content.replace(f'url("{raw}")', f'url("{new_src}")').replace(f"url('{raw}')", f"url('{new_src}')").replace(f'url({raw})', f'url({new_src})').replace(f'url(&quot;{raw}&quot;)', f'url(&quot;{new_src}&quot;)')

    return {
        "title": title,
        "html": content,
        "background": background or "",
        "images": {"total": len(unique), "downloaded": downloaded, "proxied": proxied},
    }
