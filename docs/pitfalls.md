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
## 2026-09-13 · 尺寸调整 / 嵌套自适应（Editor + 上下文工具条）

1. **占位符进代码**：文件里留了 `for (let pass = ***; ...)` → rollup 解析失败、构建直接挂。教训：构建后必看尾部输出；全库 grep `***` 复核。
2. **每帧写文档 = 卡 + 边框抖**：拖动中每帧 `setActiveSectionBox` → 每帧触发 PM 重渲染（嵌套还 rebuildSections 重建整棵树）。改成"拖动中只改 DOM 预览 + 松手提交一次"。
3. **PM DOM 观察器会回滚预览**：直接改 DOM 预览时 PM 发现与状态不一致，过一会儿把预览改回去（拖越久越明显）。修：拖拽开始 `view.domObserver.stop()`、结束 `start()`。
4. **200ms 蓝框定时器的退化路径**：嵌套块重渲染换节点后，"按 pos 找回"会退化成整个顶层 → 蓝框闪到最外层再跳回。修：有嵌套路径时本 tick 不处理，绝不退化。
5. **松手那一下按光标下元素改选中**：拖得远时 10px 手柄不在光标下 → 被当成"点选了外层"。修：拖拽结束打 300ms 抑制标记，忽略紧随的 mouseup/click。
6. **面板预填 0 → 数值算飞**：拿不到块矩形时预填 0，拖手柄就从 0 开始算。修：三级兜底（选中 DOM → data-sg-path → pos）取真实矩形。
7. **自定义浮动元素在用户环境可能完全看不见**：自造 fixed 浮动条用户端始终不渲染；同组件放文档流里就正常。结论：常驻控件一律放文档流。
8. **多子层 / 多栏**：外层显式尺寸时同级取"最大溢出"当触发者；多栏按同比例缩（最小 40）。



## 2026-09-18 · torch 安装保险（防“半截损坏”）
- 之前下载了一半中断的 torch：`reuse_probe` 的 import 测试失败会跳过，但若 import 能过而 torchvision 缺失/文件损坏，会静默进入“已装好”分支 → 装完假成功。
- 保险三层：① `:do_reinstall` 先 `pip cache purge`（清掉没下完的坏 wheel）；② 每个安装块 mirror→官方 失败后加第二轮 RETRY2（mirror 再试 + 官方再试）；③ `:ai_torch_done` 装完必须 `import torch,torchvision` 双通过才算成功，否则 ai_torch_fail。

## 2026-10-21 · 图层面板去缩进（v3.1 第 1 批）

1. **去缩进 ≠ 只删一行内联样式**：drop-line 的宽度也是按缩进深度算的（`lineWidth = panelW - 12 - targetDepth*14`），
   只删 `paddingLeft` 会让蓝条突然通栏、和行宽对不上。改法：`lineWidth = panelW - 12`、`dropX = 6 - list.scrollLeft`，
   **`scrollLeft` 补偿项一定要保留**（横向滚动时落点线会偏）。
2. **清落点提示要先取 `window._dropTarget` 再清**：`clearDropHint()` 里会把 `window._dropTarget` 置 null，
   若在 `onDrop` 里先清再取，落点直接丢失 → 拖拽变成空操作。顺序错了这种 bug 还不报错，只是"拖了没反应"。
3. **隐藏子数不要放在行尾**：行尾有绝对定位的 ✕（right:4px）和 hover 才出现的 ＋上/＋下（right:22px），
   徽标放行尾会被按钮盖住/把按钮挤走。放进行内（`.lp-name` 里当 inline-block）最稳，还自然参与 max-content 宽度计算。
4. **统计隐藏子数别在每个父行各算一遍**：`countVisibleDescendants` 若写在 `flatten` 里对每个有子节点的行调用一次，
   整棵树是 O(n²)——链接导入的真实文章有 125–181 层，会明显卡。改成一次后序遍历算完整棵树存 Map，`flatten` 查表。
5. **`isDecor` 过滤逻辑被复制了两份**：原来只在 `flatten` 里内联一份，加统计功能时很容易写出口径不一致的第二份
   （比如徽标数出来的和实际显示的行数不一样）。抽成 `isDecorNode(node, depth)` 两边共用。
6. **ComfyUI 的 `CheckpointLoaderSimple` 输出顺序是 `[MODEL, CLIP, VAE]`**：
   CLIP 是索引 **1** 不是 0。写 API 工作流时把 `clip` 接成 `["1", 0]` 会报
   `return_type_mismatch: clip, received_type(MODEL) mismatch input_type(CLIP)`，且报错信息在 `node_errors` 里，
   不看响应体根本不知道哪错。
7. **去白底转透明别用全局容差键控**：品牌图背景是均匀浅灰，但图里有接近白色的立方体亮面，
   全局"离背景色 <tol 就透明"会把亮面打穿（出现蓝色破洞）。要用**从边框连通的漫水填充**
   （只去能一路连到图像边缘的背景像素），内部亮面才能保住。
8. **puppeteer 探针的第一个 `page.evaluate` 必须先 `page.goto`**：在 `about:blank` 上跑 `fetch('/api/...')` 会抛
   `Failed to parse URL`（相对地址没有 base）。既有探针都是先 goto 再 evaluate，新写的别漏。
9. **正文结构是 `section.sg-block > div.sg-view > p`**：探针里取积木文字不要写 `.ProseMirror > section > p`
   （`p` 外面还包了一层 `.sg-view`），会静默取到空数组，然后误判成"拖拽没生效"。

## 2026-10-21 · 两个影响面很大的环境/工具坑（不是代码 bug，但会让改动白做）

10. **`_sync_dist.py` 的同步目标过期 → 正式包一直没同步**：脚本 TGTS 里写的是 09-18 改名前的
    `output\ContentStudio-v2.0-便携版-用户版-20260908`（目录已不存在），脚本只打印一句 `no dist:` 就跳过，
    **不报错**。结果 `output\ContentStudio-v2.1.1\frontend\dist` 从 09-13 起就没更新过——
    也就是说 09-13 之后所有前端改动都没进过分发包。改完 dist **必须核对三份的 index.html mtime/md5**，
    不能只看脚本退出码是 0。现已把目标改成 `ContentStudio-v2.1.1` 并补同步（复制 18 / 删 14）。
11. **开发仓 `.venv` 的 `pyvenv.cfg` home 指向已删除的便携包 runtime**：
    `home = D:\content-studio-v2\output\ContentStudio-v2.0-便携版-用户版-20260908<CR>untime`
    ——不但目录没了，**路径中间还嵌了一个回车符**（CRLF 被当 LF 解析的典型症状），
    表现是 venv python 一启动就 `No Python at '...'`，连 `python -V` 都跑不了。
    start.bat 的 pyvenv.cfg 自愈只覆盖打包场景，开发仓自己踩了没人管。修法：`home` 指到本机
    `C:\Users\21794\AppData\Local\Python\Python312`（大版本对齐即可，3.12.9 vs venv 的 3.12.11 没问题）。
    **教训：venv 是从别的机器/包复制来的，第一件事是验证 `python -V` 能跑，再谈 import。**

## 2026-10-21 · 图层面板 debug 批（用户报障：拖出嵌套后容器从面板消失）

12. **`isDecor` 过滤把"空容器"当装饰藏掉 → 用户直接卡死**：旧口径 `depth>0 && 无文字 && 无图片 && 无子积木`
    会把"刚被拖空/删空的容器"（两栏的栏、卡片盒）从图层面板藏掉——**编辑器里它还在占位，但面板里没有行，
    用户再也拖不回去、也删不掉它**（用户原话："容器在编辑器上确实是存在的……我没办法再拖拽回去"）。
    触发路径至少有两条：① 把栏里最后一个积木拖出去；② ✕ 删掉栏里最后一个积木。修法：口径收紧为
    **"无文字 + 无图片 + 无子积木 + 且 style 为空"** 才算装饰；有盒样式（flex/padding/背景/边框/尺寸）的
    空盒一律显示。**连带行为变化（是改进不是回归）**：`layout-2row` 里那条嵌套 1px 分隔线以前也被藏着，
    现在会在面板显示为"分割线"（guessName 认 border-top / height:1~2px）——能选中、能拖、能删，不用去画布点它。
13. **折叠状态不能按路径字符串存**：拖拽/增删会让同层路径整体漂移，按 `path.join('.')` 存的 `collapsedIds`
    会把折叠态安到别的行上（实测：折叠右栏 → 往大容器开头拖入一个新块 → 右栏路径 0.1 变 0.2，
    折叠态留在 0.1 = 左栏头上，**左栏被误折叠、右栏反而展开**）。修法：按**节点指纹**存（`collapsedPrints` Set）。
    ⚠️ 指纹必须**递归含子积木内容**：两栏布局的左右栏 style 完全雷同、html 都只有空白，只哈希自身属性
    会让两栏指纹相同（折叠一个 = 折叠一双，第一版就这么挂的）。最终口径：
    `hash(style + html + 子数 + 各子指纹join)`，FNV-1a 32 位转 base36，一次后序遍历算全树（O(子树总大小)）。
14. **嵌套行拖拽语义和 tooltip 承诺不符**：`updateIndicator` 旧逻辑只对**顶层行**区分左半(同级)/右半(嵌套)，
    **嵌套行一律 `asChild=true`**（不分左右都嵌套）。后果：① grip 标题写"左半=同级，右半=嵌套"但嵌套行不兑现；
    ② 两栏没法互换（拖左栏到右栏左半 = 嵌套进右栏）；③ 想把内容移出所在栏，只能去找顶层行当目标，
    不能直接放到"所在栏的行"上。修法：**所有行统一** `asChild = relX > r.width * 0.5`。
    改这条前/后都必须跑 `frontend/_e2e_layers_drag_matrix.mjs`（29 断言全绿才算过）。
15. **拖进已折叠的父积木 = 块被吞**：`moveBlockByPath` 不感知折叠状态，块确实进了折叠行的 children
    （编辑器里在），但面板不展开，用户看到的就是"块丢了"。修法：`onDrop` 里 `asChild && 目标行.collapsed`
    → 自动展开该行（记 `LAYER_AUTO_EXPAND` 日志）。
16. **探针坑：`data-sg-path` 是相对路径**：嵌套 section 的 `data-sg-path` **不含顶层索引**
    （顶层块 i 的子栏是 `"0"`/`"1"`，不是 `"i.0"`/`"i.1"`）。写"编辑器地面真相"探针时全路径 =
    `顶层索引 + '.' + rel`，否则连初始状态都会误报缺节点（本次第一版矩阵探针就这么误判了一批，白排查一轮）。
17. **探针坑：`yFrac=0.5` 是 before/after 的边界**：`(clientY - r.top) < r.height/2` 在亚像素舍入下会翻转
    （如行高 24.8px、鼠标坐标取整到 12 → `12 < 12.4` 成立 → 判成上半）。探针拖拽点一律用 0.25/0.75，别用 0.5。
18. **版式模板去包装层（2026-10-21）**：`layoutComponents.js` 的 4 个版式（两栏/三栏/左窄右宽/上下）原来把文字
    套在 `<section style="display:block">` 内容壳里 = 3 层嵌套；新模板文字直接进行 = 2 层（面板少两行、
    拖拽少一层路径）。**老文章结构不变**（面板按实际结构渲染，向后兼容）。往栏里拖积木照样进它的 children。
19. **撤销栈缺口（2026-10-21，严重）：面板四大操作不入 `pushUndo` → Ctrl+Z 完全无反应**。
    撤销体系是**自定义快照栈**（`pushUndo` 存 `getHTML()` 全页快照，`store.undo()` 用 `setContent` 整页回退），
    Ctrl+Z 按"最近一次操作类型"分流：文本 → Tiptap history，积木 → 自定义栈（`KeyboardShortcuts.js`）。
    `Editor.vue` 把所有 `docChanged` 事务都标记为"文本操作"，所以**没 pushUndo 的积木操作会被路由到 Tiptap**；
    而拖拽 = 删源 + insertContentAt + setNodeMarkup 重建 + 清理空段落**一串事务**，Tiptap 一次只撤末尾那一个，
    表现就是"拖完按 Ctrl+Z 毫无反应"（诊断探针 `_e2e_diag_undo.mjs` D1 实测：顺序不变、opLog 无 UNDO）。
    入栈口径原本只覆盖了 box/anim/插入/编辑提交（`setActiveSectionBox` 用 `noUndo` 惯例），
    **漏了 `moveBlockByPath` / `deleteBlockByPath` / `insertEmptyBlockByPath` / `cutActiveBlock` / `moveAdjacent`**。
    修法：五个函数补 `pushUndo()`（已自行入栈的调用方传 `noUndo`，如 `cutBlockByPath`）。
    **全页快照是唯一能"一步原子回退"的机制**——不管一个操作 dispatch 了几个事务，永远是一步。
20. **上下文工具条 `v-if` → 首次点击画布下移 32px → 选中错位（2026-10-21）**。
    `ContextToolbar.vue` 原来是 `<div v-if="selected">`：没选中积木时**整条不渲染**，一选中就冒出来，
    把顶部格式工具栏从 1 行（38px）撑成 2 行（70px）→ 白板画布整体下移 32px。
    后果链：mousedown 正常选中 → `focusEditor()` 聚焦 → 工具栏长高 → 内容在指针底下移位 →
    **同一次点击的 mouseup/click 坐标落到了相邻积木上** → 选中被覆盖成"上面那块"，
    蓝框/图层面板/Ctrl+X/Delete 全部作用在错误的积木上（诊断 D6/D8/D9/D11 实测：点第 2 个 → 选中第 1 个）。
    ⚠️ 只在**打开文章后的第一次点击**发生（之后工具栏已就位，不再跳）。
    修法两条腿：① 工具条改为**始终渲染 + `visibility` 切换**（占位不参与点击）→ 布局不再跳；
    ② 选中锚定到 mousedown 命中的积木（`Editor.vue` 记 `downSectionEl`，mouseup/click 优先用它）。
    排查同类问题的方法：`getBoundingClientRect` 在 mousedown 前后各快照一次，比 y 坐标是否变了。
21. **拖到自己身上会跳进邻行**：`updateIndicator` 命中源行后会走"最近行"兜底吸附到相邻行 →
    松手后积木反而钻进邻居（猎错探针 H7 实测：右栏拖到自己身上 → 变成左栏的 `0.0.0`）。
    修法：命中源行时**不走兜底**，直接 `clearDropHint()` 并 `dropW=0`（无落点 = 松手无操作）。
22. **同一操作两条路径口径要对齐**：`cutBlockByPath`（Ctrl+X）有 `pushUndo`，`cutActiveBlock`（右键菜单剪切）
    原来没有；`moveAdjacent`（同级上下移）**在整个 src 里没有调用点（死导出）**但同样漏了入栈。
    这类"一半入栈一半不"的不一致，正是用户"撤销时好时坏"观感的来源——改的时候按功能把两条路径一起补齐。
    ⚠️ 遗留：`store.undo()` 的 `setContent` 仍会进 Tiptap history、积木操作的事务也没标 `addToHistory:false`，
    两套栈理论上仍会互相污染（本次未动，属 L2 撤销体系收尾范围）。
