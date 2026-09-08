import sys
from pathlib import Path

# uvicorn 的子进程可能跑在系统 Python 上而非 venv
# 这里在 Python 加载 site-packages 之前就把 venv 路径插入
# 写死路径不行，用 __file__ 算相对路径
sys.path.insert(0, str(Path(__file__).parent))
PYTHON_VENV = Path(__file__).parent.parent / ".venv" / "Lib" / "site-packages"
if PYTHON_VENV.exists():
    sys.path.insert(1, str(PYTHON_VENV))

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware
from database import engine, Base
from config import UPLOAD_DIR
import os
from routes import settings as settings_router

app = FastAPI(title="Content Studio", version="1.0.0")


class CacheControlMiddleware(BaseHTTPMiddleware):
    """SPA 缓存策略：
    - index.html / 无扩展名的 SPA 路由：不缓存（防旧页面引用已删除的旧 hash chunk，导致点击无反应/白屏）
    - /assets/ 带 hash 的静态资源：长期缓存（内容不可变）
    - /api/、/uploads/ 等：不动
    """

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        path = request.url.path
        if path.startswith("/assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif path.startswith("/api/") or path.startswith("/uploads/") or path.startswith("/comfyui-image"):
            pass
        elif path == "/" or path.endswith(".html") or "." not in path.rsplit("/", 1)[-1]:
            # SPA 入口或路由页面：强制重新校验，拿最新 index.html
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        return response


app.add_middleware(CacheControlMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

upload_path = Path(UPLOAD_DIR)
upload_path.mkdir(exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(upload_path)), name="uploads")

miniPaint_path = Path(__file__).parent / "miniPaint"
if miniPaint_path.exists():
    app.mount("/minipaint", StaticFiles(directory=str(miniPaint_path), html=True), name="minipaint")

from routes import article, image, ai, tag, scraper, image_editor, ai_history, ai_status, wechat, contentcraft, library, templates, comfyui_models
from routes import ai_config as ai_config_routes

# 建表必须在所有 models 注册之后（routes import 会带起 models）；
# 否则全新 db（分发包不携带 db）会建出零表 → “no such table”
Base.metadata.create_all(bind=engine)


# ComfyUI 图片代理：从 ComfyUI output 目录读取图片（支持双布局）
from config import COMFYUI_DIR
COMFY_OUTPUT_DIR = COMFYUI_DIR / "output" if COMFYUI_DIR else Path(__file__).parent.parent / "ComfyUI" / "output"


@app.get("/comfyui-image/{filename:path}")
async def serve_comfyui_image(filename: str):
    """代理 ComfyUI 生成图片，避免跨域问题"""
    filepath = COMFY_OUTPUT_DIR / filename
    if not filepath.exists():
        # 也尝试查找带前缀变体的文件
        for f in COMFY_OUTPUT_DIR.iterdir():
            if f.name.startswith(filename.split("_")[0]) if "_" in filename else False:
                filepath = f
                break
        else:
            return Response("Not found", status_code=404)
    if filepath.is_file():
        return FileResponse(str(filepath))
    return Response("Not found", status_code=404)

app.include_router(article.router)
app.include_router(image.router)
app.include_router(ai.router)
app.include_router(tag.router)
app.include_router(scraper.router)
app.include_router(image_editor.router)
app.include_router(contentcraft.router)
app.include_router(library.router)
app.include_router(ai_history.router)
app.include_router(ai_status.router)
app.include_router(comfyui_models.router)
app.include_router(ai_config_routes.router)
app.include_router(ai_config_routes.ai_call_router)


# SAM 路由：分发版=可选插件(plugins/SAM，装好依赖后启用)；开发版=backend 自带
def _load_sam():
    plugin_py = Path(__file__).parent.parent / "plugins" / "SAM" / "sam_route.py"
    if plugin_py.exists():
        try:
            import importlib.util
            flag = plugin_py.parent / "installed.flag"
            if not flag.exists():
                print("[SAM] 插件目录存在但未安装依赖 → 跳过（运行 install-sam.bat 后重启生效）")
                return
            sys.path.insert(0, str(plugin_py.parent))
            sys.path.insert(0, str(plugin_py.parent / "sam2-main"))
            spec = importlib.util.spec_from_file_location("sam_plugin_route", plugin_py)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            app.include_router(mod.router)
            print("[SAM] 插件路由已加载")
        except Exception as e:
            print(f"[WARNING] SAM 插件加载失败: {e}")
    else:
        # 开发版：backend 自带（torch 随 .venv）
        try:
            import routes.sam_route as sr
            app.include_router(sr.router)
        except Exception as e:
            print(f"[WARNING] SAM(开发版) 加载失败: {e}")


_load_sam()
app.include_router(wechat.router)
app.include_router(templates.router)
app.include_router(settings_router.router)

@app.get("/api/health")
def health():
    return {"status": "ok", "message": "Content Studio is running"}

frontend_path = Path(__file__).parent.parent / "frontend" / "dist"
if frontend_path.exists():
    app.mount("/", StaticFiles(directory=str(frontend_path), html=True), name="frontend")

    # SPA fallback: serve index.html for any unknown route
    @app.exception_handler(StarletteHTTPException)
    async def spa_fallback(request, exc):
        path = request.url.path
        is_api = any(path.startswith(p) for p in ("/api", "/uploads", "/minipaint", "/comfyui-image"))
        if exc.status_code != 404 or is_api:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
            )
        index_file = frontend_path / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
   