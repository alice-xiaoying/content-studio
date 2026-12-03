"""应用更新检测（§16.7 H3 / ② 应用自身升级链路 第一步）。

职责：基于单一权威版本号（backend/version.py）和一份「发布清单」判断「有没有新版本」。

发布清单来源（按优先级）：
  1. 环境变量 UPDATE_MANIFEST_URL：指向一个托管的 JSON 清单（产品分发后使用）。
     显式设为 off/none/0/false → 完全禁用联网检查（离线/内网环境）。
  2. DEFAULT_MANIFEST_URL 常量：正式发布源（GitHub Release 的 latest 清单附件）。
     仓库地址未定稿时留空即可，逻辑不会退化。
  3. 后端目录下的 update_manifest.json：本地清单（开发 / 演示用）。
  4. 都没有 → 返回 has_update=False、source="none"（永不 500）。

⚠️ 「占位清单不算更新」（第 30 批修复）：本地 update_manifest.json 的 download_url 是
   `https://example.com/...` 占位地址时，**绝不能**报"发现新版本"——用户点了下载必然失败。
   这种清单的 source 记为 "placeholder"、has_update=False、demo=True，UI 诚实提示
   "未配置正式发布源"。update.ps1 早有这样的占位判定（Test-UpdateAvailable），
   后端一直缺，导致"设置页谎报有更新、启动器却说不检查"两套口径。

清单 JSON 字段：
  {
    "name": "Content Studio",
    "version": "3.0.0",
    "channel": "stable",
    "published_at": "2026-11-01",
    "notes": ["更新点 1", "更新点 2"],
    "download_url": "https://...",
    "sha256": "（远程发布包必带；app_updater.download_stage 靠它防篡改）",
    "size": 12345678,
    "homepage": "https://..."
  }

⚠️ 本模块只做「检测 + 通知」，绝不触发下载 / 备份 / 替换 / 重启 ——
那部分属于面向用户的启动器（③，S3 自动升级），由启动器在进程外完成。
"""

import json
import os
import re
import urllib.request
from pathlib import Path

from version import APP_NAME, APP_VERSION

BACKEND_DIR = Path(__file__).parent

# 正式发布源（v3.1-upgrade-strategy.md §17.2）：清单文件挂在该 Release 的附件里，
# 每次发版只更新附件内容、URL 本身不变。留空 = 不配默认源（只用 env / 本地清单）。
DEFAULT_MANIFEST_URL = (
    "https://github.com/alice-xiaoying/content-studio/releases/latest/download/update_manifest.json"
)

# 视为"未配置发布源"的显式关闭值（环境变量用）
_OFF_VALUES = {"off", "none", "0", "false", "no", "disabled"}

# 占位/演示地址特征（与 content-studio-v2\update.ps1 的 Test-UpdateAvailable 同口径，
# 加宽一点：example.*、本机、your-*、尖括号模板、changeme/todo/xxx）
_PLACEHOLDER_MARKERS = (
    "example.com", "example.org", "example.net",
    "localhost", "127.0.0.1", "0.0.0.0",
    "your-", "your_", "<", ">", "changeme", "todo", "xxx",
)


def is_placeholder_url(url) -> bool:
    """演示/占位地址 → 视为「未配置正式发布源」。

    注意：空字符串也算占位（没有地址就是没配）。
    """
    u = (url or "").strip().lower()
    if not u:
        return True
    return any(m in u for m in _PLACEHOLDER_MARKERS)


def is_usable_url(url) -> bool:
    """能不能真去拉/下载：协议白名单 + 非占位。"""
    u = (url or "").strip()
    if not u or is_placeholder_url(u):
        return False
    return bool(re.match(r"^(https?|file)://", u, re.I))


def resolve_manifest_url(env_name="UPDATE_MANIFEST_URL", default_url=None):
    """决定要不要联网拉清单、拉哪个。返回 URL 或 None（None = 不联网）。

    优先级：环境变量（可显式 off）→ DEFAULT_MANIFEST_URL → None。
    env 里写的是占位地址时按「明确要演示」处理 → 不联网（继续走本地清单）。
    """
    raw = (os.environ.get(env_name, "") or "").strip()
    if raw:
        if raw.lower() in _OFF_VALUES:
            return None
        return raw if is_usable_url(raw) else None
    d = DEFAULT_MANIFEST_URL if default_url is None else default_url
    return d if is_usable_url(d) else None


def version_compare(a, b):
    """语义化版本比较：返回 -1（a<b）/ 0（相等）/ 1（a>b）。
    按 '.' 分段、每段按整数比较；长度不齐以 0 补齐（2.1.1 == 2.1.1.0）。
    """

    def normalize(v):
        return [int(x) for x in str(v).strip().lstrip("vV").split(".") if x != ""]

    pa, pb = normalize(a), normalize(b)
    n = max(len(pa), len(pb))
    pa += [0] * (n - len(pa))
    pb += [0] * (n - len(pb))
    for x, y in zip(pa, pb):
        if x != y:
            return -1 if x < y else 1
    return 0


def _fetch_remote(url, timeout=5):
    """拉远端清单。只允许 http(s)（清单是配置，不需要 file://）。"""
    if not re.match(r"^https?://", (url or ""), re.I):
        return None
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def load_manifest():
    """返回 (manifest_dict_or_None, source)。

    source ∈ {'remote','local','placeholder','none'}：
      remote      = 云端清单（env 或 DEFAULT_MANIFEST_URL）
      local       = 本地真实清单（download_url 可用）
      placeholder = 本地演示清单（download_url 是 example.com 之类）→ 不算可升级
      none        = 什么都没有
    """
    url = resolve_manifest_url()
    if url:
        data = _fetch_remote(url)
        if data:
            return data, "remote"
    local = BACKEND_DIR / "update_manifest.json"
    if local.exists():
        try:
            data = json.loads(local.read_text(encoding="utf-8"))
        except Exception:
            return None, "none"
        # 演示清单：下载地址是占位的 → 诚实标 placeholder（绝不谎报有更新）
        if is_placeholder_url(data.get("download_url")):
            return data, "placeholder"
        return data, "local"
    return None, "none"


def build_update_info():
    current = APP_VERSION
    manifest, source = load_manifest()
    if not manifest:
        return {
            "name": APP_NAME,
            "current": current,
            "latest": current,
            "has_update": False,
            "channel": "stable",
            "published_at": None,
            "notes": [],
            "download_url": None,
            "sha256": None,
            "size": None,
            "homepage": None,
            "source": "none",
            "demo": False,
            "can_download": False,
        }
    latest = str(manifest.get("version", current))
    dl = manifest.get("download_url")
    demo = bool(source == "placeholder" or is_placeholder_url(dl))
    can_download = bool(is_usable_url(dl)) and not demo
    # 演示清单不算更新：否则用户点"下载"必然 404/连不上
    has_update = (not demo) and version_compare(latest, current) > 0
    notes = manifest.get("notes") or []
    if isinstance(notes, str):
        notes = [notes]
    return {
        "name": manifest.get("name", APP_NAME),
        "current": current,
        "latest": latest,
        "has_update": has_update,
        "channel": manifest.get("channel", "stable"),
        "published_at": manifest.get("published_at"),
        "notes": notes,
        "download_url": dl,
        "sha256": manifest.get("sha256"),
        "size": manifest.get("size"),
        "homepage": manifest.get("homepage"),
        "source": source,
        "demo": demo,
        "can_download": can_download,
    }