23. **探针坑（2026-10-21 补）**：
    ① puppeteer 的 `mouse` **没有 `dblclick`**，用 `page.mouse.click(x, y, { count: 2 })` 合成原生 dblclick；
       两次独立 `click()` 不会被合成成双击（opLog 只会有两条 BLOCK_CLICK）。
    ② SQLite 在 `purge` 删除最大 id 后会**复用 id**，而 opLog 按 `content_studio_oplog_article_<id>` 存 →
       **上一轮的日志会串到下一轮的 key 里**（看起来像"新文章里出现了上一轮的操作记录"）。读日志时看末尾。
    ③ 新版式模板（无内容壳）两栏是 `0/0.0/0.1`，**没有 `0.0.0`/`0.1.0`**，也没有小三角（栏无子积木 → 不可折叠）；
       老文章/旧模板才有 `0.1.0`。写断言前先确认用的是哪种结构，否则会误判成 bug。
    ④ 拖拽行到自己身上（`drag(src, src)`）在旧实现里不是 no-op，别拿它当"空操作"基线。
24. ✅ **双击进编辑态：一闪就关 + 光标落进别的框（2026-10-21 真机确认后已修）**。
    原判断"合成双击时序不同、待真机确认"是**错的**——用户真机实测两条：① 编辑框一闪就关、打的字全丢；
    ② 双击左栏想编辑它，光标/编辑范围却落在右栏（"退回到另外一个框里"）。两个根因：
    ① **焦点被抢**：实测焦点时序 `58ms focusin .sg-edit → 60ms focusout → 61ms focusin .ProseMirror`——
       浏览器双击的"选词"默认行为把焦点拉回编辑器本体 → `.sg-edit` blur → `saveEdit()` 无条件退出编辑态。
    ② **编辑的是整个顶层积木**：左右栏存在 `attrs.children`（`v-html` 渲染，没有自己的 NodeView），
       双击事件冒泡到顶层 NodeView → `enterEdit` 把整个容器塞进 `.sg-edit`，光标再 `collapse(false)` 落到末尾＝右栏。
    修法：a) 进入编辑态开 300ms **抢焦保护窗口**（`editingFocusUntil`），窗口内 blur 不当真并补焦一次；
       b) 光标用 `document.caretRangeFromPoint(双击坐标)` 定位，`el.focus({ preventScroll: true })`；
       c) 90ms 后复查焦点，被抢走就补回来。
    ⚠️ 别把"合成双击"当免死金牌：**探针能稳定复现的行为，真机通常也存在**；该修就修、修完用探针回归。
    ⚠️ 修完仍保留"编辑整个容器 + 光标落双击处"的口径（不改成"只编辑命中的子积木"），
       是为了不动数据模型、`saveEdit` 的解析/提交逻辑完全不变。
    ⚠️ 探针坑：`navigator.clipboard.read()` 在本环境**一律抛** `NotAllowedError: Read permission denied`
       （`readText()` 同样）。所以右键菜单的"粘贴"必须做**多级兜底且每一级各自 try**——
       原来整段共用一个 try/catch，一级抛异常直接跳到收尾 `close()`，
       **内部剪贴板的兜底永远走不到** → 真机表现就是"复制了，粘贴完全没反应"（第 4 批修）。
25. **尺寸面板的深监听会"什么都没干"就压撤销快照（2026-10-21，严重）**。
    `SizePanel.vue`：`reactive box` + `watch(box, → 250ms 防抖 → commit() → setActiveSectionBox()`。
    外部原因（切选中 / 文档变更 / 编辑态打字改了高度）触发 `loadBox()` 时，`loadingBox` 标志只挡住**同步那一瞬**，
    挡不住 250ms 后火掉的防抖提交 → 面板把"刚读进来、一模一样的值"再写一遍 →
    ① 白白 `pushUndo()` 一次（撤销栈多一帧"撤销了但看起来没变化"的快照）；
    ② **`pushUndo()` 会把最近操作标成积木操作** → Ctrl+Z 被路由到自定义栈，
       而本该走的 Tiptap 文字撤销走不到 → 打字撤不掉（猎错探针 H4.4 实测：单击/打字时撤销栈凭空长 2–3 帧）。
    修法（**值层面**，别在时序上打补丁——防抖 + 标志位永远挡不住）：`commit()` 里先跟积木上现存的 box 比，
    `sameBox` → 直接 return；积木上压根没 box 且补丁也是全空的（`corners: [0,0,0,0]` 这类面板初始值）
    → 也 return。**回归断言：`_e2e_hunt_matrix.mjs` 的 H4.9**（切选中/打字后撤销栈深度必须不变）。
26. **L2 撤销残留（实测数据，2026-10-21）：一次拖拽在 Tiptap history 里是 7 条事件**。
    混合序列（拖拽 → 打字 → Ctrl+Z×9）实测：第 1 步撤掉打字 ✅，接着 **第 2～8 步按下去毫无变化**，
    第 9 步才突然"积木 C 消失"。原因：`moveBlockByPath` 的 6～7 个事务（删源 / `insertContentAt` /
    `setNodeMarkup`×3 / `rebuildSections` / `cleanupEmptyParagraphs`）**没标 `addToHistory:false`**，
    全都进了 Tiptap history；`newGroupDelay`（默认 500ms）没把它们并成一组（Tiptap 命令各自 dispatch），
    于是 Ctrl+Z 一次撤一个半步，多数半步单独看不出变化。
    ⚠️ 直接给结构操作打 `addToHistory:false` **不解决问题反而会炸**：文档在 history 之外被改了，
    之后再撤旧的文字 step 会因位置对不上抛 `TransformError`。
    ✅ 正确形态（留给 L2 批次，本批刻意没做）：结构事务不进 history **＋** 结构操作发生时让 Tiptap history 失效
    （store 记 `textSteps`，结构操作清零；`KeyboardShortcuts` 只在 `textSteps > 0` 时才用 Tiptap 撤销，
    撤完 `textSteps--`）——这样永远不会跨越结构边界去撤文字，也不会丢快照的一步原子性。
    现状：常见序列（拖拽→Ctrl+Z、删除→Ctrl+Z、剪切→Ctrl+Z、＋上/＋下→Ctrl+Z）都是一步到位 ✅，
    只有"结构操作 + 文字编辑混着来"才看得到半步。猎错探针 H4.4b 目前是**记录项**，L2 收尾后再改成真断言。
    ✅ **L2 已于第 4 批收尾**：结构事务 `addToHistory:false` ＋ 结构操作清零 `textSteps`
    （`KeyboardShortcuts` 只在 `textSteps > 0` 时走 Tiptap 撤销）。H4.4b 已改回真断言。

27. **撤销栈里出现「和当前文档一模一样」的帧 = Ctrl+Z 按下毫无变化（2026-10-21 第 5 批，已修）**。
    `SizePanel.reset()`（↺ 全部恢复自适应）一次连调 `clearActiveSectionBox()` +
    `setActiveSectionCorner(null)` 两个写接口 → 压 2～3 帧快照，**最后一帧就是"清空后的当前态"**：
    `undo()` 弹出它、`setContent(同内容)` → 界面纹丝不动，用户以为撤销坏了（要按两次才有反应）。
    两层修法（都要）：
    ① `undo()` / `redo()` **一路往下弹，跳过跟当前文档相同的帧**（通用兜底，治所有同类来源，
       包括"某个写接口实际没改到东西"）；
    ② 复合操作按"调用方先 `pushUndo()` 一次、子调用传 `noUndo`"的老约定收口
       （`clearActiveSectionBox(opts)` / `setActiveSectionCorner(br, corners, opts)` /
       `updateBlockByPath(path, patch, opts)` 三个接口都加了 `opts.noUndo`）。
    ⚠️ 新增任何"一次操作里连调多个写接口"的入口时，问一句：**它压了几帧？最后一帧是不是就是当前态？**

28. **`grid-template-columns: 1fr 1fr` 会让两列各撑到 min-content，撑爆窄面板（2026-10-21 第 5 批，已修）**。
    尺寸面板实测：面板 `clientWidth 253`、内容 `scrollWidth 390` → 横向溢出 137px，
    右列（高度 / 右内边距 / 右边距 / 下内边距…）被裁掉一大半，只能横向滚着找；
    探针里"高度输入框"因此根本点不到（`getBoundingClientRect()` 给的 x 已经跑到视口外 → 点空）。
    `1fr` 的最小尺寸是 `auto`（= min-content），**不会收缩**；改成 `minmax(0, 1fr)` 后
    轨道最小为 0，两列乖乖缩进面板（scrollWidth 390 → 253，输入框 147 → 73）。
    ⚠️ 教训：**固定宽侧栏里所有 `1fr` 网格都要写成 `minmax(0, 1fr)`**；
    排查手法 = 对比容器的 `clientWidth` 与 `scrollWidth`。

29. **探针构造嵌套积木要用「直接嵌套 section」**（与组件库 `layout-2col` 同构），
    不要自己发明 `data-sg-children="1"` + `div[data-sg-col]` 这种结构——
    解析不出来时它会变成两个平级积木，断言"折叠后子行隐藏"会误判成 bug（第 5 批踩过）。

30. **尺寸面板手填数值：每敲一个字符就写一次文档 + 压一帧撤销快照（2026-10-21 第 6 批，严重，已修）**。
    `SizePanel.vue` 的 `watch(box, deep)` + **250ms 防抖**只能合并"打字快"的情况；
    逐字符慢打实测（每字隔 620ms）：`w` 依次 `0 → 2 → 20 → 200`，**撤销栈涨 4 帧**。
    后果：填完 200 后按 Ctrl+Z 只回到 20，要按 4 次才撤干净，中间几步看着"毫无变化"
    ——和"撤销坏了"的观感完全一致。顶层/嵌套都一样（嵌套走 `rebuildSections`、顶层走 `setNodeMarkup`，
    但提交逻辑是同一份）。
    修法 = **快照合并**（对应 nestedFit 规则 13「一次用户操作内的所有写入算一步撤销」）：
    `pushUndo(opts)` 支持 `opts.coalesceKey`，同 key + 1s 内的连续写入**只压第一帧**
    （其余副作用照做：标记操作类型、清 redo、结构边界）。`SizePanel.commit()/commitBr()` 传
    `coalesceKey = 'box:' + path`，`setActiveSectionBox/setBoxByPath/updateBlockByPath` 透传。
    ⚠️ **这里有个反直觉的坑**：`resetCoalesce()` 不能每次 `loadBox()` 都调——
    写 box 会 `++boxRevision` → 触发 `watch(boxRevision, reload)` → `loadBox()` → 若无条件 reset，
    **自己刚设的合并键立刻被清掉，合并完全失效**（第 6 批实测踩到，表现是"改了还是 2 帧"）。
    正确做法：`loadBox()` 里比对当前 path 与 `lastLoadedKey`，**只有换了积木才 reset**。

31. **探针坑 · 清空输入框（2026-10-21 第 6 批）**：
    ① `page.mouse.click(x, y, { clickCount: 3 })` 合成的"三击"在**空的** `<input type="number">` 上
       会把值变成 `"0"`（Chrome 的 number spinner 行为，真机不会）→ 写进文档就是
       **`w: 0` = 宽度 0 = 积木肉眼不可见**的假改动，还会多压一帧快照，把后续断言全带偏。
    ② `Ctrl+A` 会被编辑器的全局快捷键截走，也不好用。
    ③ ✅ 用「单击输入框 + 连按 8 次 Backspace」——真机等价，实测稳定。
32. **`undo()` / `redo()` 会 `clearSelection()`**（第 5/6 批都踩过）：
    属性面板是 `v-if="hasSelection"`，撤销后面板直接消失 →
    探针下一步若直接 `document.querySelector('.sp-select')` 会拿到 `undefined`（返回 'no-select'），
    表现为"改了但没生效、撤销栈没变"。**撤销后要重新选中再开属性页**。
    另外量面板几何（如横向溢出）也必须在撤销**之前**做。




33. **nestedFit 整套传导曾长期"静默哑火"（2026-10-22 第 7 批，严重，已修）**。
    两个都是**不报错、不崩溃、就是不干活**的坑，只有拿探针去量 box 值才发现：
    ① **`domToSectionPath()` 返回的是 `{ path, topPos }` 对象，不是路径数组**。
       `clampNested` 直接把它当路径喂给 `store.getBoxByPath()` → `getByPath` 一步都走不动、
       恒返回 `null` → 规则 1/3/10 里"外层/内层有没有显式宽"永远读到 `null` → 三个判断全落空。
       **其它调用方（Editor.vue / KeyboardShortcuts）都是取 `.path`，只有这里没取。**
    ② **顶层积木的 DOM 是 `<section class="sg-block"><div class="sg-view">…</div></section>`**
       （NodeView 外面套了一层 `.sg-view` 装 `v-html`），子积木全在 `.sg-view` 里。
       `directChildSections()` 直接看 `el.children` → 顶层容器一个 section 都找不到
       → `kids=0` → 规则 7（最大溢出）/ 规则 10（多栏等比）拿不到数据。
    → 连带后果：**拖拽缩放结束的传导入口也从来没生效过**（同一个 `clampNested`）。
    修法：新增 `pathOf()`（统一取 `.path`）+ `directChildSections()` 先钻进 `:scope > .sg-view`。
    ⚠️ 教训：**凡是"量 DOM → 改数据"的模块，一定要有能读到真实数值的探针**；
    这套代码光看逻辑、光看日志（无异常）都是"好的"，实测两条规则的产物才暴露出来。

34. **传导必须等 DOM 重渲染完再测量（第 7 批，两个入口都踩了）**。
    嵌套积木是 `v-html` 重刷的 → DOM 更新在微任务里，**同步连着跑两趟量到的还是旧矩形**：
    ① 尺寸面板：`commit()` 里写完立刻 `clampNested()` → 量到改之前的尺寸 → 溢出恒为 0 → 从不触发；
       修法 = 面板侧放进 `requestAnimationFrame`，`clampNested` 内部第二趟也放到下一帧。
    ② 拖拽缩放：`onEnd` 里 `clearPreview()` 刚把预览的内联样式抹掉，新尺寸还没渲染 → 量到自然宽度；
       修法 = `clampNested` 调用包一层 `requestAnimationFrame`。
    ⚠️ 别为了"省一帧"同步跑两趟：第二趟会拿旧值**再写一遍同样的尺寸**，
    看着像尺寸来回抖，还会多压一帧快照。

35. **面板手填不能把传导挂在"值变了"上（第 7 批）**：
    原逻辑是 `if (cur && sameBox(cur, patch)) return`（判等就直接返回，传导也一起被挡掉）。
    但慢慢打字时 250ms 防抖早把最终值写进文档了 → 按 Enter 时 `cur === patch`
    → **传导永远不跑**（快速打字却会跑，表现时灵时不灵）。
    修法：`commit(opts)` 里只挡"写"（`changed = !(cur && sameBox(...))`），
    `if (opts.final) runNestedFit({ noWrite: !changed, coalesceKey: key })` 照跑；
    没写 box 的那次要在传导**之前**补 `pushUndo()`，否则传导改的外层撤不回来。

