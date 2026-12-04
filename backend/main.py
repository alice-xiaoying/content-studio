import sys
from pathlib import Path

# uvicorn 的子进程可能跑在系统 Python 上而非 venv
# 这里在 Python 加载 site-packages 之前就把 venv 路径插入
# 写死路径不行，用 __file__ 算相对路径
sys.path.insert(0, str(Path(__file__).parent))
PYTHON_VENV = Path(__file__).parent.parent / ".venv" / "Lib" / "site-packages"
if PYTHON_VENV.exists():
    sys.path.insert(1, str(PYTHON_VENV))

# 自升级哨兵（第 82 批）—— 必须在导入 routes 之前跑：
# 上一次升级如果让进程起不来，这里会在下一次启动时把代码还原，
# 之后所有 import 读到的就是旧文件。main.py 自身的语法错误由 apply 前的
# py_compile 拦住，所以不会出现"连哨兵都进不去"的死锁。
try:
    from services.selfupgrade import boot_check as _upgrade_boot_check
    _UPGRADE_BOOT = _upgrade_boot_check()
    if _UPGRADE_BOOT.get("action") not in (None, "none", "first_boot", "confirmed"):
        print(f"[upgrade] {_UPGRADE_BOOT}")
except Exception as _e:      # 哨兵坏了不能拖垮主程序
    _UPGRADE_BOOT = {"action": "error", "error": str(_e)}

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware
from database import engine, Base, run_migrations
from config import UPLOAD_DIR
from version import APP_NAME, APP_VERSION, PREVIEW
from update_check import build_update_info
from comfy_update import build_comfy_update_info
from app_updater import (
    read_status, read_runtime, prepare_apply, schedule_self_exit,
    register_runtime, download_stage, spawn_updater,
)
from comfy_updater import (
    read_status as read_comfy_status,
    download_stage as comfy_download_stage,
    apply_pack as comfy_apply_pack,
    rollback as comfy_rollback,
    rerun_requirements,
)
import os
from routes import settings as settings_router
from routes import user_settings as user_settings_router
from routes import backup as backup_router
from routes import style_library as style_router

app = FastAPI(title=APP_NAME, version=APP_VERSION)


@app.on_event("startup")
async def _confirm_upgrade_boot():
    """启动成功 → 把升级哨兵标成 ok；下次启动就会收掉（不再回滚）。"""
    try:
        from services.selfupgrade import confirm_boot
        confirm_boot()
    except Exception as e:
        print(f"[upgrade] 确认启动失败（不影响使用）：{e}")
    # 文档页图会攒很多 PNG（一页 200~800KB），启动时清掉 7 天前的
    try:
        from services.agent_core import docvision
        n = docvision.cleanup(7)
        if n:
            print(f"[docs] 清理旧页图 {n} 个")
    except Exception as e:
        print(f"[docs] 清理页图失败（不影响使用）：{e}")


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


class UpdateRuntimeMiddleware(BaseHTTPMiddleware):
    """用 ASGI scope['server']（uvicorn 填入的真实监听地址）校正升级重启快照。

    为什么需要它：register_runtime() 在模块导入时跑，那时 uvicorn 还没 bind
    socket（lifespan startup 早于 bind），netstat 扫不到 → 端口只能靠 argv 猜，
    `python -c` 启动时连 argv 都猜不出（会错记成兜底 8000）。
    scope['server'] 是每个请求自带的权威值，第一个请求就能把快照写准。
    开销：每次请求多两次文件 IO 判断，可忽略；pid+port 都对就跳过。
    """

    async def dispatch(self, request, call_next):
        try:
            srv = request.scope.get("server")
            if srv and srv[1]:
                rt = read_runtime()
                if (not rt or rt.get("pid") != os.getpid()
                        or int(rt.get("port") or 0) != int(srv[1])):
                    register_runtime(port=int(srv[1]), host=srv[0])
        except Exception:
            pass
        return await call_next(request)


app.add_middleware(UpdateRuntimeMiddleware)

