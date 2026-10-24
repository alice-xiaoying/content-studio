# _deprecated —— 已废弃但保留的代码

这里的文件**不再被任何地方引用**（构建不会打包它们），保留只为以后万一要翻回来参考。
**不要在这里改功能**；如果哪天要复活，先把 import 路径改回来（见下）。

| 文件 | 原位置 | 为什么废弃 |
|---|---|---|
| `components/AnimStudio.vue` | `src/components/AnimStudio.vue` | 它实现的是**关键帧 + 时间轴**那套动画编辑，这套概念已被放弃（现在做的是“统一时间线 / 积木分块式”，即 `ScratchStudio`）。编辑器右侧「SVG动画」按钮已改道：`Editor.vue` 的 `openAnimStudio()` 两个分支都只打开 `ScratchStudio`，`animStudioVisible` 永远是 `false`，所以它根本打不开。 || `components/SvgBoard.vue` | `src/components/SvgBoard.vue` | 没有任何地方 `import`/`<SvgBoard>`。注意：**数据类型 `anim.type === 'svgboard'` 仍然有效**，靠 `animPresets.svgboardToHtml()` 渲染（导出/显示照旧）——废掉的只是这个编辑器组件。 |
| `stores/animStudio.js` | `src/stores/animStudio.js` | 只被 `AnimStudio.vue` 使用，跟着一起废弃。 |

## 复活时要注意

- 相对 import 路径要按新位置改：
  - `AnimStudio.vue` → `stores/animStudio.js` 从 `../stores/animStudio.js` 改成 `../../stores/animStudio.js`（或改回原目录）
  - `animStudio.js` → `./editor` 改 `../editor`；`../components/animPresets.js` 改 `../../components/animPresets.js`；`../components/tiptap/sectionTree.js` 改 `../../components/tiptap/sectionTree.js`
- 编辑器里的挂载点（`Editor.vue` 的 import、`<AnimStudio>` 标签、`animStudioVisible` ref、右侧按钮的 active 绑定）已经在 2026-09-11 移除，要复活得一并加回。

> 记录：2026-09-11 用户确认“时间轴/关键帧概念已放弃，做的是统一时间线”，先移到 `_deprecated/` 而不是删除（可随时翻回）。

## 追加（2026-09-13）

| 文件 | 原位置 | 为什么下线 |
|---|---|---|
| `views/FeelSandbox.vue` | `src/views/FeelSandbox.vue` | 「🎛 手感沙盒」页（参数可拧）。用户试完确认**拖拽手感满意** → 沙盒下线，参数直接作为主编辑器默认值（写在 `src/utils/feel.js`），顶栏入口与 `/feel` 路由已移除。需要再拧时把它移回来挂个路由即可，`feel.js` 不用改。 |

同时按用户要求**删掉了正文编辑器的方向键微调**（积木是结构化内容，微调意义不大；动画/画板那边保留）。