36. **`sameBox` 里 "corners 全 0" ≠ "没有 corners"（第 7 批，会吃掉撤销）**。
    原来只在**两边都缺失**时才算相等，于是「积木上有 `w` 但没有 corners」+「面板状态
    `corners=[0,0,0,0]`」被判成"值变了" → 拖完手柄/手填完宽度，面板 reload 后会**再提交一次**
    → 白压一帧几乎和当前文档一样的快照 → Ctrl+Z 按下去"毫无变化"（嵌套拖拽实测撤不掉）。
    修法：`normCorners()` 把"缺失 / 全 0"归一成 `null` 再比。
    这是第 30 条那句**"任何自动同步路径都要先做值判等"**的下半场：**判等规则本身也要覆盖
    「默认值 vs 字段缺失」**。

37. **"晚到的写入"会把 Ctrl+Z 路由带偏（第 7 批）**。
    拖拽缩放是「按下时 `pushUndo()` 压快照 → 松手才写文档」，中间隔几百毫秒，
    早已跑出 `pushUndo` 设的 400ms `suppressTextUntil` 窗口 → 松手那次写入引发的 `docChanged`
    被记成文字步（`textSteps++`）→ Ctrl+Z 被路由到 Tiptap → 撤了个寂寞（顶层拖拽能撤、
    嵌套拖拽撤不掉）。修法两条腿：
    ① store 新增 **`markBlockOp()`**（不压快照，只把最近操作标成积木 + 重置 400ms 抑制窗口 +
       清 `textSteps`），拖拽 `onEnd` 先调一次；`clampNested` 每趟真改了尺寸也调一次
       （传导也是晚到的写入）。
    ② `applyBoxAtPath()` 里**写 box 一律 `beginStructural()`** → 事务不进 Tiptap history、
       引发的 `docChanged` 不计文字步。
    ⚠️ 记一笔通则：**凡是"压快照"与"真正写文档"之间隔了一段时间的操作**（拖拽 / 防抖 / 动画帧），
    **写完都要补一次操作类型标记**，否则撤销路由会被后续 DOM flush 带偏。

38. **探针坑 · 📐 尺寸浮动面板会压住右侧缩放手柄（第 7 批，未修，P2 待办）**：
    `ContextToolbar` 的浮动尺寸面板默认停在积木右上角（`x = rect.right - 280`），
    正好盖住 `e / ne / se` 三个手柄 → 探针 `mousedown` 命中的是 `SPAN.sz-grip`（面板自己的拖拽把手）
    而不是手柄，拖出来的是"移动面板 / 改边距"的补丁（`{ml:100}`，不是 `{w:...}`）。
    探针侧绕开：**只拖左边手柄（w）**；真机侧这条是手感问题，归 P2 美化（面板开口位置/自动让位）。

39. **规则 1 与规则 3 是包含关系，不是并列 —— 加豁免后规则 3 全路径不可达（第 8 批）**：
    外层手填了 w → 内层一超界，**规则 1 先把它撑大**（`grewOuter = true`）→ 规则 3 被跳过；
    外层自适应 → 规则 1 不满足 → 轮到规则 3，但 2026-10-22 用户拍板的"自适应外层豁免"正好跳过它。
    ⇒ 两边都不落地 = **内层永远保持用户拖/填的宽度**。这是想要的手感，但原规则②（外层缩小 → 内层缩小）
    在代码里已无生效路径。
    **别去"修活"规则 3**：F2b 实测外层 300 + 内层 900 → 外层涨到 920、内层保持 900，
    谁要是让内层缩回去，用户手上就是"我拖多宽就是多宽"被推翻。
    规则 3 保留作**防御性兜底**（将来规则 1 加"不许超出画布"上限时它立刻重新可达），
    跳过时打 `NESTED_FIT_SKIP_AUTO_OUTER` 留证。

40. **工具栏"分组"不能只靠整条 `flex-wrap` —— 组内必须 nowrap（第 12 批）**：
    现象：底部工具栏做了 4 组 + 分隔线后，用户仍说"一堆按钮挤到一起"。
    根因不是间距，是**换行发生在按钮之间而非组之间**：整条 `.cs-toolbar { flex-wrap: wrap }` 时，
    浏览器按剩余宽度任意断行 → 「视图与工具」整组被拆到第二行、第二行开头看不出是新组。
    修法：`.cs-tb-group { flex-wrap: nowrap }`（组内绝不拆）+ 外层 wrap（只在组边界换行）。
    配套三点：① 所有按钮 **统一 `size`**（当时混了 small 28px / tiny 22px，同一行基线有 4 个不同 y）；
    ② 彩色按钮**只留一个主操作**（当时 4 个彩色：保存蓝/编辑蓝/删除红/导入公众号橙）；
    ③ 一行物理放不下时用 `.cs-tb-break { flex-basis:100%; height:0 }` **主动钉死换行点**，
    别指望浏览器断在组边界。
    ⚠️ 另一个连带坑：`.cs-tb-group:last-of-type` 用来去掉最后一组的分隔线，
    但若末尾那个 `flex:1` 占位块也用 `<div>`，它就成了最后一个 `div` → `:last-of-type` 不命中组 4
    → **最后一组右边多一条竖线**。占位块必须用 `<span>`（或改用 `:last-child` + 显式排除）。

41. **9 个以上的同质按钮用 `flex-wrap` 一定参差 —— 用 CSS Grid（第 12 批）**：
    `LayoutPanel` 的组件分类（版式/标题/卡片/分割线/布局/引用/图文/超链接/页脚）原来是
    `n-button size="tiny"` + `flex-wrap` + `gap:4px`，挤在 280px 里变 3 行且每行宽度不同、右边缘参差。
    改成 `grid-template-columns: repeat(3, minmax(0,1fr))` 后 9 个按钮**等宽 70px**，
    三字标签（分割线/超链接）`scrollWidth 68 ≤ 70` 不溢出。
    ⚠️ `1fr` 的 min-size 是 `auto` = min-content，长标签会把格子撑开 → **必须 `minmax(0, 1fr)`**（同 pitfall 22）。

42. **去 emoji 会打断靠 emoji 定位的探针 —— 这次真踩了（第 12 批）**：
    我在 §18.3 / 本文档前后反复写过"换图标/改文案必须同步改探针"，结果第 12 批自己踩：
    `LayoutPanel` 的组件分类标签从 `📐 布局` 改成纯文字 `布局`，
    而 `_e2e_hunt_matrix.mjs:239` 和 `_e2e_layers_drag_matrix.mjs:354` 都靠
    `includes('📐 布局')` 找按钮 → 找不到 → 「UI 插入两栏」全线失败（5 条假红）。
    **修法不是把 emoji 加回去**，而是让探针不再依赖文案：
    优先用**类选择器 + 精确文本**（`.lp-cat` 且 `textContent.trim() === '布局'`），
    并保留一条 `querySelectorAll('button')` 的退路（防将来改回 n-button）。
    ⚠️ 通则：**凡是"给控件去 emoji / 改文案"的批次，动手前先 `grep -r "includes('<那个 emoji>'" _e2e_*.mjs`**，
    命中的当批一起改，别等回归红了对着一堆 `[]` 猜。

43. **"布尔标志位等浏览器补 click"不安全 —— 用时间窗（第 14 批）**：
    可拖动浮球要区分"拖动"和"点击"。第一版写 `fabJustDragged = true`，
    在 `onFabClick` 里吃掉一次然后置 false ——**前提是松手时鼠标还停在按钮上**。
    但拖到视口外被钳回来时，鼠标松手位置不在按钮上 → 浏览器**根本不补 click**
    → 标志位永远卡 `true` → **之后所有真实点击都被吃掉**（探针 F6 四连红）。
    **正确写法**：`fabDragEndAt = Date.now()`，click 里判 `Date.now() - fabDragEndAt < 250`。
    通则：**凡是"吞掉某个后续事件"的逻辑，都不要依赖"后续事件一定发生"**，用时间窗或无状态判据。

44. **探针的 `evaluateOnNewDocument` 每次导航都跑 —— 持久化断言会被自己的清理函数毁掉（第 14 批）**：
    想"每轮从干净状态开始"，在 `evaluateOnNewDocument` 里 `localStorage.removeItem(...)`，
    结果验"刷新后位置还在"时 reload 又清了一次 → 假红。
    修法：`sessionStorage` 标记只在首轮清（`if (!sessionStorage.getItem('__x')) { ...; sessionStorage.setItem('__x','1') }`）。
    通则：**"持久化"类断言，清理只能发生在第一轮**，否则你验的是清理函数有没有工作。

45. **数据面不只是那个 .db —— 还有 1.7GB 图片和一堆 localStorage（第 15 批评估，2026-10-22）**：
    谈"数据迁移/备份"时最容易只想到 SQLite。实测本项目的数据分三块：
    ① `backend/content_studio.db`（6.3MB，7 表）② `backend/uploads/`（**1.7GB / 5836 文件**）
    ③ **浏览器 localStorage**：自建组件库、模板库、AI 工作流、操作日志、微信 appid/secret、手感参数。
    ⚠️ ③ 不跟升级包走、不跟 db 走，**只跟浏览器走** —— 用户换台电脑，文章和图片能迁，
    自建组件库与 AI 工作流会**无声消失**。做备份时必须显式带上它（导出 JSON 快照）。

46. **`database.py` 的"轻量迁移"是硬编码补列，加第二列就会失控（第 15 批评估）**：
    现在是 `PRAGMA table_info(articles)` 里查有没有 `background`，没有就 `ALTER TABLE ADD COLUMN`。
    加第二个字段就得再抄一遍；没有版本记录、无法回滚、中途失败也无痕迹。
    正解：`schema_version` 表 + `migrations/NNN_*.sql` 按序执行。
    ⚠️ 这类"临时补丁"一旦用了两次就会被当成机制，**越早换成迁移链越便宜**。

47. **树上做"累加到父级，跑两遍兜顺序"一定是错的（第 17 批，真踩）**：
    写文件夹递归文章数时，第一版是"对每个文件夹把直接数累加到父级，循环两遍以兜住任意遍历顺序"。
    两遍 = **重复加了一次**：A 下 1 篇 + 子文件夹 1 篇 → `total_count` 算出 3（应为 2）。
    树的聚合只有一种正确解法：**后序遍历**（递归子节点再返回自身，配 memo 缓存 +
    `visiting` 集合防脏数据成环导致无限递归）。
    ⚠️ 这类错误不会崩、只会"数字不太对"，最难被发现 —— 所以**树的计数一定要有断言级测试**
    （本批测了：A 直接 1/递归 3、B 1/2、C 1/1）。

48. **`create_all()` 只建表不改表 —— 加列必须走迁移链（第 17 批）**：
    `Base.metadata.create_all()` 的行为是"表不存在就建"，**绝不会给已存在的表补列**。
    所以全新库（分发包不带 db）它能一把建好；而开发期老库的字段变更只能靠 migration。
    迁移链的执行器要处理两种合法冲突：
      · 新库 `create_all` 已建过表 → `CREATE TABLE` 撞 `already exists`
      · 老库可能手工补过列 → `ALTER TABLE` 撞 `duplicate column name`
    两种都算"已是目标状态"，捕获跳过；**其它错误必须照常抛**，否则真问题会被吞掉。

49. **探针第三次死在"靠样式找元素"上 —— 一律改成类名 + 精确文本（第 18 批）**：
    第 12 批：分类标签去 emoji → `includes('📐 布局')` 失效（5 条假红）。
    第 18 批：`LayoutPanel` 的组件卡片从 **inline style** 改成 **scoped class** →
    探针里"从名字元素向上找 style 含 cursor 的祖先当卡片"的逻辑失效（又 5 条假红）。
    **规律**：凡是探针靠 样式字符串 / emoji / 文案前缀 定位元素的地方，UI 一重构就断。
    **正确方向**：只依赖 **稳定类名 + 精确文本**：
    `document.querySelectorAll('.lp-comp')` 再比 `.lp-comp-name` 的 trim 文本。
    ⚠️ 动手改 UI 前，先 grep 一遍：`grep -rn "getAttribute('style')\|includes('[emoji]')" _e2e_*.mjs`。

50. **bulk update 会触发 `onupdate` —— "分类"动作却刷新了"最近编辑"（第 18 批）**：
    把文章移进文件夹用 `db.query(Article).filter(...).update({Article.folder_id: x})`，
    SQLAlchemy 的 bulk update **会带上模型的 `onupdate`**，于是 `updated_at` 被刷新。
    而列表按 `updated_at desc` 排 → 用户只是整理分类，文章却跳到最前面。
    修法：**把 `updated_at` 显式赋给自己**，压掉 onupdate：
    `{Article.folder_id: x, Article.updated_at: Article.updated_at}`。
    通则：**凡是"不算编辑"的批量更新（分类/打标/排序），都要显式保住 `updated_at`**。

51. **"改名变回原样 / 名字自己加数字"的真相是输入框**追加**（第 18 批补充，2026-10-22）**：
    用户报"改了名保存后还是原来的名字，而且从 T8 加到 T9"。第一反应会去查保存链路 ——
    **但那条链是好的**（PATCH + 重新拉取，单测刷新都在）。
    真身：新建时输入框**预填**了「新建文件夹」+ 自动全选；用户点一下输入框就把全选取消了，
    光标落到字中间 → 打字变**追加** → 「新建文件夹T8」→ 再改「新建文件夹T8T9」。
    用户看到开头仍是默认名 → 判定"没保存"；数字在涨 → 判定"自己加数字"。**一个 bug 两个症状**。
    **修法是从源头消灭可追加的残留**：新建时输入框**留空** + placeholder，而不是预填再全选。
    ⚠️ 凡是"给用户一个预填文本让他改"的输入框，都要考虑"他点了光标再打字"这条路径。

52. **探针用 `el.value = x` 测输入框 —— 永远测不出"追加"类 bug（第 18 批补充）**：
    F7 原来写 `el.value = '改名验证'` + 派发 input，这是**覆盖**，绕过了整条输入链路，
    所以测了一直绿，用户一上手就炸。
    **测输入行为必须用真实键盘事件**（`page.keyboard.type()`），否则测的是"我能不能设置一个值"，
    不是"用户打字会发生什么"。
    通则：`el.value = x` 只适合"设置已知状态"，不适合验证"用户输入的效果"。

53. **图层行必须用真实鼠标点 —— `element.click()` 触发不了选中（第 19 批）**：
    `.lp-layer` 的选中走 **mousedown + 5px 阈值手势**（第 1 批修"点一下就跑图层"时加的）。
    `row.click()` 会返回 true，但 `activeSectionPath` 仍是空 → 右侧面板一直显示"点击积木块进行样式编辑"，
    看起来像"属性面板坏了"。
    正确写法：`page.mouse.click(r.x + 60, r.y + r.height/2)` —— **x 要往右偏 60**，
    点最左边会落在折叠三角上。

