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
  const redoStack = ref([])
  const UNDO_LIMIT = 50

  // 最近一次操作类型：'text'（文本输入，Ctrl+Z 走 Tiptap history）| 'block'（积木操作，走自定义栈）
  let lastOpType = 'text'
  // 积木操作 dispatch 前置 true：本次 transaction 是积木操作产生的，不标记为文本
  let suppressTextMark = false
  function markTextOp() {
    if (suppressTextMark) { suppressTextMark = false; return }
    lastOpType = 'text'
  }
  function getLastOpType() { return lastOpType }

  // 记录当前文档快照（在每次修改操作前调用）
  function pushUndo() {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return
    const html = ed.getHTML()
    if (undoStack.value.length && undoStack.value[undoStack.value.length - 1] === html) return
    undoStack.value.push(html)
    if (undoStack.value.length > UNDO_LIMIT) undoStack.value.shift()
    redoStack.value = []
    lastOpType = 'block'
    suppressTextMark = true // 本次操作即将 dispatch，transaction 回调不把它当文本输入
  }

  // 撤销：当前态 → redo 栈，恢复上一步
  function undo() {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    if (!undoStack.value.length) return false
    const prev = undoStack.value.pop()
    const cur = ed.getHTML()
    if (cur !== prev) redoStack.value.push(cur)
    ed.commands.setContent(prev)
    clearSelection()
    log('UNDO', { len: prev.length })
    return true
  }

  // 重做：恢复 redo 栈顶
  function redo() {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    if (!redoStack.value.length) return false
    const next = redoStack.value.pop()
    const cur = ed.getHTML()
    if (cur !== next) undoStack.value.push(cur)
    ed.commands.setContent(next)
    clearSelection()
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
   */
  function updateActiveSectionStyle(cssString) {
    const ed = editor.value
    if (!ed) return false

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

    // asChild 完全由拖拽位置决定（右半=嵌套/父内调整，左半=同级），所见即所得
    // - 源在目标内部 + 右半 → 父内调整（children 顶部/底部）
    // - 源在目标内部 + 左半 → 同级（移出到目标层级）
    // - 目标顶层行 + 左半 → 移到顶层；右半 → 嵌套回目标
    const tree = collectSectionTree(ed)
    const src = getByPath(tree, sourcePath)
    const target = getByPath(tree, targetPath)
    if (!src || !target) return false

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
  function insertEmptyBlockByPath(path, { before = true } = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    if (!path || !path.length) return false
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
  function setActiveSectionBox(patch = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    const path = getActivePath()
    if (!path) return false
    pushUndo()
    const tree = collectSectionTree(ed)
    const node = getByPath(tree, path)
    if (!node) return false
    const next = { ...(node.box || {}), ...(patch || {}) }
    Object.keys(next).forEach(k => {
      if (next[k] === null || next[k] === undefined || next[k] === '') delete next[k]
    })
    node.box = Object.keys(next).length ? next : null
    if (path.length === 1) {
      const pos = typeof node.pos === 'number' ? node.pos : null
      if (pos === null) return false
      const pmNode = ed.state.doc.nodeAt(pos)
      if (!pmNode) return false
      const tr = ed.state.tr
      tr.setNodeMarkup(pos, null, { ...(pmNode.attrs || {}), box: node.box ? JSON.stringify(node.box) : null })
      ed.view.dispatch(tr)
      syncBoxToDom(node.box)
      return true
    }
    rebuildSections(ed, tree)
    syncBoxToDom(node.box)
    return true
  }

  /**
   * 把 box 立即写回选中块的 DOM 属性（data-box + 合并后的 style）
   * 目的：嵌套积木的 box 是从 DOM 读的（parseSectionElement → data-box），
   * NodeView 重渲染之前若发生 DOM→data 解析，会把旧 box 写回去 → 用户看到“数值弹回去”。
   * 这里先手动同步一次，关掉那个时间窗。
   */
  function syncBoxToDom(box) {
    const el = activeSectionDom.value
    if (!el || !document.body.contains(el)) return
    try {
      if (box) el.setAttribute('data-box', JSON.stringify(box))
      else el.removeAttribute('data-box')
    } catch {}
  }

  /**
   * 清除当前选中积木的尺寸锁定（恢复自适应）
   */
  function clearActiveSectionBox() {
    return setActiveSectionBox({ w: null, h: null, minH: null, mt: null, mr: null, mb: null, ml: null, pt: null, pr: null, pb: null, pl: null, fit: null, br: null, corners: null, shadow: null, overflow: null })
  }

  /**
   * 设置当前选中积木的圆角（box.br 作用于块本身+边框跟随；块内 <img> 同步圆角——图片块的实际可见效果）
   * @param {number|null} br 圆角 px；null=清除
   * @param {boolean[]} [corners] 四角 [左上,右上,右下,左下]，默认全圆
   */
  function setActiveSectionCorner(br, corners) {
    const patch = { br }
    if (Array.isArray(corners)) patch.corners = corners
    setActiveSectionBox(patch)
    const path = getActivePath()
    if (!path) return false
    const data = getActiveSectionData()
    if (data && data.html) {
      const newHtml = setImgRadiusInHtml(data.html, br, corners)
      if (newHtml) updateBlockByPath(path, { html: newHtml })
    }
    return true
  }

  /**
   * 按路径更新积木数据（patch: { style, html, children, box }）——占位图替换等场景用
   * 顶层走 setNodeMarkup（保留其他 attrs），嵌套走树重建
   */
  function updateBlockByPath(path, patch = {}) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    if (!path || !path.length) return false
    pushUndo()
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
   */
  function deleteBlockByPath(path) {
    const ed = editor.value
    if (!ed || ed.isDestroyed) return false
    if (!path || !path.length) return false

    if (path.length === 1) {
      const tree = collectSectionTree(ed)
      const item = getByPath(tree, path)
      if (item && typeof item.pos === 'number') {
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
    arr.splice(idx, 1)
    rebuildSections(ed, tree)
    activeSectionPath.value = null
    activeSectionPos.value = null
    return true
  }

  /**
   * 删除当前选中的积木
   */
  function deleteActiveBlock() {
    const path = getActivePath()
    if (!path) return false
    return deleteBlockByPath(path)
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
    const ok = deleteActiveBlock()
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

  function clearSelection() {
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
    getActiveSectionBox, setActiveSectionBox, clearActiveSectionBox,
    setActiveSectionCorner,
    getActiveSectionAnim, setActiveSectionAnim, clearActiveSectionAnim,
    updateBlockByPath,
    getActivePath, canMoveAdjacent,
    moveBlockByPath, deleteBlockByPath, deleteActiveBlock, moveAdjacent, copyActiveBlock, cutActiveBlock,
    copyBlockByPath, cutBlockByPath,
    setClipboardBlock, getClipboardBlock,
    insertEmptyBlockByPath,
    undo, redo, pushUndo, markTextOp, getLastOpType,
    clearSelection,
  }
})
