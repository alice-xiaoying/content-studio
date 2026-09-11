# 踩坑清单（改代码前先看一遍）

> 用户定的准则（2026-09-11）：**改代码前先把原有代码理解透、别忘记以前踩过的坑，再去调整；改的过程中边改边搜别人的做法，借鉴或找灵感。**
> 这份清单就是"以前踩过的坑"。改完代码如果踩了新坑，**请把它写回这里**。

---

## 一、工程 / 打包 / 启动

1. **cmd 把 `=` `,` `;` 当参数分隔符**：`start.bat steps=core` 实际是两个 token（`steps` `core`），别用 `for %%A in (%*)` 解析参数。
2. **`%VAR:~n,m%` 用之前必须确认 VAR 已定义**：未定义会把整行搅碎（曾出现 `if "~0,1STEPS:~1"` → syntax error，普通双击直接崩）。
3. **bat 注释只用纯 ASCII**，别带中文或 `|`；中文放 GUI/面板或用 `chcp 65001` 的输出里。
4. **bat 里 `echo ... -> x` 的 `->` 会被 cmd 当重定向**（写 `to` 才对）——写补丁脚本时踩过。
5. **PowerShell 哈希表条目之间不能有逗号**；`-WindowStyle Hidden` 会把 WinForms 窗口一起隐藏（要么不加，要么脚本自己 `ShowWindow(GetConsoleWindow(),0)`）。
6. **编码坑**：PS 5.1 的 `Set-Content -Encoding UTF8` 会写 **BOM**；带 BOM 的 JSON 用 `encoding="utf-8"` 读会抛 `Unexpected UTF-8 BOM (decode using utf-8-sig)`（Agent 控制台"保存失败"就是这么来的）→ 读写统一 `utf-8-sig`，或明确写无 BOM。
7. **venv 被搬动/复制后 `pyvenv.cfg` 的 home 失效** → 启动脚本必须自愈（核心 .venv + 插件自带的 .venv 都要修）。
8. **依赖复用探测**：顺序 = 指针文件 → 插件 .venv → PATH；**命中条件必须是"整套依赖齐全"**，否则会误判成复用（曾误报"缺 27 个包"）。
9. **装 ComfyUI 依赖时用 constraints 钉住 torch/torchvision/torchaudio**，否则会被顺带换成 PyPI 的 CPU 版。
10. **`python -c` 里的 `%s` 会被 cmd 吃掉**（百分号展开）→ 换写法或写临时脚本。
11. **`DATABASE_URL` 用相对路径会"从不同目录启动 = 两个库"**（曾出现"文章 0 篇"）→ 绝对路径锚定 backend 目录。
12. **用户数据文件要原子写 + 备份轮换**（`learned_templates.json` 被清空过）→ `.tmp` + `os.replace` + `.bak/.bak2` + 自愈读取。
13. **前端 hash 改名后必须带 delete-list 清旧文件**；`build_dist.ps1` 必须存成 UTF-8 **BOM**，否则 PS5.1 解析中文直接崩。
14. **7-Zip 打包**（bsdtar 2MB/45s 跑不完）；包体大时优先增量补丁，别让用户整包重解压。

## 二、编辑器 / 前端

