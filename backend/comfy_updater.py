"""内置 ComfyUI 升级执行链（② 域 B apply，P3-3）。

与 app_updater.py 的分工：
  - app_updater 换【我们的代码】（backend/ frontend/ VERSION.txt）→ 升级后重启**后端**；
  - 本模块换【内置 ComfyUI】（内核代码 + 受管插件）→ 升级后重启 **ComfyUI（8188）**。
  后端进程不重启，因此**不需要 detached updater 进程**——同步执行即可
  （FastAPI 自动丢线程池，不堵事件循环；并发由 _APPLY_LOCK 防重入）。

数据位铁律（与打包端 _make_release.py 双向 enforce）：
  models/ input/ output/ user/ temp/ extra_model_paths.yaml / 用户自装插件
  【绝不进包、绝不被碰】。包内只有受管条目，替换是覆盖式叠加——
  清单外（用户自装）的 custom_nodes 条目天然不受影响。

重启命令：与 start.bat 第 85 行一致（内嵌 python + 清 PYTHONPATH，pitfalls #66④），
可用环境变量 COMFY_LAUNCH_OVERRIDE 覆盖（JSON: {"exe":..., "args":[...], "cwd":...}）。

状态/备份/暂存目录（都在 data/ 下，升级不碰）：
  data/comfy_update_status.json   状态机（idle→downloading→...→applied/rolled_back/error）
  data/comfy_update_staging/      下载的 comfy-*.zip
  data/comfy_update_backup/       被覆盖文件的备份（回滚用）
  data/comfy_update_staging/comfy_updater.log  运行日志

CLI：
  python comfy_updater.py apply <pack.zip> [pack_name]   # 停→备份→替换→重启
  python comfy_updater.py rollback                       # 还原备份并重启
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

try:
    from config import COMFYUI_DIR
except Exception:
    COMFYUI_DIR = None

BACKEND_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("CS_DATA_DIR", "").strip() or (BACKEND_DIR.parent / "data"))
STAGING = DATA_DIR / "comfy_update_staging"
BACKUP_ROOT = DATA_DIR / "comfy_update_backup"
STATUS_FILE = DATA_DIR / "comfy_update_status.json"
LOG_FILE = STAGING / "comfy_updater.log"
MANAGED_FILE = (Path(COMFYUI_DIR) / "managed_plugins.txt") if COMFYUI_DIR else None

COMFY_PORT = int(os.environ.get("CS_COMFY_PORT", "8188"))
COMFY_WINDOW_TITLE = "ComfyUI*"
# 窗口标题杀仅对默认端口 8188 生效（start.bat 同款实例）；测试用非默认端口时
# 不走标题杀，避免误杀用户正在跑的真实 ComfyUI。
KILL_BY_TITLE = COMFY_PORT == 8188
READY_TIMEOUT = 150          # 冷启动 60-75s（pitfalls #66⑤），留足
_APPLY_LOCK = __import__("threading").Lock()

# 重启命令（start.bat 同款；env 覆盖用）
DEFAULT_LAUNCH = {
    "exe": "python/python.exe",
    "args": ["-u", "main.py", "--port", "8188", "--enable-cors-header", "--highvram"],
    "cwd": ".",
}


# ===== 状态 / 日志 =====

def read_status() -> dict:
    if not STATUS_FILE.exists():
        return {"state": "idle", "message": ""}
    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"state": "idle", "message": ""}


def write_status(state: str, message: str = "", **extra) -> dict:
    st = {"state": state, "message": message,
          "ts": datetime.now().isoformat(timespec="seconds")}
    st.update(extra)
    tmp = STATUS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATUS_FILE)
    return st


def _log(msg: str):
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    try:
        STAGING.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass
    print(line, flush=True)


# ===== 进程 / 端口控制（教训：text=True 在中文 Windows 炸 reader 线程，pitfalls #67⑤）=====

def _netstat_lines():
    try:
        r = subprocess.run(["netstat", "-ano"], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return (r.stdout or b"").decode("utf-8", "replace").splitlines()
    except Exception:
        return []


def _listener_pids(port: int):
    """监听指定端口的进程 PID 集合（兼容 127.0.0.1 / 0.0.0.0 / IPv6）。"""
    pids = set()
    for line in _netstat_lines():
        if "LISTENING" not in line:
            continue
        parts = line.split()
        if len(parts) < 4:
            continue
        m = re.search(r":(\d+)$", parts[1])          # 127.0.0.1:8188 / [::]:8188
        if not m or int(m.group(1)) != port:
            continue
        if parts[-1].isdigit():
            pids.add(int(parts[-1]))
    return pids


def _taskkill(pid: int):
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def kill_comfy(rounds: int = 3):
    """停 ComfyUI：先杀端口监听进程树；端口杀不干净才按窗口标题兜底。

    ⚠️ 标题杀是双刃剑：用户可能另开着别的 ComfyUI（如秋叶启动器那份），
    窗口标题同样是 "ComfyUI" —— 无条件标题杀会误杀（2026-10-24 实测踩中，
    测试第一版把用户真 ComfyUI 杀了）。因此标题杀【只在端口杀不干净时兜底】，
    且仅对默认端口 8188 生效（KILL_BY_TITLE）。
    """
    for _ in range(rounds):
        for pid in _listener_pids(COMFY_PORT):
            _taskkill(pid)
        time.sleep(0.8)
        if not _listener_pids(COMFY_PORT):
            return True
    if KILL_BY_TITLE:
        subprocess.run(["taskkill", "/FI", f"WINDOWTITLE eq {COMFY_WINDOW_TITLE}", "/F", "/T"],
                       capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        time.sleep(0.8)
    return not _listener_pids(COMFY_PORT)


def comfy_ready() -> bool:
    """探测 8188（禁代理：用户开着代理软件时 urllib 会 502 遮真态，pitfalls #67⑧）。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{COMFY_PORT}/system_stats", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


