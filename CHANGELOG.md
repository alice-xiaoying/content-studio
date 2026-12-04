# Changelog 更新日志

> English follows Chinese per release (每个版本先英文后中文)。本项目遵循 [Keep a Changelog](https://keepachangelog.com/) 语义。
> 完整发布说明见 [docs/release-notes-v3.1.0.md](docs/release-notes-v3.1.0.md) 与 [docs/release-notes-v3.0.0.md](docs/release-notes-v3.0.0.md)。

## [3.1.0] - 2026-12-04 〔预览版 / Preview〕

### English

**Agent execution, session archive, voice input, bilingual UI + a full bug sweep.**

- **Studio Agent can now execute**: 12 new exec tools (`run_command` / `run_python` / `pip_install` / `start_process` / process listing & stop / `sysinfo` / `check_port` / `http_request` / `open_url` / `get_time`; 38 → 50 tools) with a three-tier permission (Off / Ask per command / Auto), command classification (safe / risky / hard-blocked), process-tree kill and human-in-the-loop approval — the model cannot approve itself;
- **Session archive & management**: conversations are archived (recoverable) instead of hard-deleted; Active/Archived tabs with date grouping, search, pin, rename, bulk ops, MD/JSON export;
- **Voice input**: Web Speech mic button with live interim results (entered into the box, never auto-sent); input auto-grows to 168 px then scrolls internally; agent panel widened to 720;
- **EN/ZH language switch** for top nav / settings / agent panels (default Chinese); permission tiers renamed to the unambiguous Off / Ask / Auto set;
- **New background styling**: page-level colour recipes (tech / lecture / ink / cute / daily), one local poster-motif block per article, and feathered block edges (37-line gradient instead of a hard cut);
- **Bug sweep (full review)**: fixed silent skeleton fallback (`sec_gallery` lost its def), string-array `sections`/timeline crashes, a never-defined `theme` that silently disabled geometric flourishes, event-loop blocking (screenshot / doc-render / backup now on thread pools), atomic `settings.json` writes (no more half-written key loss), post-restore migrations, a path-traversal in `/comfyui-image/{path}`, tool-cache keying by tool+args (stale re-renders), and a dozen layout/typography fixes (16 px type tier, duplicated `letter-spacing`, `\s` regex typo, gallery AI-filter broken thumbs…);
- **Cold-start fixes for the portable build**: backend-first `start.bat` (optional downloads come after the UI is up), ASCII-only batch comments (GBK decode used to swallow lines), proxy env-var dedup before `Start-Process`, launcher crash on drive roots;
- **One-click portable bundle** (`ContentStudio-v3.1.0-portable.zip`): launcher + bundled Python runtime + backend + frontend + ComfyUI + SAM + ContentCraft, key-sanitised — unzip to a plain-ASCII path and double-click `ContentStudioLauncher.exe`; component zips (app / models / fonts / comfy-core / comfy-plugins + 3 plugin packages) remain for incremental upgrades; pre-release key-residue scan is 0-hit.

### 中文

**Agent 会执行命令了：会话归档、语音输入、中英界面 + 一轮全量 bug 审查。**

- **内置 Agent 执行能力**：新增 12 个执行工具（`run_command` / `run_python` / `pip_install` / `start_process` / 进程查看与终止 / `sysinfo` / `check_port` / `http_request` / `open_url` / `get_time`，工具 38 → 50），三档执行权限（禁止执行 / 逐条确认 / 自动执行），命令分级 + 硬阻断名单 + 进程树终止；审批握手要求人工确认，模型不能自己批准自己；
- **会话归档与管理**：历史对话改归档（可恢复）而非硬删除——活跃/归档双页签、日期分组、搜索、置顶、重命名、批量操作、MD/JSON 导出；
- **语音输入**：麦克风按钮（Web Speech API）实时显示中间结果，结果进输入框不自动发送；输入框自动增高到 168px 后内部滚动，Agent 面板加宽 720；
- **中英双语切换**：顶栏 / 设置 / Agent 面板，默认中文；权限档位正式名统一为「禁止执行 / 逐条确认 / 自动执行」；
- **排版新画法**：整页底色五套风格（科技/讲义/水墨/可爱/日常）、一篇一块局部底纹（章头海报块或海报带）、深色块上下羽化渐隐（边缘跳变 0.63 → 0.028）；
- **全量 bug 审查修复**：骨架静默降级（`sec_gallery` 函数头丢失）、`sections`/时间轴字符串数组崩溃、`theme` 未定义导致几何手法从未生效、事件循环阻塞（截图/文档读图/备份改线程池）、`settings.json` 原子写（不再丢 Key）、恢复备份后自动补迁移、`/comfyui-image` 路径穿越、工具缓存按"工具+参数"命中（换主题不再拿旧稿）、以及字号档位/字距/正则等十来处排版修复；
- **便携包冷启动**：`start.bat` 后端优先（可选下载排后面，缺网也能进界面）、批处理只用 ASCII 注释（GBK 解码吞行）、代理环境变量去重、启动器盘符根目录崩溃修复；
- **一键便携包**（`ContentStudio-v3.1.0-portable.zip`）：启动器 + 内置 Python 运行时 + 后端 + 前端 + ComfyUI + SAM + 内容匠，零 Key 脱敏——解压到纯英文路径，双击 `ContentStudioLauncher.exe` 即用；组件包（app / models / fonts / comfy-core / comfy-plugins + 3 个插件包）继续用于增量升级；发版前测试数据与 API Key 残留扫描 0 命中。

## [3.0.0] - 2026-12-04

### English

**AI layout rebuilt on measurement, Figma-style editor transforms, local-model support, UI consolidation.**

- **AI layout, rewritten**: instead of asking an LLM to rewrite whole HTML, the pipeline measures style statistics (colour / type rhythm / card structure / tone) from 3+ sample articles into a *style profile*, or fills a template by exact slot mapping (code writes the HTML — structure and images are guaranteed untouched, protected slots like bylines are never rewritten);
- **Local model backends** (Ollama / LM Studio / llama.cpp / vLLM) with empty API key; proxy no longer hijacks `127.0.0.1`;
- **Editor transforms**: Figma-style solid operation frame vs. dashed placeholder frame, opposite-anchor resize after rotation, container highlight frame, opt-in layout-drag mode, remembered panel/layer folds, collapsible SVG-animation workbench, thumbnail image picker;
- **UI consolidation**: settings 8 tabs → 3 (fake controls removed), navigation 11 → 8, two-column model workspace, non-modal animation workbench;
- **Custom components** (save a block *with its structure*), per-block enter animations (47 effects), board data protection;
- **Crash-level fixes**: article-generation 500 from a leftover `tpl_block` reference, model-key save 500 from a missing import, missing-config text injected into the editor, 10 stale "Settings → Cloud AI Models" hints;
- First full source import to git; CORS locked to local origins; agent file permissions tightened; self-upgrade gains a rollback sentinel; release packages stop shipping dev scripts and the miniPaint demo images (13.0 → 9.7 MB).

### 中文

**AI 排版改成"先量再填"、编辑器变换 Figma 式回正、本地模型接通、界面收编。**

- **AI 排版重写**：不再让 LLM 重写整份 HTML——要么从 3 篇以上同类推文量出**风格画像**（配色/字号节奏/卡片结构/文风）再按画像生成，要么对模板做**精确槽位填充**（HTML 由代码写入，结构与图片零改动，署名行等受保护位不许改）；
- **本地模型接进来**：Ollama / LM Studio / llama.cpp / vLLM，Key 可留空；修掉系统代理劫持 `127.0.0.1`；
- **编辑器变换回正**：实线操作框 vs 虚线占位框、旋转后对侧锚定缩放、容器青光框、布局模式开关（默认关）、面板/图层折叠记忆、SVG 动画工作台可折叠、缩略图选图；
- **界面收编**：设置 8 页签 → 3（删除假控件）、导航 11 → 8、模型列表两栏工作区、动画面板不再全屏；
- **自定义组件**（连结构保存）、单积木入场动画（47 效果）、画板数据保护；
- **崩溃级修复**：文章生成 500（残留 `tpl_block`）、模型 Key 保存 500（漏导入）、配置缺失文本被塞进编辑器、10 处指向已下线页签的引导文案；
- 源码首次完整入库；跨域只放本机来源；Agent 文件权限收紧；自升级加回滚哨兵；发布包剔除开发脚本与 miniPaint 演示图（13.0 → 9.7 MB）。

## [2.1.0] - 2026-09-11

### English

**AI-toolbox reliability + agent config fix.**

- **Local ComfyUI image ops fixed (upscale / watermark removal / inpaint / generate / img2img)**: all four result-polling loops had their body indented *after* `continue`, so the result could never be read — every local job spun for 120 s and then reported "timed out or failed". Results are now read as soon as ComfyUI finishes (measured: upscale 17 s, LaMa inpaint 8 s);
- **Model list compatible with current ComfyUI**: `/object_info` now returns combo inputs as `["COMBO", {"options": [...]}]` (and the dynamic `{"value": [...], "Count": n}` shape); a new `_combo_options()` helper accepts the old and new shapes, so the upscale-model list is no longer empty (it used to report `count: 0`);
- **Agent console "save failed" root cause**: the shipped `plugins/cowagent/config.json` was UTF-8 **with BOM** while the save path read it as plain `utf-8`, so every save returned `Unexpected UTF-8 BOM` — nothing to do with Program Files or permissions. Config readers now use `utf-8-sig` and any BOM is cleaned on save;
- **CowAgent removed from the Cloud-AI dispatcher**: the local assistant is configured in its own console (`http://127.0.0.1:9899/config`); the model registry no longer offers it as a provider (the studio's call to it went to a `/api/chat` endpoint that never existed — always 404);
- **`backend/env_check.py` ships with the package**: read-only environment self-check (per-package dependency audit, stale path pointers, torch/GPU match, path-length & disk warnings) plus `start.bat check|fix|steps=...`;
- Portable launcher consolidated into a single `start.bat` (install-env / install-torch / fix-comfyui-deps retired and merged in; the Chinese install panel is off by default), usage/model docs updated.

### 中文

**AI 工具箱可靠性 + Agent 配置修复。**

- **本地 ComfyUI 图像功能全部修好（变清晰 / 去水印 / 局部重绘 / 生成 / 图生图）**：四条取结果的轮询循环，代码被缩进到了 `continue` 之后（永不执行），所以每个任务都空转 120 秒后报“超时或失败”；现在 ComfyUI 一完成就取结果（实测：放大 17 秒、LaMa 去水印 8 秒）；
- **模型列表兼容新版 ComfyUI**：`/object_info` 现在返回 `["COMBO", {"options": [...]}]`（以及动态的 `{"value": [...], "Count": n}` 形状）；新增 `_combo_options()` 同时兼容新旧格式，放大模型列表不再为空（以前恒为 `count: 0`）；
- **Agent 控制台“保存失败”根因**：随包的 `plugins/cowagent/config.json` 是 UTF-8 **带 BOM** 的文件，而保存时按 utf-8 读 → 报 `Unexpected UTF-8 BOM` → 每次保存都被判失败（跟装在哪个盘、有没有权限无关）。读取已改为 `utf-8-sig`，保存时会顺手清掉 BOM；
- **总调度里移除 CowAgent**：本地助手改在它自己的控制台配置（`http://127.0.0.1:9899/config`）；模型注册表不再提供该提供方（工作室原来请求的 `/api/chat` 端点根本不存在，一直 404）；
- **`backend/env_check.py` 随包提供**：只查不装的环境自检（按包核对依赖、失效路径记录、torch 与显卡算力匹配、路径长度/磁盘空间告警），配合 `start.bat check|fix|steps=...` 使用；
- 便携版启动脚本合并为单个 `start.bat`（install-env / install-torch / fix-comfyui-deps 已退役并入；中文安装面板默认关闭），使用说明与模型指南同步更新。

## [2.0.1] - 2026-09-09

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
