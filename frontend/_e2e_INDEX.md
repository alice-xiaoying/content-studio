# 探针索引（_e2e_*.mjs）

> 全部探针打 **8010 的 dist**：改源码 → `npm run build` → `python _sync_dist.py` → 再跑探针。
> 统一入口约定：
> - `PROBE_BASE=http://localhost:8010`（部分老探针硬编码，见"注意"列）
> - 自建文章当靶子，**跑完 `?hard=true` 真删**（否则回收站越堆越多）
> - 定位只用"稳定类名 + 精确文本"，禁 emoji / 文案前缀 / `getAttribute('style')`
> - 图层行必须 `page.mouse.click(x+60, y)`（`element.click()` 不走 5px 手势）

## 一、核心回归（改编辑器/积木/框/撤销 → 必跑）

| 探针 | 覆盖 | 最近结果 |
|---|---|---|
| `_e2e_transform.mjs` | 变换面板：旋转/镜像/不透明度/任意角度/两套框/旋转后拖手柄投影 | 30/0 |
| `_e2e_freepos.mjs` | S2 free 自由定位：整数坐标、父容器参照、z-index、拖拽 | 33/0 |
| `_e2e_tightframe.mjs` | 紧贴墨迹框（含**旋转后仍用缓存** N4.2 —— 改 inkCache 必跑） | 11/0 |
| `_e2e_hunt_nestedfit.mjs` | nestedFit 嵌套传导（改 `isNonFlow`/`clampNested` 必跑） | 23/0 |
| `_e2e_hunt_dragfit.mjs` | 拖手柄后的收敛 | 14/0 |
| `_e2e_nested3.mjs` | **≥3 层嵌套**链式传导：规则1/3 二选一、无振荡、无串层、一步撤销 | 22/0 |
| `_e2e_undo_probe.mjs` | 插 N 撤 N 精确匹配 + 撤空后安全停止 | 通过 |
| `_e2e_undo4.mjs` | Delete 删积木 → Ctrl+Z 恢复 | 通过（**硬编码 5173**，需 sed 副本指 8010） |
| `_e2e_c23_overlay_modal.mjs` | 两套框在弹窗打开/滚动/定时器下保持隐藏，关弹窗恢复 | 20/0（含两个曾经漏掉的弹窗） |
| `_e2e_c4_rotated_hit.mjs` | 旋转积木 AABB 空白角不误选（逆变换命中） | 8/0 |
| `_e2e_folders.mjs` | 文件夹 CRUD/移动/防成环 | 20/0 |
| `_e2e_fab_drag.mjs` | AI 浮球可拖动 | 18/0 |

## 二、业务链路

| 探针 | 覆盖 | 最近结果 |
|---|---|---|
| `_e2e_workbench_panel.mjs` | 工作台：工作流/流程画廊、分步表单、入口图、执行按钮 | 37/0 ⚠️ **先起 ComfyUI 8188**，离线必挂 15 项（环境非回归） |
| `_e2e_c1_send2gen.mjs` | 图库「去生图」→ 预选 img2img + 预填原图（桩：`/api/workflows` available 强制 true） | 14/0 |
| `_e2e_usersettings.mjs` | 设置页（AI Key / 模型 / 更新 tab / 备份） | 14/0 |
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
`_e2e_recreate`、`_e2e_studio`、`_e2e_learnedit` / `_e2e_learnlib`（模板学习库）、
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
