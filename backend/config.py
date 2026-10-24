# 配置
import os
from pathlib import Path

DEEPSEEK_API_KEY = ""
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-v4-flash"  # 当前有效: deepseek-v4-flash, deepseek-v4-pro

SILICONFLOW_API_KEY = ""
SILICONFLOW_BASE_URL = "https://api.siliconflow.cn"
SILICONFLOW_IMAGE_MODEL = "Qwen/Qwen-Image"  # 可用于生图的模型

# 项目根目录（config.py 在 backend/ 下，上一级即根）
_BASE_DIR = Path(__file__).resolve().parent.parent

# 数据库 / 上传文件（P1 数据分家，v3.1-upgrade-strategy.md §4）
# data/ 是"两域升级都永不触碰"的用户数据区：db、uploads、settings.json、learned_templates。
# 旧布局（backend/ 下）由 migrate_data.py 在首次启动时自动搬迁，见该文件头注释。
# 可用环境变量 CS_DATA_DIR 覆盖数据目录位置（测试/绿色版场景）。
DATA_DIR = Path(os.environ.get("CS_DATA_DIR", "").strip() or (_BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_URL = f"sqlite:///{DATA_DIR / 'content_studio.db'}"

# ── ComfyUI 路径（支持两种内置布局）────────────────────────────
#   完整包: <root>/ComfyUI/          分发版: <root>/plugins/ComfyUI/
_comfyui_legacy = _BASE_DIR / "ComfyUI"
_comfyui_plugin = _BASE_DIR / "plugins" / "ComfyUI"


def _resolve_comfyui_dir():
    """ComfyUI 根目录解析，优先级（见 §16 升级方案「先指针解耦 → 再换内核」）：
    ① 环境变量 COMFYUI_PATH —— 指向本机已有的新版 ComfyUI（如秋叶 v3.2 的 0.30.2）
    ② 同目录 comfyui_path.txt（一行绝对路径）—— 便于不改代码切换
    ③ 内置自动探测（legacy / plugin）
    ①② 仅当指向的路径**存在**才生效；指向不存在的路径会被忽略并回退到 ③。
    默认行为（不设指针）与改造前完全一致，零回归风险。"""
    env = os.environ.get("COMFYUI_PATH", "").strip()
    if env:
        p = Path(env)
        if p.exists():
            return p
        print(f"[config] COMFYUI_PATH 指向不存在的路径，已忽略：{env}")
    ptr = Path(__file__).resolve().parent / "comfyui_path.txt"
    if ptr.exists():
        first = ptr.read_text(encoding="utf-8", errors="ignore").strip().splitlines()
        if first:
            p = Path(first[0].strip())
            if p.exists():
                return p
            print(f"[config] comfyui_path.txt 指向不存在的路径，已忽略：{first[0]}")
    if _comfyui_legacy.exists():
        return _comfyui_legacy
    if _comfyui_plugin.exists():
        return _comfyui_plugin
    return None


COMFYUI_DIR = _resolve_comfyui_dir()

# 默认 checkpoint 模型名（可在设置 / 环境变量覆盖）
COMFYUI_DEFAULT_MODEL = os.environ.get("COMFYUI_DEFAULT_MODEL", "sd_xl_base_1.0.safetensors")

# 文件上传（P1 后位于 data/uploads；URL 前缀 /uploads 不变，前端无感）
UPLOAD_DIR = str(DATA_DIR / "uploads")
MAX_IMAGE_SIZE_MB = 20
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "bmp", "svg"}
