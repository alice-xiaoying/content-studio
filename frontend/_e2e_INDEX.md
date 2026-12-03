# 探针索引（_e2e_*.mjs）

> 全部探针打**后端的 8000 端口**（同一进程既提供 dist 又提供 /api）：改源码 → `npm run build` → `python _sync_dist.py` → 再跑探针。
> 统一入口约定：
> - `PROBE_BASE=http://localhost:8000`（部分老探针硬编码，见"注意"列）
> - **8010 是历史临时透传端口，早已不存在**；看到探针里写 8010 就等于必挂（见 `docs/pitfalls.md` 47-2）。
>   2026-11-28 F7：**121 套探针已全部改回 8000**（66 套默认 `PROBE_BASE` + 42 套注释里的跑法说明），现在 `grep 8010` 应为 0 命中。
> - 自建文章当靶子，**跑完 `?hard=true` 真删**（否则回收站越堆越多）
> - 定位只用"稳定类名 + 精确文本"，禁 emoji / 文案前缀 / `getAttribute('style')`
> - 图层行必须 `page.mouse.click(x+60, y)`（`element.click()` 不走 5px 手势）
> - **P2-3（2026-11-02）起「拖拽嵌套」默认关闭**：靠"右半拖拽=嵌套"的探针必须先置
>   `localStorage.cs_layout_mode='1'`（用 `page.evaluateOnNewDocument`，已给
>   `_e2e_layers_drag_matrix` / `_e2e_hunt_matrix` / `_e2e_layers_indent` / `_e2e_hunt_nested` / `_e2e_hunt_batch5` 补上）。
>   新写此类探针漏了这行会看到"拖了没进容器"——那是**模式没开**，不是回归。
> - **`_e2e_nodesize.mjs` / `_e2e_flowmode.mjs` 只能在 vite dev（5173）下跑**：前者遍历 `el.__vueParentComponent`（dev-only），后者断言的「📚 模板学习」模式已于第 46 批下线。prod dist 下失败属**姿势不对**，不是回归（见 `docs/pitfalls.md` 50-8）。
> - **2026-11-28 起设置页有 4 个页签**（AI 模型 / 生图后端 / 拖拽手感 / 更新与备份）。改 tab 结构前先
>   `grep "页签\|tabs.length" _e2e_*.mjs` —— `_e2e_nav` N7.1 与 `_e2e_model_panel` P1.1/P1.2 硬断言了数量与文案。

## 一、核心回归（改编辑器/积木/框/撤销 → 必跑）

