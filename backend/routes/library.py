# -*- coding: utf-8 -*-
"""
组件库/模板库转化管线：链接 → 模板 + 组件
- 模板：整篇原文 HTML 原样保存（100% 保真，永不拆）
- 组件：保守剥壳拆分（复制式，不破坏模板；强定位容器保留嵌套，纯包装壳剥开）
- 来源：contentcraft 抓取（微信原文直接抓 + 图片本地化）
"""
import re
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from routes.contentcraft import fetch_wechat_raw, download_one, normalize_img_url, WX_UA, UA, REFERER, EXT_MAP
from services.image_service import ImageService
from services.safe_url import is_wechat_url

import asyncio
import html
import logging
import httpx
import urllib.parse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/library", tags=["library"])

IMPORT_DEPTH_LIMIT = 5

# ================= 拆分器（Python 版，参照前端 utils/importHtml.js） =================

def has_layout_style(el_style: str) -> bool:
    s = (el_style or "").lower()
    return bool(re.search(r'background|border|padding|margin|width|height|display|flex|grid|position|box-shadow|border-radius|overflow|columns|column-count', s))


def should_peel(style: str, kids: list, has_text_kid: bool, kids_styles: list = None) -> bool:
    """保守剥壳：返回 True = 剥开（子内容散成独立积木）；False = 保留为容器积木
    kids_styles: 直接子元素的 style 属性列表（用于判定真两栏）
    """
    s = (style or "").lower()
    # 横滑容器（overflow-x:auto/scroll = 微信横滑图集滚动容器）→ 保留整体（拆散失去滑动功能）
    if re.search(r'overflow-x:\s*auto|overflow-x:\s*scroll', s):
        return False
    # 横滑内层超宽容器（overflow:hidden + width>100%，1200%/1000% 等）→ 保留（配合外层滚动）
    if re.search(r'width\s*:\s*(?:1200|1000|900|800|700|600|500|400|300)%', s):
        return False
    # 翻转/缩放容器（微信 rotateX 翻转技巧）→ 剥壳（翻转容器是包装壳，不是布局）
    if re.search(r'rotatex|rotatey|scalex|scaley', s):
        return True
    # 巨型内容容器（≥15 直接子元素 = 正文容器）→ 剥壳
    if len(kids) >= 15:
        return True
    # inline-block 全宽容器（微信正文流最外层壳）→ 剥壳（子元素是正文段落/图片）
    if re.search(r'display:\s*inline-block', s) and re.search(r'width\s*:\s*100%', s):
        return True
    # inline-block + 60%~100% 宽（居中内容卡/正文卡）→ 剥壳（卡内是正文流）
    # （宽 <=55% 的是真两栏卡片，保留；子元素全是 section/div = 骨架容器，必剥）
    if re.search(r'display:\s*inline-block', s):
        m_pct = re.search(r'width\s*:\s*(\d{1,3})(\.\d+)?%', s)
        if m_pct and float(m_pct.group(1)) >= 60:
            if not has_text_kid or all(t in ('section', 'div') for t in kids):
                return True  # 骨架容器/正文卡 → 剥
            # 有直接文本子元素：检查是否强定位（背景/边框/阴影 = 真卡片，保留）
            if not re.search(r'background|border|box-shadow', s):
                return True
        return False
    # 竖排 flex（flex-flow:column / flex-direction:column）→ 正文流容器，剥壳
    # （横向 flex 才是真两栏/多栏布局，保留）
    if re.search(r'display:\s*flex', s) and re.search(r'flex-flow:\s*column|flex-direction:\s*column', s):
        return True
    # 横向 flex：只有 flex-wrap:wrap 或子元素带百分比宽才是真两栏（保留）；否则是正文流容器（剥壳）
    if re.search(r'display:\s*flex', s) and re.search(r'flex-flow:\s*row|flex-direction:\s*row', s):
        if re.search(r'flex-wrap:\s*wrap', s):
            return False  # 真多栏
        # 子元素带中等百分比宽（30%~55%）→ 真两栏（保留）；
        # 宽 >=60%（居中卡/正文卡）或窄 <=20%（小图）→ 非两栏（剥壳）
        if kids_styles:
            pcts = []
            for ks in kids_styles:
                m_pct = re.search(r'width\s*:\s*(\d{1,3})(\.\d+)?%', ks.lower())
                if m_pct:
                    pcts.append(float(m_pct.group(1)))
            if pcts and any(30 <= p <= 55 for p in pcts):
                return False  # 真两栏
        return True  # 横向 flex 无 wrap/无中等百分比子元素 = 正文流容器/居中卡
    # 无布局样式 → 纯文字样式壳，剥壳
    if not has_layout_style(style):
        return True
    # 强定位（grid/横向flex 结构、absolute、比例、百分比间距）→ 保留（拆了错位）
    if re.search(r'display:\s*(grid|flex)|position\s*:|aspect-ratio|grid-|margin[^:]*%|padding[^:]*%', s):
        return False
    # 非全宽百分比 width（图片宽度体系）→ 保留
    if re.search(r'width\s*:\s*\d{1,3}(\.\d+)?%', s) and not re.search(r'width\s*:\s*100%', s):
        return False
    # 纯骨架容器（子元素全是 section/div）→ 剥壳
    if kids and all(t in ('section', 'div') for t in kids):
        return True
    # 单内容壳（1 个块级内容/图片）→ 剥壳，样式合并
    if len(kids) == 1 and kids[0] in ('p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'table', 'blockquote', 'figure', 'pre', 'img'):
        return True
    # 其他（背景卡片/多内容容器/图文组合）→ 保留嵌套（保真优先）
    return False


def clean_shell_style(style: str) -> str:
    """剥壳链样式净化：过滤容器背景/边框/翻转 + 百分比 margin/padding"""
    out = []
    for seg in (style or "").split(';'):
        t = seg.strip()
        if re.match(r'^(background|border|transform|-webkit-transform|-moz-transform|-o-transform)\b', t):
            continue
        if re.match(r'^(margin|padding)\b', t) and '%' in t:
            continue
        out.append(seg)
    return ';'.join(out)


def clean_content_style(style: str) -> str:
    """内容标签 style 净化：只清百分比 margin/padding"""
    out = []
    for seg in (style or "").split(';'):
        t = seg.strip()
        if re.match(r'^(margin|padding)\b', t) and '%' in t:
            continue
        out.append(seg)
    return ';'.join(out)


def esc_attr(s: str) -> str:
    return (s or '').replace('"', '&quot;')


class TagScanner:
    """轻量 HTML 标签扫描：提取直接子标签序列（用于 should_peel 判定）"""

    @staticmethod
    def direct_child_tags(inner: str) -> list:
        """返回内层 HTML 的直接子元素标签名列表（简化：按字符串扫描顶层标签）"""
        tags = []
        i = 0
        n = len(inner)
        depth = 0
        while i < n:
            lt = inner.find('<', i)
            if lt < 0:
                break
            gt = inner.find('>', lt)
            if gt < 0:
                break
            tag = inner[lt + 1:gt].strip().split()[0].lower() if gt > lt + 1 else ''
            if not tag:
                i = gt + 1
                continue
            if tag.startswith('/'):
                depth -= 1
                i = gt + 1
                continue
            if tag.startswith('!'):
                i = gt + 1
                continue
            is_self_close = inner[gt - 1] == '/' or tag.endswith('/')
            if depth == 0 and not tag.startswith(('meta', 'link', 'br', 'img', 'hr', 'input')):
                tags.append(tag)
            if not is_self_close and tag not in ('br', 'img', 'hr', 'input', 'meta', 'link'):
                depth += 1
            i = gt + 1
        return tags

    @staticmethod
    def direct_child_styles(inner: str) -> list:
        """返回内层 HTML 直接子元素的 style 属性列表（判定真两栏用）"""
        styles = []
        i = 0
        n = len(inner)
        depth = 0
        while i < n:
            lt = inner.find('<', i)
            if lt < 0:
                break
            gt = inner.find('>', lt)
            if gt < 0:
                break
            tag_text = inner[lt + 1:gt].strip() if gt > lt + 1 else ''
            if not tag_text:
                i = gt + 1
                continue
            tag = tag_text.split()[0].lower()
            if tag.startswith('/'):
                depth -= 1
                i = gt + 1
                continue
            if tag.startswith('!'):
                i = gt + 1
                continue
            is_self_close = inner[gt - 1] == '/' or tag.endswith('/')
            if depth == 0 and not tag.startswith(('meta', 'link', 'br', 'img', 'hr', 'input')):
                sm = re.search(r'style\s*=\s*["\']([^"\']*)["\']', tag_text)
                styles.append(sm.group(1) if sm else '')
            if not is_self_close and tag not in ('br', 'img', 'hr', 'input', 'meta', 'link'):
                depth += 1
            i = gt + 1
        return styles


def split_html_to_blocks(html_str: str) -> list:
    """HTML 字符串 → 积木 section 数组（保守剥壳）
    根容器无条件剥壳（微信正文=巨型容器，必剥）；子元素按 should_peel 判定
    """
    blocks = []

    def split_top_sections(inner: str) -> list:
        """把内层 HTML 按顶层 <section>...</section> 配对拆成块（其余原样保留为文本块）"""
        chunks = []
        i = 0
        n = len(inner)
        while i < n:
            lt = inner.find('<section', i)
            if lt < 0:
                rest = inner[i:].strip()
                if rest:
                    chunks.append(('raw', rest))
                break
            if lt > i:
                rest = inner[i:lt].strip()
                if rest:
                    chunks.append(('raw', rest))
            # 找匹配的 </section>
            depth = 0
            j = lt
            end = -1
            while j < n:
                o = inner.find('<section', j)
                c = inner.find('</section>', j)
                if o != -1 and (c == -1 or o < c):
                    depth += 1
                    j = o + len('<section')
                elif c != -1:
                    depth -= 1
                    if depth == 0:
                        end = c + len('</section>')
                        break
                    j = c + len('</section>')
                else:
                    break
            if end == -1:
                chunks.append(('raw', inner[lt:].strip()))
                break
            chunks.append(('section', inner[lt:end]))
            i = end
        return chunks

    def process_section(section_html: str, is_root: bool = False) -> list:
        """处理一个 section 块：决定剥壳 or 保留，返回积木列表
        is_root=True（顶层入口）：无条件剥壳（微信正文=巨型容器，剥掉外层后子元素各自成块）
        """
        m = re.match(r'<section([^>]*)>(.*)</section>(.*)$', section_html, re.S)
        if not m:
            return [section_html]
        style = m.group(1) or ''
        inner = m.group(2)
        tail = m.group(3) or ''  # 尾部残留（如微信 mp-style-type 隐藏标记）
        kids = TagScanner.direct_child_tags(inner)
        kids_styles = TagScanner.direct_child_styles(inner)
        has_text_kid = any(t not in ('section', 'div') for t in kids)
        if is_root or should_peel(style, kids, has_text_kid, kids_styles):
            # 剥壳：子内容展开（根容器/无布局壳/纯骨架/巨型容器）
            out = []
            merged = clean_shell_style(style)
            for kind, chunk in split_top_sections(inner):
                if kind == 'section':
                    out.extend(process_section(chunk, False))
                else:
                    t = chunk
                    t = re.sub(r'style="([^"]*)"', lambda mm: f'style="{clean_content_style(mm.group(1))}"', t)
                    out.append(f'<section style="margin:6px 0;{esc_attr(merged)}">{t}</section>')
            # 尾部残留（mp-style-type 等隐藏标记）丢弃
            return out
        # 保留为容器积木
        return [f'<section{style}>{inner}</section>']

    # 顶层拆分：根容器无条件剥（先清微信隐藏标记 mp-style-type）
    html_str = re.sub(r'<p[^>]*display:\s*none[^>]*>.*?</p>', '', html_str, flags=re.S | re.I)
    chunks = split_top_sections(html_str)
    for kind, chunk in chunks:
        if kind == 'section':
            blocks.extend(process_section(chunk, True))
        else:
            t = chunk
            blocks.append(f'<section style="margin:6px 0;">{t}</section>')
    return [b for b in blocks if b and len(b) > 20]


def merge_similar_blocks(blocks: list) -> list:
    """合并连续同类块：
    - 连续全宽图片（单图 section）→ 合并成「图片组」
    - 连续小装饰/空壳 → 丢弃
    避免拆太碎（用户反馈：图片1/2/3 纯图片框没意义）
    """
    if not blocks:
        return blocks
    out = []
    i = 0
    n = len(blocks)
    while i < n:
        b = blocks[i]
        # 判断是否为「全宽单图块」（nodeleaf 壳 + 单 img width:100%）
        is_full_img = bool(re.search(r'<img[^>]*width\s*:\s*100%', b, re.I)) and b.count('<img') >= 1 and len(re.findall(r'<img', b)) == 1
        if is_full_img:
            # 收集连续的全宽单图块
            group = [b]
            j = i + 1
            while j < n:
                bj = blocks[j]
                is_img_j = bool(re.search(r'<img[^>]*width\s*:\s*100%', bj, re.I)) and bj.count('<img') >= 1 and len(re.findall(r'<img', bj)) == 1
                if is_img_j:
                    group.append(bj)
                    j += 1
                else:
                    break
            if len(group) >= 2:
                # 合并成图片组：包一个容器
                inner = '\n'.join(group)
                out.append(f'<section style="margin:12px 0;">{inner}</section>')
                i = j
                continue
        # 小空壳（<p><br></p> 等纯装饰）→ 丢弃
        text = re.sub(r'<[^>]+>', '', b).strip()
        if len(b) < 80 and (not text or text in ('\xa0',)):
            i += 1
            continue
        out.append(b)
        i += 1
    return out


# ================= 可编辑化：图片 → sg-img-ph 占位 div =================

PLACEHOLDER_IMG_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="200">'
    '<rect width="100%" height="100%" fill="#f0f2f5"/>'
    '<text x="50%" y="50%" font-size="20" fill="#9aa4b2" text-anchor="middle" dominant-baseline="middle">图片</text></svg>'
)
PLACEHOLDER_IMG_URI = "data:image/svg+xml;charset=utf-8," + urllib.parse.quote(PLACEHOLDER_IMG_SVG)


