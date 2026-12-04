/* ============================================================
 * Content Studio · 图标表（v3.1 P2-0 建立）
 *
 * 规格（与 docs/v3.1-visual-tokens.md §6 对齐，改前先读那份）：
 *   · 视口 24×24
 *   · stroke 描边风，stroke-width 1.75，round cap / round join
 *   · 颜色一律 currentColor（由 SgIcon.vue 统一设置，不在这里写死）
 *   · 尺寸三档 16 / 18 / 20（见 tokens.css 的 --cs-icon-*）
 *   · 命名用语义（blocks / gallery / size / close），不用形状名
 *
 * ⚠️ 加新图标时：path 必须落在 24×24 内；stroke 与 fill 不要混在同一路径上
 *    （fill 型图标走 ICONS_FILL，由 SgIcon 自动加 fill="currentColor" stroke="none"）。
 * ⚠️ 本文件是 emoji → 图标 替换的唯一权威映射源，替换进度见
 *    docs/v3.1-editor-beautify-plan.md §2.3。
 *
 * 怎么肉眼验图（加/改图标后必做）：
 *   node _icon_sheet.mjs && node _shot.mjs   # 生成 _icon_sheet.png 对照表
 *   这两个脚本是一次性的，用完删；表里 46 个图标逐个人眼过一遍，
 *   重点看：path 有没有出 24×24 框、arc 数字有没有粘连、stroke 与 fill 有没有混。
 * ============================================================ */