54. **`el.value = x` 对受控组件无效 —— 一个月内栽第三次（第 19 批）**：
    `n-input-number` / `n-input` 是受控组件，直接改 DOM 的 value **不更新 Vue 状态**，
    输入框看起来变了、实际状态没变、写进去的还是旧值。
    本批测"角度 15.3"时又用了一次 `inp.value = '15.3'` → `transform` 纹丝不动还是 `rotate(90deg)`。
    **正确写法**：`el.focus(); el.select()` → `page.keyboard.type('15.3')` → `Enter`。
    ⚠️ 三连犯（第 18 批文件夹改名、第 19 批角度输入、第 19 批首次尝试），
    说明这不是"偶尔忘"，是**习惯性图省事**。往后凡表单，一律真实键盘，不做例外。

55. **探针绝不能拿用户的真实文章当靶子（第 19 批，真造成数据损坏）**：
    查"改名 bug"时写了个复现脚本，直接打开文章 2 改成「T9」验证保存链路 ——
    **那是用户的文章「今日立秋，北科大请你喝第一杯奶茶！」**。另外探针往文章 11 里写过内容。
    幸好第 17 批改 schema 前留了备份（`_backup/2026-10-22-batch17/`），标题和内容都恢复了。
    **铁律**：
    - 探针要**自己建文章**当靶子，跑完删掉（用 `?hard=true` 真删，别软删堆废稿）
    - 任何"改标题/写内容/删文章"的验证，都只能作用在探针自己造的数据上
    - 涉及数据模型的改动前**先备份 db**（这次救了命）

56. **`transform` 的四个连带坑，蓝框只是最显眼的那个（第 19 批补充）**：
    积木加了旋转以后，凡是"读矩形 → 做几何判断"的地方全部要重新看一遍。本轮实测四处：
    ① 蓝框定位用 `getBoundingClientRect()` 当 left/top/w/h → 那是**外接矩形**，框比积木大且永远是正的；
    ② 手柄挂在同一个框上 → 不在积木真实角上；
    ③ **拖拽基线** `base = { w: rect.width, h: rect.height }` → 90° 时拿"高"当"宽"，一拖就跳；
    ④ **拖拽位移**直接用屏幕 `pt.x/pt.y` → 手柄跟着转了，"往右拖"在积木眼里是沿本地 y 轴 → 斜着走/不动。
    ③④ 比 ①② 严重得多，却都被 ① 这个显眼毛病挡在后面。
    **记法**：`offsetWidth/offsetHeight` = 变换**前**的布局盒；`getBoundingClientRect()` = 变换**后**的外接矩形。
    凡是"我要知道它多宽/多高"的地方用前者；凡是"我要知道它画在哪"的地方用后者。
    位移投影公式：`v_local = S · R(-θ) · v_screen`（S 是 ±1 对角阵，自逆）。
    蓝框跟随的正解不是"再算一次角度"，而是：**取外接矩形中心（origin:center 时中心不动）→
    用未变换尺寸居中摆好 → 套同一份 transform**。见 `frontend/src/utils/overlayPlace.js`。

57. **"点不到"类问题先问 `document.elementFromPoint()` 命中了谁（第 19 批）**：
    旋转后拖手柄"完全没反应"，两次都不是产品 bug：
    （a）积木转 90° 后 644px 高，上边缘被顶到视口外（手柄 y = **-27**）→ `elementFromPoint` 返回 `null`；
    （b）手柄被浮动 📐 面板的 `n-input-wrapper` 压住（pitfall 38 的旋转版）→ 命中的是输入框。
    两个现象和"手柄逻辑坏了"一模一样，光看"拖了没变化"永远分不清。
    **正确姿势**：拖之前先断言 `元素存在 + 尺寸非 0 + 在视口内 + elementFromPoint 命中的就是它自己`，
    四条任一不满足就直接报出"为什么点不到"，别让断言退化成"没反应"。

58. **机械替换把函数自己的定义体也替换了 → 无限递归（第 19 批补充）**：
    要把 6 处"藏蓝框"改成统一的 `hideOverlays()`，用了 `s.replace("overlay.style.display = 'none'", "hideOverlays()")`。
    结果**定义体里那一行**也被替换：
    ```js
    const hideOverlays = () => { hideOverlays(); overlayAabb.style.display = 'none' }
    ```
    → 无限递归。**构建完全通过**（语法合法），一选中积木就栈溢出，页面直接白。
    这类坑极难在构建期发现，只能靠：
    - 替换**之后立刻** `grep -A3 "const hide\|function hide"` 自查一遍；
    - 或者先替换、再把定义体**重建**一次（写回正确实现）。
    ⚠️ 通则：**批量替换 N 处之前，先数一遍"目标字符串出现几次"**（这次是 8 次，但有 1 次是定义）。
    如果不该是 8，就是撞了不该撞的地方。

59. **两套叠加层必须共用一个"收"函数（第 19 批补充）**：
    蓝框之外新增了虚线占位框，它由 `placeAabb()` 自己决定显隐。
    但"什么时候藏蓝框"散落在 6 个提前 return 里（弹窗打开 / 元素不存在 / 编辑态…），
    任何一处漏掉，虚线框就会**留在原地变成幽灵框**。
    修法是**新增 `hideOverlays()` 把它俩绑定**，而不是逐个补第二行。
    ⚠️ 通则：**凡是"成对出现的 DOM"，显隐都必须走同一个入口**，不要指望每个分支都记得两行。

60. **`getClientRects()` 给的是"轴对齐"框 —— 旋转后逆变换回局部会偏大（第 20 批）**：
    要为"内容墨迹"算一个局部框（框要贴字），思路是把屏幕矩形逆变换回积木坐标系。
    但 `Range.getClientRects()` / `Element.getBoundingClientRect()` 返回的**永远是轴对齐矩形**：
    元素一转 30°，每行文字的 client rect 就已经是"旋转后那行文字的外接框"，比字本身宽得多。
    把它的四个角逆变换回去取并集 → 局部框被系统性放大（实测 78 → 92，真字 74）。
    **正解：局部墨迹与旋转无关 → 没旋转时量一次存 `WeakMap` 缓存，旋转后直接用缓存。**
    缓存 key 用 `offsetWidth×offsetHeight + textContent.length + 媒体元素个数`（内容/尺寸变了才作废）。
    冷启动（打开文章时这块已经是转的）没有缓存 → 退化成逆变换近似值，但**仍比块框紧**。
    ⚠️ 通则：**任何"把屏幕坐标反推布局坐标"的算法，都要先问"这个屏幕值本身被变换污染了吗"**。

61. **给探针量"旋转后的东西"时，量到的墨迹也会被撑大（第 20 批）**：
    与 60 同源。探针里 `measure()` 用 `Range` 量墨迹，元素转 30° 后量到 74×56（真墨迹 72×23）。
    所以**断言里不能拿"旋转后的墨迹"当基准**，要么在未旋转时先量好、要么把容差放宽并写明原因。
    （本批 N4.2 就把容差放到 10px 并注明"用缓存，不因旋转变大"，否则会误判成 bug。）

62. **Tiptap attr 级 `parseHTML` 会覆盖节点级 `getAttrs` —— renderHTML 烘焙进 style 的片段会沉淀进数据（第 21 批）**：
    `Section.renderHTML` 把 `mergeBoxStyle(attrs.style, box)`（base + box 片段）写进 `style` 属性；
    解析时 `addAttributes` 里每个 attr 的 `parseHTML` 返回值会**合并进并覆盖** parse 规则 `getAttrs` 的返回值
    （`html`/`children` 两个属性早就靠 `parseHTML: () => undefined` + 注释自证了这个语义）。
    而 `getAttrs` 走 `parseSectionElement → unbakeBoxStyle` 是会把 box 片段剥掉的——
     attr 级直接读 `getAttribute('style')` 就把剥干净的值覆盖回了原始合并样式。
    → 每次 `setContent` round-trip（undo/redo/加载文章）都把 box 片段往 `attrs.style` 沉淀一层。
    **为什么 flow 下看不见、free 下致命**：重复声明后者生效，视觉无差；free 切回流式后
    `mergeBoxStyle(被污染base, null)` 把沉淀的 `position:absolute;left/top/z-index` 原样再发出去 → 积木阴魂不散。
    **修法**：`style` 的 `parseHTML: () => undefined`，让 `getAttrs` 成为唯一权威（老数据能自愈：box 还在就能再 strip）。
    ⚠️ 通则：**凡 renderHTML 会"合成"属性值的，parse 侧就必须有人"拆"它，且拆的人必须是最终生效的那一个**——
    写 attr 级 parseHTML 之前先问：它覆盖谁？被覆盖的那个做没做清理？

63. **"DOM 没被 patch"的误判教训：先看算出来的值，再怀疑渲染链（第 21 批）**：
    F5.2 失败时全套插桩显示"组件重渲染了、doc/data-box 都是新值、唯独 DOM style 没跟上"，
    据此在 store 侧加了 `syncTopStyleToDom` 权威重写兜底。**兜底被自己的证据否证**：
    它"忠实重放了同一份被污染的字符串"（free 声明在 base 里、flow 声明追加在后）——
    说明 NodeView 算的本就是这份值，没有漏 patch，病在数据层。
    ⚠️ 通则：**给"渲染结果不对"加兜底之前，先打印"组件算出来的那个值"**。
    兜底只是重放同一个错值，还会引来"两套权威"的漂移；查根因要顺着"值从哪来"查，别顺着"谁没更新"查。

64. **catch 一律写"后端未运行"会冤枉活着的后端（文章保存 bug 修复）**：
    `Editor.vue`/`TemplateLibrary.vue` 的保存/新建 catch 把**任何** axios 失败都写成
    "保存失败：后端未运行"。但失败可能来自代理没转发 /api、CORS、4xx/5xx、超时、代码抛错——
    后端明明在跑却被冤枉，用户看到的就是"明明后端开着却说没开"。
    **根因常常是 dev 代理指错端口**：`vite.config.js` 的 `/api` 代理默认 `localhost:8000`，
    而实际后端跑在 8010（老 8000 端口已弃用）→ 走 5173 开发服务器时所有 /api 打到死的 8000。
    **两个修法都要做**：① 代理默认改指实际后端端口（本项目 8010，用 `API_PROXY_TARGET` 环境变量可覆盖）；
    ② 新增 `src/utils/apiError.js` 的 `describeApiError()` 按真实情况分类报错
    （网络错误 / 有请求无响应 / HTTP 状态码+detail / 其它），替换所有写死的"后端未运行"。
    ⚠️ 通则：**凡 catch 兜底文案是"绝对结论"（没连上/没运行/没权限），先问"我怎么证明它"**——
    证明不了的就改成"据已知信息描述现象"，把真相留给真实错误信息。

65. **P1 数据分家的四个实证坑（2026-10-23，`backend/` → `data/` 迁移）**：
    ① **僵尸 dev server 会死抱旧 db**：迁移前只知道"我杀过 8010"，没按端口全网查——
    12:17 起的 `uvicorn --reload`（端口 8000）还活着且**重载器早已失灵**（跑着 8 小时前的旧代码，
    `/api/version` 404），锁着 `backend/content_studio.db`。危险的不只是锁文件：**用户若通过那个
    僵尸页面保存文章，数据会写进旧库、与 `data/` 分叉**。通则：动数据前必跑
    `Get-NetTCPConnection -LocalPort <端口> -State Listen` 查监听者，别信记忆。
    ② **路径常量从 str 改 Path 前先 grep 用法**：`routes/templates.py` 的 `_DATA` 改成 Path 后，
    文件里 `_DATA + ".bak"` / `_DATA + ".tmp"` 全挂（`TypeError: WindowsPath + str`）→ 500。
    该类文件保持 `str(DATA_DIR / ...)`。
    ③ **safe-delete 守卫行为不稳定，判断结果只信 Test-Path**：同一天既出现"先删后抛
    trash-failed"（目录，实际已删），也出现"trash 失败即中止、文件完好"（单文件 db）。
    且 `Move-Item` 合并到备份目录可绕开拦截达成"清净"（零销毁）。
    ④ **打包链五处路径联动，漏一处就分叉**：数据位搬家要同步改
    `make-package.bat`（db 拷贝目标）+ `gen-user-config.py`（settings/db/uploads 三路径）
    + `pack-settings.py`（SETTINGS_FILE）+ `build_dist.ps1`（空目录占位改 data/、净化清单加 data/）。
    附 P0 坑：`re.sub` 模板里 `\1` 紧跟版本号 `2.1.1` 被解析成组引用 `\12` 报错——
    **带头尾捕获组的字符串替换用分组切片重建，别用模板字符串**。

66. **start.bat 启动链九个实证坑（2026-10-23 深夜，用户报"启动超时、面板不打开、ComfyUI [FAILED]"）**：
    ① **bat 文件 CRLF 铁律**：Edit 工具改 `.bat` 会把 CRLF 静默写成 LF → cmd 不认 LF 行尾、
       把整个文件当一块分词执行 → 满屏 `'X' 不是内部或外部命令`（全是行的中间碎片）。
       通则：**改 bat 后用 Python 校验行尾**（`data.count(b'\r\n') == data.count(b'\n')`），
       写 bat 一律 Python `'\r\n'.join(...).encode('utf-8')`。
    ② **bat 括号块内三禁**：禁 `goto`（跳出块破坏括号配对，后续 `&& ||` 行报
       "此时不应有 ||。"）、禁 echo 半角括号（同样破坏配对）、**禁一切注释**——
       `::` 和 `rem` 在块内都可能被碎片化执行（本次实证，机理未明）。
       块结构用 if/else，注释一律放顶层。
    ③ **顶层 `::` 注释也会碎**：含 `——`/⚠️/`[ ]`/斜杠等混合内容时，行中间片段被当命令
       （如 'packages，'）。最稳纪律：**bat 注释内容极简**（纯中文或纯 ASCII），
       详细信息全部写 docs/pitfalls（本条即示范）。
    ④ **start.bat 的 PYTHONPATH 污染 ComfyUI（本次用户故障根因）**：
       `set PYTHONPATH=%VENV%\Lib\site-packages`（venv 3.12 包）被 ComfyUI 的 Python 3.13
       继承 → `import PIL` 加载 3.12 编译的 Pillow → `_imaging` ABI 不兼容 →
       **进程瞬间死亡、连日志都没有**（`ComfyUI\user\comfyui_8188.log` 空白）→
       start.bat 里 ComfyUI 永远 [FAILED]。修：起 ComfyUI 前 `set PYTHONPATH=`。
    ⑤ **ComfyUI 冷启动 60-75s**（ComfyUI-Manager 启动抓 5 个 raw.githubusercontent JSON，
       国内全超时白等 ~50s）→ 原 start.bat 只等 60s（临界误判 [FAILED]）且
       **等满 ComfyUI 才开浏览器** → 用户体感"启动超时、面板不出现"。
       修：backend 一就绪立即 `start http://localhost:8000`，ComfyUI 后台等 150s。
    ⑥ **Windows curl 会走代理**：用户开着代理软件时 bat 的 `curl health` 走代理失败
       （exit 28）→ 幂等守卫/等待循环全失效。修：**所有 curl 加 `--noproxy "*"`**。
    ⑦ **双实例防护（幂等守卫必须前置）**：两个启动脚本同秒并发 → Windows 上双方都设了
       SO_REUSEADDR → **双绑 8000 "成功"**，连接被内核随机分派，时好时坏。
       修：start.bat 最前面（清理段之前！清理会杀 8000）查 health，健康即
       开面板 + `exit /b 0`。**注意：幂等检查放在清理段之后 = 永远不触发。**
    ⑧ **timeout.exe 无 stdin 时报错空转**（测试环境坑）：Popen 不给 stdin 时
       `timeout.exe` 报 "ERROR: Input redirection is not supported" 并立即退出 →
       等待循环毫秒空转。测试 bat 必须 `stdin=subprocess.DEVNULL` + `creationflags=0x10`
       (CREATE_NEW_CONSOLE，否则 chcp 65001 会杀死 cmd)。用户真控制台无此问题。
       顺带：`timeout /t` 在类 MSYS 环境会被 coreutils 劫持 → bat 里写全路径
       `%SystemRoot%\System32\timeout.exe`。
    ⑨ **bash 工具进程树生命周期**：同步 bash 命令结束会杀整棵进程树（连 `start /B` 的子进程），
       `run_in_background` 的任务完成时也可能回收。测"服务跨命令存活/幂等"
       必须在**单命令内闭环**（起服务→等就绪→再触发→验证）。
    附：sed -i 改 bat 有 `\t` 转义风险（本次未坐实，od 显示字面字符，但教训保留：
    改 bat/config 用 Python 不用 sed）。