def img_to_placeholder(html_str: str, keep_image: bool = False) -> str:
    """图片处理：
    keep_image=True（默认组件用）：保留原图（组件=带原图内容块，编辑器内 img 双击可换图）
    keep_image=False（占位模式）：<img> 替换为 .sg-img-ph 占位 div（空槽位）
    """
    if keep_image:
        return html_str

    def rep(m):
        full = m.group(0)
        src_m = re.search(r'src="([^"]*)"', full)
        if not src_m:
            # 无 src 空 img → 占位 div
            return '<div class="sg-img-ph" style="height:160px;border:1px dashed #c9d2de;border-radius:9px;background:#f7f8fa;display:flex;align-items:center;justify-content:center;font-size:13px;color:#999;cursor:pointer;overflow:hidden;">🖼️ 点击插入图片</div>'
        src = src_m.group(1)
        # 只处理本地图片（uploads/ 或占位）；外链/代理保留原样
        if not src.startswith('/uploads/') and not src.startswith('data:image'):
            return full
        style_m = re.search(r'style="([^"]*)"', full)
        style = style_m.group(1) if style_m else ''
        keep = []
        has_aspect = False
        for decl in style.split(';'):
            k = (decl.split(':')[0] or '').strip().lower()
            if not k:
                continue
            if k in ('width', 'max-width', 'min-width', 'flex', 'flex-shrink', 'flex-grow', 'flex-basis', 'aspect-ratio', 'margin', 'align-self'):
                keep.append(decl.strip())
            if k == 'aspect-ratio':
                has_aspect = True
        keep_css = ';'.join(keep)
        height_css = '' if has_aspect else 'height:160px;'
        div_style = f"{keep_css}{';' if keep_css else ''}{height_css}border:1px dashed #c9d2de;border-radius:9px;background:#f7f8fa;display:flex;align-items:center;justify-content:center;font-size:13px;color:#999;cursor:pointer;overflow:hidden;"
        return f'<div class="sg-img-ph" style="{div_style}">🖼️ 点击插入图片</div>'
    return re.sub(r'<img[^>]*>', rep, html_str)


