# Architecture Overview

> Bilingual: **English first**, 中文版见下方.

Local-first architecture: **FastAPI monolith backend + Vue3 SPA frontend + optional local plugins**. All data stays on your machine; AI can be cloud or local per feature.

```
Browser (http://localhost:8000)  Vue3 + Naive UI + Tiptap + SVG.js + VueFlow
        │ REST /api/*
FastAPI backend (backend/)
  routes/    article/image/templates/ai/settings/contentcraft/...
  services/  ai_service / comfyui_client / model_registry / watermark_service / ...
  model_registry = Cloud AI hub core (provider × key × function binding → resolve)
        │                    │                    │
   SQLite (articles/library)  Cloud APIs           Local plugins
   templates/settings         DeepSeek/SiliconFlow ComfyUI / cowagent
                              OpenAI/Anthropic     ContentCraft / SAM
```

## Key designs

1. **Atomic-block layout (frontend)** — content = composable "blocks" (atomic nodes), nesting stored in `attrs.children` so **inner HTML never corrupts**: double-click to edit (blue frame follows nested path), drag to move/nest with inner/outer indicator, export as flattened sections + inline styles (WeChat compatible).

2. **Cloud AI hub** (`backend/services/model_registry.py`) — caller asks `resolve_model(function)` → registry (encrypted keys in settings.json) → AiService calls the real provider protocol (OpenAI-compatible / Anthropic / local). **You configure what gets used**: bound model first, then user-added same-provider model, else a clear prompt — never a silent hard-coded default. Cloud text2img: `/v1/images/generations`; cloud img2img: SiliconFlow `/v1/image/generations` (base64 image).

3. **Plugin system (portable build)** — `plugins/<name>/`: `plugin.json` (type/port/health/command) + `start-<name>.bat` (create venv → fix pyvenv.cfg → dep probe, install only when missing → launch). `start.bat` order: clean ports → verify core env → start backend → detect plugins (skip if port busy) → wait ready → print service summary. ComfyUI's first run **detects GPU** (`nvidia-smi`): CUDA torch cu126 (official index, Tsinghua mirror fallback) vs CPU; then verifies `torch.cuda.is_available()`. Dep probe makes restarts instant and offline.

4. **ContentCraft import pipeline** — WeChat link: raw fetch (`js_content`, original nesting) preferred, plugin fallback (3001) otherwise → image URL normalisation → concurrent local download → proxy fallback (anti-hotlink) → `{title, html, background}` → frontend converts to blocks.

5. **Data layer** — SQLite via SQLAlchemy (`content_studio.db`); template-learning JSON with atomic writes + `.bak/.bak2` rotation + self-healing; AI config `settings.json` (masked keys); uploads in `backend/uploads/`.

---

# 架构概览 Architecture

Content Studio 采用 **FastAPI 单体后端 + Vue3 单页前端 + 可选本地插件** 的本地优先架构。所有数据默认保存在本机，AI 能力可按需选择云端或本地。

```
┌─────────────────────────────────────────────────────────┐
│                    浏览器 (http://localhost:8000)         │
│  Vue3 + Naive UI + Tiptap + SVG.js + VueFlow             │
└──────────────────────────┬──────────────────────────────┘
                           │ REST /api/*
┌──────────────────────────▼──────────────────────────────┐
│  FastAPI 后端 (backend/)                                 │
│  routes/  业务路由层：article/image/templates/ai/…        │
│  services/ 业务服务层：ai_service / comfyui_client /      │
│            model_registry / watermark_service / …         │
│  model_registry  = 云端 AI 总调度核心                     │
│   (多提供商 × 多 Key × 功能绑定 → 调用前解析"该用哪个模型") │
└───────┬──────────────┬──────────────┬───────────────────┘
        │              │              │
   ┌────▼────┐   ┌─────▼─────┐  ┌─────▼─────┐
   │ SQLite  │   │ 云 API    │  │ 本地插件   │
   │ 文章/图库│  │ DeepSeek  │  │ ComfyUI   │
   │ /模板/设置│  │ 硅基流动   │  │ cowagent  │
   └─────────┘  │ OpenAI…   │  │ ContentCraft│
                └───────────┘  │ SAM        │
                               └───────────┘
```

## 关键设计

### 1. 原子积木排版（frontend）

编辑器内容由"积木"（原子节点）构成，嵌套结构存于 `attrs.children`，保证**内部 HTML 永不损坏**：

```
段落积木 / 图片积木 / 两栏(左右栏各为容器) / 行 / 空行…
        └── 任意积木内部可继续嵌套积木
```