67. **浮动面板边界 + P2 升级链实证坑（2026-10-23，用户报"浮动面板拖拽超出边界"→ 修完接着做 P2）**：
   ① **浮动面板钳制禁用魔法数字**：ContextToolbar 的 `.size-float`（📐 尺寸/边距面板）
      硬编码 `innerWidth-120 / innerHeight-40`，但面板实际 300×**326**（实测，非估的 300）→
      往右探出 180px、往下探出 286px。修法三件套：拖拽 onMove 用
      `panelEl.offsetWidth/offsetHeight` **现量尺寸**钳制（`Math.max(0, innerWidth - w - margin)`）；
      初始定位先算理想位（贴积木）再整体钳；`window.resize` 时重钳。
      教训：**"按现量值钳"不是洁癖，是唯一不会过期的方式**。
   ② **浮球聊天面板展开方向要"放得下才用"**：老代码只按"浮球在哪半屏"选上下/左右，
      浮球刚过中线时 560px 高面板向上开 → 探出顶界 94px（标题栏被切，关不掉也拖不动）。
      修法：先试默认方向，`py + H > vh - mg` 放不下就翻面，两面都放不下贴边钳；
      横向同理（超宽面板先朝屏幕中心开再整体钳回）。
   ③ **探针/自动化点任何东西前先量布局**：编辑器底部状态栏 `.cs-statusbar` 占
      858–888（视口 900），积木 top=830 时点击点 y=857.5 落在状态栏上 → 选不中积木、
      后续断言全假阴性。纪律：`elementFromPoint(落点)` 确认无遮挡再点；
      滚动区底 = 852，点击 y ≤ 845 才安全。
   ④ **选中积木会触发 scroll-into-view**（store.selectSection 路径）：探针想构造
      "贴近视口底部的积木"必须**先选中、再滚**（选中不丢），顺序反了积木被滚回 581。
   ⑤ **`subprocess` 的 `text=True` 在中文 Windows 会炸 reader 线程**：`netstat -ano`
      输出带 cp936 中文表头（「活动连接」），按 UTF-8 解码的 reader 线程抛
      UnicodeDecodeError → **`.stdout` 静默变 None** → 解析处直接崩 → 升级链在
      中文机器上必死（打包用户环境必然踩）。修：不传 text，`out = r.stdout or b""`，
      需要文本时 `out.decode("utf-8", "replace")`（地址/PID 列都是 ASCII，替换字符无害）。
      taskkill 同理（输出虽不用，reader 线程照崩）。
   ⑥ **harness 进程树收割（测试环境铁律，两次实证）**：**任何**进程退出时 harness
      杀光它的子孙，`DETACHED_PROCESS|CREATE_NEW_PROCESS_GROUP` 也保不住 detached 孙进程。
      推论：测 spawn detached 后代的机制（如 updater），必须把后代**整个生命周期放进
      单条命令**（前台跑 CLI），或改进程内调用。产品（start.bat 拉起）无此收割器，
      **不是产品缺陷，别为它改产品代码**。
   ⑦ **e2e 等待时序：先 down 再 up**：旧后端还没自退时轮询会轮到它 → 版本没变却
      看到 200 的假阳性。apply 后先等端口**不通**，再等 up。
   ⑧ **urllib/requests 走系统代理会 502 遮真态**：本地端口 down 时代理返回
      502 Bad Gateway，把真实错误盖住。测试脚本禁代理：`urllib.request.build_opener(urllib.request.ProxyHandler({}))`。
   ⑨ **runtime 快照两坑（`python -c "uvicorn.run(...)"` 开发启动）**：argv 只有
      `['-c']`（代码串不在 sys.argv）→ 原样重放拉起**裸 REPL**；端口 argv 解析不到 →
      记成兜底 8000（实际 8010）。修：main.py 加 middleware 用 ASGI `scope['server']`
      （每个请求自带的权威监听地址）**事后校正**快照；重启时启动参数**规范重建**
      （`-m uvicorn main:app --host --port`，`--reload` 丢弃、其余参数原样追加）。
      附：`-m uvicorn` 与 `-c uvicorn.run` 的 argv 形态不同，扫监听端口兜底也要写。

68. **域 B（ComfyUI）升级链实证坑（2026-10-24 凌晨，P3-1/2/3）**：
   ① **包内 arcname 前缀 vs 解压基线**：comfy 包的 arcname 带 `ComfyUI/` 前缀
      （target=./ComfyUI，相对安装根），updater 却只知道 COMFYUI_DIR → 直接 join
      写出 `ComfyUI/ComfyUI/main.py` 嵌套垃圾。修：剥 `ComfyUI/` 前缀 + 以 COMFYUI_DIR
      为基线（对 legacy/plugins/COMFYUI_PATH 指针三种形态都成立）。通则：
      **"包内路径形态"与"解压基线"必须在同一个函数里对齐，跨模块各写一半必错**。
   ② **禁入前缀匹配要分文件/目录**：`startswith("ComfyUI/extra_model_paths.yaml")`
      会把 `.yaml.example` 一起误杀。修：`/` 结尾按前缀、不结尾按全等。
   ③ **通用禁入特征跨域会误伤**：app 侧的 `_test_` 子串特征扫 ComfyUI 包，误杀
      `*_test_nodes.py`（内核自带）、`restart_test_server.sh`（Impact-Pack）、
      RMBG 的 sam3 训练配置 yaml。修：**每个包有自己的特征集**（plugins 用窄集），
      构建期排除（tests/、^_test_.*\.py$）与扫描期特征分开设计。
   ④ **COMFYUI_PATH 只在 import 时路径存在才生效**：测试脚本先设环境变量、后建假树 →
      config 解析时路径不存在 → 静默回退真树 → 测试差点写坏真 ComfyUI（本次靠
      "API 子进程 import 时假树已存在"侥幸只脏了假树）。铁令：
      **测试隔离的环境变量 + 靶子目录，必须都在 import 之前就位**。
   ⑤ **非默认端口不走窗口标题杀**：kill_comfy 的 `taskkill /FI "WINDOWTITLE eq ComfyUI*"`
      会误杀用户真 ComfyUI；加 `KILL_BY_TITLE = (port == 8188)`，测试端口 8189 自动豁免。
   ⑥ **comfy-core 包差点 6.1GB**：内嵌 `ComfyUI/python/` 忘了进排除列表（计划里 comfy-python
      单独处理，代码里没落实）。修：core 排除 python/ + 安检禁 `ComfyUI/python/` 前缀。
      通则：**"计划里单独处理的东西"必须同时写进另一边的排除/禁入列表**。
   ⑦ **GitHub Releases 单附件 2GB 上限**：内嵌 Python 6.1GB → comfy-python 包不可行，
      改走 requirements 重跑（后台线程 + 状态轮询，防 HTTP 挂死）。
   ⑧ **窗口标题杀是双刃剑（本次唯一真实环境事故）**：kill_comfy 第一版无条件执行
      `taskkill /FI "WINDOWTITLE eq ComfyUI*"` → P3 测试跑 apply 时把**用户正在跑的
      真 ComfyUI**（窗口标题正是 "ComfyUI"）杀了（已按 start.bat 同款命令重启恢复）。
      修：标题杀降级为「端口 listener 杀不干净时的兜底」，且仅默认端口 8188 生效。
      回归：e2e 养了一只标题 "ComfyUI-decoy"、监听 8190 的诱饵进程，apply 全流程后
      必须存活（T9）。通则：**杀进程优先用"端口/PID 精确匹配"，通配符标题/类名匹配
      只能当兜底**——用户机器上跑着什么你永远不知道。

## 2026-10-24 · S3 包级升级 update.ps1 实证坑（第 22 批，隔离测试 20/0 收口）

69. **PS5.1 写包级升级脚本的连环坑（update.ps1 + panel.ps1 接线）**：
   ① **变量名绝不能叫 `$home`**：`$HOME` 是 PS 只读自动变量，`$home = ...` 在
      `$ErrorActionPreference="Stop"` 下当场抛异常，症状却是"清单解析失败"的假象。
   ② **param 与同名局部变量大小写不敏感撞车**：`param([string]$Manifest)` 之后
      `$manifest = (JSON对象)` 会被既有 `[string]` 类型约束**静默 ToString() 成
      "@{...}"**（不报错！），后续 `$manifest.version` 全空。修：局部对象改名
      `$manObj`。通则：**给 param 同名变量赋非字符串值 = 隐形数据损坏**。
   ③ **PS5.1 的 `-Encoding UTF8` 读文件不剥 BOM**：EF BB BF 留在串首
      （VERSION.txt 比对永远不相等）。修：`[IO.File]::ReadAllBytes` + 手动
      `Trim([char]0xFEFF)`。写侧同理——给下游程序读的版本文件用 ASCII。
   ④ **zip 顶层条目没有前导分隔符**：黑名单正则 `[\\/]data[\\/]` 匹配不到
      `data/x.txt`（实际是 `^data/`），顶层 `data/`、`uploads/`、`.venv/` 全部漏网，
      升级会覆盖用户数据目录。修：**弃用正则，按 `/` 切段后与保护目录名全等比较**
      （段匹配天然免疫前导分隔符/锚定问题）。P1 分家后 `data/` 恰在包根，此项必修。
   ⑤ **占位发布源（example.com）要诚实报 NO_MANIFEST**：`-Check` 若走"UP_TO_DATE"
      口径，用户会误以为"已最新"，实际是发布源没配。面板据此弹"未配置发布清单"。
   ⑥ **`-Check` 只读路径绝不能 relocate 到临时目录再 exit**：relocate 后父进程
      exit 0、stdout 丢光，调用方面板拿到空结果。relocate 只在真升级（要替换自身）
      时启用。
   ⑦ **面板"关面板=杀全部服务"要在升级场景豁免**：`$script:SkipStopOnClose` 标志
      ——升级按钮 Start-Process update.ps1 后立刻 `$form.Close()`，FormClosed 里的
      Stop-AppServices 会连刚拉起的升级进程（命令行带包路径的 powershell/cmd）一起
      扫掉。另外 FormClosed 事件里别再调 Add-Log（控件可能已销毁）。
   ⑧ **探针清"镜像键"必须两面清**（folders 探针 8 败的根因）：P4/S2 把
      `csFolderOpen` 等 localStorage 键镜像进了 `data/user_settings.json`，页面启动
      时 hydrate 会把持久层的折叠状态**回填**进 localStorage。探针只
      `localStorage.removeItem` 无效，必须同时 `DELETE /api/user_settings/{key}`。
      通则：**localStorage 降级为缓存后，一切"清偏好"的测试都要清缓存+清持久层**。

## 2026-10-24 · launcher.bat 用户实测反馈（第 22 批追加）

