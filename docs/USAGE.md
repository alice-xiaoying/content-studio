# 📖 Content Studio User Guide

> Bilingual: **English first**, 中文版见下方. Applies to v2.1 (portable & source builds).
> Portable build: unzip → double-click `start.bat` → browser opens `http://localhost:8000`.

## 1. Quick start

| Service | Port | Purpose |
|---|---|---|
| Main site | http://localhost:8000 | daily entry |
| ComfyUI | http://127.0.0.1:8188 | local AI image gen (plugin) |
| AI Assistant | http://127.0.0.1:9899 | chat assistant (plugin) |
| ContentCraft | http://localhost:3001 | WeChat SVG editor (plugin) |

`start.bat` prints a **service status summary** at the end (`[OK] Backend / AI assistant / ContentCraft / ComfyUI`).

**First-run setup (1 minute)**: Settings → Cloud AI Models → add a model (DeepSeek/SiliconFlow/…), bind it to a function (AI writing → text model; image gen → image model), press "test connectivity".

> No key? Local ComfyUI (after adding a checkpoint), layout/templates/image editing still work fully.

## 2. Writing

AI Writing: topic + style (notice/promo/greeting/news/edu) → title & layout HTML; key-point mode; or generate article structure first, then fill sections. Results open straight in the editor.

## 3. Layout (editor)

- **Atomic blocks** (🧱 bricks / 📦 components): heading/paragraph/image/card/two-column/left/right/row/spacer…
  - Move/nest: drag in the layer panel, or **long-press 350ms in canvas** (blue line shows insertion); drag into a frame = nest; to an outer separator = sibling;
  - Insert rows: layer hover → `+above` / `+below`;
  - Edit: double-click to enter (single-click selects); Delete removes selection;
  - **Free text**: select a text block → right-side Properties panel (font/size/color/bold/align/line-height/letter-spacing/shadow…) — WYSIWYG.
- **SVG animation panel** (🎞): canvas → layers (rect/circle/text/image…) → timeline animation → export **CSS animation** (WeChat-compatible) or **SVG.js**.
- **PPT board** (📑 in bricks tab): free-canvas workbench — components/layers/canvas/properties; text, images (incl. GIF), shapes; drag/8-dir resize/z-order/visibility/lock; great for long-form graphics.
- **WeChat export**: toolbar Export → copy HTML (.txt) → paste into WeChat editor (html-paste capable editors recommended; upload images to the library first so WeChat can access them).

## 4. Templates & learn-from-link

Template library: (1) apply a theme template to the current article; (2) **paste a WeChat article link → auto-extract its layout structure** (layout/styles/colors) → reusable template. Data stored locally (`backend/data/learned_templates.json`, atomic writes + auto backups).

## 5. Images & library

Upload (auto-compressed), tags, filter, AI-suggest; scraper (batch collect from a page URL); editor (miniPaint: crop/paint/filters/text); **SAM2 interactive cutout** (plugin, run `install-sam.bat` once); AI background removal (imgly / ComfyUI).

## 6. AI toolbox (image gen/edit)

Mode selectable: **cloud (SiliconFlow)** or **local ComfyUI**, or auto.

| Feature | Note |
|---|---|
| Text-to-image | prompt → image (prompt helper, history, download / save to library) |
| Image-to-image | upload + instruction (cloud/local); paint a mask = local inpaint |
| HD upscale | 4x super-resolution (local, model bundled) |
| Watermark removal | auto-detect text watermark → LaMa fill (model bundled) |
| Local inpaint | mask the region → regenerate only it |
| Erase / fix | remove & patch selected content |
| Image analysis | AI describes / recognises the image |

> Local features need no cloud key; cloud image gen needs a bound SiliconFlow image model.

## 7. AI workflow

VueFlow visual pipeline chaining "topic → analysis → writing → images → layout". Three modes: article production / template learning / template applying. Models follow your per-function binding.

## 8. WeChat link import (ContentCraft)

Editor → import article → paste `mp.weixin.qq.com/s/...` link:
1. raw-article fetching first (original nested structure, best for blocks);
2. **all images downloaded locally** (anti-hotlink proxy fallback);
3. content auto-converts to editable blocks.

Deep SVG layout extraction/reuse lives in the ContentCraft plugin page (port 3001).

## 9. AI Assistant (CowAgent)

