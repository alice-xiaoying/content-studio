# -*- coding: utf-8 -*-
"""文件系统护栏（第 81 批，第 82 批扩到三档权限 + 文档解析）。

## 为什么要单开一层

"读取电脑的文件 / 改写电脑的文件"是用户明确要的能力，但**不能**给模型一个
`open(任何路径)`：模型会顺着 `..` 走出工作区读到密钥，一次写错路径就可能覆盖
用户文档 —— 这是不可逆的。

## 三档权限（用户拍板："经典分三个等级"）

| level | 名字 | 能做什么 |
|---|---|---|
| `read` | 仅阅读 | 只能看可读目录，**任何写入都拒**，连沙箱也不给 |
| `scoped` | 授权文件夹（默认） | 读可读目录；写只落在可写目录（默认沙箱） |
| `full` | 完全权限（带警告） | 全盘可读写，仍拒系统目录与密钥文件 |

三条铁律不受档位影响：
1. **路径归一后再判**：`realpath` + 大小写折叠，`D:/x/../../Windows` 走不出去。
2. **系统目录与密钥永远拒**：Windows/System32/Program Files/AppData、
   `.ssh/.gnupg`、`id_rsa`、`*.pem/*.key/.env`。完全权限也不放开 —— 那不是能力，是事故。
3. **写前备份**：覆盖已有文件先写 `<name>.bak-<ts>`；**不提供删除**。

## 文档解析（不引重依赖）

`.docx` 用 zip+正则；`.pptx` 同理取 `<a:t>`；`.xlsx` 走 openpyxl（只读、data_only）；
`.pdf` 走 pypdf（前 60 页、无文本层时如实说是扫描件）；`.doc/.xls/.ppt` 老二进制格式
一律提示"另存为新格式"，不硬解二进制。

落盘：`data/agent_perm.json`（升级不动数据目录）。
"""
from __future__ import annotations

import json
import os
import re
import time
import zipfile

from config import DATA_DIR

_BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))   # backend/services/agent_core/x.py → 仓库根
PERM_FILE = os.path.join(str(DATA_DIR), "agent_perm.json")
SANDBOX = os.path.join(str(DATA_DIR), "agent_workspace")

LEVELS = ("read", "scoped", "full")
LEVEL_INFO = {
    "read": "仅阅读：仅可读取授权目录，所有写入请求一律拒绝",
    "scoped": "授权文件夹：可读取授权目录，写入仅限授权文件夹内",
    "full": "完全权限：全盘可读写（系统目录与密钥文件仍然拒绝）",
}

# 执行命令是独立于"文件读写"的一档（第 100 批）：
# 文件权限管的是路径，命令能干什么和路径无关 —— 一条 pip install 就能改环境。
# 三档与 shell.py 的 EXEC_INFO 对应，默认 ask（只读命令直接跑，其余先问）。
EXEC_LEVELS = ("off", "ask", "auto")
EXEC_INFO = {
    "off": "禁止执行：助手不可执行任何命令",
    "ask": "逐条确认（默认）：只读类命令直接执行；安装依赖、写入文件、启动服务需先经确认",
    "auto": "自动执行：不再逐条请求确认，危险命令仍然强制拦截",
}

MAX_READ_BYTES = 400 * 1024
MAX_DOC_BYTES = 30 * 1024 * 1024      # PDF/Office 几十 MB 很正常
MAX_WRITE_BYTES = 800 * 1024
MAX_LIST = 200
MAX_FIND = 60
MAX_PDF_PAGES = 60
MAX_SHEET_ROWS = 400

# 系统/密钥：任何档位都拒（按路径段，小写比较）
HARD_DIRS = {".ssh", ".gnupg", ".aws", ".azure", ".kube", "appdata",
             "windows", "system32", "program files", "program files (x86)",
             "programdata", "$recycle.bin", "system volume information"}
