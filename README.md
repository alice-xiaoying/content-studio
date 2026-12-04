<!-- 内容工作室 · Content Studio — 一站式公众号内容生产工具 / An all-in-one WeChat Official Account content studio -->

<div align="center">

<img src="docs/images/hero-alt.jpg" width="100%" alt="内容工作室 Content Studio — 一站式公众号内容生产工具：AI 写作 / 原子积木排版 / SVG 动画 / 模板库 / 本地 AI 生图 / 公众号一键导入" />

[![version](https://img.shields.io/badge/version-3.1.0-1a73e8)](CHANGELOG.md)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![platform](https://img.shields.io/badge/platform-Windows%2010%2B-9cf)](#快速开始--quick-start)
[![stack](https://img.shields.io/badge/stack-FastAPI%20%2B%20Vue3%20%2B%20Tiptap-blueviolet)](#repository-layout--仓库结构)

**[简体中文](#-中文文档)** | **[English](#-english)**

</div>

---

## ✨ 中文文档

### 功能亮点

<table>
<tr>
<td width="33%" align="center">
<img src="docs/images/feature-blocks.jpg" width="200" />

**🧱 原子积木排版**

基于 Tiptap 的积木系统：嵌套布局（两栏/左栏/右栏/行）、旋转/翻转/自由定位、一键导出**微信兼容 HTML**
</td>
<td width="33%" align="center">
<img src="docs/images/feature-ai.jpg" width="200" />

**🤖 AI 全流程**

多提供商 × 多 Key × **按功能绑定模型**；场景化写作、AI 工作流（VueFlow 可视化流水线）、内置 Studio Agent（命令执行 / 会话归档 / 语音输入）
</td>
<td width="33%" align="center">
<img src="docs/images/feature-animation.jpg" width="200" />

**🎞️ SVG 动画**

图层编排 + 关键帧，**CSS 动画 / SVG.js 双引擎导出**，公众号里也能动
</td>
</tr>
</table>

| | 能力 | 说明 |
|---|---|---|
| ✍️ | **AI 写作** | DeepSeek 等大模型驱动，通知公告/活动宣传/节日问候等场景化写作，正文直接输出排版 HTML |
| 🧱 | **原子积木排版** | 嵌套布局、文字自由化、变换（旋转/翻转/透明度）、秀米式插入空行、一键导出微信兼容 HTML |
| 📑 | **PPT 板（自由画布）** | 自由拖拽、8 向缩放、图层与锁定系统，长图文一画到底 |
| 🧩 | **模板库** | 主题/文章模板 + **链接转模板学习**（粘贴任意公众号推文 → 自动提取版式入库复用） |
| 🖼️ | **图片全链路** | 图库（压缩/标签/AI 筛选）· miniPaint 编辑器 · **SAM2 交互抠图** · AI 去背景/放大/去水印/局部重绘 |
| 🔀 | **AI 工作流** | VueFlow 可视化流水线：推文制作 / 模板学习 / 模板套用 |
| 📥 | **内容匠集成** | 公众号链接一键导入：微信原文直抓 + **图片全部本地化**（防盗链代理兜底），导入即转积木 |
| 🧠 | **AI 助手** | 内置 Studio Agent + CowAgent 插件：长期记忆 / 知识库 / 工具调用，随时对话 |
| 🚀 | **本地 AI 生图** | ComfyUI 插件：文生图/图生图/高清放大/去水印本地 GPU 运行；也可切云端（硅基流动） |

### 🚀 快速开始

**便携分发版（推荐）**

1. 解压到**纯英文、无空格**路径（如 `D:\ContentStudio`）
2. 双击 `ContentStudioLauncher.exe`（或 `start.bat`）
3. 面板自动完成环境安装（有 NVIDIA 装 CUDA torch，无显卡装 CPU 版），装完浏览器打开 http://localhost:8000

> **⚠️ 解压位置很重要**：千万不要解压到 `C:\Program Files` 这类受保护系统目录——Windows 会拦截写入，导致 API Key / 设置 / 数据库 / 上传全部静默保存失败。

**源码运行（开发者）**

```bash
# 后端（Python 3.10+）
cd backend
pip install -r requirements.txt
uvicorn main:app --port 8000

# 前端（Node.js 18+）
cd frontend
npm install
npm run dev        # 开发模式 http://localhost:5173
npm run build      # 构建到 frontend/dist（由后端 :8000 托管）
```

首次使用进「设置 → AI 模型」添加并绑定你的模型 Key；本地生图可选（把模型放进 `plugins/ComfyUI/models/`）。界面可切换中英（顶栏语言开关）。

### 服务端口

| 服务 | 端口 | 说明 |
|---|---|---|
| 主站（后端 + 前端构建） | 8000 | 日常入口 |
| ComfyUI（本地生图） | 8188 | 可选插件 |
| AI 助手（cowagent） | 9899 | 可选插件 |
| 内容匠（公众号编辑器） | 3001 | 可选插件 |

### 🧠 典型流程

1. **灵感 → 文章**：AI 工作流生成结构与正文
2. **排版**：拖积木、套模板，或导入公众号链接
3. **配图**：AI 生图 / 图库 / SAM2 抠图 / AI 去背景
4. **动效**：SVG 动画面板给标题和图片加动画
5. **发布**：复制微信兼容 HTML → 粘贴进公众号编辑器

### 🧱 插件架构

```
content-studio/
├─ core        主程序（后端 API + 前端 UI）… 双击启动器即可
└─ plugins/
   ├─ ComfyUI        本地 AI 生图（自动检测 GPU：CUDA / CPU torch）
   ├─ cowagent       AI 助手（记忆 + 知识库 + 工具）
   ├─ ContentCraft   公众号 SVG 排版编辑器
   └─ SAM            交互抠图（SAM2）
```

每个插件 = 一个文件夹 + `plugin.json`（类型/端口/健康检查/启动命令）+ 自举启动器（缺运行时自动创建、缺依赖自动安装）。**缺插件不影响主程序。**

### 📄 文档导航

- [使用指南（中文图文手册）](docs/USAGE.md)
- [架构概览](docs/ARCHITECTURE.md)（含英文版）
- [升级策略与启动器](docs/v3.1-upgrade-strategy.md)
- [更新日志](CHANGELOG.md) · [贡献指南](CONTRIBUTING.md) · [安全说明](SECURITY.md) · [行为准则](CODE_OF_CONDUCT.md)

---

## 🌍 English

### Highlights

| | Feature | Description |
|---|---|---|
| ✍️ | **AI Writing** | Powered by DeepSeek & other LLMs; scenario templates (notices / promos / greetings / news / edu); outputs layout-ready HTML |
| 🧱 | **Atomic-Block Editor** | Tiptap-based block system: nested layouts, transforms (rotate/flip/opacity), XiUMi-style spacing, one-click **WeChat-compatible HTML export** |
| 🎞️ | **SVG Animation** | Layer timeline + keyframes; dual-engine export (**CSS animation** for WeChat / **SVG.js**) |
| 📑 | **PPT Board (free canvas)** | Drag & drop, 8-dir resize, layer system & lock — draw long-form graphics end to end |
| 🧩 | **Template Library** | Theme/article templates + **learn-from-link** (paste any WeChat article → auto-extract reusable layout) |
| 🖼️ | **Image Workflow** | Library (compress/tag/AI filter) · editor (miniPaint) · **SAM2 interactive cutout** · AI background removal / upscale / watermark removal / inpainting |
| 🤖 | **Cloud AI Hub** | Multi-provider (DeepSeek / SiliconFlow / OpenAI / Anthropic / local agent), multi-key, **per-function model binding**, live connectivity test |
| 🔀 | **AI Workflow** | VueFlow visual pipelines: article production / template learning / template applying |
| 📥 | **ContentCraft** | One-click WeChat link import: raw-article fetching + **full image localisation**, auto-converted to blocks |
| 🧠 | **AI Assistant** | Built-in Studio Agent (command execution, session archive, voice input) + CowAgent plugin (long-term memory, knowledge base & tool use) |
| 🚀 | **Local AI Images (ComfyUI)** | Text2img / img2img / 4x upscale / watermark removal fully on your GPU — or switch to cloud |

### Quick Start

**Portable release (recommended)**

1. Unzip to a plain-ASCII path **without spaces** (e.g. `D:\ContentStudio`)
2. Double-click `ContentStudioLauncher.exe` (or `start.bat`)
3. The panel installs everything (CUDA torch for NVIDIA, CPU build otherwise), then opens http://localhost:8000

> **⚠️ Never unpack into protected system folders** such as `C:\Program Files` — Windows blocks writes there, so API keys / settings / database / uploads silently fail to save.

**Run from source**

```bash
# Backend (Python 3.10+)
cd backend && pip install -r requirements.txt && uvicorn main:app --port 8000

# Frontend (Node.js 18+)
cd frontend && npm install && npm run dev   # http://localhost:5173
```

### Supported AI Backends

- **Text**: DeepSeek, any OpenAI-compatible API, Anthropic, local CowAgent
- **Images**: SiliconFlow (Qwen-Image / Z-Image / Kolors …), local ComfyUI (SDXL / Z-Image / Wan …)
- **Cutout**: SAM2 (local), imgly (in-browser)

Manage multiple keys & per-function binding in **Settings → AI Models** with live connectivity tests. UI available in English & Chinese.

### Repository Layout

```
backend/                 FastAPI backend
├─ routes/               API routes (articles/images/templates/AI hub/contentcraft/settings…)
├─ services/             AI service (model hub / ComfyUI client / watermark / cutout…)
└─ main.py               app entry (conditional plugin loading)
frontend/                Vue3 + Vite frontend
├─ src/views/            pages (Editor / Gallery / AI Generate / AI Workflow / Templates / Settings…)
└─ src/components/       components (blocks / animation / PPT board / layers / settings panels…)
docs/                    documentation & images
```

---

<div align="center">

## 🤝 贡献 / Contributing

Issues, PRs and ideas welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).<br>
欢迎提 Issue / PR / 想法。

## 📄 License

[MIT](LICENSE) · 第三方组件版权归其各自作者所有 / Third-party components retain their own licenses.

---

<img src="docs/images/app-icon.jpg" width="56" alt="Content Studio" />

**内容工作室 Content Studio** · 本地优先，数据自己掌控 · Local-first, your data stays yours

</div>