- 编辑 = 双击进入（黑盒 contenteditable，蓝框按嵌套路径精确跟随）；
- 移动/嵌套 = 图层面板拖拽或编辑器内长按拖动（内外层判定线）；
- 导出 = 平铺 section + 内联样式，微信富文本兼容。

### 2. 云端 AI 总调度（backend/services/model_registry.py）

```
调用方 (ai_writing / image_generation / image_editing …)
        │  resolve_model(function_name)
        ▼
模型注册表（settings.json，Key 加密）
  provider: deepseek / siliconflow / openai / anthropic / cowagent / comfyui
  功能绑定：function → model_id
        ▼
AiService 按 provider 协议真实调用（OpenAI 兼容 / Anthropic / 本地）
```

- **用户配什么用什么**：绑定的模型优先，其次用户添加的同 provider 模型，全无则引导配置，绝不静默用固定默认；
- 云端生图走 OpenAI 兼容 `/v1/images/generations`；云端修图（图生图）走硅基流动 `/v1/image/generations`（图以 base64 传入）。

### 3. 插件系统（分发版）

```
plugins/<name>/
├─ plugin.json       类型/端口/健康检查/启动命令
├─ start-<name>.bat  自举：建 venv → 修 pyvenv.cfg → 依赖探测(缺才装) → 启动
└─ …运行文件
```

`start.bat` 启动顺序：清端口 → 校验核心环境 → 起后端 → 检测各插件（端口占用即跳过）→ 等待就绪 → 打印服务状态总览。

- ComfyUI 插件首次启动**探测显卡**：`nvidia-smi` 存在则装 CUDA torch（cu126，官方源失败自动切清华 pytorch-wheels 镜像），否则装 CPU 版；装后验证 `torch.cuda.is_available()`；
- 依赖"探测通过即跳过"，二次启动秒开、不重复联网。

### 4. 内容匠（公众号导入）链路

```
公众号链接
  ├─ mp.weixin.qq.com → 直抓原文(js_content 保留原始嵌套) ─┐
  └─ 其它/失败 → ContentCraft 插件解析 (3001) 降级        ─┤
        ▼                                                ▼
图片归一化 → 并发下载本地化(uploads) → 失败走代理(/proxy-image 防防盗链)
        ▼
返回 { title, html, background } → 前端转积木
```

### 5. 数据层

- 业务库：SQLite（`content_studio.db`），SQLAlchemy ORM；
- 模板学习库：`backend/data/learned_templates.json`（**原子写 + .bak/.bak2 轮换 + 损坏自愈**）；
- AI 配置：`backend/settings.json`（Key 混淆存储，仅本机）；
- 上传文件：`backend/uploads/`。

## 目录速览

```
backend/
├─ main.py             入口：路由挂载 + SAM/插件条件加载
├─ config.py           路径/默认配置（Key 置空，运行时读 settings）
├─ database.py         SQLite/SQLAlchemy
├─ routes/             21 个业务路由模块
├─ services/           AI/图片/模板等业务服务
└─ data/               模板学习库等 JSON 数据
frontend/
├─ src/views/          页面级组件（Editor/AiGenerate/AiWorkflow/TemplateLibrary/…）
├─ src/components/     排版积木/动画/PPT板/图层/设置面板等组件
└─ index.html + vite   Vite 构建，产物由后端 8000 托管
docs/                  文档（本目录）
```

---

# 附：路由 / 页面 / API 对照表（2026-10-25 · 第 29 批休整 D4 补）

> **先查表再改代码。** 历史上多次"改错文件"——最典型是把 `AiWorkflow.vue`（推文画布）当成
> ComfyUI 生图工作台去修。数据来源：`backend/main.py` 的 `include_router`、`frontend/src/router/index.js`、
> 各页面 `/api/*` 调用点。**改了路由/页面请同步更新本表。**

## A. 后端 router ↔ 前端消费方

