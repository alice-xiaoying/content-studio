"""
微信公众号 API：添加图文到草稿箱
自动处理封面图上传（无需手动填 MediaID）
"""
import os
import re
import logging
import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/wechat", tags=["微信公众号"])

# access_token 缓存（微信 token 有效期 7200s，缓存后 2 小时内不再请求微信，
# 减少 IP 白名单校验次数——动态 IP 场景下也能撑满有效期）
_token_cache = {}  # { appid: { token, expires_at } }


def _cached_token(appid: str) -> str | None:
    c = _token_cache.get(appid)
    if c and c["expires_at"] > __import__("time").time():
        return c["token"]
    return None


def _store_token(appid: str, token: str, expires_in: int):
    # 提前 60s 过期，避免边界失败
    _token_cache[appid] = {"token": token, "expires_at": __import__("time").time() + expires_in - 60}


class SanitizeRequest(BaseModel):
    """第 55 批 C1：只体检不上传（前端「微信体检」按钮 / 工作流节点用）"""
    content: str = ""
    keep_html: bool = False  # True 时返回清洗后的 HTML（默认只给报告，避免误覆盖编辑器内容）


class DraftImportRequest(BaseModel):
    appid: str
    appsecret: str
    title: str
    content: str
    author: str = ""
    digest: str = ""
    cover_image_url: str = ""   # 封面图 URL（本地路径或外链）
    need_open_comment: int = 0
    only_fans_can_comment: int = 0


async def _get_access_token(appid: str, secret: str) -> str:
    """获取微信 access_token（带缓存：有效期内复用，不重复请求微信）"""
    cached = _cached_token(appid)
    if cached:
        return cached
    async with httpx.AsyncClient(timeout=15) as client:  # ssrf-ok: 固定微信 API 域名（api.weixin.qq.com）
        resp = await client.get(
            "https://api.weixin.qq.com/cgi-bin/token",
            params={"grant_type": "client_credential", "appid": appid, "secret": secret},
        )
        data = resp.json()
    if "access_token" not in data:
        raise HTTPException(400, f"获取 access_token 失败: {data.get('errmsg', '未知错误')}（服务器公网 IP 需加入公众号后台 IP 白名单）")
    _store_token(appid, data["access_token"], int(data.get("expires_in", 7200)))
    return data["access_token"]


async def _upload_cover(access_token: str, image_url: str) -> str:
    """上传封面图到微信，返回 media_id（永久素材）"""
    full_url = _local_to_full_url(image_url)

    try:
        async with httpx.AsyncClient(timeout=30) as client:  # ssrf-ok: 固定微信 API 域名（api.weixin.qq.com）
            resp = await client.get(full_url)
            resp.raise_for_status()
    except Exception as e:
        raise HTTPException(400, f"下载封面图失败: {e}")

    img_bytes = resp.content
    ct = resp.headers.get("content-type", "image/jpeg")
    ext = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif"}.get(ct, "jpg")
    filename = f"cover_{os.urandom(4).hex()}.{ext}"

    # 先用 media/upload（临时素材）获得 media_id
    # 再用这个 media_id 去 add_material（转为永久素材）
    # 但微信要求 thumb_media_id 是永久素材，所以直接 add_material
    for media_type in ["thumb", "image"]:
        try:
            async with httpx.AsyncClient(timeout=60) as client:  # ssrf-ok: 固定微信 API 域名（api.weixin.qq.com）
                resp = await client.post(
                    "https://api.weixin.qq.com/cgi-bin/material/add_material",
                    params={"access_token": access_token, "type": media_type},
                    files={"media": (filename, img_bytes, ct)},
                )
                data = resp.json()
            if "media_id" in data:
                logger.info(f"封面图上���成功 (type={media_type}): {data['media_id']}")
                return data["media_id"]
            logger.warning(f"type={media_type} 失败: {data}")
        except Exception as e:
            logger.warning(f"type={media_type} 异常: {e}")

    raise HTTPException(400, "上传封面图到微信失败，请检查图片格式（建议 JPG/PNG，小于2MB）")


def _local_to_full_url(path: str) -> str:
    """本地图片路径→完整 URL

    会审补（2026-10-25）：原来写死 `127.0.0.1:8000` —— 开发侧跑 8010 时把封面/正文图
    交到微信上传会取不到（发布包 8000 碰巧正确）。改用 self_base_url()（读运行时真实端口）。
    """
    if path.startswith("http"):
        return path
    if not path.startswith("/"):
        path = "/" + path
    from services.ai_service import self_base_url
    return f"{self_base_url()}{path}"


