/**
 * 积木内部编辑（contenteditable 黑盒）的格式操作工具
 * 积木内部是独立 HTML，Tiptap 命令（PM chain）作用不到 → 用浏览器原生 execCommand / 手动 span
 *
 * ⚠️ 关键：点击右侧格式面板会让 .sg-edit 失焦、选区丢失 → execCommand 找不到选区 → 无效。
 * 方案：
 *  1. mousedown（capture，在焦点转移前）与 selectionchange 时都保存 .sg-edit 内的选区；
 *  2. 执行格式命令前先恢复选区（restoreBlockSelection）；
 *  3. SectionNodeView 进入/退出编辑时调用 setBlockEditing，格式面板据此判断积木内部模式
 *     （不依赖 document.activeElement —— 点击面板控件时焦点已被控件抢走，判断不可靠）
 */

/** 当前是否在积木内部编辑（由 SectionNodeView 维护的标志，比 activeElement 可靠） */
let blockEditing = false
// 本次编辑会话里用户是否真的输入过（P1-5 自动进编辑态后 Ctrl+Z 分流要用）：
//   刚进编辑、还没打字 → Ctrl+Z 应撤「插入积木」这步结构操作（自定义栈）；
//   打过字 → Ctrl+Z 先撤文字（contenteditable 原生撤销）。
// 没有这个标记的话，自动进编辑态会让 Ctrl+Z 变成死键（原生栈是空的，
// 而 KeyboardShortcuts 一见 .sg-edit 就放行原生撤销）。
let blockEditDirty = false
export function setBlockEditing(v) {
  blockEditing = !!v
  savedRange = null
  blockEditDirty = false
}
export function isBlockEditing() {
  return blockEditing
}
export function isBlockEditDirty() {
  return blockEditDirty
}
function markBlockEditDirty() {
  if (blockEditing) blockEditDirty = true
}
// capture 捕获 .sg-edit 内的一切输入（input 事件冒泡前先标脏）
if (typeof document !== 'undefined') {
  document.addEventListener('input', () => { if (blockEditing) blockEditDirty = true }, true)
}
/** 兼容旧用法：activeElement 兜底判断 */
export function isEditingInsideBlock() {
  const ae = document.activeElement
  return blockEditing || !!(ae && ae.closest && ae.closest('.sg-edit'))
}

// ===== 选区保存/恢复（解决点击面板失焦后 execCommand 无效） =====
let savedRange = null
function trySaveBlockSelection() {
  try {
    const sel = window.getSelection()
    if (!sel || sel.rangeCount === 0) return
    const node = sel.anchorNode
    const el = node && node.nodeType === 3 ? node.parentElement : node
    if (el && el.closest && el.closest('.sg-edit')) {
      savedRange = sel.getRangeAt(0).cloneRange()
    }
  } catch {}
}
if (typeof document !== 'undefined') {
  document.addEventListener('selectionchange', trySaveBlockSelection)
  // mousedown capture：在焦点转移/选区被清之前保存（点面板按钮/下拉时最可靠的一刻）
  document.addEventListener('mousedown', () => {
    if (blockEditing) trySaveBlockSelection()
  }, true)
}

/** 恢复积木内部保存的选区（返回是否成功） */
export function restoreBlockSelection() {
  if (!savedRange) return false
  try {
    // 先聚焦回积木内部（execCommand 需要焦点在可编辑区域）
    const host = savedRange.startContainer && (savedRange.startContainer.nodeType === 3 ? savedRange.startContainer.parentElement : savedRange.startContainer)
    const edit = host && host.closest && host.closest('.sg-edit')
    if (edit && document.activeElement !== edit) edit.focus()
    const sel = window.getSelection()
    sel.removeAllRanges()
    sel.addRange(savedRange)
    return true
  } catch {
    return false
  }
}

/** 积木内部执行浏览器原生格式命令（bold/italic/underline/strikeThrough/foreColor/justifyLeft...） */
export function inlineExec(cmd, value) {
  restoreBlockSelection()
  try { document.execCommand(cmd, false, value) } catch {}
}