# ===== 下载 / 安检 =====

def download_stage(pack: str, url: str, expect_sha256: str = "") -> dict:
    """下载/复制 comfy-*.zip 到 data/comfy_update_staging/<pack>.zip 并校验 sha256。"""
    write_status("downloading", f"正在下载 {pack}")
    STAGING.mkdir(parents=True, exist_ok=True)
    target = STAGING / f"{pack}.zip"
    tmp = STAGING / f"{pack}.zip.part"
    try:
        if url.startswith(("http://", "https://")):
            if not expect_sha256:
                return {"ok": False, "error": "远程发布包必须提供 sha256（清单缺字段），已中止"}
            req = urllib.request.Request(url, headers={"User-Agent": "ContentStudio-ComfyUpdater"})
            with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as f:
                shutil.copyfileobj(resp, f, length=1 << 20)
        elif url.startswith("file://"):
            src = Path(urllib.request.url2pathname(url[7:]))
            if not src.exists():
                return {"ok": False, "error": f"本地发布包不存在: {src}"}
            shutil.copyfile(src, tmp)
        else:
            src = Path(url)
            if not src.exists():
                return {"ok": False, "error": f"本地发布包不存在: {src}"}
            shutil.copyfile(src, tmp)
        os.replace(tmp, target)
    except Exception as e:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        write_status("error", f"下载失败: {e}")
        return {"ok": False, "error": str(e)}

    write_status("verifying", "正在校验完整性（sha256）…")
    import hashlib
    h = hashlib.sha256()
    with open(target, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    got = h.hexdigest()
    if expect_sha256 and got.lower() != expect_sha256.lower():
        target.unlink(missing_ok=True)
        write_status("error", "sha256 校验失败，已删除下载文件（未动任何程序文件）")
        return {"ok": False, "error": "sha256 校验失败"}
    write_status("downloaded", f"{pack} 已就绪，等待执行升级",
                 pack=pack, size=target.stat().st_size, sha256=got)
    return {"ok": True, "path": str(target), "sha256": got, "size": target.stat().st_size}


def audit_pack(zip_path: Path, pack: str) -> dict:
    """解压前强制安检（与 _make_release.py 的禁入规则同向）。

    包内 arcname 一律带 "ComfyUI/" 前缀（target=./ComfyUI，解压基线是安装根）。
    comfy-core：禁出现保留项/用户配置/插件目录/python 环境；必须含 main.py。
    comfy-plugins：所有条目必须在 ComfyUI/custom_nodes/ 下；无数据位/缓存。
    顺序：先查禁入（错误信息才准），再查必备文件。
    """
    KEEP = ("ComfyUI/models/", "ComfyUI/input/", "ComfyUI/output/", "ComfyUI/user/",
            "ComfyUI/temp/", "ComfyUI/custom_nodes/", "ComfyUI/python/")
    try:
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
    except Exception as e:
        return {"ok": False, "error": f"zip 无法读取: {e}"}
    if pack == "comfy-core":
        for n in names:
            if n in ("ComfyUI/extra_model_paths.yaml", "ComfyUI/managed_plugins.txt"):
                return {"ok": False, "error": f"发布包含配置/清单文件: {n}，已拒绝"}
            if any(n.startswith(p) for p in KEEP):
                return {"ok": False, "error": f"发布包含保留项/插件目录: {n}，已拒绝升级"}
        if "ComfyUI/main.py" not in names:
            return {"ok": False, "error": "comfy-core 包缺少 ComfyUI/main.py"}
    elif pack == "comfy-plugins":
        for n in names:
            if not n.startswith("ComfyUI/custom_nodes/"):
                return {"ok": False, "error": f"comfy-plugins 包含 custom_nodes 之外的条目: {n}"}
    else:
        return {"ok": False, "error": f"未知包类型: {pack}（只支持 comfy-core / comfy-plugins）"}
    for n in names:
        if any(pat in n for pat in ("__pycache__", ".pyc", ".db", "/uploads/")):
            return {"ok": False, "error": f"发布包含数据位/缓存条目: {n}，已拒绝升级"}
        if n.startswith("/") or ".." in Path(n).parts:
            return {"ok": False, "error": f"发布包含可疑路径: {n}"}
    return {"ok": True, "entries": names}


def _rel_in_comfy(name: str):
    """包内 arcname → ComfyUI 目录内的相对路径（剥离 'ComfyUI/' 前缀）。

    包的目标路径是 ./ComfyUI（相对安装根），而本模块只知道 COMFYUI_DIR，
    所以解压/备份都以 COMFYUI_DIR 为基线、剥前缀对齐——这样无论 ComfyUI
    被安装/指向哪里（legacy / plugins/ / COMFYUI_PATH 指针）都正确。
    """
    if name.startswith("ComfyUI/"):
        return name[len("ComfyUI/"):]
    return None


# ===== 备份 / 替换 / 回滚 =====

def _safe_join(base: Path, name: str) -> Path:
    """zip 条目名 → base 下的安全路径（拒绝对路径/.. 逃逸）。"""
    p = (base / name).resolve()
    if base.resolve() not in p.parents and p != base.resolve():
        raise ValueError(f"路径逃逸: {name}")
    return p


def backup_targets(names, comfy: Path) -> Path:
    """把【将被覆盖且已存在】的文件复制进备份目录（保留相对路径），返回备份目录。"""
    bdir = BACKUP_ROOT / f"comfy-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    n = 0
    for name in names:
        if name.endswith("/"):
            continue
        rel = _rel_in_comfy(name)
        if rel is None:
            continue
        tgt = _safe_join(comfy, rel)
        if tgt.exists() and tgt.is_file():
            dst = bdir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(tgt, dst)
            n += 1
    if n:
        (bdir / "_count.txt").write_text(str(n), encoding="utf-8")
    return bdir


def extract_pack(zip_path: Path, pack: str) -> int:
    """覆盖式解压（只写包内条目；保留项/用户自装插件天然不动）。

    基线是 COMFYUI_DIR + 剥离 'ComfyUI/' 前缀（见 _rel_in_comfy）。
    """
    comfy = Path(COMFYUI_DIR)
    n = 0
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            rel = _rel_in_comfy(info.filename)
            if rel is None:
                raise ValueError(f"包内含非 ComfyUI 条目: {info.filename}")
            tgt = _safe_join(comfy, rel)
            tgt.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(tgt, "wb") as dst:
                shutil.copyfileobj(src, dst, length=1 << 20)
            n += 1
    return n


def rollback_latest() -> dict:
    """从最新备份还原（与 app_updater 同模式：只还原被覆盖的文件）。"""
    if not BACKUP_ROOT.is_dir():
        return {"ok": False, "error": "没有可回滚的备份"}
    dirs = sorted((d for d in BACKUP_ROOT.iterdir() if d.is_dir()),
                  key=lambda d: d.name, reverse=True)
    if not dirs:
        return {"ok": False, "error": "没有可回滚的备份"}
    bdir = dirs[0]
    comfy = Path(COMFYUI_DIR)
    n = 0
    for p in sorted(bdir.rglob("*")):
        if not p.is_file() or p.name == "_count.txt":
            continue
        rel = p.relative_to(bdir)
        tgt = comfy / rel
        tgt.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, tgt)
        n += 1
    return {"ok": True, "restored": n, "backup": str(bdir)}


