/**
 * 快捷键注册
 */
import { log } from '../../utils/opLog.js'
import { captureScroll, restoreScroll } from '../../utils/scrollKeep.js'
import { isBlockEditDirty } from '../../utils/inlineEdit.js'
import { domToSectionPath } from './sectionTree.js'

export function registerShortcuts(editor, store, opts = {}) {
  // 提示出口由调用方注入（本文件是纯逻辑模块，不能在 setup 外用 useMessage）
  const toast = typeof opts.toast === 'function' ? opts.toast : () => {}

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
      // 编辑态（积木内部 .sg-edit 黑盒编辑）里放行浏览器原生撤销——但只在
      // **真的有文字可撤**时（B3 的场景：用户在框内打了字，那些字只存在于
      // contenteditable 的原生撤销栈里，走 store.undo() 会退整篇文档）。
      //
      // P1-5 自动进编辑态后新增的分流（2026-10-30）：
      //   刚进编辑、还没打字（isBlockEditDirty=false）→ 走 store.undo() 撤「插入」这一步；
      //   打过字且原生栈还有步 → 原生撤销先撤文字；
      //   打过字但原生栈已空（连撤回到起点）→ 回到 store.undo() 撤结构。
      // queryCommandEnabled 拿不准时保守按"有文字可撤"处理（等价旧行为）。
      // ⚠️ redo 要查 'redo' 不是 'undo'：撤完文字后原生 undo 栈是空的，但 redo 栈有步，
      // 用 undo 的可用性判会把 Ctrl+Shift+Z 错误地导去结构重做。
      const nativeCmd = e.shiftKey ? 'redo' : 'undo'
      let nativeLeft = true
      try { nativeLeft = document.queryCommandEnabled(nativeCmd) } catch { nativeLeft = true }
      if (inEditEl && (isBlockEditDirty() ? nativeLeft : false)) return
      e.preventDefault()
      e.stopPropagation()
      // 撤销/重做前后保持滚动位置（用户 2026-10-30：「撤销是撤销了，但又回到画布最初始的地方」）。
      // store.undo/redo 内部也有同样保护（那是 setContent 主因）；这里兜住 Tiptap 分支的
      // chain().focus().undo()——focus() 会把光标滚进视图，位置不对就跳顶。
      const scrollSnap = captureScroll(editor.view && editor.view.dom)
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
      restoreScroll(scrollSnap)
      log(e.shiftKey ? 'KEY_REDO' : 'KEY_UNDO', {
        via,
        lastOp: lastOpIsText ? 'text' : 'block',
        steps,
        left: store.textStepCount ? store.textStepCount() : -1,
      })
      return
    }
    // ↑/↓ 直接同级移动（2026-10-30 定案：秀米式，不要求修饰键）
    //
    // 为什么不加 Alt：用户「没怎么用过方向键」，多按一个修饰键长期很累；
    // 选中积木时方向键本来没有别的语义（滚动页面请用滚轮）。
    // 例外一律让路：积木内文字编辑、输入框、下拉展开时。
    if (!e.altKey && !e.ctrlKey && !e.metaKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
      const ae = document.activeElement
      if (ae && ae.closest && ae.closest('.sg-edit')) return
      if (ae && /^(INPUT|TEXTAREA|SELECT)$/i.test(ae.tagName)) return
      const hasSel = store.activeSectionPos !== null || (store.activeSectionPath && store.activeSectionPath.length)
      if (!hasSel) return
      // 设置里关掉就退回原来的 Alt+↑/↓（localStorage 与设置面板同步）
      try { if (localStorage.getItem('cs_arrow_move') === '0') return } catch {}
      e.preventDefault()
      e.stopPropagation()
      const dir = e.key === 'ArrowUp' ? -1 : 1
      const ok = store.moveAdjacent(dir)
      log('KEY_MOVE_ADJ_ARROW', { dir, ok })
      // 首次使用给一次性提示（用户没习惯用方向键，突然移动了会懵）
      let firstTime = true
      try { firstTime = !localStorage.getItem('cs_arrow_tip_shown'); if (firstTime) localStorage.setItem('cs_arrow_tip_shown', '1') } catch {}
      if (firstTime) {
        toast('info', '↑/↓ 已移动积木（同级）· 滚动页面请用滚轮 · 可在设置里关闭')
      } else {
        toast(ok ? 'success' : 'warning',
          ok ? (dir < 0 ? '已上移一格（同一层级）' : '已下移一格（同一层级）')
             : (dir < 0 ? '已经在最上面了' : '已经在最下面了'))
      }
      return
    }
    // Alt+↑ / Alt+↓：同级上移 / 下移一格（Alt+Shift+↑ = 移出当前容器）
    // 为什么要有：图层顺序以前只能靠拖，拖的落点会吸附成嵌套，用户"想挪一格却挪到别处"。
    if (e.altKey && !e.ctrlKey && !e.metaKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
      const ae = document.activeElement
      // 文本编辑中不抢 Alt+箭头（那是按词移动光标）
      if (ae && ae.closest && ae.closest('.sg-edit')) return
      const hasSel = store.activeSectionPos !== null || (store.activeSectionPath && store.activeSectionPath.length)
      if (!hasSel) return
      e.preventDefault()
      e.stopPropagation()
      if (e.key === 'ArrowUp' && e.shiftKey) {
        const ok = store.moveOut()
        log('KEY_MOVE_OUT', { ok })
        toast(ok ? 'success' : 'warning', ok ? '已移出到上一层' : '它已经在最外层了')
        return
      }
      const dir = e.key === 'ArrowUp' ? -1 : 1
      const ok = store.moveAdjacent(dir)
      log('KEY_MOVE_ADJ', { dir, ok })
      toast(ok ? 'success' : 'warning',
        ok ? (dir < 0 ? '已上移一格（同一层级）' : '已下移一格（同一层级）')
           : (dir < 0 ? '已经在最上面了' : '已经在最下面了'))
      return
    }
    // Ctrl+↑ 选中上一个图层（Shift 组合见下面「选中外层」）
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key === 'ArrowUp') {
      e.preventDefault()
      selectAdjacentLayer(editor, store, -1)
      return
    }
    // Ctrl+Shift+↑：选中外层（升一层）——P2-2 的键盘入口
    // 为什么不是计划里写的 Alt+E：Chrome/Edge 在 Windows 上把 Alt+E 绑成"打开浏览器菜单"，
    // 按下会先弹菜单；Ctrl+↑ 又被"选中上一个图层"占着。Ctrl+Shift+↑ 两个浏览器都不占。
    // 必须放在 Ctrl+↑ 之后（否则 Shift 组合会被上面那条先吃掉）。
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key === 'ArrowUp') {
      const ae0 = document.activeElement
      if (ae0 && ae0.closest && ae0.closest('.sg-edit')) return // 文本编辑中让路
      e.preventDefault()
      e.stopPropagation()
      const ok = store.selectParentSection && store.selectParentSection()
      if (!ok) toast('info', '已经在最外层了')
      return
    }
    // Ctrl+↓ 选中下一个图层
    // 必须和上面的 Ctrl+↑ 一样给积木内文字编辑让路（否则在框里打字时按 Ctrl+↓
    // 会把选中从正在编辑的积木挪走，编辑态还开着 → 之后的操作全打在别的块上）。
    if ((e.ctrlKey || e.metaKey) && e.key === 'ArrowDown') {
      const aeD = document.activeElement
      if (aeD && aeD.closest && aeD.closest('.sg-edit')) return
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
  const currentIdx = sections.findIndex(s => s.pos === currentPos)

  // 没有选中（或选中位置已被重渲染换掉）时：直接选第一个，不要再用 0+direction 算
  // （旧实现 direction=1 会从索引 1 开始 → 第一次按 Ctrl+↓ 跳过第一块，看着像"没选中而跳了一格"）
  const targetIdx = currentIdx < 0
    ? 0
    : Math.max(0, Math.min(sections.length - 1, currentIdx + direction))
  const target = sections[targetIdx]

  if (!target) return

  // 选中态三件套一起写（pos + path + dom）：只写 pos 的话图层面板/蓝框还指着上一块
  store.activeSectionPath = null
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
