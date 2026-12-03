"""内置 ComfyUI 环境更新检测（② 升级域 B）。

移植绘世启动器「频道发布清单 + 锁定 git ref」更新模型（2026-10-23 逆向
E 盘 StableDiffusionWebUILauncher.dll 得到）：
  - FetchChannelReleaseManifestAsync → 拉「频道发布清单」（可用版本列表）
  - stable_versions 钉具体 commit SHA（不钉 tag —— 国内镜像常不同步 tag）
  - PerformBranchSwitch / Checkout → git checkout 锁定 ref
  - DownloadFileWithRetry → 带重试下载
  - network_preference 全国内镜像（git 走 Gitee 镜像加速）
差异：清单源改为【我们的 GitHub Releases】，不依赖秋叶自有服务器；
内核 git 用 Gitee 镜像（gitee.com/AIGODLIKE/ComfyUI）解决国内 git 智能协议被掐断。

⚠️ 本模块只做「检测」，绝不触发下载 / git checkout / 替换 / 重启 ——
那部分由面向用户的启动器（③ / S3）在进程外完成。

清单来源（按优先级，永不 500）：
  1. 环境变量 COMFY_MANIFEST_URL：指向托管的 comfy 清单 JSON（产品分发后使用）。
     显式 off/none/0/false → 禁用联网（离线环境）。
  2. DEFAULT_COMFY_MANIFEST_URL 常量：正式发布源（GitHub Release latest 附件）。
  3. 后端目录下的 comfy_manifest.json：本地清单（开发 / 演示用）。
  4. 都没有 → has_update=False、source="none"。

⚠️ 「演示清单不算更新」（第 30 批修复）：comfy_manifest.json 里 packs 的 url 是
   example.com 占位、git_ref 写着 "DEMO-…（占位）" 时，**绝不能**报"有新版 0.39.3"——
   用户点下载必然失败。这类清单 source="placeholder"、demo=True、has_update=False。

清单 JSON 字段：
  {
    "manifest_version": 1,
    "channel": "stable",
    "comfyui": {"version":"0.39.3","git_remote":"https://gitee.com/AIGODLIKE/ComfyUI",
                "git_ref":"<锁定并经联测的 commit SHA>","requirements_changed": false},
    "plugins": [{"name":"ComfyUI-Impact-Pack","version":"...","git_remote":"...","git_ref":"..."}],
    "packs": {"comfy-core":{"version":"...","url":"...","sha256":"..."},
              "comfy-plugins":{"version":"...","url":"...","sha256":"..."}},
    "published_at": "2026-10-23",
    "notes": ["更新点 ..."]
  }
"""

import json
import os
import re
import urllib.request
from pathlib import Path

from version import APP_NAME, APP_VERSION
from update_check import version_compare, is_placeholder_url, is_usable_url, resolve_manifest_url

try:
    from config import COMFYUI_DIR
except Exception:
    COMFYUI_DIR = None

BACKEND_DIR = Path(__file__).parent

# 内置 ComfyUI 的国内 Gitee 加速镜像（绘世同款；github.com 的 git 智能协议在国内易被掐断）
DEFAULT_COMFY_GIT_REMOTE = "https://gitee.com/AIGODLIKE/ComfyUI"

# 域 B 正式发布源（与 app 同策略：清单挂 Release latest 附件，URL 不变）
DEFAULT_COMFY_MANIFEST_URL = (
    "https://github.com/alice-xiaoying/content-studio/releases/latest/download/comfy_manifest.json"
)


def is_demo_git_ref(ref) -> bool:
    """锁定 ref 是否是演示占位（真实发版必须是 40 位 commit SHA）。

    历史占位写法：'DEMO-锁定并经联测的 commit SHA（占位，勿用于真实切换）'。
    """
    r = (ref or "").strip()
    if not r:
        return True
    up = r.upper()
    if "DEMO" in up or "占位" in r or "TODO" in up:
        return True
    return not re.fullmatch(r"[0-9a-fA-F]{7,40}", r)


def read_local_comfy_version():
    """读取内置 ComfyUI 内核版本。

    优先读 comfyui_version.txt（域 B 唯一真相源，v3.1-upgrade-strategy.md §7；
    由 _sync_version.py 从 comfyui_version.py 同步生成，供启动器/检测直接读）；
    读不到再解析 comfyui_version.py（不 exec 任意代码）。
    """
    if not COMFYUI_DIR:
        return None
    txt = Path(COMFYUI_DIR) / "comfyui_version.txt"
    if txt.exists():
        try:
            v = txt.read_text(encoding="utf-8").strip()
            if v:
                return v
        except Exception:
            pass
    f = Path(COMFYUI_DIR) / "comfyui_version.py"
    if not f.exists():
        return None
    try:
        m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', f.read_text(encoding="utf-8"))
        return m.group(1) if m else None
    except Exception:
        return None


