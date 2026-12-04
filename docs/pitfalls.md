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

10. **快捷键速查表写了 ≠ 代码真的绑了**（2026-12-04 验收）：`Ctrl+S` 在速查表里写着"保存文章"，但全前端搜不到任何 `keydown` 处理 → 按下去弹的是浏览器的"网页另存为"，文章没保存。现在在 `Editor.vue` 用 `window.addEventListener('keydown', onSaveShortcut, true)`（捕获阶段 + `preventDefault`）绑了。新加快捷键时，**速查表与实现要一起改**，并真按一次验证。
11. **"新建文章"必须先把地址栏切到新 id，再刷新列表**（2026-12-04 验收，数据会写错篇）：`newArticle()` 原来先 `await loadArticles()`、后 `syncUrlArticle(id)`；`loadArticles` 会读**旧的** `?open=<上一篇>`，发现与 `currentId` 不一致就反过来 `loadArticle(上一篇)`，把标题/正文/currentId 全盖回去。现象：地址栏是 234、标题是 233 的，接着打字存进了 233。修法三件套：① 先 `syncUrlArticle` 再 `loadArticles`；② `docSeq` 代次号丢弃过期加载；③ `userActed` 标记让首屏的自动恢复不再抢用户的选择。
12. **异步加载文章要防竞态**：长文章（140 个积木）GET + 渲染 2–3 秒，这期间用户点新建/点别的文章，晚回来的旧结果会覆盖新状态。所有"加载完再赋值"的地方都要 `const seq = ++docSeq; ... if (seq !== docSeq) return`。别只加 `loading` 布尔——它挡不住已经在路上的请求。
13. **文章里不许存 `file:///…` 图片地址**（2026-12-04 验收）：Agent 截图链路会把 `/uploads/` 临时改写成 `file://` 绝对路径给无头浏览器看，Agent 有时把这份 HTML 直接 `save_article` → 文章里存进 `file:///D:/…`。微信和导出时浏览器一律拒绝（`Not allowed to load local resource`），图是破的。`_save_article` 现在统一 `_localize_uploads()` 换回 `/uploads/`；新增写入文章的入口也要过这一道。
14. **"导出单文件自包含"要真去拉图**（2026-12-04 验收）：`inlineImages()` 直连 `fetch(src)` 对微信图床（`mmbiz.qpic.cn`）必被 CORS 拒 → 6 张图一张都没内嵌，导出的 HTML 断网就破图，界面却显示"已导出"。现在外链图**优先走** `/api/contentcraft/proxy-image?url=…`（带 Referer + SSRF 校验 + 缓存），实测 7/7 内嵌、控制台 0 报错。验证方法：导出后数 `data:image` 的个数，别只看文件大小。
15. **naive-ui 的 `zhCN` 用了要 import**：模板里 `:locale="zhCN"` 但脚本没导入 → Vue 警告 + 组件回落英文。用 `import { zhCN, dateZhCN } from 'naive-ui'`，配置里同时给 `:date-locale`。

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

## 2026-10-29 · AI 排版收口 + 模型面板重做实证坑

    ① **同步路由调 `async def` 不 await：拿到 coroutine 对象，报错点与真因隔了两层**。
    `routes/style_library.py` 的 `learn` / `extend_profile` 是 `def`，却调
    `await`-less 的 `fetch_wechat_raw`（`async def`）。后果：`lib.learn` 里
    `len(h) > 200` 对 coroutine 抛 `TypeError: object of type 'coroutine' has no len()`，
    被外层 `except Exception` 包成 400「没有可用的样本」。**风格库"传链接学习"从上线起就没成功过**，
    而单跑"传 htmls"是通的 → 手工测一次就以为整条链路 OK。证据：`data/style_samples/` 是空目录。
    通则：**任何 `await` 缺失都先看返回类型**，不是先看报错文案；跨 async/sync 的封装要一次验两条入口。

    ② **同一个函数返回值是三元组，别当字符串用**：`fetch_wechat_raw` 返回
    `(title, content, background)`。即使补上 await，`html = fetch_wechat_raw(u)` 仍会静默错，
    因为 `len(3元素tuple)` 不报错、只是被 `len(h)>200` 过滤掉 → 表现为"没有可用样本"。
    **改调用前先读被调函数的 return，不要凭函数名猜。**

    ③ **"假控件"要按时序排查，不是按字段排查**：6 个功能面板里的
    `temperature / max_tokens / top_p / frequency_penalty / 生图尺寸 / 重绘强度` 全都写进了
    `settings.json.functions.<name>.settings`，但全仓只有 `model_registry` 自己在存取，
    **没有任何调用方读它** → UI 上转了没用。真正生效的是"模型级 `parameters`"（`resolve_model` 带出来）。
    结论：删面板而不是补接线（图片参数已由 ComfyUI 工作台自己的表单管）。
    通则：判断控件真假，`grep` 该字段名出现的**次数与位置**，只有 setter 没有 getter = 假的。

    ④ **本地模型（Ollama/LM Studio/llama.cpp/vLLM）有三处隐藏门槛，缺一处就"接不进来"**：
    a) `if not api_key: return "[未配置 API Key]"` —— 本地服务通常不校验 Key，这条直接堵死。
       三处都要改：`ai_probe.list_models` / `ai_probe.verify` / `ai_service.chat_with_provider`
       （还有 `routes/ai_config.py` 的 `/api/ai/call`）；
    b) `chat_deepseek` 用 `if bound and bound.get("api_key")` 判断"是否已绑定"，
       Key 为空时本地模型会被**静默跳过**、回落到旧默认链路；
    c) 系统里配了 `HTTP(S)_PROXY` 时 `httpx` 连 `127.0.0.1` 也走代理，报
       "502 upstream connect failed / os error 10061"，看起来像"本地服务没起"。
       正解：地址是 loopback 时 `trust_env=False`（云端保持默认，有人确实要靠代理）。

    ⑤ **Windows 上 overlay 滚动条会自己隐藏 —— "没有下拉条"是事实，不是你眼瞎**：
    Chrome/Edge 在 Windows 11 的默认滚动条是 overlay 类型，不悬停几乎看不到，
    用户只能靠滚轮。要"看得见、能拖"必须显式样式化
    `::-webkit-scrollbar{width:9px}` + thumb/track 配色 + `scrollbar-gutter: stable`
    （后者防止出滚动条时内容横跳）。配 `overflow-y:auto` + `max-height` 才成立。

    ⑥ **`robocopy /E` 在某些参数组合下会静默零拷贝**：本批同步镜像时
    `robocopy ... /E /XD __pycache__ /NFL /NDL /NJH /NJS /NP >/dev/null` 返回 0 但目录内容没变
    （staging 的 `services/layout_compiler/` 仍只有一个文件）。被重定向的日志把原因也吞了。
    正解：**同步脚本不要吞 stdout**，或改用 `cp -rf src/. dst/`，并在拷完立刻
    `ls | wc -l` / 逐文件 `test -f` 复核 —— 否则"已同步"是假象。

    ⑦ **`app.routes` 里看到 `_IncludedRouter` 就别用 `getattr(r,'path')` 做路由审计**：
    新版 FastAPI 惰性 include，`path` 为空 → 会得出"`/api/style` 没注册"的错误结论
    （实际线上 200）。要验端点是否真的在，用 `TestClient(app).get(path)` 打真请求。

    ⑧ **探针别写死版本号/页签名**：`_e2e_update_panel.mjs` 里
    `/当前版本：\s*2\.1\.1/` 在版本涨到 2.2.0 后变成假红；`_e2e_modelpaths.mjs` 里
    `includes('本地ComfyUI')` 在设置页收敛成 3 个 tab（改叫「生图后端」）后直接找不到 tab。
    改 UI 后先 `grep -rn "页签名\|版本号" _e2e_*.mjs`，把断言改成"结构存在 + 与接口对齐"，
    而不是"某年某月的某个字面量"。

    ⑨ **"单篇学出来的画像"不能报稳定度**：`aggregate.build` 对 1 篇算出的 stability 必然是 1.0
    （自己匹配自己）。旧学习库迁移时若直接沿用，用户会看到"结构稳定度 1.0"这种骗人的数字。
    正解：`_stability = None` + `legacy.single_doc = true` + 一句"再喂 2 篇让共识可信"。

    ⑩ **合并画像时要 merge 不要 replace**：迁移脚本把 `voice` 维度整体赋成
    `{title_len:{}, para_len:{}, symbols:{}, prose}`，把 `build_profiles` 量出来的统计量一起冲掉了
    → `voice_hint()` 只剩一句空话。正解：`v = facets.setdefault('voice', {}); v['prose'] = ...`。

## 2026-10-29 · 模板套用重做 + 骨架共识实证坑

    ① **`text_slots()` 的 path 以 `[tree]` 这个虚拟列表为根（首元素恒为 0）**：
    它内部是 `walk([tree])`，根节点自己的 path 是 `(0,)`。按 path 逐级下钻取节点时
    必须**先剥掉首元素**，否则永远多走一层 —— 实测 `_parent_at` 全返回 None，
    溢出段落"静默不追加"，返回值里却只看得到 `appended: 0`，像模型没给内容。
    通则：凡是从 `walk()` 派生出来的路径，先确认根是节点还是列表。

    ② **"文章"可能是一整页 HTML，剥标签会把 `<script>` 里的 JS 当正文**：
    直接 `re.sub("<[^>]+>","",html)` 后段落首字符是 `try{var ua=navigator`，
    于是 AI 拿到的是源码、覆盖率算出来 0.002（看着像"一个字都没填"）。
    正解：先 `<(script|style|noscript)>...</\1>` 整段删，再把块级标签换成换行。
    统一起见，`template_fill.normalize_article()` 必须同时用于"喂模型"和"算覆盖率"。

    ③ **同步函数调 async 回调 → coroutine 对象（第二次踩）**：
    `template_fill.run()` 原本是 `def`，路由注入的 `_ai_json` 是 `async def`，
    `re.search(..., raw)` 直接 `TypeError: expected string or bytes-like object`。
    表面现象是"永远降级成 AI 重写"，看不出真因。正解：`run` 改 `async` +
    `inspect.isawaitable(raw)` 兼容同步/异步两种回调。
    **判定法**：任何"回退路径总被走到"的功能，先 print 一下回退原因。

    ④ **同一文件里同名函数定义两遍，后者静默覆盖前者**：
    `layout_compiler/style.py` 里 `_wrap_card` / `_divider_node` 各定义两次（一次参数叫 `style`，
    一次叫 `L`），前一组是死代码。用 `ast` 扫 `t.body` 的 FunctionDef 重名能一次抓出来：
    `Counter(names)` 里 value>1 的就是。改这类文件前先扫一遍。

    ⑤ **`build_profiles()` 不给 consensus，导致"生产正常、脚本测不出"**：
    生产走 `style_library.learn`（自己又算了一次 `aggregate.build`），
    而 `scripts/lc_facets.py` 直接用 `build_profiles()` → 拿到没有 consensus 的画像 →
    `card_mode` 恒为 none、骨架维度等于没生效。两条路径悄悄不一致，
    后果是"验收脚本永远绿，但改动其实没被它覆盖到"。
    正解：把 consensus 放进 `build_profiles` 的返回值，`learn` 复用不再重算。

    ⑥ **统计"几张正文一张卡"时不能把长度为 1 的段算进中位数**：
    中位样本的段落 run 是 `[2,1,1,1,3,1,1,1,1]`，中位 = 1 → 永远退回"整段一张大卡"。
    长度为 1 的 run 是"两张大块之间的过渡段"，不是分组习惯。
    正解：只在 `run >= 2` 的集合里取 min/max，再按 seed 在区间内取 —— 实测
    seed 偶/奇 分别得 2 段/3 段一卡（9 张 / 6 张卡），且**文本零丢失**（逐字符比对相同）。

    ⑦ **探针里 `html.find(prefix)` 找多段开头相同的文字会返回同一下标**：
    "追加顺序正确"这条断言因此假红。正解：递进查找（`find(prefix, cursor)`），
    或直接比 `indexOf` 序列是否单调。

## 2026-10-29 · 工作台外壳（StudioShell）实证坑

    ① **"点开工具"偷偷改文章是最招人烦的副作用**：`openAnimStudio()` 在没选中画板时
    直接 `insertSectionNode(SVG_BOARD_HTML,'积木画板')` —— 用户只想打开工具看一眼，
    文章里就多出一块蓝虚线画板。正解：三步（选中即编辑 → 有就定位 → 都没有只开工具，
    要不要新建由用户在工作台里点）。通则：**「打开某个工具」的函数里不该有写文档的操作**。

    ② **`getActiveSectionAnim()` 是"所有积木的 anim 属性"，画板也占用了这个属性**：
    `anim = {type:'scratchboard', layers:[...]}` 与 CSS 动画配置同字段。所以
    动画面板（AnimPanel）选中画板时会读出"当前：淡入·自动播放"（把 type 当 effect），
    用户点一下效果 → `setActiveSectionAnim({effect:'fadeIn'...})` → **整块画板的图层被覆盖**。
    正解：AnimPanel 先判 `anim.type ∈ {scratchboard,scene,svgboard,pptboard}` → 只显示
    「请用工作台编辑」提示，不给效果按钮；`apply()`/`removeAnim()` 双层守卫。
    通则：**一个字段被两种语义共用时，消费端必须先判类型再解析**。

    ③ **`open()` 认的类型漏一个，画板就会被当空板清掉**：ScratchStudio 的
    `open()` 只判 `type === 'scratchboard' || 'scene'`，漏了 `svgboard` → 打开 svgboard
    画板走 else 分支 `board.layers = []`，用户看到"我画的图全没了"。类型清单要在
    一处定义（BOARD_TYPES）并让所有判断都用它，别各写各的 `includes`。

    ④ **全屏遮罩 vs 浮窗：改成浮窗会带来"误触改目标"的新 bug**：
    工作台原来 `fixed; inset:0` 时用户点不到编辑器，`applyNow()` 用实时选中没问题；
    改浮窗后点到别的积木 → `getActivePath()` 变了 → "应用到文章"写到别的积木上。
    正解：打开时锁定 `lockedPos`，应用时「实时选中的也是画板才跟随，否则用锁定的那块」。
    **改任何"遮挡方式"都要回头检查依赖实时上下文的那几行**。

    ⑤ **Windows 上 Esc 会被"焦点在输入框"吃掉**：最初的实现见到
    `target.tagName === 'INPUT'` 就 return（怕打断输入），结果是用户刚在"宽 640"里
    改完数字按 Esc 完全没反应。正解：分级处理 —— `max → float` 这一步**不丢任何东西**，
    所以不看焦点；`float/dock → 关闭` 会丢未应用的编辑，才需要"正在输入就不关"。
    另外 naive-ui 的下拉/弹窗自己要 Esc，先查 `.n-base-select-menu / .n-popselect-menu /
    .n-dropdown-menu / .n-modal` 存在就让路。

    ⑥ **探针用 `element.click()` 点按钮不会改焦点，Esc 测试会假红**：
    `page.evaluate(() => btn.click())` 后 `document.activeElement` 还停在之前的输入框，
    `page.keyboard.press('Escape')` 打到 input 上 → 被守卫挡掉 → 判"Esc 不生效"。
    正解：涉及焦点的交互一律用**真实鼠标**（先取 `getBoundingClientRect` 再 `page.mouse.click`）。
    同理，`window.dispatchEvent(new KeyboardEvent(...))` 的 target 是 window，
    能绕开守卫 —— 可用作"逻辑是否存在"的对照实验，但不能替代真实按键。

    ⑦ **形态记忆会把"临时全屏"变成"下次打开还是全屏"**：`remember()` 存了 `mode`，
    用户为拖一下画布点了全屏、关掉，下次打开又是全屏 —— 正是他抱怨的体验。
    正解：`mode === 'max'` 时存 `'float'`（全屏只是临时手段，不入默认）。

    ⑧ **探针自建的文章要自己删**：`idsBefore` 记下跑之前的文章列表，`finally` 里把
    新增的 `DELETE /articles/{id}?hard=true`。否则每跑一次探针就往废稿区堆一篇。

## 2026-10-30 · P1-a（工具条单行 / 锚点插入 / 方向键）

    ① **"画布上下太短"的真凶是工具栏折行，不是工具栏太宽**：
    格式工具栏 24 个按钮 + `flex-wrap: wrap` + 容器限 640px → 折成 **2 行、70px 高**，
    直接吃掉 70px 画布（≈4-5 行正文）。改法：`nowrap !important` + 固定 32px +
    不常用进「⋯」下拉（24 → 18 常显）。样式注释里写死"想加按钮请挪进⋯"防回归。
    通则：**任何 toolbar 先量"实际高度/行数"再决定方案**，别凭感觉说"太窄"。

    ② **用 `Set(children.map(top)).size` 数"行数"是错的**：
    `flex-wrap: nowrap` 时所有元素在同一行，但垂直居中/基线对齐会让它们 top 不同
    （实测 spread ≈ 2px，Set 却给出 3）。正解：`max(top) - min(top) <= 6px` 判"同一行"。
    探针里"判行数"这种几何断言一定要先用实测值校准判据。

    ③ **`insertEmptyBlockByPath` 早就有"精确位置插入"的能力，只是内容写死为空行**：
    参数化成 `insertBlockByPath(data, path, {before})` 后，工具条/画布插入点/组件库都能
    往"某个积木前/后"插。通则：**加新能力前先 grep 同名能力的空行/空壳版本**，
    往往不是"从零写"，而是"把写死的参数化"。

    ④ **消息提示（n-message）是队列显示，duration 2200ms**：
    断言"第二次不重复提示"时要等上一条消失（≥2500ms），并且只看最后一条 ——
    否则 `.n-message__content` 里同时有旧的和新的，判据会误判。

    ⑤ **方向键直移要"一次性提示"**：用户没用过方向键，第一次按下移动了积木会懵。
    用 `localStorage('cs_arrow_tip_shown')` 只提示一次，且提示里给出
    "滚动页面请用滚轮 · 可在设置里关闭"两条出路。

## 2026-10-30 · 蓝框穿透工具栏 + 撤销跳顶（两条用户实测反馈的根因）

    ① **同一个 overlay 两处定位模式不一致 = 一瞬穿帮**：`selectSection()` 用
    `placeOverlay(..., 'fixed')`（视口坐标），而 200ms 定时器/滚动回调用
    `placeOverlay(..., 'absolute')`（滚动容器内坐标）。fixed 不受滚动容器 overflow 裁剪
    且 z-index 9996 > 工具栏 → 点选那一瞬蓝框（含「已选中」标签 top:-18px）画到工具栏上，
    定时器一到又改回 absolute 被裁回去 —— 用户看到"穿透一下然后消失"。
    **设计意图本来写在注释里**（"蓝框放进编辑器滚动容器内…不穿透工具栏/面板"），
    fixed 是后来为右键菜单 z-index 场景加的、直接违反了它。
    通则：**一个元素的定位模式必须全仓唯一**；改 select/click 路径的定位时先 grep
    `placeOverlay(` 的所有调用点核对 mode 参数。

    ② **撤销跳回顶部是双重作用**：`undo()` 的 `setContent(整页HTML)` 会把滚动容器内容
    瞬间清空 → scrollTop 被浏览器钳到 0；随后 `clearSelection()` 里的 `focus()` 又把
    光标（文档开头）滚进视图。正解：`captureScroll()` → setContent → `restoreScroll()`，
    且**同步恢复一次 + rAF 再恢复一次**（focus/scrollIntoView 的滚动可能发生在渲染提交后）。
    Tiptap 分支的 `chain().focus().undo()` 同理要包一层。

    ③ **`querySelectorAll('div').find(含 ProseMirror && overflow:auto)` 会找到"假宿主"**：
    页面里有另一个 div 同样包含 .ProseMirror、同样 overflow:auto，但 sh==ch（内容不溢出），
    文档序更靠前 → find() 先命中它 → scrollTop 恒 0 → "撤销前后都没动"假绿。
    正解：**walk-up**（从 .ProseMirror 向上找第一个 auto/scroll 祖先）——
    这正是产品 overlayHost / scrollKeep.captureScroll 的算法，探针必须与产品同源。

    ④ **数"蓝色像素"判穿透时容差不能太松**：LCD 次像素渲染的文字边缘色
    `rgb(51,125,194)` 落在 ±45 的"蓝色"判定里（实测 18 个像素，全是工具栏文字笔画边缘），
    造成假红。`#1a73e8` 实心填充/描边是精确值，容差 ±22 就够，且能把文字边缘色排除。
    通则：**做颜色断言前先取一张样本图看"噪声像素"的实际值**，别拍脑袋定容差。

    ⑤ **探针"什么都没做也过"的假绿要在断言层堵**：U1 只比对 scrollTop 会因为
    "Ctrl+Z 根本没撤销任何东西"而恒真。补一条 U1.0（撤销后顶层积木 -1）证明撤销真的发生。
    任何"操作后状态不变"类断言，都要配一条"操作确实生效"的断言。

## 2026-10-31 · 「外壳不转、内容转」实证坑（第 31 批）

背景：用户拍板旋转/缩放**只作用于内容**，容器外壳永远正、只做高度自适应。为此把
`box.tf` 的 transform 从 `section` 挪到内容层 `.sg-view`。以下 6 条都是实测踩出来的。

1. **嵌套积木没有 NodeView**：顶层走 `SectionNodeView.vue`，**嵌套是字符串**（`serializeSectionDataWithPath`）。
   只改 NodeView → 嵌套块纹丝不动。渲染口径必须写在 `sectionTree.js`（`tfValues` / `tfInnerStyle` / `pickLayoutCss`）
   两边共用；否则顶层与嵌套必然漂移。

2. **`.sg-view` 是 `display:contents`**：给它写 `transform` 完全无效（不生成盒子）。
   变法：`.sg-tf > .sg-view { display:block }` + 内联 transform。但容器一变真实盒子，
   原来的 `display:flex/gap` 就只作用在这一层了 → **布局声明必须搬到内容层**，
   否则两栏竖着堆、栏宽挤到 33px（实测）。顶层 `tfInnerStyle(data)` 少传 `children`
   会误判成"叶块"走 `fit-content` 分支，症状同上。

3. **外壳自适应高度不能"量了就用"**：外壳是 flex 容器、内容层是它的子项（默认 `stretch`）
   → `wrap.getBoundingClientRect().height` 量到的是**上一次写进 section 的高度** → 自锁在首帧 4px。
   正解：`sec.style.height='auto'` → 量 → 同任务内写回（不会闪，因为中间没有 paint）。

4. **手柄方向别沿用旧投影**：旧代码因为"框跟着积木转"，要把屏幕位移投影到本地轴（`toLocalDelta`）。
   现在手柄画在正的外框上，**再投影一次就等于拖不动/斜着走**。判定用 `readTransform(el)`（读 inline，
   外壳被 CSS `!important` 压掉视觉但不影响读值）——它仍代表"这块有没有变换"。

5. **缩放不能给叶块按比例改盒宽**：604 宽的列里放 120 的图，按 1.37 放大盒宽 → 827，直接出界。
   规则：**有子 section 的容器**才写 `box.w`（布局真的变大）；叶块只写 `tf.scale`（视觉缩放）。

6. **`syncBoxToDom` 只写 `data-box`，不覆盖 `style`**：样式归 Vue 独占，所以往 NodeView 里加样式
   不会被 store 冲掉；反过来，想靠 store 改样式也改不动（这条解释了很多"为什么改了没生效"）。

配套边界保险：`stores/editor.js` 的 `scheduleTopClamp(path)`（仅带 tf 的块、rAF 后量、越上边界用 `mt` 下移）；
左右回弹靠拖拽里的 `rx` 上限 `(boardW-6)/w0`。探针 `_e2e_shell_tf` 19/0 全覆盖。

## 2026-10-31 · 选中框穿透浮层（**第 4 次复发**，这次定成阶梯）

症状：蓝框从 `正文 › 容器` 面包屑里穿出来（截图），挡字又挡点击。历史上还穿过顶部工具栏、弹过弹窗。

根因一直是同一个：**蓝框 z-index 被设成 9996 这种"接近最高"的值**，而浮层各自写自己的 z
（面包屑 50、工具条下拉 60、尺寸浮层 9997、菜单 99997…），只要比 9996 小就被穿。

**定死的阶梯（`views/Editor.vue` onCreate 注释同步）**：
```
画布内容（自由块 box.free.z 一般 ≤100）
  < 选中框 500 · 虚线内框 490
  < 画布内浮层 600（drill 面包屑）
  < 顶部工具条下拉 900
  < 尺寸浮层 9997 / 菜单 99997 / 弹窗 99990+
```
规则：**蓝框只允许压住白纸内容**；任何浮层、面板、边框都必须比它高。
⚠️ 改蓝框 z 时**两处一起改**：`onCreate` 里的 `overlay.style.cssText` 和 `utils/overlayPlace.js`
里 `placeOverlay/placeInnerFrame` 每次重写的 `z-index`（后者是权威写入方，只改一处会被它覆盖回去——本轮就踩了）。

探针：`_e2e_overlay_layer` 9/0（z 比较 + 面包屑区域截图数蓝像素：修前 212 → 修后 14；
同时断言白纸内容区蓝框仍在，防止"为了不穿透把框压到内容下面"这种反向错误）。

## 2026-10-31 · 格式工具栏：从"单行 32px"改回"两行不裁切"

2026-10-30 的需求是"单行、32px、溢出丢进「⋯」"，为了给画布让 38px。代价：
640px 宽根本塞不下（B/I/U + H1/H2 + 列表/引用 + 撤销/重做 + 作用于/选中外层/复制/↑↓/＋上下/尺寸/删除/更多），
`overflow:hidden` 把右边直接切掉、**又没有滚动条** → 用户根本点不到被切走的按钮（2026-10-31 截图投诉）。
改回：`.tf-bar { flex-wrap: wrap; min-height: 64px; align-content: center; overflow: visible }`。

⚠️ 两个必须同时满足的约束（改这条工具栏前先读）：
1. **高度必须恒定**（`min-height:64`）。历史坑（2026-10-21 D6/D8/D9/D11）：工具栏 1 行↔2 行切换会让
   画布整体上下移 32px，**首次点击时内容在指针底下移位 → mouseup 落到相邻积木**，选中/蓝框/快捷键全错位。
   所以"选中积木才出现的浮条"必须是**占位隐藏**而不是 `v-if`。
2. **未选中时那条浮条不能占宽**。它 `visibility:hidden` 但仍有 414px 宽 → 把「⋯」挤到第二行，
   工具栏看着像漏了一行。解法：`.ctx-bar.ctx-off { position:absolute; left:-99999px }`
   （留在 DOM 里，探针/尺寸面板照常可用，但不参与排版）。
   探针统计"按钮是否出框"时要 `.filter(b => !b.closest('.ctx-off'))`，否则那 8 个被挪走的按钮会算成被裁。

探针 `_e2e_p1_toolbar` T1 已按新口径重写（15/0）：高 32~80 / 行数 ≤2 / wrap / 0 个按钮出框 / scrollHeight==clientHeight。

## 2026-10-31 · 负边距把块推出白纸 / 双框糊成一条 / 悬停阴影叠层

**① 悬浮框"一层层阴影"**：`.ProseMirror section:hover { box-shadow }` 看着无害，但 hover 子元素
等于 hover 所有祖先 → 嵌套几层就同时亮几层。**别用 :hover 给 section 加视觉提示**，
要提示就挂在"当前选中/当前层"这类显式状态上。已整条删掉。

**② 负外边距 = 出了白纸**。拖拽"保中心"的公式 `ml = bb.ml - dw/2`：
- 放大时 dw>0 → ml 变负 → 块被往左拽，左边缘跑到纸外（用户截图正是这个，数据里留下 `ml=-52`）；
- 缩小时若基线取的是"贴墨迹的框宽"（302）却写进**盒宽**，dw 会算错，同样出负值。
修法三条一起上：拖拽里 `Math.max(0, ml/mr/mt/mb)`；宽度夹到 `parentContentWidth()`（顶层=白板 604）；
`boxToCss` 里 **`mg()` 把负外边距一律当 0 输出**（历史文章不用改数据也能正回来）。
⚠️ 别顺手把"贴墨迹的框宽"当盒宽写：探针 N5 断言 `box.w = 墨迹宽 + 40`，改口径会红。

**③ 双框必须留白**：内框贴内容（`contentAabb`），外框若等于同名尺子就会**跟内框重合**、看着像一条双线。
`FRAME_PAD = 12`（`utils/overlayPlace.js` 导出）：外框 = 内容外接矩形四边各 +12；
叶块的 `fitH` 也 +24，盒子才包得住外框。探针 `_e2e_bounds` D1/D2 锁"每边 8~20px"。

## 2026-10-31 · 「放大过的容器里一转就全没了」= 固定高度 × 整块隐藏规则

**症状**（用户）：两栏布局放大过，再转其中一栏 → 两栏内容一起消失、旋转中心跑到角落、怎么转都不回来。

**根因链**（三层叠加，缺一条都复现不出来）：
1. 拖手柄放大容器 → 写下 `box.h`（高度被钉死）；
2. 转其中一栏 → 该栏的 `fitH` 变大（旋转外接框高），**必然超过**容器的固定高度；
3. `syncFitHide()` 的 PS 式规则：`box.h` 且 `scrollHeight > clientHeight + 1` → 加 `.sg-fit-hide`
   → `.sg-fit-hide > * { display:none !important }` → **所有子元素 display:none**。
   于是子元素 `getBoundingClientRect()` 全 0（父级的 `.sg-view` 也变 0×0），
   而 `transform-origin:center` 是相对内容层的盒子算的 → 盒子塌了 → 旋转中心跑到左上角 → "整个都飞了"。

**修法（两处，都得改）**：
① `sectionTree.mergeBoxStyle`：**直接子积木里只要有 `tf`（rotate/scale），这个容器就不吃 `box.h`**
   （`{...box, h: null}` 交给内容）→ 外部大积木自动长高 = 用户要的"外壳自适应"；
② `Editor.syncFitHide`：`el.querySelector('.sg-tf')` 命中就 `return`（豁免整块隐藏），否则上面那条会被它再盖回去。

**教训**：`display:none` 会让 `getBoundingClientRect()` 返回全 0 —— 看到"元素高度 0 但有 inline height"
先去查祖先是不是被隐藏了（`offsetParent === null` 是更快的判据）。本次就是靠 `offsetParent:"none"` 一击定位。

## 2026-10-31 · 「一加角度内容就没了，点 ± 才闪一下」= 盒子只往下长、外接框上半截出画布

**症状**：右面板把角度打到 90°，内容（文字/图）突然不见；点「+ / −」时闪一下又没了；
消失的瞬间能瞄到内容在**盒子中心**附近。

**根因**：旋转是绕**内容层自己的中心**（`transform-origin:center`），外接框相对布局盒**上下各伸出一截**；
而外壳高度是"从上往下长"的（`fitTfHeights` 只改 height，不改 top）。
→ 上半截被顶到盒子上方；`.ProseMirror` 是滚动容器会裁切 → 看起来"内容消失"。
角度越大越明显（90° 时伸出最多），所以像"一加角度就没了"。

**修法**：内容层加垂直补偿 `--sg-dy = (外接高 − 布局高)/2`，写进 `transform` 最左边：
`transform: translateY(var(--sg-dy,0px)) rotate(θ) scale(sx,sy)`。
- 用 transform 里的 `translateY` 而不是 `translate` 属性 / `margin-top`：前者不参与布局（不会和"量高度"自激），
  又能被 Vue 的 `:style` 统一管理（撤销旋转时自动归零，不留脏值）。
- `--sg-dy` 由 `Editor.fitTfHeights()` 每帧按实测值写（`getBoundingClientRect().height` 是外接高，`offsetHeight` 是布局高）。
- `tfInnerStyle` 里必须同时输出 `--sg-dy:0px` 兜底，否则首次渲染没有变量。

**副作用（可接受）**：缩放时盒子向下长、内容在新盒子里居中 → 内容中心会下移约"增长量的一半"（实测 9px）。
横向不动。探针 `_e2e_shell_tf` S4.2 已按此放宽（dx ≤3、dy ≤14）。

探针：`_e2e_bounds` R1~R4（转 90° 且钉宽 140：文字仍在、不越盒子上/下界、不跑出白纸）。

## 2026-10-31 · 「缩小过再转就没了」= 整块隐藏规则漏判"自己"

**症状**（用户）：外层容器放大过 → 把某一栏拖手柄**缩小**（写死 w/h）→ 再旋转这一栏 → 内容直接没了。

**根因**：`syncFitHide()` 的豁免条件是 `el.querySelector('.sg-tf')` —— `querySelector` **只查后代**，
而被旋转的恰恰是**元素自己**（`<section class="sg-tf" data-box="{h:53,…}">`）。
于是自己满足"固定高 + 内容超出" → 加 `.sg-fit-hide` → `> * {display:none}` → 内容全没。
实测 dump 一眼看到 `cls: "sg-tf sg-fit-hide"`、`txtH: 0`。

**修法两条**：
1. `syncFitHide`：`if (el.classList.contains('sg-tf') || el.querySelector('.sg-tf')) return`（**别只查后代**）；
2. `mergeBoxStyle`：**自己带 tf 也不吃 `box.h`**（之前只处理了"子积木带 tf"的情况）；
3. `fitTfHeights` 里同理：`sec.classList.contains('sg-tf')` 时不把 `b.h` 当固定高（否则那条 `continue` 会跳过补偿）。

**通则**：写"有没有某类后代/自身"的判断时，`querySelector` 永远不含自身 —— 这类守卫要写成
`el.matches(...) || el.querySelector(...)`。本项目已经在 `.sg-tf`、`.sg-fit-hide`、`data-drill-*` 三处踩过同款。

## 2026-10-31 · 「旋转后大框特别大、很空」= 框取了 604 外壳而非内容外接矩形（用户问题①）

**症状**（用户）：给最外层容器加角度后，选中它的蓝色大框被撑到纸宽 604px、周围一大圈空白，整个画面显得特别空。

**根因**：`overlayPlace.placeOverlay` 对「带变换的容器」用的是 `el.getBoundingClientRect()`（外壳布局盒）。外壳是通栏 604 宽、又不转，
所以框永远 604 —— 比倾斜后的两栏内容大一大圈、全是空白。

