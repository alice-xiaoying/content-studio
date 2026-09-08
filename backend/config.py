# 配置
import os
from pathlib import Path

DEEPSEEK_API_KEY = ""
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-v4-flash"  # 当前有效: deepseek-v4-flash, deepseek-v4-pro

SILICONFLOW_API_KEY = ""
SILICONFLOW_BASE_URL = "https://api.siliconflow.cn"
SILICONFLOW_IMAGE_MODEL = "Qwen/Qwen-Image"  # 可用于生图的模型

# 数据库（绝对路径锚定 backend 目录：从项目根/任意目录启动都指向同一库，
# 避免之前“从根目录启动 → 新建一个空 content_studio.db → 文章 0 篇”的坑）
_BASE_DIR = Path(__file__).resolve().parent.parent  # 项目根目录
DATABASE_URL = f"sqlite:///{Path(__file__).resolve().parent / 'content_studio.db'}"

# ── ComfyUI 路径（支持两种布局）────────────────────────────
#   完整包: <root>/ComfyUI/          分发版: <root>/plugins/ComfyUI/
_comfyui_legacy = _BASE_DIR / "ComfyUI"
_comfyui_plugin = _BASE_DIR / "plugins" / "ComfyUI"
if _comfyui_legacy.exists():
    COMFYUI_DIR = _comfyui_legacy
elif _comfyui_plugin.exists():
    COMFYUI_DIR = _comfyui_plugin
else:
    COMFYUI_DIR = None  # ComfyUI 未安装

# 默认 checkpoint 模型名（可在设置 / 环境变量覆盖）
COMFYUI_DEFAULT_MODEL = os.environ.get("COMFYUI_DEFAULT_MODEL", "sd_xl_base_1.0.safetensors")

# 文件上传（基于 config.py 所在目录，不受工作目录影响）
UPLOAD_DIR = str(Path(__file__).parent / "uploads")
MAX_IMAGE_SIZE_MB = 20
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "bmp", "svg"}