app.add_middleware(
    CORSMiddleware,
    # 只放本机来源。以前是 ["*"] —— 意味着任何网页都能跨域 POST 到
    # 127.0.0.1:8000 的 /api/ai/agent-upgrade/*（那条接口会写 backend/*.py
    # 并在重启后执行），等于"打开一个网页就能改你硬盘上的代码"。
    # 打包版和 dev 都是 localhost / 127.0.0.1，用正则覆盖端口即可。
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$",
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

from routes import article, image, ai, tag, scraper, image_editor, ai_history, ai_status, wechat, contentcraft, library, comfyui_models
from routes import folder as folder_routes
from routes import ai_config as ai_config_routes
from routes import workflows as workflows_router
from routes import model_paths as model_paths_router
from routes import flows as flows_router

# P1 数据分家：先把旧布局（backend/ 下）的用户数据搬到 data/，再建表/迁移。
# 必须在 create_all / run_migrations 之前——它们操作的就是 data/content_studio.db。
# 幂等：无旧数据时是 no-op；失败只告警不拦截启动（详见 migrate_data.py 头注释）。
from migrate_data import migrate_legacy_data
migrate_legacy_data()

# 建表必须在所有 models 注册之后（routes import 会带起 models）；
# 否则全新 db（分发包不携带 db）会建出零表 → “no such table”
Base.metadata.create_all(bind=engine)

# 迁移链：create_all 只建"不存在的表"，**不会给已有表加列**。
# 所有字段变更都走 migrations/*.sql（见 database.py 头注释）。
# ⚠️ 开发期的老库靠这一步补齐；分发的全新库由 create_all 直接建出完整结构。
run_migrations()

# P2 应用升级（域 A apply 链）：把当前后端进程的启动方式落盘
# （data/update_runtime.json = {pid, port, executable, argv, cwd}），
# 升级完成后 updater 据此用一模一样的命令把后端拉起来。
# ⚠️ 导入期 uvicorn 还没 bind socket，端口可能猜不准 → 由上面的
#    UpdateRuntimeMiddleware 在第一个请求时用 scope['server'] 校正。
# 幂等：每次启动刷新；失败只告警不拦截启动。
try:
    register_runtime()
except Exception as e:
    print(f"[WARNING] register_runtime 失败（不影响启动）: {e}")


# ComfyUI 图片代理：从 ComfyUI output 目录读取图片（支持双布局）
from config import COMFYUI_DIR
COMFY_OUTPUT_DIR = COMFYUI_DIR / "output" if COMFYUI_DIR else Path(__file__).parent.parent / "ComfyUI" / "output"


@app.get("/comfyui-image/{filename:path}")
async def serve_comfyui_image(filename: str):
    """代理 ComfyUI 生成图片，避免跨域问题

    `{filename:path}` 会把 `../` 原样收进来 —— 以前直接
    `COMFY_OUTPUT_DIR / filename`，`/comfyui-image/../../backend/config.py`
    能读走任意本地文件。realpath 之后必须仍落在输出目录里才给。
    另外目录不存在时 `iterdir()` 会抛 FileNotFoundError（500），先判 isdir。
    """
    root = os.path.realpath(str(COMFY_OUTPUT_DIR))
    if not os.path.isdir(root):
        return Response("Not found", status_code=404)
    filepath = os.path.realpath(os.path.join(root, filename))
    if filepath != root and not filepath.startswith(root + os.sep):
        return Response("Not found", status_code=404)
    if not os.path.isfile(filepath):
        # 也尝试查找带前缀变体的文件（ComfyUI 会加序号前缀）
        prefix = filename.split("_")[0] if "_" in filename else ""
        if prefix:
            for f in os.scandir(root):
                if f.is_file() and f.name.startswith(prefix):
                    filepath = f.path
                    break
            else:
                return Response("Not found", status_code=404)
        else:
            return Response("Not found", status_code=404)
    return FileResponse(str(filepath))


@app.get("/api/version")
async def api_version():
    """供自动升级检测器（§16.7 S3）读取当前应用版本号。

    版本号唯一来源见 backend/version.py —— 分发包靠它判断"要不要升"，
    所以这里只回传那个权威值，不在别处另写。
    """
    return {"name": APP_NAME, "version": APP_VERSION, "channel": "preview" if PREVIEW else "stable"}


@app.get("/api/check_update")
async def api_check_update():
    """更新检测（② 应用自身升级链路 第一步）。只读，不触发任何下载/替换。

    清单来源见 backend/update_check.py 的 load_manifest：优先环境变量
    UPDATE_MANIFEST_URL（托管的 JSON 清单），否则后端目录下的 update_manifest.json，
    都没有则 has_update=False、source="none"。真正的「下载→备份→迁移→回滚」由启动器（③/S3）完成。
    """
    return build_update_info()


@app.get("/api/check_comfy_update")
async def api_check_comfy_update():
    """内置 ComfyUI 更新检测（② 域 B，移植绘世「频道清单 + 锁定 git ref」模型）。
    只读，不触发下载 / git checkout / 替换 / 重启；那部分由启动器（③）完成。
    清单来源见 backend/comfy_update.py：优先 COMFY_MANIFEST_URL，否则本地 comfy_manifest.json。
    """
    return build_comfy_update_info()


# ===== ② 域 A「应用自身升级」执行链（P2；executor 见 backend/app_updater.py） =====
# 与检测（check_update）严格分工：那三个 GET 只读；这里 POST 才碰程序文件。
# 全程铁律：只写 data/update_staging|update_backup|update_status.json，
# db / uploads / settings.json / learned_templates 一律不读不写。

@app.get("/api/update/status")
async def api_update_status():
    """升级状态机轮询：idle → downloading → verifying → downloaded
    → applying → applied（或 rolled_back / error）。前端据此驱动进度UI。"""
    return read_status()


@app.post("/api/update/download")
def api_update_download(payload: dict):
    """把发布包下载/复制到 data/update_staging/app.zip 并校验 sha256。

    同步端点（FastAPI 自动丢线程池，不堵事件循环）。远程 URL 必须带 sha256
    （清单缺字段直接拒，防中间人篡改）；本地路径（演示/内网）可省。
    只写 staging，不碰任何程序文件。
    """
    url = str(payload.get("url") or "").strip()
    sha = str(payload.get("sha256") or "").strip()
    if not url:
        return {"ok": False, "error": "缺少 download_url"}
    return download_stage(url, sha)


@app.post("/api/update/apply")
async def api_update_apply(payload: dict):
    """执行升级（破坏性动作，前端须二次确认）。

    流程：写 pending.json → spawn detached updater 进程 → 本进程 1.2s 后自退
    （给本响应留出返回时间）。updater 独立完成：杀旧进程树 → zip 三重安检 →
    备份 → 原子解压 → 校验新 VERSION.txt → 原样重启 → 任一步失败自动回滚。
    ⚠️ 调用后本后端会重启，前端应转去轮询 /api/update/status。
    """
    to_version = str(payload.get("to_version") or "").strip()
    r = prepare_apply(to_version)
    if r.get("ok"):
        schedule_self_exit(1.2)
        return {"ok": True, "message": "升级已启动，应用即将重启…"}
    return r


@app.post("/api/update/rollback")
async def api_update_rollback():
    """一键回滚到最近一次升级前的备份（升级后发现问题时用）。

    与 apply 同模式：spawn detached rollback 进程干活（杀进程 → 还原 → 重启），
    本进程 1.5s 后自退，让响应先回去。
    """
    if not spawn_updater(mode="rollback"):
        return {"ok": False, "error": "无法启动回滚进程"}
    schedule_self_exit(1.5)
    return {"ok": True, "message": "回滚已启动，应用即将重启…"}


# ===== P3 域 B（内置 ComfyUI）升级执行链 =====
# 与域 A 的关键差异：换的是 ComfyUI 文件、重启的是 ComfyUI（8188），
# 后端进程不重启 → 同步执行即可（FastAPI 线程池），不需要 detached updater。

@app.get("/api/comfy_update/status")
async def api_comfy_update_status():
    """读 data/comfy_update_status.json（状态机与域 A 平行）。"""
    return read_comfy_status()


@app.post("/api/comfy_update/download")
def api_comfy_update_download(payload: dict):
    """下载 comfy-core / comfy-plugins 发布包到 data/comfy_update_staging/ 并校验 sha256。"""
    pack = str(payload.get("pack") or "").strip()
    url = str(payload.get("url") or "").strip()
    sha = str(payload.get("sha256") or "").strip()
    if pack not in ("comfy-core", "comfy-plugins"):
        return {"ok": False, "error": "pack 只支持 comfy-core / comfy-plugins"}
    if not url:
        return {"ok": False, "error": "缺少 url"}
    return comfy_download_stage(pack, url, sha)


@app.post("/api/comfy_update/apply")
async def api_comfy_update_apply(payload: dict):
    """执行 ComfyUI 升级（停 ComfyUI → 备份 → 替换受管文件 → 重启 → 就绪校验）。

    ⚠️ 会重启 ComfyUI（生图功能暂停约 1 分钟）；失败自动回滚。
    只替换包内受管条目；models/input/output/user/temp/路由配置/用户自装插件绝不碰。
    """
    pack = str(payload.get("pack") or "").strip()
    if pack not in ("comfy-core", "comfy-plugins"):
        return {"ok": False, "error": "pack 只支持 comfy-core / comfy-plugins"}
    return comfy_apply_pack(pack)


@app.post("/api/comfy_update/rollback")
async def api_comfy_update_rollback():
    """一键回滚 ComfyUI 到最近一次升级前的备份（停 → 还原 → 重启）。"""
    return comfy_rollback()


@app.post("/api/comfy_update/requirements")
async def api_comfy_update_requirements():
    """requirements 重跑（清单 requirements_changed=true 时前端出现按钮）。

    后台线程执行 pip install，进度走 /api/comfy_update/status 轮询。
    """
    return rerun_requirements()


app.include_router(article.router)
app.include_router(folder_routes.router)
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
app.include_router(model_paths_router.router)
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
app.include_router(workflows_router.router)
app.include_router(flows_router.router)
app.include_router(settings_router.router)
app.include_router(user_settings_router.router)
app.include_router(backup_router.router)
app.include_router(style_router.router)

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
   