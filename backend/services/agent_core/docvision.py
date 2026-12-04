# -*- coding: utf-8 -*-
"""把文档变成"页图"，让助手像人一样看（第 83 批）。

为什么要这一层：抽文本层只能拿到"能抽出来的字"。
扫描版 PDF、图片版合同、带复杂表格的报表、靠版式说话的 PPT，
文本层要么是空的、要么是乱的 —— 而人（和我）读这些文件的方式是
**一页一页看图**。所以这里做同一件事：

    PDF            → pymupdf 直接渲染成页图
    Word/PPT/Excel → 本机 Office COM 导出成 PDF，再渲染
    图片           → 本身就是页图

坐标全在数据目录：`data/agent_doc_pages/`
    <key>/p1.png ...        渲染出来的页图
    _cache/<key>.pdf        转换后的 PDF（Word/PPT/Excel 的原生格式转换慢，缓存）

边界：
1. 渲染只在"看"的时候发生，不落任何原始正文。
2. 转换失败就如实报错，绝不返回半张图。
3. 页数上限由调用方给（一页一次视觉调用，是真花钱的）。
"""
from __future__ import annotations

import hashlib
import asyncio
import os
import re
import shutil
import subprocess
import time

from config import DATA_DIR

PAGES_ROOT = os.path.join(str(DATA_DIR), "agent_doc_pages")
CACHE_DIR = os.path.join(PAGES_ROOT, "_cache")

# 这些格式可以先转 PDF 再渲染
OFFICE_EXT = {".docx", ".doc", ".rtf", ".odt",
              ".pptx", ".ppt", ".pps", ".ppsx",
              ".xlsx", ".xls", ".xlsm", ".csv"}
PDF_EXT = {".pdf"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}


def _ensure() -> None:
    os.makedirs(PAGES_ROOT, exist_ok=True)
    os.makedirs(CACHE_DIR, exist_ok=True)


def _key(path: str) -> str:
    """同一份文件（路径+大小+修改时间）渲染一次就够；文件改了会自动换 key。"""
    st = os.stat(path)
    raw = f"{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def parse_pages(spec: str, total: int, default_max: int = 4) -> list[int]:
    """把 "1-3,5" / "2" / "" 解析成 1 基页码列表（越界自动丢掉）。"""
    total = max(0, int(total or 0))
    if total <= 0:
        return []
    spec = (spec or "").strip()
    if not spec:
        return list(range(1, min(total, default_max) + 1))
    picked: list[int] = []
    for part in re.split(r"[,，、\s]+", spec):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*[-~]\s*(\d+)", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a > b:
                a, b = b, a
            picked.extend(range(a, b + 1))
        elif part.isdigit():
            picked.append(int(part))
    seen, out = set(), []
    for p in picked:
        if 1 <= p <= total and p not in seen:
            seen.add(p)
            out.append(p)
    return out


# ---------------- Office → PDF（COM）----------------

def _com_init() -> None:
    """工具跑在线程池里，COM 必须先在这个线程 CoInitialize。"""
    try:
        import pythoncom
        pythoncom.CoInitialize()
    except Exception:
        pass


def _word_to_pdf(src: str, dst: str) -> None:
    _com_init()
    import win32com.client as wc
    app = wc.DispatchEx("Word.Application")
    app.Visible = False
    try:
        try:
            app.DisplayAlerts = 0
        except Exception:
            pass
        doc = app.Documents.Open(os.path.abspath(src), ReadOnly=True,
                                 AddToRecentFiles=False, Visible=False)
        try:
            doc.ExportAsFixedFormat(os.path.abspath(dst), 17)   # wdExportFormatPDF
        finally:
            doc.Close(False)
    finally:
        try:
            app.Quit()
        except Exception:
            pass


def _ppt_to_pdf(src: str, dst: str) -> None:
    _com_init()
    import win32com.client as wc
    app = wc.DispatchEx("PowerPoint.Application")
    try:
        pres = app.Presentations.Open(os.path.abspath(src), ReadOnly=True,
                                      Untitled=False, WithWindow=False)
        try:
            pres.SaveAs(os.path.abspath(dst), 32)               # ppSaveAsPDF
        finally:
            pres.Close()
    finally:
        try:
            app.Quit()
        except Exception:
            pass


def _excel_to_pdf(src: str, dst: str) -> None:
    _com_init()
    import win32com.client as wc
    app = wc.DispatchEx("Excel.Application")
    app.Visible = False
    try:
        try:
            app.DisplayAlerts = False
        except Exception:
            pass
        wb = app.Workbooks.Open(os.path.abspath(src), ReadOnly=True)
        try:
            wb.ExportAsFixedFormat(0, os.path.abspath(dst))      # xlTypePDF
        finally:
            wb.Close(False)
    finally:
        try:
            app.Quit()
        except Exception:
            pass