70. **bat 文件含中文必须存 ANSI/GBK，不能 UTF-8**：cmd 默认按系统 GBK 代码页逐字节
    解析批处理；UTF-8 中文（3 字节）会被错切成多条"命令"，产生 `'（默认）启动' is not
    recognized`、`'tend'`、`'r.bat'` 之类的碎片报错（rem 注释行一样会被搅）。
    `chcp 65001` 放第 2 行也救不了——cmd 读含中文行时仍可能按旧代码页读坏。
    通则：**给 cmd 写的 .bat 一律 GBK+CRLF 落盘**（用 Python `content.encode('gbk')`
    写，别用默认 UTF-8 的编辑器/Write 工具）；给用户机跑的 PS1 则相反，UTF-8+BOM。
    本次还连带修了两个真问题：① CRAFT_DIR 路径写错（实际在 `压缩包以及模板\` 不是
    `压测用的模板\`）——写路径前先 ls 验证；② `start "..." /B /MIN /D "目录" "程序"`
    用原生 /D 形式代替再嵌一层 shell 的写法，避免中文路径+引号嵌套问题
    （启动内容匠.bat 实测过的形态）。ComfyUI 按 start.bat 同款命令补成
    `launcher.bat comfy` 子命令（默认三件套不带它，避免每次等模型加载）。

## 2026-10-24 · ComfyUI 生图 400 根因（第 22 批追加）

71. **外置盘未接 → checkpoint 列表为空 → 生图 400**：模型权重按 P0 设计"挂载不复制"
   （`extra_model_paths.yaml` 指 E:/F: 盘），D 盘内置的只是 ComfyUI 程序本体。硬盘一拔
   `/object_info` 的 ckpt_name 变 `[]`，工作流带着默认模型名提交就被 ComfyUI 拒 400。
   坑有两层：① 后端 `raise_for_status()` 把 400 的 node_errors 详情吞了，用户只看到
   500 堆栈——修：提交前 `_resolve_checkpoint` 预检（空列表/不在列表 → 人话提示 +
   自动改用可用第一个），400 时用 `_explain_prompt_reject` 解析 node_errors 回译；
   ② ComfyUI 对 extra_model_paths 是**启动时扫描**，盘中途接回要重启 ComfyUI 才刷新
   列表（launcher.bat comfy 前先 stop 清残留）。通则：**依赖外置介质的资源，
   报错必须把"介质可能在外面"这个原因说出口**，否则用户只会以为程序坏了。

## 2026-10-24 · P6-1 工作流引擎实证坑（第 23 批，真机 9/9 条流出图 + 隔离 35/0）

72. **给 ComfyUI 写 API 工作流 JSON 的四连坑**：
    ① **自定义节点的 optional widget 缺失=节点内 KeyError**，不是走默认值。
    BiRefNetRMBG 不传 `mask_blur/background/...` 时报 `Error in image processing:
    'mask_blur'` → 官方 core 节点会补默认，**自定义节点很多直接 `params["x"]` 取值**。
    手写 API JSON 时把该节点 required+optional 的 widget 全显式写进 inputs。
    ② **bnb-nf4 量化 safetensors 内置版吃不下**：flux1-dev-bnb-nf4 走 UNETLoader
    报 `DefaultCPUAllocator: not enough memory: 79164837199872 bytes`（装 bitsandbytes
    +重启都没用，0.39.2 内核没有 nf4 反量化路径）。本机 8GB 的正解是
    **Flux.2 Klein Q4 GGUF（UnetLoaderGGUF，ComfyUI-GGUF 已内置）**——换流而不是硬救。
    ③ **/object_info/{逗号列表} 只要有一个名字不存在就整体返回 {}**（不是跳过缺的）。
    别拿它判断"某节点在不在"，用全量 /object_info 或单节点查询。
    ④ 节气节点包字体下拉的中文名来自 **fonts.json**（label map），只拷 .ttf 不拷
    json → 选项变成 `MaShanZheng-Regular · MaShanZheng-Regular.ttf`，工作流里烘焙的
    `马善政毛笔楷书 · ...` 值立刻校验失败。装节点包要连**素材元数据文件**一起装。
    另：ComfyUI 执行报错时 history 里 outputs 为空但 status.status_str=error——
    轮询器必须读 execution_error 消息，否则任务永远卡 running（引擎已修）。

## 2026-10-24 · P6-4 可组合壳（模块缝接）实证坑（第 24 批，真机串联 6s 双图入库 + 隔离 44/0）
    ① **协程当普通对象返回**：`_inject_flow_params` 里 `return we.inject_params(...)`
    忘 await——错误不在提交处炸，而在下游 `api.pop` 报 `'coroutine' object has no
    attribute`。包一层 helper 调 async 函数时，helper 自己也要 async + await，
    探针里直接调 helper 的断言段（run_until_complete 包外层）恰好两条都抓到。
    ② **自动缝线不能碰入口步**：给"最近上游同类型输出"定规则时，若把首步
    LoadImage 也自动接了（它没有上游，接不上但 typed_targets 里有它），剪枝一开
    "原图"参数落点就没了。正确顺序=先算显式 wiring+bind → 再自动缝（跳过 wired 已占）
    → 最后取 entry=第一个未被喂图的 image 输入。三者共用 `_plan()` 单函数，
    表单构建与 compose 绝不各算各的。
    ③ **模块 outputs 必须声明"生产者节点+slot"**而不是 Save 节点：缝接方拿
    `out_slots[type]` 当引用源；remove_bg 的 RGBA 在 BiRefNetRMBG 的 slot 2，
    声明成 Save 就接不走。SaveImage 只是模块内部副产品，compose 后再按 class_type
    收集全部 Save 当产物（中间步也入图库）。
    ④ ComfyUI 节点 ID 是字符串键、允许下划线（`s1_2` 合法）——命名空间化前提，
    真机提交已验证；meta 消毒正则同样放过 `\w`（含下划线），两域 id 规则一致。

## 2026-10-24 · 第 26 批整合实证坑
    ① **官方 base 模型不能当默认底模**：sd_xl_base_1.0 未微调，出图解剖扭曲、提示词
    跟随差（"猫在秋天草地"画成室内猫）。默认值必须选社区微调（animagine/illustrious/pony），
    fallback 关键词顺序同理。用户可感知的"AI 质量差"很多时候是**默认值选错**，不是引擎问题。
    ② **中文提示词直喂 SDXL = 无效**：CLIP 文本编码器基本只认英文。生图入口必须提供
    中文→英文的润色通道（/api/ai/generate-prompt），否则用户写中文全白费。
    ③ **改种子默认值刷不进存量 data/**：workflow 侧有 seed_hash.txt 升级机制，模块侧原来
    只增不覆盖 → 已给 flow_engine 补同款 sidecar `.seedhash`。教训：新增 add-only 数据域时，
    **升级机制要同步设计**，不然第一次改默认值就踩。
    ④ 合并页面时旧路由别直接删：/tools 保留 redirect 到 /ai?tab=tools（旧书签/文档链接不死）。

## 2026-10-24 · 第 27 批 Z-Image 主力默认实证坑
    ① **Z-Image 不是 checkpoint**：UNETLoader + CLIPLoader(type=**lumina2**) + VAELoader 三件套，
    latent 用 EmptySD3LatentImage；负向不用 CLIPTextEncode 而是 **ConditioningZeroOut**（cfg=1，
    turbo 蒸馏模型不吃负向）。要照抄官方模板
    `comfyui_workflow_templates_json/templates/image_z_image_turbo.json`——真节点在 UI 格式的
    `definitions.subgraphs[].nodes` 里（外层只有 SaveImage + 一个子图占位），必须展开看。
    ② **动漫特化模型不能当"通用默认"**：animagine 把"猫"画成"猫娘"（训练数据偏置）。
    通用默认要选通才模型；Z-Image 用 qwen3 编码器 → **原生吃中文提示词**，省一次 AI 润色。
    ③ **/object_info 全量接口会 500**（这台 ComfyUI 0.39.2 有 2343 节点、响应 4MB+ 超限），
    但 `/object_info/<单节点>` 正常。探测节点参数签名别全量拉，逐个问。
    ④ **Windows 链接能力（无管理员/无开发者模式实测）**：文件 symlink **建出来是坏的**
    （不报错但 size:0、islink:False！）；跨卷 hardlink WinError17；同卷 hardlink OK；
    **目录 junction（cmd mklink /J）可用、跨卷、免管理员**。批量建链接前必须先探测，别假设。
    ⑤ reg.exe 在安全策略黑名单；PowerShell 调用里混 `%VAR%`/cmd 风格会被拦。探测系统能力用纯 Python。
    ⑥ ComfyUI 模型映射是**按文件夹**（`extra_model_paths.yaml` → `add_model_folder_path(类别,目录)`，
    扫描 `os.walk(followlinks=True)` 递归+跟随链接、只按扩展名过滤），**不按文件内容分类**。
    散装混装目录直接映射会把全部文件当同一类 → 自动分类必须由我们后端做。

## 2026-10-25 · 第 28 批「发送到 ComfyUI + 模型路径管理」实证坑
    ① **ComfyUI 0.39.2 只读单个 `extra_model_paths.yaml`**（main.py 硬编码文件名，无 glob、无 include、
    无多文件合并）→ 想加映射必须写进那个文件。为不破坏用户已有内容与注释，用「托管块标记」
    （`# >>> content_studio managed >>>` … `# <<< <<<`）外科式增删：块外字节原样保留，
    写完立即 yaml.safe_load 自检。托管块 key 用**稳定条目 id**（content_studio_mp1），
    别用枚举序号——删一条会让后面全部平移，ComfyUI 侧映射身份就乱了（实测踩中）。
    ② **全新 yaml 首建时别写空串**：`created=True` 分支里 `text=""` 导致 0 字节文件
    （ComfyUI 侧无感知，但我们自己的断言炸了）。首建 = 只含托管块。
    ③ **散装归位用「同卷硬链接镜像」**：在被添加目录内建 `_content_studio_sorted/<类别>/`，
    `os.link` 零空间、秒级；镜像建在**源目录内**天然同卷（跨卷 hardlink WinError17，见 27 批④）。
    删映射时 `shutil.rmtree` 镜像目录即可，绝不动源文件。`os.path.samefile` 判重防重复建链。
    ④ **分类器要认量化改名**：nvfp4/fp8 量化后张量名变成 `layers.N.attention.*` /
    `model.layers.N.self_attn.*`，v1 按原始名匹配 4/11 全错。v2 打分制（三件套=checkpoint、
    DiT 正则、LLM-TE 特征、control_model 前缀 +300、文件名强提示覆盖弱内容判定）后
    全盘 61 文件 96.7%（hunyuan_3d、音频 VAE 两个边缘错，接受手动兜底）。
    ⑤ **tkinter 目录选择器必须后端弹**：本项目是浏览器里的本地 Web 应用（.bat 起 FastAPI+浏览器），
    前端 `<input type="file">` 拿不到真实绝对路径。POST /pick → 后端 `filedialog.askdirectory`
    （`root.attributes("-topmost", True)` 防对话框藏在浏览器后面）。无显示环境要抛可读错误。
    ⑥ **flow 的 push_comfyui 参数是嵌套命名空间**：body 形如 `{"s1":{"prompt":"…"}}`
    （`_inject_flow_params` 按 `inst::key` 拆），不是平铺 `{"prompt":"…"}`——平铺会报
    「参数是必填的」。前端 collectBody 已按此组装，探针/手测别写错。
    ⑦ **探针沙箱要能重定向一切落盘点**：model_paths 的状态文件与 yaml 都留了环境变量口
    （CS_MODEL_PATHS_STATE / CS_EXTRA_MODEL_PATHS_YAML），UI 探针才能全程不碰真
    data/ 与真 extra_model_paths.yaml（真机 add/remove 测试前先 cp 备份、测后 diff 恢复核对）。

## 2026-10-25 · 第 29 批「全局休整」启动链修复实证坑（F 批执行中）
    ① **改 .bat 必须用 Python 以 CRLF 落盘并做编码校验**：本批写脚本批量改 start.bat 时，
    `data.encode('ascii')` 断言当场抓出插入的中文注释——start.bat 是「UTF-8 编码 + 纯 ASCII
    内容」传统，插入内容一律英化；start-comfyui.bat 同 UTF-8。Edit 工具本次未破坏行尾
    （CRLF 716=716 保持），但**别赌**，落盘后必须 `count(b'\r\n')==count(b'\n')` 复核。
    ② **venv python 不需要 PYTHONPATH**：start.bat 曾设 `PYTHONPATH=%VENV%\Lib\site-packages`
    是纯冗余（venv 解释器经 pyvenv.cfg 自动加载自己的包），且会经 Start-Process 起子进程时
    泄漏给 cowagent/ContentCraft/ComfyUI——3.12 的包路径进 3.13 解释器 = ABI 崩且
    **无日志**（#66 原文场景）。治本在消费者 start-comfyui.bat 开头 `set "PYTHONPATH="`
    （三条 python 路径最终都在同一 cmd 会话跑 main.py，一行全覆盖）+ 源头删设置双保险。
    ③ **幂等守卫放错位置 = 死代码**：v2/start.bat 的 ComfyUI「already running」守卫
    位于 [1/6] 清理段（无条件 taskkill 8000）之后 = 永假，重复双击必杀健康后端强制冷启。
    守卫必须插在 `:main_flow` 与清理段之间；8188 移出清理段后原守卫生效。
    连带坑：already_running 旁路没经过 [3/6]，AI_PY 未定义 → ComfyUI 在跑也误报
    "not started"，状态判定的 netstat 必须挪到 AI_PY 判断**之前**。
    ④ **端口双轨 + 自拼 URL 的正确推法**：发布包 8000 / 开发侧 8010 两套自洽。后端自拼
    自己的 URL（/uploads/... → 完整 URL 给 httpx 自拍取图）**别硬编码**，读
    `app_updater.read_runtime()`——UpdateRuntimeMiddleware 每个请求用 ASGI scope['server']
    校准，且 dispatch 先校正再 call_next，端点里读到的就是准的；快照未就绪兜底 8000。
    ⑤ **start-comfyui.bat 曾是构建链单点**：只散落 output/sandbox-fresh/staging 三镜像，
    $LITE 与 v2 根都没有，build_dist.ps1 也没拷它——staging 被清重建即丢。已收编为
    v2/plugins/ComfyUI/start-comfyui.bat 受控源 + build_dist.ps1 接线 Copy-Item。
    ⑥ **ContentCraft 的 node_modules 曾是主仓「压缩包以及模板」里的第三方素材**
    （build_dist.ps1 指向该目录内 wechat-article-editor-main 的 node_modules）；cowagent .venv
    来自 D:\cowagent-dist——「清理第三方参考目录」前必须先收编这些素材，否则分发包无法重建。
    **清理任何目录前先 grep build_dist.ps1 的素材源清单。**
    ✅ 已收编（2026-10-25）：node_modules 39,375 文件/652MB 已拷进 `v2\plugins\ContentCraft\`，
    build_dist.ps1 改指仓内副本并在缺失时 `throw`；主仓那份解压树已移出备份区。
    通则：**打包素材必须在构建仓内**，不允许指回主仓的 gitignore 参考目录。
    ⑦ **update.ps1 的远程下载走系统代理是合理的，别乱加禁代理**：禁代理只加给
    「打本机服务」的 curl（健康检查/冒烟）；远程 URL（更新源）加旁路会连不上。
    ⑧ **OpenClaw CLI 派活前先查 auth cooldown**：`openclaw models auth list` 看到
    cooldown:auth 时请求会被挂起（CLI 干等超时，像"模型很慢"）。修复：
    key 走 stdin 的 `openclaw models auth paste-api-key --provider <p> --profile-id <p>:default`
    （models.json 里的 key 与 default profile 可能不是同一个）。
    ⑨ **三 Agent 交叉讨论能抓出单方漏判**：本批 C1「图库送生图」原方案被 DSH 抓出三个断点
    （entryParam 需先选流程才诞生/自治组件不接受外部注入/imageId 与表单值类型不匹配），
    F3 被 OC 抓出连带必改（AI_PY 顺序）——**方案级评审必须交叉，单方审查会漏**。

## 2026-10-25 · 第 29 批 A（内容匠图片代理 SSRF）实证坑
    ① **「同功能两侧防护不对称」要按特征扫**：插件侧（ContentCraft remoteUrl.ts）有
    assertSafeRemoteUrl，主 app 中转侧（contentcraft.py）只校验 http(s) 前缀——审查时
    对每个「代理/下载/抓取」类端点，都要问一句「另一侧实现有没有而这边没有」。
    ② **SSRF 修复不能只做预检（DSH：否则是假修）**：httpx `follow_redirects=True` 时
    重定向由库内部跟随，预检函数**没有拦截点**。必须 `follow_redirects=False` + 手工循环，
    每跳复检 + 跳数上限 + https→http 降级拒绝。`download_one()` 复用外部 client 的
    （重定向策略在调用方）同样漏——双入口都要收口到同一个 safe_get。
    ③ **域名判断别用子串 in**：`"mp.weixin.qq.com" in url` 会把
    `http://mp.weixin.qq.com.evil.com/` 当微信链接直抓（后端直连攻击者主机）。
    用 `urlparse(url).hostname` 精确匹配 + 子域 endswith。
    ④ **代理 URL 还原别用少量正则猜**：内容匠把图片换成 `/api/proxy-image?url=<enc>`，
    还原正则只认 `src="..."` 两种写法，漏 CSS `url("..")/url('..')/url(..)/url(&quot;..&quot;)`
    和 `&amp;` 实体变体。正确做法：**下载前统一 unwrap**（认前缀解内层），替换仍按
    提取时的原样值回填（local_map key 不变），天然全覆盖。
    ⑤ **从 URL 取文件名要过 safe_basename**：`url.split("/")[-1]` 不防 `..`/反斜杠穿越，
    清洗（basename+去点号+截断+剥查询串）后再拼扩展名。
    ⑥ **push_to_comfyui 的临时图不回收是设计使然不是纯漏洞**（用户要在 ComfyUI 里用那张图），
    落地为 `backend/scripts/cleanup_comfy_input.py`（wf_* + 超过 24h + 默认 dry-run）。
    ⑦ **TOCTOU（DNS rebinding）是已知残余风险**：预检解析与实际连接两次 DNS 可被更换，
    彻底防御要在 httpx transport 层绑定已校验 IP（复杂度高）；本服务监听本机、利用前提是
    攻击者已能构造文章内容，风险可接受，已与插件侧同级记档——**记档不等于假修**，
    重定向循环这个真拦截点必须落地。

