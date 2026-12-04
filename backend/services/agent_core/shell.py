# -*- coding: utf-8 -*-
"""执行层（第 100 批）—— 让内置助手真的能"动手"，而不只是动嘴。

背景：用户要的是一台能干活的 Agent —— 装插件、配路径、启 ComfyUI、查端口、
跑一段 Python 验证。之前助手只有 read_file/write_file，被问到"帮我配 ComfyUI"
只能回"我不能执行命令"，这不是能力问题，是缺一只手。

## 这一层管什么

| 能力 | 入口 |
|---|---|
| 跑一条命令（cmd / PowerShell / bash） | `run_command` |
| 跑一段 Python（用项目 venv） | `run_python` |
| 装包（指定解释器 / 国内镜像） | `pip_install` |
| 起常驻服务（ComfyUI、dev server） | `start_process` |
| 看进程 / 看日志 / 停进程 | `list_processes` / `process_output` / `stop_process` |
| 端口通不通 | `check_port` |
| 这台机器什么环境 | `sysinfo` |
| 开浏览器 / 调接口 / 看时间 | `open_url` / `http_request` / `get_time` |

## 安全（用户拍板"要能干活"，但事故不可逆）

1. **权限三档**落在 `data/agent_perm.json` 的 `exec`：
   `off` 全禁；`ask`（默认）只读命令直接跑、其余要 `confirm=true`；
   `auto` 直接跑。档位在 设置 → 工作室助手 → 命令执行 改。
2. **硬拦名单任何档位都不放行**：格式化磁盘、分区、关机、删用户、删服务、
   改引导、`rm -rf /`、`curl | bash`、读 `.ssh`/`id_rsa`/本项目的 Key 文件。
   这一条不是"能力"，是底线。
3. **超时 + 进程树清理**：前台命令超时 `taskkill /T` 连子进程一起收，
   不留孤儿；后台服务单独登记，能看日志、能停。
4. **不接管管理员权限**：需要 UAC 的命令会失败，如实回报，不偷偷提权。

## 环境约定

PATH 前面插项目 `.venv/Scripts`，所以 `python` / `pip` 默认落在项目虚拟环境；
要跑别的环境（比如秋叶 ComfyUI）必须显式给它自己的 `python.exe`。
输出统一按 utf-8 → gbk 顺序解码（Windows 中文控制台是 GBK）。
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime

from services.agent_core import fsguard

BASE = fsguard._BASE
VENV_PY = os.path.join(BASE, ".venv", "Scripts", "python.exe")
if not os.path.isfile(VENV_PY):
    VENV_PY = os.path.join(BASE, ".venv", "bin", "python")
PROJECT_PY = VENV_PY if os.path.isfile(VENV_PY) else sys.executable

WORKSPACE = fsguard.SANDBOX
PROC_DIR = os.path.join(WORKSPACE, "_procs")
PY_DIR = os.path.join(WORKSPACE, "_py")
os.makedirs(PROC_DIR, exist_ok=True)
os.makedirs(PY_DIR, exist_ok=True)

MAX_OUTPUT = 2000      # 单次回给模型的输出上限：再长就只留头尾，全文落日志
MAX_TIMEOUT = 900
DEFAULT_TIMEOUT = 120

# ---------------- 权限 ----------------

EXEC_LEVELS = ("off", "ask", "auto")
EXEC_INFO = {
    "off": "禁止执行：助手不可执行任何命令",
    "ask": "逐条确认（默认）：只读类命令直接执行；安装依赖、写入文件、启动服务需先经确认",
    "auto": "自动执行：不再逐条请求确认，危险命令仍然强制拦截",
}


def exec_mode() -> str:
    lv = str(fsguard.load_perm().get("exec") or "ask")
    return lv if lv in EXEC_LEVELS else "ask"


# ---------------- 危险命令 ----------------
# 全部按"归一化后的小写整串"匹配；宁可多问一句，不可少拦一条。
_DANGER: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bformat\s+[a-z]:"), "格式化磁盘"),
    (re.compile(r"\bdiskpart\b"), "磁盘分区工具"),
    (re.compile(r"\bbcdedit\b"), "改启动项"),
    (re.compile(r"\bvssadmin\b.*\bdelete\b"), "删卷影副本"),
    (re.compile(r"\bcipher\s+/w\b"), "擦除磁盘空闲区"),
    (re.compile(r"\b(shutdown|logoff|restart-computer|stop-computer)\b"), "关机/注销"),
    (re.compile(r"\b(taskkill|tskill|stop-process|kill)\b.*\b(explorer|winlogon|csrss|lsass|services)\b"),
     "结束系统关键进程"),
    (re.compile(r"\bnet\s+user\b.*\s/(add|delete)\b"), "增删系统账户"),
    (re.compile(r"\bnet\s+localgroup\b.*\s/(add|delete)\b"), "改管理员组"),
    (re.compile(r"\bsc(\.exe)?\s+delete\b"), "删系统服务"),
    (re.compile(r"\breg(\.exe)?\s+delete\b"), "删注册表项"),
    (re.compile(r"\bwmic\b.*\bdelete\b"), "WMI 删除"),
    (re.compile(r"\bdel\b[^\n]*/s[^\n]*/q[^\n]*[a-z]:\\?\s*$"), "整盘递归删除"),
    (re.compile(r"\brm\s+(-[a-z]*\s+)*-[a-z]*r[a-z]*f[a-z]*\s+/(\s|$|\*)"), "删根目录"),
    (re.compile(r"\brm\s+-[a-z]*r[a-z]*f?[a-z]*\s+~(\s|$)"), "删用户主目录"),
    (re.compile(r"\bremove-item\b[^\n]*(-recurse)[^\n]*(-force)[^\n]*[a-z]:\\?\s*$"),
     "整盘递归删除"),
    (re.compile(r":\(\)\s*\{\s*:\|:&\s*\};:"), "fork 炸弹"),
    (re.compile(r"\bmkfs\b|\bdd\s+if=.*of=/dev/"), "写裸设备"),
    (re.compile(r"\|\s*(bash|sh|iex|invoke-expression)\b"), "把网上下载的内容直接执行"),
    (re.compile(r"-e(nc|ncodedcommand)\b"), "PowerShell 编码命令（看不懂在执行什么）"),
    (re.compile(r"(id_rsa|id_ed25519|\.ssh[\\/]|agent_perm\.json|content_studio\.db|"
                r"data[\\/]settings\.json|config_local\.py)"), "碰本项目密钥/数据库"),
    (re.compile(r"\b(type|cat|more|get-content)\b[^\n]*\.env\b"), "读 .env 密钥文件"),
]

# 只读命令：ask 档下不用确认。**必须整条只有这一条命令**（带 && | > 的一律算危险）。
_SAFE = re.compile(
    r"^(dir|ls|pwd|where|which|ver|whoami|hostname|systeminfo|tasklist|netstat|"
    r"sc(\.exe)?\s+query|"
    r"python(\.exe)?\s+(-v|--version)|py\s+-0p?|node\s+(-v|--version)|"
    r"npm\s+(-v|--version)|nvidia-smi|ffmpeg\s+-version|git\s+"
    r"(status|log|diff|show|branch|remote|rev-parse|describe|config\s+--list)|"
    r"curl\s+-i\b|ping\s+-n\s+[1-4]\b|echo\b|type\b|cat\b)",
    re.I,
)
# 带解释器路径的只读查询：`.venv\Scripts\python.exe -m pip show requests`、
# `pip list`、`python -m pip freeze`。以前只认 `pip list`，模型给全路径时
# 会被当成"改动电脑"，白白多问一轮。
_SAFE_PIP = re.compile(
    r"^(?:[^\s]*[\\/])?(?:python(?:\.exe)?\s+-m\s+)?pip(?:\.exe)?\s+"
    r"(list|show|freeze|--version|-v)\b", re.I)
_SAFE_PY = re.compile(
    r"^[^\s]*[\\/]python(?:\.exe)?\s+(-v|--version|-m\s+pip\s+"
    r"(list|show|freeze|--version))\b", re.I)

_SHELL_META = re.compile(r"&&|\|\||[;|<>`]|\$\(")


def classify(command: str) -> dict:
    """命令分级：blocked（硬拦）/ risky（要确认）/ safe（只读）。"""
    raw = str(command or "").strip()
    norm = " ".join(raw.split()).lower()
    for pat, why in _DANGER:
        if pat.search(norm):
            return {"level": "blocked", "why": why}
    if not norm:
        return {"level": "risky", "why": "空命令"}
    if _SHELL_META.search(norm):
        return {"level": "risky", "why": "包含管道/重定向/串联，可以一次跑多条"}
    if _SAFE.match(norm) or _SAFE_PIP.match(norm) or _SAFE_PY.match(norm):
        return {"level": "safe", "why": ""}
    return {"level": "risky", "why": "会改动电脑上的东西"}


# ---------------- 执行 ----------------

def _env() -> dict:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    # 项目虚拟环境优先：agent 说 pip install 时，包应该落在这里
    scripts = os.path.dirname(PROJECT_PY)
    if os.path.isdir(scripts):
        env["PATH"] = scripts + os.pathsep + env.get("PATH", "")
    return env


def _decode(buf: bytes) -> str:
    if not buf:
        return ""
    for enc in ("utf-8-sig", "utf-8", "gbk", "cp936"):
        try:
            return buf.decode(enc)
        except Exception:
            continue
    return buf.decode("utf-8", "replace")


def _clip(text: str, limit: int = MAX_OUTPUT) -> tuple[str, bool]:
    """长输出留头也留尾：报错通常在最后几行。全文另外落日志。"""
    text = text or ""
    if len(text) <= limit:
        return text, False
    head = min(600, max(160, limit // 5))
    tail = max(200, limit - head - 80)
    return (text[:head] + f"\n…（中间省略 {len(text) - head - tail} 字）…\n"
            + text[-tail:]), True


def _dump_log(prefix: str, text: str) -> str:
    """把完整输出落一份日志：模型只看到头尾，人/后续轮次还能看全文。"""
    try:
        path = os.path.join(PROC_DIR, f"{prefix}-{time.strftime('%Y%m%d-%H%M%S')}-"
                                      f"{uuid.uuid4().hex[:4]}.log")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text or "")
        return path
    except Exception:
        return ""


def _argv(command: str, shell: str = "") -> list[str]:
    sh = (shell or "").strip().lower()
    if not sh:
        if os.name == "nt":
            sh = "cmd"
        else:
            sh = "bash" if shutil.which("bash") else "sh"
    if sh in ("cmd", "cmd.exe"):
        return ["cmd.exe", "/d", "/s", "/c", command]
    if sh in ("powershell", "ps", "pwsh"):
        exe = shutil.which("pwsh") if sh == "pwsh" else "powershell.exe"
        return [exe or "powershell.exe", "-NoProfile", "-NonInteractive",
                "-ExecutionPolicy", "Bypass", "-Command", command]
    if sh in ("bash", "gitbash"):
        return [shutil.which("bash") or "bash", "-lc", command]
    return ["/bin/sh", "-c", command]


def _flags() -> int:
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | \
               getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


def _kill_tree(pid: int) -> None:
    if not pid:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                           capture_output=True, timeout=15)
        else:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
    except Exception:
        try:
            os.kill(pid, signal.SIGKILL)
        except Exception:
            pass


def _cwd(path: str) -> tuple[str, str]:
    p = str(path or "").strip().strip('"') or BASE
    p = os.path.abspath(os.path.expanduser(os.path.expandvars(p)))
    if not os.path.isdir(p):
        return "", f"工作目录不存在：{p}"
    low = p.replace("\\", "/").lower()
    for bad in ("windows/system32", "windows\\system32", "program files"):
        if ("/" + low.strip("/")).find("/" + bad.replace("\\", "/")) >= 0:
            return "", "不在系统目录里执行命令"
    return p, ""


def _need_confirm(action: str, command: str, mode: str, confirm: bool,
                  level: str) -> dict | None:
    """返回 None 表示放行；否则返回给模型的"先问人"结果。"""
    if mode == "off":
        return {"ok": False, "error": "命令执行权限是「关闭」。要执行请到 "
                                      "设置 → 工作室助手 → 命令执行 打开。",
                "exec_mode": mode}
    if level == "blocked":
        return {"ok": False, "error": "这条命令被安全名单拦截，任何档位都不执行。"}
    if mode == "ask" and level != "safe" and not confirm:
        return {"ok": False, "need_confirm": True, "exec_mode": mode,
                "command": command,
                "error": f"「{action}」需要用户同意。把要执行的命令和原因用 answer "
                         f"告诉用户，等用户明确同意后，再带 confirm=true 调一次。"
                         f"不要自己替用户点头。"}
    return None


def run_command(command: str, cwd: str = "", timeout: int = DEFAULT_TIMEOUT,
                shell: str = "", confirm: bool = False) -> dict:
    """跑一条命令，等它结束。返回退出码 + 合并后的输出。"""
    cmd = str(command or "").strip()
    if not cmd:
        return {"ok": False, "error": "命令为空"}
    mode = exec_mode()
    cls = classify(cmd)
    gate = _need_confirm("执行命令", cmd, mode, bool(confirm), cls["level"])
    if gate:
        gate.update(command=cmd, risk=cls)
        return gate
    work, err = _cwd(cwd)
    if err:
        return {"ok": False, "error": err}
    t = max(5, min(MAX_TIMEOUT, int(timeout or DEFAULT_TIMEOUT)))
    argv = _argv(cmd, shell)
    t0 = time.monotonic()
    p = subprocess.Popen(argv, cwd=work, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         env=_env(), creationflags=_flags(),
                         start_new_session=(os.name != "nt"))
    timed_out = False
    try:
        out = p.communicate(timeout=t)[0]
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_tree(p.pid)
        try:
            out = p.communicate(timeout=10)[0]
        except Exception:
            out = b""
    full = _decode(out)
    text, cut = _clip(full)
    code = p.returncode
    res = {"ok": (code == 0 and not timed_out), "code": code,
           "command": cmd, "cwd": work, "shell": (shell or "").strip() or
           ("cmd" if os.name == "nt" else "bash"),
           "seconds": round(time.monotonic() - t0, 2),
           "output": text, "truncated": cut}
    if len(full) > 400:
        res["log"] = _dump_log("cmd", full)
    if timed_out:
        res["error"] = f"超时（>{t}s）已终止，子进程一起收了"
    elif code != 0:
        res["error"] = f"退出码 {code}"
    return res


def run_python(code: str, cwd: str = "", timeout: int = 120,
               confirm: bool = False, python: str = "") -> dict:
    """跑一段 Python（默认项目 venv）。适合算数、清洗、调库、验接口。"""
    src = str(code or "")
    if not src.strip():
        return {"ok": False, "error": "代码为空"}
    mode = exec_mode()
    cls = {"level": "risky", "why": "执行任意 Python 代码"}
    gate = _need_confirm("运行 Python 脚本", src[:120], mode, bool(confirm), "risky")
    if gate:
        gate.update(risk=cls)
        return gate
    work, err = _cwd(cwd)
    if err:
        return {"ok": False, "error": err}
    name = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6] + ".py"
    path = os.path.join(PY_DIR, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(src)
    # 只留最近 60 个，别把沙箱塞满
    try:
        olds = sorted((os.path.join(PY_DIR, x) for x in os.listdir(PY_DIR)),
                      key=os.path.getmtime)
        for p in olds[:-60]:
            os.remove(p)
    except Exception:
        pass
    exe = str(python or "").strip() or PROJECT_PY
    t = max(5, min(MAX_TIMEOUT, int(timeout or 120)))
    t0 = time.monotonic()
    p = subprocess.Popen([exe, path], cwd=work, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         env=_env(), creationflags=_flags(),
                         start_new_session=(os.name != "nt"))
    timed_out = False
    try:
        out = p.communicate(timeout=t)[0]
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_tree(p.pid)
        try:
            out = p.communicate(timeout=10)[0]
        except Exception:
            out = b""
    full = _decode(out)
    text, cut = _clip(full)
    res = {"ok": (p.returncode == 0 and not timed_out), "code": p.returncode,
           "python": exe, "script": path, "cwd": work,
           "seconds": round(time.monotonic() - t0, 2),
           "output": text, "truncated": cut}
    if len(full) > 400:
        res["log"] = _dump_log("py", full)
    if timed_out:
        res["error"] = f"超时（>{t}s）已终止"
    elif p.returncode != 0:
        res["error"] = f"退出码 {p.returncode}"
    return res


def pip_install(packages, python: str = "", index_url: str = "",
                upgrade: bool = False, timeout: int = 600,
                confirm: bool = False) -> dict:
    """装 Python 包（默认装进项目 venv）。中文环境默认不指定镜像，可传 index_url。"""
    if isinstance(packages, str):
        pkgs = [x for x in re.split(r"[\s,]+", packages) if x]
    else:
        pkgs = [str(x).strip() for x in (packages or []) if str(x).strip()]
    if not pkgs:
        return {"ok": False, "error": "没给要装的包名"}
    exe = str(python or "").strip() or PROJECT_PY
    cmd = [exe, "-m", "pip", "install", *pkgs, "--disable-pip-version-check"]
    if upgrade:
        cmd.append("--upgrade")
    if index_url:
        cmd += ["-i", index_url]
    mode = exec_mode()
    gate = _need_confirm("安装 Python 包", " ".join(pkgs), mode, bool(confirm), "risky")
    if gate:
        gate.update(packages=pkgs, python=exe)
        return gate
    t = max(30, min(MAX_TIMEOUT, int(timeout or 600)))
    t0 = time.monotonic()
    p = subprocess.Popen(cmd, cwd=BASE, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         env=_env(), creationflags=_flags(),
                         start_new_session=(os.name != "nt"))
    timed_out = False
    try:
        out = p.communicate(timeout=t)[0]
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_tree(p.pid)
        try:
            out = p.communicate(timeout=10)[0]
        except Exception:
            out = b""
    full = _decode(out)
    text, cut = _clip(full)
    res = {"ok": (p.returncode == 0 and not timed_out), "code": p.returncode,
           "packages": pkgs, "python": exe,
           "seconds": round(time.monotonic() - t0, 2),
           "output": text, "truncated": cut}
    if len(full) > 400:
        res["log"] = _dump_log("pip", full)
    if timed_out:
        res["error"] = f"安装超时（>{t}s）"
    elif p.returncode != 0:
        res["error"] = f"pip 退出码 {p.returncode}（看输出最后几行）"
    return res


# ---------------- 常驻进程 ----------------

class _Procs:
    def __init__(self):
        self.lock = threading.Lock()
        self.items: dict[str, dict] = {}
        self.seq = 0

    def add(self, **kw) -> dict:
        with self.lock:
            self.seq += 1
            pid = f"p{self.seq}"
            kw["id"] = pid
            self.items[pid] = kw
            return kw

    def get(self, pid: str) -> dict | None:
        return self.items.get(str(pid or "").strip())

    def all(self) -> list[dict]:
        return list(self.items.values())


PROCS = _Procs()


def _refresh(entry: dict) -> dict:
    p = entry.get("_popen")
    if p is not None and entry.get("status") == "running":
        code = p.poll()
        if code is not None:
            entry["status"] = "exited"
            entry["code"] = code
            entry["ended"] = time.time()
            try:
                entry.get("_fh") and entry["_fh"].close()
            except Exception:
                pass
    return entry


def start_process(command: str, cwd: str = "", wait: float = 2.0,
                  confirm: bool = False, shell: str = "") -> dict:
    """起一个常驻服务（ComfyUI、dev server…），立刻返回进程 id 和日志路径。

    会先等 `wait` 秒看它有没有秒退：语法错/缺模块这种，马上就能在日志里看到。
    """
    cmd = str(command or "").strip()
    if not cmd:
        return {"ok": False, "error": "命令为空"}
    mode = exec_mode()
    cls = classify(cmd)
    gate = _need_confirm("启动常驻服务", cmd, mode, bool(confirm), cls["level"])
    if gate:
        gate.update(command=cmd, risk=cls)
        return gate
    work, err = _cwd(cwd)
    if err:
        return {"ok": False, "error": err}
    log_path = os.path.join(PROC_DIR, time.strftime("%Y%m%d-%H%M%S") + "-" +
                            uuid.uuid4().hex[:4] + ".log")
    fh = open(log_path, "ab", buffering=0)
    try:
        p = subprocess.Popen(_argv(cmd, shell), cwd=work, stdin=subprocess.DEVNULL,
                             stdout=fh, stderr=subprocess.STDOUT, env=_env(),
                             creationflags=_flags(),
                             start_new_session=(os.name != "nt"))
    except Exception as e:
        fh.close()
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    entry = PROCS.add(command=cmd, cwd=work, log=log_path, pid=p.pid,
                      started=time.time(), status="running", _popen=p, _fh=fh)
    time.sleep(max(0.0, min(30.0, float(wait or 0))))
    _refresh(entry)
    preview = ""
    try:
        with open(log_path, "rb") as f:
            data = f.read()
        preview, _ = _clip(_decode(data[-8000:]), 3000)
    except Exception:
        pass
    out = {"ok": True, "id": entry["id"], "pid": p.pid, "status": entry["status"],
           "command": cmd, "cwd": work, "log": log_path,
           "seconds_alive": round(time.time() - entry["started"], 1),
           "output": preview}
    if entry["status"] == "exited":
        # 在等待期内跑完：退出码 0 是"活干完了"，不是"起不来"。
        if entry.get("code") == 0:
            out["note"] = "命令在等待期内已完成（退出码 0），不用再当服务看"
            out["finished"] = True
        else:
            out["ok"] = False
            out["error"] = (f"进程启动后立刻退出（code {entry.get('code')}），"
                            f"看 output 里的报错")
    return out


def list_processes() -> dict:
    items = []
    for e in PROCS.all():
        _refresh(e)
        items.append({"id": e["id"], "pid": e["pid"], "status": e["status"],
                      "code": e.get("code"), "command": e["command"][:200],
                      "cwd": e["cwd"],
                      "alive": round(time.time() - e["started"], 1),
                      "log": e["log"]})
    return {"ok": True, "count": len(items), "items": items}


def process_output(id: str = "", tail: int = 4000) -> dict:
    e = PROCS.get(id)
    if not e:
        return {"ok": False, "error": f"没有这个进程：{id}（先 list_processes）"}
    _refresh(e)
    try:
        with open(e["log"], "rb") as f:
            data = f.read()
    except Exception as ex:
        return {"ok": False, "error": f"读不到日志：{ex}"}
    text, cut = _clip(_decode(data[-(max(500, min(20000, int(tail or 4000)))):]),
                      MAX_OUTPUT)
    return {"ok": True, "id": e["id"], "status": e["status"],
            "code": e.get("code"), "log": e["log"], "output": text,
            "truncated": cut}


def stop_process(id: str = "", confirm: bool = False) -> dict:
    e = PROCS.get(id)
    if not e:
        return {"ok": False, "error": f"没有这个进程：{id}"}
    gate = _need_confirm("停止常驻服务", e["command"], exec_mode(),
                         bool(confirm), "risky")
    if gate:
        gate.update(id=e["id"])
        return gate
    p = e.get("_popen")
    if p is not None and p.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                           capture_output=True, timeout=15)
        else:
            _kill_tree(p.pid)
        try:
            p.wait(timeout=8)
        except Exception:
            pass
    e["status"] = "stopped"
    try:
        e.get("_fh") and e["_fh"].close()
    except Exception:
        pass
    return {"ok": True, "id": e["id"], "status": e["status"],
            "command": e["command"][:200]}


# ---------------- 环境 / 端口 / 网络 ----------------

def check_port(port: int = 8188, host: str = "127.0.0.1", timeout: float = 1.5) -> dict:
    """看本机某个端口通不通（ComfyUI 是 8188，后端是 8000）。"""
    try:
        port = int(port)
    except Exception:
        return {"ok": False, "error": "端口要是数字"}
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(max(0.3, min(10.0, float(timeout or 1.5))))
    try:
        open_ = s.connect_ex((host or "127.0.0.1", port)) == 0
    finally:
        s.close()
    return {"ok": True, "host": host or "127.0.0.1", "port": port,
            "open": bool(open_), "note": "有人在监听" if open_ else "没有进程监听"}


def _tool_version(cmd: list[str]) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=8,
                           env=_env(), creationflags=_flags())
        text = _decode((r.stdout or b"") + (r.stderr or b"")).strip()
        return text.splitlines()[0][:120] if text else ""
    except Exception:
        return ""


def sysinfo() -> dict:
    """这台机器什么环境：系统 / Python / Node / git / 显卡 / 磁盘 / ComfyUI 指针。"""
    import platform
    info: dict = {
        "ok": True,
        "os": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "python": sys.version.split()[0],
        "project_root": BASE,
        "project_python": PROJECT_PY,
        "cwd": os.getcwd(),
        "exec_mode": exec_mode(),
        "tools": {},
        "disk": {},
    }
    for name, cmd in (("git", ["git", "--version"]),
                      ("node", ["node", "--version"]),
                      ("npm", ["npm", "--version"]),
                      ("ffmpeg", ["ffmpeg", "-version"]),
                      ("py_launcher", ["py", "-0p"])):
        if shutil.which(cmd[0]) or cmd[0] == "py":
            v = _tool_version(cmd)
            if v:
                info["tools"][name] = v
    try:
        gpu = _tool_version(["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
                             "--format=csv,noheader"])
        if gpu:
            info["gpu"] = gpu.splitlines()
    except Exception:
        pass
    for drive in ("C:\\", "D:\\", "E:\\", "F:\\"):
        try:
            if os.path.exists(drive):
                u = shutil.disk_usage(drive)
                info["disk"][drive] = {"free_gb": round(u.free / 1e9, 1),
                                       "total_gb": round(u.total / 1e9, 1)}
        except Exception:
            pass
    # ComfyUI 指针（项目支持 COMFYUI_PATH / comfyui_path.txt）
    comfy = os.environ.get("COMFYUI_PATH", "").strip()
    pointer = os.path.join(BASE, "comfyui_path.txt")
    if os.path.isfile(pointer):
        try:
            comfy = open(pointer, encoding="utf-8").read().strip().splitlines()[0]
        except Exception:
            pass
    if comfy:
        info["comfyui"] = {"path": comfy, "exists": os.path.isdir(comfy),
                           "main": os.path.isfile(os.path.join(comfy, "main.py"))}
        if not info["comfyui"]["main"]:
            sub = os.path.join(comfy, "ComfyUI", "main.py")
            if os.path.isfile(sub):
                info["comfyui"]["main"] = True
                info["comfyui"]["path"] = os.path.join(comfy, "ComfyUI")
    return info


def open_url(url: str = "") -> dict:
    """用默认浏览器打开一个地址（看 ComfyUI 界面、本地服务）。"""
    u = str(url or "").strip()
    if not re.match(r"^https?://", u, re.I):
        return {"ok": False, "error": "只支持 http/https 地址"}
    try:
        import webbrowser
        ok = webbrowser.open(u, new=2)
        return {"ok": bool(ok), "url": u,
                "note": "已交给系统默认浏览器" if ok else "系统没接住，可能没有默认浏览器"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def http_request(url: str, method: str = "GET", headers=None, body: str = "",
                 json_body=None, timeout: int = 20, confirm: bool = False) -> dict:
    """调一个 HTTP 接口（验服务、查 API）。GET 直接跑，写操作要先问。"""
    u = str(url or "").strip()
    if not re.match(r"^https?://", u, re.I):
        return {"ok": False, "error": "只支持 http/https 地址"}
    m = str(method or "GET").upper()
    if m not in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"):
        return {"ok": False, "error": f"不支持的 method：{m}"}
    if m != "GET":
        gate = _need_confirm(f"发送 {m} 请求", u, exec_mode(), bool(confirm), "risky")
        if gate:
            gate.update(url=u, method=m)
            return gate
    try:
        import requests
    except Exception:
        return {"ok": False, "error": "环境里没有 requests"}
    try:
        r = requests.request(m, u, headers={str(k): str(v) for k, v in (headers or {}).items()},
                             data=(body or None), json=json_body,
                             timeout=max(3, min(120, int(timeout or 20))))
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}", "url": u}
    raw = r.text or ""
    text, cut = _clip(raw, 20000)
    out = {"ok": r.status_code < 400, "status": r.status_code, "url": u,
           "method": m, "content_type": r.headers.get("content-type", ""),
           "body": text, "truncated": cut,
           "seconds": round(r.elapsed.total_seconds(), 2)}
    try:
        j = r.json()
        out["json"] = j if len(str(j)) < 12000 else "(太大，看 body)"
    except Exception:
        pass
    if not out["ok"]:
        out["error"] = f"HTTP {r.status_code}"
    return out


def get_time() -> dict:
    now = datetime.now().astimezone()
    return {"ok": True, "iso": now.isoformat(timespec="seconds"),
            "date": now.strftime("%Y-%m-%d"),
            "time": now.strftime("%H:%M:%S"),
            "weekday": "周" + "一二三四五六日"[now.weekday()],
            "tz": str(now.tzinfo)}
