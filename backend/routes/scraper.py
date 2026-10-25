from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.image_service import ImageService
from services.safe_url import safe_get, UnsafeURLError
import httpx
import re
from urllib.parse import quote

router = APIRouter(prefix="/api/scraper", tags=["图片采集"])


class ScrapeRequest(BaseModel):
    url: str
    max_images: int = 20
    auto_filter: bool = False
    filter_keywords: str = ""


@router.post("/discover")
async def discover_images(data: ScrapeRequest):
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    # 第29批会审补（SSRF 同族收口）：这是"用户主动抓某个页面"，语义上允许外网抓取，
    # 但**绝不允许**打内网/回环/云元数据（否则它就是一条现成的内网探测通道）。
    try:
        resp = await safe_get(data.url, headers=headers)
        resp.raise_for_status()
        html = resp.text
    except UnsafeURLError as e:
        raise HTTPException(400, f"该地址不允许抓取：{e}")
    except Exception as e:
        raise HTTPException(400, f"获取页面失败: {str(e)}")

    img_urls = set()
    for match in re.finditer(r'<img[^>]+src=["\']([^"\']+)["\']', html, re.IGNORECASE):
        src = match.group(1)
        if src.startswith("data:"):
            continue
        if not src.startswith("http"):
            from urllib.parse import urljoin
            src = urljoin(data.url, src)
        if re.search(r"(logo|icon|avatar|button|banner|\.svg)", src, re.IGNORECASE):
            continue
        img_urls.add(src)
    img_urls = list(img_urls)[:data.max_images]
    return {"url": data.url, "total_found": len(img_urls), "images": [{"url": url} for url in img_urls]}


@router.post("/download")
async def download_images(urls: list[str], auto_filter: bool = False, filter_keywords: str = ""):
    results = []
    for url in urls[:10]:
        try:
            # 每个图片地址同样过 safe_get（外链图片也可能被指向内网服务）
            resp = await safe_get(url)
            resp.raise_for_status()
            filename = url.split("/")[-1].split("?")[0]
            if not filename or "." not in filename:
                filename = f"scraped_{len(results)}.jpg"
            content = resp.content
            info = ImageService.save_upload(content, filename)
            results.append({"url": url, "status": "success", "file": info["filename"]})
        except UnsafeURLError as e:
            results.append({"url": url, "status": "failed", "error": f"地址不允许抓取：{e}"})
        except Exception as e:
            results.append({"url": url, "status": "failed", "error": str(e)})
    return {"results": results}


@router.post("/search")
async def search_images(data: dict):
    keyword = data.get("keyword", "").strip()
    if not keyword:
        return {"images": []}

    keyword_encoded = quote(keyword)
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    images = []
    seen_urls = set()

    try:
        r = httpx.get(
            f"https://cn.bing.com/images/search?q={keyword_encoded}&form=HDRSC2&first=1",
            headers=headers, timeout=15, follow_redirects=True
        )
        if r.status_code == 200:
            # Bing returns image URLs with HTML entities: &quot;murl&quot;:&quot;URL&quot;
            for m in re.finditer(r"&quot;murl&quot;:&quot;([^&]+)&quot;", r.text):
                url = m.group(1).replace("\\", "")
                if url.startswith("http") and not any(x in url.lower() for x in ["logo", "icon", "svg"]):
                    if url not in seen_urls:
                        seen_urls.add(url)
                        images.append({"url": url, "source": "Bing"})
    except Exception:
        pass

    return {"images": images[:50]}