# ===== 重启 ComfyUI =====

def _launch_spec():
    """重启命令：默认 DEFAULT_LAUNCH；环境变量 COMFY_LAUNCH_OVERRIDE（JSON）可覆盖。"""
    spec = dict(DEFAULT_LAUNCH)
    ov = os.environ.get("COMFY_LAUNCH_OVERRIDE", "").strip()
    if ov:
        try:
            spec.update(json.loads(ov))
        except Exception:
            pass
    return spec


def restart_comfy() -> bool:
    """拉起 ComfyUI（新控制台窗口，用户看得见日志；清 PYTHONPATH 防 ABI 污染）。"""
    comfy = Path(COMFYUI_DIR)
    spec = _launch_spec()
    exe = comfy / spec["exe"] if not os.path.isabs(spec["exe"]) else Path(spec["exe"])
    if not exe.exists():
        _log(f"restart_comfy: 找不到 {exe}")
        return False
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)          # pitfalls #66④：venv 3.12 包会污染 ComfyUI 的 3.13
    cwd = comfy / spec.get("cwd", ".")
    try:
        subprocess.Popen(
            [str(exe)] + list(spec["args"]),
            cwd=str(cwd), env=env,
            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            close_fds=True,
        )
        return True
    except Exception as e:
        _log(f"restart_comfy failed: {e}")
        return False


