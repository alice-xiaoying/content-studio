/**
 * 快捷键注册
 */
import { log } from '../../utils/opLog.js'
import { domToSectionPath } from './sectionTree.js'

export function registerShortcuts(editor, store) {
  let lastNudgeAt = 0 // 方向键微调的撤销合并时间戳：500ms 内的连按算一步
  function handleKey(e) {
    // 撤销/重做：文本输入走 Tiptap history（逐字符/逐次输入撤销），积木操作走自定义栈（store.undo/redo）
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
      const ae = document.activeElement
      // 编辑模式（积木内部文字编辑）→ 交给浏览器原生/Tiptap 默认处理（文本撤销）
      if (ae && ae.closest && ae.closest('.sg-edit')) {
        return // 放行给 Tiptap 默认处理
      }
      // 输入框内 → 放行（浏览器默认输入框撤销）
      if (ae && /^(INPUT|SELECT|TEXTAREA)$/i.test(ae.tagName)) return
      e.preventDefault()
      e.stopPropagation()
      // 最近一次操作是文本 → 走 Tiptap history；是积木 → 走自定义栈（避免文本撤销被积木快照吃掉）
      const useTiptap = store.getLastOpType() === 'text'
      if (e.shiftKey) {
        if (useTiptap && editor.can().redo()) { editor.chain().focus().redo().run() }
        else store.redo()
      } else {
        if (useTiptap && editor.can().undo()) { editor.chain().focus().undo().run() }
        else store.undo()
      }
      return
    }
    // 方向键微调选中积木（B3）：←→ = 左右外边距，↑↓ = 上外边距；Shift = 10px
    if (!e.ctrlKey && !e.metaKey && !e.altKey &&
        (e.key === 'ArrowLeft' || e.key === 'ArrowRight' || e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
      const hasSel = store.activeSectionPos !== null || (store.activeSectionPath && store.activeSectionPath.length) || store.activeSectionDom
      if (!hasSel) return
      const ae = document.activeElement
      // 编辑态（积木内部文字）→ 交给文本光标；输入框 → 放行
      if (ae && ae.closest && ae.closest('.sg-edit')) return
      if (ae && ae.tagName && /^(INPUT|SELECT|TEXTAREA)$/i.test(ae.tagName)) return
      // 焦点既不在编辑器也不在辅助面板 → 不处理（浏览器地址栏等）
      if (!editor.isFocused && !(ae && ae.closest && ae.closest('.rp-right, .format-panel, .format-panel-overlay, .ctx-menu, .bubble-bar'))) return
      const step = e.shiftKey ? 10 : 1
      const box = (store.getActiveSectionBox && store.getActiveSectionBox()) || {}
      let patch = null
      if (e.key === 'ArrowLeft') patch = { mr: Math.max(0, (Number(box.mr) || 0) + step) }
      else if (e.key === 'ArrowRight') patch = { mr: Math.max(0, (Number(box.mr) || 0) - step) }
      else if (e.key === 'ArrowUp') patch = { mt: Math.max(0, (Number(box.mt) || 0) - step) }
      else patch = { mt: Math.max(0, (Number(box.mt) || 0) + step) }
      e.preventDefault()
      e.stopPropagation()
      const now = Date.now()
      if (now - lastNudgeAt > 500 && store.pushUndo) store.pushUndo() // 一次连续微调 = 一步撤销
      lastNudgeAt = now
      if (store.setActiveSectionBox) store.setActiveSectionBox(patch)
      log('KEY_NUDGE', { key: e.key, patch })
      return
    }
    // Ctrl+↑ 选中上一个图层
    if ((e.ctrlKey || e.metaKey) && e.key === 'ArrowUp') {
      e.preventDefault()
      selectAdjacentLayer(editor, store, -1)
      return
    }
    // Ctrl+↓ 选中下一个图层
    if ((e.ctrlKey || e.metaKey) && e.key === 'ArrowDown') {
      e.preventDefault()
      selectAdjacentLayer(editor, store, 1)
      return
    }
    // Ctrl+C / Ctrl+X：选中积木态时复制/剪切积木（以蓝框为准，防止 PM 默认把整个顶层积木剪切走）
    if ((e.ctrlKey || e.metaKey) && (e.key === 'c' || e.key === 'C' || e.key === 'x' || e.key === 'X')) {
      const hasSel = store.activeSectionPos !== null || (store.activeSectionPath && store.activeSectionPath.length) || store.activeSectionDom
      if (!hasSel) return
      const ae = document.activeElement
      if (ae && ae.closest && ae.closest('.sg-edit')) return // 编辑模式内文本复制/剪切放行
      if (!editor.isFocused) return
      e.preventDefault()
      e.stopPropagation()
      let path = null
      if (store.activeSectionDom && document.body.contains(store.activeSectionDom)) {
        const domPath = domToSectionPath(editor, store.activeSectionDom)
        if (domPath) path = domPath.path
      }
      if (!path) path = store.getActivePath()
      const isCut = e.key.toLowerCase() === 'x'
      const ok = path ? (isCut ? store.cutBlockByPath(path) : store.copyBlockByPath(path)) : false
      log(isCut ? 'KEY_CUT' : 'KEY_COPY', { path: path ? path.join('.') : null, ok })
      return
    }
    // Delete/Backspace 删除选中的积木块
    // 用 capture 捕获阶段：先于 ProseMirror 自己的 keydown 处理（否则光标在 atom 积木边缘时
    // PM 会先把整个顶层积木（如两栏布局）删掉，文档级监听拦不住）
    if ((e.key === 'Delete' || e.key === 'Backspace') && (store.activeSectionPos !== null || (store.activeSectionPath && store.activeSectionPath.length) || store.activeSectionDom)) {
      // 编辑模式（积木内部编辑框 .sg-edit）下 Delete 交给文本编辑，不删积木
      // 注意：不能用 isContentEditable 判断（编辑器本体 .ProseMirror 也是 contenteditable，会误拦）
      const ae = document.activeElement
      if (ae && ae.closest && ae.closest('.sg-edit')) return
      // 焦点在面板输入控件（宽度输入框等）→ 交给输入框处理，不删积木
      if (ae && ae.tagName && /^(INPUT|SELECT|TEXTAREA)$/i.test(ae.tagName)) return
      // 焦点在编辑器本体 → 可删；焦点在编辑辅助区（右侧属性/格式面板空白处）→ 也可删；
      // 焦点在别处（浏览器地址栏等）→ 不处理
      if (!editor.isFocused && !(ae && ae.closest && ae.closest('.rp-right, .format-panel, .format-panel-overlay, .ctx-menu, .bubble-bar, .as-panel'))) return
      e.preventDefault()
      e.stopPropagation()
      // 以蓝框（activeSectionDom）为准反推路径：蓝框框什么就删什么，
      // 防止选中态路径与蓝框不一致时误删整个顶层布局（如选中左栏却删掉整个两栏）
      let path = null
      if (store.activeSectionDom && document.body.contains(store.activeSectionDom)) {
        const domPath = domToSectionPath(editor, store.activeSectionDom)
        if (domPath) path = domPath.path
      }
      if (!path) path = store.getActivePath()
      const ok = path ? store.deleteBlockByPath(path) : false
      log('KEY_DELETE', { path: path ? path.join('.') : null, ok })
      if (ok) {
        store.activeSectionPos = null
        store.activeSectionPath = null
        store.activeSectionDom = null
      }
      return
    }
  }
  
  // capture=true：先于 PM 的 keydown 处理（防止 Delete 删掉整个顶层积木）
  document.addEventListener('keydown', handleKey, true)
  return () => document.removeEventListener('keydown', handleKey, true)
}

function selectAdjacentLayer(editor, store, direction) {
  if (!editor || editor.isDestroyed) return
  
  // 扫描所有 section
  const sections = []
  editor.state.doc.descendants((node, pos) => {
    if (node.type.name === 'section') {
      sections.push({ pos, node })
    }
  })
  
  if (sections.length === 0) return
  
  const currentPos = store.activeSectionPos
  let currentIdx = sections.findIndex(s => s.pos === currentPos)
  
  if (currentIdx === -1) currentIdx = 0
  
  const targetIdx = Math.max(0, Math.min(sections.length - 1, currentIdx + direction))
  const target = sections[targetIdx]
  
  if (!target) return
  
  store.activeSectionPos = target.pos
  const dom = editor.view.nodeDOM(target.pos)
  if (dom) {
    let el = dom.tagName === 'SECTION' ? dom : dom.closest?.('section')
    if (el) {
      store.activeSectionDom = el
      el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
  }
}