HARD_NAMES = {"ntuser.dat", "id_rsa", "id_ed25519", ".env", ".npmrc", ".netrc",
              "boot.ini", "pagefile.sys", "hiberfil.sys",
              # 本项目的密钥与库：settings.json 里是 enc: 过的模型 Key，
              # 解它的 seed 就在源码里；库里是用户全部文章。读都不给读。
              "settings.json", "agent_perm.json", "config_local.py",
              "content_studio.db", "credentials.json"}
HARD_EXT = {".pem", ".key", ".pfx", ".p12", ".exe", ".dll", ".sys", ".msi",
            # 数据文件：Agent 要写作走服务层，不需要直接摸 sqlite
            ".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3"}

# "别在里面乱翻"的目录：仅 read/scoped 档拦，full 档放开
SOFT_DIRS = {"node_modules", ".git", "__pycache__", ".venv", "venv"}

TEXT_EXT = {".txt", ".md", ".markdown", ".json", ".jsonl", ".csv", ".tsv", ".log",
            ".yaml", ".yml", ".ini", ".toml", ".cfg", ".conf", ".xml", ".html",
            ".htm", ".css", ".scss", ".js", ".mjs", ".cjs", ".ts", ".vue", ".jsx",
            ".tsx", ".py", ".sql", ".sh", ".bat", ".ps1", ".svg", ".srt", ".tex"}
DOC_EXT = {".docx", ".pptx", ".xlsx", ".xlsm"}
PDF_EXT = {".pdf"}
LEGACY_EXT = {".doc": "Word 97-2003", ".xls": "Excel 97-2003", ".ppt": "PPT 97-2003"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}


def _home(*parts: str) -> str:
    return os.path.join(os.path.expanduser("~"), *parts)


def _defaults() -> dict:
    read = [_BASE, str(DATA_DIR), _home("Desktop"), _home("Documents"), _home("Downloads")]
    return {"level": "scoped", "exec": "ask",
            "read": [p for p in read if os.path.isdir(p)],
            "write": [SANDBOX]}


def _read_raw() -> dict:
    if not os.path.isfile(PERM_FILE):
        return {}
    try:
        return json.load(open(PERM_FILE, encoding="utf-8"))
    except Exception:
        return {}


def load_perm() -> dict:
    """读授权配置；文件不存在就给默认值（补建沙箱）。老文件没有 level 就按 scoped。"""
    os.makedirs(SANDBOX, exist_ok=True)
    d = _defaults()
    raw = _read_raw()
    if raw:
        try:
            lv = str(raw.get("level") or "scoped")
            d["level"] = lv if lv in LEVELS else "scoped"
            ev = str(raw.get("exec") or "ask")
            d["exec"] = ev if ev in EXEC_LEVELS else "ask"
            for k in ("read", "write"):
                if isinstance(raw.get(k), list):
                    d[k] = [str(x) for x in raw[k] if str(x).strip()]
        except Exception:
            pass
    # 沙箱永远可写（read 档在 resolve 里单独拒写，不靠这里）
    if SANDBOX not in d["write"]:
        d["write"].append(SANDBOX)
    return d


def save_perm(d: dict) -> dict:
    os.makedirs(SANDBOX, exist_ok=True)
    lv = str(d.get("level") or "scoped")
    # exec 没传就保留原值 —— 文件权限面板只提交 level/read/write，
    # 不能因为它没带 exec 就把用户的命令执行档位重置回默认。
    old_exec = str(_read_raw().get("exec") or "ask")
    ev = str(d.get("exec") or old_exec)
    out = {"level": lv if lv in LEVELS else "scoped",
           "exec": ev if ev in EXEC_LEVELS else "ask",
           "read": [str(x).strip() for x in (d.get("read") or []) if str(x).strip()],
           "write": [str(x).strip() for x in (d.get("write") or []) if str(x).strip()],
           "saved": time.time()}
    if SANDBOX not in out["write"]:
        out["write"].append(SANDBOX)
    tmp = PERM_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(tmp, PERM_FILE)
    return out


