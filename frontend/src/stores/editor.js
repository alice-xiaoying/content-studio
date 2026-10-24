import { ref, computed } from 'vue'
import { defineStore } from 'pinia'
import { log } from '../utils/opLog.js'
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
  isInside,
  cleanupEmptyParagraphs,
  setImgRadiusInHtml,
} from '../components/tiptap/sectionTree.js'

export const useEditorStore = defineStore('editor', () => {
  const editor = ref(null)
  const selectedNode = ref(null)
  const activeSectionPos = ref(null)  // 顶层积木的 PM 位置
  const activeSectionPath = ref(null) // 嵌套积木的树路径 [i0, i1, ...]（优先于 pos）
  const activeSectionDom = ref(null)  // 被选中的 section DOM 元素（Editor.vue 直接设置）
  const blockEditing = ref(false)      // 积木是否处于内部文字编辑态（UI 用：右侧面板自动切到属性）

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
    // restoring：setContent 产生的 transaction 不算“文本操作”，否则下一次 Ctrl+Z 会被路由到 Tiptap（看着像无效）
    restoring = true
    suppressTextUntil = Date.now() + 400
    // L2：整页替换也不进 Tiptap history（否则 Tiptap 撤销会把"结构回退"再撤掉一次）
    structuralDepth++
    ed.commands.setContent(prev, false)
    structuralDepth = Math.max(0, structuralDepth - 1)
    textSteps = 0
    clearSelection()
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
    restoring = true
    suppressTextUntil = Date.now() + 400
    structuralDepth++
    ed.commands.setContent(next, false)
    structuralDepth = Math.max(0, structuralDepth - 1)
    textSteps = 0
    clearSelection()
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
      return node ? { style: node.style, html: node.html, children: node.children, box: node.box || null, anim: node.anim || null } : null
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

    // 更新选中到新位置
    activeSectionPath.value = insertedPath
    const top = collectSectionTree(ed)
    const topItem = getByPath(top, [insertedPath[0]])
    if (topItem && typeof topItem.pos === 'number') {
      activeSectionPos.value = topItem.pos
    }
    return true
  }

  /**
   * 在指定积木前/后插入空积木（空行占位，双击编辑填内容）——秀米式前插/后插空行
   */
  function insertEmptyBlockByPath(path, { before = true, noUndo = false } = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    if (!path || !path.length) return false
    // 入撤销栈：＋上/＋下 与拖拽/删除同属面板积木操作，口径统一（一步一快照）
    if (!noUndo) pushUndo()
    const tree = collectSectionTree(ed)
    const empty = { style: 'margin:12px 0;', html: '<p style="min-height:20px;color:#bbb;">空行</p>', children: [] }
    const insertedPath = insertAtPath(tree, path, { asChild: false, before }, empty)
    // 顶层插入：PM 文档需要真正的节点
    if (insertedPath.length === 1) {
      const schema = ed.state.schema
      const newNode = schema.nodes.section.create({
        style: empty.style,
        html: empty.html,
        children: '[]',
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
    if (cleaned > 0) log('CLEANUP_EMPTY_PARAS', { removed: cleaned, source: 'insertEmpty' })
    // 选中新插入的空行
    activeSectionPath.value = insertedPath
    log('INSERT_EMPTY_BLOCK', { at: path.join('.'), before })
    return true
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
    return applyBoxAtPath(path, patch)
  }

  /** 按路径设置 box（嵌套自适应传导用：需要改“任意一层”，不只是选中层） */
  function setBoxByPath(path, patch = {}, opts = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    if (!path || !path.length) return false
    if (!opts || !opts.noUndo) pushUndo({ coalesceKey: opts && opts.coalesceKey })
    return applyBoxAtPath(path, patch)
  }

  /** 真正写 box 的共同实现：顶层 setNodeMarkup / 嵌套重建树 */
  function applyBoxAtPath(path, patch) {
    const ed = editor.value
    const tree = collectSectionTree(ed)
    const node = getByPath(tree, path)
    if (!node) return false
    const next = { ...(node.box || {}), ...(patch || {}) }
    Object.keys(next).forEach(k => {
      if (next[k] === null || next[k] === undefined || next[k] === '') delete next[k]
    })
    node.box = Object.keys(next).length ? next : null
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
      return true
    }
    rebuildSections(ed, tree)
    const activePath2 = getActivePath()
    if (activePath2 && activePath2[0] === path[0]) reanchorSelection()
    syncBoxToDom(node.box, path)
    return true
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
      tr.setNodeMarkup(pos, null, {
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
  function moveAdjacent(direction) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return
    const path = getActivePath()
    if (!path) return
    const tree = collectSectionTree(ed)
    const item = getByPath(tree, path)
    if (!item) return
    const parentPath = path.slice(0, -1)
    // 入撤销栈：与 moveBlockByPath 一致（顶层 tr.move / 嵌套重建都是一步一快照）。
    // 当前无 UI 触发点（死导出），但将来接入键盘/菜单时不能又踩"不可撤销"的坑。
    pushUndo()
    // 顶层：PM 级移动（tr.move 交换顺序）
    if (parentPath.length === 0) {
      const pos = item.pos
      if (typeof pos !== 'number') return
      const node = ed.state.doc.nodeAt(pos)
      if (!node) return
      const $pos = ed.state.doc.resolve(pos)
      const idx = $pos.index()
      const parent = $pos.parent
      const targetIdx = idx + direction
      if (targetIdx < 0 || targetIdx >= parent.childCount) return
      const tr = ed.state.tr
      let target
      if (direction < 0) {
        const prevNode = parent.child(targetIdx)
        target = pos - prevNode.nodeSize
      } else {
        const nextNode = parent.child(targetIdx)
        target = pos + node.nodeSize + nextNode.nodeSize
      }
      tr.move(pos, pos + node.nodeSize, target)
      ed.view.dispatch(tr)
      activeSectionPos.value = direction < 0 ? target : target - node.nodeSize
      return
    }

    // 嵌套：树操作（改 attrs.children，不涉及 PM 顺序）
    const parent = getByPath(tree, parentPath)
    const arr = parent ? parent.children : tree
    const idx = path[path.length - 1]
    const targetIdx = idx + direction
    if (targetIdx < 0 || targetIdx >= arr.length) return
    arr.splice(idx, 1)
    arr.splice(targetIdx, 0, item)
    rebuildSections(ed, tree)
    const newPath = [...parentPath, targetIdx]
    activeSectionPath.value = newPath
    const top = collectSectionTree(ed)
    const topItem = getByPath(top, [newPath[0]])
    if (topItem && typeof topItem.pos === 'number') activeSectionPos.value = topItem.pos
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
    editor, selectedNode, activeSectionPos, activeSectionPath, activeSectionDom,
    blockEditing, setBlockEditingUi,
    setEditor, updateSelectedNode,
    getActiveSectionData, getActiveSectionStyle, updateActiveSectionStyle,
    getActiveSectionBox, setActiveSectionBox, setBoxByPath, getBoxByPath, clearActiveSectionBox,
    setSectionMetaByPath,
    resolveSectionDomByPath, reanchorSelection,
    setActiveSectionCorner,
    getActiveSectionAnim, setActiveSectionAnim, clearActiveSectionAnim,
    updateBlockByPath,
    getActivePath, canMoveAdjacent,
    moveBlockByPath, deleteBlockByPath, deleteActiveBlock, moveAdjacent, copyActiveBlock, cutActiveBlock,
    copyBlockByPath, cutBlockByPath,
    setClipboardBlock, getClipboardBlock,
    insertEmptyBlockByPath,
    undo, redo, pushUndo, resetCoalesce, clearHistory, markTextOp, markInnerTextOp, markBlockOp,
    getLastOpType, boxRevision, resizeMode,
    clearSelection, undoDepth, textStepsDbg,
    isStructural, beginStructural, endStructural, onDocChanged, textStepCount,
    pauseTextCounting, resumeTextCounting, consumeTextStep, addTextStep,
  }
})
