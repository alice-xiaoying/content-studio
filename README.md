# 🎨 Content Studio

**An all-in-one WeChat Official Account content studio** — AI writing, block-based layout, SVG animation, templates, image library & AI image tools, all running **locally** with your data fully under your control.

> For campus/community account editors, content creators and layout lovers: **from a WeChat article link or a spark of inspiration, to a polished animated WeChat article** — fully offline, no cloud lock-in.

![version](https://img.shields.io/badge/version-2.0-blue)
![license](https://img.shields.io/badge/license-MIT-green)
![platform](https://img.shields.io/badge/platform-Windows-9cf)
![stack](https://img.shields.io/badge/stack-FastAPI%20%2B%20Vue3-blueviolet)

---

## ✨ Highlights

| | Feature | Description |
|---|---|---|
| ✍️ | **AI Writing** | Powered by DeepSeek & other LLMs; scenario templates (notices / promos / greetings / news / edu); outputs layout-ready HTML |
| 🧱 | **Atomic-Block Editor** | Tiptap-based block system: nested layouts (two-column / left / right / row), free text styling, XiUMi-style row insertion, one-click **WeChat-compatible HTML export** (flattened sections + inline styles) |
| 🎞️ | **SVG Animation** | Layer timeline + keyframes; dual engine export (**CSS animation** for WeChat / **SVG.js**) |
| 📑 | **PPT Board (free canvas)** | Drag & drop, 8-dir resize, layer system & lock — draw long-form graphics end to end |
| 🧩 | **Template Library** | Theme/article templates + **learn-from-link** (paste any WeChat article → auto-extract reusable layout structure) |
| 🖼️ | **Image Workflow** | Library (compress/tag/AI filter) · editor (miniPaint) · **SAM2 interactive cutout** · AI background removal / upscale / watermark removal / inpainting / erase |
| 🤖 | **Cloud AI Hub** | Multi-provider (DeepSeek / SiliconFlow / OpenAI / Anthropic / local agent), multi-key, **per-function model binding**, online setup + real connectivity test |
| 🔀 | **AI Workflow** | VueFlow visual pipelines: article production / template learning / template applying |
| 📥 | **ContentCraft** | One-click WeChat link import: raw-article fetching + **full image localisation** (anti-hotlink proxy fallback), auto-converted to blocks |
| 🧠 | **AI Assistant (CowAgent)** | Local agent with long-term memory, knowledge base & tool use |
| 🚀 | **Local AI Images (ComfyUI plugin)** | Text2img / img2img / 4x upscale / watermark removal fully on your GPU — or switch to cloud (SiliconFlow Qwen-Image / Z-Image) |

## 🧱 Plugin Architecture

The core works out of the box; capabilities extend through optional plugins:

```
content-studio/
├─ core        main app (backend API + frontend UI) … double-click start.bat
└─ plugins/
   ├─ ComfyUI        local AI image gen (auto GPU detection: CUDA / CPU torch)
   ├─ cowagent       AI assistant (memory + knowledge + tools)
   ├─ ContentCraft   WeChat SVG layout editor
   └─ SAM            interactive cutout (SAM2)
```

Each plugin is a folder with `plugin.json` (type/port/health/start command) + a self-bootstrap launcher (auto-creates runtime, installs deps when missing). **Missing plugins never break the core.**

## 🚀 Quick Start

### A. Portable release (recommended for non-devs)

Unzip → double-click `start.bat` → browser opens `http://localhost:8000`. First run auto-installs runtime (CUDA torch if an NVIDIA GPU is detected, CPU otherwise).

> **⚠️ Install location matters.** Unpack to a plain-ASCII path **without spaces** and **never into a protected system folder** such as `C:\Program Files` — Windows blocks writes there, so API keys / settings / database / uploads will silently fail to save (e.g. “save failed” in the settings page, keys lost after restart). Use something like `D:\ContentStudio`.

### B. Run from source (developers)

**Backend** (Python 3.10+):

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --port 8000
```

**Frontend** (Node.js 18+):

```bash
cd frontend
npm install
npm run dev        # dev mode http://localhost:5173
npm run build      # build to frontend/dist (served by backend on :8000)
```

> First time: open Settings → add your AI keys (DeepSeek for writing / SiliconFlow for images). Local ComfyUI image gen is optional (drop a checkpoint into `plugins/ComfyUI/models/checkpoints/`).

### Services

| Service | Port | Note |
|---|---|---|
| Main site (backend + frontend build) | 8000 | daily entry |
| ComfyUI (local image gen) | 8188 | optional plugin |
| AI Assistant (cowagent) | 9899 | optional plugin |
| ContentCraft (WeChat editor) | 3001 | optional plugin |

## 🧠 Typical Flow

1. **Idea → article**: AI workflow generates structure & body;
2. **Layout**: drag blocks, apply a template, or import a WeChat link;
3. **Images**: AI generation / library / SAM2 cutout / AI background removal;
4. **Motion**: animate title & images with the SVG animation panel;
5. **Publish**: copy WeChat-compatible HTML → paste into the Official Account editor.

Full illustrated guide: [docs/USAGE.md](docs/USAGE.md) (Chinese, 中文使用指南).

## 📁 Repository Layout

```
backend/                 FastAPI backend
├─ routes/               API routes (articles/images/templates/AI hub/contentcraft/settings…)
├─ services/             AI service (model hub / ComfyUI client / watermark / cutout…)
└─ main.py               app entry (conditional plugin loading)
frontend/                Vue3 + Vite frontend
├─ src/views/            pages (Editor / Gallery / AI Generate / AI Workflow / Templates / Settings…)
└─ src/components/       components (blocks / animation / PPT board / layers / settings panels…)
docs/                    documentation
```

## 🔌 Supported AI Backends

- **Text**: DeepSeek, any OpenAI-compatible API, Anthropic, local CowAgent
- **Images**: SiliconFlow (Qwen-Image / Z-Image / Kolors …), local ComfyUI (SDXL / Flux …)
- **Cutout**: SAM2 (local), imgly (in-browser)

Manage multiple keys & per-function binding in **Settings → Cloud AI Models** with live connectivity tests.

## 🤝 Contributing

Issues, PRs and ideas welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

## 📄 License

[MIT](LICENSE). Third-party components retain their own licenses.

---
---

# 🎨 内容工作室 Content Studio（中文）

**一站式公众号内容生产工具** —— 写作、排版、配图、模板、素材管理、AI 创作一体化。

> 面向校园/机构公众号小编、内容创作者与排版爱好者：**从一个公众号链接或一个灵感，到一篇带 SVG 动画的精美推文**，全程本地运行、数据自己掌控。

## ✨ 功能亮点

| | 能力 | 说明 |
|---|---|---|
| ✍️ | **AI 写作** | DeepSeek 等大模型驱动，通知公告/活动宣传/节日问候等场景化写作，正文直接输出排版 HTML |
| 🧱 | **原子积木排版** | 基于 Tiptap：嵌套布局（两栏/左栏/右栏/行）、文字自由化、秀米式插入空行、一键导出**微信兼容 HTML**（平铺 section + 内联样式） |
| 🎞️ | **SVG 动画** | 图层编排 + 关键帧，**CSS 动画 / SVG.js 双引擎导出**，公众号里也能动 |
| 📑 | **PPT 板（自由画布）** | 自由拖拽、8 向缩放、图层与锁定系统，长图文一画到底 |
| 🧩 | **模板库** | 主题/文章模板 + **链接转模板学习**（粘贴任意公众号推文 → 自动提取版式入库复用） |
| 🖼️ | **图片全链路** | 图库（压缩/标签/AI 筛选）· miniPaint 编辑器 · **SAM2 交互抠图** · AI 去背景/放大/去水印/局部重绘/消除 |
| 🤖 | **云端 AI 总调度** | 多提供商 × 多 Key × **按功能绑定模型**（写作=文模型，生图=图模型），设置页在线配置 + 真实连通测试 |
| 🔀 | **AI 工作流** | VueFlow 可视化流水线：推文制作 / 模板学习 / 模板套用 |
| 📥 | **内容匠集成** | 公众号链接一键导入：微信原文直抓 + **图片全部本地化**（防盗链代理兜底），导入即转积木 |
| 🧠 | **AI 助手（CowAgent）** | 本地运行，长期记忆/知识库/工具调用，随时对话 |
| 🚀 | **本地 AI 生图（ComfyUI 插件）** | 文生图/图生图/高清放大/去水印本地 GPU 运行；也可切云端（硅基流动） |

## 🚀 快速开始

- **便携分发版**：解压 → 双击 `start.bat` → 浏览器打开 http://localhost:8000（有 NVIDIA 自动装 CUDA torch，无显卡装 CPU 版）
- **源码运行**：后端 `pip install -r backend/requirements.txt && uvicorn main:app --port 8000`；前端 `cd frontend && npm install && npm run dev/build`

> **⚠️ 解压位置很重要**：请放到**纯英文、无空格**的路径（如 `D:\ContentStudio`），**千万不要解压到 `C:\Program Files` 这类受保护系统目录**——Windows 会拦截写入，导致 API Key / 设置 / 数据库 / 上传全部静默保存失败（典型现象：设置页点保存报错、Key 配完重启就丢）。

首次使用进「设置 → 云端AI模型」添加并绑定你的模型 Key。

## 📄 文档导航

- [使用指南（中文图文手册）](docs/USAGE.md)
- [架构概览](docs/ARCHITECTURE.md)（含英文版）
- [更新日志](CHANGELOG.md) · [贡献指南](CONTRIBUTING.md) · [安全说明](SECURITY.md) · [行为准则](CODE_OF_CONDUCT.md)

## 📄 License 许可证

[MIT](LICENSE) · 第三方组件版权归其各自作者所有。
