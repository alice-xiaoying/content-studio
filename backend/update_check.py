"""应用更新检测（§16.7 H3 / ② 应用自身升级链路 第一步）。

职责：基于单一权威版本号（backend/version.py）和一份「发布清单」判断「有没有新版本」。

发布清单来源（按优先级）：
  1. 环境变量 UPDATE_MANIFEST_URL：指向一个托管的 JSON 清单（产品分发后使用）。
  2. 后端目录下的 update_manifest.json：本地清单（开发 / 演示用）。
  3. 都没有 → 返回 has_update=False、source="none"（永不 500）。

清单 JSON 字段：
  {
    "name": "Content Studio",
    "version": "2.2.0",
    "channel": "stable",
    "published_at": "2026-10-23",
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
import urllib.request
from pathlib import Path

from version import APP_NAME, APP_VERSION

BACKEND_DIR = Path(__file__).parent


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
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def load_manifest():
    """返回 (manifest_dict_or_None, source)。source ∈ {'remote','local','none'}。"""
    url = os.environ.get("UPDATE_MANIFEST_URL", "").strip()
    if url:
        data = _fetch_remote(url)
        if data:
            return data, "remote"
    local = BACKEND_DIR / "update_manifest.json"
    if local.exists():
        try:
            return json.loads(local.read_text(encoding="utf-8")), "local"
        except Exception:
            return None, "none"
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
        }
    latest = str(manifest.get("version", current))
    has_update = version_compare(latest, current) > 0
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
        "download_url": manifest.get("download_url"),
        "sha256": manifest.get("sha256"),
        "size": manifest.get("size"),
        "homepage": manifest.get("homepage"),
        "source": source,
    }