def wait_ready(timeout: int = READY_TIMEOUT) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if comfy_ready():
            return True
        time.sleep(2)
    return False


# ===== 主管线 =====

def apply_pack(pack: str) -> dict:
    """停 ComfyUI → 安检 → 备份 → 替换 → 重启 → 就绪校验；任一步失败自动回滚。"""
    if not COMFYUI_DIR or not Path(COMFYUI_DIR).is_dir():
        return {"ok": False, "error": "未找到内置 ComfyUI 目录"}
    with _APPLY_LOCK:
        zip_path = STAGING / f"{pack}.zip"
        if not zip_path.exists():
            return {"ok": False, "error": f"没有已下载的 {pack}，请先下载"}

        write_status("applying", "正在结束 ComfyUI…")
        if not kill_comfy():
            write_status("error", "ComfyUI 未能退出，已中止升级（未动任何文件）")
            return {"ok": False, "error": "ComfyUI 未能退出"}

        audit = audit_pack(zip_path, pack)
        if not audit.get("ok"):
            _restart_only("安全校验拒绝")
            write_status("error", f"安全校验拒绝: {audit.get('error')}")
            return {"ok": False, "error": audit.get("error")}

        write_status("applying", "正在备份受管文件…")
        comfy = Path(COMFYUI_DIR)
        bdir = backup_targets(audit["entries"], comfy)

        write_status("applying", "正在安装…")
        try:
            n = extract_pack(zip_path, pack)
        except Exception as e:
            rb = rollback_latest()
            _restart_only("安装失败")
            write_status("rolled_back", f"安装失败已回滚（还原 {rb.get('restored', 0)} 个文件）: {e}")
            return {"ok": False, "error": str(e)}

        write_status("applying", "正在重启 ComfyUI…")
        if not restart_comfy() or not wait_ready():
            rb = rollback_latest()
            restart_comfy()
            ok2 = wait_ready()
            if not ok2:
                write_status("error", f"新版本启动失败且回滚后也未就绪，请手动检查（备份 {bdir}）")
                return {"ok": False, "error": "启动失败且回滚后未就绪"}
            write_status("rolled_back", f"新版本启动失败，已回滚（还原 {rb.get('restored', 0)} 个文件）")
            return {"ok": False, "error": "新版本启动失败（已回滚）"}

        st = write_status("applied", f"{pack} 升级完成（{n} 个文件），ComfyUI 已重启",
                          pack=pack, backup=str(bdir))
        return {"ok": True, "status": st}


def rollback() -> dict:
    """一键回滚到最近一次升级前的备份（停 → 还原 → 重启）。"""
    if not COMFYUI_DIR:
        return {"ok": False, "error": "未找到内置 ComfyUI 目录"}
    with _APPLY_LOCK:
        write_status("rolling_back", "正在回滚…")
        if not kill_comfy():
            write_status("error", "ComfyUI 未能退出，回滚中止")
            return {"ok": False, "error": "ComfyUI 未能退出"}
        rb = rollback_latest()
        if not rb.get("ok"):
            _restart_only("回滚中止")
            write_status("error", rb.get("error", "回滚失败"))
            return rb
        if not restart_comfy() or not wait_ready():
            write_status("error", f"回滚后启动失败（还原了 {rb.get('restored', 0)} 个文件），请手动检查")
            return {"ok": False, "error": "回滚后启动失败"}
        write_status("rolled_back", f"已回滚（还原 {rb.get('restored', 0)} 个文件）", backup=rb.get("backup"))
        return {"ok": True, "restored": rb.get("restored", 0)}


def _restart_only(reason: str):
    """失败路径：不动文件，只把 ComfyUI 拉回来（升级中止 ≠ 服务停摆）。"""
    _log(f"_restart_only: {reason}")
    restart_comfy()
    wait_ready(timeout=60)