1. **编辑态是黑盒 contenteditable**：DOM 上没有 `data-sg-path` → 蓝框定位会退化成顶层（曾出现"蓝框跳动 / 调整尺寸把整篇缩小"）。修法：编辑态隐藏蓝框，退出后按嵌套路径**精确找回**。
2. **单击进入编辑后的点击会重选** → 顶到外层。修法：编辑态内点击不重选（`isBlockEditing` 跳过）。
3. **命中要"精确命中"**（点内容物选内容物、点框选框），**不要自动上溯包装层**（用户明确要求精确命中，曾尝试自动上溯被回退）。
4. **box 是 JSON 字符串**：`SectionNodeView` 里必须 `parseBox` 后再 `mergeBoxStyle`，否则尺寸/边距设置**静默不生效**（曾失效多日）。
5. **删除键语义**：编辑态光标在末尾按 Delete / 开头按 Backspace → 删整个积木；光标在中间只删字符。
6. **导出后没有 hover/JS 语义**：动效要降级为自动播放或静态。
7. **两套边距入口容易混**：「间距」面板写的是**积木内部**的 margin（`applyToBlockEl`），框的边距在尺寸面板的 box —— 改之前先确认改的是哪一层。
8. **工作台覆盖层与全局快捷键的优先级**：编辑器全局 `Delete` 处理器把 `.as-panel` 当成"可删的辅助区"（`KeyboardShortcuts.js` 的焦点判断），所以在动画工作台面板里按 Delete 会去删**正文里选中的积木**；修法=工作台自己把 keydown 注册在 **window 捕获阶段**（先于 document 捕获）并在处理时 `stopPropagation()`（`AnimStudio.vue` / `ScratchStudio.vue` / `SvgBoard.vue` 都已这样做）。新加工作台快捷键时照这个来。
9. **改前先确认是哪个工作台**（2026-09-11 因为改错面板白干一轮）：
   **实测（2026-09-11 22:10 查引用图）只有 `ScratchStudio`（积木画板）是活的编辑面板**；
   - `AnimStudio.vue` + `stores/animStudio.js` —— **已被废弃但代码还在**：编辑器右侧「SVG动画」按钮已改道（`Editor.vue:459 openAnimStudio()` 两个分支都设 `scratchStudioVisible = true`），`animStudioVisible` 永远是 false → 组件不可达。它是唯一有关键帧/时间轴概念的地方。
   - `SvgBoard.vue` —— **也没人引用了**（没有任何 `import SvgBoard` / `<SvgBoard`），但数据类型 `anim.type==='svgboard'` 仍然存在，靠 `animPresets.svgboardToHtml()` 渲染（导出/显示照旧）。
   - 它们下面的五个“面板”名单：
   - `AnimStudio` = 关键帧时间轴（**只有这里有关键帧概念**）
   - `ScratchStudio` = 积木/分块式（图层左栏带删除图标、有触发区、分块拼装）← 用户说"拖拽式、分块、像分块代码"指的是它
   - `SvgBoard` = SVG 画板（动画层 / 内容层 / 转场）
   - `PptStudio` = 自由画布（PPT 板）
   - `components/scratch/*` = 积木拼装区（积木库 + 脚本区）
   用户说"关键帧/时间轴"→ AnimStudio；说"分块/拖积木/触发"→ ScratchStudio；说"SVG 画板/转场"→ SvgBoard。不确定就先问一句，比改错一轮便宜。

## 三、微信导出 / 保真

1. 微信后台**只保留内联样式**：class、`<style>`、伪元素、CSS 变量基本全丢（"编辑器好看、后台全乱"的头号原因）。
2. `flex/grid/position:fixed/transform 动画/@font-face/rem|vw` 不可靠 → 导出要降级（table / inline-block / px）。
3. **外链图片会被防盗链** → 必须本地化/转存（导出前提示）。
4. **动效（SVG/CSS）复制粘贴必丢**：只能走"授权公众号 + 保存同步"（135 官方文档口径）。
5. **图片经验值**：宽 640–1280、高 ≤4000、同步勾"使用原图"。
6. **字号规范**：正文 14–16px、行距 1.5–1.8、页边距 15px ≈ 文字两边各缩进一字。

## 四、本地 AI / 服务

1. **新版 ComfyUI 的 `/object_info` combo 形状变了**：`["COMBO",{"options":[...]}]`、动态 `{"value":[...],"Count":n}` → 用兼容解析（`_combo_options`）。
2. **轮询 `/history/{id}` 时 `except: continue` 之后写逻辑 = 死代码** → 永远超时（4 处生成路径都踩过）。
3. **ComfyUI 客户端超时**：任务提交 10s→120s、轮询 5s→30s（否则"其实出图了、前端一直转圈"）。
4. **中文/非 ASCII 路径**：LaMa 的 `torch.jit.load` 会 errno 42 → 把模型复制到纯 ASCII 的 `%TEMP%\cs_lama_cache` 再加载。
5. **sam2 依赖**：torch≥2.1 + omegaconf/hydra/**iopath**（少 iopath = "装好却不能用"）。
6. **SAM 复用外部环境**：写 `.pth` 链接 site-packages；`site.getsitepackages()[0]` 在 venv 里返回 venv 根（要用 `sysconfig.get_paths()['purelib']`），并做 import 自检 + 失败回滚。
7. **插件路由加载门槛**：`plugins/SAM/installed.flag` 不存在 → `main.py` 根本不注册 `/api/sam`（表现是 404，不是报错）。
8. **Ollama 的 `OLLAMA_MODELS` 指向不存在的盘 → 起不来**，且向量记忆/联网搜索一起挂。

## 五、工作方式（用户定的准则）

- **改前**：读透原实现（包括注释里的历史原因）→ 查本清单 → 想清影响面（谁调用、还有几处同样写法）。
- **改中**：边改边搜（竞品教程 / 同行实现 / 官方文档）借鉴或找灵感。
- **改后**：自测 + 回归（同一 bug 的其它副本也要一起修）+ **把新坑写回本文件**。