# ================= 组件命名 =================

def guess_component_name(html_str: str, idx: int) -> str:
    """根据 HTML 特征猜测组件名"""
    text = re.sub(r'<[^>]+>', '', html_str)
    text = re.sub(r'\s+', ' ', text).strip()
    s = html_str.lower()
    img_count = len(re.findall(r'<img', s)) + len(re.findall(r'sg-img-ph', s))
    if 'sg-img-ph' in s and 'overflow-x' in s:
        return f"横滑图集 {idx + 1}"
    if 'overflow-x:auto' in s or 'overflow-x: scroll' in s:
        return f"横滑图集 {idx + 1}"
    if img_count >= 3:
        return f"图片组（{img_count} 图）{idx + 1}"
    if img_count == 2:
        return f"双图组合 {idx + 1}"
    if img_count == 1:
        # 有图有文字 → 图文卡；纯图 → 图片
        if text and len(text) > 4:
            return f"图文卡：{text[:12]}"
        return f"图片 {idx + 1}"
    if re.search(r'<h[1-6]', s):
        hm = re.search(r'<h[1-6][^>]*>(.*?)</h[1-6]>', html_str, re.S)
        title = re.sub(r'<[^>]+>', '', hm.group(1)).strip()[:20] if hm else ''
        return f"标题：{title}" if title else f"标题 {idx + 1}"
    if 'display:flex' in s or 'display: grid' in s:
        return f"多列布局 {idx + 1}"
    if 'background' in s and ('border' in s or 'border-radius' in s):
        return f"卡片 {idx + 1}"
    if re.search(r'display:\s*none', s):
        return f"装饰 {idx + 1}"
    if text:
        return f"段落：{text[:16]}"
    return f"组件 {idx + 1}"