# ===== requirements 重跑（内核/插件升级后依赖变化时；可能数分钟，走后台线程）=====

import threading

_REQ_LOCK = threading.Lock()
_REQ_RUNNING = False


def rerun_requirements() -> dict:
    """后台重装内嵌 Python 的 ComfyUI 依赖（pip install -r requirements.txt
    + manager_requirements.txt）。同步跑会挂死 HTTP 请求 → 线程 + 状态轮询。"""
    global _REQ_RUNNING
    if _REQ_RUNNING:
        return {"ok": False, "error": "正在重装中，请稍候"}
    if not COMFYUI_DIR:
        return {"ok": False, "error": "未找到内置 ComfyUI 目录"}
    comfy = Path(COMFYUI_DIR)
    py = comfy / "python" / "python.exe"
    if not py.exists():
        return {"ok": False, "error": "找不到内嵌 Python（ComfyUI/python/python.exe）"}
    reqs = [r for r in (comfy / "requirements.txt", comfy / "manager_requirements.txt") if r.exists()]
    if not reqs:
        return {"ok": False, "error": "找不到 requirements.txt"}
    with _REQ_LOCK:
        _REQ_RUNNING = True
    threading.Thread(target=_requirements_worker, args=(py, comfy, reqs), daemon=True).start()
    return {"ok": True, "message": "已开始重装依赖（可能需要几分钟），进度见状态行"}


# CUDA 敏感依赖（torch 家族）由 start.bat 的专用 cu130 轮子步骤单独安装，
# 绝不能被普通 `pip install -r requirements.txt` 触碰——否则会把 cu130 换成
# PyPI 默认 CUDA/CPU 构建，直接废掉 RTX 5070 上的 ComfyUI。
# 这里镜像 start.bat 的 findstr /v /x 语义：跳过整行正好是 torch/torchvision/torchaudio 的行
# （torchsde 等非 CUDA 依赖保留，与 start.bat 行为一致）。
_TORCH_ONLY_LINES = {"torch", "torchvision", "torchaudio"}


def _strip_torch_requirements(req_path: Path, logf):
    """返回去掉 torch 家族整行后的临时需求文件；原文件不动。"""
    kept, dropped = [], []
    for line in req_path.read_text(encoding="utf-8").splitlines():
        bare = line.split("#", 1)[0].strip().lower()
        if bare in _TORCH_ONLY_LINES:
            dropped.append(line)
            continue
        kept.append(line)
    tmp = req_path.with_name(req_path.stem + ".notorch" + req_path.suffix)
    tmp.write_text("\n".join(kept) + "\n", encoding="utf-8")
    if dropped:
        logf.write(f"[req-strip] 跳过 CUDA 敏感依赖（由专用 torch 安装步骤处理，不在重跑范围内）: {dropped}\n")
    return tmp


def _requirements_worker(py: Path, comfy: Path, reqs):
    global _REQ_RUNNING
    write_status("installing", "正在重装 Python 依赖（下载量大时可能需要几分钟）…")
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    tmp_reqs = []
    try:
        STAGING.mkdir(parents=True, exist_ok=True)
        cmd = [str(py), "-m", "pip", "install"]
        with open(LOG_FILE, "a", encoding="utf-8") as logf:
            logf.write(f"\n===== requirements 重跑 {datetime.now().isoformat(timespec='seconds')} =====\n")
            for r in reqs:
                tmp = _strip_torch_requirements(Path(r), logf)
                tmp_reqs.append(tmp)
                cmd += ["-r", str(tmp)]
            r = subprocess.run(cmd, cwd=str(comfy), env=env, stdin=subprocess.DEVNULL,
                               stdout=logf, stderr=logf,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 0:
            write_status("applied", "依赖重装完成")
        else:
            write_status("error", f"依赖重装失败（exit {r.returncode}），详见 comfy_updater.log；ComfyUI 功能可能异常")
    except Exception as e:
        write_status("error", f"依赖重装异常: {e}")
    finally:
        for t in tmp_reqs:
            try:
                t.unlink()
            except OSError:
                pass
        with _REQ_LOCK:
            _REQ_RUNNING = False


# ===== CLI =====

if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "apply":
        result = apply_pack(sys.argv[2])
        print(json.dumps(result, ensure_ascii=False))
        sys.exit(0 if result.get("ok") else 1)
    if len(sys.argv) >= 2 and sys.argv[1] == "rollback":
        result = rollback()
        print(json.dumps(result, ensure_ascii=False))
        sys.exit(0 if result.get("ok") else 1)
    print("usage: python comfy_updater.py apply <comfy-core|comfy-plugins> | rollback")
    sys.exit(2)
