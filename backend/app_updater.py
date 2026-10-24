"""应用更新执行器（v3.1-upgrade-strategy.md §5 域 A 流程，P2）。

职责：把「下载 → 校验 → 备份 → 原子替换 → 重启 → 失败回滚」闭环落地。
与 update_check.py（只检测）严格分工：本模块执行破坏性动作，但**永不触碰 data/ 下的用户数据**
（db / uploads / settings.json / learned_templates 一律不动，只写 update_staging/update_backup/update_status.json）。

进程模型（自己替换自己的经典难题）：
  1. 前端调 POST /api/update/apply → 后端写 data/update_staging/pending.json
     → spawn 一个 detached 的 updater 进程（python app_updater.py run）→ 自己 1.2s 后 os._exit(0)
  2. updater 独立进程：杀端口监听者(/T 连 reloader 父进程一起杀，防半截重载)
     → 等端口释放 → 备份将被替换的文件 → 解压 → 校验新 VERSION.txt → 重启后端 → 等端口起来
  3. 任一步失败 → 还原备份 → 重启后端 → status=rolled_back；data/ 用户数据全程零读写

安全闸（解压前强制）：
  - zip 内条目只允许顶层 backend/ 、frontend/ 、VERSION.txt（白名单，来自 _make_release.py 的约定）
  - 禁止 data/ 、ComfyUI/ 、*.db 、learned_templates 、路径穿越 ..
  - 校验 sha256（远程清单必须带；本地演示包也必须带）

运行时自注册：main.py startup 时调 register_runtime() 把 {pid, port, executable, argv, cwd}
写进 data/update_runtime.json，updater 据此用一模一样的命令重启后端（CLI/-c 两种模式均可重建）。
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

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
UPDATER_PY = Path(__file__).resolve()

# ===== 目录（全部在 data/ 下，用户数据区内的"升级工作区"，与 db/uploads 互不干涉） =====
# config.DATA_DIR 可能被 CS_DATA_DIR 覆盖；这里延迟 import 避免循环
def _data_dir() -> Path:
    from config import DATA_DIR
    return Path(DATA_DIR)


def _staging_dir() -> Path:
    d = _data_dir() / "update_staging"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _backup_root() -> Path:
    d = _data_dir() / "update_backup"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _status_file() -> Path:
    return _data_dir() / "update_status.json"


def _runtime_file() -> Path:
    return _data_dir() / "update_runtime.json"


def _updater_log() -> Path:
    return _staging_dir() / "updater.log"


# ===== 状态管理 =====

def read_status() -> dict:
    f = _status_file()
    if not f.exists():
        return {"state": "idle", "message": ""}
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return {"state": "idle", "message": ""}


def write_status(state: str, message: str = "", **extra) -> dict:
    st = {"state": state, "message": message,
          "ts": datetime.now().isoformat(timespec="seconds")}
    st.update(extra)
    tmp = _status_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, _status_file())
    return st


def _log(msg: str):
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    try:
        with open(_updater_log(), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


# ===== 运行时自注册（main.py startup 调用） =====

def _port_from_argv(argv) -> int:
    """从启动参数解析端口（--port N / port=N）。解析不到返回 0（交给扫描）。"""
    args = [str(a) for a in argv]
    for i, a in enumerate(args):
        if a == "--port" and i + 1 < len(args):
            try:
                return int(args[i + 1])
            except ValueError:
                pass
        m = re.search(r"port[=:]\s*(\d{2,5})", a)
        if m:
            return int(m.group(1))
    return 0


def _scan_listener(pid: int):
    """扫本进程监听的 (port, host)。socket 未绑定时扫不到 → (0, '127.0.0.1')。

    ⚠️ uvicorn 的 lifespan startup 早于 socket bind，导入期/startup 事件里调
    register_runtime 往往还扫不到 → 真正的校正靠 main.py 的 middleware
    用 ASGI scope['server']（每个请求自带的权威监听地址）事后写准。
    """
    for line in _run_text(["netstat", "-ano"]).splitlines():
        if "LISTENING" not in line:
            continue
        parts = line.split()
        if not parts or parts[-1] != str(pid):
            continue
        m = re.search(r"(\d+\.\d+\.\d+\.\d+):(\d+)", line)
        if m:
            return int(m.group(2)), m.group(1)
        m = re.search(r"\[([^\]]+)\]:(\d+)", line)      # IPv6：[::1]:8010 / [::]:8010
        if m:
            return int(m.group(2)), m.group(1)
    return 0, "127.0.0.1"


def build_restart_argv(argv, port: int, host: str) -> list:
    """重建启动参数（不含可执行文件本身），供 updater 原样重启后端。

    ⚠️ 绝不能原样重放 sys.argv：`python -c "...code..."` 启动时代码串**不在**
    sys.argv 里（argv == ['-c']），重放等于开一个裸 REPL（stdin=DEVNULL 直接退出）。
    统一重建为规范命令 `-m uvicorn main:app --host H --port P`；
    --reload 仅当原启动带了这个 flag 才保留（start.bat 的开发模式）。
    """
    cmd = ["-m", "uvicorn", "main:app", "--host", host, "--port", str(port)]
    if any(str(a) == "--reload" for a in argv):
        cmd.append("--reload")
    return cmd


def register_runtime(port: int = 0, host: str = "") -> dict:
    """把当前后端进程的启动方式落盘，供 updater 原样重启。

    port/host 可显式传入（middleware 用 scope['server'] 校正时最权威）；
    不传则按 argv → 扫监听端口 → 兜底 8000 的顺序推断。
    """
    pid = os.getpid()
    if not port:
        port = _port_from_argv(sys.argv)
    if not port:
        port, host = _scan_listener(pid)
    if not port:
        port, host = 8000, host or "127.0.0.1"
    rt = {
        "pid": pid,
        "port": int(port),
        "executable": sys.executable,
        "argv": [sys.executable] + build_restart_argv(sys.argv, int(port), host or "127.0.0.1"),
        "cwd": str(BACKEND_DIR),
        "registered_at": datetime.now().isoformat(timespec="seconds"),
    }
    tmp = _runtime_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(rt, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, _runtime_file())
    return rt


def read_runtime() -> dict:
    try:
        return json.loads(_runtime_file().read_text(encoding="utf-8"))
    except Exception:
        return {}


# ===== 下载 + 校验 =====

def sha256_file(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_stage(url: str, expect_sha256: str = "") -> dict:
    """把发布包下载/复制到 data/update_staging/app.zip 并校验 sha256。
    返回 {ok, path, sha256, size, error}。"""
    write_status("downloading", f"正在下载 {url}")
    staging = _staging_dir()
    target = staging / "app.zip"
    tmp = staging / "app.zip.part"
    try:
        if url.startswith(("http://", "https://")):
            if not expect_sha256:
                return {"ok": False, "error": "远程发布包必须提供 sha256（清单缺字段），已中止"}
            req = urllib.request.Request(url, headers={"User-Agent": "ContentStudio-Updater"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as f:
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
    got = sha256_file(target)
    if expect_sha256 and got.lower() != expect_sha256.lower():
        target.unlink(missing_ok=True)
        write_status("error", "sha256 校验失败，已删除下载文件（未动任何程序文件）")
        return {"ok": False, "error": "sha256 校验失败"}
    write_status("downloaded", "发布包已就绪，等待重启完成升级",
                 size=target.stat().st_size, sha256=got)
    return {"ok": True, "path": str(target), "sha256": got,
            "size": target.stat().st_size}


# ===== 打包安检（解压前强制，铁闸） =====

_ALLOWED_TOP = {"backend", "frontend", "VERSION.txt"}
_FORBIDDEN_PAT = re.compile(
    r"(^|/)(data/|ComfyUI/|\.venv/|cowagent/|node_modules/)"      # 数据/引擎/依赖目录
    r"|\.db(-journal|-wal|-shm)?$"                                # 任何 sqlite 库
    r"|learned_templates"                                          # AI 学习库（用户数据）
    r"|(^|/)settings\.json$", re.IGNORECASE)


def audit_zip(zip_path: Path) -> dict:
    """返回 {ok, entries, error}。白名单顶层 + 黑名单特征 + 防路径穿越，三重闸。"""
    try:
        with zipfile.ZipFile(zip_path) as z:
            names = z.namelist()
    except Exception as e:
        return {"ok": False, "entries": [], "error": f"zip 无法读取: {e}"}
    entries = []
    for n in names:
        if n.endswith("/"):
            continue
        top = n.split("/")[0]
        if top not in _ALLOWED_TOP:
            return {"ok": False, "entries": [], "error": f"发布包含不允许的顶层条目: {n}（只允许 backend/ frontend/ VERSION.txt）"}
        if ".." in Path(n).parts or os.path.isabs(n):
            return {"ok": False, "entries": [], "error": f"发布包含可疑路径: {n}"}
        if _FORBIDDEN_PAT.search(n):
            return {"ok": False, "entries": [], "error": f"发布包含数据位/违禁条目: {n}，已拒绝升级"}
        entries.append(n)
    if "VERSION.txt" not in names:
        return {"ok": False, "entries": [], "error": "发布包缺少 VERSION.txt"}
    return {"ok": True, "entries": entries, "error": ""}


# ===== 备份 / 替换 / 回滚 =====

def backup_entries(entries) -> Path:
    """把将被替换的旧文件逐一复制进 data/update_backup/app-<ver>-<ts>/。
    只备份「zip 里有、磁盘上也有」的文件（新增文件无旧版可备）。返回备份目录。"""
    from version import APP_VERSION
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    bdir = _backup_root() / f"app-{APP_VERSION}-{stamp}"
    bdir.mkdir(parents=True, exist_ok=True)
    for rel in entries:
        src = ROOT_DIR / rel
        if src.exists():
            dst = bdir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    return bdir


def extract_zip(zip_path: Path):
    """解压到项目根（zip 内路径即相对根的路径）。返回解压出的文件清单。"""
    written = []
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            target = ROOT_DIR / info.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst, length=1 << 20)
            written.append(info.filename)
    return written


def rollback_backup(bdir: Path) -> int:
    """把备份目录里的旧文件还原回根目录。返回还原文件数。"""
    n = 0
    if not bdir.exists():
        return 0
    for f in bdir.rglob("*"):
        if f.is_file():
            rel = f.relative_to(bdir)
            dst = ROOT_DIR / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst)
            n += 1
    return n


def prune_backups(keep: int = 3):
    """只保留最近 keep 个备份（都在 data/ 下，体积小）。"""
    root = _backup_root()
    dirs = sorted([d for d in root.iterdir() if d.is_dir()], key=lambda d: d.name)
    for d in dirs[:-keep]:
        shutil.rmtree(d, ignore_errors=True)


# ===== 进程/端口控制 =====

def _run_text(args) -> str:
    """跑系统命令拿文本输出（netstat / taskkill 用）。

    ⚠️ 绝不能直接用 text=True：中文 Windows 上这些命令输出 cp936 中文
    （netstat 有「活动连接」中文表头、taskkill 回「成功: 已终止…」），
    若 Python 按 UTF-8 解码，subprocess 的 reader 线程会炸
    UnicodeDecodeError → stdout 变 None → 调用方 splitlines() 崩（pitfalls #68）。
    统一收 bytes 再 decode(errors="replace")：地址/PID 列都是 ASCII，不受影响。
    """
    try:
        r = subprocess.run(args, capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return (r.stdout or b"").decode("utf-8", errors="replace")
    except Exception:
        return ""


def _listener_pids(port: int):
    """监听指定端口的进程 PID 集合（兼容 127.0.0.1 / 0.0.0.0 / IPv6 绑定）。"""
    pids = set()
    for line in _run_text(["netstat", "-ano"]).splitlines():
        if "LISTENING" not in line:
            continue
        parts = line.split()
        if len(parts) < 4:
            continue
        m = re.search(r":(\d+)$", parts[1])          # 本地地址列：127.0.0.1:8000 / [::]:8000
        if not m or int(m.group(1)) != port:
            continue
        if parts[-1].isdigit():
            pids.add(int(parts[-1]))
    return pids


def kill_port_listeners(port: int, rounds: int = 3):
    """杀监听端口的进程树（/T：连 uvicorn --reload 的 reloader 父进程一起杀，防半截重载）。"""
    for _ in range(rounds):
        pids = _listener_pids(port)
        if not pids:
            return
        for pid in pids:
            # ⚠️ 不要 text=True：taskkill 在中文 Windows 回 cp936 中文，reader 线程会炸
            #（pitfalls #68）。输出反正不用，收 bytes 即可。
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                           capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        time.sleep(0.8)


def wait_port_free(port: int, timeout: float = 30.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if not _listener_pids(port):
            return True
        time.sleep(0.5)
    return not _listener_pids(port)


def wait_port_up(port: int, timeout: float = 60.0) -> bool:
    import socket
    t0 = time.time()
    while time.time() - t0 < timeout:
        s = socket.socket()
        s.settimeout(1.0)
        try:
            s.connect(("127.0.0.1", port))
            s.close()
            return True
        except Exception:
            pass
        finally:
            try:
                s.close()
            except Exception:
                pass
        time.sleep(1.0)
    return False


def respawn_backend(rt: dict):
    """按 register_runtime() 记录的命令原样重启后端（detached，不随 updater 退出而死）。"""
    port = int(rt.get("port") or 8000)
    exe = rt.get("executable") or sys.executable
    argv = rt.get("argv") or [exe, "-m", "uvicorn", "main:app", "--port", str(port)]
    cwd = rt.get("cwd") or str(BACKEND_DIR)
    logf = open(ROOT_DIR / "_update_restart.log", "a", encoding="utf-8")
    logf.write(f"\n===== {datetime.now().isoformat(timespec='seconds')} respawn: {argv} =====\n")
    logf.flush()
    subprocess.Popen(
        [exe] + [str(a) for a in argv[1:]],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=logf,
        stderr=logf,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        | getattr(subprocess, "DETACHED_PROCESS", 0),
        close_fds=True,
    )


# ===== updater 主流程（独立进程入口） =====

def run_pending() -> dict:
    """读 pending.json 执行升级。成功 → status=applied；失败 → 回滚 → status=rolled_back/error。"""
    _log("==== updater start ====")
    staging = _staging_dir()
    pending_f = staging / "pending.json"
    if not pending_f.exists():
        _log("no pending.json, nothing to do")
        return {"ok": False, "error": "没有待处理的升级任务"}
    try:
        pending = json.loads(pending_f.read_text(encoding="utf-8"))
    except Exception as e:
        write_status("error", f"pending.json 损坏: {e}")
        return {"ok": False, "error": str(e)}

    zip_path = Path(pending.get("zip", ""))
    to_version = str(pending.get("to_version", ""))
    port = int(pending.get("port") or 8000)
    if not zip_path.exists():
        write_status("error", f"发布包丢失: {zip_path}")
        return {"ok": False, "error": "发布包丢失"}

    # 1) 杀旧后端（连进程树），等端口释放
    write_status("applying", "正在结束旧进程…")
    kill_port_listeners(port)
    if not wait_port_free(port, timeout=30):
        write_status("error", "旧进程未能退出，已中止升级（未动任何程序文件）")
        _log("port not free, abort")
        return {"ok": False, "error": "端口未释放"}

    # 2) 安检（三重闸）
    audit = audit_zip(zip_path)
    if not audit.get("ok"):
        write_status("error", f"安全校验拒绝: {audit.get('error')}")
        _log(f"audit rejected: {audit.get('error')}")
        # 程序未动，只需把后端拉起来
        rt = pending.get("runtime") or read_runtime()
        respawn_backend(rt)
        wait_port_up(port, timeout=60)
        write_status("error", f"安全校验拒绝: {audit.get('error')}（已恢复运行旧版本）")
        return {"ok": False, "error": audit.get("error")}

    entries = audit["entries"]
    bdir = backup_entries(entries)
    _log(f"backup -> {bdir} ({len(entries)} entries)")

    # 3) 解压替换
    try:
        write_status("applying", "正在安装新版本…")
        extract_zip(zip_path)
    except Exception as e:
        n = rollback_backup(bdir)
        write_status("rolled_back", f"安装失败已回滚（还原 {n} 个文件）: {e}")
        _log(f"extract failed, rolled back {n}: {e}")
        rt = pending.get("runtime") or read_runtime()
        respawn_backend(rt)
        wait_port_up(port, timeout=60)
        return {"ok": False, "error": str(e)}

    # 4) 校验新 VERSION.txt == 目标版本
    new_ver = (ROOT_DIR / "VERSION.txt").read_text(encoding="utf-8").strip() \
        if (ROOT_DIR / "VERSION.txt").exists() else ""
    if to_version and new_ver != to_version.lstrip("vV"):
        n = rollback_backup(bdir)
        write_status("rolled_back",
                     f"新版本号不符（期望 {to_version}，实际 {new_ver}），已回滚（还原 {n} 个文件）")
        _log(f"version mismatch: expect {to_version} got {new_ver}, rolled back {n}")
        rt = pending.get("runtime") or read_runtime()
        respawn_backend(rt)
        wait_port_up(port, timeout=60)
        return {"ok": False, "error": "版本号不符"}

    # 5) 重启后端
    write_status("applying", "正在重启应用…")
    rt = pending.get("runtime") or read_runtime()
    respawn_backend(rt)
    if not wait_port_up(port, timeout=60):
        n = rollback_backup(bdir)
        write_status("rolled_back", f"新版本启动失败，已回滚（还原 {n} 个文件）")
        _log(f"respawn failed, rolled back {n}")
        respawn_backend(rt)
        wait_port_up(port, timeout=60)
        return {"ok": False, "error": "新版本启动失败"}

    prune_backups(keep=3)
    pending_f.unlink(missing_ok=True)
    st = write_status("applied", f"已升级到 {to_version or new_ver}",
                      from_version=pending.get("from_version", ""),
                      to_version=to_version or new_ver,
                      backup=str(bdir))
    _log(f"==== upgrade applied: {st} ====")
    return {"ok": True, "status": st}


def rollback_latest() -> dict:
    """一键回滚到最近一次备份（升级后发现问题时用）。"""
    root = _backup_root()
    dirs = sorted([d for d in root.iterdir() if d.is_dir()], key=lambda d: d.name)
    if not dirs:
        return {"ok": False, "error": "没有可回滚的备份"}
    bdir = dirs[-1]
    rt = read_runtime()
    port = int(rt.get("port") or 8000)

    write_status("rolling_back", "正在回滚…")
    kill_port_listeners(port)
    if not wait_port_free(port, timeout=30):
        write_status("error", "旧进程未能退出，回滚中止")
        return {"ok": False, "error": "端口未释放"}
    n = rollback_backup(bdir)
    respawn_backend(rt)
    if not wait_port_up(port, timeout=60):
        write_status("error", f"回滚后启动失败（还原了 {n} 个文件），请手动检查")
        return {"ok": False, "error": "回滚后启动失败"}
    write_status("rolled_back", f"已回滚（还原 {n} 个文件）", backup=str(bdir))
    return {"ok": True, "restored": n, "backup": str(bdir)}


# ===== apply：由 API 调用——写 pending + spawn detached updater + 自退 =====

def spawn_updater(mode: str = "run") -> bool:
    """spawn 独立 updater 进程（detached，后端退出后它继续干活）。
    mode: "run"=执行 pending.json 升级；"rollback"=回滚最近备份。"""
    try:
        logf = open(_updater_log(), "a", encoding="utf-8")
        subprocess.Popen(
            [sys.executable, str(UPDATER_PY), mode],
            cwd=str(BACKEND_DIR),
            stdin=subprocess.DEVNULL,
            stdout=logf,
            stderr=logf,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0),
            close_fds=True,
        )
        return True
    except Exception as e:
        _log(f"spawn updater({mode}) failed: {e}")
        return False


def prepare_apply(to_version: str) -> dict:
    """写 pending.json（含运行时快照）+ spawn updater。由 API 在返回响应后调用。"""
    from version import APP_VERSION
    staging = _staging_dir()
    zip_path = staging / "app.zip"
    if not zip_path.exists():
        return {"ok": False, "error": "没有已下载的发布包，请先下载"}
    rt = read_runtime()
    # 快照过期/不存在（上次进程留下的旧 pid）→ 现场重建。
    # 此刻 socket 早已绑定（apply 是 HTTP 请求触发），扫描能拿准端口。
    if not rt or rt.get("pid") != os.getpid():
        rt = register_runtime()
    pending = {
        "zip": str(zip_path),
        "to_version": to_version,
        "from_version": APP_VERSION,
        "port": int(rt.get("port") or 8000),
        "runtime": rt,
        "ts": datetime.now().isoformat(timespec="seconds"),
    }
    pf = staging / "pending.json"
    tmp = pf.with_suffix(".tmp")
    tmp.write_text(json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, pf)
    write_status("applying", "升级已启动，应用即将重启…")
    if not spawn_updater():
        write_status("error", "无法启动更新进程")
        return {"ok": False, "error": "无法启动更新进程"}
    return {"ok": True, "pending": pending}


def schedule_self_exit(delay: float = 1.2):
    """延迟自杀（给 HTTP 响应留出返回时间）。在 API 线程里调用。"""
    import threading

    def _bye():
        time.sleep(delay)
        _log("backend self-exit for update")
        os._exit(0)

    threading.Thread(target=_bye, daemon=True).start()


# ===== CLI：python app_updater.py run | rollback =====

if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "run":
        result = run_pending()
        print(json.dumps(result, ensure_ascii=False))
        sys.exit(0 if result.get("ok") else 1)
    elif len(sys.argv) >= 2 and sys.argv[1] == "rollback":
        result = rollback_latest()
        print(json.dumps(result, ensure_ascii=False))
        sys.exit(0 if result.get("ok") else 1)
    else:
        print("usage: python app_updater.py run | rollback")
        sys.exit(2)