def _norm(p: str) -> str:
    """归一化：展开 ~ 与环境变量，realpath，Windows 下折大小写。"""
    p = os.path.expandvars(os.path.expanduser(str(p or "").strip().strip('"')))
    if not p:
        return ""
    p = os.path.realpath(os.path.abspath(p))
    return p.lower() if os.name == "nt" else p


def _inside(path: str, root: str) -> bool:
    path, root = _norm(path), _norm(root)
    if not path or not root:
        return False
    return path == root or path.startswith(root.rstrip("\\/") + os.sep)


def _blocked(path: str, level: str = "scoped") -> str:
    """返回命中的敏感段（空串=放行）。系统/密钥任何档位都拦。"""
    p = str(path or "").replace("\\", "/").lower()
    for seg in p.split("/"):
        if seg in HARD_DIRS:
            return seg
        if seg in SOFT_DIRS and level != "full":
            return seg
    name = os.path.basename(p)
    if name in HARD_NAMES or name.startswith(".env"):
        return name
    ext = os.path.splitext(name)[1]
    if ext in HARD_EXT:
        return ext
    return ""


def resolve(path: str, mode: str = "read") -> tuple[str, str]:
    """把用户/模型给的路径判成可用的绝对路径。返回 (abs, error)。"""
    raw = str(path or "").strip().strip('"')
    if not raw:
        return "", "路径为空"
    if raw.startswith("~") or not os.path.isabs(raw):
        # 相对路径只允许落在可写沙箱里（模型说 "a.md" 就放沙箱，别乱猜 CWD）
        raw = os.path.join(SANDBOX, raw.lstrip(".\\/")) if not raw.startswith("~") else raw
    abs_p = os.path.realpath(os.path.abspath(os.path.expanduser(raw)))
    perm = load_perm()
    level = perm["level"]
    if mode == "write" and level == "read":
        return "", ("当前是「仅阅读」权限，不能写文件。要写请到 设置 → 工作室助手 → 文件权限 "
                    "切到「授权文件夹」并添加目录。")
    hit = _blocked(abs_p, level)
    if hit:
        return "", f"这个位置不允许访问（命中敏感项：{hit}）"
    if level == "full":
        return abs_p, ""
    roots = perm["write"] if mode == "write" else (perm["read"] + perm["write"])
    if not any(_inside(abs_p, r) for r in roots):
        where = "可写目录" if mode == "write" else "可读目录"
        return "", (f"不在{where}范围内：{abs_p}\n"
                    f"要放开请到 设置 → 工作室助手 → 文件权限 里添加该文件夹。")
    return abs_p, ""


# ---------------- 文档解析 ----------------

def _extract_docx(p: str) -> str:
    """docx 是 zip，正文在 word/document.xml —— 不装 python-docx。"""
    with zipfile.ZipFile(p) as z:
        xml = z.read("word/document.xml").decode("utf-8", "ignore")
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    xml = re.sub(r"<[^>]+>", "", xml)
    xml = (xml.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
              .replace("&quot;", '"').replace("&apos;", "'"))
    return re.sub(r"\n{3,}", "\n\n", xml).strip()