| API 前缀 | 后端文件 | 主要消费方（前端） | 备注 |
|---|---|---|---|
| `/api/articles` | `routes/article.py` | `Editor.vue`、`Trash.vue`、`TemplateLibrary.vue`、**`AiWorkflow.vue`**（导出/回读） | `DELETE /{id}?hard=true` 才是真删（UI 默认软删=进废稿区）；探针清理必须 hard |
| `/api/folders` | `routes/folder.py` | `Editor.vue` | schema_version=2；递归计数、防成环 |
| `/api/images` | `routes/image.py` | `Gallery.vue`、`ImageEditor.vue`、`ImageEditModal.vue`、`GalleryPicker.vue`、`WorkbenchPanel.vue` | `filepath` 形如 `uploads/xxx.png`（**无前导斜杠**），显示时补 `/` |
| `/api/image-editor` | `routes/image_editor.py` | **当前无前端调用**（`grep api/image-editor src/` 0 命中；`ImageEditor.vue` 用 `/minipaint` iframe + `/api/images`） | 预留/MiniPaint 桥接后端，改前先确认要不要留 |
| `/api/tags` | `routes/tag.py` | `Gallery.vue` | |
| `/api/ai` | `routes/ai.py` + `ai_status.py` | `Editor.vue`、`Gallery.vue`、`AiWorkflow.vue`、`WorkbenchPanel.vue` | 无 Key 时 `/api/ai/call` 优雅拒 |
| `/api/ai-config` | `routes/ai_config.py` | `Settings.vue` **+ `components/settings/*` 六个子面板 + `GlobalModelManager.vue`** | 冒烟断言 `functions >= 6`；改 Key 逻辑要连子面板一起看 |
| `/api/ai-history` | `routes/ai_history.py` | **`QuickTools.vue`**（/ai 的快捷工具），Settings 里没有调用 | |
| `/api/workflows` | `routes/workflows.py` | **`WorkbenchPanel.vue`（工作台·工作流）** | 读 `backend/workflows/<id>/{meta.json,workflow.json}`；`available` 取决于 ComfyUI 在线且 `required_nodes` 齐 |
| `/api/flows` | `routes/flows.py` | **`WorkbenchPanel.vue`（工作台·流程）** | 读 `backend/flows/<id>/meta.json`；**只有流程有 `entry`（入口图）** |
| `/api/comfyui` | `routes/comfyui_models.py` | **`Settings.vue`**（工作台不调它 —— 工作台的模型枚举走 `/api/workflows/enums/{kind}`） | 外置盘未接 → 列表空 → 前端给人话提示 |
| `/api/model_paths` | `routes/model_paths.py` | `Settings.vue` | |
| `/api/templates` | `routes/templates.py` | `TemplateLibrary.vue`、`AiWorkflow.vue` | |
| `/api/library` | `routes/library.py` | `TemplateLibrary.vue` | |
| `/api/wechat` | `routes/wechat.py` | `Editor.vue` | 凭证走 `user_settings`（本地混淆落盘） |
| `/api/scraper` | `routes/scraper.py` | `Scraper.vue` | |
| `/api/contentcraft` | `routes/contentcraft.py` | `Editor.vue`、`App.vue`（iframe 逃生口） | **SSRF 收口点**：`proxy_image`/`download_one` 都走 `services/safe_url.py` |
| `/api/sam` | `routes/sam_route.py`（另有一份随包在 `plugins/SAM/sam_route.py`） | **`QuickTools.vue`**（/ai 快捷工具），编辑器里没有调用 | 插件未装时优雅降级；自取图 URL 已改走 `self_base_url()` |
| `/api/settings` | `routes/settings.py` | `Settings.vue` | |
| `/api/user_settings` | `routes/user_settings.py` | `Settings.vue`、`App.vue` | 跨机器迁移的持久层之一 |
| `/api/backup` | `routes/backup.py` | `Settings.vue` | |
| `/api/version`、`/api/check_update`、`/api/check_comfy_update` | `main.py` + `update_check.py` | `Settings.vue`（📦 更新 tab） | 版本单一来源 `backend/version.py` ↔ `VERSION.txt` |

## B. 前端 10 个路由

| 路径 | 页面 | 菜单 key | 职责 |
|---|---|---|---|
| `/` | `Editor.vue` | editor | 积木编辑器（写文章） |
| `/gallery` | `Gallery.vue` | gallery | 图片库（「去生图」→ `/ai?workflowId=img2img&imageId=X`） |
| `/ai` | `AiGenerate.vue` | ai | tab1 = `WorkbenchPanel.vue`（ComfyUI 工作流/流程）；tab2 = 快捷工具 |
| `/ai-workflow` | `AiWorkflow.vue` | ai-workflow | **推文图文画布**（推文制作/模板学习/模板套用），与 ComfyUI 无关 |
| `/image-editor` | `ImageEditor.vue` | image-editor | 独立图片编辑器 |
| `/scraper` | `Scraper.vue` | scraper | 图片采集 |
| `/trash` | `Trash.vue` | trash | 废稿区 |
| `/templates` | `TemplateLibrary.vue` | templates | 模板库 |
| `/settings` | `Settings.vue` | settings | 设置（AI/模型/更新/备份/凭证） |
| `/tools` | **重定向** → `/ai?tab=tools` | — | 解析后 `route.path` 已是 `/ai`，菜单高亮「AI 生成」（这不是 bug） |

