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