class LibraryImportRequest(BaseModel):
    url: str


@router.post("/import")
async def library_import(req: LibraryImportRequest):
    """链接 → { title, templateHtml（整篇保真）, components: [{name, html}], background }"""
    url = (req.url or "").strip()
    if not url.startswith("http"):
        raise HTTPException(400, "链接无效，请输入 http(s) 开头的公众号文章链接")

    # 1) 抓取（复用 contentcraft 逻辑）
    # 第29批会审补：这里原来还是 `"mp.weixin.qq.com" in url` 子串判断（contentcraft 侧已改精确，
    # 这处漏了）→ `http://mp.weixin.qq.com.127.0.0.1.nip.io:8188/` 能命中并让后端直连内网。
    title, content, background = None, None, ""
    if is_wechat_url(url):
        try:
            title, content, background = await fetch_wechat_raw(url)
        except Exception:
            content = None
    if content is None:
        raise HTTPException(502, "抓取失败：仅支持直接抓取 mp.weixin.qq.com 链接（微信文章）")

    # 2) 图片本地化（复用 contentcraft 的下载逻辑）
    async def localize_images(html_str: str) -> str:
        data_srcs = re.findall(r'<img\b[^>]*?\bdata-src\s*=\s*["\']([^"\']+)["\']', html_str, re.I)
        plain_srcs = re.findall(r'<img\b[^>]*?\bsrc\s*=\s*["\']([^"\']+)["\']', html_str, re.I)
        srcs = data_srcs + [s for s in plain_srcs if s not in data_srcs]
        unique = list(dict.fromkeys(srcs))
        sem = asyncio.Semaphore(5)
        local_map = {}
        try:
            # 第29批会审补：download_one 在 A 批已改为内部自建 safe_get client（签名只剩
            # (sem, url)）。这里多传一个 client 会 TypeError，且被外层 except 吞掉 →
            # 循环第一张图就中止、local_map 全空 → 图片一张都不落地且无任何日志。
            # 并发下载：Semaphore(5) 就是为此准备的，但旧实现是 for + await（串行）→
            # 一篇 30 张图的文章要 30×单张耗时，导链接时看着像卡死；信号量也形同虚设。
            async def _one(raw):
                norm = normalize_img_url(html.unescape(raw))
                if not norm:
                    return
                local = await download_one(sem, norm)
                # 下载失败 → 走图片代理（后端转取，防微信防盗链 403 → 显示"此图来自微信"）
                local_map[raw] = local or f"/api/contentcraft/proxy-image?url={urllib.parse.quote(norm, safe='')}"

            await asyncio.gather(*[_one(r) for r in unique], return_exceptions=True)
        except Exception as e:
            logger.warning("library 导入：图片本地化中断：%s", e)

        def rebuild_img(m):
            tag = m.group(0)
            ds = m.group(1)
            local = local_map.get(ds)
            if not local:
                return tag
            tag = re.sub(r'(?<![\-\w])src\s*=\s*["\'][^"\']*["\']', '', tag)
            return tag.replace(f'data-src="{ds}"', f'src="{local}"')
        html_str = re.sub(r'<img\b[^>]*?\bdata-src="([^"]+)"[^>]*>', rebuild_img, html_str)
        for raw, new_src in local_map.items():
            html_str = html_str.replace(f'src="{raw}"', f'src="{new_src}"').replace(f"src='{raw}'", f"src='{new_src}'")
        return html_str

    content = await localize_images(content)

    # 3) 模板 = 整篇原文（包一个标准容器，保真）
    template_html = content

    # 4) 组件 = 保守拆分（复制式，模板不受影响）+ 可编辑化（图片→占位 div）
    blocks = split_html_to_blocks(content)
    # 合并连续同类块（连续全宽图片/连续小装饰 → 合并成组，避免拆太碎）
    blocks = merge_similar_blocks(blocks)
    # 过滤：无文本且无图片的装饰块（<p><br></p> 空壳/纯装饰，不管长度）丢弃
    components = []
    for i, b in enumerate(blocks):
        text = re.sub(r'<[^>]+>', '', b).strip()
        has_img = '<img' in b or 'sg-img-ph' in b
        has_svg = '<svg' in b
        if not has_img and not has_svg and not text:
            continue  # 纯装饰空壳（br/空 span）
        # 可编辑化：图片保留原图（组件 = 带原图的内容块；编辑器内 img 双击也能换图）
        b_editable = img_to_placeholder(b, keep_image=True)
        components.append({"name": guess_component_name(b_editable, i), "html": b_editable})

    return {
        "title": title,
        "templateHtml": template_html,
        "components": components,
        "background": background or "",
        "stats": {"blocks": len(blocks), "components": len(components)},
    }