def _fetch_remote(url, timeout=5):
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def load_comfy_manifest(allow_remote: bool = True):
    """返回 (manifest_dict_or_None, source)。

    source ∈ {'remote','local','placeholder','none'}；判据与 app 侧同口径：
    packs 里 comfy-core 的下载地址是占位（example.com 等）→ placeholder。

    ⚠️ 顺序铁律（第 59 批）：**本地清单优先**，远程只做补充。
    旧实现先打远程（`DEFAULT_COMFY_MANIFEST_URL` 指向的 GitHub Release 在当前构建里并不存在），
    每次「检查 ComfyUI 更新」都要白等 5s 超时才回退本地 —— 设置页点一下按钮，转 5~6 秒才出结果，
    用户以为卡死了（实测 5.1s / 5.1s / 1.3s 波动）。离线包场景本来也拿不到 GitHub，
    更没有理由为它阻塞界面。
    """
    local = BACKEND_DIR / "comfy_manifest.json"
    if local.exists():
        try:
            data = json.loads(local.read_text(encoding="utf-8"))
        except Exception:
            data = None
        if data:
            core = ((data.get("packs") or {}).get("comfy-core") or {})
            return data, ("placeholder" if is_placeholder_url(core.get("url")) else "local")
        # 本地清单坏掉：继续往下试远程，别直接判 none
    if allow_remote:
        url = resolve_manifest_url("COMFY_MANIFEST_URL", DEFAULT_COMFY_MANIFEST_URL)
        if url:
            data = _fetch_remote(url)
            if data:
                return data, "remote"
    return None, "none"


def build_comfy_update_info():
    current = read_local_comfy_version()
    manifest, source = load_comfy_manifest()
    base = {
        "comfy_dir": str(COMFYUI_DIR) if COMFYUI_DIR else None,
        "current": current,
        "channel": "stable",
        "published_at": None,
        "notes": [],
        "git_remote": DEFAULT_COMFY_GIT_REMOTE,
        "git_ref": None,
        "requirements_changed": False,
        "packs": {},
        "plugins": [],
        "source": source,
        "demo": False,
        "demo_reason": None,
        "can_download": False,
    }
    if not manifest:
        base.update(latest=current, has_update=False)
        if current is None:
            base["notes"] = ["未找到内置 ComfyUI 或读不到内核版本（comfyui_version.py）"]
        return base
    comfy = manifest.get("comfyui") or {}
    latest = str(comfy.get("version", current or ""))
    packs = manifest.get("packs") or {}
    core = packs.get("comfy-core") or {}

    # 演示清单判定：core 包下载地址占位（= 下载必失败）；git_ref 占位只作提示，不阻断升级
    demo_reason = None
    if source == "placeholder" or is_placeholder_url(core.get("url")):
        demo_reason = "清单里的下载地址是演示占位（example.com 等），没有真实发布包"
    elif not core.get("url"):
        demo_reason = "清单没有 comfy-core 下载地址"
    elif is_demo_git_ref(comfy.get("git_ref")):
        demo_reason = None  # 走包升级不依赖 git ref；只在下文用 git_ref_demo 提示

    demo = bool(demo_reason)
    can_download = bool(is_usable_url(core.get("url"))) and not demo
    # 演示清单不算更新（否则用户点"下载"必然失败）
    has_update = (not demo) and bool(current) and version_compare(latest, current) > 0

    notes = manifest.get("notes") or []
    if isinstance(notes, str):
        notes = [notes]
    base.update(
        latest=latest,
        has_update=has_update,
        channel=manifest.get("channel", "stable"),
        published_at=manifest.get("published_at"),
        notes=notes,
        git_remote=comfy.get("git_remote", DEFAULT_COMFY_GIT_REMOTE),
        git_ref=comfy.get("git_ref"),
        git_ref_demo=is_demo_git_ref(comfy.get("git_ref")),
        requirements_changed=bool(comfy.get("requirements_changed", False)),
        packs=packs,
        plugins=manifest.get("plugins") or [],
        demo=demo,
        demo_reason=demo_reason,
        can_download=can_download,
        # sha256 缺失 = 能下但无法校验（发布前必须补）
        verifiable=bool(core.get("sha256")),
    )
    return base
