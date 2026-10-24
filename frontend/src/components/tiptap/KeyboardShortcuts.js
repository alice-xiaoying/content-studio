/**
 * 快捷键注册
 */
import { log } from '../../utils/opLog.js'
import { domToSectionPath } from './sectionTree.js'

export function registerShortcuts(editor, store) {
  function handleKey(e) {
    // 撤销/重做：文本输入走 Tiptap history（逐字符/逐次输入撤销），积木操作走自定义栈（store.undo/redo）
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
      const ae = document.activeElement
      const inEditEl = !!(ae && ae.closest && ae.closest('.sg-edit'))
      // 普通输入框内 → 放行（浏览器默认输入框撤销）；编辑器右侧属性面板里的输入框 → 仍走积木撤销，
      // 免得用户“得先点回画布”才能 Ctrl+Z（用户 2026-09-13 反馈）
      if (ae && /^(INPUT|SELECT|TEXTAREA)$/i.test(ae.tagName)) {
        const inEditorPanel = ae.closest && ae.closest('.rp-right, .size-panel, .format-panel, .format-panel-overlay')
        if (!inEditorPanel) return
      }
      // 最近一次操作：文本 → Tiptap history；积木 → 自定义栈
      const lastOpIsText = store.getLastOpType() === 'text'
      // L2：只有"自上次结构操作以来确实记了文字步"才用 Tiptap 撤销。
      // 结构操作会把 textSteps 清零 → 永远不跨越结构边界去撤文字（否则旧 step 位置对不上会抛错）。
      const steps = store.textStepCount ? store.textStepCount() : 1
      const useTiptap = lastOpIsText && steps > 0
      // 编辑态（积木内部 .sg-edit 黑盒编辑）里无条件放行浏览器原生撤销。
      // B3（休整批B，DSH P0-5）：原判据 `inEditEl && lastOpIsText` 自相矛盾——
      // .sg-edit 是 atom 黑盒、内部 DOM 改动不产生 PM transaction（textSteps 恒 0），
      // 一旦编辑期间发生过结构操作（AnimPanel 预览/面板写 box 会刷新 lastBlockOpAt），
      // lastOpIsText=false → 落到 store.undo() → 框内文字撤不掉，反而整篇文档回退。
      if (inEditEl) return
      e.preventDefault()
      e.stopPropagation()
      let via = 'store'
      if (e.shiftKey) {
        // B7（休整批B，DSH P1-6）：redo 路由不再要求 textSteps>0——
        // undo 走 Tiptap 时 consumeTextStep 会把 textSteps 降为 0，若 redo 仍用
        // useTiptap（含 steps>0）判定就落到 store.redo()，Tiptap 里可重做的文字步
        // 永远回不来（store 栈顶是更早的结构帧）→ 重做行为错乱。
        // redo 侧安全：结构操作时 addToHistory:false，结构帧不在 Tiptap history 里，
        // can().redo() 天然不会跨结构边界（与 undo 侧的 steps>0 门槛互补）。
        const canTiptapRedo = lastOpIsText && editor.can().redo()
        if (canTiptapRedo) {
          store.pauseTextCounting()
          editor.chain().focus().redo().run()
          store.addTextStep()
          via = 'tiptap'
        } else if (!store.redo() && editor.can().redo()) {
          // 会审补（2026-10-25）：store 栈里没有可重做帧时（典型：撤完文字步 → 做了个积木操作
          // → pushUndo 清了 redoStack），Tiptap 里其实还有可重做的文字步。回退一次，
          // 否则 B7 仍然只修了一半（那种时序下 Ctrl+Shift+Z 依旧"按了没反应"）。
          store.pauseTextCounting()
          editor.chain().focus().redo().run()
          store.addTextStep()
          via = 'tiptap(fallback)'
        }
      } else {
        if (useTiptap && editor.can().undo()) {
          store.pauseTextCounting()
          editor.chain().focus().undo().run()
          store.consumeTextStep()
          via = 'tiptap'
        } else store.undo()
      }
      log(e.shiftKey ? 'KEY_REDO' : 'KEY_UNDO', {
        via,
        lastOp: lastOpIsText ? 'text' : 'block',
        steps,
        left: store.textStepCount ? store.textStepCount() : -1,
      })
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