**修法两条**：
1. `mergeBoxStyle`（第 31 批之八，**修订**）：把「无条件给所有容器加 `width:max-content`」收口成
   `selfTf && cks.length>0 && !(b2 && b2.w!=null) && !/max-content/.test(out) && !baseHasFlex`。
   - 只对「有变换 + 非 flex/grid 布局 + 有子积木 + 无 box.w」生效；
   - `flex/grid` 容器一旦吃 `max-content`，`flex:1` 子项会被压到内容宽、整栏塌缩（两栏变 200px 一条，正是 shell_tf 里塌成 `[32,32]` 的元凶），所以这类容器**永远不吃** `max-content`；
   - 它们的「大框」改由下面第 2 条在 `.sg-view` 旋转外接矩形上解决，不动布局。
2. `placeOverlay`：旋转**容器**的外框改为框住「内容层 `.sg-view` 的旋转外接矩形」
   （`el.querySelector(':scope > .sg-view').getBoundingClientRect()`），而非 604 外壳；
   叶块仍走 `contentAabb` 贴墨迹。外壳只做高度自适应、宽度交给内容，框就只认 `.sg-view` 实际渲染出来的外接矩形。

**探针**：`_e2e_bounds` D1/D2（双框留白均匀、外框比内框大一圈）、`_e2e_rotate_tight` R2（框≈内容外接矩形≈243，不是整格 524）、`_e2e_container_rotate` 整组。

## 2026-10-31 · 「往外拉手柄内容物被拉扁」= 旋转容器拖拽走了整体 scale（用户问题②）

**症状**（用户）：旋转后的容器/积木，拖外框手柄往外拉，内容物应该被**拉长**，实际被**拉扁**（失真变形）。

**根因**：拖拽 `onMove` 把旋转块的拖拽统一走了「整体 scale」（写 `box.tf.scale`）。对一个有文字的**容器**来说，
scale 会把整块字一起拉成非自然比例 = 拉扁；而且容器本应按新宽让子积木重排（才是"拉长"），scale 做不到。

**修法**（`Editor.vue` 拖拽 `onMove` 拆两条路）：
1. **容器（含子积木）/ 纯文字叶子 → RESIZE**：写真实 `box.w/h`，`buildResizePatch(w,hh)` 与旧 resize 分支口径一致，
   内容按新宽重排 = 拉长（不失真）。`isMedia` 用 `targetEl.querySelector('img,svg,video,canvas')` 判定，**不含**则走这条路。
2. **叶子图片/媒体 → SCALE**：写 `box.tf.scale`（拖大=放大，符合直觉；叶子无子积木不牵扯重排）。
   预览时直接把 `scale` 叠到 `.sg-view` 的 transform 上，`clearPreview` 会还原。

**关键**：屏幕位移要先 `toLocalDelta(tf, dx, dy)`（= `R(-θ)·S` 逆变换）投影到积木**本地位移**，再除回 `scale` 得到"未变换本地位移"用于 resize。
逆变换矩阵见 `overlayPlace.toLocalDelta` 注释。

**探针**：
- `_e2e_transform` T9.1（旋转**容器**拖 e 手柄向下 = `box.w` 增大、且 `scale.x≈1` 无失真）；
- `_e2e_shell_tf` S4（叶子**图片**块拖右手柄 = 内容真的变大、`box.tf.scale` 写进文档，且横向中心基本不动）。

**⚠️ 探针几何坑（T9 / 旋转块拖拽类）**：90° 旋转时积木「本地 x 轴 = 屏幕 y 轴」。此时拖 `e` 手柄**向右**（屏幕 +x）投影后本地 x 位移≈0 —— 是几何死区，拉不动宽。
要测"拉宽"得拖 `e` 手柄**向下**（屏幕 +y = 本地 x）。同理 `n/s` 手柄在 90° 下管的是另一维度。
改这类探针别再用「向右拖 e」当拉宽信号，否则 T9.1 永远测不到 resize（旧版 `scale.x>1` 的写法在 90° 东拖下也恒为 1，是坏断言）。

**附：P4 叶块旋转中心 ≠ 盒中心（by-design，不是回归）**：`_e2e_bounds` P4 原本断言"内容层中心 ≈ 栏目盒中心"。
但叶块 `.sg-view` 是 `fit-content`（左对齐时内容贴盒左），旋转后内容层中心本就不在盒中心——这正是"贴内容宽、不占满空带子"（修问题①的根基），
不能为了对齐中心改回 `width:100%`（那会复活问题①的大框）。所以 P4 已改为只锁「旋转不把内容甩出盒子」（内容层中心落在栏目盒四边内）。

## 2026-10-31 · 「带图容器」也被判成媒体走 scale（问题②修复的漏网隐患）

**症状**：问题②按"容器 RESIZE / 叶子媒体 SCALE"分流修好后，**容器里只要嵌了一张图**，拖手柄时整块容器又会被拉扁
（回到 scale 老路），用户的抱怨复现——只是触发条件从"任意容器"缩到"带图容器"，所以第一次没暴露。

**根因**：拖拽 `onMove` 里判"是否走 SCALE"用的是
`isMedia = !!targetEl.querySelector('img,svg,video,canvas')`。`querySelector` **查全部后代**——
容器内嵌的图片一样命中，于是"有子积木的容器"被误判成"叶子媒体"走了 scale 分支。

**修法**：先用「有没有子积木」把容器排掉，只有**叶子媒体**（无子积木且含 img/svg/video/canvas）才 SCALE：
```js
const hasChildBlock = !!(targetEl.querySelector && targetEl.querySelector('section'))
const isMedia = !hasChildBlock && !!(targetEl.querySelector && targetEl.querySelector('img,svg,video,canvas'))
```
与 `placeOverlay` 里 `isContainer = !!el.querySelector('section')` 的口径保持一致。

**探针**：`_e2e_container_img.mjs`（新增）——两栏容器 + 右栏嵌图，钉宽 300 + 转 20° → 拖 e 手柄向右 →
断言 `offW` 变大且 `scale.x≈1`。有牙齿：旧 bug 下 SCALE 分支只写 `tf.scale`、绝不改 `box.w/offW`，两条断言必红。

**通则**：用 `querySelector('媒体标签')` 判断"这是不是一块图"时，**它命中所有后代**，容器会中枪。
判"是不是叶子媒体"必须叠加"无子积木"（`!el.querySelector('section')`）。同理凡是 `querySelector(后代选择器)`
拿来做类型判定的，先想清楚"容器会不会也命中"——本项目已在 `.sg-tf`（不含自身）、带图容器（含后代媒体）两处栽在同款"选择器范围"上。

## 2026-11-02 · 「旋转后缩放一点不好用」= 把带手柄的框改成了轴对齐正框（推翻自家契约的回正）

**用户报**：修完问题①（框大而空）后，旋转块的缩放"一点都不好使了"。

**调研（Figma / Fabric.js / Photoshop / 秀米的共同模型）**：
- 带缩放手柄的**操作框必须跟着内容一起旋转**——它是操作坐标系，拖手柄 = 沿内容**本地轴**缩放（Fabric.js
  源码即 `oCoords` 按对象矩阵 `R(θ)·S` 算控制点、`scaleX/scaleY` 作用在本地轴）。
- **轴对齐外接框（AABB）只作"占位参考"，从不挂手柄**。
- 我们代码里本来就写着这条契约（Editor.vue 双框注释：「实线框=变换框，跟着积木转……**否则手柄方向感就废了**；
  虚线框=占位框，永远方正」；git 6b4c323 的 placeOverlay 就是斜框实现）。

**我上一轮犯的错**：修"框大而空"时把**带手柄的实线框**改成了轴对齐 AABB。后果：
- 90° 时 e/w 侧手柄的屏幕位移投影到本地轴 = 0 → **四个侧手柄全是死柄，拖了没反应**；
- 45° 时正框 = 斜内容的正方形外接 → **四角大片空白，"大而空"以更糟的形态复发**；
- 手柄在正框边、内容却是斜的 → 方向感完全错位。
教训：**修 A 问题时别推翻自己已验证的核心契约**。"框大而空"的正解是"框贴内容"，不是"框摆正"。

**回正方案（2026-11-02，探针 95/0 全绿）**：
1. `overlayPlace.js` 新增 `tfOf(el)`（先读 `.sg-view` 行内 transform，回退外壳——外壳上是 CSS 中和的死值）
   与 `visualBox(el)`（= 内容层 offsetW/H × |sx|,|sy|，中心取 wrap rect 中心）= Figma 式视觉本地盒。
2. `placeOverlay` 带变换分支：实线框 = `visualBox` + `rotate(deg)`，**手柄挂斜框上**；不再套 scale（已算进 w/h）。
3. `placeAabb` 回归**占位框**：外壳 rect 的轴对齐虚线框（回答"占了多少地方"），无变换时不画。
4. `frameSize` 带变换基线 = 视觉盒尺寸 → 拖多少跟多少手。
5. `tfInnerStyle` 两处关键修正：
   - 容器内容层 `flex:0 0 auto`（原 `1 1 auto` 会被 fitTfHeights 写进的外壳 AABB 高**撑胖**：
     实测 90° 两栏内容自然高 282 被撑成 556，视觉盒虚胖 → 斜框照样框空白，自激闭环）+ `align-self:flex-start`。
   - 叶块有 `box.w` 时内容层吃 `width:100%`（Figma 文本框语义：钉过宽=钉盒子，拖框边重排；
     原来无视 box.w 一律 fit-content → 旋转后拖 e "改了 box.w 内容纹丝不动"）。
6. 拖拽分流（`Editor.vue onMove`）：**角手柄与 n/s = 整体等比 scale（sx=sy 绝不拉扁）**；
   e/w = RESIZE box.w（重排=拉长）；媒体叶子=单轴 scale；未变换块 8 向全 RESIZE（行为与第 19~21 批完全一致）。

**次生坑（都靠"复刻现场抓 WRITE"钉死，别猜）**：
- **实时基线递推**：onMove 里读 `dom.offsetWidth` 当基线 → preview 已把它改大，每个 move 事件都在新值上
  累加**累计位移** → 复利滚雪球（20° 容器拖 40px 实测一路顶到 cap 604）。铁律：**基线只在按下时取一次**
  （第 19 批注释早就写了"绝不用当前矩形递推"，又踩一遍）。
- **padding 双算**："视觉宽→壳宽"的换算在调用方做了一次，`buildResizePatch` 内部又 `+ padH` → 拖 40 涨 64。
  通则：**单位换算只许发生在一处**，其余函数只认"传入即最终值"。
- `padH0` 必须读 computed padding/border，不能拿"壳宽−内容层宽"顶替（未钉宽叶块壳被拉伸到 604，差值=空带子）。
- 叶块从"没钉宽"首次钉宽时 margin 补偿基线用**新宽自身**（margin 不动=墨迹原地）；拿被拉伸的壳宽当基线
  会算出巨大负 dw → margin 猛跳、块整体跑偏。

**探针口径翻转清单**（这批把"正框带手柄"的旧断言全部翻回"斜框带手柄"）：
transform T8.2/T8.2b/T8.4/T8.6/T10.1~T10.3、shell_tf S2.1/S2.2、rotate_tight R2/R3/R5、bounds D1/D2
（D1 允许 ≤8px 固有出格：左对齐窄栏转 20° 内容 AABB 天然比栏左缘鼓几像素，几何使然）。

**通则**：交互模型的"框"有两个身份——**操作坐标系**（必须与内容同向）与**占位参考**（必须轴对齐）。
把两者合成一个"既要正又要贴"的框，必然在某个角度失真。用户说"框大而空"时先问"框贴不贴内容"，
别动"框正不正"；用户说"不好用/没反应"时先查"手柄的轴和内容轴对不对齐"。

---

## 2026-11-02 · 图层行内按钮「hover 就显形」会吃掉"第一下点击"（点图层 = 插了个空积木）

**现象**：矩阵探针 `_e2e_hunt_matrix` H11.1/H11.2 一直红——点某行 → 行确实高亮了（H11.0 绿），
但按 `Delete`/`Backspace` 什么都不删，行列表也不变。

**抓现场**（别猜，直接看 `document.activeElement`）：
`{"ae":"BUTTON|lp-ins-btn", "activeRow":"0.1", "pmFocused":false}`

点完行之后焦点落在**行内「＋上」按钮**上 → 这一次点击被解释成"前插空行"，于是
① 多出一个空积木（空块在图层里被装饰过滤隐藏，看不出来）② 选中跟着新块跑掉
③ Delete 删的是那个隐形空块 → 看起来"删除失灵"。

**根因是几何**：面板宽 214px 时，`position:absolute; right:60px` 的「⤴/＋上/＋下」这组（宽约 90px）
**正好横跨行的点击中心**（x≈107）。而它挂在 `.lp-layer:hover` 上 —— 鼠标一进这行它就显形，
正好垫在第一下点击下面。

**修法**：`hover` → `.active`（只在**选中行**显示）。第一下永远是干净的选择；
按钮出现时是可见的，不会"看不见还被吃掉"。探针同步加 H11.0b「点行中心行数不变」。

**通则**：
1. **浮动/悬停控件不许压在容器的"默认点击目标"上**（行的中心、卡片的正文）。
   要么给它留固定位置，要么改成"选中后才出现"，要么 `pointer-events:none` 直到真有指针意图。
2. 探针断言"点击成功"要看**副作用**（行数、activeElement），不能只看高亮 class ——
   高亮可能来自 mousedown 冒泡，而真正的 click 落在了别处。

---

## 2026-11-02 · P2-3「布局模式关 = 不能嵌套」：只把 asChild 置 false 是不够的

**坑**：第一版把右半拖拽降级成 `asChild=false`（与悬停行同级）。探针 LM7 绿了
（`_dropTarget.asChild===false`），但 LM8 红：块还是进了容器。

**为什么**：`asChild:false` 的语义是"与**悬停行**同级"。悬停行本身在容器里（如左栏），
"与它同级" = 落进那个容器 —— 深度照样从 0 变 1。**"不嵌套"约束的是深度，不是 asChild 标志。**

**正解**：关模式下按**源深度**收敛落点：
- 悬停行比源深 → 上溯到"与源同深的那一级祖先"，落成它的前/后邻居（等于"贴着容器放"），`before` 强制 false；
- 悬停行比源浅 → 拒绝这次落下（`_dropTarget=null` + 文案「要拖出容器，请先开布局模式」）。

**通则**：凡是"允许/禁止某种结构变化"的闸门，判据要落在**结果的结构**上（深度、父子关系），
别落在**操作参数**上（`asChild`/`nested` 这类标志位）。参数看着对、结果照样越权。

---

## 2026-11-02 · 启动器改动必须改 `gen_launcher.ps1` 的模板，不能改生成物

`ContentStudioLauncher.ps1` 是 `gen_launcher.ps1` **生成**的（start.bat/panel.ps1/hide-console.ps1
以 base64 内嵌在模板里）。直接改生成物，下次生成就被覆盖；改模板后必须依次跑：
`gen_launcher.ps1`（重新生成 ps1）→ `build_launcher.ps1`（编译 exe）。

**调试期三个有用的事实**：
1. 直接 `& ContentStudioLauncher.ps1` 跑时，`Resolve-ExeDir` 取到的是 **powershell.exe 的目录**
   （`MainModule`），不是脚本目录 → 包校验/日志全跑偏。必须用编译后的 exe 测。
2. 单实例三层守卫（health / 命名互斥体 / 启动锁）要有可测性：加了三个**只给测试用的环境变量**
   `CS_HEALTH_URL`（换健康检查地址）、`CS_DIAG_FILE`（换日志落点）、`CS_LAUNCHER_TEST=1`
   （跳过"开浏览器/抢焦点"这类有副作用的动作）。生产不设这些变量，行为不变。
3. 互斥体要按**安装目录哈希**命名（`Global\ContentStudioLauncher_<hash>`），
   否则同一台机器上两份便携包会互相把对方当"已在运行"。

---

## 2026-11-02 · UI 状态一旦持久化，探针"重开即重置"的隐含假设就废了

给图层折叠加上 `cs_layer_folded` 记忆后，`_e2e_layers_drag_matrix` T10.1 与
`_e2e_hunt_matrix` H17 接连失败/崩溃：它们在前面的用例里折叠过容器，`page.goto` 重开文章时
**以为会回到全展开**，结果新的记忆把折叠带了过来 → 目标行根本不在 DOM 里（`row.querySelector` 空指针）。

**修法**：不是回退记忆（那是用户要的功能），而是在探针的开文章辅助函数里补一步「展开」，
让用例回到它假设的初始态：`openArticle()` 里点一次 `.lp-mini` 文案为「展开」的按钮。

**通则**：任何"把状态存到 localStorage / 后端"的改动，都要回头 grep 一遍探针对该状态的假设。
常见的三条隐含假设：①重开即重置 ②默认全展开/全选 ③首屏无偏好。持久化一上，三条全可能不成立。

---

## 2026-11-02 · `{ immediate: true }` 的 watch 在 setup 里立刻跑 → 读到后面才声明的变量就是 TDZ

**症状**：一进编辑器控制台就报 `[ScratchStudio] ReferenceError: Cannot access 'dragging' before initialization`，
每篇文章都报一次，被组件自己的 `errorCaptured` 吃掉，所以不影响使用、也就一直没被当回事。

**怎么定位**（这次没再瞎猜）：`vite build --minify false` 出一份**不压缩**的 dist，
换到 `frontend/dist` 跑一遍，控制台直接给出可读堆栈：
```
at stopDrag (Editor-xxx.js:30854:16)
at watch.immediate (Editor-xxx.js:30800:9)
```
→ 是 `StudioShell.vue` 的 `watch(() => props.visible, …, { immediate: true })`，
`visible` 默认 false → 立刻走 `else { stopDrag() }` → `stopDrag` 里 `dragging = null`，
而 `let dragging = null` 写在 watch **下面** → TDZ。

**修法**：把 `let dragging = null` 挪到 watch 之前（并在原位留注释说明为什么不能再挪回去）。

**通则**：
1. `{ immediate: true }` 的 watch 等价于"在 setup 里同步跑一次回调"，它**不能**读后面声明的 `let/const`。
   凡是 immediate watch 里调用的函数，其依赖的模块级变量都必须声明在 watch 之前。
2. 定位 TDZ 不要靠猜变量名（压缩后是 `w`/`t` 这种）：`vite build --minify false` 是最快的路，
   比开 sourcemap 还直接。用完记得 `npm run build` 还原。
3. `errorCaptured` 会"吃掉"这类渲染错误 → 页面看着正常，但每次挂载都在报错。
   验收时别只看页面有没有崩，**要看 Console**。

---

## 2026-11-02 · 「应用到文章会把两栏布局吃掉」= 不判类型就往选中的积木里写 anim

**症状**（用户原话）：先插一个两栏布局并选中它，再打开 SVG 动画工作台，点「应用到文章」，
两栏布局**整个消失**，但**图层数上还显示着两栏布局**，页面上只剩一个 SVG 图框。

**根因**：`ScratchStudio.applyNow()` 只要 `targetPath()` 能返回路径就把 `{style, anim}` 一起写进去。
选中两栏容器时路径当然有 → 那块普通容器被写上了 `anim.anim={type:'scratchboard'…}`。
数据层面 `children` 还在（所以图层树照旧显示"两栏布局"），
但渲染层 `SectionNodeView` 见 `anim.type==='scratchboard'` 就走 `scratchToSvg` 接管内容 → 两栏视图没了。

**修法**（三道闸）：
1. `isBoardPath(path)`：目标必须是 `scratchboard|scene|svgboard` 之一，否则**绝不改写**（记 `SCRATCH_APPLY_SKIP_NONBOARD`）；
2. `fallbackBoardPos()` 找一个现成画板；找不到就 `insertBoardBlock()` **在文档末尾新建一块**，
   而不是占用用户选中的那个容器；
3. `boardShellStyle()` **只补/改壳自己的属性**（width/max-width/aspect-ratio/overflow/box-sizing/position），
   用户的 padding/background/border 一律保留。

**通则**：任何"写到当前选中对象"的功能，第一件事是**校验对象类型**。
"能拿到路径" ≠ "那个路径上的东西是我该写的"。否则用户随手选中的任何容器都会成为牺牲品。

---

## 2026-11-02 · 「点击动画演完停在末状态」= 时间轴和事件触发用了同一个 `fill="freeze"`

**症状**：SVG 点击动画在文章里点一下，动画演完就停在那儿不动了；用户要的是"点完回初状态，下次还能点"。

**根因**：`compileSmil.js` 里所有 SMIL 输出（`actionToSmil` + 时间线级的 outer/outerScale/transTags）
**统一**写死 `repeatCount="1" fill="freeze"`。`freeze` 的语义就是"演完保持最后一帧"——
对自动播放的时间轴动画是对的（移动不该回弹），对点击触发就错了。

**修法**：按 `begin` 的类型分流。
`fillMode = base.type === 'event' ? 'remove' : 'freeze'`，
事件触发（`click` / `mouseenter`）→ `fill="remove"`：演完属性回基线值，
动画重新变回"未激活" → `beginElement()` 再点一次仍能从初态重播（点击重播不受影响）。

**通则**：SMIL/CSS 的"结束态"不是一种，至少两种语义：
**演完留在终点**（时间轴、一次性揭示）vs **演完还原**（可重复触发的交互）。
写编译器时要把"触发方式"一路传到最底层的标签生成，而不是在最底层写死。

---

## 2026-11-02 · 「调画板边框内容就偏出去/看不见」= 同一个高度被两套算法同时管

**症状**：SVG 画板一调边框/尺寸，里面的动画就整体偏移、跑进别的框里、甚至看不见。

两处独立成因，都要修：

1. **画板被当成"媒体叶子"走 scale**。`Editor.vue` 的拖拽分流里
   `isMedia = !hasChildBlock && querySelector('img,svg,video,canvas')` ——
   画板里天然有个 `<svg>`、又没有子积木 → 被判成媒体 → 拖手柄写的是 `tf.scale` 而不是 `box.w`。
   `scale` 绕中心缩放，框一变内容就从中心往外撑/收，视觉上正是"偏到别的框里"；
   而且宽度那条链根本没被写 → "画布调大小改不了文章里的尺寸"。
   **修法**：`isBoardTarget` 先排掉画板（`anim.type ∈ BOARD_ANIM_TYPES`），画板永远走 RESIZE 写 `box.w/h`。

2. **外壳上写 `aspect-ratio` 和内部 svg 的 `height:auto` 打架**。
   壳写 `aspect-ratio` → 高度按**整壳宽**算；svg 是 `width:100%;height:auto` → 高度按**内容盒宽**算。
   一加 padding/边框，内容盒比壳窄 → svg 按内容宽算出的高度**大于**壳按整宽算的高度 → svg 超出壳、
   被 `overflow:hidden` 裁掉。**修法**：壳上**不写** `aspect-ratio`，高度只由 svg 的 `viewBox` 决定
   （一个高度来源），并且壳加 `box-sizing:border-box`（加 padding 不会把外轮廓撑出白板 604）。

**通则**：一个盒子的高度**只能有一个来源**。`aspect-ratio` 与"子元素等比自适应"不能并存，
二选一；选后者（让内容决定高度）时，壳的 padding 必须配 `box-sizing:border-box`。

---

## 2026-11-02 · 「刷新回到文章列表」= 当前文章只在内存里，地址栏永远是 `/`

**症状**：编辑到一半按 F5，回到文章列表，得重新找那篇。

**根因**：`currentId` 是组件内的 `ref`，路由 `/` 不带任何 id；
`loadArticles()` 只认一次性入口 `?open=<id>`，用完还 `replaceState(null,'','/')` 把它擦掉。

**修法**：`syncUrlArticle(id)` 一处收口，三处调用（打开 / 新建 / 返回列表 / 删除）：
- 写 `localStorage.cs_last_article`（兜底）；
- 地址栏保持 `?open=<id>`（可刷新 / 可收藏 / 可分享）；
- 回列表/删除时两处一起清（否则刷新会把已删的文章"捡回来"）；
- `loadArticles()` 里 `?open` 优先、localStorage 次之，且**已在目标文章上就不重载**
  （自动保存每 30 秒调一次 loadArticles，不加这个判断会把正文重载一遍、把光标弄丢）。

**通则**：凡是"用户停在哪"的状态（哪篇文章、哪个页签、哪个图层），
要么进 URL（可分享/可刷新），要么进 localStorage（可恢复），**别只放内存**。

---

## 2026-11-02 · 探针也会"自伤"：三条毁掉判定的写法

这一批里探针失败 6 次，**没有一次是产品 bug**，全是探针自己写错。记下来省下一次的排查时间：

1. **拿编辑器 DOM 读 attrs**：`.ProseMirror section` 上的 `<section>` 是 **NodeView 渲染产物**，
   **不带 `data-anim` / `data-box`**（那些只在导出的 HTML 里）。读积木属性必须走
   `store.editor.state.doc.descendants(...)`。
2. **`RegExp('左右栏').test(文本)`**：容器里本来就有「左栏文字右栏文字」→ 恒真，
   判定等于没测。要么整字 `includes`，要么按结构化字段比。
3. **探针里的等号写反 / 拿整组比单个**：`copies.length === 2` 写成 `=== 2` 却期待 3；
   `a.join(',')` 去比 `'ORIG,ORIG'`，而右栏本来就是另一个词。
   **打印实际值再写期望值**，别先写期望值再猜。

另外两条环境级教训：
- **记状态的功能会打破探针"重开即重置"的假设**（上面 `cs_last_article` 就是例子）：
  `_e2e_tightframe` 的 N3 原来靠 `goto('/')` 落在列表再点「新建文章」，
  现在会恢复上次的文章、列表上根本没那个按钮 → 后面全在旧文章上量、报告出两个假 bug。
  修法：探针的 `newArticle()` 先判「在不在列表」，不在就点「← 返回」。
- **dblclick 必须走 CDP**：`page.mouse.click(x,y,{clickCount:2})` 只派发 mousedown/mouseup/click，
  **不派 dblclick**（用空白页验证过）。要真双击：CDP `Input.dispatchMouseEvent` 发
  `clickCount:1` 再发 `clickCount:2`。

**通则**：探针报错先问"我量的是不是那个东西、读的是不是权威数据源"，再怀疑产品。

---

## 2026-11-02 · 分发包会"偷偷带上开发机的记忆"（打包净化盲区）

