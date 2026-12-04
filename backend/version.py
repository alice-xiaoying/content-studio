"""应用版本单一来源（§16.7 H3 + v3.1-upgrade-strategy.md §7：版本号统一）。

权威链路（发版时只改根目录 VERSION.txt，其余全部派生）：
    git tag v2.x.y  →  VERSION.txt（唯一真相源）
                   →  backend/version.py（本文件，运行时读取）
                   →  frontend/package.json（_sync_version.py 同步）
                   →  打包脚本 _make_release.py（读 VERSION.txt 命名 app-<ver>.zip）

历史包袱：曾出现 frontend/package.json=2.1.0、分发包目录叫 v2.1.1、FastAPI version=1.0.0
三处各写各的，自动升级检测器拿不到可信的"当前版本"。现已收敛：
- 本文件不再硬编码版本，改为读取项目根目录的 VERSION.txt；
- 读不到时退回 DEFAULT_APP_VERSION（打包异常时的保险，正常不应触发）；
- /api/version 把这个值暴露给前端和启动器，供更新检测调用。
"""

from pathlib import Path

APP_NAME = "Content Studio"

# 预览版标记（2026-12-04）：这一版改动面很大，基础功能尚未逐项人工验收。
# 前端据此在顶栏挂「预览版」提示条（说明可能存在问题、下个版本修复）。
# 逐项验收通过、正式发版时改为 False（或删掉），提示条自动消失。
PREVIEW = True

# 仅当 VERSION.txt 缺失/读不到时使用（例如被单独拷走的 backend/）。正常以 VERSION.txt 为准。
DEFAULT_APP_VERSION = "3.1.0"

# VERSION.txt 位于项目根目录：backend/ 的上一级。
# 目标目录（app/backend + app/VERSION.txt）相对结构相同，无需改这里。
_VERSION_FILE = Path(__file__).resolve().parent.parent / "VERSION.txt"


def _read_version_file():
    try:
        text = _VERSION_FILE.read_text(encoding="utf-8").strip()
        return text or None
    except Exception:
        return None


APP_VERSION = _read_version_file() or DEFAULT_APP_VERSION