def _find_soffice() -> str:
    """没有 Office 时退到 LibreOffice（有就用，没有就算了）。"""
    for p in (shutil.which("soffice"), shutil.which("soffice.exe"),
              r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"):
        if p and os.path.isfile(p):
            return p
    return ""


def _soffice_to_pdf(src: str, dst: str) -> None:
    exe = _find_soffice()
    if not exe:
        raise RuntimeError("这台机器既没有 Office 也没有 LibreOffice，转不了 PDF")
    out_dir = os.path.dirname(os.path.abspath(dst))
    subprocess.run([exe, "--headless", "--norestore", "--convert-to", "pdf",
                    "--outdir", out_dir, os.path.abspath(src)],
                   check=True, timeout=180,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    produced = os.path.join(out_dir, os.path.splitext(os.path.basename(src))[0] + ".pdf")
    if os.path.abspath(produced) != os.path.abspath(dst) and os.path.isfile(produced):
        os.replace(produced, dst)


def ensure_pdf(path: str) -> dict:
    """拿到可渲染的 PDF：本身就是 PDF 直接用，Office 文档转一份并缓存。"""
    path = os.path.abspath(path)
    ext = os.path.splitext(path)[1].lower()
    if ext in PDF_EXT:
        return {"ok": True, "pdf": path, "converted": False}
    if ext not in OFFICE_EXT:
        return {"ok": False, "error": f"{ext or '这种'} 文件不是可渲染的文档"}
    _ensure()
    dst = os.path.join(CACHE_DIR, _key(path) + ".pdf")
    if os.path.isfile(dst) and os.path.getsize(dst) > 0:
        return {"ok": True, "pdf": dst, "converted": False, "cached": True}

    last = ""
    # 先试本机 Office（Windows 上最保真），再退 LibreOffice
    for fn in (_word_to_pdf if ext in (".docx", ".doc", ".rtf", ".odt") else
               _ppt_to_pdf if ext in (".pptx", ".ppt", ".pps", ".ppsx") else
               _excel_to_pdf,):
        try:
            fn(path, dst)
            if os.path.isfile(dst) and os.path.getsize(dst) > 0:
                return {"ok": True, "pdf": dst, "converted": True}
            last = "转换出来的 PDF 是空的"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
    try:
        _soffice_to_pdf(path, dst)
        if os.path.isfile(dst) and os.path.getsize(dst) > 0:
            return {"ok": True, "pdf": dst, "converted": True}
        last = last or "转换出来的 PDF 是空的"
    except Exception as e:
        last = last or f"{type(e).__name__}: {e}"
    return {"ok": False,
            "error": f"这个 {ext} 转 PDF 失败（{last}）。"
                     f"可以先用 Office/WPS 另存为 PDF 再发给我"}


# ---------------- PDF → 页图 ----------------

def _fitz():
    try:
        import pymupdf
        return pymupdf
    except Exception:
        try:
            import fitz
            return fitz
        except Exception:
            return None


def _render_pdf(pdf: str, idxs: list[int], out_dir: str, dpi: int = 150) -> dict:
    mod = _fitz()
    if mod is None:
        return {"ok": False,
                "error": "缺少 PDF 渲染库（pymupdf），装一下：pip install pymupdf"}
    os.makedirs(out_dir, exist_ok=True)
    doc = mod.open(pdf)
    try:
        total = doc.page_count
        want = [p for p in idxs if 1 <= p <= total]
        if not want:
            return {"ok": False, "error": f"页码超出范围（共 {total} 页）"}
        pages = []
        for p in want:
            page = doc.load_page(p - 1)
            pix = page.get_pixmap(dpi=dpi)
            fp = os.path.join(out_dir, f"p{p}.png")
            pix.save(fp)
            pages.append({"page": p, "path": fp,
                          "w": pix.width, "h": pix.height,
                          "chars": len((page.get_text() or "").strip())})
        return {"ok": True, "pages": pages, "total": total,
                "rendered": len(pages)}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    finally:
        try:
            doc.close()
        except Exception:
            pass


def render(path: str, *, pages: str = "", max_pages: int = 4,
           dpi: int = 150) -> dict:
    """把文档的若干页渲染成 PNG → {"ok","pages":[{page,path,w,h}],"total"}"""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        return {"ok": False, "error": f"文件不存在：{path}"}
    ext = os.path.splitext(path)[1].lower()

    _ensure()
    if ext in IMAGE_EXT:
        # 图片本身就是"一页"
        return {"ok": True, "pages": [{"page": 1, "path": path}],
                "total": 1, "rendered": 1, "kind": "image"}

    got = ensure_pdf(path)
    if not got.get("ok"):
        return got
    pdf = got["pdf"]

    # 先问页数，再按 spec 选页（spec 可能是 "1-3,5"）
    mod = _fitz()
    total = 0
    if mod is not None:
        try:
            d = mod.open(pdf)
            total = d.page_count
            d.close()
        except Exception:
            total = 0
    if not total:
        return {"ok": False, "error": "打不开这个 PDF（文件可能损坏或加密）"}

    idxs = parse_pages(pages, total, default_max=max(1, int(max_pages or 4)))
    if not idxs:
        return {"ok": False, "error": f"没有可渲染的页码（共 {total} 页）"}

    out_dir = os.path.join(PAGES_ROOT, _key(pdf), "pages")
    r = _render_pdf(pdf, idxs, out_dir, dpi=dpi)
    if not r.get("ok"):
        return r
    r["total"] = total
    r["pdf"] = pdf
    r["kind"] = ext.lstrip(".")
    return r


VISION_SYSTEM = ("你在替人读一份文档的页面。只写页面上确实有的东西，"
                 "看不清就标出来，绝不靠上下文脑补。")

PAGE_PROMPT = """这是《{name}》的第 {page} 页（全文 {total} 页）的页面截图。

请像人读文件那样处理：
1. 正文按原本顺序抄下来，保留小标题与段落分隔；
2. 表格转成 Markdown 表格（保留表头与数字）；
3. 插图只用一句话说明它是什么，不要描述装饰；
4. 看不清的字写 [?]，不要猜。
{extra}
只输出这一页的内容，不要加任何评论或开场白。"""


async def read_vision(path: str, *, pages: str = "", max_pages: int = 3,
                      question: str = "", max_chars_per_page: int = 5000) -> dict:
    """渲染 + 一页一次视觉调用 → 把整份文档"读"成文字。

    这就是人读 PDF 的方式：不是解析字节，而是看页面。
    返回 {"ok","kind","total","pages":[{page,path,chars,text}],"text","chars","via"}。
    """
    # render 里是 Word/PPT 的 COM 导出 + pymupdf 逐页渲染（soffice timeout=180），
    # 纯阻塞。放在事件循环上会让整个后端在"读文档"期间完全卡住。
    got = await asyncio.to_thread(lambda: render(path, pages=pages, max_pages=max_pages))
    if not got.get("ok"):
        return got
    from services.ai_service import AiService

    name = os.path.basename(path)
    total = got.get("total") or len(got["pages"])
    extra = f"\n补充要求：{question.strip()}" if (question or "").strip() else ""
    rows, chunks = [], []
    last_err = ""
    for p in got["pages"]:
        prompt = PAGE_PROMPT.format(name=name, page=p["page"], total=total, extra=extra)
        try:
            t = await AiService.chat_with_vision(
                VISION_SYSTEM, prompt, [p["path"]],
                function_name="doc_read", timeout=150)
            t = (t or "").strip()
            if not t:
                last_err = ("视觉模型没返回内容：可能没配支持图片输入的模型"
                            "（设置 → AI 模型 → 勾「支持图片输入」）")
        except Exception as e:
            t = ""
            last_err = f"{type(e).__name__}: {e}"
        t = t[:max_chars_per_page]
        rows.append({"page": p["page"], "path": p["path"],
                     "chars": len(t), "text": t})
        if t:
            chunks.append(f"【第 {p['page']} 页】\n{t}"
                          if total > 1 else t)

    text = "\n\n".join(chunks).strip()
    if not text:
        return {"ok": False, "error": last_err or "这些页面都没读出内容",
                "pages": rows, "total": total}
    return {"ok": True, "kind": got.get("kind"), "total": total,
            "pages": rows, "text": text, "chars": len(text),
            "via": "vision"}


def cleanup(days: int = 7) -> int:
    """清掉旧的渲染图（默认 7 天前）；返回删除的文件数。"""
    if not os.path.isdir(PAGES_ROOT):
        return 0
    cutoff = time.time() - max(1, int(days)) * 86400
    n = 0
    for root, dirs, files in os.walk(PAGES_ROOT):
        if "_cache" in dirs and os.path.abspath(root) == os.path.abspath(PAGES_ROOT):
            dirs.remove("_cache")   # 转换缓存留着（下次还要用）
        for f in files:
            fp = os.path.join(root, f)
            try:
                if os.path.getmtime(fp) < cutoff:
                    os.remove(fp)
                    n += 1
            except OSError:
                pass
    return n