## 2026-10-25 · 第 29 批 B（撤销体系 8 项）实证坑
    ① **atom 黑盒里的原生撤销必须无条件放行**：`.sg-edit` 内部 DOM 改动不产生 PM
    transaction（textSteps 恒 0），任何依赖"最近操作类型"的判据在编辑态内都会失效——
    一旦编辑期间发生过结构操作（面板写 box 刷新 lastBlockOpAt），lastOpIsText=false
    → 落到 store.undo() → 框内文字撤不掉、**整篇文档回退**。判据只能是 `if (inEditEl) return`。
    ② **pushUndo 的同值 early-return 不能跳过 coalesce 刷新**：`if (last === html) return`
    若在合并判定之前直接返回，coalesceKey/coalesceAt 不刷新——同一次操作里"值未变"的
    写入（面板 changed 判定/noWrite 分支）会把 1s 窗口拖过界，下次真实写入压出第二帧
    → Ctrl+Z 要按两次。修法：return 前先刷新窗口。
    ③ **撤销栈"跳过相同帧"必须先扫描再裁剪**：边 pop 边找会把中途弹出的相同帧丢弃，
    整栈皆为当前态副本时弹空后才 return false → **栈被清空，Ctrl+Z 永久失效**。
    先 for 扫描定位 idx，splice(idx+1) 丢副本、pop 目标帧，找不到时栈原样保留。
    ④ **coalesce key 必须拼积木身份**：只用入口 key（`mode:`/`free:`/`tf:`）时，
    跨积木 1s 内会并入一帧；跨文章时 path/pos 同时 null → `String(null)="null"` 碰撞
    → 新文章首写并入上一篇的帧 → Ctrl+Z 撤出上一篇内容。修法：key 拼
    `blk:<path|pos:NNN|root>` + setHtml（切/建/清文章）与 clearSelection 后 resetCoalesce。
    ⑤ **改积木 style 的函数容易整个绕过撤销体系**：updateActiveSectionStyle 直接
    setNodeMarkup/rebuildSections——压帧、结构边界、textSteps 清零三件事全没有。
    规律：**任何直接 dispatch tr / setNodeMarkup 的 store 函数，开头都要有 pushUndo()**
    （pushUndo 内部自带 beginStructural + textSteps 清零，一处全覆盖）。
    ⑥ **redo 路由不能复用 undo 的 textSteps>0 门槛**：undo 走 Tiptap 时 consumeTextStep
    把 textSteps 降 0，redo 若还要求 steps>0 就落到 store.redo()（栈顶是更早的结构帧），
    Tiptap 里可重做的文字步永远回不来。redo 侧安全依据：结构操作 addToHistory:false，
    结构帧不在 Tiptap history → can().redo() 天然不跨结构边界。
    ⑦ **工作台双撤销栈要解耦再收敛**：画板每次同步都经 updateBlockByPath → pushUndo
    压编辑器栈，与画板自己的 undoStack 双栈同增 → 关闭后 Ctrl+Z 撤出一串中间态。
    修法：同步一律 noUndo，整个会话只在「应用到文章」压一帧（关闭后 Ctrl+Z 一步撤掉）。
    ⑧ **window capture 的提前 return 要想清楚事件去向**：画板键盘监听挂 window（先于
    编辑器 document capture），`!visible || previewing` 直接 return 不拦截 → 预览态
    Ctrl+Z 流到编辑器把正文撤了。覆盖层"可见但非交互"的分支必须显式吞掉危险快捷键。
    ⑨ **beginStructural 的微任务自动降级是隐坑**：调用方若 await 一次再 dispatch，
    深度已降 0 → 事务进 history 且未打标。补显式 endStructural()（多退少补不变负），
    跨 await 的结构操作必须显式配对。
## 2026-10-25 · 第 29 批 C（图库送生图 + 两套框隐藏）实证坑
    ① **自治组件的"外部预填"要让它自己消费**：WorkbenchPanel 的表单值 `entryParam`
    在用户选完工作流（`pick()`）之后才诞生，父组件提前 setProps 是无效的。正确形态：
    父组件只传"想预选谁"（id/props），子组件在列表就绪后**自己** `pick()` 再回填——
    三个断点（参数未诞生 / 子组件不接受注入 / 图库 id 与表单值类型不匹配）一次绕开。
    ② **`entry` 是流程（flows）独有的概念**：工作流的 meta.json 没有 `entry` 字段，
    它的图参数只是普通 `type:"image"`。任何"按 entry 找图片位"的逻辑在工作流里恒 null
    → 必须有兜底（取第一个 image 参数），否则预填静默失效且没有任何报错。
    ③ **前端"裸端口"硬编码是分环境定时炸弹**：`http://localhost:8000/` + filepath
    在 8010 环境整页裂图（后端早已同源，正确写法是根相对路径 `'/'+path`）。
    查法：`grep -rn "localhost:[0-9]\{4\}" src/`——Gallery.vue / ImageEditor.vue 各中一处。
    ④ **onMounted 闭包里的函数，watch/卸载钩子调不到**：`hideOverlays` 定义在
    onMounted 内部（只服务那里），弹窗 watch 只能自己去改 `overlayEl.style.display`，
    于是"新加的第二套框"永远漏收。规律：**跨生命周期要复用的收起/复位动作，必须提到
    组件级**（它只依赖组件级 `let overlayEl`，本来就没必要藏在闭包里）。
    ⑤ **只改 `display:none` 挡不住已排的 rAF**：`updateOverlayOnScroll()` 是"排一帧
    rAF 再 placeOverlay/placeAabb"，隐藏时若不 `cancelAnimationFrame`，那个回调下一帧
    照样执行并把框重新画出来 → 体感"藏了又自己冒出来"（滚动/定时器都会触发）。
    收起函数必须同时管：取消在途 rAF + 两套框 display。
    ⑥ **审查报告里的项也要复核，能销项的要销项**：C7（/tools 高亮错）实测是路由重定向
    后 `route.path` 已是 `/ai`，高亮正确；C9（.tf-panel 不在白名单）实测两个挂载点都在
    `.rp-right` 内已被覆盖。**照单改代码会引入无意义改动**——先实测复现再动手，销项也要写进
    执行记录（附证据），不然下一轮审查会把同一项再报一遍。