Floating button bottom-right (or http://127.0.0.1:9899/chat). Bundled DeepSeek key in dev build; portable build ships empty — fill yours in the assistant settings. Long-term memory + knowledge base + tools; ask it project questions.

## 10. Settings: Cloud AI hub

Settings → Cloud AI Models: registry (multi-provider × multi-key, masked keys), **per-function binding** (AI writing / image gen / image editing / agent / analysis / workflow), real connectivity tests, cloud-gen switch, ComfyUI settings (default checkpoint, model scan).

Resolution order: bound model > user-added same-provider model > prompt to configure (never silently uses an unapproved fixed model).

## 11. Plugins

`plugins/` — each has `plugin.json` + bootstrap launcher.

| Plugin | Enable | Note |
|---|---|---|
| ComfyUI | automatic | first run installs torch: CUDA build if NVIDIA GPU found (~2.6GB), CPU otherwise |
| cowagent | automatic | own runtime; key configured in assistant settings |
| ContentCraft | automatic | service on 3001 |
| SAM | run `plugins/SAM/install-sam.bat` | restart to enable; interactive cutout |

Deleting a plugin folder disables that capability only. `start.bat` skips starting when the port is already taken.

## 12. Data & backup

| Data | Path |
|---|---|
| Articles/library/settings DB | `backend/content_studio.db` |
| Runtime AI config (encrypted keys) | `backend/settings.json` |
| Learned template library | `backend/data/learned_templates.json` |
| Uploaded images | `backend/uploads/` |

Backup = copy those files. Sanitise `settings.json`/DB before distributing (or use the packaging script).

## 13. FAQ

- ComfyUI "not ready" in start.bat? First run installs torch online (5-15 min by GPU); watch `plugins/ComfyUI/start.log`.
- "Configure API key / no model bound"? Settings → Cloud AI Models; or use local ComfyUI (needs checkpoint).
- Cloud img2img fails? Check model support & balance (HTTP 402 = insufficient balance).
- Upscale/watermark/inpaint fail? These are local: make sure ComfyUI (8188) is `[OK]` in the summary.
- Broken images after pasting into WeChat? External hotlinks get blocked — upload to the library / use WeChat's own uploader first.
- Port occupied? Re-run `start.bat` (auto-cleans 8000/8188) or kill leftover processes.
- Watermark removal / inpaint still spinning forever? The LaMa nodes now self-heal non-ASCII install paths (Chinese folder names): the model is auto-copied to a pure-ASCII `%TEMP%\cs_lama_cache` before loading. Install the portable build under a pure-ASCII path (e.g. `D:\ContentStudio`) to avoid the class of issues entirely.
- SAM cutout installed but not working? Re-run `plugins/SAM/install-sam.bat` — the installer now auto-installs the missing `iopath` dependency and performs a real model instantiation check.
- Settings page says “save failed” / API key never sticks after restart? Known bug, fixed in v2.1.0: the bundled `plugins/cowagent/config.json` was UTF-8 **with BOM** while the save path read it as plain UTF-8, so every save died with `Unexpected UTF-8 BOM` (nothing to do with Program Files). v2.1.0 reads the config with `utf-8-sig` and cleans any BOM on save. Also avoid write-protected folders such as `C:\Program Files`.
- ComfyUI keeps downloading torch although another Python env on this PC already has it? Create `plugins/ComfyUI/python-path.txt` containing the absolute path of that Python (e.g. `D:\env\.venv\Scripts\python.exe`); the launcher will reuse it with **zero download** (it must have the full dependency set - torch/torchvision/safetensors/aiohttp/yaml/einops/transformers/numpy/cv2/scipy). Delete the file to go back to auto-download.

---

# 📖 Content Studio 使用指南

> 适用版本：v2.1（用户分发版 / 源码运行版通用）
> 若使用**便携分发版**：解压 → 双击 `start.bat` → 浏览器自动打开 `http://localhost:8000`。

---

## 目录

1. [快速上手](#1-快速上手)
2. [写作](#2-写作)
3. [排版](#3-排版)
4. [模板库与版式学习](#4-模板库与版式学习)
5. [图片与图库](#5-图片与图库)
6. [AI 工具箱（生图/修图）](#6-ai-工具箱生图修图)
7. [AI 工作流](#7-ai-工作流)
8. [公众号链接导入（内容匠）](#8-公众号链接导入内容匠)
9. [AI 助手](#9-ai-助手)
10. [设置：云端 AI 模型总调度](#10-设置云端-ai-模型总调度)
11. [插件管理](#11-插件管理)
12. [数据与备份](#12-数据与备份)
13. [常见问题](#13-常见问题)

---

## 1. 快速上手

### 1.1 启动与界面

| 服务 | 端口 | 作用 |
|---|---|---|
| 主站 | http://localhost:8000 | 日常使用入口 |
| ComfyUI | http://127.0.0.1:8188 | 本地 AI 生图（插件） |
| AI 助手 | http://127.0.0.1:9899 | 对话助手（插件） |
| 内容匠 | http://localhost:3001 | 公众号 SVG 编辑器（插件） |

`start.bat` 启动后会在窗口末尾打印**服务状态总览**：`[OK] Backend / AI assistant / ContentCraft / ComfyUI`。

### 1.2 首次配置（必做，1 分钟）

打开「**设置 → 云端AI模型**」：

1. **添加模型**：点「+ 添加」→ 选提供商（DeepSeek / 硅基流动 / OpenAI…）→ 填 API Key → 选模型名；
2. **按功能绑定**：把模型绑定到对应功能（AI 写作 → 文本模型；云端生图 → 生图模型；AI 修图 → 支持图生图的模型）；
3. 点「测试连通」验证 Key 可用。

> 没有 Key？也能用：本地 ComfyUI 生图（需自行下载 checkpoint）、全部排版/模板/图片编辑功能、AI 工作流之外的本地能力都无需 Key。

---

## 2. 写作

「AI 写作」入口：

- **直接写**：填主题 → 选风格（通知公告/活动宣传/节日问候/新闻报道/教育科普）与语气 → 生成标题 + 正文 HTML；
- **要点式**：给若干要点，AI 扩写成通顺推文；
- **正文结构**：可让 AI 先生成文章结构（段落/小标题），再逐段生成。

生成结果直接进入编辑器排版。

---

## 3. 排版

### 3.1 原子积木

编辑器由**积木**组成：大标题 / 中标题 / 正文 / 图片 / 卡片 / 分割线 / 两栏布局 / 左栏 / 右栏 / 行 / 空行 / 图文组合…（🧱 积木页 + 📦 组件页均可用）。

- **移动/嵌套**：图层面板拖拽，或编辑器内**长按 350ms 拖动**（出现蓝线指示插入位置）；
  - 拖到布局框内 = 嵌进该框（上半插顶部 / 下半插底部）；
  - 拖到框外分隔线 = 同级插入；
- **插空行**：图层行悬停 → `＋上` / `＋下`；
- **编辑**：双击积木进入编辑（单击选中）；Delete 键删除所选积木；
- **文字自由化**：选中文字积木 → 右侧「属性」面板调整字体/字号/颜色/加粗/斜体/对齐/行距/字距/缩进/阴影等，所见即所得。

### 3.2 动画

分两层，别混：

**① 单个积木的入场动画 = 右侧「属性」面板 →「动画」组**（折叠项，点开）
淡入/上浮/左滑/放大…共 47 个效果，配触发方式（自动/循环/点击/悬停/延时）、时长、延迟、缓动。
导出的是微信兼容 CSS，公众号里自动/循环/延时可直接播；点击/悬停在公众号内降级为自动播放。

**② 多角色的复合动画 = 右栏「SVG动画」工作台**（双击文章里的画板也能打开）
图层（每个图层 = 一个角色）+ 积木编排 + 触发区，导出 SVG + SMIL（微信白名单兼容）。

工作台不是全屏盖住编辑器，有三种形态（右上角切换，会按形态记忆）：

| 形态 | 表现 | 什么时候用 |
|---|---|---|
| 浮窗（默认） | 居中浮窗，可拖动、右下角可缩放；**编辑器仍可见可点** | 边看版面边调动画 |
| 停靠 | 贴右边缘，拖左边缘改宽度 | 想要更长的竖向工作区 |
| 全屏 | 铺满屏幕（Esc 退回浮窗） | 图层多、需要大画布 |

点「SVG动画」时**不会**往文章里塞画板：文章里已有画板就定位到它；一块都没有时，
工作台顶部会出现「在文章里插入画板」提示，由你决定插不插、插在哪。
「应用到文章」写回的是打开时锁定的那块画板（浮窗下点到别的积木也不会写错地方）。

### 3.3 PPT 板（自由画布）

🧱 积木页 →「📑 PPT 板」插入 → 双击打开工作台：

- 组件库 / 图层栏 / 画布 / 属性栏四区；
- 文字、图片（支持 GIF）、形状自由摆放；8 向缩放、层级、显隐、排序、删除；
- **锁定系统**：图层锁定 / 全板锁定，锁定后导出位置固定（做长图文排版利器）。

### 3.4 导出微信格式

工具栏「导出」→ 复制 HTML（或 `.txt`）→ 粘贴到公众号编辑器（推荐「微信编辑器 / 意符(Efoo)」等支持 HTML 粘贴的编辑器）。导出为**平铺 section + 内联样式**，最大兼容微信富文本。

> 提示：公众号后台直接粘贴富文本时，图片请先用编辑器内「图片 → 上传到图库」保证微信可访问，或使用公众号自身图片上传。

---

## 4. 模板库与版式学习

「模板库」两个核心用法：

1. **套模板**：选主题模板 → 一键把版式应用到当前文章；
2. **链接转模板（学习）**：粘贴一篇**好看的公众号推文链接** → 系统抓取并**自动解析其版式结构**（布局/样式/配色）→ 存入本地模板库，之后任何文章都可套用这种版式。

模板库数据本地保存（`backend/data/learned_templates.json`，带自动备份与自愈），不会丢失。

---

## 5. 图片与图库

- **图库**：上传（自动压缩）、标签管理、按标签/名称筛选、AI 智能筛选配图；
- **图片采集**：输入图片页 URL → 批量抓取页面内图片入库；
- **图片编辑器**：裁剪/涂鸦/滤镜/文字…（内置 miniPaint）；
- **SAM2 交互抠图**：涂抹前景/背景 → 自动分割 → 导出透明 PNG（需启用 SAM 插件并安装依赖，见 §11）；
- **AI 去背景**：一键抠除背景（imgly 浏览器端模型 / ComfyUI 本地）。

---

## 6. AI 工具箱（生图/修图）

「AI 工具箱」集中了所有 AI 图像能力，出图方式可选：**云端（硅基流动）** 或 **本地 ComfyUI**，也可「自动」（本地可用优先，否则云端）。

| 功能 | 说明 |
|---|---|
| 文生图 | 描述 → 图片（可生成提示词再生成；历史记录可复用/下载/存图库） |
| 图生图 | 上传原图 + 修改描述 → 云端/本地重绘（涂抹局部 = 局部重绘） |
| 高清放大 | 4x 超分（本地 ComfyUI，模型已内置） |
| 去水印 | 自动检测文字水印区域并智能填充（LaMa 模型已内置） |
| 局部重绘 | 涂抹要修改的区域 → 只重绘该区域 |
| 消除/修补 | 选中区域内容擦除修补 |
| 图片分析 | 让 AI 描述/识别图片内容 |

> **本地功能**（放大/去水印/局部重绘/消除）只需 ComfyUI 插件，**无需任何云端 Key**；**云端生图**需要硅基流动模型绑定。

---

## 7. AI 工作流

「AI 工作流」= VueFlow 可视化流水线，把"主题 → 分析 → 写作 → 配图 → 排版"串成一条自动流水线。三种模式：

- **推文制作**：主题 → 自动分析 → 生成结构 → 逐段成文 → 配图建议 → 输出整篇；
- **模板学习**：把某篇文章/链接变成可复用模板；
- **模板套用**：选模板 → 填内容 → 直接产出排版好的文章。

画布上可自由增删/连接节点，模型在节点上选择（沿用设置里的功能绑定）。

---

## 8. 公众号链接导入（内容匠）

编辑器内「导入公众号文章」→ 粘贴 `mp.weixin.qq.com/s/...` 链接：

1. 优先**直抓微信原文**（保留原始嵌套结构，最适合转积木）；
2. 全部图片**下载到本地图库**（杜绝防盗链 403 裂图；个别失败自动走代理）；
3. 正文转换为可编辑积木 → 改字/换图/重排即可发布。

> 深度 SVG 版式提取/复用请用「内容匠」插件页面（3001，含模块提取、SVG 布局复用）。

---

## 9. AI 助手

右下角悬浮按钮（或 http://127.0.0.1:9899/chat）打开 **CowAgent**：

- 内置 DeepSeek Key 可直接对话（分发版为空，需在助手配置页填入你自己的 Key）；
- 拥有**长期记忆 + 知识库 + 工具调用**，可问它"怎么导出微信格式""帮我查模板保存在哪"之类，它会读项目文档回答。

---

## 10. 设置：云端 AI 模型总调度

「设置 → 云端AI模型」是本工具的能力中枢：

- **模型注册表**：多提供商 × 多 Key 集中管理（Key 加密存储，界面只显示掩码）；
- **功能绑定**：六大功能（AI 写作 / 云端生图 / AI 修图 / Agent 助手 / AI 分析 / AI 工作流）各自绑定模型；
- **连通测试**：每个模型可"测试连通"，真实发起最小调用验证；
- **云端生图开关**：关闭后仅用本地 ComfyUI；
- **ComfyUI 设置**：默认 checkpoint 选择、模型目录探测（自动扫描本地模型）。

模型解析优先级：**功能绑定模型 > 用户添加的同类模型 > 提示配置**（不会悄悄使用未经你确认的模型）。

---

## 11. 插件管理

插件目录：`plugins/`，每个插件含 `plugin.json`（名称/端口/健康检查/启动方式）+ 自举启动脚本。

| 插件 | 启用方式 | 备注 |
|---|---|---|
| ComfyUI | 自动（start.bat 检测到即启动） | 首次启动自动装 torch：有 NVIDIA 显卡装 CUDA 版（约 2.6GB），无显卡装 CPU 版 |
| cowagent | 自动 | 自带运行环境；Key 在助手设置里配置 |
| ContentCraft | 自动 | 内容匠服务（3001） |
| SAM | 双击 `plugins/SAM/install-sam.bat` | 装完依赖重启生效，提供交互抠图 |

删除某插件目录 = 停用该能力（核心功能不受影响）。`start.bat` 启动时若端口已被占用会跳过重复启动。

---

## 12. 数据与备份

| 数据 | 位置 |
|---|---|
| 文章/图库/设置数据库 | `backend/content_studio.db` |
| 运行时 AI 配置（含加密 Key） | `backend/settings.json` |
| 模板学习库 | `backend/data/learned_templates.json`（原子写 + 双备份） |
| 上传图片 | `backend/uploads/` |

**备份**：定期复制上述文件即可完整迁移。分发版给别人前请清空 `settings.json` 与 `content_studio.db`（或使用打包脚本自动净化）。

---

## 13. 常见问题

**Q：start.bat 里 ComfyUI 显示 not ready？**
A：首次启动需联网装 torch（按显卡 5-15 分钟），等待即可；查看 `plugins/ComfyUI/start.log`。

**Q：生图提示"请先配置 API Key / 未绑定模型"？**
A：到「设置 → 云端AI模型」添加并绑定生图模型；或改用本地 ComfyUI（需 checkpoint）。

**Q：云端图生图/修图失败？**
A：确认该账号支持所选模型，且余额充足（402 = 余额不足）。

**Q：放大/去水印/局部重绘失败？**
A：这些走本地 ComfyUI，确认 8188 已就绪（start.bat 状态总览应显示 `[OK] ComfyUI`）。

**Q：粘贴到公众号后图片裂了？**
A：公众号外链图片会被微信拦截，请先上传到图库再插入，或用微信官方图片上传。

**Q：端口被占用？**
A：多半是上次进程未退出，重跑 `start.bat` 会自动清理（8000/8188）；手动结束残留进程后重试。

- Q：去水印/局部重绘还是一直转圈不出图？
  A：LaMa 节点已内置"中文路径自愈"：模型路径含中文时会自动复制到纯 ASCII 的 `%TEMP%\cs_lama_cache` 再加载（绕开 Windows `torch.jit.load` 的 errno 42 崩溃）。建议把便携版装到纯英文路径（如 `D:\ContentStudio`）以彻底避开此类问题。

- Q：SAM 实时分割"装好了却用不了"？
  A：重新双击 `plugins/SAM/install-sam.bat`——新版安装器会自动补装此前漏掉的 `iopath` 依赖，并把自检升级为真实加载一次模型（依赖+权重+兼容性全验证）。

- Q：设置页点保存报"保存失败"，或 API Key 配完重启就丢？
  A：这是 v2.1.0 修掉的已知 bug：随包的 `plugins/cowagent/config.json` 是 UTF-8 **带 BOM** 的文件，而保存时按 utf-8 读 → 报 `Unexpected UTF-8 BOM` → 每次保存都被判“保存失败”（跟装在哪个盘、有没有 Program Files 权限无关）。v2.1.0 起读取改用 `utf-8-sig`，保存时会顺手清掉 BOM。另外也请避免解压到受写保护的目录（如 `C:\Program Files`）。

---

*更多问题欢迎提 Issue（GitHub）或直接问内置 AI 助手。*
