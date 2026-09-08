# Changelog 更新日志

> English follows Chinese per release (每个版本先英文后中文)。本项目遵循 [Keep a Changelog](https://keepachangelog.com/) 语义。

## [Unreleased]

### English

**Stability fixes from real-world field debugging.**

- **ComfyUI client timeouts**: task submission 10s → 120s; result polling 5s → 30s with automatic retry when ComfyUI is busy (image ops no longer fail with "spinner forever" while the job actually succeeds);
- **Non-ASCII install path self-healing** (portable plugin files): LaMa watermark-removal/inpaint nodes now detect Chinese/non-ASCII model paths and load `big-lama.pt` from a pure-ASCII `%TEMP%\cs_lama_cache` copy, avoiding the Windows `torch.jit.load` errno-42 crash;
- **SAM2 one-click installer**: now installs the previously missing `iopath` runtime dependency and its self-check really instantiates the model once (import + weights + compatibility), so "installed but unusable" can no longer hide.

### 中文

**真实环境联调后的稳定性修复。**

- **ComfyUI 客户端超时容错**：任务提交 10s→120s；结果轮询 5s→30s 且忙时自动重试（修掉"实际已出图、前端却一直转圈"的问题）；
- **中文/非 ASCII 安装路径自愈**（分发版插件文件）：LaMa 去水印/局部重绘节点检测到模型路径含中文时，自动把 `big-lama.pt` 复制到纯 ASCII 的 `%TEMP%\cs_lama_cache` 再加载，绕开 Windows `torch.jit.load` 的 errno 42 崩溃；
- **SAM2 一键安装器**：补装此前漏掉的 `iopath` 运行依赖，且自检升级为真实实例化一次模型（导入+权重+兼容性全验证），杜绝"装成功却不能用"。

---

## [2.0.0] - 2026-09-08

### English

**Plugin architecture + Cloud AI Hub.**

- **Plugin system**: core + optional plugins (ComfyUI local image gen / CowAgent assistant / ContentCraft WeChat editor / SAM cutout); each plugin declares `plugin.json` and self-bootstraps; missing plugins never break the core;
- **Cloud AI Hub**: multi-provider × multi-key registry (DeepSeek / SiliconFlow / OpenAI / Anthropic / local agent), per-function model binding, online setup + real connectivity tests, encrypted key storage;
- **Model-follows-your-config**: no hard-coded default image models — when unbound, the UI clearly guides you to configure one;
- **Cloud img2img fix**: adapted to SiliconFlow's real endpoint (`/v1/image/generations`, base64 image payload);
- **ComfyUI auto torch install with GPU detection**: NVIDIA → CUDA build (cu126, official index with Tsinghua mirror fallback); no GPU → CPU build; verifies `torch.cuda.is_available()` afterwards;
- **Local-image URL fix**: `/uploads/` outputs from upscale/inpaint are no longer misjudged as failures;
- **start.bat overhaul**: one-click startup + service status summary (incl. ComfyUI readiness);
- **Portable distribution**: bundled Python/Node runtime (no install), zero-key sanitised builds.

### 中文

**插件化架构 + 云端 AI 总调度。**

- **插件化**：核心 + 可选插件（ComfyUI 本地生图 / CowAgent 助手 / ContentCraft 内容匠 / SAM 抠图），`plugin.json` 声明 + 自举启动，缺省不影响核心；
- **云端 AI 总调度**：多提供商 × 多 Key 注册表，六大功能按需绑定模型，设置页在线配置 + 真实连通测试，Key 加密存储；
- **模型跟随用户配置**：不再内置固定默认生图/修图模型，未绑定时明确引导配置；
- **云端图生图修复**：适配硅基流动真实端点（`/v1/image/generations`，base64 传图）；
- **ComfyUI 自动装 torch + 显卡检测**：有 NVIDIA → CUDA 版（cu126，官方源/清华镜像兜底）；无显卡 → CPU 版；装后校验 CUDA 可用性；
- **图片本地产物 URL 修复**：放大/重绘等 `/uploads/` 产物不再被误判失败；
- **start.bat 体验重做**：一键拉起全部服务 + 服务状态总览（含 ComfyUI 识别成功）；
- **便携分发**：随包免装运行环境，零 Key 脱敏构建，解压即用。

## [1.0.0] - 2026-08-16

### English

**First official release (daily-driver ready).**

- AI writing (DeepSeek): styled notices/promos/greetings/news/edu with layout HTML output;
- Editor: Tiptap rich text + atomic blocks (heading/paragraph/image/card/two-column/…), nested layout, XiUMi-style row insert, free text formatting;
- SVG animation panel: layer timeline, CSS/SVG.js dual-engine WeChat-compatible export;
- PPT board: free-canvas workbench (text/image/shape, drag & resize, layers, lock system);
- Template library: theme/article templates + learn-from-link (auto backup & self-healing);
- Image library: compressed upload/tags/AI filter/scraper;
- Image editing: miniPaint + SAM2 interactive cutout + imgly background removal;
- AI toolbox: text2img / img2img / upscale / watermark removal / inpaint / erase (local ComfyUI + SiliconFlow cloud);
- AI workflow: VueFlow pipelines (article / template learning / template applying);
- ContentCraft: WeChat link import with image localisation + anti-hotlink proxy;
- AI Assistant CowAgent: memory / knowledge base / tools;
- Trash, AI history, operation logs.

### 中文

**首个正式版（可日常使用）。**

- AI 写作（DeepSeek）：风格化通知/宣传/问候/新闻/科普，正文输出排版 HTML；
- 编辑器：Tiptap + 原子积木、嵌套布局、秀米式插空行、文字自由化格式；
- SVG 动画面板：图层 + 关键帧，CSS/SVG.js 双引擎导出，微信兼容；
- PPT 板：自由画布工作台，拖拽缩放、图层、锁定系统；
- 模板库：主题/文章模板 + 链接转模板学习库（自动备份自愈）；
- 图片库：压缩上传/标签/AI 筛选/采集；
- 图片编辑：miniPaint + SAM2 交互抠图 + imgly 去背景；
- AI 工具箱：文生图/图生图/放大/去水印/局部重绘/消除；
- AI 工作流：VueFlow 三模式流水线；
- 内容匠：公众号链接导入，图片本地化 + 防盗链代理；
- AI 助手 CowAgent：长期记忆/知识库/工具调用；
- 废稿回收站、AI 历史、操作日志。