/** stroke 型图标：内部 SVG 片段，外套 <svg viewBox="0 0 24 24" fill="none" stroke="currentColor"> */
export const ICONS = {
  /* ---------- 右栏 6 个竖排标签（Editor.vue 213–218） ---------- */
  blocks: '<path d="M4 9h16v11H4z"/><path d="M4 13h16M9 9v4M15 9v4M9 20v-3M15 20v-3"/>',
  components: '<path d="M21 8.5v7l-9 5-9-5v-7l9-5z"/><path d="M3 8.5l9 5 9-5M12 13.5V21"/>',
  gallery: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="M21 16l-5-5-9 9"/>',
  // ⚠️ arc 参数必须逐个数空格分隔：写成 "a2 2 0 104 0" 会被当成 104 一个大数，浏览器容错但不保证。
  // 两块互锁拼图：左块 + 带凸榫/凹槽的连接体。改完务必重跑 _icon_sheet.mjs 肉眼看一遍。
  compLib: '<path d="M3 5h8v14H3z"/><path d="M11 8.5a2 2 0 0 1 4 0v1h3v5h-3v1a2 2 0 0 1 -4 0v-1H8v-5h3z"/>',
  anim: '<rect x="3" y="8" width="18" height="12" rx="2"/><path d="M3 12h18M8 8l2-4M16 8l-2-4M12 8L10 4"/>',
  props: '<path d="M4 6h9M19 6h1M4 12h3M13 12h7M4 18h11"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',

  /* ---------- 底部工具栏（Editor.vue 120–161） ---------- */
  save: '<path d="M5 3h11l3 3v15H5z"/><path d="M8 3v6h8V3M8 15h8v6H8z"/>',
  ai: '<rect x="5" y="8" width="14" height="11" rx="2"/><path d="M12 4v4M9 19v2M15 19v2"/><circle cx="9.5" cy="13" r="1"/><circle cx="14.5" cy="13" r="1"/><path d="M9.5 16.5h5"/>',
  import: '<path d="M12 3v10M8 10l4 4 4-4"/><path d="M4 15v4a2 2 0 002 2h12a2 2 0 002-2v-4"/>',
  importWechat: '<rect x="3" y="6" width="18" height="13" rx="2"/><path d="M3 8l9 6 9-6"/>',
  bg: '<path d="M19 11l-8-8-8 8"/><path d="M5 11v9a1 1 0 001 1h12a1 1 0 001-1v-9"/><path d="M9.5 15.5h5"/>',
  write: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h4"/>',
  edit: '<path d="M4 20l4-1 11-11-3-3L5 16z"/><path d="M14 6l3 3"/>',
  find: '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/>',
  symbol: '<path d="M9 4L7 20M17 4l-2 16M4 9h16M3 15h16"/>',
  table: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M9 10v10"/>',
  todo: '<rect x="3" y="3" width="8" height="8" rx="1.5"/><path d="M4.5 7l2 2 3.5-4"/><path d="M14 5.5h7M14 10h7M3 17h18"/>',
  brush: '<path d="M15 4l5 5-9 9H6v-5z"/><path d="M6 18v3"/>',
  preview: '<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.5"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 00-2-2H6a2 2 0 00-2 2v8a2 2 0 002 2h2"/>',
  export: '<path d="M12 4v11M8 11l4 4 4-4"/><path d="M5 19h14"/>',
  delete: '<path d="M4 7h16M9 7V5a1 1 0 011-1h4a1 1 0 011 1v2M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/>',
  logs: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
  frames: '<rect x="4" y="4" width="16" height="16" rx="2" stroke-dasharray="3 3"/>',

  /* ---------- 右侧面板内部（SizePanel / ColorPanel / FormatPanel / ContextMenu / LayersPanel） ---------- */
  size: '<rect x="2" y="8" width="20" height="8" rx="1"/><path d="M6 8v3M10 8v4M14 8v3M18 8v4"/>',
  palette: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.5"/>',
  border: '<path d="M4 8V6a2 2 0 012-2h2M16 4h2a2 2 0 012 2v2M20 16v2a2 2 0 01-2 2h-2M8 20H6a2 2 0 01-2-2v-2"/>',
  radius: '<path d="M8 4h8a4 4 0 014 4v8a4 4 0 01-4 4H8a4 4 0 01-4-4V8a4 4 0 014-4z"/><circle cx="8" cy="8" r="1"/>',
  shadow: '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
  format: '<path d="M4 7V5h16v2M12 5v14M9 19h6"/>',
  clean: '<path d="M4 20h16"/><path d="M15 5l4 4-9 9H5v-5z"/>',
  text: '<path d="M4 18L9 5l5 13M5.5 14h7"/><path d="M16 18V9h4v9M16 13.5h4"/>',
  cut: '<circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="M8 16L20 4M16 16L4 4"/>',
  pin: '<path d="M9 4h6l-1 6 4 4H6l4-4z"/><path d="M12 14v7"/>',
  link: '<path d="M9.5 14.5l5-5"/><path d="M11 6.5l1.5-1.5a4 4 0 015.5 5.5L16.5 12"/><path d="M13 17.5L11.5 19A4 4 0 016 13.5L7.5 12"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',

  /* ---------- 全局导航（App.vue 8 项） ---------- */
  imageEdit: '<path d="M6 3v13a2 2 0 002 2h13"/><path d="M3 6h13a2 2 0 012 2v13"/>',
  scrape: '<circle cx="12" cy="12" r="8"/><path d="M4 12h16M12 4c2.5 2.5 2.5 13 0 16M12 4c-2.5 2.5-2.5 13 0 16"/>',
  tools: '<path d="M14.7 6.3a1 1 0 010 1.4l1.6 1.6a1 1 0 001.4 0l3.8-3.8a6 6 0 01-8 8l-6.9 6.9a2.1 2.1 0 01-3-3l6.9-6.9a6 6 0 018-8l-3.8 3.8z"/>',
  workflow: '<rect x="2" y="3" width="6" height="5" rx="1"/><rect x="16" y="3" width="6" height="5" rx="1"/><rect x="9" y="16" width="6" height="5" rx="1"/><path d="M5 8v6h14V8M12 14v2"/>',
  trash: '<path d="M4 7h16M9 7V5a1 1 0 011-1h4a1 1 0 011 1v2M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/>',

  /* ---------- 全局悬浮入口 ---------- */
  chat: '<path d="M21 11.5a8.38 8.38 0 01-.9 3.8 8.5 8.5 0 01-7.6 4.7 8.38 8.38 0 01-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 01-.9-3.8 8.5 8.5 0 014.7-7.6 8.38 8.38 0 013.8-.9h.5a8.48 8.48 0 018 8v.5z"/>',

  /* ---------- 右栏「文章」面板（保存/导出/导入/插入/预览） ---------- */
  doc: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/><path d="M9 12h6M9 16h4"/>',

  /* ---------- 左栏文章文件夹树（第 18 批） ---------- */
  folder: '<path d="M3 7.5A1.5 1.5 0 014.5 6h4L10.5 8h7A1.5 1.5 0 0119 9.5v8A1.5 1.5 0 0117.5 19h-13A1.5 1.5 0 013 17.5z"/>',
  folderPlus: '<path d="M3 7.5A1.5 1.5 0 014.5 6h4L10.5 8h7A1.5 1.5 0 0119 9.5v8A1.5 1.5 0 0117.5 19h-13A1.5 1.5 0 013 17.5z"/><path d="M11 11v5M8.5 13.5h5"/>',

  /* ---------- 变换（第 19 批） ---------- */
  flipH: '<path d="M12 3v18"/><path d="M8 7.5L4 12l4 4.5V7.5z"/><path d="M16 7.5l4 4.5-4 4.5V7.5z"/>',
  flipV: '<path d="M3 12h18"/><path d="M7.5 8L12 4l4.5 4H7.5z"/><path d="M7.5 16l4.5 4 4.5-4H7.5z"/>',
  rotate: '<path d="M20 12a8 8 0 11-2.3-5.6"/><path d="M20 4v4h-4"/>',

  /* ---------- 折叠小三角（LayersPanel 15 行：▶ / ▼） ---------- */
  caretRight: '<path d="M9 6l6 6-6 6"/>',
  caretDown: '<path d="M6 9l6 6 6-6"/>',
  play: '<path d="M8.5 5.8v12.4L18.6 12z"/>',

  /* ---------- 图层增强（D1/D2/D3：隐藏 / 锁定 / 显示） ---------- */
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/>',
  eyeOff: '<path d="M3 3l18 18"/><path d="M10.6 6.2A9.7 9.7 0 0112 5c6.5 0 10 7 10 7a17 17 0 01-3.2 4M6 7.5C3.8 9 2 12 2 12s3.5 7 10 7c1.7 0 3.2-.4 4.5-1.1"/><path d="M9.5 9.6A3 3 0 0014 14"/>',
  lock: '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 018 0v3"/>',

  /* ---------- 编辑动作（D4/D5：撤销 / 重做 / 复制 / 剪切 / 粘贴） ---------- */
  undo: '<path d="M9 7L4 12l5 5"/><path d="M4 12h11a5 5 0 010 10h-3"/>',
  redo: '<path d="M15 7l5 5-5 5"/><path d="M20 12H9a5 5 0 100 10h3"/>',
  paste: '<rect x="6" y="10" width="13" height="11" rx="2"/><path d="M9 10V7a2 2 0 014 0v3"/>',

  /* ---------- 全局导航（App.vue P2-4）：写文章 / AI / 采集 / 工具 / 工作流 / 模板 / 设置 ---------- */
  write: '<path d="M4 20h16"/><path d="M14.5 5.5l4 4L8 20l-4 1 1-4z"/>',
  ai: '<rect x="5" y="7" width="14" height="12" rx="2"/><path d="M9 7V4M15 7V4M12 11v3M9.5 14.5h5"/><circle cx="9.5" cy="12.5" r=".6"/><circle cx="14.5" cy="12.5" r=".6"/>',
  scrape: '<circle cx="12" cy="12" r="8"/><path d="M4 12h16M12 4c3 3 3 13 0 16M12 4c-3 3-3 13 0 16"/>',
  tools: '<path d="M14.5 6.5l3 3"/><path d="M16 5l3 3-8 8-3.5.5L7 13l.5-3.5z"/><path d="M4 20l4-1 1-4"/>',
  workflow: '<rect x="3" y="4" width="7" height="6" rx="1"/><rect x="14" y="14" width="7" height="6" rx="1"/><path d="M10 7h4a3 3 0 013 3v4"/>',
  templates: '<path d="M5 4h14v16H5z"/><path d="M8 4v16M5 9h3M5 14h3"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M19.1 4.9L17 7M7 17l-2.1 2.1"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0013 0M12 18v3M8.5 21h7"/>',
}