async def _upload_image_to_weixin(access_token: str, image_url: str) -> str:
    """上传一张图片到微信 CDN，返回微信 CDN URL"""
    full_url = _local_to_full_url(image_url)
    try:
        async with httpx.AsyncClient(timeout=30) as client:  # ssrf-ok: 固定微信 API 域名（api.weixin.qq.com）
            resp = await client.get(full_url)
            resp.raise_for_status()
    except Exception as e:
        raise HTTPException(400, f"下载图片失败 {image_url}: {e}")

    img_bytes = resp.content
    ct = resp.headers.get("content-type", "image/jpeg")
    ext = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif"}.get(ct, "jpg")
    filename = f"img_{os.urandom(4).hex()}.{ext}"

    try:
        async with httpx.AsyncClient(timeout=60) as client:  # ssrf-ok: 固定微信 API 域名（api.weixin.qq.com）
            resp = await client.post(
                "https://api.weixin.qq.com/cgi-bin/media/uploadimg",
                params={"access_token": access_token},
                files={"media": (filename, img_bytes, ct)},
            )
            data = resp.json()
    except Exception as e:
        raise HTTPException(502, f"上传图片到微信失败(网络): {e}")

    if "url" in data:
        return data["url"]
    else:
        logger.warning(f"图片上传微信失败: {data}")
        return image_url  # 上传失败则保留原 URL


async def _process_content_images(access_token: str, content: str) -> str:
    """扫描文章内容，将所有本地图片上传到微信 CDN（img src + SVG image href）"""
    # 匹配 <img src="..."> 与 SVG <image href="..."> 中的本地图片
    img_urls = re.findall(r'<img[^>]+src="([^"]+)"', content)
    svg_img_urls = re.findall(r'<image[^>]+href="([^"]+)"', content)
    all_urls = list(dict.fromkeys(img_urls + svg_img_urls))
    if not all_urls:
        return content

    logger.info(f"发现 {len(all_urls)} 张图片需要上传到微信 CDN")
    url_map = {}
    for url in all_urls:
        # 只处理本地图片（不上传外链图片）
        if url.startswith("http") and "127.0.0.1" not in url and "localhost" not in url:
            continue
        wx_url = await _upload_image_to_weixin(access_token, url)
        url_map[url] = wx_url
        logger.info(f"图片已上传: {url[:40]} -> {wx_url[:40]}...")

    # 替换所有图片 URL（img src 和 image href 都替换）
    for old_url, new_url in url_map.items():
        content = content.replace(old_url, new_url)

    return content


@router.post("/check")
async def check_content(data: SanitizeRequest):
    """微信体检：告诉我这篇发到公众号会掉什么、还剩几个动画真的能播。

    不联网、不花钱（纯正则）。默认不改内容，只返回报告 —— 因为编辑器里
    CSS 动画是能看的，只有在「发出去」这一刻才需要降级。
    """
    from services.wechat_sanitize import sanitize
    src = data.content or ""
    res = sanitize(src)
    out = {"report": res["report"]}
    if data.keep_html:
        out["html"] = res["html"]
    return out


@router.post("/import-draft")
async def import_draft(data: DraftImportRequest):
    """将文章导入微信公众号草稿箱"""
    try:
        # 1. 获取 access_token
        access_token = await _get_access_token(data.appid, data.appsecret)

        # 2. 上传封面图
        thumb_media_id = ""
        if data.cover_image_url:
            thumb_media_id = await _upload_cover(access_token, data.cover_image_url)
        else:
            raise HTTPException(400, "请先设置封面图")

        # 2.5 第 55 批 C1：主动降级，别让微信静默剥（以前是直接交出去，
        # 结果 CSS 动画被吃掉、opacity:0 的元素变空白，用户以为"发出去了但白屏"）
        from services.wechat_sanitize import sanitize
        _clean = sanitize(data.content or "")
        content = _clean["html"]
        wx_report = _clean["report"]
        logger.info(
            "微信清洗：剥掉 %s；降级 %s；存活动画 %s 个；%.1fKB",
            [f"{x['kind']}×{x['count']}" for x in wx_report["stripped"]],
            [f"{x['kind']}×{x['count']}" for x in wx_report["downgraded"]],
            wx_report["anim_alive"], wx_report["size_kb"],
        )

        # 3. 处理文章中的图片（上传到微信 CDN）
        content = await _process_content_images(access_token, content)

        # 4. 创建草稿
        article = {
            "title": data.title,
            "content": content,
            "content_source_url": "",
            "author": data.author or "编辑",
            "digest": data.digest or "",
            "thumb_media_id": thumb_media_id,
            "need_open_comment": data.need_open_comment,
            "only_fans_can_comment": data.only_fans_can_comment,
        }

        async with httpx.AsyncClient(timeout=30) as client:  # ssrf-ok: 固定微信 API 域名（api.weixin.qq.com）
            draft_resp = await client.post(
                "https://api.weixin.qq.com/cgi-bin/draft/add",
                params={"access_token": access_token},
                json={"articles": [article]},
            )
            draft_data = draft_resp.json()

        if "media_id" in draft_data:
            return {"success": True, "media_id": draft_data["media_id"],
                    "report": wx_report,
                    "message": "已成功导入公众号草稿箱（图片已自动上传）"}
        else:
            raise HTTPException(400, f"创建草稿失败: {draft_data.get('errmsg', '未知错误')}")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"导入异常: {e}")
