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
  2. 后端目录下的 comfy_manifest.json：本地清单（开发 / 演示用）。
  3. 都没有 → has_update=False、source="none"。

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
from update_check import version_compare

try:
    from config import COMFYUI_DIR
except Exception:
    COMFYUI_DIR = None

BACKEND_DIR = Path(__file__).parent

# 内置 ComfyUI 的国内 Gitee 加速镜像（绘世同款；github.com 的 git 智能协议在国内易被掐断）
DEFAULT_COMFY_GIT_REMOTE = "https://gitee.com/AIGODLIKE/ComfyUI"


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


def load_comfy_manifest():
    """返回 (manifest_dict_or_None, source)。source ∈ {'remote','local','none'}。"""
    url = os.environ.get("COMFY_MANIFEST_URL", "").strip()
    if url:
        data = _fetch_remote(url)
        if data:
            return data, "remote"
    local = BACKEND_DIR / "comfy_manifest.json"
    if local.exists():
        try:
            return json.loads(local.read_text(encoding="utf-8")), "local"
        except Exception:
            return None, "none"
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
    }
    if not manifest:
        base.update(latest=current, has_update=False)
        if current is None:
            base["notes"] = ["未找到内置 ComfyUI 或读不到内核版本（comfyui_version.py）"]
        return base
    comfy = manifest.get("comfyui") or {}
    latest = str(comfy.get("version", current or ""))
    has_update = bool(current) and version_compare(latest, current) > 0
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
        requirements_changed=bool(comfy.get("requirements_changed", False)),
        packs=manifest.get("packs") or {},
        plugins=manifest.get("plugins") or [],
    )
    return base