/** fill 型图标（点阵、实心块）：SgIcon 自动加 fill="currentColor" stroke="none" */
export const ICONS_FILL = {
  grip: '<circle cx="9" cy="5" r="1.1"/><circle cx="15" cy="5" r="1.1"/><circle cx="9" cy="12" r="1.1"/><circle cx="15" cy="12" r="1.1"/><circle cx="9" cy="19" r="1.1"/><circle cx="15" cy="19" r="1.1"/>',
  diamond: '<path d="M12 4l8 8-8 8-8-8z"/>',
}

/** 图标名 → 一句话说明（给开发者和未来的排查用） */
export const ICON_NOTES = {
  blocks: '积木块（右栏标签 / LayersPanel 标题）',
  components: '组件（右栏标签）',
  gallery: '图库（右栏标签 / App 导航）',
  compLib: '主题组件库（右栏标签）',
  anim: 'SVG 动画制作（右栏标签）',
  props: '属性（右栏标签，滑块造型，别和 bg 混）',
  save: '保存',
  ai: 'AI 写文章',
  import: '链接导入（向下进托盘）',
  importWechat: '导入公众号草稿箱（信封）',
  bg: '背景 / 背景色（颜料桶，别和 props 混）',
  write: '写文章（文档）',
  edit: '编辑（铅笔）',
  find: '查找',
  symbol: '符号面板',
  table: '插入表格',
  todo: '插入待办',
  brush: '格式刷',
  preview: '预览',
  copy: '复制 HTML',
  export: '导出',
  delete: '删除',
  logs: '操作日志',
  frames: '显示/隐藏框架（虚线框）',
  size: '尺寸（尺子）',
  palette: '快捷配色（靶心）',
  border: '边框（四角括号）',
  radius: '圆角',
  shadow: '阴影（层叠）',
  format: '格式编辑',
  clean: '清除所有格式（橡皮）',
  text: '文字格式',
  cut: '剪切',
  pin: '固定',
  link: '插入链接',
  plus: '新增（＋上／＋下）',
  close: '关闭（最高频，35 处）',
  imageEdit: '图片编辑（裁剪）',
  scrape: '图片采集（地球）',
  tools: 'AI 工具箱（扳手）',
  workflow: 'AI 工作流（节点图）',
  trash: '废稿区',
  chat: 'AI 聊天悬浮入口（对话气泡）',
  doc: '右栏「文章」面板：保存/导出/导入/插入/预览',
  folder: '文章文件夹',
  folderPlus: '新建文件夹',
  flipH: '水平镜像',
  flipV: '垂直镜像',
  rotate: '旋转',
  caretRight: '折叠态小三角（▶）',
  caretDown: '展开态小三角（▼）',
  play: '运行（工作流节点标题条的单步执行）',
  eye: '显示（眼睛，图层取消隐藏）',
  eyeOff: '隐藏（睁眼划线，图层隐藏）',
  lock: '锁定（图层防误拖）',
  undo: '撤销（D4）',
  redo: '重做（D4）',
  paste: '粘贴积木（D5）',
  grip: '图层面板拖拽手柄（⠿ 点阵）',
  diamond: '图层面板行首预览占位（◈）',
  mic: '语音输入（聊天输入框旁，浏览器 SpeechRecognition）',
}

/** 取图标内部片段；找不到返回 null（SgIcon 会打控制台告警，不静默失败） */
export function getIcon(name) {
  if (ICONS[name]) return { kind: 'stroke', body: ICONS[name] }
  if (ICONS_FILL[name]) return { kind: 'fill', body: ICONS_FILL[name] }
  return null
}

const ALL_ICON_NAMES = [...Object.keys(ICONS), ...Object.keys(ICONS_FILL)]