/** 给当前选区包裹内联样式 span（积木内部字号等 execCommand 不支持精确值的场景） */
export function inlineApplyStyle(styleCss) {
  restoreBlockSelection()
  const sel = window.getSelection()
  if (!sel || sel.rangeCount === 0 || sel.isCollapsed) return
  const range = sel.getRangeAt(0)
  const span = document.createElement('span')
  span.style.cssText = styleCss
  try {
    range.surroundContents(span)
  } catch {
    const frag = range.extractContents()
    span.appendChild(frag)
    range.insertNode(span)
  }
  sel.removeAllRanges()
  const r = document.createRange()
  r.selectNodeContents(span)
  sel.addRange(r)
}

/**
 * 第 46 批：真正**移除**选区内某个内联 CSS 属性（而不是再包一层 transparent span）。
 * 旧 clearTextBgColor 在积木内部走 `inlineApplyStyle('background-color:transparent')`，
 * 结果是在原来带颜色的 span 外面又套一个透明 span —— 浏览器按最近祖先取背景，
 * 老颜色照旧显示，用户看到的就是"一旦有了颜色就没办法设置成透明的底"。
 */
export function inlineStripStyle(prop) {
  restoreBlockSelection()
  const sel = window.getSelection()
  if (!sel || sel.rangeCount === 0) return
  const range = sel.getRangeAt(0)
  const root = range.commonAncestorContainer
  const container = root && root.nodeType === 3 ? root.parentElement : root
  if (!container) return
  const candidates = []
  if (container.nodeType === 1) {
    candidates.push(container)
    if (container.querySelectorAll) {
      container.querySelectorAll('[style]').forEach(el => candidates.push(el))
    }
  }
  for (const el of candidates) {
    if (!el || !el.style || !el.style.getPropertyValue(prop)) continue
    // 只动与选区相交的元素，别把块里其它文字的底色一起清了
    if (range.intersectsNode && !range.intersectsNode(el)) continue
    el.style.removeProperty(prop)
    if (el.tagName === 'SPAN' && !(el.getAttribute('style') || '').trim() && el.parentElement) {
      const parent = el.parentElement
      while (el.firstChild) parent.insertBefore(el.firstChild, el)
      parent.removeChild(el)
    }
  }
}

/** 给选区所在块级元素合并 CSS（行距/段距/缩进等必须作用在块上，span 无效） */
export function applyToBlockEl(cssText) {
  restoreBlockSelection()
  const sel = window.getSelection()
  if (!sel || sel.rangeCount === 0) return
  let el = sel.anchorNode
  if (el && el.nodeType === 3) el = el.parentElement
  if (!el || !el.closest) return
  const block = el.closest('p, div, h1, h2, h3, h4, li, blockquote, section')
  if (!block || !block.closest('.sg-edit')) return
  const cur = block.getAttribute('style') || ''
  const parts = cur.split(';').map(s => s.trim()).filter(Boolean)
  String(cssText).split(';').forEach(rule => {
    const r = rule.trim()
    if (!r) return
    const prop = r.split(':')[0].trim()
    const idx = parts.findIndex(p => p.split(':')[0].trim() === prop)
    if (idx >= 0) parts.splice(idx, 1)
    parts.push(r)
  })
  block.setAttribute('style', parts.join(';'))
}

/** 读取选区所在块级元素已应用的 CSS 属性值（行距/缩进等回显用）；无则空字符串 */
export function readBlockElStyle(prop) {
  const sel = window.getSelection()
  if (!sel || sel.rangeCount === 0) return ''
  let el = sel.anchorNode
  if (el && el.nodeType === 3) el = el.parentElement
  if (!el || !el.closest) return ''
  const block = el.closest('p, div, h1, h2, h3, h4, li, blockquote, section')
  if (!block) return ''
  const st = (block.getAttribute('style') || '').split(';').map(s => s.trim())
  const hit = st.find(p => p.startsWith(prop + ':'))
  return hit ? hit.split(':').slice(1).join(':').trim() : ''
}

/** 用 <code> 包裹选区（行内代码，积木内部用） */
export function inlineWrapTag(tag) {
  restoreBlockSelection()
  const sel = window.getSelection()
  if (!sel || sel.rangeCount === 0 || sel.isCollapsed) return
  const range = sel.getRangeAt(0)
  const el = document.createElement(tag)
  try {
    range.surroundContents(el)
  } catch {
    const frag = range.extractContents()
    el.appendChild(frag)
    range.insertNode(el)
  }
  sel.removeAllRanges()
  const r = document.createRange()
  r.selectNodeContents(el)
  sel.addRange(r)
}