## 2026-10-25 · 第 29 批 C-2 / F-2（命中逆变换 / 墨迹缓存 / 嵌套豁免 / 隐藏启动 bat）实证坑
    ① **点命中要用 AABB，但"选中"不能用 AABB**：`posAtCoords` / `getBoundingClientRect` 给的都是
    轴对齐外接矩形。积木转 15° 后四角是空的，点那里视觉上没碰到东西却会被判成"点在积木里"。
    判据必须把点按 `transform-origin:center` **逆变换**回本地坐标再比 `0..offsetWidth/offsetHeight`。
    ② **探针验证逆变换要挑对点（三条硬约束）**：① 点必须在 `.ProseMirror` **内部**（AABB 常甩出
    编辑器框，框外那一点鼠标事件根本不经过编辑器 → 点了等于没点，断言假失败）；② 点必须在积木
    本地盒**之外**（用逆变换自检）；③ 角度别太大（15° AABB 只外扩 ~30px，30° 就出界）。
    扫 AABB 四角往里 2..40px，取第一个"在编辑器内 + 在积木外 + `elementFromPoint` 不是积木"的点。
    ③ **墨迹缓存 key 拼 `style` 属性会毁掉缓存本身**：旋转会把 `transform: rotate()` 写进 style →
    key 变 → 缓存失效 → 只能用旋转后的 client rect 重量墨迹，而"旋转后 client rect 偏大"正是这个
    缓存存在的理由（tightframe N4.2 回归实测 96 vs 74）。**拼 style 前必须剥掉纯视觉声明**
    （transform / transform-origin / opacity / filter / transition / will-change / z-index）。
    ④ **豁免判据必须与"实际发不发 CSS"同口径**：`nestedFit.isNonFlow()` 原来 `mode !== 'flow'`
    一刀切，但 `boxToCss` 里 `offset` **一条 CSS 都不发**（渲染等同 flow，照样占位）、`free` 缺
    `x`/`y` 也会退回流式。错位后果是"豁免了但实际仍流式" → 这类积木的溢出永不传导。
    ⑤ **批量任务的"取消"要停循环，不是只清勾选**：`取消选择` 原来只清 `selectedIds`，循环仍按启动
    时抓的 ids 跑完全部 → 用户体感"取消不掉"。加 `cancelled` 标记 + 每轮 break + 诚实提示
    （"已取消（完成 n 张）"而不是"完成"）。
    ⑥ **隐藏窗口拉起的 bat 里 `pause` = 僵尸进程**：`Start-Process -WindowStyle Hidden` 下 pause
    等一个看不见的按键，cmd 永久挂着、日志里连报错都没有。统一 `if not defined CS_PLUGIN_NOPAUSE pause`
    + 先把错误写进 `start.log`，由 start.bat 在拉起前 `set "CS_PLUGIN_NOPAUSE=1"`（直接双击仍会 pause）。
    ⑦ **bat 括号块内不能有裸 `)`、也别放中文**：`echo ... (node\node.exe).` 里的 `)` 会提前闭合
    整个 else 块；`chcp 65001` 下多字节注释在块内也可能炸。实测报 `. was unexpected at this time.`
    或 `` ` was unexpected at this time. `` + **exit 255**（这次就是"改了错误文案反而把脚本改坏"）。
    通则：错误处理块里只写 ASCII、括号用全角或干脆不写；改完用临时目录 + 缺依赖的环境真跑一遍
    （`CS_PLUGIN_NOPAUSE=1` + 25s timeout，判退出码 1 + 日志有行 + 不挂起）。
    ⑧ **`::` 伪标签在括号块里不可靠**：块内注释一律用 `rem`，不要用 `::`（cmd 当它是 label，
    块解析会出问题）。
    ⑨ **包名/冒烟里的硬编码与硬等号**：`ZipName` 写死 `v2.0` 与 `VERSION.txt=2.1.1` 漂移；
    冒烟 `functions -ne 6` 会让"新增一个功能"直接变成构建失败（改 `-ge` 6）。PS 5.1 的 `Invoke-*`
    走系统代理，冒烟连 127.0.0.1 会 502 假阴性 → 脚本开头
    `[System.Net.WebRequest]::DefaultWebProxy = New-Object System.Net.WebProxy`。
    ⑩ **四镜像要脚本化同步**：`content-studio-v2` 根 / `staging` / `sandbox-fresh` / `output/<版本>`
    各存一份同名脚本，手工改根必然分叉。改完跑 `python _sync_v2_mirrors.py`（`--check` 只校验），
    它按 sha256 逐文件报 ok/synced/DIFF。
    ⑪ **跑 workbench 探针前先起 ComfyUI**：8188 离线时后端把全部工作流标 `available=false`，
    `pick()` 直接拒选 → 详情面板不开 → 探针必挂 15 项。这是**环境条件不是回归**，别去改代码。

## 2026-10-25 · 第 29 批「三方会审」发现的坑（都真踩了，最该记住的一批）
    ① **"收口"要按攻击面扫同类入口，不是按本次改动扫**：A 批把 `proxy_image`/`download_one`
    收了，但 `/api/images/fetch-url`（粘贴 HTML 自动抓每个 `<img src>`，而且**把内容回读**给用户）
    和 `/api/library/import`（还留着 `"mp.weixin.qq.com" in url` 子串）两条同级入口原封不动。
    通法：安全修复后 grep `httpx`/`requests.`/`urlopen`/`follow_redirects` 全仓，逐个判定。
    ② **改函数签名必须 grep 全部调用点**：`download_one(sem, client, url)` → `(sem, url)` 时漏了
    `library.py`，多传一个位置参 → `TypeError` 被外层 `except: pass` 吞掉 → 循环第一张图就中止、
    `local_map` 全空 → **整篇导入一张图都不本地化，且没有任何日志**。改签名后必须
    `grep -rn "函数名(" ` 全仓过一遍，并检查 except 是否吞掉了真异常。
    ③ **IP 校验的经典漏点：IPv4-mapped IPv6 与 NAT64**：`ip in IPv4Network` 对 IPv6 恒 False，
    而 `::ffff:127.0.0.1` 在 v6 的 `is_loopback/is_private` 上也不一定成立 → 被判"安全"。
    Windows 因 `IPV6_V6ONLY=1` 偶然挡住，Linux/容器默认双栈就能打到 v4 回环。
    修法：`ip.ipv4_mapped` 拆出来**递归**按 v4 判，并补 `::ffff:0:0/96`、`64:ff9b::/96` 网段。
    ④ **`noUndo` 只表示"不压自定义栈"，不等于"这是文字操作"**：`updateBlockByPath` 的 noUndo 分支
    直接 dispatch → `isStructural()` 为 false → 事务进 Tiptap history 且被记成文字步 →
    画板连续同步十几帧后直接关闭，Ctrl+Z 一帧一帧撤中间态（B8 号称根除的现象换了个栈继续存在）。
    noUndo 分支同样要 `beginStructural() + textSteps=0`。
    ⑤ **换文章只 `resetCoalesce()` 不够，要清撤销双栈**：自定义栈是闭包变量、跨文章存活 →
    "打开 A 改两下 → 打开 B → Ctrl+Z" 把 **A 的整页 HTML 灌回 B**（再保存就覆盖）。
    切/建/清文章必须 `clearHistory()`（清两栈 + 计数归零 + 最近操作打成积木操作）。
    ⑥ **`@input` 连发的面板压帧必须带 coalesceKey**：ColorPanel 的颜色/滑杆每次 input 触发一次
    `updateActiveSectionStyle`，不带 key 时一次拖动压 30-100 帧 → UNDO_LIMIT=50 把之前的真实
    编辑点全 `shift` 掉（"改个颜色把撤销历史清空了"）。修完"撤不掉"要顺手想想"是不是压太多"。
    ⑦ **store 方法定义了没导出 = 4 处死守卫**：`if (store.markBlockOp) store.markBlockOp()` 这种
    "可选守卫"在漏导出时静默跳过（拖拽/传导后的撤销路由全歪）。**自己模块里定义的 API 不要用
    可选守卫**，直接调；导出清单要跟定义逐条对照。
    ⑧ **`build_dist.ps1` 往不存在的目录 Copy-Item 会 DirectoryNotFoundException 直接中断**
    （`$ErrorActionPreference='Stop'`）：构建仓的 ComfyUI 程序体没有 `models/`，
    必须先 `New-Item -ItemType Directory -Force` 再拷模型。
    ⑨ **清理仓库会打断"绝对路径引用"**：E 批移走 `压缩包以及模板/` 后，`launcher.bat` 的
    `CRAFT_DIR` 仍指那里 → 默认启动链里 ContentCraft 静默缺席（只打一行 WARN）。
    清理前必须 `grep -rn "被删目录名"` 全仓（含 .bat/.ps1/.json/文档），清理后对每个启动器
    走一遍"路径存在性"核对表。
    ⑩ **静态断言只比字符串会漏语义问题**：`_check_b_batch.py` 全部 `in src` 判定，B2/B4 全 PASS
    但上面 ④⑤⑥⑦ 四条都是"代码在、语义不成立"。补行为断言（改了之后 `textStepCount()` 不变、
    切文章后 `undoDepth()===0`、方法真的被 export）比多写十条字符串断言有用。
    ⑪ **镜像同步清单要覆盖所有"必须一致"的文件**：只纳管 8 个脚本时，`plugins/*/plugin.json`、
    `package.json`、`next.config.js`、`model_download_guide.md` 分叉了也不会报。把清单扩到
    15 项 + 单独 `ADVISORY`（打包时会脱敏重写的 config.json 只报告不同步）。
    ⑫ **"弹窗要把框藏起来"这类清单必须结构化成唯一入口**：`anyModalOpen` 逐个人肉枚举 ref，
    结果漏了「文章背景」「链接导入」两个 n-modal（第三轮会审才抓到）。而且真正的放行点在
    `updateOverlay()` —— 它**绕过 rAF 同步 placeOverlay**（内部整段写 `display:block`），
    只在 rAF 侧守门等于没守。**显隐唯一出口要写成代码结构（placeOverlay 前置守卫），不是注释里的口号。**
    ⑬ **缓存 key 要"白名单几何属性"，不是"黑名单剥视觉属性"**：C5 第一版把整串 style 拼进 key，
    拖动时 `sg-dragging` 类 + free 的 `left/top` 都会让 key 变 → 缓存失效 → 永久退到"旋转后 rect
    变大"的近似值（跟它要修的症状同型）。改成**只保留几何相关声明**（width/height/padding/font/
    line-height/letter-spacing/text-align…）+ 过滤临时状态类，才既不过期也不抖动。
    ⑭ **`readTransform()` 只认本仓写的 `rotate(Ndeg)`/`scale(a,b)`**：真实数据里有
    `rotateZ(90deg)`、`rotateY(180deg)`、`translate3d` → 这些积木被判"无旋转"，命中判定与紧贴框
    全按 AABB 算。想覆盖所有写法就用 `new DOMMatrixReadOnly(getComputedStyle(el).transform)`
    反解角度（computed 一定是矩阵）；但**别顺手替换 readTransform**（它还决定蓝框朝向/镜像，
    换解析方式会连带改动历史文章的框渲染，属另一批）。
    ⑮ **同一段命中逻辑别写两份**：`hitInsideVisual` 埋在 `onMounted` 闭包里，右键菜单就只能各写一份
    → C4 只修了左键。凡是"坐标 → 命中了哪块"的判定，必须提到 utils 里导出、多处共用。

## 2026-10-25 · 第 29 批「SSRF 同族收口（第二轮）」实证坑
    ① **函数内同名闭包重复定义 = 隐形杀手**：`ai.py::_download_remote_images` 里 `_replace`
    被定义了两次，**后定义覆盖前定义** —— 我把第一个改成 safe_get，运行时用的还是第二个旧的
    直连版本，等于没修。改完必须 `grep -c "def 名字"` 确认只有一处；这类重复定义常见于
    "多人/多轮往同一个函数里贴代码"。
    ② **手工列"要收口的入口"必漏，要写扫描器**：第一轮我收了 2 个入口，第二轮补到 6 个，
    第三轮扫描又扫出 `ai.py` 的两处 + `sam_route.py`。落地为 `_test_a_batch.py` 的 A1-11：
    正则扫 `routes/*.py` 的 `httpx.get|httpx.AsyncClient(|urlopen(|requests.get(`，
    命中就失败 —— 从此"新写一条直连"会立刻被测试拦住。
    ③ **扫描器要留"合法豁免"通道，否则会被人关掉**：固定本机服务（ComfyUI `_comfy_url()`）、
    固定第三方 API（`api.weixin.qq.com`）、固定搜索源（`cn.bing.com`）都该直连。
    用**行内标记** `# ssrf-ok: 理由` 豁免（比维护一个外部白名单文件可靠：改代码的人就在那一行）。
    ④ **`safe_get` 的体积上限要"预检 + 复核"两道**：先看 `content-length`（能在下载前拒掉），
    再在拿到 body 后按实际字节复核（服务端可能不给或给假值）。残余：httpx 非流式读取，
    无 length 时仍会先落内存——本服务只听本机，接受并记档。
    ⑤ **本机资源要走"读盘"，不要走回环 HTTP 再被自己的 SSRF 拦住**：`/uploads/x.png` 这类
    自家资源，直接 `Path(UPLOAD_DIR)/...` 读文件；只有"自家 API"（如 `/api/images/1/raw`）
    才用 `self_base_url()` 自访问。否则加了 safe_get 之后自己把自己拦了。
    ⑥ **"成功提示"要跟返回值走**：`applyToArticle` 忽略 `applyNow()` 的 false 仍弹
    「✅ 已应用到文章」——用户以为存了、其实没写。凡是"弹成功"的地方都要先看返回值。

## 2026-10-25 · 第 29 批「≥3 层嵌套探针」踩坑（探针方法论，不是产品 bug）
    ① **`setActiveSectionBox()` 不会触发 nestedFit 传导**：传导入口是**拖手柄松手**那一刻
    （`clampNested` 在 drag end 里调）。用 store API 直接设 w=900 测"会不会被钳"永远测不出来，
    只会得到"没钳制"的假失败。要测传导必须真拖 `#section-overlay [data-h="e"]`。
    ② **`data-sg-path` 不能用来推 DOM 元素**：它的编号口径与图层路径（`.lp-layer[data-path]`）
    不是一一对应（顶层 section 也带 `data-sg-path="0"`，嵌套又是另一套），按"全路径匹配 →
    去掉顶层前缀再匹配"两段兜底时，4 层结构里内层会**误命中父容器**（父/子读到同一个元素，
    宽度一模一样 → 断言全错）。**正解：用 `#section-overlay` 的 rect + `store.getBoxByPath()`
    两条独立来源交叉验证**（overlay 天然跟着当前选中块走，零歧义）。
    ③ **规则 1 与规则 3 是 MECE，断言不能只认一条**：nestedFit 里"内层变宽"有两条合法出路 ——
    规则 1（外层**有**显式尺寸 → **外层长大**，实测容器 300 → 720）或规则 3（外层自适应 →
    内层被钳回）。写成"内层必须被钳到 300"会必挂。正确的不变量是 **内层 ≤ 容器内容宽**，
    以及"两次采样不变（无振荡）"。
    ④ **撤销后选中会被清空**（文档重建的既有行为）：撤销后要先**重新选中**再读宽度，
    否则读到的是 `activeSectionPath=[]` + overlay 隐藏，误判成"撤销没恢复"。

## 2026-10-25 · 第 29 批「打包冒烟失败」实证坑（venv 可移植性）
    ① **复制出来的 venv 必须重写 `pyvenv.cfg` 的 `home`**：venv 不认"自己在哪"，只认 cfg 里那条
    绝对路径。把 `.venv` 从素材源 copy 进 staging 后，`home` 仍指向**构建机**的 runtime ——
    本次实测指向一个早已被删除的 `output\ContentStudio-v2.0-…-20260908\runtime`，启动直接
    `No Python at '...'`，冒烟报"后端未启动"（start.bat 里虽然会修，但那是在冒烟**之后**）。
    修法：build_dist 复制完 runtime+venv 后，把 staging 的 cfg `home` 改写成 `$Staging\runtime`。
    ② **素材源自己也可能被污染**：`$LITE\.venv\pyvenv.cfg` 就是被历史某次打包改坏的（指向已删目录），
    build 只是把它原样复制了一遍。所以除了"修 staging"，**还要自检素材源**：
    用素材源 venv 跑一句 `python -c "print(1)"`，报 `No Python at` 就说明源坏了。
    ③ **PowerShell 的 `$HOME` 是只读常量**：写成 `$home = ...` 不会中断脚本，而是**赋值失败**，
    后续用它的地方拿到的是用户目录（本次把 cfg 写成 `home = C:\Users\xxx`，比原问题更彻底地弄坏了 venv）。
    变量名避开 `$HOME` / `$PID` / `$HOST` / `$PSHOME`。

## 2026-10-25 · 第 30 批「升级链路」实证坑

    ① **同一条链路的两端必须共用同一份判定，否则会给出自相矛盾的结论**：启动器
    `update.ps1` 早就有"占位地址不算可升级"（`Test-UpdateAvailable` + `$placeholderUrl`），
    但后端 `update_check.py`/`comfy_update.py` 一直没有 —— 于是设置页显示"发现新版本 2.2.0"、
    点下载必然失败，而启动器检查更新却说"未配置发布清单"。**用户看到的是两套结论**。
    落地时不要"两边各写一份像样的判断"，而是：特征表抽成一个函数 + 静态断言钉住两处常量同址。

    ② **"演示清单"绝不能显示成"已是最新"**：这两个绿标对用户含义完全相反 ——
    一个是"你什么都别做"，一个是"你还没配发布源"。宁可显示「未配置发布源」这种不好看但诚实的
    状态，也不要凑一个"已是最新"（那会让发版后没人知道自己该升级）。

    ③ **清单版本号必须从产物算，不能手写**：手写必然漂移（本次实测：`VERSION.txt`=2.1.1、
    `update_manifest.json`=2.2.0、包名 app-2.2.0.zip，三处互不相干，且清单里 `sha256`/`size`
    干脆是 null）。生成器要**强制** `清单版本 > VERSION.txt`，否则发出去之后用户永远看不到更新，
    而且所有检查都"正常"，没人会发现。

    ④ **文件名只差一个连字符 = 发版事故温床**：`_make_release.py` 产出
    `update-manifest.json`（组件清单：每包版本/目标路径/sha256），后端读的是
    `update_manifest.json`（应用更新清单：单包 version/download_url/sha256/size）。
    两个都要挂到 Release，漏传或传错，用户端表现分别是"能检测不能下载"和"启动器不认识组件"。
    改这类脚本时先把两个名字写进 docstring 顶部对照。

    ⑤ **`update.ps1` 是 UTF-8 BOM + LF 文件**：用脚本改写必须 `utf-8-sig` 读、写回时补回
    `\xef\xbb\xbf`、保留 LF。用 `Set-Content -Encoding ASCII`/`Out-File` 会把中文全毁
    （本项目 `launcher.bat` 还有 GBK 的坑，见 pitfalls 70，两个文件编码规则不同，别混）。

    ⑥ **PowerShell 的 `-contains` 区分大小写**：`@('off') -contains 'OFF'` 为 False →
    环境变量写 `OFF` 时禁用不生效。比较前 `.ToLower()` 归一。

    ⑦ **清单地址也要限协议**：`_fetch_remote()` 原来对所有 URL 直接 `urlopen`，
    配置来源被写成 `file:///C:/...` 时就会读本地文件（配置注入面）。
    检测层的"来源可配"不等于"协议不设限"——http(s) 白名单写死在拉取函数里。

    ⑧ **发版前自检要能跑在 CI/打包脚本里，而不是靠人眼**：`_gen_update_manifest.py --check`
    四类硬拒绝（占位地址 / sha256 非 64 位十六进制 / size 非正 / 版本不高于当前）+
    comfy 的 `git_ref` 必须是 SHA。实测拿现有两份演示清单跑 → 各报 3–4 条不合格，
    正是"如果就这么发出去会怎样"的答案。

## 2026-10-25 · 第 30 批-C「依赖升级」实证坑

    ① **Tiptap 家族必须整族同步升，而且 `@tiptap/core` 要显式声明**：本项目 `Section.js`、
    `StyleExtension.js` 直接 `import { Node } from '@tiptap/core'`，但 package.json 里没有它
    （靠 npm 扁平化"碰巧"能跑）。只升 19 个 extension 时 npm 直接 ERESOLVE ——
    因为 `@tiptap/core@3.29.2` 被 starter-kit 的几十个子包严格 peer 钉住。
    正解：**package.json 里所有 `@tiptap/*` 统一成同一 caret 版本** + 显式加
    `@tiptap/core` / `@tiptap/pm` / `@tiptap/extensions`，然后 `rm -rf node_modules/@tiptap
    package-lock.json && npm install`（只删 lock 没用：node_modules 里的旧版本仍会让 npm 保序）。

    ② **没被 import 的依赖会偷偷拖进第二份框架**：`tiptap-extension-{section,hr,image}`
    （第三方包，声明 `@tiptap/core: ^2.2.3`）在每个包里各带一份 **@tiptap/core@2.27.3**，
    而它们在全仓 `src/` 里 **0 命中**（Section 节点是我们自己的 `src/components/tiptap/Section.js`）。
    即"三份 Tiptap v2 + 一份 v3"共存 —— 谁哪天 import 错一个，就会拿到 v2 的 `Node` 基类，
    报错信息还极其隐蔽（"node type already exists" / schema 不兼容）。
    通则：升级框架前先 `grep -rn "包名" src`，**没用到就直接删依赖**，比升版本更彻底。

    ③ **`npm audit` 要按"有没有真入口"分级，不是按 severity 盲修**：
    本次 20 条里有 8 条来自 `fabric@5.5.2`（"stored XSS via SVG export"、severity=high），
    但全仓 0 引用 → 删依赖即解决，`npm audit fix --force` 会把 fabric 拉到 7.x（破坏性大版本）
    纯属自找麻烦。删完 4 个死依赖：**20 → 4 条**。

    ④ **不修的必须有书面理由，否则下一轮审查会重复报**：剩下 4 条 =
    `esbuild <=0.24.2`（仅 vite 开发服务器；我们开发态是后端 8010 托管 dist，不对外暴露 dev server）
    + `zod <4.6.6`（来自 `@imgly/background-removal` 的浏览器端校验，输入不是不可信 schema）。
    两条都要求 `--force` 拉大版本，收益低于回归风险 —— 写进文档，别再当"待办"。
