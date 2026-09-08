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

import httpx
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

from services.image_service import ImageService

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
    """图片代理：下载外链图片返回字节流（解决微信图床防盗链 403），带内存缓存"""
    norm = normalize_img_url(url)
    if not norm:
        raise HTTPException(400, "无效图片 URL")
    hit = _proxy_cache.get(norm)
    if hit and time.time() - hit[2] < _PROXY_TTL:
        return Response(content=hit[1], media_type=hit[0])
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            resp = await client.get(norm, headers={"User-Agent": UA, "Referer": REFERER})
            resp.raise_for_status()
            ct = resp.headers.get("content-type", "image/jpeg")
            if not ct.startswith("image/"):
                raise HTTPException(400, f"非图片响应: {ct}")
            _proxy_cache[norm] = (ct, resp.content, time.time())
            if len(_proxy_cache) > 200:
                _proxy_cache.clear()
            return Response(content=resp.content, media_type=ct)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, f"图片代理失败: {e}")


async def download_one(sem: asyncio.Semaphore, client: httpx.AsyncClient, norm: str):
    """下载单张外链图片到本地，返回本地 URL；失败返回 None"""
    async with sem:
        try:
            resp = await client.get(norm, headers={"User-Agent": UA, "Referer": REFERER})
            resp.raise_for_status()
            ct = resp.headers.get("content-type", "")
            if not ct.startswith("image/"):
                return None
            ext = EXT_MAP.get(ct, ".jpg")
            name = norm.split("/")[-1].split("?")[0][:40] or "remote"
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


class ImportRequest(BaseModel):
    url: str


async def fetch_wechat_raw(url: str):
    """直接抓取微信原文 HTML（原始 js_content 结构，原汁原味），返回 (title, content)"""
    url = (url or '').strip()
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        resp = await client.get(url, headers={"User-Agent": WX_UA})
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
    title = None
    content = None
    background = ""
    if "mp.weixin.qq.com" in url:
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

    # 2) 还原内容匠代理 src → 真实图片 URL
    # 内容匠 fetch-article 会把图片替换成它自己的代理（/api/proxy-image?url=<enc>，相对路径）
    # 若不还原：相对路径会指向我们后端 → 404 裂图；下载逻辑也不认识（无 http 前缀）
    def restore_cc_proxy(m):
        enc = m.group(1)
        u = urllib.parse.unquote(enc)
        return f'src="{u}"' if u.startswith("http") else m.group(0)
    # url= 参数值到裸 & 前截断（内容匠代理的 width 等参数不属于微信 URL）
    content = re.sub(r'src="/api/proxy-image\?url=([^&"\']+)', restore_cc_proxy, content)
    content = re.sub(r'src="http://127\.0\.0\.1:3001/api/proxy-image\?url=([^&"\']+)', restore_cc_proxy, content)

    # 3) 图片处理：优先 data-src（微信懒加载，真实 URL 在 data-src，img 无 src 属性）
    #    + CSS 背景图（background/background-image: url(...)）→ 归一化 → 并发下载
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
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            for raw in unique:
                norm = normalize_img_url(html.unescape(raw))  # &amp;/&quot; 等实体反转义再下载
                if not norm:
                    continue
                local = await download_one(sem, client, norm)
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