| 探针 | 覆盖 | 最近结果 |
|---|---|---|
| `_e2e_transform.mjs` | 变换面板：旋转/镜像/不透明度/任意角度/**选中框=双层（Figma 式，2026-11-02 回正：实线框跟着内容转、带 8 手柄；虚线占位框永远方正、包外壳；T8/T10 已按新口径重写）**/旋转容器拖 e 手柄=真实加宽（box.w 增大、scale 不失真，T9） | 32/0 |
| `_e2e_scale_anchor.mjs` | **缩放对边锚定**（旋转的**叶子文字块**拖 se 角 / n 边）：`tf.ox/oy` 落库、`transform-origin` 钉对侧（se→`0% 0%`、n→`50% 100%`）、块**非对称**长大（中心朝拖动方向移动，不是两侧外扩） | 12/0 |
| `_e2e_rotcol_anchor.mjs` | **两栏右栏文字旋转后放大**（用户 2026-11-02 原话场景）：拖 w 往左 → **右边界钉死**（\|Δright\|≤12）、左边界往左长。旧行为是右缘反而右移 50px（flex 子项钉宽从左起排导致），现改走 SCALE 对侧锚定 | 4/0 |
| `_e2e_props_entry.mjs` | **属性面板入口**（用户连报两次的真因）：右栏默认在「组件」，① 点画布选中积木 → **自动切到「属性」**且五组齐、字号/字体/颜色/对齐可用 ② 双击进内部编辑 → 仍在属性、字号可用 ③ 图片积木 → 内容组出现图片段 | 11/0 |
| `_e2e_freepos.mjs` | S2 free 自由定位：整数坐标、父容器参照、z-index、拖拽 | 33/0 |
| `_e2e_tightframe.mjs` | 紧贴墨迹框（含**旋转后仍用缓存** N4.2 —— 改 inkCache 必跑） | 11/0 |
| `_e2e_hunt_nestedfit.mjs` | nestedFit 嵌套传导（改 `isNonFlow`/`clampNested` 必跑） | 23/0 |
| `_e2e_rot_zero46.mjs` | **第 46 批**：走真实 `.tf-qbtn` 90°→0° 面板路径，验 `tf.frozenSize` 冻结/精确撤销、`--sg-dy` 与壳高撤干净、**归零后中心不偏移**、第二次旋转同样干净（`_e2e_rot_settle` 直写 store 覆盖不到冻结逻辑） | 14/0 |
| `_e2e_batch46.mjs` | **第 46 批总验收 28 项**：45°/0° 手柄 cursor 映射、尺寸面板「切自动/手填/点空白不回跳」、归零残留、文章查询+批量（查询结果全选）、文字底色 alpha 滑块、AI 工作流删手动模式+记忆恢复、图库 `/uploads/` 真图、无页面异常。⚠️ 必须保留开头的 `evaluateOnNewDocument` fetch stub（否则会镜像覆盖用户 `awf-flow`） | 28/0 |
| `_e2e_auto_after_rot.mjs` | **第 48 批：宽度「自动」必须真的撑满**（顶层块）：真实 TransformPanel 输入 30°→0°，再切宽度自动；断言 box.w 空、宽度≈604；再走「手填 300 → 转 30 → 归零 → 切自动」全路径 | 18/0 |
| `_e2e_auto_after_rot2.mjs` | **第 48 批：两栏子块/容器的自动宽**：左栏手填 200 → 旋转归零 → 切自动（撑满剩余）；两栏都切自动应均分（286/286）；容器切自动回到 604；**设自动后转一圈归零，自动要留住**（box.autoW） | 25/0 |
| `_smoke_proxy.mjs` | **"后端全挂"冒烟**：读-only 打开编辑器，断言 `/api/health`、`/api/user_settings` 通、`.ProseMirror` 渲染、**无失败请求 / 无 console error**。用来快速区分「后端真挂」和「vite 代理指错端口」；也可 `PROBE_BASE=http://127.0.0.1:5173` 直测开发服务器 | 5/0 |
| `_visual_batch46.mjs` | **真实随机拖拽 + 截图**（用户要求"随意拉扯"）：6 次随机手柄拖拽、单帧耗时、点边框不回弹、45° 光标；截图落 `E:\ContentStudio清理留档\截图\` | 5/0 |
| `_e2e_auto_after_scale49.mjs` | **第 49 批：旋转→拖角手柄放大/缩小→转回 0°→切「自动」必须回原样**。残留 `tf.scale` 会让块永远贴内容走、而面板还显示「自动」（点了等于没点）：① 有残留缩放时宽度必须显示「自定义」+ 黄条提示；② 切自动连 `tf.scale` 一起撤。覆盖顶层块 / 两栏子块 / 放大 / 缩小，全部走真实鼠标拖 `[data-h=se]`。⚠️ 嵌套积木写完 box 会重建 DOM，旋转后必须 `reanchorSelection()` 否则手柄坐标落在 (0,0) | 39/0 |
| `_e2e_autowidth.mjs` | **第 47 批：宽度「自动」撑满，不贴文字**。插入 `display:flex` 容器 + 两个 `box:'{}'`（自动宽）子块 → 断言子块 `flex-grow:1`、各约半容器（288/604）、两栏合计≈容器宽；再断言顶层自动块占满白板 604。⚠️ 子块必须带 `box:'{}'`（`box=null` 时 `boxToCss` 直接返回 ''，不覆盖），子块选择器用 `section`（渲染出的嵌套 section 没有 `sg-block` class） | 8/0 |
| `_e2e_hunt_dragfit.mjs` | 拖手柄后的收敛 | 14/0 |
| `_e2e_scale_stress.mjs` | **连续缩放/锚点压力**：图片叶块连拖 se 5 次（左上角必须钉死）、旋转 30° 后连拖、文字卡片连拖 e（左缘钉死）、两栏里的图片放大不越栏 | 14/0 |
| `_e2e_img_anchor.mjs` | **图片焦点 / 内容物 / 老卡片**：`object-position` 改尺寸后保留；卡片缩小后里面的图跟着缩、文字不裁；老式卡片（图+标题+正文）嵌进两栏不越栏、内容都在 | 11/0 |
| `_e2e_handles.mjs` | **选中即有手柄**（用户「挤成一条缝再也拉不回来」的根因）：关掉顶栏「📐 尺寸」后点选积木 → 8 个手柄仍在 DOM 且 `display!=none` → 真拖 e 手柄能把宽度改小 | 4/0 |
| `_e2e_paper_clamp.mjs` | **B17 超纸自动缩回 + 提示**（用户 2026-11-04 拍板）：手填 900 → 收到纸宽并弹提示 / 拖 e 手柄往纸外拖停在纸边 / 四层嵌套每层都不越纸 / 收口不往撤销栈插帧（先 300 再 900，一步撤销回到 300） | 8/0 |
| `_e2e_nested_overflow.mjs` | **手填尺寸的卡片嵌进容器**（用户报「超出布局外面、没按最大长度走、拉不回来」）：N1 不溢出左栏 / N2 布局不出纸 / N2b 宽被收口 / N3 还能拖窄 / N4 自适应父仍按规则 1 长大 / N5 手填宽容器仍长大 / N6 拖窄栏后子块跟着收口 | 11/0 |
| `_e2e_insert_at_selection.mjs` | **组件库插入落点**：没选中→最外层末尾；选中**布局槽位**→放进栏内；选中叶子→插到它后面（同层）；顶层数量不跑偏。走的是组件库同一条 `insertDataNearSelection`（`sgdebug` 下 `window.__sgInsertData`） | 8/0 |
| `_e2e_text_align.mjs` | **文字对齐**：普通段落 居/两端/右/再点取消、选区不跑、只作用于选中段；积木内两段一起对齐且写进 html 数据；对齐+字号互不吃 | 17/0 |
| `_e2e_click_edit.mjs` | **点击语义**：单击只选中不进入编辑态、未编辑时正文指针不是 text、双击进编辑态（⚠️ 必须用 `down({clickCount:1})/up/down({clickCount:2})/up`，`mouse.click({clickCount:2})` 不会合成 dblclick）、Escape / 点空白退出 | 7/0 |
| `_e2e_drag_fuzz.mjs` | **随机拉拽压力测试**（用户要求的「随意拉扯」）：两栏布局+图片+卡片，随机拖 8 个手柄 / 随机角度 / 拖本体 / 撤销，每次查 6 条不变量（无报错 / 内容不塌 / 尺寸不破下限 / **蓝框永远跟着选中块** / 不越白纸 / 撤到底不塌）。`node _e2e_drag_fuzz.mjs 40 <seed>` 换种子跑；它抓出「拖完框留原处」「传导撑出白纸」「拖拽缺纸宽上限」三个真 bug | 40×5 种子 0 失败 |
| `_e2e_nested_rules.mjs` | **nestedFit 规则逐条断言（第 39 批）**：R2 自适应外层不被迫写宽 / R4 自适应内层不写 w / R6 **四层链一次传导** / R8 溢出算上 ml+`mr` / R9 图片按渲染宽 / R11 收敛不振荡 / R14 只读不跑。⚠️ **入口必须喂"被改的那一层"**（`fitPass` 只往上走，喂外层恒 0） | 17/0 |
| `_e2e_nested_deep.mjs` | **第 63 批：5 层链收敛压力**（补记忆里"3 层以上收敛用例"）：一次调用从 L4 进 → 4 层外层都到纸宽 604（逐层不跳层）、最内层被 `clampToPaper` 收进纸、连续 3 次调用改动数**都为 0**（不振荡）、5 层 box 全合法（≥40/无 NaN）、最内层 `data-sg-path="0.0.0.0"` 精确解析 | 10/0 |
| `_e2e_rot_settle.mjs` | **B13 旋转沉降**：连转 10 档（10°→100°）内容与外壳垂直居中 ≤2px、回到 10° 不漂移、`--sg-dy` 不累积、**归零后 dy 与壳高都撤干净**。⚠️ 前置断言 `.sg-view` 必须存在（积木进就地编辑态时没有它，`|| el` 兜底会让整套断言空转） | 29/0 |
| `_e2e_nested3.mjs` | **≥3 层嵌套**链式传导：规则1/3 二选一、无振荡、无串层、一步撤销 | 22/0 |
| `_e2e_undo_probe.mjs` | 插 N 撤 N 精确匹配 + 撤空后安全停止 | 通过 |
| `_e2e_undo4.mjs` | Delete 删积木 → Ctrl+Z 恢复 | 通过（**硬编码 5173**，需 sed 副本指 8000） |
| `_e2e_c23_overlay_modal.mjs` | 两套框在弹窗打开/滚动/定时器下保持隐藏，关弹窗恢复 | 20/0（含两个曾经漏掉的弹窗） |
| ~~`_e2e_c4_rotated_hit.mjs`~~ | ~~旋转积木 AABB 空白角不误选（逆变换命中）~~ **已退役（第 31 批）**：外壳不再旋转 → 没有"旋转后的 AABB 空白角"这回事；点盒子里的任何地方都算选中，属正确行为。新口径见 `_e2e_shell_tf.mjs` | 归档 `_e2e_archive/_e2e_c4_rotated_hit.retired.mjs` |
| `_e2e_folders.mjs` | 文件夹 CRUD/移动/防成环 | 20/0 |
| `_e2e_fab_drag.mjs` | AI 浮球可拖动 | 18/0 |
| `_e2e_svg_board.mjs` | **第 32 批五连**：①「应用到文章」不许吃掉选中的两栏布局（要新建画板）②点击动画演完回初状态（`fill="remove"`）+ 时间轴仍 `freeze` ③画板壳无 `aspect-ratio`、不加 `width:100%` ④拖画板手柄写 `box.w`（不写 `tf.scale`）⑤刷新停在本篇（`?open=` + localStorage） | 23/0 |
| `_e2e_board_geom.mjs` | **画板几何审计**（不靠看图，靠量）：画板宽=画布宽 / svg 不溢出壳 / 对齐 / 不溢出白板；**加 padding+3px 边框后以上仍成立**（用户报"一调边框就偏出去看不见"的正解） | 10/0 |
| `_e2e_content_props.mjs` | **属性面板「内容」组**：文字（字号等比/字体/颜色/粗斜下划线/对齐/行高/字距/首行缩进）+ 图片（适应/焦点/圆角/对齐/说明）；改样式不重建结构 | 17/0 |
| `_e2e_custom_component.mjs` | **P5 自定义组件**：右键存为组件（存 `kind:'tree'` 结构而非 HTML 快照）→ 组件库角标「自制」→ 插入是真积木 → **两个副本互不影响**；老快照项标「导入」仍能插 | 13/0 |
| `_e2e_ppt_board.mjs` | PPT 板入口：插入 → 双击 → **工作台真的看得见**（有面积/不隐藏/`fixed`+`z-index`/按钮 `elementFromPoint` 点得到）→ 加图层 → 应用到文章写回 | 10/0 |
| `_e2e_studio_narrow.mjs` | SVG 工作台窄屏降级（§3.11-K）：属性栏四组可折叠、默认只开两组、折叠记忆、700×500 下画布可见、工具栏单行不收纳挤压 | 13/0 |

## 二、业务链路

| 探针 | 覆盖 | 最近结果 |
|---|---|---|
| `_e2e_workflow_e23.mjs` | **第 51 批 E2/E3：工作流面板「卡片信息分层」+「流程引导层」**——① 卡片五件套（▶ / 步骤序号 / SgIcon / 名称 / 状态角标）；② 序号与流程一致（①主题 ②分析·写作 ③配图 ④装配 ⑤预览 ⑥导出，套用是 5 步）；③ 标题不再有 emoji、不再是七彩渐变（`background-image:none`）；④ 每张卡都有「要做什么」一句话；⑤ `.wf-mini` 不是浏览器白底；⑥ 状态色条随 done/error/idle 三色不同；⑦ 底部六步进度条状态与节点同步、单步跑预览后第 5 步变已完成；⑧ 点第 6 步 `fitView` 把导出节点拉进视口；⑨ 顶栏收成「执行全部 / 历史快照 / 更多」，保存·加载·清空不再平铺；⑩ 首屏引导条出现→点知道了消失→刷新不再出现；⑪ 「更多 → 清空工作流 → 清空」真的重置画布；⑫ 套用流程 5 步进度条。⚠️ 拦 `/api/user_settings`、不调模型；⚠️ 下拉项必须点坐标（naive-ui 不认 `el.click()`） | 30/0 |
| `_e2e_normalize_a1.mjs` | **第 52 批 A1：装配顶层收编「不丢字」**——直接调 `?sgdebug=1` 挂出的 `window.__sgNormalize`（真实实现）：① 顶层 `<p>/<h2>` 收进 section（旧版直接吞）；② `<style>` 单独收集、不混正文；③ 含 section 的 div 剥壳、不含的 div 保留成内容块（样式不丢）；④ 文本+行内元素合成一段（不碎成几十个积木）；⑤ script 丢弃；⑥ **每组的剥标签汉字数收编前后相等**；⑦ 二次收编幂等；⑧ 真实形态（多段+图片+尾签）3 段全在、不触发回退。⚠️ 不调模型 | 49/0 |
| `_e2e_retention_a2.mjs` | **第 53 批 A2：装配「完整性守恒」真实链路**——种 12 段答辩稿（581 字）→ 真实点装配卡 ▶ → 真模型跑 `/api/ai/assemble-article`：① 接口返回 `retention`（before/after/rate/missing_count）；② 保留率 ≥ 90%；③ 卡片显示「保留 NN%」；④ 发生回填时显示「补回 N 段」且回填段在成品里不重复；⑤ 保留率告警不与「微信兼容」混行。⚠️ 拦 `/api/user_settings`；⚠️ 每次真调模型（约 20~90s） | 8~11/0，视模型是否漏段 |
| `_e2e_workflow_real.mjs` | **第 53 批 D1：真实工作流 E2E 基线**——真实 UI 填主题 → 点「执行全部」→ 图片节点「等你填图」时真实点「继续」→ 等导出：① 七个节点全 done 无 error；② V1 正文保留率 ≥95%；③ V2 装配保留率 ≥95%；④ V3 顶层收编零丢失（调 `window.__sgNormalize`）；⑤ 无静默截断；⑥ 底部状态行不再挂「等待你操作」。结果存档 `docs/e2e/D1-run-N.json`，导出文章保留在库。⚠️ 真跑模型 90~130s；⚠️ `RUN=n` 控制存档编号 | 13~14/0 |
| `_e2e_profile_b1.mjs` | **第 54 批 B1：画像维度可见/挂错告警/一键合并/文风真生效**——① 下拉选项写明维度（配色·版式·结构 / 文风）；② 挂纯版式画像时出现「不含文风，写作不会受它影响」；③ 点「合并文风」→ 真实 `POST /api/style/profiles/merge`，画像数 +1、结果自动选中、告警消失（测试件跑完自删）；④ 选含文风画像真实写 2 篇：`voice_applied=true`、标题 6~40 字、段落中位落在画像中位 ±区间。⚠️ 真调模型 2 次（约 40~60s/次）；⚠️ 会临时新建一份画像再删掉 | 14/0 |
| `_e2e_anim_c3.mjs` | **第 55 批 C3/C1：装饰动画 + 微信清洗真实链路**——真实勾装配卡「动画」→ 点「执行全部」→ 图片节点点「继续」→ 导出：① 请求体真的带 `animate=true` 与写作节点标题；② 后端插入 banner/divider/signature 三块；③ 输出 `<animate>`+`<animateTransform>` ≥3、无 id/class/style/script/indefinite；④ section 开闭平衡、三块顺序正确；⑤ 预览 iframe 里动画节点数与接口一致；⑥ 走 `/api/wechat/check` 后 `anim_alive` 不减少；⑦ 正文保留率 ≥95%；⑧ 卡片显示「开头横幅/可播 N 个」；⑨ 装配卡宽度 ≤420px（不被长标签撑爆）。截图 `docs/shots/c3-*.png`，存档 `docs/e2e/c3-run-*.json`。⚠️ 真跑模型 95~130s；⚠️ 每次导出一篇真实文章进库 | 31/0 |
| `_e2e_scene_smil_c2.mjs` | **第 56 批 C2：场景画板动画 → SMIL（真实编辑器链）**——真编辑器插入画板 → 写两个图层动画（effect 预设 + 单属性帧）→ ① 屏幕仍是 HTML（无 svg/SMIL、CSS 无 NaN%）；② `getHTML()` 出 svg+animate+animateTransform；③ click 层 `begin="click"`+`fill="remove"`、时间层 `fill="freeze"`+延迟；④ 过 `/api/wechat/check` 后 `anim_alive` 一个不少；⑤ 存库内容同样是 SVG+SMIL；⑥ 无 `position:absolute`/`@keyframes`。⚠️ 会新建一篇测试文章跑完硬删 | 23/0 |
| `_e2e_f2_integrity.mjs` | **第 57 批 F2：tiptap 完整性（真实编辑器）**——① 图层 meta 在嵌套树重建后不丢；② 旋转+固定高 → 导出 → 回灌，attrs.style 不沉淀 transform/height/max-content；③ 转回 0° 导出无残留；④ 查找替换按积木树检索（2 处命中、第一个「下一个」落在 1/2、只替换目标段、别段一字未动）；⑤ 阴影缺 opacity 不出 rgba(...,NaN)。⚠️ 会新建文章但不落库 | 18/0 |
| `_e2e_time_tz.mjs` | **第 57 批 F6：时间口径**——① 列表 API 的 `updated_at` 带时区（`Z` 结尾）；② 文章列表显示的日期是本地日期（不是 UTC 日期）；③ 回收站「删除于」是本地时间；④ 凌晨 0~8 点编辑不再显示成"昨天" | 5/0 |
| `_e2e_workflow_e1.mjs` | **第 50 批 E1：工作流面板 7 条功能缺陷**——① 节点标题条 ▶ 单步执行（只跑本节点、下游保持 idle）；② 双击标题栏弹**结构化**配置窗（字数=数字框 1800、主题/内容两个字段、预览节点只有提示、绝不出现 `[object Object]`）；③ 端口（apply-* 三个节点有入端口、两个导出节点无出端口、纯输入节点无 ▶）；④ 构造缓存里的 `status='running'` 刷新后清零（不残留 ⏳）；⑤ 未知 kind 显示「未知节点类型」；⑥ `mode=mine` 且正文为空时「执行全部」必须报「失败 1 个节点」而不是「完成」、下游不硬跑。⚠️ 全程 `setRequestInterception` 拦 `/api/user_settings`（不读不写用户真实工作流），不调模型 | 34/0 |
| `_e2e_workbench_panel.mjs` | 工作台：工作流/流程画廊、分步表单、入口图、执行按钮 | 37/0 ⚠️ **先起 ComfyUI 8188**，离线必挂 15 项（环境非回归） |
| `_e2e_c1_send2gen.mjs` | 图库「去生图」→ 预选 img2img + 预填原图（桩：`/api/workflows` available 强制 true） | 14/0 |
| `_e2e_usersettings.mjs` | 设置页（AI Key / 模型 / 更新 tab / 备份） | 14/0 |
| `_e2e_nav.mjs` | **导航精简（11→8）与页面合并**：导航恰好 8 项且文案/顺序正确、`/ai`→`/ai-workflow?tab=workbench`、`/ai?tab=tools`、`/style`→`/templates?tab=style`、模板与风格 4 页签、`/image-editor` 直链可达且高亮落在"图片库"、全程无 JS 异常 | 19/0 |
| `_e2e_overlay_undo.mjs` | **蓝框不穿透工具栏 + 撤销不跳顶**：点选后 0~240ms 采样 position 恒为 absolute（旧实现会先 fixed 再被定时器改回）、offsetParent 是滚动宿主、工具栏区域蓝像素 0（连拍 3 张，容差 ±22 避开 LCD 文字边缘色）、Ctrl+Z/重做/连撤 3 次滚动位移 ≤10px 且撤销真实生效（积木 -1） | 12/0 |
| ~~`_e2e_canvas_insert.mjs`~~ | **P1-6 画布插入点「+」已按用户 2026-10-30 要求下线**（浮动易误点、蓝框穿过浮层）→ 挪到 `_e2e_archive/_e2e_canvas_insert.retired.mjs`。组件 `CanvasInsertPoint.vue` 保留未删，恢复只需在 `Editor.vue` 取消 import + `<CanvasInsertPoint />` 注释 | 已退役 |
| `_e2e_save_feedback.mjs` | **问题⑤ 保存反馈**：手动点「保存」按钮 → 出现「文章已保存」成功 toast + 状态栏时间戳更新；自动保存/内部调用不弹 toast | 4/0 |
| `_e2e_drag_autoscroll.mjs` | **问题⑦ 拖拽自动滚**：12 积木溢出 → 拖到滚动宿主下边缘 12px 内自动下滚（scrollTop 0→1100）、拖到上边缘自动上滚；拖拽激活且全程无 JS 异常 | 4/0 |
| `_e2e_container_rotate.mjs` | **问题⑧ 容器旋转 + 选中外层**：插入顶层容器（带子积木）→ 属性面板出现「变换」组（旧 `hasSelection` 只认嵌套路径，顶层容器拿不到面板）→ 面板旋转 90° 写入 `box.tf.rotate` 且 DOM 带 rotate(90deg)；点嵌套子积木 → 出现「选中外层」按钮 → 点它升到容器（顶层）且面板/旋转保留；嵌套路径面板可见回归；无 JS 异常 | 11/0 |
| `_e2e_rotate_tight.mjs` | **旋转双层框（Figma 式，2026-11-02 回正）**：大格子（≈524）里小图（160）转 30° → 实线操作框=内容视觉盒宽（≈164，**不随角度变成外接**、带 rotate 跟内容转）；虚线占位框显示（正的 AABB）；顶层块同样出双框；无 JS 异常 | 7/0 |
| `_e2e_bounds.mjs` | **边界 / 双框分工 / 去阴影 / 固定高容器（第 31 批之四、之五 + 2026-11-02 回正）**：① 悬停时任何一层 `section` 都无 `box-shadow`（原来 `section:hover` 会命中所有祖先 → 嵌套亮好几层）；② 叶块转 20° → **实线=操作框（带 rotate、贴内容视觉盒）、虚线=占位框（正的、包住操作框，允许 ≤8px 固有出格）**；③ 拖右边界 +220px → 宽度夹到纸宽、外边距不为负、块不越白纸左右界；④ **固定高度(`box.h`)的两栏里转一栏：容器不得被 `.sg-fit-hide` 整块隐藏、两条栏都还在、容器高度被内容撑开、旋转后内容留在盒内**（fit-content 叶块中心本≠盒中心，by-design，P4 只锁"没被旋转甩出盒子"）；⑤ **转 90°（含钉宽 140）时文字必须留在盒子内、不越上/下边界、不跑到白纸上方**（`--sg-dy` 垂直补偿，否则上半截被顶到画布外就"消失"）；⑥ **自身固定高 + 自身旋转**（缩小过再转）→ 不得 `.sg-fit-hide`、文字仍在、高度交给内容、`--sg-dy>0`；无 JS 异常 | 21/0 |
| `_e2e_overlay_layer.mjs` | **选中框层级阶梯（第 31 批之二）**：进容器后顶部面包屑与蓝框重叠 → 断言 `z(面包屑)=600 > z(蓝框)=500 > z(内框)=490`；面包屑区域截图蓝像素 ≤60（修前 212）；白纸内容区蓝框仍在（>30）；无 JS 异常 | 9/0 |
| `_e2e_shell_tf.mjs` | **第 31 批 外壳不转、内容转（用户拍板）+ 2026-11-02 框分工回正**：转容器 → 外壳 computed transform=none、内容层吃 rotate、外壳高度自适应变大、两栏仍并排；**操作框（实线）跟着内容转、手柄 8 个挂它上；占位框（虚线）是正的、0 手柄**；转图片块 → 外壳不转、内容层转、内容层收到内容宽（fit-content）；拖外框右边 → 内容变大、中心 Δ≤3px、不越白板左右、`box.tf.scale` 落库；转 35° 后不越白板上边界（差值 ≤2px）；无 JS 异常 | 19/0 |
| `_e2e_container_img.mjs` | **第 31 批之九 隐患回归：带图容器旋转后拖手柄 = RESIZE（不 scale/不拉扁）**：拖拽 `onMove` 用 `querySelector('img…')` 判"是否 scale"，容器里嵌了图会误判成媒体走 scale（把字拉变形=拉扁，破坏问题②修复）→ 修法先用「有没有子积木」排掉容器。靶子=两栏容器+右栏嵌图，钉宽 300 + 转 20°（避 90° 死区）→ 拖 e 手柄向右 → 断言 `offW` 变大且 `scale.x≈1` | 6/0 |
| `_e2e_drill_in.mjs` | **P2-3b 进入容器 drill-in（嵌套眼花根治）**：选中容器浮条出「进入」→ 进入后 `.ProseMirror.drill-active`、祖先链+目标+子孙保留、无关兄弟 `data-drill-dim` 变暗且不可点；面包屑 ≥2 级（正文 › 容器）、点「正文」退出且无残留；进/退 ×10 属性残留 0；Esc 退出；无 JS 异常 | 12/0 |
| `_e2e_parentframe.mjs` | **P2-1 双色框：所在容器（青虚线）**：选中嵌套积木 → 青框出现、位置/尺寸=父容器（±3px）、teal+dashed、z<500 且框体 `pointer-events:none`（只有四边 6px 窄条可点）；点左边条 → 操作对象切到该容器；选中顶层积木 → 隐藏；`cs_parent_frame` 开关关/开可逆；无 JS 异常 | 10/0 |
| `_e2e_layoutmode.mjs` | **P2-3 布局模式开关（防误嵌套）**：默认关（`store.layoutMode=false` / 画布无 `.sg-layout-mode` / 容器无描边）；打开 → class + 容器 dashed 描边（叶块不描，`:has()` 只命中真容器）+ `cs_layout_mode=1`；**开**时右半拖拽 `asChild=true` 且真进容器；**关**时右半拖拽 `asChild=false` 且按源深度收敛回顶层（不会"悬停嵌套行就顺势落进容器"）；刷新后偏好保持；无 JS 异常 | 12/0 |
| `_e2e_panel_fold.mjs` | **P3-2 属性分组记忆 + P2-2 选中外层快捷键**：尺寸/外观/变换/动画四组都有折叠箭头、默认"前三展开+动画收起"；点头部折叠（内容 v-show 隐藏 + 箭头转向 + `cs_rp_fold` 落库）；刷新后仍记得、再点能展开；`Ctrl+Shift+↑`=选中外层（父容器），且 `Ctrl+↑` 仍是"选中上一个图层"（加了 `!shiftKey` 才没被抢） | 10/0 |
| `_e2e_layer_fold_memory.mjs` | **P2-4 图层折叠记忆**：默认全展开（4 行）；折叠容器 → 子行消失且写进 `cs_layer_folded`；刷新后仍折叠；点「展开」再刷新仍全展开（双向记忆） | 6/0 |
| `_e2e_anim_panes.mjs` | **P3-1 动画工作台弹性化**：三栏+拼装区都在；点 `‹` 收起图层栏 → 变 28px 竖条并写 `cs_scratch_panes`；重开工作台仍折叠、点竖条能展开；窗口 1050 → 低频按钮进「⋯」（锚点消失）；窗口 860 → 自动折叠图层+积木库；回宽屏按记忆恢复 | 10/0 |
| `_e2e_noslide.mjs` | **问题 F 两栏图随改宽滑动**：两栏里图片叶块点「90°」→ 首次旋转**冻结自身尺寸**（box.w 写入）→ 改父容器宽度后图片中心漂移 ≤2px（修前实测 5~9px 漂移） | 6/0（第 39 批顺带验出：面板改角度不触发 `fitTfHeights`，已修） |
| `_e2e_layer_focus.mjs` | **P2-4 图层聚焦/展开/折叠**：头部有「聚焦/展开/折叠」按钮；默认全展开（折叠行=0）；点「聚焦」→ 非当前路径容器折叠、当前行仍可见；「展开」→ 折叠行归零；「折叠」→ 容器折叠；无 JS 异常 | 8/0 |
| `_e2e_p1_toolbar.mjs` | **P1-a**：格式工具栏**最多两行、绝不裁切**（2026-10-31 用户：单行 32px 没滚动条，被挤出去的按钮点不到 → 改两行 + `min-height:64` 恒定高度防画布跳动；T1.1~T1.5：高 32~80 / 行数≤2 / wrap / 0 个按钮出框 / 没被 overflow 切）、「⋯」下拉、＋上/＋下 插空行、方向键直移（无修饰）、首次一次性提示 | 15/0 |
| `_e2e_studio_shell.mjs` | **工作台外壳（StudioShell）与属性面板动画组**：点「SVG动画」不往文章插画板、默认浮窗不是全屏、工作台左侧编辑器仍可点、无画板提示条、停靠/浮窗/全屏三形态几何、Esc 分级（全屏→浮窗、浮窗→关闭）、形态记忆、插入画板后积木 +1、动画组默认收起、**画板上不给效果按钮**（防覆盖画板数据）、普通积木能看到 47 个效果 | 32/0 |
| `_e2e_model_panel.mjs` | **AI 模型面板布局与可用性**：页签只有 **4 个**（2026-11-28 加了「拖拽手感」）且不溢出、两栏填充率、表单/列表**可见滚动条轨道**、兼容性块内容、云端+本地四家语言模型在列、Key 可留空、功能绑定 6 行、1280 窄窗不塌 | 33/0 |
| `_e2e_feel_crumbs.mjs` | **第 63 批：两处"被埋能力"接线**——① 设置页 `?tab=feel` 深链落在「拖拽手感」，6 项参数（1 单选 + 5 数字框）在，改「方向键步长」=7 后**重开页面仍是 7**（落盘），偏离默认时出「已偏离默认值」标签，点「恢复默认手感」+ 确认 → 回 1 且标签切「当前即默认」② 图层面包屑：未选中/选中顶层都**不显示**，选中嵌套积木后出现、首节是「正文」、当前层高亮在末节，点中间节选中升到 `[0]`，点「正文」取消选中且面包屑消失。⚠️ 造嵌套文章子积木**必须是 `<section>`**（`<div>` 不算子积木）；断言 `activeSectionPath` 必须在 `page.evaluate` **内部**判（跨 CDP 会变 `{"0":0}`） | 20/0 |
| `_e2e_ai_panel_v2.mjs` | **AI 面板体验债（第 39 批 D6/D7/D9/D10/D11/D13/D14）**：`/state` 带 `resolved/source_text/candidate_count/usage` → 绑模型后 `resolved` 指向它 → 假 Key 生成**诚实失败**且文案带 `AI 调用失败 · <类>` → 失败落库 → 面板行内「生效 · 功能」绿标 + 用量行 → 改温度**失焦即存**（逐字段 PATCH）→ 取消绑定后 AI 写作页出说明卡、点「去设置」深链到 `?tab=models` → 工作台状态带 ≥3 项。收尾删模型/清绑定/删 `ai_usage.jsonl` | 21/0 |
| `_e2e_ai_notice.mjs` | **配置缺失必须"诚实失败"**（第 38 批）：① 五个文本接口不 5xx（`/generate-article` 曾因残留 `tpl_block` 必 500）② 不把 `"[未配置…]"` 当正文返回 ③ 文案无半截方括号、指向真实页签「AI 模型」 ④ 面板**回传掩码 Key 做 PATCH 不 500**（曾 `NameError: mask_matches`）且真 Key 未被覆盖 ⑤ 界面点「执行全部」后节点 `.wf-err` 真出现红字、页面无假正文 | 20/0 |
| `_e2e_update_panel.mjs` | 设置页「📦 更新」的诚实性：演示清单不许报「有新版本」/不许出下载按钮 | 14/0 |
| `_e2e_gallery3.mjs` / `_e2e_gallery*.mjs` | 图库列表/详情/批量 | 历史 |
| `_e2e_update_ui.mjs` | 更新检查 UI | 历史 |
| `_e2e_comfy_ui.mjs` / `_e2e_modelpaths.mjs` | ComfyUI 枚举与模型路径 | 历史 |
| `_e2e_flowmode.mjs` / `_e2e_stopflow.mjs` / `_e2e_stopwait.mjs` | 流程模式与停止 | 历史 |

## 三、编辑器细节（按需）

`_e2e_resize` / `_e2e_size` / `_e2e_sizefloat_bound` / `_e2e_nodesize`（尺寸面板与手柄）、
`_e2e_layer` / `_e2e_layers_*`（图层面板/缩进/拖拽矩阵）、`_e2e_ctxbar` / `_e2e_ctxmenu`（上下文工具条/菜单）、
`_e2e_edit_ops`、`_e2e_props_ctx`、`_e2e_pan`、`_e2e_jump2`、`_e2e_bgreset4`、`_e2e_aesthetic2`、
`_e2e_iframesize` / `_e2e_iframefollow`（内容匠 iframe）、`_e2e_newwindow`、`_e2e_shot_fix2`、
`_e2e_recreate`、`_e2e_studio`、`_e2e_learnedit`（模板学习库；`_e2e_learnlib` 已随「学习库」tab 下线删除）、
`_e2e_chatpanel_bound`、`_e2e_smoke_fetch`、`_e2e_fixes`。

## 四、已归档（`_e2e_archive/`）

15 个 `_e2e_diag_*.mjs`：一次性诊断（焦点/选中/粘贴/滚动/编辑框/overlay 等），
问题已修完，保留供考古。**日常回归不要跑它们**（依赖当时的临时状态）。

## 五、后端探针（Python，`backend/_*.py`，`_*.py` 属 .gitignore 惯例位不入库）

| 文件 | 覆盖 |
|---|---|
| `backend/_check_b_batch.py` | B 批撤销体系 8 项静态断言 |
| `backend/_check_c_batch.py` | C 批（C1~C10）静态断言 35 条 |
| `backend/_test_a_batch.py` | A 批 SSRF（safe_url 单测 + 防假修断言） |
| `backend/_test_wechat_c.py` | 第 55 批 C1/C3：微信清洗（style/keyframes/透明帧摆正/id/class/xlink/SMIL 计数/1MB/零误伤）+ 动画模板（白名单/顺序/section 守恒/转义），50 条 |
| `backend/_test_img_localize.py` | 第 58 批 F6：AI/模板 HTML 图片本地化——属性顺序 / 单引号 / `data-src` 懒加载三种形态、`\bsrc` 不吃 `data-src`、扩展名跟 URL/Content-Type、内网地址被 SSRF 拦后原样保留，13 条 |
| `backend/_test_workflow_inject.py` | 第 58 批 F6：工作流参数注入——字段/节点不存在、int/float/seed 非数字（必须是 WfError 不是 500）、必填为空、尺寸格式、enum 越界、可选项留空保留出厂值，13 条 |
| `backend/_test_model_paths.py` | 第 58 批 F6：模型路径管理——yaml 托管块首建/重写不堆叠/块外注释保留、**校验失败不落盘**、mode 校验、散装目录硬链接镜像、结构化目录不建镜像、删除清镜像，19 条（全沙箱目录） |
| `backend/_test_layout_style.py` | 第 58 批 F6：风格层——隐藏节点不进单元表（无 spacer 污染）、flow_container 取孩子最多层、`divider_every` 真生效、字号四级阶梯（<12px 装饰字不动），9 条 |
| `frontend/_test_scene_smil.mjs` | 第 56 批 C2：场景板 keyframes/effect → SMIL 纯函数单测（四种数据形态/3D 降级/时间网格/触发语义/svg 结构/转义），67 条 |
| `frontend/_test_text_shape.mjs` | 第 58 批 F3：文字转形状（真实 simhei.ttf）——pathD 原点必须是 viewBox 左上角（居中量不能烘进 d）、居中/左/右三种对齐、框比字小时的负偏移、斜体下划线、心形按 heartPath 采样（点数/最左/最上点），18 条 |
| `frontend/_test_anim_compile.mjs` | 第 58 批 F3：积木动画编译器离线单测——shake/wave 的实际时长（duration×times）必须被后续动作等待、bounce 的「次」真的弹 N 次（SMIL 与 CSS 两条链）、forever 内时钟口径一致、keyTimes 归一化到 1、越界关键帧压到 ≤100%、两块 svgboard 的类名不撞车，18 条 |
| `_e2e_anim_export.mjs` | **第 58 批 F3：动画导出链**——hover / click / auto 三种触发的积木，`getHTML()` 里都有内联 `animation-name`（click/hover 降级自动播放，否则发出去是死的）且 `<style>` 保留 `@keyframes`。⚠️ 会往编辑器里插 3 个积木但不落库 | 10/0 |
| `_e2e_f3_boards.mjs` | **第 58 批 F3：两个工作台真机入口**——双击 pptboard/scratchboard 打开工作台；改字号+清空宽度不抛 `apply is not a function`、尺寸不塌成 NaN；「🧩 SVG」上传真实 .svg（图层 +1、脚本被消毒）；「转为形状」把文字图层换成 `<path>`。⚠️ 图层行必须用真实鼠标点（合成 click 不触发选中） | 17/0 |
| `_e2e_f4_workflow.mjs` | **第 59 批 F4：工作流与 AI 面板**——① 自动保存里不含 VueFlow 渲染缓存键（dimensions/handleBounds/computedPosition…）② 改完立刻切「发布流」，最后一笔编辑落在**原模式**的 key ③ apply 流不被 publish 流污染、切回来内容还在 ④ 「清空工作流」走真实鼠标点 `.n-dropdown-option` + 确认框，挂起的防抖不会把数据反盖回来 ⑤ 插入 PPT 板后动画面板出 `.ap-board-tip`（画板口令），不再当普通积木 ⑥ 生图状态栏显示后端下发的 ComfyUI 地址，离线时有 `.wb-offline` 提示且运行按钮禁用 ⑦ 无页面级 JS 错误。⚠️ 会改用户 `awf-flow` 与新建文章 | 15/0 |
| `_e2e_f5_views.mjs` | **第 60 批 F5：其它视图与工具**——① 图库选 1 张只发 1 次上传、只多 1 张；**连选第 2 张不把第 1 张重传**（累计恰 2 次）② `/api/scraper/download` 收**裸数组** 200、收 `{urls:[]}` 422（反向断言，防止改回旧写法）③ 采集失败如实转述"内网/回环/保留"原因 ④ 模板库 65 个 `.tl-swatch` 全部算出真实颜色且 `title` 是合法 hex ⑤ 模板栏/组件栏「清空」后已选数归零、无残留勾选 ⑥ 风格库空 ID 生成时就地报错（提示在可视区内）⑦ ComfyUI 更新失败弹提示但**已落定的标签一个不变** ⑧ 导出 HTML 的 body CSS 含合法 `background`、不含 `style="` ⑨ 无页面级 JS 错误 ⑩ **日志清空入口**：有日志时可点、先弹确认、确认后**全部** key 清空（含各文章分组）、无日志时按钮禁用。⚠️ 会新增测试文章与图库图片 | 35/0 |