**逃生口**（刻意保留的"退出应用内约束"通道）
- 编辑器「在 ComfyUI 中打开」→ `http://127.0.0.1:8188`（新窗口）。
- `App.vue`「内容匠」→ iframe 内嵌 `http://localhost:3001`（可"新标签打开"）。

## C. 插件（谁起、谁连、失败长什么样）

| 插件 | 端口 | 启动脚本（`content-studio-v2`） | 拉起方 | 失败表现 |
|---|---|---|---|---|
| ComfyUI | 8188 | `content-studio-v2/plugins/ComfyUI/start-comfyui.bat`（**这些脚本在构建仓 v2，不在本仓**） | `start.bat` [5/6]（`-WindowStyle Hidden`） | 工作台卡片全「缺节点」；日志 `plugins/ComfyUI/start.log` |
| ContentCraft（内容匠） | 3001 | `plugins/ContentCraft/start-contentcraft.bat` | 同上 | iframe 空白；日志 `plugins/ContentCraft/start.log` |
| cowagent（AI 助手） | 9899 | `plugins/cowagent/start-cowagent.bat` | 同上 | 浮动球无反应；日志 `plugins/cowagent/start.log` |
| SAM（非常驻服务） | — | `plugins/SAM/install-sam.bat` | 用户手动 | 抠图报"插件未安装"；日志 `install-sam.log` |

**隐藏启动两条铁律**（休整批 F 实证）：
1. 插件 bat **不能裸 `pause`**——`-WindowStyle Hidden` 下是不可见挂起（僵尸 cmd，连日志都没有）。
   统一写法：`if not defined CS_PLUGIN_NOPAUSE pause`；`start.bat` [5/6] 段设置 `CS_PLUGIN_NOPAUSE=1`。
2. 插件 bat 的**括号块内**不许裸 `)`、不放中文（`chcp 65001` 下多字节 + 块解析会炸，
   实测 `. was unexpected at this time.` + exit 255）。

## D. 端口口径（事故高发区）

| 场景 | 端口 | 说明 |
|---|---|---|
| 开发调试 / 探针 | **8010** | 探针打 `dist`（改源码必须 `npm run build` + `_sync_dist.py`）；8010 来自 `vite.config.js` 代理默认与探针默认 |
| 开发侧 `launcher.bat` | **8000** | ⚠️ launcher.bat 起的后端也是 8000（5173→8010 只是 vite 代理那一套）——**两种「开发口径」并存**，跑探针前先确认连的是哪个 |
| 出货包 | **8000** | `start.bat` 全家桶自洽（后端 8000，前端 dist 由同一 uvicorn 托管） |
| 后端/前端拼 URL | **不许写死** | 历史事故：`ai_service.py`、`Gallery.vue`、`ImageEditor.vue`、`ImageEditModal.vue`、`AiWorkflow.vue` 均硬编码过 8000/127.0.0.1:8000 → 8010 下取图全失败。**前端一律同源相对路径或 `location.origin`** |

## E. 编辑器核心概念（改积木/框/撤销前必读）

- **积木** = Tiptap 自定义 `section` 节点；`box`（几何/样式）+ `anim`（画板）挂 attrs，
  **任何改动都不能破坏 `box`/`anim`/HTML 的向后兼容**（老文章必须能打开）。
- **三模式**：`flow` / `offset`（**目前只是「标记」：不发任何 CSS，渲染与 flow 完全一致**，留给 S3 分组/reserve 用）/ `free`（绝对定位、整数 px）。
  ⚠️ `offset` 的 rect 就是布局盒 → 嵌套传导**不能**豁免它（C6 已按此修正）；`free` 只有 `x`、`y` 都有值才真绝对定位——
  `nestedFit.isNonFlow()` 的豁免判据必须与 `sectionTree.boxToCss()` 同口径（C6 已修正）。
- **两套框**：实线 `#section-overlay`=变换框（跟积木转）；虚线 `#section-overlay-aabb`=占位框
  （轴对齐，仅 rotate/flip 时出现）。显隐**必须**走组件级 `hideOverlays()`（两套一起收 + 取消在途 rAF）。
- **撤销**：自定义快照栈 + Tiptap history 双轨，按"最近操作类型"分流；结构操作 `addToHistory:false`
  且 `textSteps=0`；任何直接 dispatch/setNodeMarkup 的 store 函数开头都要 `pushUndo()`。
- **诊断开关**：`?sgdebug=1` → `window.__sgStore` / `window.__sgEditor`。