def _extract_pptx(p: str) -> str:
    """pptx 每页文字在 ppt/slides/slideN.xml 的 <a:t> 里，按页码顺序拼。"""
    out = []
    with zipfile.ZipFile(p) as z:
        names = sorted((n for n in z.namelist()
                        if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                       key=lambda n: int(re.search(r"(\d+)", n).group(1)))
        for i, n in enumerate(names, 1):
            xml = z.read(n).decode("utf-8", "ignore")
            texts = re.findall(r"<a:t>(.*?)</a:t>", xml, re.S)
            body = "\n".join(t.strip() for t in texts if t.strip())
            if body:
                out.append(f"【第 {i} 页】\n{body}")
    text = "\n\n".join(out)
    text = (text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                .replace("&quot;", '"').replace("&apos;", "'"))
    return text.strip()


def _extract_xlsx(p: str) -> str:
    """xlsx 用 openpyxl 只读模式；每张表最多 400 行，够助手看懂结构。"""
    try:
        import openpyxl
    except Exception:
        return ""
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    out = []
    try:
        for ws in wb.worksheets:
            rows = []
            for r, row in enumerate(ws.iter_rows(values_only=True)):
                if r >= MAX_SHEET_ROWS:
                    rows.append(["…（后面还有，已截断）"])
                    break
                cells = ["" if c is None else str(c).strip() for c in row]
                if any(cells):
                    rows.append(cells)
            if rows:
                out.append(f"【工作表：{ws.title}】\n" + "\n".join(" | ".join(r) for r in rows))
    finally:
        try:
            wb.close()
        except Exception:
            pass
    return "\n\n".join(out)


def _extract_pdf(p: str) -> str:
    """pypdf 抽文本层；扫描件没有文本层时返回空串，调用方如实说明。"""
    try:
        from pypdf import PdfReader
    except Exception:
        return ""
    reader = PdfReader(p)
    out, pages = [], min(len(reader.pages), MAX_PDF_PAGES)
    for i in range(pages):
        try:
            t = reader.pages[i].extract_text() or ""
        except Exception:
            t = ""
        t = t.strip()
        if t:
            out.append(f"【第 {i + 1} 页】\n{t}")
    return "\n\n".join(out)


def read_text(path: str, *, start: int = 0, max_chars: int = 20000,
              visual: bool = False, pages: str = "",
              max_pages: int = 3) -> dict:
    """读一个文件 → {"ok","path","text","chars","truncated","kind"}。

    visual=True 时**不抽文本**，改成把文档渲染成页图（第 83 批）：
        Word/PPT/Excel → PDF → PNG，PDF 直接转 PNG，图片就是它自己。
    这是"像人一样看文件"的入口 —— 扫描件、图文混排、复杂表格都靠它。
    """
    abs_p, err = resolve(path, "read")
    if err:
        return {"ok": False, "error": err}
    if os.path.isdir(abs_p):
        return {"ok": False, "error": "这是文件夹，用 list_dir 列内容"}
    if not os.path.isfile(abs_p):
        return {"ok": False, "error": f"文件不存在：{abs_p}"}
    size = os.path.getsize(abs_p)
    ext = os.path.splitext(abs_p)[1].lower()
    limit = (MAX_DOC_BYTES if (ext in DOC_EXT or ext in PDF_EXT or
                               ext in LEGACY_EXT or ext in IMAGE_EXT)
             else MAX_READ_BYTES)
    if size > limit:
        return {"ok": False,
                "error": f"文件太大（{size // 1024}KB > {limit // 1024}KB），"
                         f"请先裁剪，或只读其中一部分"}
    # ── 看图模式：直接渲染成页图，交给视觉通道（不抽文本）──
    # 放在"图片不支持读文字"的拦截之前：图片在视觉模式下就是"一页"。
    if visual:
        from services.agent_core import docvision
        r = docvision.render(abs_p, pages=pages, max_pages=max_pages)
        if not r.get("ok"):
            return {"ok": False, "kind": ext.lstrip("."),
                    "error": r.get("error") or "渲染失败"}
        r["ok"] = True
        r["visual"] = True
        r["path"] = abs_p
        r.setdefault("kind", ext.lstrip("."))
        return r
    if ext in IMAGE_EXT:
        return {"ok": False, "kind": "image",
                "error": "这是图片，用 see_image 看内容；读文字请先 OCR 或让人工说明"}
    try:
        if ext == ".docx":
            text, kind = _extract_docx(abs_p), "docx"
            if not text.strip():
                # 正文全是图片的 Word（扫描件贴进去的）也会抽成空串
                return {"ok": False, "kind": "docx", "need_vision": True,
                        "error": "这份 Word 抽不出文字（正文是图片）。"
                                 "用 see_doc 一页页看图读"}
        elif ext == ".pptx":
            text, kind = _extract_pptx(abs_p), "pptx"
            if not text.strip():
                return {"ok": False, "kind": "pptx", "need_vision": True,
                        "error": "这份 PPT 每页只有图，没有文字。用 see_doc 看页图"}
        elif ext in (".xlsx", ".xlsm"):
            text, kind = _extract_xlsx(abs_p), "xlsx"
            if not text:
                return {"ok": False,
                        "error": "Excel 解析失败（没装 openpyxl 或文件损坏）"}
        elif ext == ".pdf":
            text, kind = _extract_pdf(abs_p), "pdf"
            # 不要用"字数少"判扫描件：一页封面可能只有十几个字。
            # 真正没有文本层时 pypdf 返回空串。
            if not text.strip():
                return {"ok": False, "kind": "pdf", "need_vision": True,
                        "error": "这个 PDF 没有文本层（扫描件/图片版）。"
                                 "用 see_doc 一页页看图读，或者让我直接 OCR"}
        elif ext in LEGACY_EXT:
            # 老二进制格式（.doc/.xls/.ppt）：本机 Office 能转 PDF，就先转再抽，
            # 别再让用户手动"另存为"——那是把麻烦推回给人。
            from services.agent_core import docvision
            conv = docvision.ensure_pdf(abs_p)
            if not conv.get("ok"):
                return {"ok": False, "need_vision": True,
                        "error": conv.get("error") or "转换失败"}
            text, kind = _extract_pdf(conv["pdf"]), ext.lstrip(".")
            if not text.strip():
                return {"ok": False, "kind": kind, "need_vision": True,
                        "error": f"{LEGACY_EXT[ext]} 转成 PDF 后没有文本层，"
                                 f"用 see_doc 看页图读"}
        elif ext in TEXT_EXT or ext == "":
            with open(abs_p, "r", encoding="utf-8", errors="replace") as f:
                text, kind = f.read(), "text"
        else:
            return {"ok": False,
                    "error": f"暂不支持读 {ext} 类型（支持文本/Word/PDF/Excel/PPT）；"
                             f"需要的话先转成 txt/md"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    start = max(0, int(start or 0))
    body = text[start:start + max(1, int(max_chars or 20000))]
    return {"ok": True, "path": abs_p, "kind": kind, "chars": len(text),
            "start": start, "text": body,
            "truncated": start + len(body) < len(text)}


def list_dir(path: str, limit: int = 60) -> dict:
    abs_p, err = resolve(path or ".", "read")
    if err:
        return {"ok": False, "error": err}
    if not os.path.isdir(abs_p):
        return {"ok": False, "error": f"不是文件夹：{abs_p}"}
    level = load_perm()["level"]
    items = []
    try:
        with os.scandir(abs_p) as it:
            for i, e in enumerate(it):
                if i >= max(1, min(MAX_LIST, int(limit or 60))):
                    break
                try:
                    st = e.stat()
                except OSError:
                    continue
                if _blocked(e.path, level):
                    continue
                items.append({"name": e.name,
                              "dir": e.is_dir(),
                              "size": 0 if e.is_dir() else st.st_size,
                              "mtime": int(st.st_mtime)})
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    items.sort(key=lambda x: (not x["dir"], x["name"].lower()))
    return {"ok": True, "path": abs_p, "items": items, "count": len(items)}


def find_files(pattern: str, root: str = "", limit: int = 20) -> dict:
    """按文件名/扩展名找文件（最多 3 层，不跟符号链接）。"""
    base, err = resolve(root or SANDBOX, "read")
    if err:
        return {"ok": False, "error": err}
    if not os.path.isdir(base):
        return {"ok": False, "error": f"不是文件夹：{base}"}
    pat = (pattern or "").strip().lower()
    if not pat:
        return {"ok": False, "error": "给个关键词或 *.md 这样的模式"}
    limit = max(1, min(MAX_FIND, int(limit or 20)))
    level = load_perm()["level"]
    hits = []
    for dirpath, dirnames, filenames in os.walk(base):
        rel = os.path.relpath(dirpath, base)
        if rel != "." and rel.count(os.sep) >= 2:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames
                       if not _blocked(os.path.join(dirpath, d), level)]
        for fn in filenames:
            if _blocked(os.path.join(dirpath, fn), level):
                continue
            if pat.startswith("*."):
                if not fn.lower().endswith(pat[1:]):
                    continue
            elif pat not in fn.lower():
                continue
            full = os.path.join(dirpath, fn)
            try:
                st = os.stat(full)
            except OSError:
                continue
            hits.append({"path": full, "size": st.st_size, "mtime": int(st.st_mtime)})
            if len(hits) >= limit:
                break
        if len(hits) >= limit:
            break
    hits.sort(key=lambda x: -x["mtime"])
    return {"ok": True, "root": base, "pattern": pattern, "items": hits,
            "count": len(hits)}


def write_text(path: str, content: str, overwrite: bool = False) -> dict:
    """写文件：按权限档判目录；覆盖前自动备份。不提供删除。"""
    abs_p, err = resolve(path, "write")
    if err:
        return {"ok": False, "error": err}
    # 源码不能直接改：改了没人校验、崩了没人回滚。
    # 要走 services/selfupgrade.py 的 begin→validate→apply（带快照与启动哨兵）。
    _base = _norm(_BASE)
    if _norm(abs_p).startswith(_base + os.sep):
        rel = os.path.relpath(abs_p, _BASE).replace("\\", "/")
        if rel.startswith(("backend/", "frontend/src/")) or rel == "VERSION.txt":
            return {"ok": False, "error":
                    f"不能直接改线上源码（{rel}）。请走升级链路："
                    f"upgrade_begin → upgrade_write → upgrade_validate → upgrade_apply；"
                    f"它会先存快照，起不来自动回滚。"}
    if os.path.isdir(abs_p):
        return {"ok": False, "error": "目标是文件夹，请给文件名"}
    data = content if isinstance(content, str) else str(content or "")
    if len(data.encode("utf-8")) > MAX_WRITE_BYTES:
        return {"ok": False,
                "error": f"内容太大（>{MAX_WRITE_BYTES // 1024}KB），请拆成几个文件"}
    exists = os.path.isfile(abs_p)
    if exists and not overwrite:
        return {"ok": False, "exists": True,
                "error": f"文件已存在：{abs_p}。确认要覆盖就带 overwrite=true 再调一次"}
    backup = ""
    try:
        os.makedirs(os.path.dirname(abs_p) or ".", exist_ok=True)
        if exists:
            backup = abs_p + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
            with open(abs_p, "rb") as src, open(backup, "wb") as dst:
                dst.write(src.read())
        tmp = abs_p + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(data)
        os.replace(tmp, abs_p)
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    return {"ok": True, "path": abs_p, "bytes": len(data.encode("utf-8")),
            "created": not exists, "backup": backup}


# ---------------- 文档附件（对话里发文件）----------------

ATTACH_EXT = TEXT_EXT | DOC_EXT | PDF_EXT


def extract_attachment(path: str, max_chars: int = 30000) -> dict:
    """把用户发来的文档抽成纯文本（对话附件用）。只读，不看权限目录以外的东西。"""
    a = read_text(path, max_chars=max_chars)
    if not a.get("ok"):
        return a
    return {"ok": True, "name": os.path.basename(a["path"]), "kind": a.get("kind"),
            "chars": a.get("chars"), "text": a.get("text"),
            "truncated": a.get("truncated"), "path": a["path"]}