**现象**：zips 打好、冒烟也过，但把包解压后人工过一遍，发现
`plugins\cowagent\workspace\` 里全是**开发期真实运行痕迹**：

| 文件 | 内容 |
|---|---|
| `memory\long-term\index.db` | 10 个测试会话 / 228 条消息 / 9 个知识块（8 月调试记录） |
| `scheduler\tasks.json` | **1 条启用中的定时任务**：每 150 分钟巡检 content-studio，报告追加写到 `D:/content-studio/cowagent/workspace/monitor-history.md` |
| `memory\2026-08-*.md`、`dreams\`、`.evolution_backups\` | 开发期日记、进化备份 |
| `MEMORY.md` | 开发机项目笔记（目录结构、端口清单、内部实现细节） |
| `knowledge\content-studio\package-shipping.md` | 写着"打包会带入 db 和 uploads"、"config.py 硬编码真实 API Key" 等**早已作废**的内部结论 |

危害不是"泄露密钥"（Key 扫描本来是绿的），而是：

1. **用户机上空转**：那条定时任务在用户机器上每 2.5 小时跑一次，往一个不存在的路径写文件；
2. **AI 助手"失忆得莫名其妙"**：用户首次对话时，助手脑子里已经装着别人的项目笔记；
3. **内部笔记被用户看到**：连我们自己"哪些地方偷懒"的说明都发了出去。

**根因**：`build_dist.ps1` 只净化了 `backend\`（db/settings）和 `data\`，
**从没净化过插件目录里的"运行时状态目录"**。而 cowagent 把 workspace 设计成
"用户数据目录（Configure at runtime）"，开发期跑过一次就等于有了数据。

**修法**（第 32 批）：`build_dist.ps1` 新增 `6.6/9 cowagent workspace 净化`，
白名单式保留 + 抛错式守卫：

- 保留：`AGENT.md` / `USER.md` / `BOOTSTRAP.md` / `RULE.md`（首次对话要填的骨架）、
  `skills\`（技能本体 + `skills_config.json`）、`knowledge\index.md`、
  `knowledge\content-studio\usage-guide.md`（面向用户的产品手册）；
- 移除：`memory\long-term`、`memory\.evolution_backups`、`memory\dreams`、
  `memory\YYYY-MM-DD.md`、`scheduler\tasks.json*`、`MEMORY.md`（改写为空文件）、
  `knowledge\log.md`、`knowledge\content-studio\package-shipping.md`；
- **兜底断言**：净化后若还能找到 `index.db` / `tasks.json` / `package-shipping.md`，直接 `throw` 终止打包。

**为什么敢删**：cowagent 自己会重建 —— `task_store.load_tasks()` 文件缺失返回 `{}`、
记忆表是 `CREATE TABLE IF NOT EXISTS`、`create_memory_files_if_needed()` 缺失时 `write_text("")`。
"清干净"不会导致启动失败（已实测两轮冷启动通过）。

**通则**：**"净化"要按"运行时状态目录"清，不是按文件类型清。**
凡是应用会把用户数据写进去的目录（workspace / state / user / cache / logs），
打包时都必须走白名单，而不是"我扫一下 *.db 就好"——
这次漏的 `tasks.json` 不是 db，`MEMORY.md` 也不是 db，但危害一样大。

---

## 2026-11-02 · 打包验收别只信"冒烟绿"，要"解压后再当用户用一遍"

`build_dist.ps1` 的第 8 步冒烟只验证"进程起得来 + 几个 API 通"，它**看不见箱子里的脏东西**
（上面那条就是这么漏掉的）。所以补了 `_test_release_boot.py`，做法是
**真正解压 zip → 用包内 `.venv` 冷启 → 关掉 → 再开**，共 20 项：

- A 箱子：解压完整性 / 9 件必备 / 无 db 无 uploads / 无 Key / 版本一致 / **无开发期痕迹** / 骨架保留
- B 冷启：health 200 / 首启建库（`schema_version` 表，**不是** `schema_migrations`！）/ uploads 自建 /
  首页引用的静态资源全 200 / 6 个关键 API / 无 Key 优雅拒 / 日志无 Traceback
- C 二次启动：幂等、数据不丢

**两个写探针时踩的坑**（都指向同一条通则：**先打印实际值，再写期望值**）：

1. `schema` 查了 `schema_migrations` 表 → 那是 Alembic 的命名习惯，本项目用的是
   `schema_version(version, applied_at, note)`，查错表得到 `0`，误报"迁移没跑"。
2. 无 Key 的 AI 拒绝响应是 `{"ok":false,"text":"请先配置 API Key…"}`，
   **字段名是 `text` 不是 `error`**。按 `error` 判定会误报"没有优雅拒绝"。

**通则**：**冒烟绿 ≠ 能交付**。冒烟证的是"起得来"，交付证的是"里面没别人的东西、用户点得动"。
箱子级验收必须解压真跑，且断言要覆盖"不该有什么"（负向断言），不只是"该有什么"。

## 2026-11-02 · 属性面板"没有文字属性"两次修偏：真因是入口，不是内容

用户连报两次「想改文字大小，属性那块没有文字大小，只有右键能调出来」。

第一次的判断：属性组按 `propsContext` 三选一（block / image / text 各一套）→ 选积木时文字组整组消失。
修法**正确**：五组常驻（内容 / 尺寸与布局 / 外观 / 变换 / 动画），文字属性 + 图片属性都收进「内容」组。
`_e2e_content_props` 17/0 绿了 —— 但用户第二次报**一模一样的话**。

第二次才发现真因：**右栏 tab 默认是「组件」，选中积木不会切到「属性」**。
用户看到的一直是组件库，所以"属性没了"。属性做得多全都没用，用户根本没看见那一页。

**修法与代价（这条是重点）**：
- 主路径写在 `selectSection()`（用户点画布 / 点青框 = 明确要编辑它）→ `rightTab = 'props'`。
- **不能**用 `watch(activeSectionDom)` 兜底：插入组件后 store 也会设 activeSectionDom，
  watch 一触发 tab 就跳走，组件库卡片从 DOM 消失 → 用户在组件库连点两次插入，**第二次点空**
  （`_e2e_custom_component` C7/C8/C9 立刻红，实测过）。
  正确语义：**"往文章里加东西"不等于"要改刚加的东西的属性"**，插入不该抢走组件库。
- 另一条入口（双击进积木内部编辑）用 `watch(blockEditing)` 保留。

**通则**：**"功能有没有做"和"用户找不找得到"是两个 bug**。
探针如果每次都 `evaluate(() => click('.rp-vtab 属性'))` 手动切 tab，就永远测不出入口问题——
"用手把用户该走的路走一遍"才是端到端。顺带：UI 状态一持久化（`cs_rp_fold` / `cs_layer_folded` /
`rightTab` 这类），探针"重开即默认"的假设就全废，必须显式复位再断言。

## 2026-11-02 · 缩放"往外粘"的真因：flex 子项钉宽是从左起排，不是保中心

用户：「文字在右栏，放大时右边应该卡死不动、往左边长，但它还是往外粘，边界逻辑应该是负号」。

实测复现（拖 w 往左 60px）：**右边界 923 → 973（右移 50px），左边界 708 纹丝不动** —— 方向完全反了。

**根因不是负号，是布局模型**：`buildResizePatch` 里 `ml`/`mr` 同时 `-dw/2`（保中心），
而积木是 flex 子项、钉宽用 `flex: 0 0 W` —— **flex 子项从容器左端起排**，
宽度一涨，左缘钉死、右缘外推。margin 补偿救不了（flex 剩余空间分配优先，margin 会被吃掉）。
用户直觉"拖哪边哪边动"在 flex 里天然不成立。

**正解**：旋转的**叶块**拖 e/w 也走 SCALE 分支（`isRotLeaf`），`transform-origin` 钉对侧，
数学天然成立。配套两处必须同时改，否则等于白加：
1. SCALE 分支的等比比例源 `isCorner ? (rx+ry)/2 : ry` —— e/w 时 `ry` 恒为 1 → 比例永远 1 → 拖了不动。
   改成 `horiz ? rx : ry`。
2. 断言要跟着语义翻：旧 `_e2e_shell_tf` S4.2 要求"横向中心不动（保中心）"，
   那正是用户抱怨的行为。改成"左缘钉住 + 中心朝拖动方向移动"。

**保留 RESIZE 的两类**：未变换块（8 向，重排语义用户要的）、旋转**容器**（内含子积木，缩放会拉扁字）。

**通则**：**"算的是锚定、画的是中心"这类错位，一定要拿"对侧边界的屏幕坐标"验**，
不能验中心（保中心也会让块变大，看起来"对了"）。还有：改缩放语义要同步翻断言，
旧断言护着旧行为，会把你打回原形。

---

## 第 38 批（2026-11-03）· AI 总调度面板的三类"看起来有、实际不通"

用户问"AI 调度面板怎么没有，这个我记得也是一个比较大的问题来着"。
面板本身是在的（`设置 → AI 模型`，`_e2e_model_panel` 33/33 全绿），
但顺着这条线查出**三个真问题**，都属于同一类：**界面在、链路断、而且断得很安静**。

### ① `tpl_block` 残留 → 文章生成接口从 v2.0 起每次必 500

第 29 批下线模板库时，`ArticleRequest.template_id` 删了，但 `ai_generate_article`
里 `if tpl_block:` 两行没跟着删。`git log -S tpl_block` 显示它 **从 v2.0 首个提交就在**，
之后没人碰过 —— 意味着**这条主流路径一直在 500**，只是没人从这条路走过。
实测：`POST /api/ai/generate-article` → `NameError: name 'tpl_block' is not defined` → HTTP 500。

**修法**：删掉那两行，并留注释写明"模板能力已改为风格画像，不要再加回来"。

**通则（这是第二次栽在同一处）**：删功能时 **grep 的是字段名，漏的是变量名**。
下线一个能力要搜三样：请求模型里的字段、前端传参、**以及用该字段拼出来的中间变量**。
更省事的做法：删完用 AST 扫一遍"读了但没定义的名字"（见 ③ 的脚本思路）。

### ② `mask_matches` 未导入 → 面板改 Key 保存必 500（用户历史上的"保存失败"）

`routes/ai_config.py` 顶部只有 `from routes.settings import _mask`，
但 `patch_model` / `verify_model` 都调 `mask_matches(...)`。
掩码判等是"前端回传掩码时不覆盖真 Key"的唯一防线 —— 这道防线一崩，
**凡是编辑已有模型（只要 PATCH 里带 api_key）就 500**。

实测：`PATCH /api/ai-config/models/{id} {"api_key":"sk-t****abcd"}` → `NameError: mask_matches` → 500。

**修法**：`from routes.settings import _mask, mask_matches`。

**通则**：这类错误**编译器不报、启动不报、只有走到那条分支才炸**。
探针必须覆盖"编辑已存在对象并回传掩码"这条路径，光测"新建 + 删除"测不出来。

### ③ 配置类提示被当正文 → 最隐蔽的一种"静默失败"

`AiService.chat_deepseek()` 找不到模型/Key 时 **return 一句 `"[未配置…]"` 字符串**，
而不是抛异常。于是：
- `generate-article` 把这句话当文章返回 → 前端 `node.data.article = "[未配置…]"` → **编辑器里出现一篇假文章**；
- `revise-article` / `analyze-theme` / `generate-prompt` 同样。
用户看到的是"生成成功但内容是乱码"，而不是"去配置模型"——直接违反"绝不静默失败"铁律。

**修法**：`routes/ai.py` 加 `_is_config_notice()` + `_notice_text()` + `_notice_error()`，
在所有**文本结果出口**判别前缀（`[未配置` / `[请先配置` / `[云端生图未配置` …），命中就改返回 `{"error": ...}`，
前端 `if (data.error) throw` 已有，节点会显示红字。

**两个坑**：
1. **别用 `text.strip("[]")` 去剥方括号**：`strip` 只剥**首尾字符**，而 `"[A] B"` 的 `]` 在中间，
   结果是 `"A] B"` —— 半截方括号（本次实测真的出现了）。要用 `partition("]")` 重组。
2. 判别要**按已知前缀白名单**，不能用"以 [ 开头且以 ] 结尾"——正常内容也可能长这样。

### ④ 引导文案指向已下线的页签 → 用户"找不到面板"的直接原因

同一句话在 10 个地方写的是 `设置 → AI 接口` / `设置 → 云端AI模型`，
而设置页第 29 批已改成三个 tab：`AI 模型 / 生图后端 / 更新与备份`。
**用户照着提示去找，永远找不到** —— 这正是"AI 调度面板怎么没有"的心理来源。

**修法**：全部统一为 `设置 →「AI 模型」`（绑定的再说「功能绑定」）。
**通则**：**改页签名字 = 改一处 UI + 全仓改文案**。grep 旧名字（含缩写、空格变体）再收工；
否则用户按提示找不到入口，会被当成"功能没做"。

### 新增探针 `_e2e_ai_notice.mjs`（20/0）

分三层验，不只验接口：
- A 接口层：五个文本接口都不 5xx、都不把提示当正文、文案无半截括号、指向真实页签；
- B 面板层：新建 → **回传掩码 PATCH**（曾必 500）→ 真 Key 未被覆盖 → 删除清理；
- C 界面层：点「▶ 执行全部」→ 节点 `.wf-err` **真的出现红字**、页面无 `[未配置…]` 假正文。

C 层一开始写错了：去节点卡片里找"运行"按钮 —— 节点上根本没有单跑按钮，
只有顶栏「▶ 执行全部」。**探针点错位置得到的 FAIL，比不写探针更危险**（会掩盖真 bug 或伪造 bug）。

## 第 39 批（2026-11-03 夜）· 几何"根治"里挖出来的五种假象

这一批要清的是两件旧账：**nestedFit 14 条规则只落 8 条**、**旋转块 `--sg-dy` 靠事后补偿**。
真动手才发现：账面上"已实现"的部分，有三处根本在空转；而唯一证明它没问题的探针，
**自己也在空转**。

### ① 探针在"就地编辑态"里空转 —— 27 条全绿，一条都没测

`_e2e_rot_settle.mjs` 第一版读几何用的是：

```js
const v = el.querySelector(':scope > .sg-view') || el   // ← 这个 || 兜底是元凶
const rv = v.getBoundingClientRect()
const off = (rv.top + rv.height/2) - (rs.top + rs.height/2)
```

**问题**：`insertBlockByPath` 插"短文本"时，store 会 `dispatchEvent('dblclick')` 让积木
**自动进就地编辑态**。此时 DOM 是 `<section class="sg-block sg-block-editing"><div class="sg-edit">`，
**根本没有 `.sg-view`** → 兜底成 `el` → `rv === rs` → `centerOff` 恒 0、`--sg-dy` 恒空
→ S1.1~S1.10 十条"垂直居中"断言**全部恒真**。它和"积木真的居中"长得一模一样。

**为什么危险**：这类探针给人"这块有 27 条保护"的错觉，实际上是 27 条 `assert(true)`。
后来真把 `.sg-view` 拿回来测，第一轮就抓到 §④ 的壳高残留。

**通则**：
- 探针里**任何 `X || fallbackEl` 的兜底都要在断言里显式区分**——先断言"拿到的是不是我想量的那个"，
  再断言几何。本批补的 `S0.1 内容层 .sg-view 存在` 就是这道闸。
- 想避开"自动进编辑态"：插**超过 120 字**的文字，或主动 `document.activeElement.blur()`
  并等过 300ms 抢焦窗口（`saveEdit` 在窗口内的 blur 会被吞）。别指望 `Escape`——它没绑。

### ② 传导入口喂错 → 恒返回 0，"看着像规则没实现"

`clampNested(store, log, target)` 的 `fitPass` 只会**从 target 往上走**：

```js
while (el && el !== root) { const outer = outerSectionOf(el, root); ... el = outer }
```

所以拿"外层"当 target 等于第一步就没有更外层 → 立刻 `break` → 恒 0。
`_e2e_nested_rules.mjs` 第一版 R2/R4/R8/R9/R11 全都喂的外层路径：
R2/R4 因为"本来就不该改动"**侥幸绿**，R8（要求外层长大 30px）当场红。

**通则**：**"没变化"的断言必须配上"该变化时确实变了"的断言**，否则"没实现"和"没触发"分不开。
本批给每条规则都配了正反两面（R8 长大 / R2 不许长大）。

### ③ 规则 6 的真断点：写完 box 后 DOM 还没重排，上一级量到旧矩形

4 层链（300 → 280 → 260 → 900）实测：

```
clamp#1 → 1   L2 长到 900，L1/L0 不动
clamp#2 → 1   L1 长到 900
clamp#3 → 0   L0 长到 900（第三趟才传到底）
```

原因不是 `MAX_LEVELS` 卡住，而是**每趟只有第一级能算出溢出**：
`setBoxByPath` 之后 DOM 是下一个 tick 才重排（嵌套走 `v-html` 重刷），
循环里第二次 `getBoundingClientRect()` 读到的还是**改之前**的矩形。
中间那几帧用户看到的就是"里层明显撑出去了、外层框还卡在原地"。

**修法**：给 `fitPass` 加 `carried` —— 把**刚写进去的新尺寸**带着往上走：

```js
let carried = null            // 本轮刚写给"本层"的新尺寸
...
const isSelf = carried && k === el
const w = isSelf && carried.w != null ? carried.w : r.width   // 重排前用新值，不量旧的
...
el = outer; carried = newSize // 只有真长大了才带；没长就交回真量
```

改完：`clamp#1 → 3`（L2→L1→L0 一次到底），`clamp#2 → 0`（收敛）。
DOM 落地后的第二趟照旧真量一遍做校验 —— 值没变就是 0，规则 12 的"最多 2 趟"仍然成立。

**通则**：**在同一个 rAF 里连续改布局再测量，量到的永远是改之前的值**。
要么等下一帧，要么把"你刚写进去的值"自己带上去。别反复 re-measure 撞运气。

### ④ 规则 1 写负外边距 = 永远不渲染的脏数据（而且每趟再减一次）

规则 1 原文是"宽度变化时左右外边距各减 `差值/2`（保持外层中心不动）"。
但 `boxToCss()` 从第 31 批起**一律不发负边距**（`mg()` 对 `<= 0` 返回 null，负边距会把块拽出白纸）。
于是 `ml: 0 → -15 → -30 → …` 一路写进 `box`，**渲染结果和 0 完全一样**，纯脏数据。

实测：外层 300 + 内层 250 + 左右各 40 → 长大到 330，`box` 变成 `{w:330, ml:-15, mr:-15}`。

**修法**：`Math.max(0, Math.round(...))`。视觉一模一样，数据干净。

**通则**：一条"保持中心"的算法落地前，先确认**它用的那个 CSS 属性在当前渲染口径下真的会生效**。
渲染层已经禁掉的东西，写进数据只是给自己埋雷（换一套渲染口径时它会突然活过来）。

### ⑤ 旋转归零后外壳高度残留（用户会说"转回来这块变高了"）

`fitTfHeights()` 遍历的是 `querySelectorAll('section.sg-tf')` ——
**只有带变换的块才有 `.sg-tf`**。角度归零 → `tfValues()` 返回 null → 类消失
→ 这块**再也不会被遍历到** → 上一轮写进 `style.height` 的值**永远留着**。

实测：90° 时外壳 604px；转回 0° 后 `secH` 仍是 **204px**（自然高约 75px），
正文底下凭空多出一大块空白，下面的积木全被推下去。

**修法**：`tfFittedSecs` 集合记下"我亲手写过高度的壳"，每趟 `fitTfHeights` 开头先扫一遍：
已经不带 `.sg-tf`（或已脱离文档）的，`style.height = ''` 并出集合。

**通则**：**"按 class 筛选"的清理逻辑一定要有一份"我曾经改过谁"的账**。
只靠当前状态筛选，必然漏掉"状态已经变了"的那一批 —— 这类残留只在"操作回退"时才现形。

### ⑥ 属性面板改角度不触发"外壳自适应" → 观感是"转完没反应，点一下才动"

`fitTfHeights()` 住在 `Editor.vue` 的 `onCreate` 闭包里，历史上只在三处被调：
`selectSection`（点画布）、`updateOverlayOnScroll` 的 rAF（滚动/窗口变化/拖手柄）、
以及尺寸面板那条链。**属性面板直写 store 的路径一次都不经过它们。**

后果：把角度改成 30° → 外壳高度还是没转时的值、`--sg-dy` 仍是 0 →
要等用户下次点画布/滚一下才突然长高、内容下移。用户读到的就是"改了没反应"。

探针里也是同一根因：`_e2e_noslide` 的 N4 在旋转变基线和改宽之后各量一次，
中间那 8px 位移正是"这一下补上的"（8px = 叶块 `FRAME_PAD*2/2` 的垂直补偿）。

**修法**：store 加 `onAfterBoxWrite(fn)` 钩子 —— `applyBoxAtPath()` 写完之后
`requestAnimationFrame` 里回调（必须等一帧，重渲染是异步的）。Editor 在 `onCreate`
里注册 `fitTfHeights() + updateOverlayOnScroll()`，`onBeforeUnmount` 注销（防重复注册）。

**通则**：**"只在某几个入口被调用"的渲染后处理，注定会在"没走那些入口"的路径上失效。**
写这类函数时顺手问一句："还有谁会改这些数据？"——有第二个人就得有钩子，不能靠调用方自觉。

### 新增/重写探针

| 探针 | 覆盖 | 结果 |
|---|---|---|
| `_e2e_nested_rules.mjs`（新） | 规则 2/4/6/8/9/11/14 逐条断言；入口改为**从被改的那一层进** | 16/0 |
| `_e2e_rot_settle.mjs`（重写） | 连转 10 档 + 回到 10° + 归零；新增 `.sg-view` 存在性闸门、壳高归零断言 | 29/0 |
| `_e2e_hunt_nestedfit.mjs`（回归） | 规则 1/3/5/7/10 + 一步撤销 | 23/0 |
| `_e2e_hunt_dragfit.mjs`（回归） | 拖手柄后的收敛 | 14/0 |
| `_e2e_noslide.mjs`（回归） | 两栏图旋转后改父宽不滑动（顺带验出 ⑥） | 6/0 |

## 第 40 批（2026-11-03 深夜）· 用户实测报的六件事，五件是"入口/口径"不是"功能没做"

### ① 「点本地 ComfyUI 显示未配置，点开又把我踢到生图后端」

ComfyUI 在 `PROVIDERS` 里是 `kind:'image'`，却被前端按 `local:true` 归进「本地」组，
和 Ollama/LM Studio 排在一起 —— 点进去弹的是 `/v1/chat/completions` 的聊天模型表单。
用户填不出来（ComfyUI 根本没有对话接口），只能改去「生图后端」→ 观感就是"踢皮球"。

**改法**：`providerGroups` 按 `kind==='image'` 单列「本地生图引擎」；选中它就渲染一张
**就地**卡片（运行状态 / 刷新 / 打开 ComfyUI / 内嵌 `ModelPathsPanel`），不再给聊天表单。
供应商芯片的副标题也从「未配置」改成「运行中 / 未运行」——那才是这一项的真状态。

### ② 「加了模型之后，模型显示还是 0」

`listForProvider` 按 `activeProvider` 过滤，而 `save()` 之后没有把 `activeProvider`
切到"这个模型所在的供应商"。于是：模型**存进去了**（功能绑定里能看到、连接也正常），
但左栏还在原来那个供应商下过滤 → 「模型 0」、看起来像"没保存"、像"页面被刷新了"。

**改法**：`save()` 成功后 `activeProvider = saved.provider`。
**通则**：凡"列表按某个维度过滤"的界面，新建完成后必须把过滤器切到新对象所属的那一格，
否则用户得到的第一个反馈就是"没生效"。

### ③ 「正文里打的字不能调字号」（这次最实际的一个）

两个独立的坑叠在一起：

1. **面板入口**：属性栏按 `propsContext` 分组，文本有选区时是 `'text'` → 走"积木属性"分支
   → `ContentProps` 拿不到积木路径 → 弹「请先选中一个积木」。普通段落**根本没有积木**。
   改成按 `hasBlockSelection` 分支：没选中积木时，属性栏第一组就是「正文文字」，
   内嵌 `FormatPanel inline`（它本来就是面板形态），框选正文还会自动把右栏切到「属性」。
2. **字号写不进去**：`setMark('textStyle', { fontSize })` 是**静默无效**的 ——
   `@tiptap/extension-text-style` 的 `addAttributes()` 里没有 `fontSize`，多传的属性被丢弃。
   面板上选了 24、正文一动不动。改走项目自己的 `inlineStyle` mark（行距/字距/缩进都是它），
   并把 `font-size` / `font-family` 加进它的 `parseHTML` 白名单（否则复制粘贴会丢样式）。

### ④ 「拖卡片进不了容器 / SVG 画板挪不进去」

`classifyTarget` 对**顶层**积木一律 `asChild:false`（只有已嵌套的子积木能当落点），
于是两栏布局、画板这类顶层容器成了"进不去的墙"。

**改法**：顶层容器只要 `querySelector('section')` 有子积木，中间 30%~70% 落点即 `asChild:true`；
贴上下边缘仍是"插到前/后"（不影响排序）。落点提示从"一条线"换成**整个容器虚线高亮**——
只画线的话用户分不清"放进"和"排到前后"。

### ⑤ 「转 90° 后上边手柄的箭头跟边平行」

手柄画在跟着内容转的框上，但 CSS `cursor` 不会跟着 `transform` 转。块转 90° 后那条边上
显示的仍是 `ns-resize`（竖直双箭头）→ 跟边平行，看着就是错的。
浏览器不能旋转系统光标 → 按角度就近取四向之一（`cursorForHandle`，Figma 同做法）。

### ⑥ 「容器被挤成一条缝，再也拽不开」

画布拖手柄有 40×24 下限，**尺寸面板手填没有** → 写多少就是多少（0 都能写）。
补上下限；已经挤成缝的用「↺ 全部恢复自适应」复原（原本就有，只是没人找得到）。

### 探针这次也修了两条"看着绿其实没测"

- `_e2e_rot_settle` 的 `|| el` 兜底：积木进就地编辑态时没有 `.sg-view` → 拿 section 跟自己比。
- `_e2e_ai_panel_v2` 的 D2：状态带加载失败时也有一个 `.wb-st`（"状态未知"）→ 只数数量会误判通过。
  改成"数量 >1 且文案不含状态未知"。顺带发现后端被一次假 Key 调用堵住时状态带会空 → 加了重试。

## 第 41 批（2026-11-03 深夜续）· 随机拉拽压力测试（它抓到的比手点三天都多）

用户原话：「要试那种随意的拉扯…尤其是那块积木面板，随机拖、随机拽，才能测出 bug」。
于是写了 `_e2e_drag_fuzz.mjs`：搭一篇文章（两栏布局 / 图片 / 卡片 / 嵌套栏），
随机做 40 次操作（拖 8 个手柄 / 随机角度 / 拖积木本体 / 撤销），每次操作后查 6 条不变量：

| 代号 | 不变量 |
|---|---|
| I1 | 无 JS 报错 |
| I2 | 内容没被压成 0（`display:contents` 要单独判，见下） |
| I3 | 尺寸有限、不破 40×24 下限、无 NaN |
| I4 | 蓝框永远画在**当前选中块**上（错开 ≤8px，宽度差 ≤14px） |
| I5 | 不越出白纸左右界（**旋转块豁免**：宽块转 30°，AABB 必然出界） |
| I6 | 连撤到底后几何不塌 |

### 抓到的三个真 bug

**① 拖完积木本体，蓝框留在原来那块上**（`moveBlockByPath`）
`rebuildSections` 之后 Vue 会 **patch 复用** section 元素，旧的 `activeSectionDom`
仍然 `isConnected`，但它此刻代表的是"占了这个位置的**另一块**"。
`updateOverlayOnScroll` 优先信 `activeSectionDom` → 框/手柄画在别人身上。
修法：move 成功后顺手 `reanchorSelection()`（只改 path/pos 不够）。

**② 容器会一路长到比白纸还宽 —— 试过夹住，但我回退了（待你拍板）**
现象：内外层互相撑，实测外层 672px、纸只有 583px，右边的字跑到纸外看不见也点不到。
我先按「任何一层都不许比纸宽」改了两处（nestedFit 规则 1 + 拖拽 buildResizePatch），
**结果 hunt_nestedfit F2b、nested_rules R6、transform T8.4 三条当场红** ——
因为既定口径是「内层多宽就多宽，外层负责跟着长」，那条规则就是为它写的。
夹纸宽 = 否掉规则 1。**已回退**，登记为 B17 待拍板：
要么允许超纸（现状），要么超纸就自动缩回 + 提示，二者选一，不擅自改。

**③ 探针要按「合法状态」判红**：回退之后，压测里「越出白纸」这条断言也一起放宽 ——
只检**自适应宽**的块（box.w == null）；手填过宽度的块允许比纸宽。

### 探针自己踩的四个坑（都是"假红"，一个没注意就会去改好代码）

1. **`.sg-view` 是 `display:contents`**：没变换时它没有盒子，`getBoundingClientRect()` 恒 0×0
   → 判成"内容被压成 0"。必须先看 `display` 再决定量谁。
2. **旋转块的框是斜的**：实线框 `getBoundingClientRect()` 是 AABB，跟外壳（正的）不是一回事，
   拿它跟外壳比会得到"框比内容大 42px"。要比就跟**内容 AABB** 比。
3. **"选中谁"由 app 决定**：拖进容器后选中的是里面那一块（所见即所得，不是 bug）。
   拿"这一轮想拖的目标"去要求框跟着它 → 全是假红。正确口径：**框跟着当前选中块**。
4. **混用两个旋转态**：I4 用"选中块"的角度、I5 用"目标块"的几何 → 拖进容器后必然错配。
   每个断言只用**它自己那块**的数据。

### 关于路径
`move` 之后顶层索引会变，探针里**不能用固定 path 反复访问**；给每块塞一个
`data-fz="xxx"` 标记，每轮按标记重新解析路径（`data-sg-path` + 顶层索引反推），
顺序变了也不会指错块。

## 第 42 批（2026-11-03 凌晨）· "拉不回来"的真因：手柄根本没显示 / 内容是被裁掉的

用户这轮报三件事，两件是"看起来是几何问题，其实是入口和渲染开关"。

### ① 点选积木后**没有手柄** —— 这就是"挤成一条缝再也拉不回来"

手柄的显示靠 `.sg-resize-on` 这个 class（`App.vue`：`#section-overlay.sg-resize-on [data-h]{display:block}`），
而它只在 `updateOverlayOnScroll()` 里被 toggle。**点选积木走的是 `selectSection()`** ——
那条路径直接 `placeOverlay()`，**从来不设这个 class**，于是：

> 选中一块积木 → 蓝框出来了、8 个手柄全是 `display:none` → 用户以为"没有把手"
> → 只能靠面板填数字，或者干脆拉不动。

修法：在 `placeOverlay()` 里直接 `classList.add('sg-resize-on')` —— 任何绘制路径都带手柄；
`resizeMode`（📐 尺寸工具）退化成"面板辅助"，不再决定手柄显不显示。

### ② 卡片缩小时"里面的内容跟着没了" —— 是 `overflow:hidden` 切掉的

`boxToCss()` 原本**只要写了 `box.h` 就顺手发一条 `overflow:hidden`**（PS 式裁剪）。
用户把卡片改小 → 内容比框高 → 整块被裁掉，看着像"内容丢了/不会跟着缩放"。

修法：固定高度**不再隐式裁剪**，只有显式勾「超出裁剪」（`box.overflow='hidden'`）才裁。
宁可让它溢出来看得见，也不要"东西凭空消失"。

### ③ 撤销一步，蓝框还停在原地（错位 43px）

`undo()` 里 `clearSelection()` 只清了 store 里的选中，**蓝框是 DOM 层的东西**，
没人通知它就停在撤销前的位置。修法：undo/redo 清完选中发 `sg:hide-overlays` 事件，
Editor 收到就 `hideOverlays()`。

### ④ 手填尺寸的块嵌进容器后"装不下"（新增收口）

块写了 `box.w` 就变成 `flex:0 0 W`（不可压缩）→ 420 的卡片进 420 宽的栏，
两栏都得 420 → 整个布局被顶到纸外，而它自己完全"合法"。
新增 `clampNestedWidthToParent()`：插入/移入后等一帧、量父容器内容宽，超了就压到内容宽，
并打 `NEST_W_CLAMPED` 日志（不静默改数据）。

### 还开着的（下一批）

- 手填尺寸块嵌进两栏后的**整体重排**还没一次过完（列被撑大 → 布局溢出纸外，仍可复现）
- 压测里 2 条"拖 n/ne 手柄后块顶出画布顶部"（`y=203` vs 纸顶 246），未定位

## 第 43 批（2026-11-04 凌晨）· "有图的卡片"被当成图片压扁了

用户这轮：「连续缩放之后会出问题」「老卡片嵌套缩放」「图片锚点」「内容物」。
写了两个新探针：`_e2e_scale_stress.mjs`（连拖 5 次查锚点）和 `_e2e_img_anchor.mjs`（焦点/内容/嵌套）。
抓到两个真 bug：

### ① 拖右边缩小 → 整块往右跑（右边被钉死、左边跑掉）

`buildResizePatch()` 里"单边锚定"补偿无边距条件：
`ml = max(0, ml - dw)`。dw 是 `w - 旧宽`，**变大为正、变小为负**；
变小的时候 `ml - (-260)` 变成 **+260**，把整块往右推。
实测（文字卡片连拖 e 三次）：左缘 429 → 449 → 489 → 549，右边钉死在 1033。

**修法**：只有 `dw > 0`（变大）才补偿外边距；变小本来就从右边收，不该动 ml。
竖向 `mt/mb` 同理。

### ② 老式卡片（图 + 标题 + 正文）被当成"图片叶块"横向压扁

`isMedia` 的判据是"没有子积木 + 里面有 img/svg/video/canvas"。
可**卡片里本来就常放一张图** → 整块被当成媒体 → 拖右边走**单轴 SCALE**，
`scale.x` 被压到 0.51：字和图片一起被压扁，而用户要的是"改盒宽、内容重排"。

**修法**：媒体叶块还要满足 **`!hasOwnText`**（`textContent.trim()` 为空）。
有字的块一律走 RESIZE（写 box.w + 重排）；纯图片/纯视频才走 scale。

### 顺带确认（不是 bug，别再改）

- **纯图片叶块拖手柄 = 单轴缩放（scale），不写 box.w** —— 这是既定口径，探针一度按"box.w 变小"判红，错了。
- 图片焦点 `object-position` 在改尺寸后**保留完好**（P1 全绿），没有被重置成 `50% 50%`。
- 卡片缩小后：里面的图跟着 `width:100%` 缩、文字重排、**不再被 `overflow:hidden` 裁掉**（上一批改的）。
- 老式卡片嵌进两栏后不超出栏宽（`clampNestedWidthToParent` + 上面 ②）。

### 探针两次栽在同一个地方：量错了对象

1. `scale_stress` 第一版用"外壳中心 ± 尺寸×缩放"推四角 → 对边锚定时内容只朝一侧长、外壳不动，
   推出来的左上角越缩越远（15→226px 的假红）。**必须直接量 `.sg-view` 的 rect**。
2. `img_anchor` 的 P3 用 `querySelectorAll('section').find(含关键字)` 找卡片 →
   命中的是**顶层 .sg-block**（它也含这段文字）→ 量到 604 的整条，误判"没嵌进去"。
   必须取**最内层**（`.filter(x => !x.querySelector('section'))`）。

## 第 44 批（2026-11-04 凌晨）· 「卡片嵌进两栏就装不下」：三道闸都没管 flex 子项

用户这轮：「卡片大小能调，但嵌进两栏布局就超出布局外面，没有按最大长度走，而且拉不回来」。
`_e2e_nested_overflow.mjs` 一上来就复现了：420 的卡片塞进两栏，列被撑到 420，
两列一起把布局顶出白纸 —— 而规则 1（外层长大）和规则 3（缩内层）**两条都没触发**。

### ① 规则 3 的闸门写的是「外层有没有手填宽」，漏了「宽度由布局分配」

```js
const clampsW = !!(ob && ob.w != null)      // 只有手填宽的容器才钳子块
```
两栏的列是 `flex:1 1 0%`，**没有** box.w → `clampsW` false → 不钳；
规则 1 又要求 `ob.w != null` → 也不长。于是内层 420 一路把列撑宽。

**修法**：加一个 `outerLayoutW` 闸门 —— 外层是 flex/grid 子项时，它的宽度是**布局分给它的**，
没有权力长大，所以这时必须缩内层。规则 1 的老口径（手填宽 → 跟着长，R6/R11 锁定）保持不动。

### ② `isFlexItem` 必须穿过 `display:contents` 的包装层

积木外面那层 `.sg-view` 在没有变换时是 `display:contents`（不参与布局）。
只看 `el.parentElement` 读到的是 `"contents"` → 判成非 flex → ①改完也不生效（第一次就栽在这）。
要往上爬到第一个"真的参与布局"的祖先再看 display。

### ③ 「拿掉这个子块之后父容器能给多宽」得自己算

父容器此刻**正被这个超宽子块撑着**，直接量 `contentBox(parent)` 只会量到被撑大之后的值
（420 对 420 → 不溢出 → 永远不钳）。做法：临时把子块 `flex/width` 压成 0 量一次再还原
（同一个同步块里，不会闪帧）。

### ④ 只"向上"传导不够：容器被拖窄后，子块还挂在原来的宽度上

用户在属性面板里把容器改小、或拖窄容器之后，子块的 `box.w` 不变 → 溢出照旧，
而且手柄已经在容器外，看起来就是"拉不回来"。
新增 `clampChildrenWidths()`（向下收口）：从被改的那一层往下走，把**声明了宽度**且比父内容宽的子块收进来。
挂在 store 的 `notifyBoxWrite` 上（每次写完 box 的下一帧），并且**必须防重入** ——
收口自己也会写 box，不设闸会无限套娃。

### ⑤ 撤销一步之后，变换面板点「流式」没反应（顺带挖出来的真 bug）

`undo()` 走 `setContent`，path/pos 常常一模一样 → 面板的 `boxRevision` 没变化 → 面板停在撤销前的值。
这时点「流式」，`setMode` 里 `m === mode.value` 直接 return —— 用户看到的就是"点了没反应"。
两处修：undo/redo 之后 bump `boxRevision`；`setMode` 用**文档里的真实模式**判重，面板缓存只负责高亮。

### 探针踩的两个坑（都是"工具用错"）

1. `page.mouse.click(x, y, {clickCount:2})` **不会**合成 dblclick（只发一次按下）→
   看着像"双击进不了编辑态"。要用 `down({clickCount:1})/up/ down({clickCount:2})/up` 这个序列。
2. `insertBlockByPath(data, [i, 0])` 是"插到第 i 个积木**的第 0 个子位之前**"（同层），
   要插进子块**内部**得写 `[i, 0, 0]`；另外它没有 `asChild` 选项（内部恒为 false）。

## 第 45 批（2026-11-04 晚）· B17「超纸自动缩回」落地时踩的三下

用户拍板：**B17 = 超纸自动缩回 + 提示**、**B18 = 保持**（40px 下限不动）。
B17 一落地就把三条老断言打成红的 —— 这不是回归，是**口径变了**：

| 老断言 | 老口径 | 新口径（2026-11-04 拍板） |
|---|---|---|
| `nested_rules` R6.1 | 四层链外层都长到 ≥900 | 都长到**纸宽**为止，装不下的由最内层收 |
| `hunt_nestedfit` F2.2 / F2b | 内层 900 永不缩（自适应外层豁免） | 内层收到纸宽内；外层长到纸宽 |
| `drag_fuzz` I5 | 只检"自适应宽"的顶层块（手填宽允许越界） | **不再区分**：手填 900 也会被收，一律不许越界 |

### ① 纸宽是"块 ↔ 纸"的边界，不是"子 ↔ 父"的传导

`fitPass` 管的是父子之间的尺寸传递；顶层块没人管 —— 所以必须另开一条
`clampToPaper()`（放 `nestedFit.js`，但不参与 `fitPass` 的循环）。
它只看 `box.w`（**不看 rect**）：旋转/缩放块的外接框天然超纸，那是视觉事实不是数据错。
free 布局的块也跳过（宽度是它自由位置的一部分）。

### ② 规则 1 长大时要"边封顶边收内层"，不能只封顶

外层被封在纸宽后，内层还是 900 → 下一趟规则 3 再缩一次，用户看到的是"跳两下"。
所以封顶那一趟就把这一层收进来（`reason: 'paper-cap'`），一次到位。

### ③ 插入路径根本不走 `setBoxByPath` → 收口钩子抓不到

`clampToPaper` 挂在 `notifyBoxWrite`（每次写 box 的下一帧）上，
可是 `insertBlockByPath` 是**把 box 写进节点 attrs**，不经过 `setBoxByPath`。
于是"插入一个手填 880 的块"完全不被收（`nested_overflow` N4 实测 880 原样留着）。
修法：插入/移入的 `clampNestedWidthToParent()` 里也先跑一次 `clampToPaper`。

### ④ 又是同一个探针坑：`insertBlockByPath(data, boxPath)` 是"插到它前面"

N4 原来写 `insertBlockByPath(data, box, { asChild: true })` —— `asChild` 这个选项
**根本不存在**（内部恒为 false），于是 880 的块被插成了顶层的**兄弟**，
后续 `resolveDomByPathExact(box)` 解析到的是它 → 断言"外层 880 长大"其实是量错了对象，
一直假绿。改成 `[box[0], 0]`（进容器内部）才真正测到这条链。

### ⑤ 提示放在 Editor，不放在工具里

`nestedFit.js` 是纯几何，不该依赖 Naive UI。它只 `dispatchEvent('sg:paper-clamp')`，
Editor 监听后 `message.info('超出白纸宽度，已自动收窄到 Npx（原 Mpx）')`，
1.2 秒内只提示一次（一次传导会连改好几层，不抖就刷屏）。

---

## 第 46 批（2026-11-07）· 用户复报 8 项

### ① 手柄光标「两张表都反了」→ 0°/90° 恰好抵消，只有 45° 才暴露

`utils/overlayPlace.js` 里 `HANDLE_BASE_ANGLE` 把 `nw/se` 写成 135°、`ne/sw` 写成 45°，
`CURSOR_RING` 又把 45→`nesw`、135→`nwse`。两处一起反，代入 `(base + deg) % 180`
等价于按 `base - deg` 取光标：0°/90° 时结果不变，45° 时上边手柄给出**跟边平行**的箭头。
正解（屏幕 y 向下、从东顺时针、直线 mod 180）：
`ew`=0°、`nwse`(↖↘)=45°、`ns`=90°、`nesw`(↗↙)=135°；
`HANDLE_BASE_ANGLE = {e:0,w:0,n:90,s:90,nw:45,se:45,ne:135,sw:135}`。
**以 `Editor.vue` 建框时那张 0° 静态 cursor 表为准**（它一直是对的），别照抄注释里的角度约定。
探针必须断言 45°/135° 的 cursor 字符串，只测 0/90 会假绿（`_e2e_batch46` C1~C4）。

### ② 旋转归零「不自适应 + 位置偏移」= 首次旋转冻结的 w/h 从不撤销

`TransformPanel.commit()` 为防「两栏图随改宽滑动」，嵌套叶块**第一次**从无转有时
把 `el.offsetWidth/offsetHeight` 冻进 `box.w/h`。但归零只写 `{tf:null}`，冻结的 w/h 永远留着：
`sectionTree.mergeBoxStyle` 只在 `selfTf || hasTfKid` 时丢掉 `box.h`，tf 一没，`box.h` 立刻变成
生效的固定高 → 外壳撑高、把下面内容推下去，`fitTfHeights` 又跳过这块 → 「调回去不自适应」。
修法：冻结时把原值记进 `tf.frozenSize = {w,h}`（跨角度改动用 `normTf` 原样带回），
归零时**只撤「值仍等于冻结原值」的键**，不碰用户后来手填的尺寸。
另：`fitTfHeights` 清理旧外壳时以前只清 `sec.style.height`，`--sg-dy` 残留也会造成位置偏移；
再加一遍全场兜底 + 写完 box 用双 rAF 等 DOM 替换落地。
`_e2e_rot_settle` 的 S5/S5b 是**直写 store**，绕过面板冻结逻辑 → 覆盖不到这个 bug，
必须另跑 `_e2e_rot_zero46`（真实点 `.tf-qbtn` 的 90°→0°，14/0，含中心偏移断言）。

### ③ SizePanel 三个坑叠在一起：切自动不生效 / 手填不生效 / 点空白跳回

- `hasValue` 闸门（全 null 就 `return`）把「宽从自定义切自动」的 `{w:null}` 补丁直接吞掉 →
  store 里旧 w 还在，面板显示自动，下次 `reload` 又跳回自定义。
- `commit()` 无脑 `{...box}` 全量 16 键；`watch(box, deep)` 250ms 防抖 + `boxRevision → reload`
  竞态会把一份**旧全量补丁**写回去；`@change` 立即提交又没清 `liveTimer`，同一次编辑写两遍。
- 夹取只改 `patch` 不回显 `box`，填 20 实际写 40，看着像没生效。
修法：**最小差异补丁**（相对 `loaded` 快照只提交真变了的键，null 也算显式清除）、
`commit()` 开头 `clearTimeout(liveTimer)`、夹取值回写输入框、写完同步 `loaded`。
`runNestedFit` 的 path 要在提交当时固定，别在 rAF 里再读 `activeSectionPath`（16ms 内可能已换选中）。

### ④ 探针铁律补：数字输入框 triple-click 不全选 + 探针会污染真实数据

- `<input type="number">` 上 `click({clickCount:3})` 在 Chrome 下**不保证全选**，
  会把旧值 604 拼成 604360 → B17 `clampToPaper` 夹回 604 → 探针误报「手填不生效」。
  一律 `focus() + select() + keyboard.type()`（项目既有铁律）。
- **本次真实事故**：`_e2e_batch46` 点「记忆恢复」→ `onHistorySelect` 调
  `userSettings.set(flowKey(), ...)` → 镜像 PUT 到后端 `data/user_settings.json`，
  把用户保存的 7 节点 `awf-flow` 覆盖成探针的 1 节点画布。
  `page.setRequestInterception` 挡不住 `flushOnLeave` 的 **keepalive fetch** →
  必须在 `evaluateOnNewDocument` 里 stub `window.fetch`，吃掉所有 `/api/user_settings/` 非 GET。
  事后从用户浏览器 `Local Storage/leveldb` 复制 profile 到临时目录、用同源 404 页
  `localStorage.getItem('awf-flow')` 捞回原值再 PUT 还原（已还原并留档到 E 盘）。
  **凡涉及 localStorage 镜像键的探针，先 stub，再点任何"恢复/保存"。**

### ⑤ 「从图库选择」白线 = 图库用了 JSON 元数据当图片 src

`GET /api/images` 返回 `{id, filename, filepath, ...}` —— **没有 `url`**；
`/api/images/{id}` 返回的是 **JSON 元数据，不是图片字节**。旧代码 `img.url || '/api/images/'+id`
全裂图，而 `.wf-thumb` 是 `height:auto` → 裂图无固有尺寸 → 塌成「一对白线」。
从电脑上传之所以正常，是因为 `/api/images/upload` 明确返回 `/uploads/<filename>`。
修法：统一 `galleryUrl()` → `/uploads/<filename>`（或给 `filepath` 补根斜杠），
并给预览容器 `min-height`，裂图时也不塌。`GalleryPicker.vue` 的 `img.filepath` 同理
（相对路径会按 SPA 路由解析成 `/editor/uploads/...` 404）。

### ⑥ 装配超时的三级放大器

`agent_assembler.assemble()` 两轮 `chat_deepseek` 都不传 timeout → 继承 ai_writing 的 120s；
超时后 `AiService.fail()` 返回的是**友好字符串不是异常** → `json.loads` 失败 →
`routes/ai.py` 降级再发**第三次** LLM；候选链还会把「超时」当可重试再乘模型数 →
轻松冲破前端 300s。修法：两轮各给 `timeout=90`、后端总 `asyncio.wait_for(240)`、
`_raise_if_failed()` 命中失败前缀当场抛、失败/超时直接返回 `{"error":...}` 不再兜底第三次。
另：`AiModelPanel.touchSave` 里 `patch.parameters = d.parameters` 是**无条件**的，
8 个参数框只要失焦就 PATCH 一次 → 访问日志里那几行重复 `PATCH /api/ai-config/models/...`；
改成深比较 + 后端 `patch_model` 全等时直接 `unchanged` 返回。

### ⑦ SVG 拖动卡顿 = 两条几何管线在拖拽期打架

`preview()` 每帧调 `updateOverlayOnScroll`（rAF），**另有一条 200ms `overlayTimer`**
同步跑 `syncFitHide + fitTfHeights + placeOverlay + isTightFrame`。
`isTightFrame` 会 TreeWalk 全篇文本节点、对每个 `img/svg` 取 rect，`fitTfHeights` 强制同步布局；
画板节点一多就每帧几十毫秒，还会和 `preview()` 写的内联 height 互相覆盖。
修法：组件级 `dragging` 开关，开始拖时缓存一次 `isTightFrame`；
200ms 定时器整条跳过、rAF 路径跳过 `fitTfHeights`，松手后双 rAF 才退出轻量模式（带 30s 看门狗）。
`SectionNodeView` 的长按拖动直接挂 `document.mousemove`（每次全文档 `collectSectionTree` + 量所有块）
→ 改 rAF 节流 + 松手前 `flushDragMove()`。
松手「点边框又回去了」：`clampNested` 的 rAF 里要**按 path 重新找 DOM**，
嵌套写入 `rebuildSections` 会把旧 `targetEl` 换掉，拿脱离文档的元素量到 0 会写出离谱夹取值；
自由定位拖拽也要**先写 box 再撤预览**，别留「DOM 已回旧值但文档还没写」的窗口。

## 第 47 批（2026-11-07 续）· 宽度「自动」要撑满 + AI 写文章节点必失败

### ① 宽度「自动」= `flex:1 1 0%` 撑满，不是 `width:auto` 贴文字

`boxToCss` 里 `box.w` 为 null（自动）时**原来什么都不发**。顶层块（父级 `.ProseMirror` 是
block）靠 `width:auto` 本来就能占满 604，但 **flex/grid 子项**（两栏布局的列）默认是
`flex:0 1 auto` → 缩成内容宽，用户看到的「贴着文字走」。
修法：自动宽统一发 `flex:1 1 0%`——父级非 flex 时该声明无效、`width:auto` 照旧占满；
父级是 flex/grid 时吃满剩余/均分空间，与两栏列的自适应完全一致。
**联动坑**：`mergeBoxStyle` 里「旋转容器壳贴内容宽」分支原本发 `width:max-content`，
会被 `flex:1 1 0%` 反撑成整条空带子 → 该分支必须补 `flex:0 0 auto` 中和（同特异度下后写生效）。
**边界**：`boxToCss(null)` 仍直接返回 `''`（无 box 的裸节点不参与），别把 `{}` 和 `null` 混为一谈——
只有 `box` 是对象（哪怕空对象）才走自动宽 `flex:1 1 0%`；`data-box` 缺失的裸 section 不进这条。
验证：`_e2e_autowidth.mjs`（flex 容器 2 子块各 288px 撑满 604、顶层自动块 604）。

### ② AI 写文章节点「连测两次都失败」= 回落链指向了已删除的模型 ID

现象：主题节点正常、紧跟的写文章节点两次都报「AI 调用失败 · 限流 / 队列已满」，而上游正常。
根因三层叠加：
1. `ai_writing` 默认绑的是 **SiliconFlow Qwen3-8B（免费档）**，连续调用必 429；
2. `functions.ai_writing.available_models` 里写着 `deepseek-deepseek-chat-c90b/-8df8`，
   这两个模型**早已被删**，`get_model()` 返回 None → 候选链实际只剩 Qwen3 一个 → D12 自动回落是死的；
3. `RemoteProtocolError`（`httpx.TransportError` 子类）/`ProxyError` 发生在拿到 HTTP 响应**之前**，
   落到 `except Exception` → 归「未知异常」不可重试 → 网络抖一下就直接失败。
修法：①把 `available_models` 修成本机真实存在的 `deepseek-deepseek-flash-513b`（官方 DeepSeek，稳）；
②`ProxyError`/`TransportError` 显式映射为可重试（「服务端错误」/「网络抖动」）；
③`chat_deepseek` 候选内**带退避重试**（1.5s→3s→6s），且「限流」只重试 2 次就换候选
（同模型反复撞墙没意义，换候选更快：实测 23s → 8~11s）。
**改 settings.json 铁律**：`api_key` 是 `enc:` 密文，**只能用 `json.load` 读原始文件、改单个字段、原样写回**，
绝不能走 `routes.settings._load/_save`（会解密再重加密，字段语义可能漂移）；改前先 `shutil.copy2` 备份。
`model_registry._load()` 每次读文件、不缓存 → 改完**不用重启**就生效（但改 Python 代码要重启）。

### 47-2 「后端全部挂掉」= vite 代理指着 8010，不是后端真的挂了
现象：5173 控制台刷屏 `[vite] http proxy error: /api/user_settings ... AggregateError [ECONNREFUSED]`，
页面框架在、数据全无，看着像后端整体崩了。
根因：`frontend/vite.config.js` 里 `API_TARGET` 默认写死 `http://localhost:8010` ——
那是早期一个**临时 TCP 透传端口**（`_port8010.mjs`，随会话消失）。真后端（`launcher.bat`、
`start.bat`、打包 dist）一直跑 **8000**。透传进程一没，5173 上所有 /api 立刻 ECONNREFUSED。
修法：①`API_TARGET` 默认改 `http://localhost:8000`（仍可用 `API_PROXY_TARGET` 覆盖）；
②`launcher.bat` 起前端前补 `set "API_PROXY_TARGET=http://127.0.0.1:%BACKEND_PORT%"`，端口改一处即可；
③给三个 proxy 加 `configure(proxy){proxy.on('error',…)}`，出错返回 502 + 一句人话，
别再吐一大坨 AggregateError 堆栈（堆栈会让人误判成后端崩溃）。
**纪律**：改 `launcher.bat` 这类 GBK+CRLF 的 bat，只能用 Python 按**字节**替换纯 ASCII 片段，
改完校验 `count(b'\r\n') == count(b'\n')`；用 Edit 工具会静默写成 UTF-8/LF，中文全乱。
**另一层原因（自查）**：改后端 Python 必须重启 uvicorn（未开 --reload），
而由会话后台任务起的后端会随本轮中断被回收 —— 频繁重启期间 5173 必然 ECONNREFUSED。
给用户"重启过"的说法时要说清这个窗口期，别让用户以为代码崩了。

### 48-1 「宽度调成自动没反应」/ 旋转归零后自动失效
现象（用户 2026-11-08 复报）：块先转 30°、再转回 0°，之后把宽度调成「自动」，宽**一点变化都没有**；
面板上明明显示"自动"。另一形态：两栏里某一栏设"自动"，它还是贴着文字（内容宽）。
根因两层：
1. `applyBoxAtPath` 把清空的 box 落成 `null`，而 `SectionNodeView` 只在 `parseBox(box)` 非空时才跑
   `boxToCss` → 「自动宽 = `flex:1 1 0%` 撑满」这条声明**根本没机会发出去**。
2. `SizePanel.onModeChange` 走的是 `diffPatch`（只提交"和上次读入快照不同"的键）。
   旋转归零已经把 `w` 删掉了，所以再点"自动"= 没有差异 = 一次写都不发 → 点击零反馈。
修法：
- `applyBoxAtPath(path, patch, opts)` 增加 `keepEmptyBox`：**用户显式点自动**时保留 `{}`（别退化成 null）；
  非显式路径（旋转归零）仍回 `null` —— 否则一个原本贴内容的块转一圈回来会突然被撑满，属于意外改版式。
- `SizePanel` 增加 `forceKeys`：切自动时把该键**塞进 patch 并强制进 real**（不然 patch 里连这个键都没有）。
- 宽度"自动"要**留标记** `box.autoW=true`：只靠 `w===null` 不够 ——
  设了自动再转一圈归零，box 里只剩过 tf，归零后整体清空，自动又丢了（实测 286→46）。
  `autoW` 跟着 box 走，转多少圈都还在；`mode.w` 仍以 `box.w` 为准，手填即清掉标记。
探针：`_e2e_auto_after_rot.mjs`(18/0，顶层块全路径)、`_e2e_auto_after_rot2.mjs`(25/0，两栏子块/容器/转一圈保留)。

### 48-2 AI 装配把原图裁掉（object-fit:cover + 钉死高度）
现象（用户原话）：「图片就给裁了，原图完完全全被裁掉，你就不能把原图整张放上去，让用户自己决定裁不裁？」
根因：装配要往"图片容器"槽位填图，模型爱写 `height:320px;object-fit:cover`；比例不一致就切掉两边。
修法（**代码级**，不指望提示词自觉）：`services/agent_assembler.normalize_images()` 在 `/assemble-article`
返回前跑一遍 —— img 去掉 `object-fit/固定高宽/aspect-ratio`，补 `max-width:100%;height:auto;display:block`；
**直接包住 img 的那层 section 去掉 `height/min-height/max-height/overflow`**（否则固定高 + hidden 还是切）。
保留圆角/边距/阴影这些审美声明。用户要裁，后面自己在 📐 面板设高度/裁剪。

### 48-3 AI 写出来太短 / 漏 markdown
现象：「公众号就这么一点」「还不好看」。根因：`WRITE_PROMPT` **只字未提篇幅**，`word_count` 参数收了从没用过（默认 800 也没生效）。
修法：提示词写死字数（默认 1800，600-4000 夹取）+ 小节数 + 每段字数 + "不许空话凑数，写完自己数一遍"；
小标题要求纯文本（`#`/`**`/`- ` 一律禁止）；配图标记放在相关段落之后。
仍会漏 → `_strip_md_text()` 代码兜底剥掉行首 `#{1,6}`/列表符/`**`/反引号。
实测同一主题 1566 字/183s → **3237 字/42s**（字数上去后模型不再触发候选链重试，反而更快）。
装配侧同步加一条「不得删减原文」：装配只做排版，不许把段落丢掉。

### 49-1 「旋转完放大，再转回 0°，调自动还是回不来」= 残留 tf.scale
现象（用户 2026-11-08 复报，附截图：面板显示宽度/高度都是「自动」，块却缩在虚线框角上）：
先转几十度 → 旋转状态里拖角手柄放大/缩小 → 转回 0° → 再点「自动」，**完全没反应**。
根因两件事叠在一起：
1. 拖角手柄走 SCALE 分支，比例写进 `box.tf.scale`（**视觉缩放，不写 w/h**）。转回 0° 只是把
   `rotate` 归零，`scale` 原样留着 → `tfValues()` 仍非 null → 渲染链继续给内容套 `.sg-view`，
   而叶块的 `.sg-view` 是 `width:fit-content` → 块永远贴着内容走，"自动撑满"根本没机会生效。
2. `box.w` 本来就是 null（自动），所以尺寸面板的「宽度」**一直显示「自动」**。
   用户再去点「自动」= `<select>` 值没变 = 不发 `change` = 一次写都不发 → 零反馈。
   （这层和 48-1 是同一类坑的第二种形态：不是"没写入"，是"根本没触发"。）
修法（`SizePanel`）：
- `scaleResidueOf(box)` 判断哪个轴的 `tf.scale ≠ 1`；**有残留缩放时宽度/高度显示「自定义」**，
  并在面板底部给一行黄条说明「这块还带着缩放留下的尺寸，切回自动会清掉」。
  这样"再选一次自动"必然是一次真实 change。
- `dropScaleTf(axis)` 生成去掉缩放的 tf 补丁：等比缩放（角手柄，|sx|≈|sy|）两轴一起撤，
  媒体单轴缩放只撤被点的那一轴；撤完整块回到恒等（0°/无镜像/不透明）→ `tf = null` 整块清掉。
- 切「自动」和**手填宽/高**都走这个补丁（手填时视觉尺寸 = 填的数 × 缩放，不撤缩放就是骗人）；
  「全部恢复自适应」也补一次（它以前只清 box 不清 scale，按了还是老尺寸）。
探针：`_e2e_auto_after_scale49.mjs`(39/0) —— 顶层块 + 两栏子块 + 放大/缩小两个方向，
每例都走「真实鼠标拖角手柄」：基线→转 30°→拖 se→转回 0°→切自动→宽度回到基线。

### 49-2 装配「超过 240 秒」的真正来源：`timeout` 拦不住慢模型
压测（2793 字文章，`_tmp/timing2.py`）：轮1 20~64s、轮2 **326s** —— 而代码里写的是 `timeout=90`！
因为 httpx 的 `timeout` 只管**单次读**，模型慢慢吐字（每块数据间隔 < 90s）永远不会触发；
再叠加候选链 + 退避重试（3 次）→ 240s 外层 `asyncio.wait_for` 一刀砍断，用户只看到"超时"。
修法：`chat_deepseek(..., deadline=<monotonic 绝对时刻>)`
- 每次尝试 `asyncio.wait_for(_chat_impl(...), timeout=min(timeout, 剩余预算))` —— 真正的硬截断；
- 预算 < 5s 直接收口；**超时不在同一模型上重试**（同模型只会同样慢），剩余预算不够连候选都不换；
- 装配侧预算：总 420s / 轮1 ≤100s / 轮2 吃剩下的（≤340s），路由外层 440s，前端 fetch 470s，逐层递减。
副作用提醒：`wait_for` 取消后底层请求未必立刻停（httpx 可能把已收到的内容返回），
所以"超时"仍可能以"慢成功"的形式出现 —— 预算要留足，别把 cap 卡在正常耗时的边缘。

### 49-3 装配出来的文章「短一截」= 模型输出被截断，却当成成功返回
现象：装配 57s "成功"，HTML 4442 字，正文汉字只有 343（原文 2874 字），末尾断在 `<p style="margin:0 0 10`。
根因：绑定链头是 **Qwen3-8B（siliconflow）**，小模型输出到一半就 `finish_reason=length`；
`_chat_impl` 只把 text 往外传，谁也不知道被截断，前端拿到半篇文章还以为成功。
另外 qwen3-8b 常年 429 → 每次调用先白撞一次限流再回落 deepseek，既慢又可能"成功但很烂"。
修法：
- `_chat_impl(..., meta={})` 回填 `finish_reason`，`chat_deepseek(..., meta=)` 透传；
- `assemble()` 判 `finish_reason == 'length'` 或 `_html_truncated()`（`<section` 与 `</section>` 数量不等）
  → 预算够就带 `COMPACT_RETRY_HINT`（"样式压到最少、把所有块写完"）**重试一次**，
  仍不完整就把告警塞进 `wx_issues` 让节点显红字（绝不静默交付半篇）。
  实测：7124 字 finish=length → 重试 12285 字 finish=stop，汉字 2696/2874（94%）。
- 默认模型改成 `deepseek-flash`（`data/settings.json` 的 `functions.ai_writing.default_model`，
  备份 `settings.json.bak.modelorder-*`）：同一主题 16s / 2245 汉字 / 配图位正常，
  不再先撞 qwen3-8b 的 429。

## 第 50 批（2026-11-28）· 工作流面板 E1：7 条功能缺陷
盘点（`docs/工作流代码盘点-2026-11-27.md`）P0 里的"功能缺陷"部分，全部落在
`views/AiWorkflow.vue` + `components/workflow/WorkflowNode.vue`。探针 `_e2e_workflow_e1.mjs` **34/0**。

### 50-1 双击节点弹窗永远是空的 = `$emit('open', node)` 里 `node` 根本不存在
`WorkflowNode` 的 props 只有 `data/id/selected`，模板里却写 `@dblclick="$emit('open', node)"`。
模板作用域里没有 `node` → 传出去是 `undefined` → 父级 `configNode = undefined` → `v-if="configNode"` 假 → 空弹窗。
修法：`$emit('open', id)`，父级 `openNode(id)` 用 `nodes.find(n => n.id === id)` 找回来。
**通则**：模板里引用了不存在的变量不会报错（运行时给 undefined），改事件传参时先确认变量来源。

### 50-2 「执行这一步」两端都断：声明了 exec 却从未触发，父级还漏传 id
`defineEmits([... 'exec' ...])` 有，全文件 0 处 `$emit('exec')`；父级 `@exec="execNode"` 又要求一个 id。
结果：只能点顶栏「执行全部」，节点上没有任何单步入口。
修法：
- 节点标题条加 `▶`（`canRun` 排除纯输入节点 topic/apply-input/apply-article；图片节点 waiting 时变成「继续」）；
- `execNode(id, { cascade })`：`cascade=false` 跑完 `return`，不向下游扩散（下游保留原产物，方便对照）；
- `execOne(id)` 单独包一层：管 `running`、状态栏文案、`abortCtrl`；`runAll` 仍走 cascade=true。
- 顺手给 `execNode` 加 `status === 'running'` 防重入。
真实模型实测（不是桩）：填主题 → 只点「文章生成」的 ▶ → **15.0s / 文章 2242 字 / 状态栏「「文章生成」完成（下游未执行）」/ 图片编排·装配·导出仍 idle**。

### 50-3 配置弹窗"盲遍历 params"会写坏数据
旧实现 `v-for="(val,key) in configNode.data.params"` 全渲染成 `n-input` →
图片清单（数组）被写成 `"[object Object]"` 字符串（之后图片节点 `.splice` 直接崩），`wordCount` 变字符串，
`mode` 可被改成任意串（AI 生成静默变成"我的文章"）。
修法：`CONFIG_SCHEMA` 按 kind 声明**标量字段**（text/textarea/number/select），数组/对象一律不进弹窗；
没有字段的 kind 只显示一句提示（`CONFIG_TIP`）。

### 50-4 跑完一律报「完成」= 用户误判"跑通了"
`runAll` 的 `finally` 硬写 `statusText='完成'` + `recordHistory('执行完成')`，节点失败、卡在图片节点等填图都照报。
修法：`summarizeRun()` 汇总节点状态 → 失败优先报「失败 N 个节点：xxx —— 第一条错误」，其次「等待你操作：图片编排（填好后点继续）」，
全部 done 才叫「完成」；记忆标签随之写「执行失败 / 等待人工填图 / 执行完成」，历史里不再全是"完成"。

### 50-5 刷新后残留 ⏳ = `status` 被一起存进缓存，加载时不重置
`persistFlow` 存的是整个 `nodes`（含 `data.status`）。运行中刷新 → 重进页面还是 `running`（⏳），看着像卡死。
修法：`sanitizeStatuses(list)` 在**每条加载路径**（onMounted 两分支 / switchFlowMode / onHistorySelect / loadFlow / clearFlow）
把 `running → idle`、清 `revising`；**`waiting` 要保留**（图片编排等填图是有意义的状态）。

### 50-6 端口白名单漏掉「模板套用」整批，导出反而多一个出端口
`hasInput` 白名单只写了推文那 6 个 kind → `apply-template/apply-preview/apply-export` 全没有入端口；
`hasOutput = kind !== 'export'` → `apply-export` 多出一个出端口。
修法：`INPUT_KINDS` 补三个 apply-*（纯输入的 apply-input/apply-article 本来就没上游，**不该加**）；
`OUTPUT_EXCLUDED = ['export','apply-export']`。

### 50-7 其他三处小洞
- `defineEmits` 漏 `revise`：模板里 `$emit('revise')` 是未声明事件（Vue 只警告，但 dev 下会刷屏）。
- 未知 kind（旧缓存/改过结构）→ 整张卡空白。现在 `v-else` 兜底显示「未知节点类型 xxx」+ 处置建议。
- `recreated` 恒 `false`：先 `exportedId = data.id` 再比较 → 永远相等。改为先存 `prevId` 再比。
- 写文章节点裸奔 `fetchJson` 默认 150s（装配 470s / 套用 300s 都显式给了）→ 显式 300s；analyze-article 240s。
- 上游节点靠 `edges.some(...)` 取"第一条入边"（多入边时抓到谁全看连线顺序）→ 换 `findUp(kind, id)` 按类型 BFS。

### 50-8 探针两个"看起来是回归、其实是姿势不对"
- `page.click(sel, { clickCount: 2 })` **不会**产生 `dblclick`：它只发一组 down/up（带 clickCount=2 属性），
  Chrome 的 dblclick 需要两次独立 press/release。要真双击就 `mouse.down/up({clickCount:1})` 再来一轮 `{clickCount:2}`，
  且点击点避开标题条左侧新按钮（用 `boundingBox` 取 0.7 处）。
- `el.__vueParentComponent` 是 **dev-only**：prod dist（8000）下取不到 → 依赖它遍历组件树的探针（`_e2e_nodesize.mjs`）
  只在 vite dev 下有效。这类探针一律标注"需 dev"，别在 prod 下判成回归。

---

## 第 51 批（2026-11-28）· 工作流面板 E2/E3：卡片分层 + 流程引导

### 51-1 `.as { height: 100vh }` 套在 `calc(100vh - 56px)` 里 → 底部 56px 永远是裁掉的
`App.vue` 的 `n-layout-content` 已经是 `calc(100vh - 56px)`，而 `AiStudio.vue` 的 `.as` 又写 `height:100vh`
→ 整块比容器高 56px，被 `overflow-y:auto` 裁掉。**工作流的底部状态栏/进度条一直落在可视区外**，
探针读 `textContent` 照样能过，所以谁都没发现。修法：`.as { height: 100% }`。
判据：`document.querySelector('.as').getBoundingClientRect().height === innerHeight - 56`。

### 51-2 naive-ui 下拉项只认真实鼠标事件，`el.click()` 不触发 `@select`
自绘的 `.n-dropdown-option` 上绑的是真实指针事件链路，`HTMLElement.click()` 调它没用——菜单会开、点了没反应。
探针要选下拉项必须：取 `getBoundingClientRect()` 中心 → `mouse.move/down/up`。
（同批踩到的另一面：`n-dropdown` 的 **trigger** 用 `.click()` 是能开的，别一起改掉。）

### 51-3 `n-modal preset="dialog"` 的根节点是 `.n-dialog`，不是 `.n-modal`
`preset="card"` 才有 `.n-modal`。写选择器 `.n-modal` 找对话框 → 永远拿到 null，看着像"确认框没弹出来"。
另外项目**只有 `n-message-provider`，没有 `n-dialog-provider`** → `useDialog()` 会直接抛错，确认框一律用 `n-modal preset="dialog"`。

### 51-4 改按钮文案 = 改探针契约（「⏹ 停止」→「停止」点空了）
去 emoji 时把 `⏹ 停止` 改成 `停止`，`_e2e_stopflow` 里 `textContent.includes('⏹ 停止')` 找不到按钮 →
**静默不点**，随后 7 项断言连环失败（节点一直 ⏳、停止按钮不消失）。表面像"停止功能坏了"，其实是探针文本漂移。
规矩：改任何按钮/标题文案前 `grep` 探针；改完全套跑一遍，别只看新探针。

### 51-5 原生 `<select>` 的 value 没落在任何 option 上 → 空框，不是"没数据"
老缓存里 `write/assemble` 没有 `styleProfileId` 字段（`undefined`），`<option value="">无（…）</option>` 匹配不上
`undefined`，浏览器就渲染成空白框，用户以为下拉坏了。setup 里补 `''` 即可。

### 51-6 12 个类名从来没写过样式：白底默认按钮 = 「一眼 AI 生成风」
`.wf-mini` / `.wf-add` / `.wf-upload` / `.wf-lib` / `.wf-mode` / `.wf-mode-opt` / `.wf-imgrow`
/ `.wf-result` / `.wf-exported` / `.wf-chip-gen` / `.wf-comps` / `.wf-comp-grid` 在模板里用了很久，
CSS 里一条都没有 → 深色卡上摆着浏览器默认的浅灰按钮，`.wf-imgrow` 还没 `display:flex`
（输入框 100% 宽 → ✕ 换行到下一行）。**新增 class 前先 grep 一遍 CSS**，别默认它"应该有人写过"。

### 51-7 状态色条用 `::before` + `overflow:hidden`，注意别被 resize 手柄压住
`.wf-node::before { position:absolute; left:0; top:0; bottom:0; width:3px }` 会被 `.wf-rs`（z-index:6）盖住左边缘一段，
所以给色条 `z-index:4`；卡片本身 `overflow:hidden`，圆角处的裁切是想要的效果。
状态色不要写回 `border-color`（那会跟选中态抢），只在色条 + `.wf-status` 上表达。

### 51-8（A1）`normalizeTopLevel` 只收集顶层 `<section>` → 顶层 p/h2/ul/img 和 `<style>` 全部被吞
装配 Agent 的输出**不保证**顶层全是 section：夹一段 `<p>尾签</p>`、一个 `<h2>`、或者外面套一层 `<div>` 都很常见。
旧实现 `if (tag==='SECTION') push else if (DIV) 递归` 对 `<p>` 什么都不做 = 静默删除。
用户那次真实运行 430 字进、268 字出，就是这个。
修法见 `frontend/src/utils/articleHtml.js`：全内容收编 + `<style>` 单独收集 + **汉字数守恒断言**（不等就回退原 HTML）。
⚠️ 判"守恒"要剥掉 `<style>/<script>` 再数汉字（`cjkCount()` 已处理），否则收编时把 style 摘出去会误判成丢字。
⚠️ 探针要测**真实实现**：`?sgdebug=1` 时把 `window.__sgNormalize` 挂出来，别在探针里抄一份逻辑（抄的那份永远绿）。

---

## 第 53 批（2026-11-28）· A2 装配守恒闸门 + D1 真实 E2E

### 53-1 推理型模型：`finish_reason=length` + `content` 空串 = max_tokens 被 reasoning 吃光
实测（`api.deepseek.com` / `deepseek-flash`，装配轮2）：
`usage = {prompt 5590, completion 8192, reasoning_tokens 8192}`，`reasoning_content` 15722 字，`content` **0 字**。
不是模型拒绝、不是网络问题 —— 它先把 8K 预算全花在"想"上，正文一个字没轮到。
- 判据：`finish=length` 且 `len(content)==0` 且 `reasoning_tokens == max_tokens`。
- 修法：装配轮2 把 `max_tokens` 提到 24576（直连实测 16384/24576 均被接受），并在 `_chat_impl` 的 meta 里
  记 `usage` 与 `reasoning_len`。若上游 400，调用侧自动退回模型默认值（不许"想给长输出"反而全挂）。
- **不要**把这种空返回当成功：路由会拿到空 HTML，预览/导出连锁失败（D1 首次跑就踩到）。

### 53-2 截断处理顺序：先修骨架、再补原文，最后才谈告警
旧行为只有一句"文章可能不全"的告警，用户拿到的是残篇。正确顺序：
① `repair_truncated()`：砍掉末尾半个标签 → 补 `</p>` → 补 `</section>`（数量差）；
② `audit()` 找缺失段 → `backfill()` 按句补；
③ 仍不达标才把告警推到卡片上。
⚠️ 截断时**允许全量回填**（模型确实没写出来）；未截断却大面积对不上，多半是整篇改写，补原文会重复 → 只告警。

### 53-3 回填要按句，不要按段
整段回填的前提是"AI 一段都没写"。实测更常见的是**段落只丢了后半句**（如"期末统计 3.12→3.48"这类数据句）。
按段补 → 成品里同一段出现两遍；按句补只补缺的句子，`count(段首 10 字)` 仍为 1。
单测里专门断言：补回片段不含已存在的首句、已存在的首句在成品里只出现一次。

### 53-4 分母也要剥【插图N】标记
`cjk_count(article)` 会把「插图」两字算进应保留字数（每个配图位 +3 字，4 个位就 +12），
保留率被系统性低估。`audit()` 的 before 已改成 `cjk_count(_MARKER_RE.sub("", article))`。

### 53-5 默认画布上「主题分析」和「写作」是重叠的
默认坐标 theme(500,120) / write(500,460)，而主题分析卡展开后高 500+ px → 两张卡直接叠在一起，
第一眼就是"这面板怎么糊在一起"。已改成 theme(470,20) / write(470,640)，其余节点整体右移。
判断节点是否重叠别靠眼：读 `getBoundingClientRect()` 两两求交。

### 53-6 点「继续」之后没人刷新状态行
`statusText` 只在 `execOne`（单步）和 `runAll` 的 `finally` 里写。图片节点 waiting → 用户点「继续」→
下游跑完，状态行仍停在「等待你操作：图片编排」。修法：`continueFromImage()` 结束时同样
`statusText = summarizeRun().text`。探针里加了一条断言：跑完后 `.awf-status` 不得含「等待你操作」。

### 53-7 真实 E2E 探针里「不注入自制 HTML」怎么落地
- 只做两件事：在主题输入框真实打字、点按钮；其余全部读接口返回（`page.on('response')`）+ 读库（`GET /api/articles/{id}`）。
- 断言用「比例」而不是绝对值：V1/V2 = 导出汉字 / 写作汉字（装配会加小标题，>100% 属正常）。
- 拦截 `/api/user_settings`，避免把探针的工作流写进用户配置；`--sgdebug=1` 只为拿到 `window.__sgNormalize` 量 V3。

---

## 第 54 批（2026-11-28）· B1 画像体检/合并/文风落地 + B2 字号收敛

### 54-1 「挂了画像」不等于「画像生效」——要能一眼看出来
`list_profiles` 以前只给篇数和 stability，用户挂了一份 `facets.voice=false` 的画像，
以为写作会像自己，实际 `voice_hint` 返回空、一个字没进 prompt。
现在返回 `voice_ready` / `layout_ready` / `dims`，下拉直接写「配色·版式·结构」「文风」，
挂错就在卡片里直说，并给一键合并。

### 54-2 合并画像：base 只能有一个来源
两份画像的 `model.base`（组件词汇/参数区间/consensus）不能混——compose 全按 base 走。
规则：**base 取版式维度最多的那份**，其余维度（尤其 voice 的 title_len/para_len/prose）
逐个从有数据的那份覆盖进来。facets 取并集，stability 取最弱（别让合并件显得比原件稳）。

### 54-3 文风约束会被系统提示顶掉
WRITE_PROMPT 里写死「每段 90~180 字」，而 voice 画像说「段落中位 19 字」——
模型听系统提示，输出照样是大段。修法：`_style_voice_block` 一并返回 voice 原始数据，
`generate-article` 用画像的 `para_len` 覆盖段落规则（`{para_rule}` 占位）。
实测：不覆盖时段落中位 40+；覆盖后 18/15，正文 52~96 段。

### 54-4 标题不产出，标题约束就是空话
写作接口以前只返回正文，导出标题恒为「AI 生成文章」，`voice_hint` 里那条「标题 12~26 字」无处落地。
现在 prompt 第一行写标题、代码保守拆分（6~40 字、非 `。！？，` 结尾），存进 `result.title`。
⚠️ 拆分要保守：宁可没标题，也不要把正文第一句当标题。

### 54-5 字号收敛只收「文字」，不收装饰
`text_sizes` 里 9/10/11px 是角标/水印/注脚，把它们吸到正文档会毁设计。
规则：**<12px 原样保留**，≥12px 吸到 `[body-3, body, body+5, body+10]` 四档；
验收指标另加 `body_text_sizes`（只看 ≥30 字的长文本）——全量档位永远收不干净，看它就误判。
本轮实测：正文 8 档 → 2 档，全量仍 6 档（含装饰）。

### 54-6 回填会把标点当内容补进去
`missing_fragments` 的尾巴 buffer 可能只剩一个 `”`（整段其实已在，只是短句窗口没命中），
于是成品里多出一个孤零零的引号。修法：片段里 `cjk_count < 4` 的一律丢弃。

---

## 第 55 批（2026-11-28）· C1 微信清洗器 + C3 装饰动画

### 55-1 微信不是"不支持动画"，它只认 SMIL，而且会**静默**剥
`<style>` / `@keyframes` / `inline animation` / `id` / `class` / `script` 全剥，不报错。
最坑的是「animation + opacity:0」的淡入块：动画被剥掉后元素永远停在 0，发出去就是一片空白。
所以清洗器剥 `animation` 时必须同时把 `opacity:0` 摆成 1 —— 这叫"保留静态终态"，不是可选优化。

### 55-2 清洗要放在"发出去那一刻"，不要放在装配时
本机预览需要 CSS 动画（用户要看到自己排的东西是活的），微信草稿才需要降级。
所以 `/api/ai/assemble-article` 只跑 `sanitize()` 拿 report（不替换 HTML），
真正替换在 `/api/wechat/import-draft` 里、建草稿前一步。装配时清洗＝用户预览里动画莫名消失。

### 55-3 别让 LLM 写 SMIL
白名单窄（无 id、无跨元素 `begin`、不支持 CSS、坐标手算），模型产出的 SMIL 十有八九被洗，
而且每次不一样、没法验收。确定性模板 + 主题色采样才是可测的：
banner（淡入+上浮，时间触发）、divider（呼吸，`repeatCount="999"`，**不能写 indefinite**）、
signature（`begin="click"` 同元素自触发）。

### 55-4 `inject()` 的插入锚点：第一个 `<section` 之前，不是第一个 `</section>` 之后
顶层 section 是平铺的，插在开标签前才是"文章最上面"。写成 `closes[0]` 时横幅会掉到第一段正文下面
（单测第一版就是这么挂的：断言"横幅在第 1 段之前"直接失败）。
另：`inject(..., sign_text=...)` 参数名要和 `build()` 一致，否则 `TypeError` 只在真跑时爆。

### 55-5 写作节点把 `title` 丢了（B1 的一半白做）
后端 `/api/ai/generate-article` 早就单独拆了 `title`，但前端 `runNode('write')` 只
`return { article, imageList }` → `data.result.title` 永远 undefined：
卡片上的真标题不显示、导出标题恒为「AI 生成文章」、C3 横幅只能走兜底。
**探针要断言"请求体里的值"，不是只看接口返回**（B1 当时只量了接口，所以没抓到）。

### 55-6 卡片宽度：`min-width` 撑不住内容，flex 列会按 max-content 长
`.wf-node` 原来是 `display:flex; flex-direction:column; min-width:400px` —— 没有宽度上限，
最宽子元素（9 个长组件标签）把它顶到 **1300px**，压住右侧预览节点。
`flex-wrap` 治不了这个：没有约束时 flex 根本不换行。正解是 `width: 400px`（inline `data.w` 仍可覆盖），
让子元素去换行/省略。量宽度用 `offsetWidth`，`getBoundingClientRect().width` 会被画布 zoom 缩放
（同一张卡空态量出 259、有内容量出 890，都是缩放后的值）。

### 55-7 SMIL 会"骗"过静态截图检查
`<g opacity="0">` + 淡入，截图时机早的话是空白。要么等动画结束再截图（`dur` 内），
要么断言 DOM 里的 `animate` 节点数 + 人眼看一张图两头对。本轮两种都做了：
接口 7 个、预览 iframe 7 个、截图里横幅红底白字可见。

---

## 第 56 批（2026-11-28）· C2 场景画板 → SMIL

### 56-1 场景板的动画不止一种存法，只认一种就"静默不出动画"
`layer.anim` 实际有四种形态：`{effect:'fadeInUp'}`（预设）、`{keyframes:[{prop,time,value}]}`（AE 式单属性帧，
现行模型）、`{keyframes:[{p, props}]}`（旧全属性帧）、`{keyframes:[{p, css}]}`（预设形帧）。
只读 `k.css` 的话，真实数据一条通道都读不到 —— 而且**不报错**，只是导出里一个 animate 都没有。
正解：统一解析成 `opacity/x/y/scale/rotate` 五条序列，再取时间并集当 keyTimes 逐点采样。

### 56-2 「有没有动画」的判据必须只有一个
`sceneToSvg` 里写成 `else if (l.anim && l.anim.keyframes.length)`，
而 `hasSmilAnim` 用的是通道解析（认得 effect 预设）→ 结果：**画板被换成了 svg，却一点动画都没有**
（preset 图层被跳过）。两个函数必须共用同一个谓词。

### 56-3 两条渲染链：屏幕走 CSS、导出走 SMIL，别只测一条
屏幕显示（SectionNodeView，CSS）和导出（Section.js renderHTML，SMIL）是两条渲染链。
要测"导出能不能播"，断言的是 `editor.getHTML()` 的产物，不是屏幕 DOM；
要测"用户看到的没变"，断言的是屏幕 DOM 里没有 svg。两条都要，只测一条会得出相反结论。

### 56-4 SMIL 的 keyTimes 硬要求：首 0 末 1
关键帧从 40% 开始时，不要把首帧硬拉到 0（那会提前开始动）。保留真实时间比例，
首帧之前用**默认值**（opacity 1 / x,y 0 / scale 1 / rotate 0）—— 与编辑器 CSS 的 hold 行为一致。

### 56-5 缩放要包两层 g，旋转不用
`type="scale"` 的缩放原点是 (0,0)：直接放会把图层甩出去。必须
`<g translate(cx cy)>` → scale 动画 → `<g translate(-cx -cy)>` → 内容。
`type="rotate"` 的 values 自带 `角度 cx cy`，不用包装。

### 56-6 转换只做确定性通道，别硬转
3D（perspective/rotateX/rotateY）、skew、matrix、width/height、background-position、
stroke-dashoffset、filter 在 SMIL 里没有等价物。硬转出来的是"动了但错位"，比不动更糟。
保留静态外观 + 写进 report，让用户知道哪一层不会动。

### 56-7 文本进 SVG 要自己折行
`<text>` 不会自动换行。按图层宽/字号估算每行字数（中文≈1 字宽，西文≈0.55），拆成 `<tspan>`，
并且必须做 XML 转义 —— 否则文本里的 `<` 会把整个 svg 结构打坏。

---

## 第 57 批（2026-11-28）· F2 深审：tiptap 渲染/序列化/查找

### 57-1 `setNodeMarkup` 的 attrs 是**整份替换**，漏一个键就丢一类数据
`rebuildSections` 只列了 style/html/children/box/anim，漏了 `meta` → 任何一次嵌套树操作
（拖嵌套块、写嵌套 box/anim/meta）都会把**全文所有顶层块**的隐藏/锁定/自定义名清成 null。
实测现象：把块设成"隐藏"，两秒后它自己又冒出来了。
`updateBlockByPath` 的顶层分支同样漏了 → 改图片圆角会把"隐藏"清掉。
**通则**：凡 `setNodeMarkup(pos, null, {...})`，第一件事是 `...(prev.attrs)`，再覆盖要改的键。

### 57-2 bake/unbake 必须**对称**：bake 会改写 box，unbake 就得试全部形态
`mergeBoxStyle` 在"自己有变换 / 有带变换的子积木"时会把 `box.h` 置空，还会追加
`width:max-content` 后缀；而 `unbakeBoxStyle` 只按**原 box** 算一份目标串去 `includes`，
永远匹配不上 → 整段 box CSS 沉淀进 `attrs.style`。
后果不是脏数据而已：文章存一次再打开，把角度转回 0，**导出里仍带 `transform:rotate(30deg)`**
和当年的 `height`，用户看到的就是"旋转撤不掉"。修法：候选 = (带h/不带h)×(居中/不居中)，
长串优先，循环剥（历史脏稿可能堆了多份）。后缀用 `/*sg:mwc*/` 标记精确剥。

### 57-3 就地编辑框是**快照**，文档被整体替换时必须丢弃它
`.sg-edit` 的内容只在 `enterEdit()` 时从 attrs 灌一次。切文章/导入/撤销把文档换掉后，
编辑框里还是旧内容；blur 时 `saveEdit()` 会把它 `updateAttributes` 回写 → **上一篇文章的内容写进新文章**。
对策：进编辑记"内容指纹"（html+children），watch 到不一致就丢弃缓冲、退出编辑（绝不回写）。
只在 html/children 变时退，style/box 变更（改颜色/尺寸）不能打断打字。

### 57-4 这个编辑器的正文**不在 PM 文档里**
积木是 `atom`，正文全在 `attrs.html`。所以任何"基于 `doc.textContent` / 文本 pos"的功能都是空转：
「查找」永远 0 命中（而且旧代码把 textContent 偏移当 PM pos，一旦命中会 `deleteRange` 到错误区间）。
`findAll` 必须走**积木树**（`collectSectionTree` + 递归 children），在每块 html 里按文本节点匹配，
命中记 `{path, nth}`，替换时重写该块 html —— 这样标签/属性永远不会被误伤。

### 57-5 `Number(x) ?? 0.2` 是永远不成立的兜底
`Number(undefined)` 是 `NaN` 不是 `null/undefined`，`??` 不触发；`Math.max(0, NaN)` 还是 NaN。
于是 `box-shadow: ... rgba(0,0,0,NaN)` 成了非法声明，浏览器**整条丢弃** → 阴影静默消失。
凡"缺省值"兜底，先 `Number.isFinite` 再夹。

### 57-6 扫描器自身的两个口径 bug（切片模式不可信）
① 切片模式只在切片内找引用 → 被切片外引用的导出全被误报"真死"（必须用全仓文本判引用）；
② `os.path.join(ROOT, slice)` 给的是混合分隔符，`p.startswith(base)` 永远 false → 切片永远"0 文件"。
改成 `rel(p).startswith(slice + '/')`。

---

## 第 58 批（2026-11-28）· F6 后端审查

### 58-1 正则只认一种标签形态 = 功能"静默没做"
`<img\s+src="([^"]+)"` 只匹配「src 紧跟 img 且双引号」。公众号草稿真实形态是
`<img class="rich_pages wxw-img" data-ratio="0.66" src="https://mmbiz.qpic.cn/…">` ——
属性顺序一变，整篇一张图都不会被本地化，防盗链把预览打成一片裂图，而且**没有任何报错**。
①② 先整标签匹配 `<img\b[^>]*>`，再在标签内单独找属性（兼容单引号、`data-src` 懒加载）。
**坑中坑**：`\bsrc` 会命中 `data-src` 里的 src（`-` 是非单词字符），必须写 `(?<![-\w])src`，
否则把懒加载地址就地改成 `/uploads/…` 却没补真 src → 图彻底不显示。

### 58-2 "先落地再校验" = 报应话术
`write_yaml` 原来先 `os.replace(tmp, yp)` 再 `yaml.safe_load(yp)`，失败时抛
「写入后 yaml 校验失败，已放弃本次修改」—— 文件**早就被覆盖了**，下次 ComfyUI 起不来。
凡是"校验/回滚"逻辑，校验必须在**写盘之前**（校验内存里的文本），或者在写盘前留原件用于回滚。

### 58-3 `async def` 里调同步重活 = 整站卡死
FastAPI 的 `async def` 端点跑在事件循环上，里面直接调同步函数（扫 4000 文件 / 读 safetensors 头 /
建几千个硬链接 / 起子进程）会把**整个后端**冻住：编辑器自动保存、任务轮询、健康检查全排队。
重活一律 `run_in_threadpool`。**例外**：tkinter 有线程亲和性，换线程建根窗口会偶发
`Tcl_AsyncDelete: async handler deleted by the wrong thread` 直接崩进程 → `/pick` 故意留在主线程。

### 58-4 恒真式防护（看起来在拦，其实是装饰）
`if field not in inputs and field not in helper(api, node)` —— helper 返回的就是 `inputs.keys()`，
第二个条件恒假，整句等价于 `if field not in inputs`。写"多重校验"时先问一句：
这两个条件有没有可能同时不同？`invalidate_object_info()` 也是同类（定义了、从没被调用）。

### 58-5 参数采样了但没人消费
`divider_every` 采样 5/6/7、写进 `layout_plan` 给前端看，`compose()` 里却写死 `i % 6`。
**判据**：凡是"随机采样/表单可调"的参数，都要 grep 出消费点；只在输出里回显 = 假开关。

### 58-6 探针判据会随功能增强而"假红"
`_e2e_ai_notice` 的 C1 断言「清空默认绑定 → 必须有红字」。第 47 批加了 `available_models`
回落链之后，清掉 `default_model` 也会回落并真的跑通 —— 探针一直判失败，代码其实是对的。
探针要守**契约**（不许既无红字也无产出），不要守某个当时的实现路径。

### 58-7 `img.save(入参路径)` 是定时炸弹
`img2img` 缩放后原地覆盖 `input_image_path`。现在调用方都传临时文件才没出事，
但签名允许传用户原图 —— 一旦有人这么用，用户图片被永久降采样。写到临时副本再拷。

### 58-8 局部坐标系契约：pathD 的原点 = viewBox 左上角，不是图层左边
path 图层的渲染是 `<svg viewBox="0 0 w h"><path d="…"/></svg>`，`d` 的坐标就在这个 box 里；
而文字图层 `.ss-tx` 是 flex 居中。给"文字转形状"算位置时，**居中量不能烘进 pathD**
（烘进去 = 字形跑到 viewBox 外面被裁掉，用户看到的是"转换完图形不见了"），
正确做法是 pathD 以 (0,0) 起、位置按框内居中反推到图层的 x/y。
同类判断：任何"生成路径/生成图形再塞进固定 viewBox"的地方，先问清 d 的原点是谁。

### 58-9 动画的"实际时长"≠ duration：times 类动作会把时间轴拉长
shake / wave / bounce 的关键帧是 `duration × times`，而 `compileSmil` 里时钟只前进 `duration`。
后果不是"少播几下"，而是**后一个动作提前开始**，两个 `animateTransform` 抢同一个 `transform`
属性 → 画面在抖的过程中"跳走"。判据：任何"看起来有时长参数"的动画，都要问一句
"它真正播完是什么时候"，并把 `clock.t` 推到那个时刻（`subCursorDur` 也要同一口径，
否则 forever 里又会错开）。
同类检查：`translateKeyframes` 返回的关键帧末时刻就是真相，别再单独算一遍 duration。

### 58-10 采样了参数却不消费 = 假开关（bounce 的「次」）
`bounce` 面板有「次」，SMIL 路径完全忽略它、CSS 路径只是 `dur = duration × times`（一次弹跳放慢 N 倍）。
用户设 3 次，看到的是"一次、很慢"。判据同 §5 的 `divider_every`：**随机/表单参数必须 grep 到消费点**，
只在时长上乘一下不算消费。修法是把曲线重复 N 次（关键帧 ×N），两条链一起改。

### 58-11 `<style>` 是页面级的：模板里写死的类名会互相覆盖
`svgboardToHtml` 用 `.sgx-content { display:none }`。一篇文章里放两块 SVG 画板时，后一块的 `<style>`
会把**前一块**（尤其 auto 模式那块）的内容永久隐藏 —— 而且看起来像"内容丢了"，完全查不到动画代码上。
凡"生成 HTML 里带 `<style>`"的组件，类名/id 一律按组件实例唯一化（`xxx-<uid>`），
`@keyframes` 名可以共享（内容相同），但**选择器不能**。

### 58-12 只绑了 handler、没写函数：静默半成品
`PptStudio` 21 处 `@change="apply"`、`ScratchStudio` 的 `pickSvg` / `onSvgFile` / `ref="svgInput"`
—— 函数根本不存在。表现分两种：① 有 `@change` 的在控制台刷 `_ctx.apply is not a function`（用户看不到，
但值靠 v-model 侥幸生效）；② 纯按钮的直接"点了毫无反应"，连报错都没有。
**静态扫描很好用**：抽出 `<template>` 里所有 `@event="ident"` 的单标识符，再比对 `<script>` 里的
`function/const/let` 与 import —— 全项目只查出这两个文件（其余都是 v-for 循环变量，属误报）。
这类检查应当进 F7 的常规体检。

### 58-13 相对路径 `uploads/x.png` 只在"站点根"成立
后端图片 `filepath` 是 `uploads/xxx.png`（无前导斜杠）。直接塞进 `src` 在 `/` 页面能显示，
换路由/子路径/导出后就是裂图，而预览里"刚好"是对的 → 极难发现。统一补 `/`，
或走 `_local_to_full_url`（发布链已经这么做了）。

### 58-14 导出链和屏幕链是两套代码，必须分别验
同一个动画在 `SectionNodeView`（屏幕，CSS+JS）与 `Section.renderHTML`（导出，内联+SMIL）里走不同分支。
这次发现的"点/悬停触发导出后完全不动"就只在导出链上：屏幕链有 JS 加 class，导出链只写了一条
永远匹配不上的 `.sg-anim-click-*` 规则。**判据**：每加一个触发方式/动画能力，都要问
"公众号里这一条靠什么机制生效"，并把导出链的验证写进探针（`_e2e_anim_export.mjs`）。

---

## 第 59 批（2026-11-28）· F4 工作流与 AI 面板

### 59-1 数据里存绝对 URL = 已经把生产数据写坏（render-only 转换）
`AiWorkflow.vue` 在 `apply-preview` / `preview` / `export` / `apply-export` 四处把
`/uploads/x.png` 拼成 `http://localhost:8000/uploads/x.png` 再 `POST /api/articles` 落库。
后果：换端口、换机器、发给别人 → 全裂图；而**编辑器自己"刚好"是好的**（因为它也在这个 origin 上）。
实测库里已有 3 篇（#5 / #8 / #130）中招。**铁律：`content` 永远只存相对路径，绝对化只能发生在渲染层**
（`WorkflowNode.noRefImg` 里做，且先反绝对化再绝对化，幂等）。写库前统一过 `unabsolutizeLocal(html)`。
判据：任何 `location.origin` 出现的位置，问一句"这个字符串会不会被保存/发出"。

### 59-2 防抖回调里重新计算 key：切模式时最后一笔编辑落到错的地方
`persistFlow()` 是 500ms 防抖，回调里才调 `flowKey()`。用户改完立刻点"发布流" → `flowMode` 变了 →
回调执行时 key 已经是新模式 → 上一笔编辑写进了**另一个模式**的 storage。
修法：`switchFlowMode` 里先 `flushSaveNow()`（clearTimeout + 立即写）再改 mode。
同源问题：`loadFlow` / `clearFlow` / `onHistorySelect` / `saveFlow` 都要先 flush，
否则挂起的定时器会在清空/覆盖之后把旧数据反盖回来。

### 59-3 把 VueFlow 的渲染缓存一起持久化：体积 + 恢复后连线错位
`nodes.value` 每一项都挂着 `dimensions / handleBounds / computedPosition / events / dragging / resizing /
initialized / isParent / selected`。`cleanFlow()` 以前只给撤销快照用，存盘走的是原对象 → 存了一堆无用的
几何/句柄信息，且**恢复时用旧尺寸算锚点**，节点内部布局一变就连线端点飘到旧位置（"线画歪了/断了"）。
修法：所有写盘路径统一 `cleanFlow()`；恢复/切换后调一次 `vf.updateNodeInternals(ids)`（延迟 ~300ms 等 DOM 落定）。
判据：凡第三方图/表组件的 store 对象，存盘前必须过一遍白名单洗字段。

### 59-4 `computed` 包着非响应式对象 = 永远不重算
`AnimPanel` 的 `isBoard` 以前是 `computed(() => store.getActiveSectionAnim())`，而它读的是
`editor.state.doc` —— ProseMirror 文档**不是 Vue 响应式的**，computed 只在 `activeSectionPath/Pos`
变化时才重算。表现：插入画板后动画面板仍显示"选择动画效果"（把画板当普通积木），静态探测完全看不出来。
修法：① store `setActiveSectionAnim` 里 `boxRevision.value++`（语义本来就是"文档被别的路径改了"）；
② 面板 `watch(() => store.boxRevision)` 重新加载；③ 写路径用实时函数 `boardKindNow()` 而不是缓存的 computed；
④ `selfWriting` 标记避免自己写自己触发重载。**通则：任何 `computed` 的数据源必须能在 `editor.on('update')` 之外被 bump。**

### 59-5 naive-ui 下拉/弹层只认真实鼠标事件
`element.click()` 不触发 `@select`，也不会弹出 `n-modal` 的确认框。探针必须取 `getBoundingClientRect()`
再 `page.mouse.click(cx, cy)`；标签文本在 `.n-dropdown-option-body__label`，**可点的容器是 `.n-dropdown-option`**，
两者搞混会"找到了元素但点了没反应"。同理 `page.click(el, {clickCount:2})` 不产生 `dblclick`。

### 59-6 图片本地化只换 `src`：`data-src` 留着原始 CDN 地址
微信图文常带 `src="https://mmbiz.qpic.cn/..." data-src="https://mmbiz.qpic.cn/..."` 双写。
`_download_remote_images` 的 `_swap` 以前只替换 `src`，`data-src` 原样保留 → 微信侧懒加载优先用 `data-src`，
图片照样打不开（本地已经有一份，白下）。修法：`src` 被本地化时同步折叠 `data-src`。
历史数据同理要一次性清洗（#8 有 16 处）。判据：凡是"同一资源两个属性"的写法（src/data-src、href/data-href），
替换必须成对。

## 第 60 批（2026-11-28）· F5 视图与工具审查

### 60-1 `n-upload` 的 `onChange` 是**累计列表**，遍历 `fileList` 必然重复上传
naive-ui `doChange()` 把合并后的 `fileListAfterChange` 传给 `onChange`，且**每新增一个文件回调一次**。
模板若只写 `@change="handleUpload"` 而没写 `v-model:file-list`，这个列表只增不减 ——
于是"遍历 `fileList` 逐个上传"会在选第 2 个文件时把第 1 个再传一遍（选 5 张进 15 张）。
判据：**上传回调只认参数里的单个 `file`**，永远不要遍历 `fileList`。
（这个 bug 的隐蔽性在于"选 1 张完全正常"，只有连选两次才暴露。）

### 60-2 前端"看起来有入口"的功能可能从来没成功过：按后端签名逐个核对
`Scraper` 的「下载选中」自上线起 100% 失败：后端 `async def download_images(urls: list[str], ...)`
要求**裸 JSON 数组**，前端发的是 `{urls: [...]}` → 稳定 422 `list_type`。
它不是回归、没人报过，因为所有人点一次看到"失败"就以为是自己网络问题。
判据：**凡是"边界功能 + 出错时不带后端原因"的组合，都要把请求体和后端签名并排贴出来核一遍**；
顺手在探针里加"旧写法必须被 422 拒"的反向断言，防止有人改回去。

### 60-3 把 HTML 属性语法拼进 CSS：整条声明被静默丢弃
`formatHtml` 的导出模式要把文章背景刷到 `body` 上，写法是
`` `body { … ${bgStyle.slice(1)} }` ``，而 `bgStyle` 是 ` style="background:#f5f5f5"`。
`slice(1)` 只去掉前导空格，于是 CSS 里出现 `body { … style="background:#f5f5f5"}` ——
浏览器遇到未知 token **整条声明作废**，背景从来没生效过，且不报任何错。
判据：**同一份"值"要同时进 CSS 和 HTML 时，产两个变量**（`bgCss` 给 CSS、`bgStyle` 给标签），不要切片复用。

### 60-4 数据字段被当成 CSS 值用：`##ffffff` 不会报错，只会白
模板库的色卡直接 `:style="{ background: c }"`，而 `c` 来自后端的 `colors` 字段，实际值是
`##ffffff` / `#059669（emerald-600）` / `#34D399 / #6EE7B7 / #A7F3D0` —— 65 个色卡全白。
非法颜色值**不抛异常、不进 console**，只是不生效。
判据：**凡是把外部字符串塞进 style 的地方，先用正则抽合法值**（`/#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b/g`），
抽不出来就不要渲染那个元素，别渲染一个白块。

### 60-5 离线优先：远端清单的超时会摊在每次请求上
`load_comfy_manifest()` 先拉 `DEFAULT_COMFY_MANIFEST_URL`（本 build 里指向不存在的 Release），
吃满 5 s 超时才回落本地 `comfy_manifest.json` → 「检查 ComfyUI 更新」每次卡 5.1 s。
修法：**本地清单存在且不是占位 URL 就立刻返回**，只有本地缺失才走远端。改后 101–116 ms。
判据：**"本地有兜底"的远端调用，顺序必须本地优先**；远端只负责"本地没有时补一份"。

### 60-6 `catch` 里改写已有结论 = 把"网断了"伪装成"你没配"
`checkComfyUpdate` 失败时执行 `source = 'none'`，界面于是显示「未配置更新源」——
用户会去翻设置找配置，而真实原因只是 HTTP 500。同时 `fetch` 后没查 `r.ok`，500 的响应体被当成功解析。
修法：`if (!r.ok) throw`；`catch` 只弹**明确错误**，**不动**已落定的结论。
判据：**错误状态与业务状态必须是两个变量**；catch 只碰前者。

### 60-7 `Promise.all` 里混装"核心"与"附加"接口，一损俱损
`Settings.checkUpdate` 把 `/api/version`（拿当前版本号）和 `/api/check_update`（查有没有新版）
塞进同一个 `Promise.all` —— 前者抖一下就整体报"检查更新失败"。
判据：**结论性接口与装饰性接口分开容错**，装饰性失败只降级显示（保持原值），不要污染结论。

### 60-8 危险按钮的 props 少写一个冒号 = 传了个字符串
`positive-button-props="{ type: 'error' }"`（无冒号）传的是字面量字符串，按钮不会变红，也不报错。
判据：Vue 模板里**凡是给 props 传对象/数组/布尔/数字，必须有 `:`**；可以 grep `-props="` 做一次全量体检。

### 60-9 批量操作的提示必须数成功数，不能用选中数
废稿区 `batchRestore` 里 `Promise.all` 吞掉单个失败，然后无条件 `已恢复 ${ids.length} 篇` ——
用户以为全好了，其实可能一篇都没恢复。判据：**批量操作一律 `ok/N`**，全成时才说全成。

### 60-10 同一个 id 空间混用 = 永远不会匹配的"空壳实现"
`TemplateLibrary.deleteSelectedComp()` 拿"导入索引"的值比 `my_components` 的 id —— 两个集合永不重叠，
函数永远删 0 条并弹一句"已删除"。这类代码**不报错、不崩溃**，只能靠读代码发现。
判据：**凡是 `filter/includes` 的对象来自两个不同来源，先问"它们真的是同一套 id 吗"**。

### 60-11 错误提示渲染在触发点视野之外
`StyleLibrary` 的 `err` 只渲染在顶部"新建风格"卡片里，而「生成变体」按钮在下方详情区 ——
点了没反应（错误确实渲染了，只是屏幕外）。判据：**错误提示要在触发点附近也有一份**，
或统一走全局 toast；"同一份 err 只在一个位置渲染"是多面板页面的常见坑。

## 第 61 批（2026-11-28）· F7 构建 / 启动器 / 探针集合

### 61-1 同一个版本号有两个真相源 → 产出"文件名与包内不一致"的包
`build_dist.ps1` 里 zip 名读 `$V2\VERSION.txt`，而**进包的** `VERSION.txt` 却是 `$SRC` 优先。
两棵树一漂移（当时 SRC=3.0.0 / V2=3.1.0），就产出「文件名 3.1.0 / 包内 3.0.0」的包，
装完用户看到的版本和文件名对不上，而构建**全程一声不响**。
判据：**凡是"取值决定产物名"的地方，必须和"真正进产物的那个值"用同一个表达式**；
并在打包中段加一条断言（进包的 != 名字里的 → `throw`）。宁可构建失败，别产出对不上号的包。
更一般地：**校验范围要覆盖所有消费方**。`_sync_version.py` 只校验了 `package.json` 和 `comfyui_version.txt`，
漏了启动器树 —— 而 exe 的 ProductVersion / 面板版本标签 / zip 名都从那儿取。

### 61-2 探针默认端口写的是已作废端口 = 整套探针"跑不动"
121 套探针里 **66 套**默认 `PROBE_BASE='http://localhost:8010'`，而 8010 早在第 47 批就彻底作废。
后果不是"某个用例挂"，而是**不显式传 `PROBE_BASE` 就一个都跑不起来**，
于是大家习惯性只跑少数几个"记得要传环境变量"的，其余长期没人跑（腐坏就藏在这里）。
判据：**默认值必须是"本机正确时就能跑通"的那个值**；改端口时 `grep` 全仓连带注释一起改，
别只改文档。迁移完跑一遍 `grep 8010` 应为 0 命中。

### 61-3 候选链会让"假 Key 必须失败"这类探针永远假红
`_e2e_ai_panel_v2` 的 A6/A7 绑一个假 Key 模型，断言"必须返回可读错误"。
但只要该功能的 `available_models`（回落链）里还有真实可用模型，主候选失败后会**自动回落并成功**，
返回的是一篇真文章 —— 断言当然红。
这是**探针隔离不足**，不是产品缺陷（主失败→回落成功正是候选链该做的事，A8 的用量记录就是证据）。
修法：测"必须失败"的用例时，把回落链也一起清空（`available_models: [mid]`），收尾再还原。
⚠️ 顺带记一条产品侧的真 bug：`DELETE /api/ai-config/models/{id}` 以前只清 `default_model`，
**没清 `available_models`** → 删掉的模型在回落链里留下孤儿 id，
这就是第 47 批"AI 写文章必失败"的同源根因。已修为两处都清。

### 61-4 探针别断言"环境恰好满足"
`_e2e_time_tz` 断言"第一篇文章必须跨日界"（本地日期 != UTC 日期）才有区分度。
但 UTC+8 下，`updated_at` 落在本地 08:00–24:00 时两者**本来就相同** → 早上跑绿、晚上跑红，
看起来像回归，其实是探针把"环境假设"当成了"产品行为"。
判据：**探针里凡出现"必须恰好…""一定能看到…"，先问这个前提是谁保证的**。
正确写法：把强断言降级为"满足前提才加强，不满足就如实标注跳过"，真正的判据（显示==本地日期）保持硬断言。

### 61-5 bat 块内注释的真实红线是"括号配平"，不是"不许出现 rem"
`start.bat` 有一行 `rem` 落在 `( )` 块里。项目规矩写的是"bat 块内三禁（goto / echo 半角括号 / 注释）"，
按字面它违规；但**实测该行括号配平、脚本正常跑完**。
真正的失效机制是：cmd 解析整块时，未配对的 `(`/`)` 会打乱块边界（注释里的 `(` 不转义就会参与计数）。
判据：守住"括号配平"这条**机制**，而不是死记"不许写注释"这条**表象**；
脚本化检查时只报"块内 rem/echo 且括号不配平"的行，别报全部注释（否则 210 条噪音里真问题被淹没）。

### 61-6 生成物要验"逐字节一致"，别只看时间戳
`ContentStudioLauncher.ps1` 是 `gen_launcher.ps1` 的产物（内嵌 start.bat/panel.ps1/hide-console.ps1 的 base64）。
"产物比源新"不能证明没腐坏。可靠做法：**解出 base64 → sha256 → 与三个源文件比对**，
再确认 0 个未替换的 `__*_B64__` 占位符。本轮实测三者全等（fc747826fd6d / b2dcf95269f5 / 8019a1718bf5）。
判据：**内嵌/打包类生成链，校验一律用"内容哈希相等"，不用 mtime。**
## 第 62 批（2026-11-28）· 死码清理与依赖瘦身

### 62-1 判定"死码"必须把调用图走到底，"外部没 import"不等于死
我第一轮把 `keyframePropsToCss` / `customAnimToCss` / `interpolateProp` 都当成死码，理由是"外部零引用"。
实际调用图是：`sceneToHtml → sceneStyleBlock → customAnimToCss → interpolateProp / keyframePropsToCss`，
而 `sceneToHtml` 被 `Section.js` / `SectionNodeView.vue` 用 —— **整条链是活的**。
它们只是"导出名对外没人引用"，函数体在跑。
反过来也有镜像陷阱：`layerInnerHtml` 外部零引用、内部只有一个调用者 `scratchToHtml`，而 `scratchToHtml` 自己也是死的
→ **两个一起删才对**；只删外层会留下"内部零调用"的新孤儿。
判据：**删函数前先列出"谁调它"和"它调谁"两侧清单**，两侧都空才是真死；
只删一端必然留下半条死链（下一轮又会被当成"新发现"）。

### 62-2 `package.json` 里有 ≠ 产物里有：谈"省包体"前必须 `grep dist`
我一度写"删掉 `animToGsap` 后可移除 `gsap` 依赖，能省不少包体"——**这句话是错的**。
实测 `grep gsap dist/assets/*.js` = **0 命中**：Vite 只打包被 import 的模块，`gsap` 从来没进过 bundle。
删它省的是 `node_modules` 的 7 MB 磁盘 + `npm install` 时间，**产物体积一个字节都不变**。
判据：**凡是声称"删除依赖能减小包体"，先 `grep` 构建产物**；否则就是在拿错误理由推动一次有风险的改动。
（本次一共清了 6 个包 / 约 15 MB 磁盘，卸载后 build 产物哈希**完全不变**，正好反向证实它们本就不在包里。）

### 62-3 静态扫描"未使用依赖"会误报动态 import 与 peer 依赖
同一轮扫描报告 10 个包"零引用"，其中：
- `@imgly/background-removal` / `compressorjs` —— **在用的**，写法是 `await import('...')`，正则不匹配 `import(`；
- `@tiptap/pm` / `@tiptap/extensions` —— **必须留**，它们是 `@tiptap/core`、`@tiptap/vue-3`、`starter-kit`、
  以及五个 extension 包的 **peerDependency**，删了构建直接挂。
判据：**"未使用依赖"的结论必须逐个人工复核三件事**：①有没有动态 `import()` ②有没有 `import * as`
③是不是别人的 peerDependency。三条都排掉才能 `npm uninstall`。

### 62-4 本工程没有 `n-dialog-provider`，`useDialog()` 会直接抛错
`App.vue` 只挂了 `n-message-provider`（`placement="top-right" duration=2200`）。
想加"清空前二次确认"时顺手写了 `useDialog()`，运行时立刻 injection 缺失。
**确认框统一用 `n-popconfirm`**（工程内已有大量用例：删文章、批删、危险操作）。
判据：**要引入某个 naive composable 之前，先 grep 对应的 provider 有没有挂**；
`useMessage` / `useDialog` / `useNotification` / `useLoadingBar` 各自需要独立的 `n-*-provider`。

### 62-5 naive-ui 默认语言是英文：探针别按中文文字点"确定"
popconfirm 的正按钮文案是 **`Confirm` / `Cancel`**（不是"确定/取消"），因为没配 `n-config-provider :locale`。
探针里 `find(x => /确定|确认/.test(...))` 会返回 `undefined` → 点了没反应 → 误判"功能坏了"。
判据：**点 naive 的内置按钮一律按类名**（`.n-popconfirm__action .n-button--primary-type`），
不按可见文字；文字会随语言包变，类名不会。

### 62-6 "导入了却从没调用"是功能缺口，不是死码
`Editor.vue` 里 `import { ..., clearLog, ... } from '../utils/opLog.js'` —— `clearLog` 从来没被调用过，
而 `listLogKeys()` 全仓零引用。直觉是"删掉导入"，但真实问题是**"清空日志"这个功能压根没做**：
日志按文章分组存 localStorage（每篇上限 1000 条），界面上只有"导出"、没有"清空"，长期使用会一直累积。
正确修法是**接上入口**（`清日志` 按钮 + popconfirm + 禁用态显示 0 组），而不是删掉那两个函数。
判据：**遇到"导入未使用"，先问"是不是功能漏做了"**；纯手滑的导入（改名残留）才删。

### 62-7 删除的验收标准是"构建成功 + 该模块的专用探针通过"，不是"文件没了"
删 `animPresets` 一大片函数时，`node --check` 只保语法；真正证明没删错的是
`_e2e_anim_export` 10/0、`_e2e_anim_c3` 31/0、`_e2e_scene_smil_c2` 23/0、`_e2e_ppt_board` 10/0、`_e2e_anim_panes` 10/0 ——
这些探针走的是**真实的导出/播放链路**，删掉活函数立刻会红。
⚠️ 另记一条探针超时陷阱：`_e2e_scene_smil_c2` 启动慢（要等 SMIL 渲染），**240 s 会 SIGTERM 误判为挂**，
给到 300 s 就是 23/0。超时阈值别一刀切。

---

## 第 63 批（2026-11-28 上午）· 版本号统一 + B 档接线 + C 档去 export

### 63-1 VERSION.txt 必须用 `write_bytes(b'3.0.0')` 写，不能用 Edit/echo
启动器用 `[System.IO.File]::ReadAllText(...).Trim()` 读它，面板把它直接拼成 `"v" + 内容`。
用 `Edit` 工具写会**静默补成 LF 结尾**（同 .bat 的坑），`echo >` 会带 CRLF 甚至 BOM ——
面板版本标签就会显示成 `v3.0.0` 后面挂个看不见的换行（或在某些字体下露出小方块）。
判据：**这一类"被机器严格解析的纯文本文件"一律走 Python `write_bytes`**，写完用
`repr(open(p,'rb').read())` 核实字节。

### 63-2 四镜像同步不能只改根：`_sync_v2_mirrors.py` 的 FILES 里含 VERSION.txt
`D:/content-studio-v2` 下 `VERSION.txt` 有 4 份（根 / staging / sandbox-fresh / output\ContentStudio-v2.1.1），
`_sync_v2_mirrors.py` 的 `FILES` 列表**包含** `VERSION.txt` → 改完根直接跑同步脚本即可，
不用手改四处。反过来说：**只改根不同步，`--check` 会报 `output\...=DIFF`**。

### 63-3 改版本号不必重编启动器 exe —— 但下次改就必须重编
`ContentStudioLauncher.exe` 的 FileVersion/ProductVersion 是**编译期**从 `V2\VERSION.txt` 读的。
本次从 3.1.0 改回 3.0.0 时 exe 内嵌值**本来就是 3.0.0**（上次编译时树上是 3.0.0），所以不用动。
⚠️ 反例：如果从 3.0.0 改成 3.1.0 就必须 `gen_launcher.ps1` + `build_launcher.ps1` 重编，
否则"面板显示 3.1.0、exe 属性里还是 3.0.0"。
核实命令：`(Get-Item 'D:/content-studio-v2/ContentStudioLauncher.exe').VersionInfo`。

### 63-4 加设置页页签会踩两套"恰好 3 个"的断言
`_e2e_nav` 的 N7.1 和 `_e2e_model_panel` 的 P1.1/P1.2 都硬断言设置页**恰好 3 个页签**、
且文案为 `AI 模型|生图后端|更新与备份`。加第 4 个 tab 必须**同时改这两处**，
否则功能没问题但探针红。判据：**动设置页 / 导航 / 模板页的 tab 结构前，先 `grep "页签\|tabs.length" _e2e_*.mjs`。**

### 63-5 面包屑的跳转不要用 `reanchorSelection`，用 `selectItem`
`store.reanchorSelection()` 只做一件事：把 `activeSectionDom` 指向当前选中（**不滚动、不动 overlay**）。
图层行点击走的是 `selectItem()`，它多做两件必要的事：`scrollIntoView` + 同步蓝框。
面包屑点祖先时用户期望"页面上真的跳过去"，所以必须复用 `selectItem`。
⚠️ 同时纠正一个历史误判：`reanchorSelection` **是存在的**（`stores/editor.js:1043` 定义、`:794` 导出），
之前删 `gotoLayerCrumb()` 时写的"调用了不存在的函数"是错的 —— 函数删得对（兜底分支确实空），理由是错的。

### 63-6 面包屑只在 `path.length >= 2` 时显示
顶层积木没有祖先可跳，给它显示 `正文 › 它自己` 纯属占高度（24px 白条）。
判据：**"面包屑/层级链"类 UI，根节点+唯一子节点的情况要单独短路**，别让"只有一节"的链渲染出来。

### 63-7 探针里断言 Vue 响应式数组，必须在 `page.evaluate` 内部判
`page.evaluate(() => window.__sgStore.activeSectionPath)` 返回的响应式数组经 CDP 序列化会变成
**`{"0":0}` 这种对象**，外层 `Array.isArray()` 恒 false → 误报"没生效"。
正确写法：在 evaluate 里就返回 `{isArray, len, first}`，外层只比数值。
同类：任何 Vue reactive/ref 包裹的结构（Set/Map/数组）跨 CDP 边界都会走 `toJSON` 或丢原型。

### 63-8 建"嵌套积木"测试文章，子积木必须是 `<section>`
`sectionTree.parseSectionElement` **只把 `<section>` 当子积木**，`<div>` 会被塞进父级的 `html` 字符串里。
探针造 3 层嵌套写成 `<section><div><div>` → 图层面板只有 1 行、`activeSectionPath=[0,0]` 根本不存在 →
后面所有面包屑断言连环失败。判据：**造嵌套结构一律 `<section>` 套 `<section>`**。

### 63-9 编辑器路由是 `/?open=<id>&sgdebug=1`，不是 `/editor/<id>`
写探针打开一篇文章要开 `__sgStore`，必须走 `/?open=<id>&sgdebug=1`（`onCreate` 里判
`location.search.includes('sgdebug')` 才挂全局）。写成 `/editor/<id>` 的结果是**页面能打开但 `__sgStore` 是 undefined**，
报错信息是 "Cannot set properties of undefined" —— 很容易误判成"store 没实现"。

### 63-10 去 `export` 的验证要覆盖命名空间导入
静态扫"这个名字在别的文件里出现过吗"**漏 `import * as ns`**。
本批用两条正则双查：`import { … } from '<mod>'` 逐个比对名单，以及
`import * as ns from '<mod>'` 后 `ns.<名字>` 的出现。两条都空才敢去 export。
最后仍要用 `npm run build` 硬验证（9.47s 通过）—— 构建器才是唯一的真相。

### 63-11 "仅本文件使用"里混着"全仓零引用"，处理方式不同
扫出 41 个候选，其中 31 个**文件内还在用**（只去 export 就够），
另 10 个是**彻底零引用**（`BOARD_TRANSITIONS`/`ANIM_PROPS`/`catName`/`wrapLayerHtml`/`isInside`/
`markBlockEditDirty`/`contentAabb`/`placeInnerFrame`/`hasCss`/`ALL_ICON_NAMES`）。
后者去 export 只是"标记为私有"，**不等于删除** —— 它们是 UI 尚未接的下拉项（转场效果/可动画属性），
将来接面板时还要用，删了就白写。判据：**零引用的"数据表/枚举"倾向保留，零引用的"函数"再判断。**

### 63-12 `pip install -e` 的 `build/lib` 不要从源码树里删
`backend/models/sam2_source/sam2-main/build/lib/sam2` 与主源码 25 个 .py 完全同构（790K），
看着像"能删的构建产物"。三件事都成立（打包链已排除 / 运行时走 site-packages 真实副本 / 被 .gitignore 忽略），
但**删它收益 0（2.7 MB）、风险非 0（有人重装 sam2 会在这棵树里 `pip install .`）**。
判据：**第三方源码树内的构建产物，清磁盘靠"打包时排除"，不要从源码树删。**

## 2026-11-29 · 第 73 批「皮肤层」实证坑

### 73-1 AI 写颜色值 = 每篇偏一点，全篇还不统一
让 AI 直接写 `#DC2626`，实测会得到荧光红/砖红混用，章节头和引文块还不同色。
改法：视觉参数全是**枚举**——AI 只能点名 `red-white` 这样的 id，色值由代码写死。
用户原话"只能试一把"＝**不许靠生成后看图再重来**，所以枚举 + 永不失败的 `resolve()` 是硬要求。

### 73-2 颜色和版式手势必须分开，否则互相覆盖
一开始想让 AI 的 skin 连颜色一起给，结果上游 `theme.colors.primary` 总把 AI 的值盖掉；
反过来让 AI 盖 theme，用户选的主题就失效。
定案：**theme 管颜色，skin 管 head/frame/texture**，两者正交，都生效。

### 73-3 暗色主题白底浅字（截图初看还以为正常！）
`terminal` 的 `ink=#E6EDF3`（为暗底设计），但 `D.card=#FFFFFF`（正文卡白底）。
`body_card`/`quote_blob` 直接用 `d.ink` → 白底浅字，几乎看不见。
修法：`D` 里分两对色——`d.ink/d.muted` 画在整篇底上，`d.card_ink/d.card_muted` 画在浅卡内。
**别全局替换 d.ink**：暗底上的章节头小字、图注、目录本来就该是浅色。
教训：暗色主题的验收**必须放大看卡片文字**，缩略图会骗人。

### 73-4 分割线"同一套"不等于"看着一种"
`divider_set_plan(seed, n=6)` 取 6 条不同线轮换，虽同族但一眼看出换了 6 次。
用户口径"最多两三种到顶"。改成 `divider_sequence(main_n=3, alt_n=1)`：
主+备两条，按 `[主,主,主,备]` 循环，主占 80%。

### 73-5 系统 python 没 numpy，素材库会静默退化
WorkBuddy 内置 python 3.13 无 numpy → `deco_library` 导入失败 →
渲染里 try 吞掉 → 分割线退化成 CSS 线，**不报错也不留痕**。
产线验收一律用项目 `.venv/Scripts/python.exe`。

### 73-6 皮肤解析必须放在 validate 之后
先让 `validate()` 统一 head，再由皮肤覆盖；否则 validate 报"head 混用"，
实际渲染却是统一的，日志和结果对不上。

### 74-1 差点覆盖老探针：`_test_a_batch.py` 早已存在
新批次写验收脚本前先 `ls` 同名文件 —— `_test_a_batch.py` 是 10 月的 SSRF 探针，
不是本批的。"A 批"这种通用名字极易撞车，新脚本用 `_test_skin_a.py` 这种带主题的名字。

### 74-2 改字距/行高必须同文对照，不能只看探针
把正文 15px/2/0.7px 改成 14px/1.75/1.5px 后，所有数值探针照样全绿，
但"好不好看"只有把**同一份 AI 输出**改前/改后并排截图才看得出来。
做法：留着上一批的 `raw73.json` + `live73.html`，改后重跑同一个 JSON 出 `a_batch_after.html`。

### 74-3 拼贴手势也要进"普通版式不重复"的账
`collage_budget=2` 直接指定 `collage_overlap`，导致 `[6,2,2]` 两组都拿同一种，
`check_matrix` 从 0/70 退化到 5/70（判据：普通版式重复）。
修法：第二组改用另一手势（`collage`），按 `used` 集合决定而不是按张数硬写。
**新增任何一种"普通版式"，都要同步想它在同一篇里出现两次怎么办。**

### 74-4 测试图不够会让断言假阴性
`_test_collage.py` 最初 7 张图分 3 章 × 3 张，第三章只剩 1 张 → 走 hair，
看起来"拼贴没生效"。**先打印 plan 里每组的实际张数和落点，再判断功能。**

### 75-1 卡片"没生效"可能是底色太白，不是组件没做
`D.tinted = lum(bg) < 0.965`。底色 `#FFFFFF`/`#FDFDF8` 过不了门槛 →
`card` 退化成 `pale`（极淡同色纸），白底叠淡纸＝没框。
用户说"通篇没框太胖"时，**先查所有皮肤的 bg 亮度和 tinted 判定**，
再怀疑组件。67 批的"有色底→白卡"机制依赖底色真的有色。

### 75-2 章级外框别再铺白底
框内背景保持透明，靠整篇底色对比；如果在框里再铺一层白，
就是"卡片叠卡片"，越套越胖 —— 和用户"太胖"的反馈完全相反。
外框 padding 也要比块内卡片小一档（12px vs 24px），它是"收"不是"撑"。

### 75-3 素材"没扒下来"的假象：本地路径进了导出 HTML
`deco_library.img_tag()` 原来写死 `url_path=/uploads/deco/collected/...`。
本地 dev server 能取到，所以开发期看不出问题；**导出到公众号后该路径不存在 → 破图图标**。
catalog 里其实一直存着原始 mmbiz `url`。取图一律优先 `url`，`url_path` 只作本地回落。
判据：用户报"图片损坏"时，先数 HTML 里 `/uploads/` 出现次数，再怀疑采集。

### 75-4 别用"章节 3~5 个"覆盖用户给的分段
用户原话："用户给出了几段，就根据文章去分段；没给文章要 AI 写，才由 AI 分段。"
三条会吃用户结构的规则：prompt 写死 3~5 章、validate 硬截 >5、"body 超 3 块就拆章"。
全删。真模型验证：给 3 段 → 3 章。

### 75-5 typography 只统计中文 → 数字/英文节点字号漏网
`weight` 收集靠 `CJK_RE`，纯数字/英文（327 / Part.01 / 幽灵大字 LIGHT）不进 remap，
野档 42/54/25 原样留在成品里。修法：第二遍对所有 `font-size` 统一 `_snap_size()`，
remap 只保留"正文下限抬升"这一个额外职责。

### 76-1 内循环别做成"AI 再写一遍 HTML"
用户说"加内循环能解决问题"，但直接照做会把已修好的字号收敛、破图、段数守恒冲掉。
正确分工：代码算硬指标，AI 只判断软问题并提建议；建议只进报告、
下一轮塞回规划 prompt。**绝不自动执行建议改 token**——
token 改了但 plan 里的 raw 块和已渲染结构没改，就是"报告说改了、实际没变"的假闭环。

### 76-2 prompt 模板里的 JSON 花括号要转义
`PROMPT.format(...)` 会把示例里的 `{"issues":[...]}` 当占位符 → KeyError/IndexError。
写成 `{{"issues":...}}`，或别用 format 拼这段。

### 76-3 内循环审查要看"出厂后"的副本
骨架入口在路由层的 `typography.normalize()` 之前，直接拿 raw html 审查会把
已被代码修掉的 14 档字号误报给 AI。先对副本 normalize 再审查，返回的原 html 不动。

### 76-4 "多轮迭代"要分清增量和重做
把审查意见塞回"重新出结构 JSON"的 prompt **还是重做** —— 用户明确否掉：
"我要的是修改而不是重做，像 AI 生成图片一步步变清晰"。
正确形态：结构只 parse 一次，设计状态 `design={}` 逐轮累积，
每轮 AI 只给**一个键的 delta**，build 用 `token_overrides=design` 叠加视觉。
验收必须断言"章节/标题/正文逐轮完全一致"，否则不算真增量。

### 76-5 增量 prompt 要限"每轮最多 1 个键"
不限制的话 AI 一轮就把 frame/breath/head_family 全改了 —— 观感等同重做。
限 1 个键 + "已改过不要再改" + 白名单校验，才像逐步显影。

### 76-6 `analyze_image` 是假的视觉：只把 URL 当文字发
旧实现 `chat_deepseek("图片地址："+url)` —— 文本模型根本看不见图。
多模态调用必须走 OpenAI 的 `content: [{type:text},{type:image_url}]` 数组。
用户点破："dsv4.1 本来就是多模态，是你没给正确输入/没勾支持图片输入。"

### 76-7 模型要有"支持图片输入"标记（`supports_vision`）
`_brief()` 原来不带这个字段，功能绑定也找不到视觉模型 → `chat_with_vision`
挑到没 key 的硅基 → 返回空。修法：配置加布尔标记 + `layout_review` 功能绑定；
候选链优先挑勾选了视觉支持的模型。

### 76-8 审图 AI 能"看见"问题，但图片不在白名单里
实测 AI 两轮都指出"首屏三张破图"，但 delta 只动视觉键 —— 这是对的：
图片是原始输入，不该由审图环节偷偷换掉。看见 ≠ 有权改。

### 77-1 空的功能绑定会被当成"完成"
`agent_assistant` 绑定在配置里存在但没绑模型 → `chat_deepseek` 返回"[未配置可用的 AI 模型]"，
Agent 的 dual_call 解析不出工具 → 返回 name=None → 循环误判为 done。
**功能绑定存在 ≠ 有模型**。Agent 启动时必须校验候选链非空；解析失败不能当"（没有工具了，完成）"。

### 77-2 模型会随机偷懒选 done / 反复调同一工具
实测同一个 prompt 三轮里两轮直接 done，一轮连调 5 次 build_plan。
**标准流程（结构→渲染→闸门→看图）必须由代码强推**，只看模型建议会走不完。
只有四步走完后，才把控制权交给模型做"看图改稿"。

### 77-3 同步工具在 async Agent 循环里会阻塞事件循环
后端 CRUD 是同步 SQLAlchemy，Agent 循环是 async。执行器必须把同步工具丢 `run_in_executor` 线程池。
lambda 包 async 函数时 `iscoroutinefunction` 判不出来 → 拿到 coroutine，还要 `isawaitable` 再 await。

### 77-4 工具返回的 JSON 字符串会被双重包装
工具 `json.dumps()` 返回字符串 → `Tool.execute` 解开后摊平到顶层（没有 `result` 键），
但调用方按 `result["result"]` 取 → 永远拿不到。**执行器统一解开一层，消费方兼容"摊平/包装"两种形态**。
漏 `import json` 会让解开静默失败被 except 吞掉 —— 导入要检查。

### 77-5 防死循环要看"同工具调用次数"而不只是"同参数"
开源 CowAgent 只查同参数连调 5 次；但模型换个参数重调照样绕圈（实测）。
加按工具名计数：build_plan/quality_gate 上限 1，screenshot 上限 2。

### 78-1 Bing 搜索页 b_algo 类会消失，别依赖它
`li.b_algo` / `<h2>` 结构时有时无（实测国际站返回 89KB 但 0 个 b_algo）。
稳定做法：抽页面里所有外部链接 + 锚文本，过滤 bing/microsoft/msn 自家域名。
中文长查询可能被拆成单字（"黎曼猜想"→"黎"的字典页），中英文都试一下。

### 78-2 系统提示要说清"哪些步骤是代码强推的"
只写"标准流程"没用 —— 模型会在前四步一直选别的工具（实测连选 4 次 web_search），
全被代码覆盖，白花 4 次模型调用。
明确写"前四步代码强推，不看你选什么；看进度行 ✗ 直接输出对应工具"后，
第二次跑只有 1 次强制，其余模型自己选对。

### 78-3 routes/ai.py 的 json 是函数内 import
模块级新增端点时用 `json.load` 会 NameError（端点读日志时踩到）。
模块级补 `import json as _json`，端点统一用 `_json`。

### 78-4 批量清 pyc 会触发安全策略
一次删 ≥50 个 .pyc 被 safe-delete 拦。重启后端不必清 pyc，
uvicorn 按文件时间戳重载即可；真要清就分批。

---

## 2026-11-30 · 第 79 批「摘 CowAgent / 内置 Agent 控制台」

### 79-1 外层容器的 mousedown preventDefault 会让面板里的输入框永远拿不到焦点
浮球容器 `.chat-fab-wrap` 上挂了拖动逻辑，`onFabDown` 无条件 `e.preventDefault()`。
外接 CowAgent 时代面板里是 iframe（事件在 iframe 内部，外层收不到），所以从没暴露；
换成自家 Vue 输入框后，**点 textarea 不聚焦、键盘输入全丢**（Puppeteer 实测 value 一直空）。
修法：`if (e.target.closest('.chat-panel')) return` —— 面板内的鼠标事件不归拖动管。
排查口径：不要只看"面板打开了"，要 `evaluate` 读 `input.value` 和 `button.disabled`。

### 79-2 观察里用固定白名单筛工具结果，等于把结果藏起来
`obs` 以前只保留 ok/error/sections/fidelity… 这几个字段（为省 token）。
通用助手查 `list_articles` 时，返回的 `articles` 不在白名单里 → 模型只看到 `{"ok":true}`
→ 判定"没拿到数据" → 再查一次，直到轮次耗尽，最后给一句"我没查到"。
修法：做推文模式保留白名单；通用模式保留全部字段（去掉 `html` 和 `_` 前缀），截断 2600 字符。

### 79-3 通用模式必须有"兜底收尾"，不能指望模型自己调 answer
模型会把"该说结论了"理解成"再查一次"。两条防线：
①同一个工具连撞两次缓存即判原地打转（`agent/stall`）直接跳出循环；
②循环结束若还没有 answer，补一次**不给工具**的纯文本总结（`_final_answer`），保证一定有人话。
另：原生 tool_calls 可能发出空参数的 `answer`，要判空重来，否则会连出两条 answer 事件。

### 79-4 事件流字段要一次给全
`Session.timeline()` 原先只留 seq/kind/action/ok/reason。
前端要看"调了哪个工具/选了哪个工具/结论多少字"，这些字段全被剥掉了 ——
表现是时间线一片空白但事件条数正常。修法：timeline 补上 tool/choice/chars/cached/fallback。

### 79-5 分屏截图会切断文字，视觉模型会当成缺陷报
`render_slices.mjs` 按 1500px 硬切，交界处半截文字很常见。
视觉审图 prompt 必须明说"交界处被截断的文字/图形是切片造成的，不算缺陷"，
否则 Agent 会去追一个不存在的 bug（实测报了"第二屏顶部文字被截断"）。

### 79-6 `stop_with("blocked", reason=why)` 会 500
`Session.stop_with(self, reason, **data)` 的第一个形参就叫 `reason`，再用 `reason=` 传关键字
→ `TypeError: got multiple values for argument 'reason'`，异常直接冒到 FastAPI，
**整个请求 500、前端看到一个空响应**（实测续跑触发熔断时踩到）。
修法：补充信息换字段名（`detail=`）。另外给 `AgentCore.run` 套了外壳：
循环里任何未捕获异常都从 `state.json` 把 html/answer 捞回来，返回半成品而不是 500。

### 79-7 续跑时旧缓存会让"坏结构"看起来渲染成功
`_done_tools` / `tool_render_article` 存在记忆里，`render_article` 会先命中缓存。
手工造"坏 JSON"现场时如果只换 `raw_plan`、不清这两个键，会拿到上一次的 HTML，
误判"自愈没触发"。测试自愈必须把 `_done_tools`、`tool_*`、`html`、`contrast_after` 一起清掉。

### 79-8 改 push 进数组的原始对象，Vue 不会重渲染
`const m = {...}; arr.value.push(m); m.answer = x` —— 改的是原始对象，绕过了代理，
界面一直停在初始状态（实测跑完了还在转圈）。
必须 `arr.value.push(...)` 之后 `const m = arr.value[arr.value.length - 1]` 拿代理再改。

### 79-9 只按正文字数判断"是不是做推文"会误判
`len(article) > 200` 太粗：195 字的短文 + "把这篇排成推文" 被判成问答模式，
Agent 反过来要用户"给文章 id 或正文"。
改成：字数 > 200，**或** 正文 ≥ 40 字且目标里含 排版/排成/推文/做成/公众号/重排。
前端传 `turns` 用同一套规则（否则后端做推文、前端只给 8 轮）。

### 79-10 事件里的 `_ms` 可能是 0，耗时要用时间戳算
`tool/result` 的 `ms` 字段有时是 0（快工具/缓存路径），前端按 falsy 判会整列不显示耗时。
改用前后两条事件的 `t`（epoch）相减算耗时，任何路径都有值。

---

## 2026-11-30 · 第 80 批「大记忆 / 会话管理」

### 80-1 数据目录硬编码，换机器就静默丢记忆
`memory.py` 里 `DATA = r"D:/content-studio/data/agent_memory.json"`。
换机器、装到别的盘、或用绿色版启动（`CS_DATA_DIR` 覆盖）时，读不到也不报错 ——
`_load()` 里 `except: self.items = []` 直接把记忆当空的，**看起来"正常"，实际全丢**。
修法：`_default_path()` 优先 `from config import DATA_DIR`，失败再按 `__file__` 往上推；
`thread.py` 同样处理。这是"大记忆"能不能成立的地基，必须先修。

### 80-2 inline-flex 容器里的文字不会被 text-overflow 截断
顶栏当前会话标题用 `.ac-cur { display:inline-flex }`，`max-width:118px` + `text-overflow:ellipsis`
**完全不生效**，文字直接溢出压到右边的"记忆 N"上（截图可见，还会把工具条撑出滚动）。
`text-overflow` 只对块级/行内块的**文本节点**生效，flex 容器里的文字是匿名 flex item。
修法：去掉 `display:inline-flex`（连图标一起去掉），让它当纯文本块。

### 80-3 用关键词判断"这是不是要我记住"会把问句也存成长期偏好
`any(k in goal for k in ("记住","以后","每次",...))` + 收尾时 `remember_fact(goal)` ——
用户问"**我让你记住的排版偏好是什么？**"（含"记住"）也被存成一条事实，
于是记忆里出现"用户偏好：我让你记住的排版偏好是什么？直接说，不要查工具"。
修法：再过一道疑问词黑名单（`？? 什么 吗 怎么 哪些 为什么 是否 还记`），命中就不记。
长期记忆宁缺毋滥 —— 脏一条会污染之后所有对话。

### 80-4 续跑 upsert 会话时，花费要算差额不能重加
`Thread.upsert_assistant_by_run()` 找不到就 append（`add_assistant` 会把 cost 累加进 thread.total）；
找到就更新同一个 run。更新时如果直接 `total += new_cost`，**同一轮的花费被算两次**。
修法：`delta = max(0, new - old)`，只加差额。实测续跑 0.038 元时列表显示 0.038 而不是 0.076。

### 80-5 会话被删了，前端 localStorage 还指着它
`restoreLast()` 直接 `GET /agent-threads/{id}`，404 时若把异常吞掉、不清理 key，
每次开面板都要空跑一次请求，而且用户永远停在"看起来有会话其实是空的"状态。
修法：404 → `localStorage.removeItem(LS_KEY)` + 回到空态，不弹错。

### 80-6 成品 HTML 别塞进会话 json
一篇文章 14–65KB，几十轮就是几 MB；会话列表要读每个 `thread.json` 才能算消息数，
塞进去等于列表页每次全量解析。修法：`msg-<n>.html` 单独存，json 里只留
`html_file` + `html_chars`，前端点预览/复制/存草稿时才拉。

### 81-1 `/uploads/...` 是站内地址，视觉通道当文件读 —— 图被静默丢掉

发图给助手，链路是"上传 → 返回 `/uploads/agent/x.png` → `see_image` 喂给视觉模型"。
`AiService._chat_impl` 拼 data URI 时只认 `http` / `data:` / **本地存在的文件**，
`/uploads/...` 三者都不是 → `continue` 跳过，请求里根本没有图。
模型收到的只有一句文字，于是回答"我没看到图"或直接编 —— **看起来像模型不行，其实是图没进去**。

修法：`_see_image` 先把 `/uploads/` 前缀翻成 `config.UPLOAD_DIR` 下的绝对路径，
再判 `os.path.isfile`，不存在就报错，别让请求裸奔。

### 81-2 只信后缀会被非图片文件骗过

`/agent-upload` 必须 `PIL.Image.verify()` 验真图（本项目 venv 有 PIL），
后缀只用来决定存盘扩展名。测试里一张 `not an image` 命名为 `.png` → 400。

### 81-3 文件工具不给边界 = 给模型一把能捅任何地方的刀

- 只判 `startswith(root)` 会被 `D:/root/../Windows` 绕过 → 必须 `realpath` 归一**再**判。
- 相对路径别猜 CWD（服务进程的 CWD 可能是任意目录），一律落沙箱。
- 黑名单要按**路径段**判（`.ssh`、`appdata`、`node_modules`），不能只判文件名。
- 覆盖写必须自动 `.bak-时间戳`：模型拿到的文件可能比它以为的重要。

### 81-4 柱状图 `v-for="d in byDay"` 又用 `i` —— 标签全空

`barLabel(i)` 里 `i` 是 `undefined`，`undefined % step` 是 NaN，永远返回 `''`。
表现是"图有柱子但没有日期"，不报错。修法：`v-for="(d, i) in byDay"`。

### 81-5 30 天柱状图不能一天一个标签

30 个 `11-01` 挤在 480px 里必然重叠成黑条。隔 `ceil(n/6)` 天标一个 + 最后一个必标，
其余靠 `title` 悬浮看。90 天时同理。

### 81-6 预算/轮次不能前后端各拍一套

以前前端发 `budget:1.0, turns:8/12`，后端 `AgentCore` 也有默认值 —— 两边改一边就错位。
这次统一：前端只发 `effort`，后端 `_effort_limits()` 一张表定（显式传了就尊重，兼容老调用方）。

### 82-1 PDF 别用"字数少"判扫描件

第一版写了 `len(text) < 40 → 判定扫描件`，结果一页只有 "Quarterly review PDF" 的
正常 PDF 被误报成"需要 OCR"。正确判据是 **抽出来是不是空串**：封面可能只有十几个字，
但它确实有文本层。

### 82-2 新依赖不进 requirements.txt = 便携包读不了 PDF

`pypdf` / `openpyxl` 装进开发机的 venv 很容易，但 `_make_release.py` 与别人的机器
按 `backend/requirements.txt` 装。这次两个库都补进去了；docx/pptx 故意用 zip+正则，
不引 python-docx / python-pptx（少两个依赖，坏处是要自己处理命名空间）。

### 82-3 三档权限：read 档必须在"沙箱兜底"之前拦

`resolve()` 里相对路径会先被拼到沙箱，如果只在写文件末尾判权限，`read` 档
仍然会把文件写进沙箱。正确顺序：**先看档位**（read → 直接拒写），再做路径归一/黑名单/圈定。
`full` 档也别顺手放开系统目录与密钥 —— 那不是权限，是把机器交给模型。

### 82-4 启动哨兵必须在 import routes 之前

自升级的回滚靠 `main.py` 最顶上的 `boot_check()`。如果放在 `app = FastAPI()`
之后、或者放进 startup 事件，坏代码在 import 阶段就崩了，哨兵根本没机会跑 →
第二次启动还是同一个坏代码，永远回不来。位置比逻辑更重要。

### 82-5 校验要校验暂存，不是校验线上

`py_compile` 必须传 `data/upgrades/stage/files/...` 的真实路径。传相对路径会在
后端 CWD 下找不到、或者更糟：编译到同名的线上旧文件，于是"校验通过"但落盘的是坏代码。
`validate` 还记了 `hash`，apply 时比对，防止"校验完又改了一版"。

### 82-6 apply 失败要立刻按快照还原

覆盖 10 个文件时第 7 个失败，前 6 个已经是新代码、后 4 个还是旧代码 —— 这是最坏的
半版本状态。`apply` 里 `except` 直接 `_restore(snap)`，宁可这次升级白做。

### 82-7 面板尺寸写死常量 → resize 不生效

`chatPanelStyle` 里原来直接读 `CHAT_W/CHAT_H` 常量；改成 ref 后还要把
`onWindowResize` 里的钳制一起改，否则窗口缩小后面板会探出视口。
拖拽手柄的 mousedown 必须 `stopPropagation`，不然会被浮球容器的拖拽逻辑抢走。

### 82-8 文档正文不要进 thread.json

一份 3 万字的 PDF 存进会话文件，几十轮之后 `thread.json` 会变成几 MB，每次
`context()` 都读盘。`add_user(docs=)` 只记 `{name, chars}`，正文当轮注入观察即可。

### 82-9 三档权限里的 full 也要挡住"直接改源码"

"完全权限"用户理解成"文件随便写"，但 Agent 直接覆盖 `backend/` 的后果不是写错一个
文件，而是**下次启动整个产品起不来**。`fsguard.write_text` 里对仓库内的
`backend/`、`frontend/src/`、`VERSION.txt` 一律拒绝，并在错误里指路
`upgrade_begin → validate → apply`。权限是给"处理用户文件"的，不是给"改自己"的。

### 83-1 视觉通道的 function_name 没配过绑定 → 静默返回空串

`chat_with_vision` 里 `reg.resolve_candidates("doc_read")` 对没配过绑定的功能返回空列表，
接着退到 SiliconFlow 默认（没 Key）→ `return ""`。上层只能看到"视觉模型没返回内容"，
很容易误判成"模型不支持多模态"。修法：候选为空时退到**任何勾了「支持图片输入」且启用的模型**。
新加功能名之前，先确认这条兜底在。

### 83-2 手写 zip 的假 docx，Word 根本打不开

测试里用 `zipfile` 拼 `word/document.xml` 当 docx —— 文本抽取（正则）能过，但
`Word.Application` 会说"文件可能已经损坏"（缺 `[Content_Types].xml`、关系表等）。
造样本要用 Word 自己 `Documents.Add()` + `SaveAs(16)`。**正则能读 ≠ 文件合法**。

### 83-3 COM 在线程池里必须先 CoInitialize

工具是同步函数就丢进 `run_in_executor`，那条线程不是主线程，没 `pythoncom.CoInitialize()`
会报 `CoInitialize has not been called`。docvision 里统一 `_com_init()` 开头，
并且用 `DispatchEx`（独立进程）而不是 `Dispatch` —— 后者会挂到用户正开着的 Word 上，
`Quit()` 可能把人家的文档关了。

### 83-4 转 PDF 要缓存，页图要清理

Word→PDF 一次几秒，同一份文件翻第 2 页不该重转 → 按「路径+大小+mtime」缓存 PDF。
反过来，页图 PNG 一页几百 KB，攒着会吃掉几个 G → 启动时清 7 天前的**页图**，
但 `_cache/` 里的 PDF 留着（转换慢，重转不值）。

### 83-5 `read_file` 从同步变异步后，超时要跟着放大

自动降级到"看图"时，一次工具调用里可能串起"转换 + 渲染 + N 次视觉"，
60s 的 timeout 会把正常的扫描件读取砍断。改成 240s；`see_doc` 更宽（420s，最多 8 页）。
另外工具返回 awaitable 也能被 `Tool.execute` 兜住，但**别用 lambda 包 async 函数**，
直接传 `async def` 更清楚（`iscoroutinefunction` 判不出来时会多走一层 executor）。

### 83-6 老格式别急着甩给用户

上一批对 `.doc/.xls/.ppt` 直接回"请另存为新格式"。既然本机有 Office，
正确做法是自己转 PDF 再读 —— 报错信息里"请你去另存"是把系统的无能转嫁给用户。

## 87 批：素材库 / 底纹 / 模板

### 87-1 指定题材取素材，不够数不能拿别的题材补

`illust_lib.pick(cat, n)` 原先在数量不足时用全库补齐。结果"出行"里混进莲花、
沙发、冰淇淋 —— 插画带和文章题材对不上，比少几张更难看。
**指定了题材就只在该题材里挑**，不够就返回现有的，由调用方决定要不要换策略。

### 87-2 内置 `hash()` 不能用来定 seed

模板 seed 用了 `abs(hash(id))`，Python 3 每个进程的字符串哈希都随机化，
同一模板每次重建版式都换一套（图片组 pattern 从 `1-2h` 变 `1-3h`）。
凡是"同输入必须同输出"的地方，一律 md5/sha 取前几位。

### 87-3 整页背景的两个 background 必须挂在同一个元素上

想"纸底 + 顶部水洗"，第一版把水洗挂在封面上、纸底挂在最外层：
封面一结束，墨迹被封面边界切成一条笔直的横线。
正确写法是同一个元素的 `background-image` 里写多个 url（逗号分隔），
size/repeat/position 一一对应。

### 87-4 水墨不能直接用椭圆画

椭圆叠加得到的是"一朵花"或"一块塑料"。必须**域扭曲**：
坐标先按低频噪声推歪，再算距离场；另外叠一层 `|∇core|` 做边缘沉积，
水彩在边界会更浓，少了这层就假。

### 87-5 纸+墨烤进同一张图，当整页背景必有接缝

两边纸纹的随机种子不同，色差 5~8 级，肉眼一看就是一条横线。
出**透明水洗**（PNG alpha），纸交给页面，叠在任何底色上都无缝。

## 88 批：领域层（同一套素材库，按文章领域换语言）

用户的原话：**"黎曼猜想肯定是偏科学、数学风的，你现在那些风格都偏日常或古风"**。
素材库有 957 件却"篇篇一个味道"，根因不是件数不够，是**没有领域这层**：
题材表里最大的一类是果蔬/家居/服饰，没有任何位置放原子轨道和正多面体。

### 88-1 题材要分领域，画法也要跟着分

把 30 个题材收进 8 个领域（id 与 `deco_glyph.SETS` 同名：science/culture/
business/life + 四季），每个领域自带**画法白名单**：

| 领域 | 画法 | 墨色 | 纸 | 插画带 |
|---|---|---|---|---|
| science | etching / schematic / wire / glyph / diagram / line | #2C6480 | paper-mist | 标本排列 |
| culture | woodcut / etching / line / silhouette | #8C3A2B | paper-xuan | 叠压小簇 |
| business | glyph / line / geometric / schematic | #1E3A5C | paper-mist | 标本排列 |
| life + 四季 | flat / paper / doodle / pastel / geometric | 各自 | oat/blush/sage | 叠压小簇 |

不分领域会怎样：`styles` 是一个全局轮换表，同一组苹果能轮到"蚀刻版画"，
同一颗原子能轮到"粉彩"。**画法和题材必须成对出现**。

### 88-2 领域兜底绝不能轮到四季

"一座桥为什么不会塌"第一版被判成"冬日"（关键词没命中 → 按标题哈希轮换，
而轮换表里有 winter）。季节是**内容属性**，只能由内容词决定。
兜底只在 life/culture/business 这三个中性领域里轮换。

### 88-3 单色线稿要染色，而且 alpha 要按亮度重算

蚀刻/线框/符号只有墨色，直接摆上去是黑线，和科学类的靛蓝对不上。
染色不能只换 RGB：原图里还带着排线的灰和纸底残影，一起染就成了"一团墨"。
`tinted()` 的做法是 `alpha *= clip((0.88-lum)/0.42, 0,1) ** 2.2` 再上色 ——
纯墨留下，灰排线和投影快速衰减。指数 0.75 太软（灰雾），2.2 才是干净的版画。

### 88-4 几何体不能叠压

生活类插画带是"簇内叠压"（叶子压叶子好看）。同样的做法放到多面体上：
圆环压住二十面体，两个都认不出来，整条带子糊成一团。
知识类改成 `mode="row"` 标本排列：等距、不压、只留轻微高低差。
另外每格必须按**净宽**再限一次缩放，否则最右边那个会被切掉。

### 88-5 模型对"几条斜线/一堆点"没有概念

彗星、星系、流星、星座四种，不管怎么改提示词，出来的都是逗号、水滴、
字母 X、圆圈。这类**抽象图形应该用代码画**（SVG），不要指望出图模型。
同理：`schematic`/`wire` 遇到"圆的机械件"会画成绘图圆规（轴承、曲柄、
滑轮、阀门 7 张全中），这批改用 etching/glyph 后全部正常。

### 88-6 抠图后再补拍，文件名必须能区分

补拍用 `-d` 后缀（`bearing-d`），否则和原图同名，`illust_key` 会跳过
（"已存在"），你以为重画了其实看的是旧图。同理，染色件带色号后缀，
按主体筛（`garland(only=...)`）时只能比第一个短横线之前的部分。

## 89 批：排版不是"摆放"（用户否掉了插画带）

用户原话：**"你这个组合也太简单了吧，哪有排版样子，你就纯粹是把它摆上去而已"**，
并给了一条思路：**把它当海报看**——上面有图、有插画、有几段文字、有标题。

上一版的问题是**7 个等大元素等距排一行**。真实设计里没有一张海报这么做。
拆开是五条判据全不满足：

| 判据 | 上一版 | 该怎样 |
|---|---|---|
| 主体 | 7 个一样大 | 一个大件 + 2~3 配角 + 几个点缀，面积比约 8:2:0.4 |
| 裁切 | 整张摆上去，四周一圈透明边 | 主体放大出血、切掉一点，画面才有"装不下" |
| 前后 | 全在同一平面 | 配角压住主体一角，谁压谁要说得清 |
| 色调 | 全彩图标并排 = 剪贴画 | 整版一个墨色的明度阶（duotone） |
| 图文关系 | 字飘在图旁边的空气里 | 标题板压图 / 图版压标题角 / 标题环绕图版 |

### 89-1 单件素材不能当版面主体

把一张 768px 的图标 `cover` 一铺到 900×730，"放大的图标"就是它唯一的结果：
线条变粗、细节变少、认不出是什么。**插画不承担版面，版面由几何与字体承担。**
插画装进"图版"（plate）：有底色、有细边框、内部自带小构图的矩形，
像期刊插图 / 展览海报；标题和色板去**压**它、切它，才有咬合。

### 89-2 图版内部才做构图

`SCENE` 四个位置：0.00/0.45 宽的大件在左，0.26/0.26/0.28 依次往右下递减，
最后一件出血。递减 + 对角才有人眼愿意走的动线；等距并排只有"货架"。

### 89-3 duotone 的 alpha 陷阱

第一版按亮度改 **alpha**（`alpha *= (1-lum)^0.72`），结果**浅色填充被压没了**：
枫叶的奶油色填充 lum≈0.85 → alpha 掉到 0.1，整片叶子只剩一根轮廓，像个幽灵。
正确做法：**alpha 基本不动**（形状由它负责），只把颜色在纸与墨之间插值，
再按墨浓度轻微收一点 alpha（浅的地方印得淡一点，像真印刷）。

### 89-4 还要按"这张图自己的"明度拉阶

平涂插画常常只有 0.35~0.55 三个色阶，不拉阶就压成一块单色影——
手电筒、相机、三脚架全一个深度，看着像剪影。`np.percentile(lum[solid],[4,96])`
拉满再映射，三四个色阶才排得开。

### 89-5 变量名撞车（这个坑最贵）

`compose()` 里有副标题参数 `sub`，图版循环里又写 `sub = files[i*3:] ...`。
结果导语被画成一串 `data/illust/_alpha/数理__icosahedron-c.png`。
**函数参数名在图里是禁区**，局部一律另起名（`seg`）。

### 89-6 中文字体：NotoSans-Bold.ttf 没有汉字

`FONTS["sans"]` 用了 `NotoSans-Bold.ttf`（拉丁子集），中文全变方块，
只有 meta 行和 `serif=False` 的标题露出来，很像"渲染失败"。
用 `msyhbd.ttc` / `msyh.ttc`；衬线用 `Source Han Serif SC Heavy`。

### 89-7 中文折行会折出孤字

"风把秋天吹到了窗台上"按宽度折成「…窗／台上」；改成先求行数 k，
再按**字数均分**切片（`cuts = round(i*n/k)`）。均分后每行字数 ≤ 贪心首行，
所以一定放得下。按宽度"平衡"反而会折出「一百万美／元」。

### 89-8 挑主体不能只看长宽比

排版评分偏爱"长宽比接近 1、实心比例 0.55"的素材 —— 秋季那篇就挑到**蘑菇**
当了封面主体，而文章讲的是收集落叶。加 `illust_lib.HERO`：
每个题材列出"撑得住台面"的几件，按优先级取；评分只做兜底。
另外**一块图版只放同一画法**（蚀刻是密排线、线框是疏线，混着像两套素材硬拼）。

### 89-9 微信侧怎么落地

图版出 **位图**，标题必须是**真文字**（微信要能搜、能选）。
拆成两段：`<img>` 图版 + 紧跟一块 `background:<墨色>` 的 `<section>`，
用 **负 margin**（`-7.5%`，按父宽算，随屏缩放）咬在图版下沿。
全程不用 `position:absolute`。

### 89-10 判定指标（别拿"看着还行"骗自己）

`metrics()` 出四个数：`art_cov`（墨覆盖率）、`type_on_art`（标题有多少面积落在图上
= 咬合度）、`bleed`（出血件数）、`weight_x`（视觉重心横向位置，贴着 0.5 = 太对称）。
`type_on_art` 只对"压板"型骨架有意义，`stack` 那种标题在图版下方的恒为 0。

## 90 批：拿插画"作画"（画布层，不是排版层）

用户推翻了上一轮的图版方案，给了一个更根本的说法：

> "你拿这个插画去摆东西，实际上不也相当于在作画吗？……你也在拼零件，
>  而 AI 直接绘画相当于一次性把所有零件粘到一起，不能再拆开。
>  所以这个事情并不是不可以做到，难度比 AI 直接绘画低很多。"

他举的例子（他最早给的那张秋日样图）：**自由画布 → 底部橙红/黄的墨晕 →
四周一圈大小不同、形状不同的枫叶 → 中间标题 → 下面副标题 → 底下波浪线、
条纹、小摆件**。

所以这一层不叫排版，叫**画**（`tools/canvas.py`）。四个手势：

| 手势 | 函数 | 对应"画画"的哪个动作 |
|---|---|---|
| 铺底 | `ground()` | 先刷一层湿的底色 |
| 合围 | `ring()` | 围着画一圈，边画边变大小 |
| 散落 | `scatter()` | 环外甩几片，暗示画框之外 |
| 收边 | `wave()` / `stripes()` | 底下压两道线，把画面收住 |

### 90-1 等角度 ≠ 等距离

按 `t = i/n * 2π` 摆，椭圆的**长轴两端会稀、短轴两端会挤**。
先算弧长表（`_arc_table`），再按 `i/n * 总弧长` 反查角度，圈才均匀。
秋日那版改前，右侧明显空一块、底部堆成一坨，就是这条。

### 90-2 一圈东西必须有远近，但果实不许当最大的那件

下缘大、上缘小（`0.86 + 0.26*wgt`）是对的 —— 近大远小。
但橡果、松果按同一条曲线放大就成了"石头"：**叶子 3 份、果实 1 份**，
且果实尺寸再乘 0.74。一圈叶子才是花环，一圈橡果是干果摊。

### 90-3 每一片都要给"洞"让路

洞（文字区）是画出来的空白。摆件时若包围盒碰到洞，就**沿半径往外挪**
（每次 1.2% 画幅），挪不动再缩 1.5%。硬裁会把叶子切一半，硬压会压字。

### 90-4 底色不能用 `wash_field` 直接铺整页

`wash_field` 的边界是"噪声扭曲的椭圆"，当小图很美，铺满 900×1180
就露出一圈**像地图海岸线的硬边**，而且左上角会出现一块直角切边。
真正的晕染底很简单：**竖向浓度坡 + 3~4 团高斯糊开的墨池 + 低频斑驳 + 颗粒**。
复杂的是颗粒，不是轮廓。

### 90-5 单色素材不能做"颜色统一"

`_unify()` 把饱和度夹到 0.34~0.96，对彩色素材是统一，对**蚀刻/线框**是灾难：
把扫描噪点的微弱色偏拉成了彩色麻点（学术那批地球仪整片花了）。
单色画法（`MONO_STYLES`）跳过统一，改成**染领域墨色**（`tinted()`）。

### 90-6 `RING_ONLY` 必须用真实主体名

写 `"book"`/`"crescent"` 这种想当然的名字，实际是 `open-book` / `crescent-moon`，
一个都不中，于是"命中不足就补位"把**稻草人**补进了秋日花环（真有那么一版，
稻草人站在三点钟方向）。规则改成：命中 ≥4 就**只用命中的**，宁缺勿滥；
匹配用 `startswith`，改天加了 `maple-f` 也不会漏。

### 90-7 线稿叠压 = 一团乱线

`wire`/`etching` 的画法是**全透视线**，放大 + 叠压之后读者只看到交叉线。
线稿类要更小更疏：`mono > 0.6` 时 `dmax×0.70, n×0.82`。
彩色平涂可以用叠压制造层次，线稿不行。

### 90-8 封面下缘要淡出到透明

花环是一张米色纸，正文是另一张纸底，两条边在页面上会撞出一条直线。
`wreath(fade=0.055)` 在最后 5.5% 高度把 alpha 收到 0（存 RGBA PNG），
封面就"化"进正文。`poster.save()` 会 `convert("RGB")`，不能复用。

### 90-9 字距不能用 `features=["-kern"]`

PIL 的 `features` 需要 libraqm，本机没有，直接 `KeyError`。
字距只能逐字排（`_tracked`）：`x += f.getlength(ch) + size*track`。
中文标题的字距是"气质"的一部分 —— 紧排像标题栏，0.04em 才像书封。

### 90-10 副标题也会折出孤行

"一道卡了数学家一百六十多年的题，至今仍悬在素数之上"按宽度折成两行，
末行只剩"数之上"。判据：**末行字数 ≤ 首行一半** → 按字数均分重折。
标题、副标题两条都要过这一关。

### 90-11 旋角要按题材分两档，不能一律"顺切线"

叶子、雪花、花没有"上下"，顺着环的切线转最自然（`follow=True`）。
但手机、相机、桌椅、书本**有正立方向**：跟着切线转 90°，
读者看到的是"倒着放的手机"—— tech 那版三个"错觉"就是这么来的。
`FREE_ROT` 之外的题材：`deg = ±7°`，不跟切线。

### 90-12 `Source Han Serif SC Heavy` 是只含汉字的子集

它的 cmap 里 **：、·，。—×“” 一个都没有**（实测 `getBestCmap()` 全部 False）。
整句换字体会毁掉标题的衬线气质，只能**按字回退**：
`_font_for(ch, kind, size)` 查不到就退回 msyhbd。
"冬日市集：三十个摊位的暖" 那个豆腐块就是这么来的。

### 90-13 六套模板回归

`--cover wreath` 跑完六套，保真全部 1.0；封面图存 `_poster/wreath-<id>-canvas-<hash>.png`（RGBA）。
物件类题材（数码/家居/出行/食物）环内要**正立**，观感才像"陈列"，不像"打翻"。

---

## 第 91 批：从"围一圈"到"摆造型"（compose.py）

用户原话："你堆的也太多了……人家就零星几个。摆个造型什么就出来了，
人围一圈，一些个叶子什么还好，像有一些东西你围一圈它就不好看了。
有点儿创意行不行？不要什么就是堆一起围一圈就结束了。"

### 91-1 26 件等距围一圈 = 一条贴纸带

上一版 `canvas.wreath` 的问题不是"围"，是**围得太实**：26 件、间距均匀、
大小只差一档，环上一处不落地。三件事同时发生：没有主角、没有空、没有前后。
判据：**总数 4–9 件；簇内 2–3 件、互相压住；簇间留 60°–90° 空档。**
稀疏环（9 件分四撮）比密环更像"设计过的一圈"，也比散点更像"造型"。

### 91-2 簇内按角度散 → 大叶子叠成一片

`t ± 5°` 在 rx=0.4W 上只有 ±30px，而一片叶子 250px —— 三片叠成一片，
肉眼看只放了一件。**簇内偏移必须按尺寸算**：`off = (i-(k-1)/2) * d0 * 0.6`。

### 91-3 墨底的边界要"咬"出来，不能"糊"出来

竖着的浓度坡放大到整页，上沿是一条完全虚化的横带 —— 那是软件渐变。
水彩的边是**清的**：线本身在抖，但过渡只有 3–4%。做法是
`edge = clip((y - b(x)) / 0.035)`，`b(x) = 0.645 + 0.105*(n1-0.5) + 0.038*(n2-0.5)`
（低频 + 高频两层噪声）。浓的地方保持实（core），淡的地方才让噪声咬。

### 91-4 墨必须是**独立图层**，不能直接刷在纸上

三个理由：① 字压上去要能"擦"；② 深墨上要能反白；③ 要能量"这块有多满"。
`wash()` 返回 RGBA 层，`compose()` 里再合成到纸上。
（`clear_for` 试过"擦出一块圆角矩形"—— 在墨中间留一块白，像贴纸，废弃；
改用 `_hall_lum(box) < 0.62` 判反白。）

### 91-5 径向遮罩的符号

"离中心多远算里面"和"往下多深算里面"是**反的**：
`dep = b - dist`。写成 `dep = dist - b` 会把整页刷满（数理那版整页蓝）。

### 91-6 折行切在词中间，比字小一号更刺眼

"风把秋/天吹到了/窗台上" —— 一眼就是机器排的。
用 `jieba.lcut` 拿词边界，切点 = 离均分点最近、且不落在"的/了/着/在/一"上的那个。
先试 1 行、2 行、3 行，各求最大字号，**字号掉到 0.8 倍以下才换行数**。

### 91-7 线稿（wire/etching）不吃大墨底

细线缩到 0.2W 就没了；压在同色墨上等于消失。
两条一起改：`D_SCALE=1.32` 放大 + `where="none"` 不上墨底。
学术/数理这类单色稿，纸 + 线 + 字就是最干净的版面。

### 91-8 遮挡 bbox 必须是左上角

`place()` 原来返回 `(cx, cy, w, h)`，`_inter()` 按左上角算 —— 判重叠全错，
所以文字框"避让"永远报 0，ginkgo 盖住"上"字没人管。
**返回 (x, y, w, h)**，`_fit_hole()` 才有意义。

### 91-9 果实类放大就是棒棒糖

橡果/栗子/松果带一根小棍，放到 0.3W 就是一根插着球的棍子。
`ACCENT_ONLY` 在主角级手势（ring/hero/drift/hanging）里降权到底，
只允许在 shelf/field 里当小配重。

### 91-10 六套模板回归

`--cover compose` 六套全部保真 1.0，落 `_poster/compose-<id>-c-compose-<hash>.png`（RGBA）。
`--cover` 现在四档：poster / band / wreath / compose。

---

## 第 92 批：素材让 AI 选，排版让规则判

用户原话："这个选择如果直接用代码去实现，有点过于简单……那些图标可以涵盖很多领域，
我更寄希望于让 AI 自己去选择，他调出已经有的目录，然后从里面去选择相应的东西。
至于排版，可以去找找看有没有排版的教程、好看一点的规则，然后利用这些规则和教程
去把整个推文做出来。"

### 92-1 关键词表是在替 AI 做选择

`illust_lib.CAT_WORDS`（"雪"→冬季、"黎曼"→数理）能跑，但它是**我**的判断：
一张"书"可以配读书、论文、知识付费、旧书店，关键词表永远漏。
改法：`illust_catalog.digest/brief` 只**陈列**（题材→物件+中文注+画法+是否单色），
选择权交给 AI（plan.illust.picks）；`resolve` 只做校验，点不到就报 `missing`，
**绝不静默换成别的东西**。

### 92-2 AI 选"配什么"，代码选"用哪张"

第一版让 AI 点名后跳过所有筛选，结果一张封面上并排：手绘水彩枫叶 +
描边卡通栗子 + 细线银杏 —— 三家店的货（用户上一轮骂的就是这个）。
分工要写死：**AI 决定配什么（概念），代码决定用哪张（成套）**。
`_harmonize()` 按 base 投票选主画法，每个 base 保留该画法的所有姿态。

### 92-3 覆盖率不能按 bbox 算

`place()` 返回的 bbox 对一片叶子来说大半是透明的。按框算面积，
稀疏环被报成"太满（0.34）"、出血大图被报成"更满（0.73）"，
方向都反了。必须数**不透明像素**（`alpha>25`）：真实值 0.09–0.19。

### 92-4 线稿的"空"测不了

线稿封面像素覆盖率 0.07，规则一上来就报"太空"。但看图像是有设计的
（大环面出血 + 标题压中线）。一条 2px 的线和一块实心面，覆盖率能差 20 倍 ——
**量具不对，就该承认测不了**，而不是把阈值放宽到 0.88 假装能测。
现在 mono 直接跳过 C2 并记录 `white_skipped`。

### 92-5 规则阈值要按构图类型分派

同一个"留白 15%–58%"用在所有封面上必错：围一圈中空是构图本身，
出血大图压角也是构图本身。C2/C3/C6 现在都按 gesture 给区间/开关：
- C2 区间：ring 45%–80%，hero 32%–72%，shelf 40%–78%
- C3 出血：ring/hanging 不要求（整件在画内是它们的构图）
- C6 重心：只查 ring/arc（其余构图重心天然在角上/底部）

**一条规则用错地方，比没有规则更坏**：它会把所有合法构图判死，逼着人忽略告警。

### 92-6 正文字号不能用"出现最多"来定

模板里 10px（页脚/图注）出现 5 次、16px（正文）4 次，取 max 就拿到 10px，
行长被算成 59 字，一篇正常稿子全红。正确口径：**只看正文区间 14–18px**
里出现最多的那一档。

### 92-7 line-height:0 不是排版参数

为了消图片间隙，wrapper 上写了 32 个 `line-height:0`。直接统计"最常见的行高"
得到 0.0，然后报"正文行高 0"。统计前必须过滤 `<0.9` 的值。

### 92-8 对齐只算长段落

图注也是正文号（14px），但它居中是天经地义。把图注算进"正文对齐"，
每一篇有图注的稿子都会被报"混用对齐"。改成只统计**含 ≥40 个汉字**的块。

### 92-9 排版规则要在字号收敛之后跑

`render` 之后立刻跑规则，看到的是渲染器的**中间态**（8–9 档野字号），
报"字阶太密"是在报中间产物。规则检查放两处：
`_render` 里给"预览"（带 note），`_quality`（跑完 typography.normalize）里给"结论"。

### 92-10 接线：plan.illust.picks → 一张图 → 换封面 section

`skeleton_build` 的封面是 HTML 结构，不是位图。为了不碰核心渲染，
在 `_render` 拿到 html 之后：`illust_cover.inject()` 生成 PNG →
用 `cover_span()`（与 template_build 同口径：顶层第一个 section 里的第二个 section）
替换成 `<section><img/></section>`。塞错最多难看，不会把正文搞崩。

产物：
- `backend/services/illust_catalog.py` 目录 + 解析
- `backend/services/illust_cover.py` 画封面 + 注入 + 正文体检
- `tools/layout_rules.py` 15 条规则（C1–C7 / T1–T7 / W1）
- `docs/排版规则.md` 来源、阈值、取舍
- 工具 3 个：`illust_catalog` / `illust_cover` / `layout_review`

---

## 第 93 批：规则从 15 条扩到 24 条 + 方法层

用户的原话："方法还是有点烧，可以再多找点排版的教程和方法。"
所以这一批补的不是**更多插图**，是**更多能落到数字上的排版学**：
8pt 网格、基线节奏、跳跃率、F 型动线、分段二选一、中文标点。

### 93-1 段落块要从**标签栈**里取最内层

原来的 `_blocks()` 用非贪婪正则 `<(section|p)[^>]*>(.*?)</\1>`。它从**最外层**
容器开标签开始匹配，一路吃到最外层的第一个 `</section>` —— 于是第一段正文
被吞进"容器块"里（容器含 `<section>` → 丢弃）。4 段只剩 3 段，单段字数
恰好卡在阈值下方，T10 永远不报。

改成扫开/闭标签、按栈取最内层（`inner` 里不再含块标签才算段落）。

### 93-2 颜色数要按**色相族**算，还要排除 background-color

两个错叠在一起：
- 正则 `color\s*:` 会把 `background-color:` 一起匹配，满篇淡色底全成了"强调色"；
- 主色 `#479A8B` 和它的深浅 `#6CBCAD`、`#018B71` 是**一套色**，按 hex 数成 3 种。

结果每一篇正常稿子都报"强调色 5–7 种"。正确做法：负向前瞻排除 `background-`，
再把色相 ±20° 聚成一族。现在一篇通常 1–3 族。

### 93-3 段距要用"空白"量，不能用 margin 绝对值

行高 1.6 和 2.0 的稿子，同样 16px 的 margin 观感差很多：
- 行间空白 = 行高 − 字号（1.8×14 时是 11.2px）
- 段间空白 = 行间空白 + margin

判"段落粘住"要比的是 `段间空白 / 行间空白`（<1.35 才算粘），
比 margin 直接对着行高比，会在 1.95 行高的版面里把正常段距判成"太紧"。

### 93-4 封面规则只对**对称构图**成立

- C9 左右配重：hero 压一侧、field 飘一片、drift 顺风走，单边重是构图本身 →
  只对 ring/arc 检查；corner/shelf/stack/hanging 连量都不量。
- C6 重心：arc（下弧）本来就把重量压在下缘 → 只检查**横向**居中。
- C3 出血：stack（侧堆）把货堆在右边缘**内侧**、靠一根竖线立住，不出血 →
  从要求出血的名单里去掉。

再次印证 92-5：一条规则用错地方，比没有规则更坏。

### 93-5 软提示 ≠ 不合格

4px 网格差 2px（14 vs 16）、字号多一档 —— 值得看一眼，但不该把整篇判死。
`_ok(..., soft=True)` 的 issue 只记在报告里，`review()` 只拿**硬规则**算 `ok`，
并额外给 `hard` / `soft` 两个计数。

### 93-6 点名点少了不能让手势崩

AI 只点了 2 件素材却选了 `ring`（要 9 件），`g_ring` 直接 IndexError。
`compose()` 在调用手势前把 `sp` 循环补足到 `need`，并在 `info["short"]`
里如实记"少了几件"——画得出来，也能被人看见是素材不够。

### 93-7 规则要能"说怎么做"，不是只会说"没过"

`review()` 多了 `advice`：失败的规则 id 映射到方法层（M1–M11）的原话。
`build_plan` 的 user prompt 前面也多了一段【排版方法】，
与方法层同一个来源（`layout_rules.methods_brief()`），不会文档一套、提示词一套。

产物：
- `tools/layout_rules.py` 24 条规则 + 11 条方法 + 软硬两级
- `_test_p93.py` 14 项自检（每条新规则都要能咬人 + 18 篇真实产物零误报）
- `docs/排版规则.md` 补来源、阈值、方法层

---

## 第 94 批：画法成套 + 按规则改稿

### 94-1 「按 base 投票」选不出成套：票投完了还是三家店

`_harmonize` 原来在**已经取好的那一张**里投票，物件没有主画法就回退 `xs[:1]`。
科学类五件（icosahedron/trefoil/mobius/torus/cube-frame）取出来是
glyph/etching/wire/etching/glyph，主画法 wire 只有 1 件命中，其余四件各回各的
→ C7 每次报「混了 3 种画法」。**问题不在投票，在候选集**：`resolve(per=1)` 每个
物件只给一张，代码没得选。

改法两级：`resolve(by_style=True)` 每个物件**每种画法各给一张**；
`_harmonize` 先按**族**（色块 / 线条）投票，再在族内选覆盖物件最多的画法，
每个物件回它的全部姿态；族里没有这个物件的，**放下并上报**（不替换）。
那五件现在全是 wire，C7 干净。

### 94-2 C7 要按「族」量，不能按 style 名字量

水彩、平涂、纸片拼贴都是"有色块的一套插画"，线框、蚀刻、单线都是"走线的一套"。
按 style 名字数，一套正常插画会被判成 3 种画法；按族数才对得上读者的眼睛。
同族不同画法退成**提示**（soft），跨族才判红。
族表在 `compose.FAMILY` 与 `layout_rules.FAMILY` 各有一份（依赖方向不允许互相
import），`_test_p94.py` 第 1 项就是校验两张表一致 —— 改一处必须改另一处。

### 94-3 素材不够时，"太空/围不成圈"不是构图的问题

AI 点了 4 件却选了 ring（要 9 件），`compose` 会把素材重复补到 9 件，
盒子数看着够、质心却偏；grid 只有 4 件时留白远超上限。这时候报 C2/C6 的
红，等于**拿成品的尺子量半成品**。`info` 里补 `short / uniq / want`，
这两条改成 soft，提示里写清"只有 4 件不同的素材（环要 9 件）"。

### 94-4 段距的兜底会把"明确写了 0"改回 14

缩进排版（text-indent:2em）的正确段距是 0。`measure_html` 里
"正文块没有非零段距就退回全篇 `margin:` 正则"这条兜底，把 0 当成"没量到"，
于是量出 14px，T8 判"又缩进又空行"。加了 `zero_gap` 标记：明确写了 0 的，
不再兜底。**兜底逻辑只该在"真的什么都没有"时生效**。

### 94-5 改稿器要"改完自己再过一遍体检"

`fix()` 第一版把众数 6px 的段距吸附到 8px —— 8px 仍然不满足 T8 的
"段间空白 ≥ 行间 ×1.35"，改完还是红的。正确做法是先算下限
（`lead × 1.35` 向上取 4 的倍数），再和众数取大。
返回里必须带 `after`（重新体检的结果），试纸是**同一份连修两遍第二遍为空**。

### 94-6 换字重/颜色是设计决定，不是机械修正

同字号小标题样式不统一（T12）只**报**不改：把强调色标题统一成黑色，
版面的重点会一起消失。改稿器只做"数值可判、改了不会改变意图"的事
（段距、间距、标点）。这条边界要写在代码注释里，不然下一批很容易"顺手也改掉"。

### 94-7 corner 挂不住杯子：构图合用与否由代码把关

corner 是"一枝横伸进来、叶挂在枝上"。AI 给一组书桌物件（书/笔/杯/钟）选
corner，画出来是几件小图标浮在纸边。宽高比看不出来（杯子也是横的），
要看"长在枝上的"还是"摆在桌上的"——按素材题材判（秋/冬/春/夏/植物/果蔬/装饰），
不足 2 件就换 shelf，并在 `info["gesture_swap"]` 里说明。
**AI 决定配什么，代码保证这个构图成立**；换掉了要让人看见。

产物：
- `_test_p94.py` 22 项（族表一致、按画法取样、成套、素材不足降级、T7/T12、改稿幂等、18 篇回归）
- 50 组封面矩阵（5 题材 × 10 构图）零硬性失败
- `render_article.py --cover compose` 输出成套画法与构图替换

### 94-8 主角要按"实心面积"选，不能按顺序选

`g_hero` 原来取 `(sp*2)[:3]`，第一个点名的就是主角。书桌那组第一件是毛笔 ——
又细又长，放大到 0.68W 只变成贴着左边的一条，留白 0.753（C2 判"太空"），
读者看到的不是"大图"而是"一支被裁掉的笔"。
改成按 **实心面积 ×（长宽比是否接近方图）** 挑主角：闹钟当了主角，留白 0.646。

### 94-9 `_unify` 不能给近白像素强塞饱和度

`_unify` 把饱和度夹到 `[0.34, 0.96]`。RGB 三通道几乎相等的近白像素，
HSV 的 H 是纯噪声 —— 强行抬到 0.34，等于**给每个像素随机上一个色**。
闹钟铃铛内侧放大后是一片粉紫麻点（1675 个粉色像素）。
只夹"真有色"的像素（`s >= 0.12`），近白的原样保留。

### 94-10 构图换掉了要说出来

`corner` 换成 `shelf`、`hanging` 换成 `drift`，`info["gesture_swap"]` 里写明理由，
`render_article.py` 也会打出来。AI 的意图被改了，人得看见 —— 静默改构图
和静默换素材是同一类错。

---

## 第 95 批：底色（场合规则 + 多色晕染）

### 95-1 低透明度的薄色，用 sRGB 的 H 量不出"多色"

底色是三块颜色各 0.1–0.2 的透明度叠在近白纸上。用 HSV 的 H 量，三块不同的蓝
（花青/青/雾蓝）全部落在同一个 30° 区间，量出来 `fams=1`、色相跨度 1–5°，
于是每一张都被判"单色压暗"。
**换成 ΔLab 的方向**：像素减去底色，在 L*a*b* 里的 (a,b) 就是"颜料加进来的
方向"，与加了多少无关。同一张立刻量出 3 族、20°+。量具换了，结论才成立。

### 95-2 半径用百分比，长文会被拉成"雾带"

`radial-gradient(ellipse 40% 40%)` 的百分比是相对**元素盒子**。文章 4020px 高，
40% 就是 1600px 的纵向半径 —— 第一屏之外整片一个颜色，看着像蒙了层雾。
半径按 640 版心折算成 `px`，位置保留百分比（上/下/角要跟着整页走）。

### 95-3 封面是不透明的，页面渐变会在它下面留一条接缝

封面图 768px 高，盖住页面最上面那段；渐变在那里照样在算，
一过封面底边就露出比封面深一档的颜色。给一层
`linear-gradient(底色 0 740px → 透明 1020px)` 把晕染推迟到封面下方。
改完复测接缝两侧像素：249,251,252 → 246,248,251，连续。

### 95-4 1.2 倍屏的渐变抖色会被当成硬边

Edge 截图（deviceScaleFactor 1.2）里，渐变隔行交替 ±8 级，
`max|∇L|` 直接取到 0.033，B6 判"色块拼接"。
先过 3×3 均值再取 99.9 分位 —— 眼睛看不见的抖色不是设计缺陷。
**量具的噪声要先排除，再谈阈值。**

### 95-5 团与团全压在一起，最后画的那个颜色吃掉整片

色团半径 0.5–0.8 版心宽、5 个位置，必然大面积重叠；顺序合成的结果是
最后那层占主导，量出来只有一个色相。改成半径 0.30–0.55（留出各自的芯），
再按"色量 = 透明度 × 面积"配平三个颜色。同一 seed 从 1 族变 2–3 族。

### 95-6 正式场合要**摁回去**，不能只写在提示词里

"新闻用白底"如果只写在提示词，模型总有几次给暖底。`FORMAL` 词表命中标题
（通告/公告/财报/招聘/讣告…）就锁 `white`，AI 点名的 kind 直接作废。
**能代码保证的，不要交给模型自觉。**

### 95-7 没量过的深色底不发

一开始写了 `deep`（墨底反白），量出来：明度起伏 0.004（平）、
对比度 4.5:1（不够）、色相 1 族。三项都不过，于是整条分支删掉。
少一种底色不丢人，发一个没量过的模式才丢人。

### 95-8 白底上"多一个字符都不给"

纯白的 CSS 就是 `background:#FFFFFF;padding:0;`，没有 background-image、
没有纹理、没有渐变。`tokens["pattern"]` 强制 `none`。
文案里的"正式感"，多半来自这种**什么都不加**。

产物：
- `tools/bg_rules.py`（5 种底色 + 9 条规则 + 5 条方法 + 预览/量测）
- `backend/services/article_bg.py`（plan → tokens 的接线）
- `_test_p95.py` 40 项（含 Edge 真渲染三项底色）
- `docs/底色规则.md`
- 第 38 个工具 `bg_check`

### 95-9 封面构图不能直接拿来当"内文配图"

`compose()` 是**封面**构图：它总在找一个"给标题用的空"，没有字的时候那块空
就成了死白；hero/field 还会把物件排出画外。内文图是独立的图，只要求
"主体清楚、大小一致、站在一条基线上"，于是单独加了 `inline()`：
2–3 件一排、按内容裁边再居中、不裁切不出血。

### 95-10 图组框是给照片的，插画塞进去会被切

`wechat_frame` 的图组用 `aspect-ratio + object-fit:cover + 异形圆角`，
照片被裁掉一角没关系，插画被裁就是"断手断脚"。
两个选择：`object-fit:contain`（图完整，但框里留白）或者干脆不放图。
这一版选了后者（`--drop-gallery`）：宁可少一组图，不要一组切坏的图。

### 95-11 开关写在前面、默认值写在后面 —— 等于没写

`--drop-gallery` 先把 `imgs = []`，隔两行又来一句
`imgs = ["../_ph/ph-3x2.png", ...]`，把刚清空的列表覆盖回去。
表现是"参数明明传了却不生效"，而日志一切正常。
**开关要落在最后一个赋值上**（`[] if flag else [...]`），或者干脆只留一处默认值。

### 95-12 截图会和代码不同步，必须用第二把尺子复核

同一份 HTML，`T.shoot()` 报 2463px、浏览器里 `#wx` 实际 3162px，
截图上还带着上一版的灰占位框。判断"改没改对"不能只看截图工具的返回值：
用 puppeteer 读 `getBoundingClientRect()`、或者换名字重截一次再比。
**截图是证据，不是结论。**

---

## 第 96 批：风格 → 底色

### 96-1 示意图比实机浓一倍：预览的半径少乘了一个 2

`css()` 里写 `radial-gradient(ellipse rx*640*2 px ...)`，`paint()` 里写
`rx * w`。同一个色团，预览图上只有实机的一半大。
后果：所有"多色晕染""明度有起伏"的指标都是在半个色团上量的 ——
数字漂亮，真机截图一片白。**预览和 CSS 必须共用同一个尺寸表达式**，
能写成同一个函数就写成一个。

### 96-2 竖径要按幅宽折，不能按页高折

`css()` 里 `ry` 也是乘 640（不乘页高，否则圆在长页面上会被拉成雾带），
`paint()` 里却乘了 `h`。3162px 的页面上，示意图里的团比实机高 2.8 倍，
于是"示意图满页有色、截图只有第一屏"。横向和纵向必须用同一个基准。

### 96-3 逐像素量色相，量不出"混合"

三个颜色叠在一处，每个像素都是平均值，逐像素看就是同一个方向 ——
越是"混得好"，`hue_fams` 越接近 1。用户要的恰恰是混合。
改法：另算 `hue_cell`（6×6 区域均值方向），它回答"整片有没有色相漂移"。

### 96-4 `mono` 配方拿 `multi` 的尺子量，永远不会合格

`fresh` 的三个色（汁绿/芽绿/青绿）本来就落在同一段色相里，要求它"≥2 个色相族"
是拿多色系的尺子量单色系。分层：`mono` 只守明度起伏 + 色相漂移 ≥4.5°；
`multi` 才要求 ≥2 族、≥8°。**阈值按配方分档**，和排版规则按手势分档同一个道理。

### 96-5 团数不是颜色数的倍数 → 总有一个颜色只出现一次

5 个色团轮 3 个颜色，第三个颜色只分到 1 团，稍一重叠就被吃掉。
实测 `fresh` 在 120 个 seed 里有 21 次塌成单色。
**团数向上取整到颜色数的倍数**，配平才有意义。

### 96-6 色团"大到铺满"和"小到能分开"是二选一 —— 所以要铺两遍

大到铺满 → 颜色互相盖住，只剩一个色相；小到分开 → 3000px 的页面上
一行一行之间全是死白。湿画法的答案是**两遍**：极淡的大底水（3–5 团）
保证整页有色，小而略浓的色点（5–12 团）保证色相可辨。

### 96-7 色团数量要按页长排，不是按构图点排

9 个色团在 3162px 的页面上只排得出 3 行，行距 800px，中间全是白。
`grid` 的行数要由团数算（`rows = n/3`），其余构图多出来的团要
**整排往下挪半页**再画一遍，不能挤在旁边的点上（挤在旁边是一坨浓一坨白）。

### 96-8 手工猜的阈值必然错

`STYLE_SIG` 第一次是拍出来的（tech 扁平度 0.72–1.00、daily 重心 0.58–0.90），
实测一次全错（1.02 / 0.91）。**区间只能从实测定**：每种风格跑 12 个 seed，
取 min–max，再留一格余量。写死"应该是 0.8"的地方，早晚要还。

### 96-9 风格距离只比颜色，会把"铺满"和"三条横笔"判成同一类

`tech`（冷蓝铺满）和 `edu`（米白三条横笔）的色相统计几乎一样，
只用 (色相数/跨度/明度起伏/彩度) 算距离得 0.19 —— 判"太像"，但人一眼就分得开。
特征向量必须加**分布**维（扁平度、纵向重心），加上之后差距 0.75。

### 96-10 正式锁稿必须压得住 style

加了风格层之后，`pick` 里 style 优先于一切，正式词就失效了 ——
一条招聘通告配了水墨底，等于把"公告"写成了"散文"。
`spec()` 里要先判 `FORMAL`，命中就无视 style。**能代码保证的，不要交给模型自觉。**

### 96-11 40 项全绿，截图还是白的

底水加到位、B1–B12 全过、`_test_p95.py` 40/40，
但第二屏截图量出来色差只有 4.6/255。原因不是规则错了，是**规则量的口径**
（`core_p5` 只保证"字压得住"，不保证"看得出有颜色"）。
判"有没有底色"要量**背景像素与底色的色差中位数**，不是核心亮度。
指标绿 ≠ 满意，这条又说中了一次。

---

## 第 97 批：局部底纹（海报块）

### 97-1 多层背景，先写的在上面 —— 底色把花纹全盖住了

`background-image` 是逗号分隔的多层，**第一层在最上面**。第一版把不透明的
深蓝渐变写在第一位，于是点阵、晶格全被压在底下：截图里是一块干净的深蓝，
"花纹没生效"看起来像 `background-size` 写错了，其实是图层顺序错了。
底色层必须**最后**拼进去（`_layers()` 返回 `花纹 + 底色`）。

### 97-2 命令行参数没进 plan，打印和实际是两篇文章

`--style tech` 只改了 `render_article.py` 里算出来的 `bsp`（用来打印"科技·精密"），
没写进 `plan["bg"]`。而产线 inside `build()` 读的是 `plan.bg` —— 于是
**日志说科技风、成品还是默认底**。加了局部块之后更明显：块只按 `sp["style"]`
选，style 是空的就一块都不出。
教训：**参数必须在入口处一次写进 plan**，不能"外面算一份、里面读另一份"。

### 97-3 海报带塞进章节外框，就成了"卡片里的一张图"

`sections` 的 blocks 会被 `WC.section_frame()` 整段包进一条发丝线外框。
海报带在 blocks 循环末尾 append，就跟着进了框 —— 一条本该通栏的墙，
变成卡片里的小图。必须在**外框收口之后**插。

### 97-4 随机撒点必然聚成三簇

`_molecule` 第一版用 `uniform` 撒 14 个点连最近邻，结果永远左边一坨、
中间一大片空、右边一坨 —— 看着像污点，不像结构。
改**抖动网格**：先按 8×3 均分格子，每格抖一个点，再连最近两个。
疏密是均匀的，才像一张网。

### 97-5 图纹样不能压字

分子/电路/等高线画不成渐变，只能出 PNG。把文字压到 PNG 上只有负 margin
一条路 —— 微信禁绝对定位，换个客户端就错位。
所以这类纹样**只生成海报带，不生成块**（`only_img` 分支）。图就是图。

### 97-6 深底挨着深底，就是两块黑板

海报带最初贴在封面下面，而第一章的章头也是深底块 —— 两个深色块中间只隔
几十像素，整块版面像被劈成两半。带挪到**第一章末**：读者读完开篇正好翻页。

### 97-7 同一个风格名，深浅两套底不能共用一个 base

`STYLE_PLATE["tech"]["base"]` 是深蓝 `#0A1D31`，写 `tone="light"` 时它还是
深蓝 —— 于是浅底块用了深底，黑字压在深蓝上，M3 直接判死。
底必须按 tone 分两套（`base` / `base_light`），不能只存一个。

### 97-8 浅色块在纸上"看不见"

`edu` 的块底一开始是 `#FBF6E9`，而整页底是 `#FDFCF7` —— 差 2 个色阶，
块和纸糊成一片，"这一块"根本不存在。浅色块要比纸明显深一档（`#F8F1DE`），
不然规则全绿、眼睛看不到块。

---

## 第 98 批：局部块的羽化（2026-12-02）

用户看完 97 批的成品：「局部底纹有的可以有一个渐变，渐变到白色，要不然太突兀，
如果局部底纹的颜色比较深的话。」
97 批的 docstring 里原本写的是"不渐隐、不装成纸的一部分"—— 这条被推翻了。

### 98-1 羽化不能画 `transparent`

最直觉的写法是给块加一层 `linear-gradient(to bottom, transparent, base)` 之类的
遮罩。**不行**：这一整块是一张多层背景，最底下 `background-color` 是不透明的，
"透明"透出来的是那层深蓝，不是纸。结果就是花纹淡了、边线还在。

羽化只能**往回画纸色**：`rgba(纸色,1) → rgba(纸色,0)`，连底色一起盖。

### 98-2 纸色不能写死 `#fff`

靛青页 `#F8FAFC`、暖调 `#FDFBF8`、讲义 `#F8F1DE` —— 都不是纯白。
写死白，块边上会出现一圈白得发亮的晕，比硬边还难看。
纸色从 `bg_rules.spec()` 的 `base` 传进 `css(paper=...)`。

### 98-3 `background-position` 里的 `%%` 会被原样写进 HTML

`"0 100%%"` 这种字符串（没有走 `%` 格式化）会原样输出成 `0 100%%` ——
整个 `background-position` 声明失效，回到默认的 `0 0`：
上下两条羽化层全跑到顶上，叠成一个"中间暗两头亮"的怪带，块边依旧是硬线。
第一版就是这么翻的，而且**截图里看得见怪带**才发现（先量数字才发现不对劲）。

### 98-4 `background-repeat` 的列表会循环补位

只写 `background-repeat:no-repeat,no-repeat`（两条羽化层），
七层背景会按 CSS 规则**循环补位**：剩下五层也跟着 `no-repeat`，
点阵就只剩左上角一个点。
必须一层一个值 —— 有几个层就写几个。

### 98-5 线性 alpha 的斜坡像蒙了层雾

两点式（1 → 0）的渐变，中段一直是半透明的深色，看着像玻璃上结了雾。
四个停靠点（1 / .66 / .30 / 0）≈ `(1-t)^1.5`：靠近纸色掉得快，
靠近深色收得慢，才像光衰减。真机量：34px 的带子 37 行（1.2 倍屏），
逐行最大跳变 0.028（旧版是 1 行、跳变 0.63）。

### 98-6 字必须让开渐变带

深底上的字是反白的，压在半透明渐变上等于压在一层浅色上，M3 的 4.5:1 立刻失守。
留白跟着羽化走：`padding = 原值 + max(0, fade - 14)`，字永远落在实的芯里，
离渐变终点至少 16px。

---

## 第 99 批：一篇只给一块（2026-12-02）

用户看完 98 批的成品：「只要加一个就够了，就是头加一个，剩下的就不用再加了，
要不然你一会儿出现一条杠，一会儿出现一条杠也不好看……这不知道还以为被狗啃了。」

### 99-1 "一块"是算上封面的

97 批按"局部"想，给了一处章头块 + 一条海报带，同一篇里就有两处深色。
再往上看，`--cover poster` 的封面本来就是"插画 + 压在插画上的一条标题色带"，
于是第一屏里变成三条横杠，头两条只隔一百来像素 —— 这就是"被狗啃"。

结论：**全篇只一块，"头"算在内**。封面已经是带子/深色块，正文就一块都不加。
不是"少放一块"，是这一篇的"头"已经被封面占了。

### 99-2 `_cover_band` 必须写在皮肤之后

`build()` 里第 205 行写 `tokens["_cover_band"]=...` 是无效代码：
`_SK.tokens(sk)` 在第 245 行**整个换掉** tokens 字典。写早了就是白写，
而且现象很迷惑 —— 打印的 plan 里明明有 `--style`，成品却一点没变。
凡是"加在 tokens 上的旗子"，一律写在皮肤之后。

### 99-3 块和带不能并存

`post = {"tech":"molecule","ink":"contour"}` 这张写死的表，会让 tech 同时拿到
"点阵块 + 分子带"。改成 `post = motif if only_img else ""` —— 能压字的纹样
走块，只能当图的纹样走带，一篇里只有一样东西。

### 99-4 数横带要看边缘列，不能看整行

标题是反白的，一行行平均会把深色带子从中间抬亮（0.35 → 0.56），
一条带子被切成两段、甚至判不出来。取左边距 8–40px 的中位数：
那里是块的内边距，只有底色、没有字。真机量：p98 两条（530–714、776–958），
p99 只剩一条（530–714）。

## 第 100 批（2026-12-04）· Agent 执行能力（命令 / 服务 / 环境）

用户原话："所有现在有的 Agent 的功能它都要有……直接丢给内置的 Agent 然后让它自己去做。"
所以这次不是加提示词，是真加了一层 `services/agent_core/shell.py`。踩到的：

### 100-1 推理型模型的 max_tokens 压太低，工具调用会"半句话"

"快"档原来是 900 token，deepseek-v4.1-flash 先花在 reasoning 上，工具调用参数被截成空，
模型以为没拿到结果 → 同一件事反复查 3 遍。实测标准档 1200 三步做完，快档 900 六步还答不准。
快档下限改 2048。**看到"工具调了但结果像没看见"，先看 max_tokens，不要先怀疑工具。**

### 100-2 模型会 A→B→A 来回查，护栏只数"连续"永远拦不住

`guard` 原来只数连续同名同参数，`sysinfo→check_port→sysinfo` 时连续计数是 0。
改成在最近 6 次里数同名同参数；sysinfo/get_time/list_processes 上限 1 次，
check_port/list_dir/find_files 上限 2 次。**别把"重复"只理解成连续。**

### 100-3 被拦的那一步会把上一份数据顶掉

软拒绝把 `last_result` 换成错误信息，模型最后一轮只看到"别重复调"，前面查到的显卡/端口
反而丢了，答案变成"你要的话我再列一份"。给查询类工具加**一次任务内的短时缓存**
（sysinfo 60s、check_port 3s），重复问直接回放原结果，别让护栏把数据弄丢。

### 100-4 "先问再做"不能只靠提示词

模型被 `need_confirm` 拒了之后，会在同一轮自己补 `confirm=true` 再来一次 —— 用户根本没说话。
加了 `_pending_confirm`：本轮只要问过，同命令的 `confirm=true` 一律拦下，必须等下一轮。
下一轮用户说"同意/可以/装吧"由路由层识别成 `approved=True`，执行类工具自动带 confirm，
**用户点了头还要再问一遍，等于没做**。

### 100-5 一个注释吃掉了 if，整块变成"无条件执行"

写注释时把 `if` 接在注释行尾（`# …才会真正执行。            if args.get(...)`），
整行成了注释，下面 16 空格缩进的块被上面那个 `if approved` 收编 —— 语法合法、逻辑全错：
只要用户同意，第一句就被"自己补确认，拦下"。**改完缩进块，务必看一眼 if 和正文是否分行。**

### 100-6 只读命令要认"带路径的解释器"

`D:/.../.venv/Scripts/python.exe -m pip show requests` 原来不匹配 `^pip show`，
被当成"改动电脑"，白白多问一轮。加了 `_SAFE_PIP` / `_SAFE_PY`：允许可选路径前缀、
`python -m pip list|show|freeze|--version`。**列只读名单要考虑模型真实写法，不是理想写法。**

### 100-7 起常驻服务必须收进程树，且不能等它结束

`run_command("python main.py")` 会一直不返回（服务不退出）。常驻服务一律走
`start_process`：`Popen` + 日志文件 + `CREATE_NO_WINDOW`，先等 2–3 秒看是否秒退。
停的时候 Windows 用 `taskkill /F /T`，POSIX 用 `killpg`，否则子进程成孤儿、端口一直占着。

### 100-8 输出只回头尾，全文必须落盘

pip / ComfyUI 日志几万字，全塞回模型既贵又会被观察截断（通用模式只留 2600 字 JSON）。
`run_command` / `run_python` / `pip_install` 统一把全文写 `_procs/*.log`，返回头 600 + 尾 1400，
另给 `log` 路径。**别让"截断"发生在模型看不到的地方。**

## 第 101 批 · 文案专业化 + 界面语言

### 101-1 scoped 样式管不到 v-html 里的标签

把文案搬进词典后，含 `<code>` 的说明只能用 `v-html` 渲染；但 scoped CSS 会给模板元素加
`data-v-xxx`，**v-html 生成的子元素没有这个属性** → `.ap-hint code` 灰底直接失效，
路径和 `.bak-时间戳` 变成和正文一样的一串字。必须写 `.ap-hint :deep(code)`。

### 101-2 英文按宽度选词，不按语义直译

顶栏 8 项照直译（AI Workflow / Image Capture / Templates & Styles）在 1440 宽下被
naive-ui 截成 `Wri… / Imag… / Tra…`。中文 2–4 字，英文 8 个词要 700px+。
导航文案按**能放下**选短词（Write / Images / Workflow / Capture / Templates / Trash / Craft / Settings），
长说明放页面内，不塞进导航。

### 101-3 英文单复数会把 "1 steps" 印到界面上

`'{n} steps'` 在 n=1 时文法错。`t()` 里加一条：`n===1` 且存在 `key#one` 就取它。
中文不需要这些键（没有就回落），所以 `#one` 只写在 en.js，键集对比要放过它。

### 101-4 userSettings.set 不能写在模块加载期

`i18n/index.js` 初始化时只能**读** `cs_locale`。模块加载期调 `userSettings.set`
会在 `hydrate()` 之前写，字典水合还没完成，后端会被推一次空值。写入只发生在 `setLocale()`。

### 101-5 同一个说明有两份就会漂

`shell.EXEC_INFO` 与 `fsguard.EXEC_INFO` 各写一套，auto 档一度一边写"危险命令仍然硬拦"、
一边多一句"（装插件、配环境最省事）"。`_test_p101.py` 直接断言两者相等。
**用户能看到的档位说明由前端词典给**，后端那份只服务 API 与文档，但必须同义。

### 101-6 npm run build 的 emptyOutDir 会撞安全删除超时

第一次构建在 `prepareOutDir` 上失败：`[safe-delete] 操作失败 … ETIMEDOUT`（97MB / 上千文件）。
处理方式：`mv dist dist_old_xxx` 再 build（目录不存在就不用清），不要反复重试。
被挪走的旧目录在本机安全删除策略下**删不掉**（`trash-failed`），只能留给用户手动删。

### 101-7 _sync_dist.py 要 3 分钟，前台跑会被掐

它要对 3 个安装目录各做一遍 md5 + 复制 + 清理，97MB×3。前台跑会在 120s 被 SIGTERM，
**表现是没有输出、退出码 1**，很容易误判成脚本坏了。一律后台跑并看日志。

### 101-8 自检脚本用相对 cwd 时必须从项目根跑

`_test_p100.py` 里 `start_process(..., cwd="data/agent_workspace")` 是相对**进程 CWD** 解析的。
在 `frontend/` 下跑会解析成 `frontend/data/agent_workspace` → 三条 start_process 全红
（"工作目录不存在"）。看到这三条同时红，先看是不是站错目录。

## 第 102 批 · 语音输入 + 输入框自动增高

### 102-1 同级选择器按书写顺序决胜
`.ac-mic.on`（想染红）写在 `.ac-attach.on`（蓝）前面 → 同是两级类选择器，后写的赢，
录音时麦克风按钮还是蓝色。改样式前先看同类规则的顺序，必要时加注释钉住。

### 102-2 Web Speech API 不支持时不能静默失败
Chrome/Edge 有 `webkitSpeechRecognition`，但别的浏览器可能没有；直接 `new` 会抛错。
启动时先探测构造器，不支持则按钮 `disabled` + title 写明「请用 Edge 或 Chrome」，
不要放一个点了没反应的按钮。

### 102-3 边说边写输入框会被覆盖
识别结果按段返回，若每次都从「当前输入框」追加，用户手动改过的字会被下一段结果冲掉。
开始收音时锁定 `voiceBase`，期间 textarea `readonly`，每段结果都按 `voiceBase + 已确认文本` 重算。

### 102-4 `stop()` 会再触发一次 `onend`
手动结束后 `onend` 又跑一遍。用 `voiceOn` 做守卫：只有「非主动停止」才在 `onend` 里收尾，
否则会把刚写好的文字状态清掉。

### 102-5 headless 里验不了真麦克风
验收用 `evaluateOnNewDocument` 注入假的 `SpeechRecognition`（记录 start/stop、emit 结果），
能验完整交互链路，但**真实麦克风授权与在线识别服务仍需真机点一次**。
报告里要说明这一点，不能把 stub 全绿说成「麦克风实测通过」。

### 102-6 autoGrow 只设 max-height 不够
`textarea` 到上限前不该出现滚动条，到了上限要在框内滚。JS 里除了高度还要写
`el.style.overflowY = el.scrollHeight > 168 ? 'auto' : 'hidden'`。

### 102-7 旧默认尺寸会被偏好文件锁住
面板从 620 加宽到 720，但 `user_settings.json` 里存过 620 的用户永远看不到新默认。
把「恰好等于旧默认」视为未显式调过并升级；其他数值是用户自己拖的，原样保留。

## 第 103 批 · 会话归档与管理

### 103-1 "包含归档"不等于"只看归档"
`GET /agent-threads?archived=1` 原来的语义是「全都要」，做归档页时没法只拿归档会话；
改成三态 `0=进行中 / 1=全部 / 2=只看归档`，`thread.list_threads()` 加 `only_archived`。
不要前端拿到全部再过滤 —— 会话多了会白读一堆 `thread.json`。

### 103-2 导出/批量接口放在单条路由之后不会冲突
`/agent-threads/bulk` 是 POST，`/agent-threads/{id}` 是 PATCH/DELETE，方法不同；
`/agent-threads/{id}/export` 比 `/{id}` 多一段路径，也不会被吞。但**验证时一定要真发请求**，
别只凭路由顺序推断。

### 103-3 自检脚本里 urllib 的响应头键是小写
`dict(r.headers).get("Content-Disposition")` 永远是空；先 `{k.lower(): v ...}`。
同样，`api()` 已经把 JSON 响应 `json.loads` 成 dict 了，别再 `isinstance(js, str)` 判断。
这两条一度让导出两项误报失败，**产品代码没错**。

### 103-4 会话面板两层 sticky 会互相盖
页签 `z-index:2`，搜索行 `z-index:1` 且 `top:28px`；不设高度偏移，滚动时搜索框会压在页签上。

### 103-5 永久删除只放在归档页
进行中列表给「归档（可恢复）」，归档页才给「删除（不可恢复）」+ 二次确认。
这样用户点惯了的那个 × 不再直接抹掉数据；批量删除另走 `window.confirm`。

### 103-6 实机验收不要拿真实会话开刀
`_hist_fixture.py` 专门造三条 `归档验收A/B/C`，结束 `clean` 删掉；归档/删除操作只落在它们身上。
拿用户真历史做验收，测完就再也回不去了。

### 103-7 npm build 又撞安全删除超时
第 101 批的老问题复现：先 `mv dist dist_old_103` 再 build。旧目录本机删不掉，
`.gitignore` 已覆盖 `/frontend/dist_old_*/`，留着等用户手动清。


## 第 104 批 · 冷启动可靠性（发布前）

### 104-1 后端不能排在可选下载之后
旧 `start.bat` 的顺序是：核心依赖 → torch/ComfyUI/SAM → 后端 → 浏览器。
默认面板会等 150s，再下 200MB/2.6GB；用户在这段时间里看到的是"什么都没打开"。
改成**核心依赖一就绪就先起后端并开浏览器**，torch 等可选大件放后面；后端启动只有一处，
原位置必须删掉，否则两次 uvicorn 抢 8000。

### 104-2 cmd 里新写的中文注释会被 GBK 解码成乱码命令
`start.bat` 是 UTF-8 + CRLF，`chcp 65001` 在第二行；但用 PS 调 .bat 时，
新增的中文 `::` 注释仍被按 GBK 读到，报 "'锟藉悗闈…' is not recognized"。
**新插入的批处理注释一律用 ASCII 的 `REM`**；改完检查 `CRLF == LF` 且数量 > 700。

### 104-3 大小写不同的同名环境变量会让进程拉起抛异常
`https_proxy` 与 `HTTPS_PROXY`（http 同理）同时存在时，
`Start-Process` 报 `Item has already been added. Key in dictionary`。
拉起后端前在 PS 命令里用 `[Environment]::SetEnvironmentVariable($n,$null,'Process')`
清掉四个名字；只在 cmd 层 `set` 一个不够。

### 104-4 启动器找 output 时对空串 Join-Path 会炸
`Split-Path (Split-Path (Split-Path $ExeDir -Parent) -Parent)` 到盘符根返回空串，
`Join-Path '' 'output'` 抛 `ParameterBindingValidationException`（launcher-error.log 里真有过）。
改成逐级向上、每级先判 `$cur` 再 Join。

### 104-5 版本漂移要让测试看见，而不是靠人记
3.0.0 / 3.1.0 / 3.2.0 同时存在于代码树、启动器树、staging、sandbox、旧解压目录和启动器横幅。
`_test_p104.py` 现在逐一断言五处 VERSION.txt + 后端 DEFAULT_APP_VERSION + 启动器 dry-run 横幅；
改完 `gen_launcher.ps1` 必须重跑，否则 exe 里还是老横幅和老内嵌脚本。

### 104-6 冷启动测试必须真的走 start.bat
`_test_release_boot.py` 原来直接 `.venv\python -m uvicorn`，绕过了 `pyvenv.cfg` 路径修复，
在测试机上绿、在用户机上挂。这次用 `sandbox-fresh` 真跑 `start.bat nopanel nobrowser`
（临时把测试副本的 `DO_AI` 设为 0 并把 lxml 补进 venv），实测 health / version / agent-threads 全通。
**老解压目录缺 lxml 是测试夹具问题**：正式 `build_dist.ps1` 会预置 lxml（104-7）。

### 104-7 日志被上一个进程占住会静默不写
`Out-File` 覆写正在使用的 coldboot.log 直接失败（IOException），背景任务显示 failed 但看不到输出。
重跑时换一个新文件名，别反复覆盖同一个日志。
