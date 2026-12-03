import { ref, computed } from 'vue'
import { defineStore } from 'pinia'
import { log } from '../utils/opLog.js'
import { captureScroll, restoreScroll } from '../utils/scrollKeep.js'
import { transferInkCache } from '../utils/overlayPlace.js'
import {
  collectSectionTree,
  getByPath,
  findPathByRef,
  insertAtPath,
  rebuildSections,
  deleteTopLevel,
  getSectionData,
  serializeSectionData,
  extractPlainText,
  cleanupEmptyParagraphs,
  setImgRadiusInHtml,
} from '../components/tiptap/sectionTree.js'
import { clampNested, clampChildrenWidths, clampToPaper } from '../utils/nestedFit.js'

export const useEditorStore = defineStore('editor', () => {
  const editor = ref(null)
  const selectedNode = ref(null)
  const activeSectionPos = ref(null)  // 顶层积木的 PM 位置
  const activeSectionPath = ref(null) // 嵌套积木的树路径 [i0, i1, ...]（优先于 pos）
  const activeSectionDom = ref(null)  // 被选中的 section DOM 元素（Editor.vue 直接设置）
  const blockEditing = ref(false)      // 积木是否处于内部文字编辑态（UI 用：右侧面板自动切到属性）
  // 进入容器（P2-3b drill-in）：当前聚焦的容器绝对路径；null = 未进入。
  // ⚠️ 纯视觉模式：只加 class + data-drill-* 标记，不碰数据模型/撤销栈/Tiptap 状态。
  const drillPath = ref(null)

  // ===== 视图偏好（P2-1 双色框 / P2-3 布局模式）=====
  // 两者都是**纯显示层偏好**，不碰数据模型、不进撤销栈；持久化到 localStorage
  // （与 `cs_arrow_move` 同一套做法，清偏好时两端一起清，见 pitfalls 69⑧）。
  function readViewPref(key, dflt) {
    try {
      const v = localStorage.getItem(key)
      return v == null ? dflt : v !== '0'
    } catch { return dflt }
  }
  function writeViewPref(key, val) {
    try { localStorage.setItem(key, val ? '1' : '0') } catch {}
  }
  /** 通知画布重画选中框（Editor 监听 window scroll → updateOverlayOnScroll） */
  function nudgeOverlay() {
    try { window.dispatchEvent(new Event('scroll')) } catch {}
  }

  /**
   * P2-1 双色框：选中嵌套积木时，在它的**所在容器**上画一圈青色虚线框。
   * 默认开（层级语义比"几何双框"更难自己猜出来）；设置项可关。
   */
  const showParentFrame = ref(readViewPref('cs_parent_frame', true))
  function toggleParentFrame(v) {
    showParentFrame.value = (v == null) ? !showParentFrame.value : !!v
    writeViewPref('cs_parent_frame', showParentFrame.value)
    nudgeOverlay()
    return showParentFrame.value
  }

  /**
   * P2-3 布局模式：默认**关**。
   *  · 关：只显示操作对象框；拖拽**不允许嵌套**（右半拖拽也只做同级移动）→ 从根上消灭"不小心拖到别人底下"
   *  · 开：画布给所有容器描一圈淡线；拖拽恢复"右半=嵌套进该行"
   */
  const layoutMode = ref(readViewPref('cs_layout_mode', false))
  function toggleLayoutMode(v) {
    layoutMode.value = (v == null) ? !layoutMode.value : !!v
    writeViewPref('cs_layout_mode', layoutMode.value)
    nudgeOverlay()
    return layoutMode.value
  }

  // ===== 撤销/重做（积木操作的自定义历史栈；文本编辑走 Tiptap history）=====
  const undoStack = ref([])   // 快照数组（getHTML 字符串）
  // box（尺寸/边距/内边距…）变化计数：右侧尺寸面板据此重新读值
  // 用途：画布上直接拖拽缩放后，面板要同步变成“自定义 + 当前尺寸”
  const boxRevision = ref(0)
  // 「尺寸工具」是否打开（顶栏 📐 尺寸 按钮切换）：打开时蓝框上显示 8 个缩放手柄
  const resizeMode = ref(false)
  const redoStack = ref([])
  const UNDO_LIMIT = 50

  // 最近一次操作：用时间戳判断（比布尔标记稳，撤销自身产生的 transaction 不会带偏路由）
  let lastBlockOpAt = 0
  let lastTextOpAt = 0
  // 积木操作后的短暂窗口：窗口内产生的 transaction（插入/清理空段落/聚焦等后续多次 dispatch）都不算“文本操作”
  // （原来用布尔标记只够盖住第一次 transaction，后续几次会把状态误标成 text → Ctrl+Z 被路由到 Tiptap → 看着像无效/循环）
  let suppressTextUntil = 0
  // 撤销/重做自身触发的 transaction 窗口：这段时间内的变化不算“文本操作”
  let restoring = false

  // —— L2 撤销体系收尾（2026-10-21）——
  // 两套栈来源不同：自定义快照栈（结构操作，一步原子回退）vs Tiptap history（文字编辑，逐次）。
  // 问题是结构操作的一串事务也会进 Tiptap history（实测一次拖拽 = 7 条事件），
  // 于是"结构 + 文字"混着来时，Ctrl+Z 会撤到结构操作的半步上（看不出变化）。
  // 对策两条腿：
  //   ① 结构操作（含 store.undo/redo 的 setContent）dispatch 时打 addToHistory:false → 不进 Tiptap history；
  //   ② 记 textSteps = "自上次结构操作以来记录的真·文字步数"；结构操作清零 →
  //      KeyboardShortcuts 只在 textSteps>0 时才用 Tiptap 撤销，保证永远不会跨越结构边界去撤文字
  //      （否则文档已在 history 之外被改，旧 step 位置对不上会抛 TransformError）。
  let structuralDepth = 0
  let textSteps = 0
  // Tiptap 撤销/重做自身产生的 docChanged：不计入 textSteps（否则撤一次又 +1，永远撤不完）
  let countPaused = false
  function isStructural() { return structuralDepth > 0 }
  /** 结构操作（同步执行）期间屏蔽 history，用完自动解除 */
  function beginStructural() {
    structuralDepth++
    Promise.resolve().then(() => { structuralDepth = Math.max(0, structuralDepth - 1) })
  }
  /**
   * B6（休整批B，DSH P1-5）：显式结构边界收尾。
   * 微任务自动降级保留（兼容未配对的旧调用方），但调用方若在 beginStructural 后
   * await 再 dispatch，深度已降为 0 → 事务进 history 且未打标（installHistoryGuard
   * 的同步假设被破坏）。需要跨 await 的结构操作必须显式 endStructural() 收尾。
   * 多退少补不会变负（Math.max(0, …)）。
   */
  function endStructural() {
    structuralDepth = Math.max(0, structuralDepth - 1)
  }
  function textStepCount() { return textSteps }
  function pauseTextCounting() { countPaused = true }
  function resumeTextCounting() { countPaused = false }
  function consumeTextStep() { textSteps = Math.max(0, textSteps - 1); countPaused = false }
  function addTextStep() { textSteps++; countPaused = false }

  /**
   * 清空撤销双栈 + 文字步计数（切文章 / 新建 / 清空时调用）。
   *
   * 会审补（2026-10-25）：B5 只在 setHtml 里 resetCoalesce —— 自定义栈是闭包变量、**跨文章存活**。
   * 于是"打开 A 改两下 → 打开 B → Ctrl+Z"会把 **A 的整页 HTML 灌回 B**（再保存就覆盖 B），
   * 正是 B5 注释里说要杜绝却没堵上的洞。这里把两个栈清空、计数归零，并把"最近操作"
   * 打成积木操作 —— 切换后的第一下 Ctrl+Z 落到（空）自定义栈上安全返回 false，
   * 不会再去 Tiptap history 里翻上一篇的旧步。
   */
  function clearHistory() {
    undoStack.value = []
    redoStack.value = []
    resetCoalesce()
    textSteps = 0
    restoring = false
    countPaused = false
    lastBlockOpAt = Date.now()
    lastTextOpAt = 0
  }

  /**
   * 文档发生变化时调用（Editor.vue 的 transaction 监听）。
   * 只有在"非结构、非撤销自身"时才算一次真·文字步 → 记进 textSteps。
   */
  function onDocChanged() {
    if (restoring) return
    if (isStructural()) return
    if (countPaused) return
    if (Date.now() < suppressTextUntil) return
    lastTextOpAt = Date.now()
    textSteps++
  }
  function markTextOp() {
    if (restoring) return
    if (Date.now() < suppressTextUntil) return
    lastTextOpAt = Date.now()
  }
  /**
   * 标记「刚发生的是积木操作」（不压快照，只改路由状态）。
   * 用途：拖拽缩放 / 嵌套传导这种「一开始压过快照、中间隔着几百毫秒才真正写文档」的操作——
   * 松手那次写入早已跑出 pushUndo 的 400ms 抑制窗口，
   * 会被 onDocChanged 当成文字步（textSteps++）→ Ctrl+Z 被路由到 Tiptap → 撤了个寂寞（第 7 批实测）。
   * 这里补一次：① 最近操作 = 积木 → Ctrl+Z 走自定义快照栈；② 后续重渲染的 DOM flush 不算文字步。
   */
  function markBlockOp() {
    lastBlockOpAt = Date.now()
    suppressTextUntil = Date.now() + 400
    textSteps = 0
  }
  /** 积木内部就地编辑（.sg-edit 黑盒 contenteditable）打字：算文本操作 */
  function markInnerTextOp() { lastTextOpAt = Date.now() }
  function getLastOpType() {
    if (!lastBlockOpAt && !lastTextOpAt) return 'text'
    return lastTextOpAt > lastBlockOpAt ? 'text' : 'block'
  }

  /**
   * 记录当前文档快照（在每次修改操作前调用）
   * @param {object} [opts]
   * @param {string} [opts.coalesceKey] 快照合并键：同一入口在 COALESCE_MS 内的连续写入**只压第一帧**
   *
   * ⚠️ 坑（2026-10-21 第 6 批实测，嵌套专项挖出）：尺寸面板手填数值时**每敲一个字符就提交一次**
   * （250ms 防抖挡不住"打字慢"——逐字符实测 w 依次 0 → 2 → 20 → 200，撤销栈涨 4 帧）。
   * 后果：填完 200 后按 Ctrl+Z 只回到 20，要按 4 次才撤干净，中间几步看着"毫无变化"。
   * 修法 = 快照合并（对应 nestedFit 规则 13「一次用户操作内的所有写入算一步撤销」）：
   * 同一个 coalesceKey + 1s 内 → 不压新帧，但**其余副作用照做**（标记操作类型、清 redo、结构边界）。
   * 换积木 / 换字段停手超过 1s → 自然分成两步。
   */
  const COALESCE_MS = 1000
  let coalesceKey = null
  let coalesceAt = 0
  function resetCoalesce() { coalesceKey = null; coalesceAt = 0 }

  function pushUndo(opts = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return
    const html = ed.getHTML()
    const rawKey = opts && opts.coalesceKey ? opts.coalesceKey : null
    // B5（休整批B，DSH P1-3）：key 拼上当前选中积木身份——跨积木切换天然隔离
    // （原来跨积木同 key 在 1s 内会并入一帧；跨文章时 path/pos 同时为 null，
    //  String(null)="null" 与上篇相等 → 跨文章首写可能并入上一篇的帧 → 撤销串文章）
    const pathKey = (activeSectionPath.value && activeSectionPath.value.length)
      ? activeSectionPath.value.join('.')
      : (activeSectionPos.value !== null ? 'pos:' + activeSectionPos.value : 'root')
    const key = rawKey ? `${rawKey}|blk:${pathKey}` : null
    const now = Date.now()
    // B2（休整批B，DSH P0-4）：值与栈顶相同 → 不压新帧，但必须先刷新合并窗口。
    // 原写法在这里直接 return，coalesceKey/coalesceAt 不刷新——同一次用户操作里
    // "值未变"的写入（SizePanel 的 changed 判定 / noWrite 分支）会把 1s 窗口拖过界，
    // 下次真实写入压出第二帧 → Ctrl+Z 要按两次。
    if (undoStack.value.length && undoStack.value[undoStack.value.length - 1] === html) {
      if (key) { coalesceKey = key; coalesceAt = now }
      return
    }
    const merged = !!(key && key === coalesceKey && now - coalesceAt < COALESCE_MS)
    if (!merged) {
      undoStack.value.push(html)
      if (undoStack.value.length > UNDO_LIMIT) undoStack.value.shift()
    }
    coalesceKey = key
    coalesceAt = now
    redoStack.value = []
    lastBlockOpAt = Date.now()
    suppressTextUntil = Date.now() + 400 // 本次操作及其后续 dispatch 不当作文本输入
    // L2：结构操作 → ① 它后续 dispatch 的事务不进 Tiptap history；② Tiptap 里旧的文字步作废
    beginStructural()
    textSteps = 0
  }

  // 撤销：当前态 → redo 栈，恢复上一步
  // ⚠️ 坑（2026-10-21 第 5 批实测）：栈里可能有"和当前文档一模一样"的帧
  // （例：「全部恢复自适应」一次调了 setActiveSectionBox + setActiveSectionCorner → 压了 2 帧，
  //   第 2 帧就是清空后的当前态）。弹到这种帧 = Ctrl+Z 按下"毫无变化"，用户以为是撤销坏了。
  // → 一路往下弹，直到找到一帧跟当前文档真的不同。
  function undo() {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    const cur = ed.getHTML()
    // B4（休整批B，DSH P1-4）：先扫描定位目标帧再裁剪。
    // 原写法边 pop 边找：中途弹出的"与 cur 相同"帧直接丢弃，若整栈皆为 cur 副本，
    // 弹空后才 return false —— 栈被清空，此后 Ctrl+Z 永久失效。
    let idx = -1
    for (let i = undoStack.value.length - 1; i >= 0; i--) {
      if (undoStack.value[i] !== cur) { idx = i; break }
    }
    if (idx === -1) return false
    const prev = undoStack.value[idx]
    undoStack.value.splice(idx + 1) // 丢掉 idx 之上的 cur 副本（与当前态相同，进 redo 无意义）
    undoStack.value.pop()           // 移除目标帧本体
    redoStack.value.push(cur)
    // 撤销前记下滚动位置：setContent 整页替换会把滚动容器清空 → scrollTop 被钳到 0，
    // clearSelection()→focus() 又把文档开头滚进视图 —— 用户「撤销后回到画布最初始的地方」的根因。
    const scrollSnap = captureScroll(ed.view && ed.view.dom)
    // restoring：setContent 产生的 transaction 不算“文本操作”，否则下一次 Ctrl+Z 会被路由到 Tiptap（看着像无效）
    restoring = true
    suppressTextUntil = Date.now() + 400
    // L2：整页替换也不进 Tiptap history（否则 Tiptap 撤销会把"结构回退"再撤掉一次）
    structuralDepth++
    ed.commands.setContent(prev, false)
    structuralDepth = Math.max(0, structuralDepth - 1)
    textSteps = 0
    clearSelection()
    // 选中被清掉了，但蓝框是 DOM 层的东西，没人通知它就停在撤销前的位置
    // （用户看到的："撤一步，框还在那儿、还错位了"）。发个事件让 Editor 收起来。
    try { document.dispatchEvent(new CustomEvent('sg:hide-overlays')) } catch {}
    // 面板（变换/尺寸）靠 boxRevision 感知"文档被别的途径改了"；撤销走的是 setContent，
    // path/pos 常常一模一样 → 不 bump 的话面板停在撤销前的值（用户点「流式」看着没反应）。
    boxRevision.value++
    restoreScroll(scrollSnap)
    lastBlockOpAt = Date.now() // 连按 Ctrl+Z 继续走积木栈
    setTimeout(() => { restoring = false }, 0)
    log('UNDO', { len: prev.length })
    return true
  }

  // 重做：恢复 redo 栈顶（B4：与 undo 同样先扫描定位再裁剪，防弹空栈）
  function redo() {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    const cur = ed.getHTML()
    let idx = -1
    for (let i = redoStack.value.length - 1; i >= 0; i--) {
      if (redoStack.value[i] !== cur) { idx = i; break }
    }
    if (idx === -1) return false
    const next = redoStack.value[idx]
    redoStack.value.splice(idx + 1)
    redoStack.value.pop()
    undoStack.value.push(cur)
    const scrollSnap = captureScroll(ed.view && ed.view.dom)   // 与 undo 同因：setContent 会跳回顶部
    restoring = true
    suppressTextUntil = Date.now() + 400
    structuralDepth++
    ed.commands.setContent(next, false)
    structuralDepth = Math.max(0, structuralDepth - 1)
    textSteps = 0
    clearSelection()
    // 选中被清掉了，但蓝框是 DOM 层的东西，没人通知它就停在撤销前的位置
    // （用户看到的："撤一步，框还在那儿、还错位了"）。发个事件让 Editor 收起来。
    try { document.dispatchEvent(new CustomEvent('sg:hide-overlays')) } catch {}
    // 面板（变换/尺寸）靠 boxRevision 感知"文档被别的途径改了"；撤销走的是 setContent，
    // path/pos 常常一模一样 → 不 bump 的话面板停在撤销前的值（用户点「流式」看着没反应）。
    boxRevision.value++
    restoreScroll(scrollSnap)
    lastBlockOpAt = Date.now()
    setTimeout(() => { restoring = false }, 0)
    log('REDO', { len: next.length })
    return true
  }

  function setBlockEditingUi(v) {
    blockEditing.value = !!v
  }

  function setEditor(instance) {
    editor.value = instance
    if (instance) {
      instance.on('selectionUpdate', () => {
        updateSelectedNode()
      })
    }
  }

  function updateSelectedNode() {
    if (!editor.value) { selectedNode.value = null; return }
    const { from } = editor.value.state.selection
    const doc = editor.value.state.doc
    let pos = from
    while (pos > 0) {
      const node = doc.nodeAt(pos)
      if (node && node.type.name === 'section') {
        selectedNode.value = node
        return
      }
      pos--
    }
    const resolved = doc.resolve(from)
    for (let d = resolved.depth; d > 0; d--) {
      const node = resolved.node(d)
      if (node && node.type.name === 'section') {
        selectedNode.value = node
        return
      }
    }
    selectedNode.value = null
  }

  /**
   * 获取当前选中的积木节点数据（含嵌套树）
   * 优先路径（嵌套），否则顶层 pos
   */
  function getActiveSectionData() {
    const ed = editor.value
    if (!ed) return null

    const path = activeSectionPath.value
    if (path && path.length) {
      const tree = collectSectionTree(ed)
      const node = getByPath(tree, path)
      return node ? { style: node.style, html: node.html, children: node.children, box: node.box || null, anim: node.anim || null, meta: node.meta || null } : null
    }

    if (activeSectionPos.value !== null) {
      const node = ed.state.doc.nodeAt(activeSectionPos.value)
      return node && node.type.name === 'section' ? getSectionData(node) : null
    }
    return null
  }

  /**
   * 获取当前选中的积木 style 属性
   */
  function getActiveSectionStyle() {
    const data = getActiveSectionData()
    return data ? (data.style || '') : null
  }

  /**
   * 更新当前选中的积木 style
   * B1（休整批B，DSH P0-3）：原来直接 setNodeMarkup/rebuildSections，既无 pushUndo
   * 也无 beginStructural、未清 textSteps → ① 改底色/边框颜色 Ctrl+Z 撤不掉；
   * ② 该事务进 Tiptap history 而 textSteps 未清零 → 撤销路由错乱（"撤了个寂寞"）。
   * pushUndo() 内部自带压帧 + beginStructural + textSteps 清零，一处全覆盖。
   *
   * 会审补（2026-10-25）：**必须带 coalesceKey**。ColorPanel 的颜色/滑杆是 `@input` 连续触发，
   * 不带 key 时每次 input 都压一帧（一次拖动 30-100 帧）→ UNDO_LIMIT=50 立刻把之前真实编辑
   * 的撤销点全 shift 掉（"改个颜色把历史清空了"）。key 固定，1s 窗口内合并成一次拖动。
   */
  function updateActiveSectionStyle(cssString) {
    const ed = editor.value
    if (!ed) return false
    pushUndo({ coalesceKey: 'section-style' })

    const path = activeSectionPath.value
    if (path && path.length) {
      const tree = collectSectionTree(ed)
      const node = getByPath(tree, path)
      if (!node) return false
      node.style = cssString || null
      rebuildSections(ed, tree)
      return true
    }

    const pos = activeSectionPos.value
    if (pos === null) return false
    const node = ed.state.doc.nodeAt(pos)
    if (!node) return false
    // 必须保留 html/children，否则 setNodeMarkup 会把它们重置为 default 导致嵌套丢失
    const tr = ed.state.tr
    tr.setNodeMarkup(pos, null, { ...(node.attrs || {}), style: cssString || null })
    ed.view.dispatch(tr)
    return true
  }

  /**
   * 当前选中的树路径（嵌套优先，顶层转为 [idx]）
   */
  function getActivePath() {
    const ed = editor.value
    if (!ed) return null
    if (activeSectionPath.value && activeSectionPath.value.length) {
      return [...activeSectionPath.value]
    }
    if (activeSectionPos.value !== null) {
      const tree = collectSectionTree(ed)
      const idx = tree.findIndex(t => t.pos === activeSectionPos.value)
      if (idx >= 0) return [idx]
    }
    return null
  }

  /**
   * 判断 target 是否是 source 自身或其后代（禁止把父拖进子）
   */
  function isSelfOrDescendant(sourcePath, targetPath) {
    if (targetPath.length < sourcePath.length) return false
    for (let i = 0; i < sourcePath.length; i++) {
      if (sourcePath[i] !== targetPath[i]) return false
    }
    return true
  }

  /**
   * 移动积木（路径版）：sourcePath → 目标节点（targetPath）前/后/内部
   * 用对象引用定位目标，避免移除源后路径偏移；路径在拖拽期间稳定，不依赖会失效的 uid
   */
  function moveBlockByPath(sourcePath, targetPath, opts = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    if (!sourcePath || !targetPath) return false
    if (isSelfOrDescendant(sourcePath, targetPath)) return false

    const tree = collectSectionTree(ed)
    const src = getByPath(tree, sourcePath)
    const target = getByPath(tree, targetPath)
    if (!src || !target) return false

    // 入撤销栈（对齐 box/anim/插入/编辑提交的既有惯例）：
    // 拖拽 = 删源 + 插入 + setNodeMarkup 重建 + 清理空段落 一串事务，
    // Tiptap history 会把它拆成多步——路由到 Tiptap 时一步 Ctrl+Z 只撤掉最后一个事务
    // （实测 2026-10-21：拖完按 Ctrl+Z 毫无反应，诊断探针 D1）。
    // 自定义栈是整页 HTML 快照，一步原子回退；调用方已自行 pushUndo 时传 noUndo。
    if (!opts || !opts.noUndo) pushUndo()

    // asChild 完全由拖拽位置决定（右半=嵌套/父内调整，左半=同级），所见即所得：
    // - 源在目标内部 + 右半 → 父内调整（children 顶部/底部）
    // - 源在目标内部 + 左半 → 同级（移出到目标层级）
    // - 目标顶层行 + 左半 → 移到顶层；右半 → 嵌套回目标

    // 移除源（记录父数组与索引）
    // 顶层源：必须真删 PM 节点（否则文档里残留 → 看起来像复制）；嵌套源：改 children 即可
    const srcParentPath = sourcePath.slice(0, -1)
    let srcTopPos = null
    if (srcParentPath.length === 0) {
      srcTopPos = typeof src.pos === 'number' ? src.pos : null
      tree.splice(sourcePath[0], 1)
    } else {
      const srcParent = getByPath(tree, srcParentPath)
      const srcArr = srcParent ? srcParent.children : tree
      srcArr.splice(sourcePath[sourcePath.length - 1], 1)
    }

    // 移除后目标路径可能偏移，用对象引用重新定位
    const newTargetPath = findPathByRef(tree, target)
    if (!newTargetPath) {
      if (srcTopPos !== null) deleteTopLevel(ed, srcTopPos)
      rebuildSections(ed, tree)
      return false
    }

    const insertedPath = insertAtPath(tree, newTargetPath, opts, src)

    // 源最终在顶层：必须保证 PM 文档顶层有对应节点（否则 rebuildSections 按顶层节点数对应会错位覆盖/吞内容）
    if (insertedPath.length === 1) {
      // 顶层源：先删掉原来的 PM 节点（残留）
      if (srcTopPos !== null) deleteTopLevel(ed, srcTopPos)
      // 在 insertedPath[0] 位置插入新的顶层 section 节点
      const schema = ed.state.schema
      const newNode = schema.nodes.section.create({
        style: src.style,
        html: src.html,
        children: JSON.stringify(src.children || []),
        box: src.box ? JSON.stringify(src.box) : null,
      })
      const positions = []
      ed.state.doc.descendants((node, pos) => {
        if (node.type.name === 'section') { positions.push(pos); return false }
        return true
      })
      const insertPos = positions[insertedPath[0]] !== undefined ? positions[insertedPath[0]] : ed.state.doc.content.size
      ed.commands.insertContentAt(insertPos, newNode)
    } else if (srcTopPos !== null) {
      // 顶层源移入嵌套：删掉源 PM 节点
      deleteTopLevel(ed, srcTopPos)
    }
    rebuildSections(ed, tree)
    // 移出/移动后立即清理空段落（避免编辑器里出现多余空行）
    const cleaned = cleanupEmptyParagraphs(ed)
    if (cleaned > 0) log('CLEANUP_EMPTY_PARAS', { removed: cleaned, source: 'move' })

    clampNestedWidthToParent(insertedPath)
    // 更新选中到新位置
    activeSectionPath.value = insertedPath
    const top = collectSectionTree(ed)
    const topItem = getByPath(top, [insertedPath[0]])
    if (topItem && typeof topItem.pos === 'number') {
      activeSectionPos.value = topItem.pos
    }
    // ⚠️ 必须顺手重锚 DOM（随机拖拽实测，第 40 批）：
    // `rebuildSections` 之后 Vue 会**复用** section 元素（patch 而不是重建），
    // 旧的 activeSectionDom 仍然 connected，但它此刻代表的已经是"占了这个位置的**另一块**"
    // → 蓝框/手柄画在别的积木上（用户看到的："拖完这块，框还留在原来那块"）。
    // 只改 path/pos 不够，因为 updateOverlayOnScroll 优先用 activeSectionDom。
    reanchorSelection()
    return true
  }

  /**
   * 在指定积木前/后插入空积木（空行占位，双击编辑填内容）——秀米式前插/后插空行
   */
  /**
   * 在指定积木的**前/后**插入一个新积木（内容可指定）
   *
   * 这是"锚点插入"的地基（P1-1）：以前只有写死内容的空行版本，只能从图层行触发；
   * 现在参数化后，工具条、画布插入点、组件库都能往"某个积木的前/后"精确插。
   *
   * 顶层插入必须真的创建 PM 节点（否则 rebuildSections 按顶层数量对齐时会错位吞内容），
   * 嵌套插入只需改父级的 children 数组。
   */
  function insertBlockByPath(data, path, { before = true, noUndo = false } = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return null
    if (!path || !path.length) return null
    if (!data) return null
    if (!noUndo) pushUndo()   // 与拖拽/删除/＋上＋下 口径统一：一步一快照

    const tree = collectSectionTree(ed)
    const item = { style: data.style || null, html: data.html || '', children: Array.isArray(data.children) ? data.children : [] }
    if (data.anim) item.anim = data.anim
    if (data.box) item.box = data.box

    const insertedPath = insertAtPath(tree, path, { asChild: false, before }, item)
    if (!insertedPath || !insertedPath.length) return null

    // 顶层：PM 文档需要真正的节点
    if (insertedPath.length === 1) {
      const schema = ed.state.schema
      const newNode = schema.nodes.section.create({
        style: item.style,
        html: item.html,
        children: JSON.stringify(item.children || []),
        box: item.box ? JSON.stringify(item.box) : null,
        anim: item.anim ? JSON.stringify(item.anim) : null,
      })
      const positions = []
      ed.state.doc.descendants((node, pos) => {
        if (node.type.name === 'section') { positions.push(pos); return false }
        return true
      })
      const insertPos = positions[insertedPath[0]] !== undefined ? positions[insertedPath[0]] : ed.state.doc.content.size
      ed.commands.insertContentAt(insertPos, newNode)
    }
    rebuildSections(ed, tree)
    // insertContentAt 顶层插入会残留 PM 空段落（非积木空行）——立即清理（与 moveBlockByPath 一致）
    const cleaned = cleanupEmptyParagraphs(ed)
    if (cleaned > 0) log('CLEANUP_EMPTY_PARAS', { removed: cleaned, source: 'insertAt' })

    clampNestedWidthToParent(insertedPath)
    // 选中新积木（插入完能立刻接着操作，P1-5）
    activeSectionPath.value = insertedPath.length > 1 ? insertedPath : null
    const top = collectSectionTree(ed)
    const topItem = getByPath(top, [insertedPath[0]])
    if (topItem && typeof topItem.pos === 'number') activeSectionPos.value = topItem.pos
    afterInsertContinuity(ed, insertedPath, item)
    log('INSERT_BLOCK_AT', { at: path.join('.'), before, path: insertedPath.join('.') })
    return insertedPath
  }

  /**
   * P1-5 插入后的连续性：滚到可见 + 文字类直接进入可输入态。
   *
   * 秀米式"插完接着写"的落点：所有插入（组件库 / ＋空行 / 画布 +）都从
   * insertBlockByPath 走，所以收口在这里，每个入口自动获益。
   * 文字类判定（children 空 + 无 img/嵌套 section/svg + 纯文本不长）才自动进编辑态——
   * 复杂组件（两栏/卡片/画板）自动进黑盒反而看不懂，只选中就好。
   */
  function afterInsertContinuity(ed, insertedPath, item) {
    // 找到新积木的 DOM：顶层用 PM nodeDOM；嵌套用 data-sg-path（相对路径，pitfalls 见 serializeSectionDataWithPath）
    let domEl = null
    try {
      const tree2 = collectSectionTree(ed)
      const topIt = getByPath(tree2, [insertedPath[0]])
      if (topIt && typeof topIt.pos === 'number') {
        const d = ed.view.nodeDOM(topIt.pos)
        domEl = d && d.tagName === 'SECTION' ? d : (d && d.closest ? d.closest('section') : null)
      }
      if (domEl && insertedPath.length > 1) {
        const rel = insertedPath.slice(1).join('.')
        const inner = domEl.querySelector('[data-sg-path="' + rel + '"]')
        if (inner) domEl = inner.tagName === 'SECTION' ? inner : (inner.closest ? inner.closest('section') : inner)
      }
    } catch {}
    if (!domEl || !document.body.contains(domEl)) return
    // P1-5 连续性增强：插入即"选中"——把新积木 DOM 交给 store，蓝框与属性面板立刻跟上。
    // 顶层容器插入后 activeSectionPos 有值但 activeSectionDom 为空 → propsContext 判成 'none'、
    // 蓝框不显示，用户看不到"刚插的这块"、还得再点一下（也会连带"容器插完不能立即旋转"）。
    activeSectionDom.value = domEl
    // nearest：已在视野内就不动（不跳到屏幕中央）
    try { domEl.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) } catch {}

    // 文字类 → 直接进可输入态（复用 SectionNodeView 的 enterEdit：派发 dblclick 走它自己的入口，
    // 不绕过它内部的编辑框挂载/选区/抢焦逻辑）
    if (!_isTypableText(item)) return
    setTimeout(() => {
      try {
        if (!document.body.contains(domEl)) return
        domEl.dispatchEvent(new MouseEvent('dblclick', { bubbles: true, cancelable: true, view: window }))
      } catch {}
    }, 60)   // 等 Vue NodeView 挂完（insertContentAt 后 NodeView 是异步渲染的）
  }

  /** 文字类积木判定（自动进编辑态的门槛） */
  function _isTypableText(item) {
    if (!item) return false
    if (Array.isArray(item.children) && item.children.length) return false
    const html = typeof item.html === 'string' ? item.html : ''
    if (!html) return false
    if (/<(img|section|svg|iframe|video|canvas)\b/i.test(html)) return false
    const text = html.replace(/<[^>]+>/g, '').trim()
    return text.length > 0 && text.length <= 120
  }

  /** 空行（图层行 ＋上/＋下、工具条 ＋空行 共用） */
  const EMPTY_BLOCK_DATA = {
    style: 'margin:12px 0;',
    html: '<p style="min-height:20px;color:#bbb;">空行</p>',
    children: [],
  }

  function insertEmptyBlockByPath(path, { before = true, noUndo = false } = {}) {
    const ok = insertBlockByPath(EMPTY_BLOCK_DATA, path, { before, noUndo })
    if (ok) log('INSERT_EMPTY_BLOCK', { at: path.join('.'), before })
    return !!ok
  }

  /**
   * 获取当前选中积木的动画配置，无则 null
   */
  function getActiveSectionAnim() {
    const data = getActiveSectionData()
    return data ? (data.anim || null) : null
  }

  /**
   * 设置/清除当前选中积木的动画（anim=null 清除）。顶层走 setNodeMarkup 保留 attrs，嵌套走树重建
   */
  function setActiveSectionAnim(anim) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    const path = getActivePath()
    if (!path) return false
    pushUndo()
    const tree = collectSectionTree(ed)
    const node = getByPath(tree, path)
    if (!node) return false
    node.anim = anim && typeof anim === 'object' && Object.keys(anim).length ? anim : null
    // anim 改了 → 文档变了，但 path/pos 没变。右边「动画」面板（和尺寸/变换面板一样）
    // 靠 revision 感知"文档被别的途径改了"，不 bump 就会停在旧 anim 上 ——
    // 表现为"给画板套了张板子，动画面板还显示选择列表，点移除直接把画板清空"（第 59 批 F4）。
    boxRevision.value++
    if (path.length === 1) {
      const pos = typeof node.pos === 'number' ? node.pos : null
      if (pos === null) return false
      const pmNode = ed.state.doc.nodeAt(pos)
      if (!pmNode) return false
      const tr = ed.state.tr
      tr.setNodeMarkup(pos, null, { ...(pmNode.attrs || {}), anim: node.anim ? JSON.stringify(node.anim) : null })
      ed.view.dispatch(tr)
      return true
    }
    rebuildSections(ed, tree)
    return true
  }

  /**
   * 清除当前选中积木的动画
   */
  function clearActiveSectionAnim() {
    return setActiveSectionAnim(null)
  }

  /**
   * 获取当前选中积木的 box（尺寸锁定），无则 null
   */
  function getActiveSectionBox() {
    const data = getActiveSectionData()
    return data ? (data.box || null) : null
  }

  /**
   * 设置当前选中积木的 box（合并 patch；空值字段清除）。顶层走 setNodeMarkup，嵌套走树重建
   */
  function setActiveSectionBox(patch = {}, opts = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    const path = getActivePath()
    if (!path) return false
    // 画布上连续拖拽缩放：调用方先 pushUndo 一次，后续传 noUndo
    if (!opts || !opts.noUndo) pushUndo({ coalesceKey: opts && opts.coalesceKey })
    return applyBoxAtPath(path, patch, opts)
  }

  /** 按路径设置 box（嵌套自适应传导用：需要改“任意一层”，不只是选中层） */
  function setBoxByPath(path, patch = {}, opts = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    if (!path || !path.length) return false
    if (!opts || !opts.noUndo) pushUndo({ coalesceKey: opts && opts.coalesceKey })
    return applyBoxAtPath(path, patch, opts)
  }

  /**
   * 「写完 box 之后」的重排后钩子（第 39 批 · B13 收尾）。
   *
   * 为什么需要：`fitTfHeights()`（外壳高度自适应 / `--sg-dy` 垂直补偿）住在 Editor.vue 的
   * onCreate 闭包里，以前只在**选中/滚动/缩放拖拽**时跑。于是"在属性面板把角度改成 30°"
   * 这条最常见的路径**根本不会触发它** → 外壳还是没转时的高度、补偿是 0，
   * 要等用户下次点一下画布才突然长高/下移（看着像"转完没反应，点一下才动"）。
   * 探针里也踩到过：旋转后量一次、改父容器宽度再量一次，中间那 8px 位移就是这一下补上的。
   *
   * 用 rAF 排一帧：写 box 引发的重渲染是异步的（rebuildSections / v-html 重刷），
   * 同步量到的是改之前的矩形。
   */
  const afterBoxWriteHooks = new Set()
  function onAfterBoxWrite(fn) {
    if (typeof fn !== 'function') return () => {}
    afterBoxWriteHooks.add(fn)
    return () => afterBoxWriteHooks.delete(fn)
  }
  /**
   * 嵌进容器后"装不下"收口（用户 2026-11-03：
   * 「我的卡片是手动设置的长和宽，嵌套进两栏布局里它会超出布局外面，没有按最大长度走」）。
   *
   * 为什么必须在插入/移入时收：块写了 box.w 就变成 `flex:0 0 W`（不可压缩），
   * 420 的卡片进 420 宽的栏 → 两栏都得 420 → 整个布局被顶到纸外，而它自己还"合法"。
   * 收口逻辑：等一帧让 DOM 落定 → 量父容器的内容宽 → 超了就把 box.w 压到内容宽，
   * 并在日志里留痕（不静默改数据，`NEST_W_CLAMPED` 可查）。
   * 只处理**嵌进容器**的情况；顶层块不参与（顶层宽度由它自己和纸宽决定）。
   */
  function clampNestedWidthToParent(path) {
    if (!path || path.length < 2) return
    const ed = editor.value
    if (!ed || ed.isDestroyed) return
    // 交给 nestedFit 的传导（第 44 批）：
    //   · 父容器**手填过宽** → 规则 1 让父跟着长（老口径，R6/R11 靠它）
    //   · 父容器**宽度由 flex/grid 分配**（两栏布局的列）→ 父没有权力长，缩内层（用户要的"按最大长度走"）
    // 以前这里只有一句"父 clientWidth 比子小就压成父宽"，遇到被撑大的父量到的是被撑大后的值 → 等于没夹。
    // ⚠️ 必须把 `editor` 一起递过去：clampNested 第一句就是 `store.editor`，
    // 少这一项会静默 return 0（它不报错，只是"什么也没做"——第一次接的时候踩了）。
    const api = {
      editor: ed,
      getBoxByPath,
      setBoxByPath,
      resolveDomByPathExact,
      resolveSectionDomByPath,
      markBlockOp,
      reanchorSelection,
    }
    const run = () => {
      // B17：插入/移入带进来的"手填超宽"也要按纸宽收口。
      // 只走 clampNested 是不够的：父容器若是自适应（没有 box.w），规则 1/3 都不会动，
      // 于是 880 的块就原样留在 604 的纸上（`nested_overflow` N4 实测）。
      try { clampToPaper(api, (k, v) => log(k, v), { path }) } catch {}
      try { clampNested(api, (k, v) => log(k, v), { path }) } catch {}
    }
    // 两趟：插入/移入引发的重渲染是异步的，第一趟压完宽度，第二趟校验收敛（值没变就是 0）
    requestAnimationFrame(() => { run(); requestAnimationFrame(run) })
  }

  function notifyBoxWrite(path) {
    const p = Array.isArray(path) ? [...path] : null
    scheduleChildFit(p)
    if (!afterBoxWriteHooks.size) return
    requestAnimationFrame(() => {
      for (const fn of afterBoxWriteHooks) {
        try { fn(p) } catch {}
      }
    })
  }

  // 「向下收口」排队（第 44 批）：容器被拖窄/改小之后，把里面手填过宽的子块一起收进来。
  // 防重入：收口本身会写 box → 又会触发 notifyBoxWrite → 不设闸就会无限套娃。
  const childFitQueue = new Set()
  let childFitRunning = false
  function scheduleChildFit(path) {
    if (!path || !path.length) return
    const key = path.join('.')
    if (childFitQueue.has(key)) return
    childFitQueue.add(key)
    requestAnimationFrame(() => {
      childFitQueue.delete(key)
      if (childFitRunning) return
      childFitRunning = true
      try {
        // B17（用户 2026-11-04 拍板：超纸自动缩回）：先把**这一块自己**收到纸宽内，
        // 再往子块收 —— 顺序反了会"子块已经收好、父块还超纸"，还得再多跑一趟。
        try {
          clampToPaper({
            editor: editor.value,
            getBoxByPath,
            setBoxByPath,
            resolveDomByPathExact,
          }, (k, v) => log(k, v), { path })
        } catch {}
        clampChildrenWidths({
          editor: editor.value,
          getBoxByPath,
          setBoxByPath,
          resolveDomByPathExact,
          markBlockOp,
        }, (k, v) => log(k, v), { path })
      } catch {} finally { childFitRunning = false }
    })
  }

  /** 真正写 box 的共同实现：顶层 setNodeMarkup / 嵌套重建树 */
  function applyBoxAtPath(path, patch, opts = {}) {
    const ed = editor.value
    const tree = collectSectionTree(ed)
    const node = getByPath(tree, path)
    if (!node) return false
    const next = { ...(node.box || {}), ...(patch || {}) }
    Object.keys(next).forEach(k => {
      if (next[k] === null || next[k] === undefined || next[k] === '') delete next[k]
    })
    // ⚠️ 第 48 批（2026-11-08）：用户显式点「自动」时保留空对象 `{}`，不要退化成 null。
    // 用户复报：「旋转 30° → 转回 0° → 再点宽度=自动，完全没用」。
    // 根因：box 变 null 后 SectionNodeView 根本不跑 boxToCss（parseBox(null) = null）→
    // 「宽度自动 = flex:1 1 0% 撑满」这条声明发不出去；面板上却显示"自动"，
    // 再点一次也没有任何变化（值本来就是 null、diff 为空）→ 用户看到的是"点了没用"。
    // 空对象语义与 null 一样（无任何显式约束），但能让渲染链走到"自动 = 撑满"这条分支。
    // 只给显式动作开放（keepEmptyBox）——旋转归零这类"撤销回原样"仍回到 null，
    // 否则一个原本贴着内容的块转一圈回来会突然被撑满，属于意外改版式。
    // 例外：本来就是 `{}`（用户已经把它设成"自动=撑满"）→ 转一圈回来还是 `{}`，
    // 别把用户刚设好的自动宽弄丢。
    const wasEmptyObj = !!node.box && typeof node.box === 'object' && Object.keys(node.box).length === 0
    node.box = Object.keys(next).length ? next : ((opts && opts.keepEmptyBox) || wasEmptyObj ? {} : null)
    boxRevision.value++
    // 写 box 一律是结构操作：① 事务不进 Tiptap history；② 引发的 docChanged 不计文字步
    // （否则"拖拽松手才写文档"这种晚到的写入会被算成文字步 → Ctrl+Z 被路由到 Tiptap → 撤不掉）
    beginStructural()
    if (path.length === 1) {
      const pos = typeof node.pos === 'number' ? node.pos : null
      if (pos === null) return false
      const pmNode = ed.state.doc.nodeAt(pos)
      if (!pmNode) return false
      const tr = ed.state.tr
      tr.setNodeMarkup(pos, null, { ...(pmNode.attrs || {}), box: node.box ? JSON.stringify(node.box) : null })
      ed.view.dispatch(tr)
      const activePath = getActivePath()
      if (activePath && activePath.join('.') === path.join('.')) reanchorSelection()
      syncBoxToDom(node.box, path)
      if (node.box && node.box.tf) scheduleTopClamp(path)
      notifyBoxWrite(path)
      return true
    }
    // 嵌套：重建整段 v-html（DOM 元素会被换新）→ 重建前把"墨迹缓存"从旧元素搬到新元素。
    // 否则旋转后新元素缓存是冷的，框会退回逆变换近似（实测 160 的图标框成 302）。
    // 仅当这条 path 正是当前选中层时才搬（传导改别的层时不能张冠李戴）。
    const oldActiveEl = activeSectionDom.value
    const wasActive = (() => { const ap = getActivePath(); return !!ap && ap.join('.') === path.join('.') })()
    rebuildSections(ed, tree)
    const activePath2 = getActivePath()
    if (activePath2 && activePath2[0] === path[0]) reanchorSelection()
    if (wasActive) transferInkCache(oldActiveEl, activeSectionDom.value)
    syncBoxToDom(node.box, path)
    if (node.box && node.box.tf) scheduleTopClamp(path)
    notifyBoxWrite(path)
    return true
  }

  /**
   * 上边界保险（用户 2026-10-31：转过/缩放过之后不许顶出页面，越界就整体下移，
   * 让"上边界"成为它的一条边）。
   *
   * 只在**带变换**的块上生效（普通积木在流里本来也顶不出去，`mt` 硬钉会跟用户抢）；
   * 左右方向由缩放时的比例回弹负责（拖宽到白板宽就顶住）。
   * 一帧后再量：写 box 引发的重渲染是异步的，同步量到的是旧矩形。
   */
  // 上边界夹取的"重试次数"（防自激：写入 → 重建 → 再量 → 再写 …）
  const topClampTries = new Map()
  function scheduleTopClamp(path) {
    const key = path.join('.')
    const n = topClampTries.get(key) || 0
    if (n >= 3) return                       // 最多连纠 3 次，之后交给人（避免无限下推）
    topClampTries.set(key, n + 1)
    setTimeout(() => { if (topClampTries.get(key) === n + 1) topClampTries.delete(key) }, 600)
    requestAnimationFrame(() => {
      try {
        const el = resolveDomByPathExact(path)
        const board = document.querySelector('.ProseMirror')
        if (!el || !board || !document.body.contains(el)) return
        const br = board.getBoundingClientRect()
        const r = el.getBoundingClientRect()
        const dy = Math.round(br.top - r.top)
        if (dy <= 1) { topClampTries.delete(key); return }
        const b = getBoxByPath(path) || {}
        if (!b.tf) return
        let patch
        if (b.mode === 'free') {
          patch = { free: { ...(b.free || {}), y: (Number(b.free && b.free.y) || 0) + dy } }
        } else {
          // ⚠️ mt 必须 ≥0 且**必须真的变了**：历史数据里有负 mt，渲染时被 `mg()` 当 0，
          // 于是"写进去 → 视觉没动 → 再写"会自激，块被无限下推（实测：整块飞出画布）。
          const mt = Math.max(0, Math.round((Number(b.mt) || 0) + dy))
          if (mt === Math.round(Number(b.mt) || 0) && mt === 0) { topClampTries.delete(key); return }
          patch = { mt }
        }
        applyBoxAtPath(path, patch)
      } catch {}
    })
  }

  /** 读任意层的 box（嵌套自适应传导用） */
  function getBoxByPath(path) {
    const ed = editor.value
    if (!ed || !path || !path.length) return null
    const tree = collectSectionTree(ed)
    const node = getByPath(tree, path)
    return node ? (node.box || null) : null
  }

  /** 写图层元数据（v3.1 D1/D2/D3：hidden/locked/name）：顶层 setNodeMarkup / 嵌套重建树 */
  function setSectionMetaByPath(path, patch = {}, opts = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    if (!path || !path.length) return false
    if (!opts || !opts.noUndo) pushUndo({ coalesceKey: opts && opts.coalesceKey })
    return applyMetaAtPath(path, patch)
  }

  function applyMetaAtPath(path, patch) {
    const ed = editor.value
    const tree = collectSectionTree(ed)
    const node = getByPath(tree, path)
    if (!node) return false
    const cur = (node.meta && typeof node.meta === 'object') ? node.meta : {}
    const next = { ...cur, ...(patch || {}) }
    Object.keys(next).forEach(k => {
      if (next[k] === null || next[k] === undefined || next[k] === '') delete next[k]
    })
    node.meta = Object.keys(next).length ? next : null
    // 图层元数据是结构操作（同 box）：不进 Tiptap history，docChanged 不计文字步
    beginStructural()
    if (path.length === 1) {
      const pos = typeof node.pos === 'number' ? node.pos : null
      if (pos === null) return false
      const pmNode = ed.state.doc.nodeAt(pos)
      if (!pmNode) return false
      const tr = ed.state.tr
      tr.setNodeMarkup(pos, null, { ...(pmNode.attrs || {}), meta: node.meta ? JSON.stringify(node.meta) : null })
      ed.view.dispatch(tr)
      return true
    }
    rebuildSections(ed, tree)
    return true
  }

  /** 按路径找选中块的 DOM（重渲染后重新定位用；嵌套的 data-sg-path 是相对路径，外层数据的是完整路径） */
  function resolveSectionDomByPath(path) {
    const ed = editor.value
    if (!ed || ed.isDestroyed || !path || !path.length) return null
    if (path.length > 1) {
      const rel = path.slice(1).join('.')
      const d = document.querySelector('.ProseMirror [data-sg-path="' + rel + '"]')
      return d ? (d.closest('section') || d) : null
    }
    const pos = activeSectionPos.value
    if (pos === null || pos === undefined) return null
    try {
      const dom = ed.view.nodeDOM(pos)
      if (dom) return dom.tagName === 'SECTION' ? dom : (dom.closest && dom.closest('section'))
    } catch {}
    return null
  }

  /**
   * 按**绝对路径**精确取 DOM：
   *   顶层用 collectSectionTree()[idx].pos → nodeDOM；嵌套用 data-sg-path 相对路径。
   * 与 resolveSectionDomByPath 的区别：后者顶层只认 activeSectionPos（用于"重锚当前选中"），
   * 不能取任意一层；drill-in 的面包屑/聚焦需要能取任意绝对路径。
   */
  function resolveDomByPathExact(path) {
    const ed = editor.value
    if (!ed || ed.isDestroyed || !path || !path.length) return null
    const tree = collectSectionTree(ed)
    const top = tree[path[0]]
    if (!top || typeof top.pos !== 'number') return null
    let el = null
    try { el = ed.view.nodeDOM(top.pos) } catch {}
    el = el && el.tagName === 'SECTION' ? el : (el && el.closest ? el.closest('section') : null)
    if (!el) return null
    if (path.length > 1) {
      const rel = path.slice(1).join('.')
      const inner = el.querySelector('[data-sg-path="' + rel + '"]')
      if (!inner) return null
      el = inner.tagName === 'SECTION' ? inner : (inner.closest ? inner.closest('section') : inner)
    }
    return el
  }

  /**
   * 重渲染（setNodeMarkup / rebuildSections）后重新锚定选中块：
   * 否则 activeSectionDom 指向已脱离的旧节点 → 蓝框、手柄、“已选中”全消失（用户报的“突然弹回去变未选中”）
   */
  function reanchorSelection() {
    const path = getActivePath()
    if (!path) return false
    const el = resolveSectionDomByPath(path)
    if (!el) return false
    activeSectionDom.value = el
    return true
  }

  /**
   * 选中外层（P2-2 / 问题⑧配套）：把当前选中积木升到它的父容器。
   * - 嵌套积木（path.length>=2）才有父级；顶层无父级，返回 false。
   * - 升到顶层容器（父 path 长度 1）→ 走顶层约定（activeSectionPath=null, activeSectionPos=pos），
   *   与画布点选顶层积木完全一致，下游代码（含 hasSelection 修复）按顶层处理。
   * - 升到嵌套容器 → 保持嵌套约定（activeSectionPath=父path）。
   * 只切选中态，不进撤销栈、不碰数据模型。
   */
  function selectParentSection() {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    const path = getActivePath()
    if (!path || path.length < 2) return false
    const parentPath = path.slice(0, -1)
    const tree = collectSectionTree(ed)
    const topNode = tree[path[0]]
    if (parentPath.length === 1) {
      const idx = parentPath[0]
      const node = tree[idx]
      if (!node || typeof node.pos !== 'number') return false
      activeSectionPath.value = null
      activeSectionPos.value = node.pos
    } else {
      activeSectionPath.value = parentPath
      activeSectionPos.value = topNode ? topNode.pos : activeSectionPos.value
    }
    reanchorSelection()
    return true
  }

  /**
   * 把 box 立即写回选中块的 DOM 属性（data-box + 合并后的 style）
   * 目的：嵌套积木的 box 是从 DOM 读的（parseSectionElement → data-box），
   * NodeView 重渲染之前若发生 DOM→data 解析，会把旧 box 写回去 → 用户看到“数值弹回去”。
   * 这里先手动同步一次，关掉那个时间窗。
   */
  function syncBoxToDom(box, path) {
    // 按路径找目标 DOM（传导可能改的不是当前选中层 → 不能只写 activeSectionDom）
    let el = null
    if (path && resolveSectionDomByPath) el = resolveSectionDomByPath(path)
    if (!el) el = activeSectionDom.value
    if (!el || !document.body.contains(el)) return
    try {
      if (box) el.setAttribute('data-box', JSON.stringify(box))
      else el.removeAttribute('data-box')
    } catch {}
  }

  /**
   * 清除当前选中积木的尺寸锁定（恢复自适应）
   */
  function clearActiveSectionBox(opts = {}) {
    return setActiveSectionBox({ w: null, h: null, minH: null, mt: null, mr: null, mb: null, ml: null, pt: null, pr: null, pb: null, pl: null, fit: null, br: null, corners: null, shadow: null, overflow: null }, opts)
  }

  /**
   * 设置当前选中积木的圆角（box.br 作用于块本身+边框跟随；块内 <img> 同步圆角——图片块的实际可见效果）
   * @param {number|null} br 圆角 px；null=清除
   * @param {boolean[]} [corners] 四角 [左上,右上,右下,左下]，默认全圆
   */
  function setActiveSectionCorner(br, corners, opts = {}) {
    const patch = { br }
    if (Array.isArray(corners)) patch.corners = corners
    setActiveSectionBox(patch, opts)
    const path = getActivePath()
    if (!path) return false
    const data = getActiveSectionData()
    if (data && data.html) {
      const newHtml = setImgRadiusInHtml(data.html, br, corners)
      if (newHtml) updateBlockByPath(path, { html: newHtml }, opts)
    }
    return true
  }

  /**
   * 按路径更新积木数据（patch: { style, html, children, box }）——占位图替换等场景用
   * 顶层走 setNodeMarkup（保留其他 attrs），嵌套走树重建
   */
  function updateBlockByPath(path, patch = {}, opts = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    if (!path || !path.length) return false
    if (!opts || !opts.noUndo) {
      pushUndo({ coalesceKey: opts && opts.coalesceKey })
    } else {
      // 会审补（2026-10-25，B8 的漏网之鱼）：noUndo 只表示"不压自定义栈"，**不代表"是文字操作"**。
      // 原来这里直接 dispatch → installHistoryGuard 因 isStructural()===false 不会打
      // addToHistory:false → 事务进了 Tiptap history，且 onDocChanged 记成文字步 →
      // 工作台画板连续同步十几帧后直接关闭，Ctrl+Z 会一帧一帧撤中间态（正是 B8 说要根除的现象）。
      // 这里补 beginStructural + textSteps 清零，与 applyBoxAtPath 同待遇。
      beginStructural()
      textSteps = 0
      suppressTextUntil = Date.now() + 400
    }
    const tree = collectSectionTree(ed)
    const node = getByPath(tree, path)
    if (!node) return false
    if ('style' in patch) node.style = patch.style
    if ('html' in patch) node.html = patch.html
    if ('children' in patch) node.children = patch.children
    if ('box' in patch) node.box = patch.box
    if ('anim' in patch) node.anim = patch.anim
    if (path.length === 1) {
      const pos = typeof node.pos === 'number' ? node.pos : null
      if (pos === null) return false
      const pmNode = ed.state.doc.nodeAt(pos)
      if (!pmNode) return false
      const tr = ed.state.tr
      // ⚠️ 第 57 批（F2）：必须 spread 原 attrs —— setNodeMarkup 整份替换，
      // 漏掉的属性会回默认值（旧实现漏了 meta → 改图片圆角/替换图片会把「隐藏/锁定」清掉）。
      tr.setNodeMarkup(pos, null, {
        ...(pmNode.attrs || {}),
        style: node.style,
        html: node.html,
        children: JSON.stringify(node.children || []),
        box: node.box ? JSON.stringify(node.box) : null,
        anim: node.anim ? JSON.stringify(node.anim) : null,
      })
      ed.view.dispatch(tr)
      return true
    }
    rebuildSections(ed, tree)
    return true
  }

  /**
   * 删除积木（路径版）：嵌套走树重建，顶层走 PM 删除
   * 防御：父路径找不到/索引越界时拒绝删除（绝不回退到顶层 splice，避免误删整个布局）
   * @param {object} [opts] opts.noUndo=true 时调用方已自行 pushUndo（如 Ctrl/X 剪切链）
   */
  function deleteBlockByPath(path, opts = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    if (!path || !path.length) return false

    if (path.length === 1) {
      const tree = collectSectionTree(ed)
      const item = getByPath(tree, path)
      if (item && typeof item.pos === 'number') {
        // 入撤销栈：删除是单事务，走 Tiptap 恰好也能撤，但口径不统一（opLog 无 UNDO、混合序列会跳步）
        if (!opts || !opts.noUndo) pushUndo()
        deleteTopLevel(ed, item.pos)
        activeSectionPath.value = null
        activeSectionPos.value = null
        return true
      }
      return false
    }

    const tree = collectSectionTree(ed)
    const parentPath = path.slice(0, -1)
    const parent = getByPath(tree, parentPath)
    // 父积木不存在（路径已失效，比如拖拽后图层未刷新）→ 拒绝删除，防误删顶层
    if (!parent) return false
    const arr = parent.children
    if (!Array.isArray(arr)) return false
    const idx = path[path.length - 1]
    if (idx < 0 || idx >= arr.length) return false
    if (!opts || !opts.noUndo) pushUndo()
    arr.splice(idx, 1)
    rebuildSections(ed, tree)
    activeSectionPath.value = null
    activeSectionPos.value = null
    return true
  }

  /**
   * 删除当前选中的积木
   */
  function deleteActiveBlock(opts = {}) {
    const path = getActivePath()
    if (!path) return false
    return deleteBlockByPath(path, opts)
  }

  /**
   * 同级移动是否可行
   */
  function canMoveAdjacent(direction) {
    const ed = editor.value
    if (!ed) return false
    const path = getActivePath()
    if (!path) return false
    const tree = collectSectionTree(ed)
    const parentPath = path.slice(0, -1)
    const parent = parentPath.length ? getByPath(tree, parentPath) : null
    const arr = parent ? parent.children : tree
    const idx = path[path.length - 1]
    const targetIdx = idx + direction
    return targetIdx >= 0 && targetIdx < arr.length
  }

  /**
   * 上下移动（同级）：嵌套走树重建；顶层走 PM tr.move（避免 attrs 错乱/残留）
   */
  /**
   * 同级上移/下移一格（方向 -1 / +1）
   *
   * ⚠️ 这个函数原来自己写了一套（顶层用 `tr.move`，嵌套改 children），但它是**死代码**，
   * 从未被 UI 调用过 —— 结果实测一接上就炸：当前 ProseMirror 版本**没有 `tr.move`**
   * （`TypeError: io.move is not a function`），而且它按 `$pos.index()` 取邻居，
   * 中间夹着空段落时会把 section 和 paragraph 对调，文档直接错乱。
   *
   * 正解：统一走 `moveBlockByPath` —— 上下文工具条的上移/下移一直用它，
   * 里面已经处理了「删源 → 在目标位置新建/插入 → 重建 attrs → 清理空段落 → 更新选中」。
   *
   * 语义：**只在本层级内交换顺序，绝不改变嵌套深度**。跨层级请用 moveOut。
   */
  function moveAdjacent(direction) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    const path = getActivePath()
    if (!path || !path.length) return false
    const tree = collectSectionTree(ed)
    const parentPath = path.slice(0, -1)
    const parentNode = parentPath.length ? getByPath(tree, parentPath) : null
    if (parentPath.length && !parentNode) return false
    const siblings = parentPath.length ? (parentNode.children || []) : tree
    const idx = path[path.length - 1]
    if (!Array.isArray(siblings) || idx < 0 || idx >= siblings.length) return false
    const targetIdx = idx + direction
    // 边界检查放在最前面：越界就什么都不做（包括不压撤销栈）
    if (targetIdx < 0 || targetIdx >= siblings.length) return false
    const toPath = [...parentPath, targetIdx]
    return moveBlockByPath(path, toPath, { asChild: false, before: direction < 0 })
  }

  /**
   * 把当前积木**移出所在容器**（升一级，放到该容器后面）
   *
   * 同样交给 moveBlockByPath：target = 父容器、asChild=false（与父同级）、before=false（排在父之后）。
   * 自己写树操作会踩 rebuildSections 的硬约束 —— 它按「PM 顶层 section 的下标」对应 tree 的下标，
   * 顶层数量不一致时会错位覆盖、吞内容（实测把 7 个节点吃成 3 个）。
   */
  function moveOut() {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    const path = getActivePath()
    if (!path || path.length < 2) return false      // 顶层没有"容器"可移出
    const parentPath = path.slice(0, -1)
    return moveBlockByPath(path, parentPath, { asChild: false, before: false })
  }

  /**
   * 内部剪贴板：本编辑器复制/剪切的积木数据（与图层树同构：路径 + 对象数据）
   * 剪切 = 摘除节点并暂存这里；粘贴 = 从这里取数据重建插入
   */
  const clipboardBlock = ref(null)
  function setClipboardBlock(data) {
    clipboardBlock.value = data
      ? { style: data.style || null, html: typeof data.html === 'string' ? data.html : '', children: Array.isArray(data.children) ? data.children : [], box: data.box || null, anim: data.anim || null }
      : null
  }
  function getClipboardBlock() {
    return clipboardBlock.value
  }

  /** 系统剪贴板双格式写入（尽力而为，失败不影响内部剪贴板） */
  async function writeSystemClipboard(html, plain) {
    try {
      if (typeof ClipboardItem !== 'undefined' && navigator.clipboard && navigator.clipboard.write) {
        const item = new ClipboardItem({
          'text/html': new Blob([html], { type: 'text/html' }),
          'text/plain': new Blob([plain || html], { type: 'text/plain' }),
        })
        await navigator.clipboard.write([item])
      } else {
        await navigator.clipboard.writeText(plain || html)
      }
      return true
    } catch {
      try {
        await navigator.clipboard.writeText(plain || html)
        return true
      } catch {
        return false
      }
    }
  }

  /**
   * 复制当前选中积木（含嵌套）：进内部剪贴板 + 双格式系统剪贴板
   */
  async function copyActiveBlock() {
    const data = getActiveSectionData()
    if (!data) return false
    setClipboardBlock(data)
    const html = serializeSectionData(data)
    writeSystemClipboard(html, extractPlainText(html))
    return true
  }

  /**
   * 剪切当前选中积木（图层树原理）：先暂存内部剪贴板，再摘除原节点（真剪切），系统剪贴板尽力写
   */
  function cutActiveBlock() {
    const data = getActiveSectionData()
    if (!data) return false
    setClipboardBlock(data)
    pushUndo() // 与 cutBlockByPath（Ctrl+X）对齐：右键菜单剪切也要能一步撤销
    const ok = deleteActiveBlock({ noUndo: true })
    if (ok) {
      const html = serializeSectionData(data)
      writeSystemClipboard(html, extractPlainText(html))
    }
    return ok
  }

  /**
   * 按路径复制积木（快捷键 Ctrl+C 用，蓝框为准）：内部剪贴板 + 双格式系统剪贴板
   */
  function copyBlockByPath(path) {
    const ed = editor.value
    if (!ed || !path || !path.length) return false
    const tree = collectSectionTree(ed)
    const node = getByPath(tree, path)
    if (!node) return false
    setClipboardBlock(node)
    const html = serializeSectionData(node)
    writeSystemClipboard(html, extractPlainText(html))
    return true
  }

  /**
   * 按路径剪切积木（快捷键 Ctrl+X 用，蓝框为准）：暂存内部剪贴板 + 摘除
   */
  function cutBlockByPath(path) {
    const ed = editor.value
    if (!ed || !path || !path.length) return false
    pushUndo()
    const tree = collectSectionTree(ed)
    const node = getByPath(tree, path)
    if (!node) return false
    setClipboardBlock(node)
    const ok = deleteBlockByPath(path)
    if (ok) {
      const html = serializeSectionData(node)
      writeSystemClipboard(html, extractPlainText(html))
    }
    return ok
  }

  /** 自定义撤销栈深度（诊断探针用：看"什么都没干"时栈有没有白白长出来） */
  function undoDepth() { return undoStack.value.length }
  /** 文字步数（诊断探针用：Tiptap history 里"自上次结构操作以来"的真·文字步数） */
  function textStepsDbg() { return textSteps }

  function clearSelection() {
    // B5（休整批B，DSH P1-3）：取消选中/关闭面板时清合并窗口——
    // 否则紧接着的首次写入可能并到上一段操作的帧里（撤销粒度错）。
    resetCoalesce()
    if (editor.value && !editor.value.isDestroyed) {
      editor.value.commands.focus()
    }
    selectedNode.value = null
    activeSectionPos.value = null
    activeSectionPath.value = null
  }

  return {
    editor, selectedNode, activeSectionPos, activeSectionPath, activeSectionDom, drillPath,
    blockEditing, setBlockEditingUi,
    setEditor, updateSelectedNode,
    getActiveSectionData, getActiveSectionStyle, updateActiveSectionStyle,
    getActiveSectionBox, setActiveSectionBox, setBoxByPath, getBoxByPath, clearActiveSectionBox,
    setSectionMetaByPath,
    resolveSectionDomByPath, resolveDomByPathExact, reanchorSelection, onAfterBoxWrite,
    setActiveSectionCorner,
    getActiveSectionAnim, setActiveSectionAnim, clearActiveSectionAnim,
    updateBlockByPath,
    getActivePath, canMoveAdjacent, selectParentSection,
    moveBlockByPath, insertBlockByPath, deleteBlockByPath, deleteActiveBlock, moveAdjacent, moveOut, copyActiveBlock, cutActiveBlock,
    copyBlockByPath, cutBlockByPath,
    setClipboardBlock, getClipboardBlock,
    insertEmptyBlockByPath,
    undo, redo, pushUndo, resetCoalesce, clearHistory, markTextOp, markInnerTextOp, markBlockOp,
    getLastOpType, boxRevision, resizeMode,
    showParentFrame, toggleParentFrame, layoutMode, toggleLayoutMode,
    clearSelection, undoDepth, textStepsDbg,
    isStructural, beginStructural, endStructural, onDocChanged, textStepCount,
    pauseTextCounting, resumeTextCounting, consumeTextStep, addTextStep,
  }
})
