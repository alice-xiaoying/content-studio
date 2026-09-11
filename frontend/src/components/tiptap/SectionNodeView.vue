<template>
  <node-view-wrapper
    as="section"
    class="sg-block"
    :class="{ 'sg-block-editing': editing, 'sg-block-selected': isStoreSelected, 'sg-dragging': dragging }"
    :style="nodeStyle"
    :data-box="dataBoxAttr"
    @mousedown.prevent.stop="onMouseDown"
    @mouseup="onMouseUp"
    @click="onClickAnim"
    @mouseenter="onAnimEnter"
    @mouseleave="onAnimLeave"
    @dblclick.stop="enterEdit"
  >
    <!-- 编辑模式：就地 contenteditable（atom 黑盒，PM 不会同步内部 DOM） -->
    <div
      v-if="editing"
      ref="editEl"
      class="sg-edit"
      contenteditable="true"
      :style="nodeStyle"
      @blur="saveEdit"
      @keydown.stop="onEditKey"
      @mousedown.stop
      @mouseup.stop
      @click.stop
      @dblclick.stop
      @paste.stop
      @cut.stop
      @copy.stop
      @drop.prevent.stop
      @dragstart.prevent.stop
      @input.stop
      @beforeinput.stop
    ></div>
    <!-- 显示模式：原样渲染内部 HTML + 嵌套子积木 -->
    <div v-else class="sg-view" v-html="viewHtml"></div>
  </node-view-wrapper>
</template>

<script setup>
import { ref, computed, nextTick, watch, onBeforeUnmount } from 'vue'
import { NodeViewWrapper } from '@tiptap/vue-3'
import { parseSectionFragment, serializeSectionData, serializeSectionDataWithPath, collectSectionTree, mergeBoxStyle, parseChildrenAttr, parseBox, parseAnimAttr } from './sectionTree.js'
import { animToCss, animToStyleBlock, sceneToHtml, svgboardToHtml, scratchToSvg, pptboardToHtml } from '../animPresets.js'
import { useEditorStore } from '../../stores/editor'
import { log } from '../../utils/opLog.js'
import { setBlockEditing } from '../../utils/inlineEdit.js'

defineOptions({ inheritAttrs: false })

const props = defineProps({
  node: { type: Object, required: true },
  updateAttributes: { type: Function, required: true },
  getPos: { type: Function, required: true },
  editor: { type: Object, required: true },
})

const store = useEditorStore()
const editing = ref(false)
const editEl = ref(null)
const isStoreSelected = ref(false)

// 显示模式：嵌套子积木带 data-sg-path（点击可精确选中嵌套积木）；动画 <style> 注入最前
const viewHtml = computed(() => {
  const html = typeof props.node.attrs.html === 'string' ? props.node.attrs.html : ''
  let children = []
  try {
    const raw = typeof props.node.attrs.children === 'string' ? props.node.attrs.children : '[]'
    children = JSON.parse(raw)
    if (!Array.isArray(children)) children = []
  } catch {}
  const anim = parseAnimAttr(props.node.attrs.anim)
  // 场景画板 / 积木画板 / PPT 板（多图层）：有图层时内容 = 图层渲染；空场景保留画板提示
  // 画板积木自身支持 box（固定宽高/自动宽高）：box.h 固定时内容填满外层框
  if (anim && (anim.type === 'scene' || anim.type === 'scratchboard' || anim.type === 'pptboard')) {
    // 背景：工作台选的 anim.bg 渲染进画板内容（style 已有非默认背景 = ColorPanel 改过 → 用户优先）
    const bgFromStyle = /(?:^|;)\s*background(?:-color)?\s*:\s*([^;]+)/i.exec(props.node.attrs.style || '')
    const existingBg = bgFromStyle ? bgFromStyle[1].trim() : ''
    const isDefaultBg = !existingBg || /^(#fff{1,3}|white|transparent|rgb\(\s*255\s*,\s*255\s*,\s*255\s*\))$/i.test(existingBg)
    const animBg = anim.bg ? String(anim.bg).trim() : ''
    const bg = (isDefaultBg && animBg && !/^(#fff{1,3}|white|transparent)$/i.test(animBg)) ? animBg : ''
    if (anim.layers && anim.layers.length) {
      const box = parseBox(props.node.attrs.box)
      const fitH = box && box.h ? 1 : 0
      return anim.type === 'scratchboard' ? scratchToSvg(anim, { fitHeight: fitH, bg })
        : anim.type === 'pptboard' ? pptboardToHtml(anim, { height: box && box.h ? box.h : 0, bg })
        : sceneToHtml(anim)
    }
    return (html || '<div style="padding:40px 20px;text-align:center;color:#999;">📑 空 PPT 板（双击打开工作台编辑）</div>')
  }
  // 秀米式 SVG 画板（动画层 + 内容层 + 转场）
  if (anim && anim.type === 'svgboard') {
    return svgboardToHtml(anim)
  }
  const styleBlock = animToStyleBlock(anim)
  return (styleBlock || '') + html + children.map((c, i) => serializeSectionDataWithPath(c, [i])).join('')
})

// 外层 section 的 style（含 display:flex 等布局关键样式 + 尺寸锁定 box），必须渲染到 DOM 上
// 传 children 供 box 自动垂直居中安全判定（布局容器不居中）
// 动画：auto/loop/delay 直接注入内联 animation（独立属性，微信兼容）
// ⚠️ attrs.box 是 JSON 字符串，必须先 parseBox 再 merge（漏了会导致 box 尺寸/边距不渲染）
const nodeStyle = computed(() => {
  const base = mergeBoxStyle(props.node.attrs.style, parseBox(props.node.attrs.box), {
    children: parseChildrenAttr(props.node.attrs.children),
  }) || ''
  const anim = parseAnimAttr(props.node.attrs.anim)
  const animCss = anim ? animToCss(anim) : null
  let out = base
  if (animCss) {
    // auto/loop/delay：内联 animation（独立属性，微信兼容）；click/hover 由 class 规则驱动
    if (anim.trigger !== 'click' && anim.trigger !== 'hover' && animCss.animCss) {
      out = out ? `${out};${animCss.animCss}` : animCss.animCss
    }
    // 预设附加样式（打字效果的 overflow/white-space）始终内联
    if (animCss.extraCss) {
      out = out ? `${out};${animCss.extraCss}` : animCss.extraCss
    }
  }
  return out || undefined
})

// data-box 属性：编辑器内 PS 式隐藏检测（内容超出固定高度 → 整体隐藏）需要定位固定高度积木
const dataBoxAttr = computed(() => {
  const b = parseBox(props.node.attrs.box)
  return b ? JSON.stringify(b) : undefined
})

function myPos() {
  try {
    const p = typeof props.getPos === 'function' ? props.getPos() : null
    return typeof p === 'number' ? p : null
  } catch {
    return null
  }
}

// 当前积木在文档顶层的索引（供嵌套路径拼接）
function myTopIndex() {
  const pos = myPos()
  if (pos === null) return 0
  try {
    const tree = collectSectionTree(props.editor)
    const idx = tree.findIndex(t => t.pos === pos)
    return idx >= 0 ? idx : 0
  } catch {
    return 0
  }
}

// 点击触发动画：切换 class 重播（remove → reflow → add），class 按效果名唯一化
function onClickAnim(e) {
  const anim = parseAnimAttr(props.node.attrs.anim)
  if (!anim || anim.trigger !== 'click') return
  const el = e.currentTarget
  if (!el) return
  const cls = `sg-anim-click-${anim.effect}`
  el.classList.remove(cls)
  void el.offsetWidth
  el.classList.add(cls)
  log('ANIM_CLICK', { effect: anim.effect })
}

// 悬停触发（仅编辑器内 JS；导出后公众号无 hover 语义，降级为自动播放提示）
function onAnimEnter(e) {
  const anim = parseAnimAttr(props.node.attrs.anim)
  if (!anim || anim.trigger !== 'hover') return
  e.currentTarget.classList.add(`sg-anim-hover-${anim.effect}`)
}
function onAnimLeave(e) {
  const anim = parseAnimAttr(props.node.attrs.anim)
  if (!anim || anim.trigger !== 'hover') return
  e.currentTarget.classList.remove(`sg-anim-hover-${anim.effect}`)
}

function onMouseDown(e) {
  // 长按拖拽计时（350ms）——单击/双击不受影响
  dragStartX = e.clientX
  dragStartY = e.clientY
  clearTimeout(dragTimer)
  document.removeEventListener('mouseup', onGlobalMouseUp)
  document.addEventListener('mouseup', onGlobalMouseUp) // 全局兜底：任何位置松开都取消计时
  window.removeEventListener('blur', onWindowBlur)
  window.addEventListener('blur', onWindowBlur)
  dragTimer = setTimeout(() => {
    const path = getActivePathForDrag()
    if (!path) return
    dragState = { sourcePath: path, startX: e.clientX, startY: e.clientY, moved: false }
    dragging.value = true
    window._editorDragTarget = null
    document.addEventListener('mousemove', onDragMove)
    document.addEventListener('mouseup', onDragUp)
    log('EDITOR_DRAG_START', { from: path.join('.') })
  }, 350)

  // 1) 点击到嵌套积木（v-html 里的 section 带 data-sg-path）→ 精确选中嵌套积木（所见即所得：点到哪层选哪层）
  let el = e.target
  while (el && el.tagName && el !== document.body) {
    if (el.tagName === 'SECTION') {
      const p = el.getAttribute && el.getAttribute('data-sg-path')
      if (p) {
        const rel = p.split('.').map(Number)
        const fullPath = [myTopIndex(), ...rel]
        store.activeSectionPath = fullPath
        store.activeSectionPos = myPos()
        log('BLOCK_CLICK', { path: fullPath.join('.'), nested: true })
        focusEditor()
        return
      }
      break
    }
    el = el.parentElement
  }
  // 2) 顶层积木
  const pos = myPos()
  if (pos !== null) {
    store.activeSectionPos = pos
    store.activeSectionPath = null
    log('BLOCK_CLICK', { pos, nested: false })
  }
  focusEditor()
}

// 聚焦编辑器（否则 Delete 键不生效）；scrollIntoView:false 避免点击时滚动跳转（用户报的「点大图跳到最上面」）
function focusEditor() {
  if (props.editor && !props.editor.isDestroyed) {
    try { props.editor.commands.focus(undefined, { scrollIntoView: false }) } catch {}
  }
}

// ===== 编辑器内长按拖拽（350ms 长按激活，单击/双击不受影响） =====
const dragging = ref(false)
let dragTimer = null
let dragState = null
let dragStartX = 0
let dragStartY = 0

// 全局 mouseup 兜底：无论在哪松开都取消长按计时（防止 mousedown 在积木上、mouseup 在别处/丢失 →
// 350ms 计时器残留 → 之后随便动鼠标就触发拖拽的“粘连”）
function onGlobalMouseUp() {
  clearTimeout(dragTimer)
  document.removeEventListener('mouseup', onGlobalMouseUp)
}
// window blur 兜底：窗口失焦时彻底取消拖拽（清监听，防粘连）
function onWindowBlur() {
  clearTimeout(dragTimer)
  if (dragState) {
    dragState = null
    window._editorDragTarget = null
    hideDragLine()
    document.removeEventListener('mousemove', onDragMove)
    document.removeEventListener('mouseup', onDragUp)
    dragging.value = false
  }
}
// Esc：取消进行中的拖拽（含长按计时阶段）→ 回到起点、不提交、不留撤销步
function onDragCancelKey(e) {
  if (e.key !== 'Escape' && e.key !== 'Esc') return
  if (!dragState && !dragTimer) return
  e.preventDefault()
  e.stopPropagation()
  clearTimeout(dragTimer)
  document.removeEventListener('mouseup', onGlobalMouseUp)
  document.removeEventListener('mousemove', onDragMove)
  document.removeEventListener('mouseup', onDragUp)
  window.removeEventListener('blur', onWindowBlur)
  dragState = null
  window._editorDragTarget = null
  hideDragLine()
  dragging.value = false
  log('EDITOR_DRAG_CANCEL', {})
}
window.addEventListener('keydown', onDragCancelKey, true)

// 组件卸载时清理全局监听
onBeforeUnmount(() => {
  clearTimeout(dragTimer)
  document.removeEventListener('mouseup', onGlobalMouseUp)
  document.removeEventListener('mousemove', onDragMove)
  document.removeEventListener('mouseup', onDragUp)
  window.removeEventListener('blur', onWindowBlur)
  window.removeEventListener('keydown', onDragCancelKey, true)
})

// 全局：点击编辑辅助区域（格式面板/工具栏）→ 保持积木编辑状态（mousedown capture 先于 blur，
// blur 时焦点尚未转移，只能靠这个标记判断）
if (!window._sgKeepEdit) {
  window._sgKeepEdit = false
  document.addEventListener('mousedown', (e) => {
    try {
      window._sgKeepEdit = !!(e.target && e.target.closest && e.target.closest('.rp-right, .format-panel, .format-panel-overlay, .ctx-menu, .bubble-bar, .as-panel'))
    } catch {}
  }, true)
}

// 当前积木路径（拖拽源：嵌套优先，否则顶层）
function getActivePathForDrag() {
  if (store.activeSectionPath && store.activeSectionPath.length) return [...store.activeSectionPath]
  const pos = myPos()
  if (pos !== null) return [myTopIndex()]
  return null
}

// 鼠标下的目标积木（顶层/嵌套），找不到精确命中时回退到最近的行
function findDragTarget(e) {
  const hit = document.elementFromPoint(e.clientX, e.clientY)
  if (hit && hit.closest) {
    const el = hit.closest('.ProseMirror section')
    if (el && el.closest('.ProseMirror')) {
      const t = classifyTarget(el, e)
      if (t) return t
    }
  }
  const blocks = props.editor.view.dom.querySelectorAll('.sg-block')
  let best = null, bestDist = Infinity, bestBefore = true
  blocks.forEach(el => {
    const rect = el.getBoundingClientRect()
    if (!rect || rect.width === 0) return
    const dTop = Math.abs(e.clientY - rect.top)
    const dBot = Math.abs(e.clientY - rect.bottom)
    if (dTop < bestDist) { bestDist = dTop; best = el; bestBefore = true }
    if (dBot < bestDist) { bestDist = dBot; best = el; bestBefore = false }
  })
  if (best) return classifyTarget(best, e, bestBefore)
  return null
}

function isDecorSection(el) {
  const inner = el.innerHTML || ''
  const html = inner.replace(/<section[\s>]/gi, ' ')
  const text = html.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim()
  return !text && !/img|svg/i.test(html) && !/<section[\s>]/i.test(inner)
}

function classifyTarget(el, e, forcedBefore) {
  const rect = el.getBoundingClientRect()
  if (!rect || rect.width === 0) return null
  const frac = rect.height > 0 ? (e.clientY - rect.top) / rect.height : 0.5
  const rel = el.getAttribute('data-sg-path')
  if (rel) {
    const topEl = el.closest('.sg-block')
    let topIdx = 0
    if (topEl) {
      const topPos = props.editor.view.posAtDOM(topEl, 0)
      if (topPos != null) {
        const tree = collectSectionTree(props.editor)
        const idx = tree.findIndex(t => t.pos === topPos)
        if (idx >= 0) topIdx = idx
      }
    }
    const path = [topIdx, ...rel.split('.').map(Number)]
    if (forcedBefore !== undefined) return { el, path, before: forcedBefore, asChild: false }
    if (isDecorSection(el)) return { el, path, before: frac < 0.5, asChild: false }
    return { el, path, before: frac < 0.5, asChild: true }
  }
  const pos = props.editor.view.posAtDOM(el, 0)
  if (pos == null) return null
  const tree = collectSectionTree(props.editor)
  const idx = tree.findIndex(t => t.pos === pos)
  if (idx < 0) return null
  const before = forcedBefore !== undefined ? forcedBefore : frac < 0.5
  return { el, path: [idx], before, asChild: false }
}

let dragLine = null
function ensureDragLine() {
  if (!dragLine) {
    dragLine = document.createElement('div')
    dragLine.style.cssText = 'position:fixed;z-index:99999;height:3px;background:#1a73e8;border-radius:2px;pointer-events:none;display:none;'
    document.body.appendChild(dragLine)
  }
  return dragLine
}
function updateDragLine(t) {
  const line = ensureDragLine()
  const rect = t.el.getBoundingClientRect()
  if (!rect || rect.width === 0) { hideDragLine(); return }
  let y, x, w
  if (t.asChild) {
    const inset = Math.max(8, rect.height * 0.1)
    y = t.before ? rect.top + inset : rect.bottom - inset
    x = rect.left + 10
    w = Math.max(24, rect.width - 20)
  } else {
    y = t.before ? rect.top : rect.bottom
    x = rect.left - 2
    w = Math.max(rect.width + 4, 80)
  }
  line.style.display = 'block'
  line.style.left = x + 'px'
  line.style.top = (y - 1.5) + 'px'
  line.style.width = w + 'px'
}
function hideDragLine() {
  if (dragLine) dragLine.style.display = 'none'
}

function onDragMove(e) {
  if (!dragState) return
  // 位移阈值：长按激活后需移动 > 6px 才算真正拖动（防“按住没动、之后微动”误拖/粘连）
  if (!dragState.moved) {
    if (Math.abs(e.clientX - dragState.startX) < 6 && Math.abs(e.clientY - dragState.startY) < 6) {
      hideDragLine()
      return
    }
    dragState.moved = true
  }
  const t = findDragTarget(e)
  window._editorDragTarget = t
  if (t && t.el) updateDragLine(t)
  else hideDragLine()
}

function onDragUp(e) {
  clearTimeout(dragTimer)
  document.removeEventListener('mouseup', onGlobalMouseUp)
  window.removeEventListener('blur', onWindowBlur)
  if (dragState) {
    const t = window._editorDragTarget
    let ok = false
    if (t && t.path && t.path.join('.') !== dragState.sourcePath.join('.')) {
      ok = store.moveBlockByPath(dragState.sourcePath, t.path, { asChild: !!t.asChild, before: t.before })
    }
    log('EDITOR_DRAG_END', {
      from: dragState.sourcePath.join('.'),
      to: t && t.path ? t.path.join('.') : null,
      before: t ? t.before : null,
      asChild: t ? !!t.asChild : null,
      ok,
    })
    dragState = null
    window._editorDragTarget = null
    hideDragLine()
    document.removeEventListener('mousemove', onDragMove)
    document.removeEventListener('mouseup', onDragUp)
    dragging.value = false
  }
}

// 单击结束：取消长按计时器（避免误触发拖拽）
// v2 交互（2026-09-08）：单击 = 选中积木（可拖动位置/右键/删格/属性），双击 = 进入框内编辑
// （单击选中的样式/Delete 删除/蓝框逻辑在 KeyboardShortcuts 与选中态 class 中；
//   图片块/画板块原本就单击只选中，文字块同步为同一规则）
function onMouseUp(e) {
  clearTimeout(dragTimer)
  if (!e || !e.target) return
  // 动画画板积木（scratchboard：section 内含 SVG 的 SMIL 动画）
  // ⚠️ 只用 :scope > 匹配动画直接宿主（点击画板空白不会误触发；自定义触发区由宿主 g 承载）
  let node = e.target
  let depth = 0
  while (node && node !== document.body && depth++ < 8) {
    const anims = node.querySelectorAll ? node.querySelectorAll(':scope > animateTransform, :scope > animate') : []
    if (anims.length) {
      anims.forEach(a => { try { a.beginElement() } catch {} })
      log('BOARD_ANIM_RESTART', { tag: node.tagName })
      return
    }
    node = node.parentElement
  }
}

function enterEdit() {
  if (editing.value) return
  editing.value = true
  setBlockEditing(true)
  store.setBlockEditingUi(true)
  log('EDIT_ENTER', { pos: myPos() })
  nextTick(() => {
    const el = editEl.value
    if (!el) return
    const html = typeof props.node.attrs.html === 'string' ? props.node.attrs.html : ''
    let children = []
    try {
      const raw = typeof props.node.attrs.children === 'string' ? props.node.attrs.children : '[]'
      children = JSON.parse(raw)
      if (!Array.isArray(children)) children = []
    } catch {}
    el.innerHTML = html + children.map((c, i) => serializeSectionDataWithPath(c, [i])).join('')
    // preventScroll：黑盒聚焦不滚动（否则文章底部内容一点编辑框就往上跳）
    el.focus({ preventScroll: true })
    const range = document.createRange()
    range.selectNodeContents(el)
    range.collapse(false)
    const sel = window.getSelection()
    sel.removeAllRanges()
    sel.addRange(range)
  })
}

function onEditKey(e) {
  if (e.key === 'Escape') {
    e.preventDefault()
    editing.value = false
    setBlockEditing(false)
    store.setBlockEditingUi(false)
    if (props.editor && !props.editor.isDestroyed) props.editor.commands.focus(undefined, { scrollIntoView: false })
    return
  }
  // 删除积木：光标在编辑内容末尾按 Delete / 开头按 Backspace（此时文本本就无字符可删）
  // → 退出编辑并删除整个积木（用户习惯：选中蓝框按 Delete 删积木）
  if (e.key === 'Delete' || e.key === 'Backspace') {
    const sel = window.getSelection()
    if (!sel || sel.rangeCount === 0 || !sel.isCollapsed) return
    const el = editEl.value
    if (!el) return
    const range = sel.getRangeAt(0)
    const startRange = document.createRange()
    startRange.selectNodeContents(el)
    startRange.collapse(true)
    const endRange = document.createRange()
    endRange.selectNodeContents(el)
    endRange.collapse(false)
    try {
      const atStart = range.compareBoundaryPoints(Range.START_TO_START, startRange) === 0
      const atEnd = range.compareBoundaryPoints(Range.END_TO_END, endRange) === 0
      if ((e.key === 'Delete' && atEnd) || (e.key === 'Backspace' && atStart)) {
        e.preventDefault()
        e.stopPropagation()
        editing.value = false
        setBlockEditing(false)
        store.setBlockEditingUi(false)
        const path = store.getActivePath()
        log('EDIT_DELETE_BLOCK', { path: path ? path.join('.') : null })
        const ok = path ? store.deleteBlockByPath(path) : false
        if (ok) {
          store.activeSectionPos = null
          store.activeSectionPath = null
          store.activeSectionDom = null
        }
        return
      }
    } catch {}
  }
}

function saveEdit() {
  if (!editing.value) return
  // 点击格式面板/工具栏等编辑辅助区域 → 不退出编辑（mousedown capture 时已标记；
  // blur 时焦点尚未转移，不能看 activeElement）
  // ⚠️ 不再 nextTick refocus：会抢走面板 select/input 的焦点（下拉刚打开就被关闭）
  // 焦点由 restoreBlockSelection 在每次格式操作前按需恢复
  if (window._sgKeepEdit) {
    window._sgKeepEdit = false
    return
  }
  const el = editEl.value
  if (!el) return
  const data = parseSectionFragment(el.innerHTML)
  const beforeHtml = typeof props.node.attrs.html === 'string' ? props.node.attrs.html : ''
  const changed = beforeHtml !== data.html || (props.node.attrs.children || '[]') !== JSON.stringify(data.children)
  props.updateAttributes({ html: data.html, children: JSON.stringify(data.children) })
  editing.value = false
  setBlockEditing(false)
  store.setBlockEditingUi(false)
  log('EDIT_SAVE', {
    pos: myPos(),
    changed,
    htmlLen: data.html.length,
    childCount: (data.children || []).length,
  })
}

// 选中高亮（跟随图层面板/工具栏选中状态）
function syncSelected() {
  const pos = myPos()
  const hasNested = store.activeSectionPath && store.activeSectionPath.length
  isStoreSelected.value = !hasNested && pos !== null && store.activeSectionPos === pos
}
watch(() => store.activeSectionPos, syncSelected)
watch(() => props.node, syncSelected)
onBeforeUnmount(() => {
  store.activeSectionPath = null
  setBlockEditing(false)
  store.setBlockEditingUi(false)
})
</script>

<style>
/* 积木块基础样式 */
.sg-block {
  position: relative;
}
.sg-block-editing {
  outline: 2px solid #1a73e8;
  outline-offset: 1px;
  border-radius: 6px;
}
.sg-block-selected {
  outline: 2px solid #1a73e8;
  outline-offset: 1px;
  border-radius: 6px;
}
.sg-dragging {
  opacity: 0.4;
  cursor: grabbing;
}
.sg-edit {
  min-height: 20px;
  outline: none;
  cursor: text;
  flex: 1;
  min-width: 0;
  width: 100%;
}
.sg-edit:focus {
  outline: none;
}
.sg-view {
  display: contents;
}
.sg-fit-hide > * {
  display: none !important;
}
</style>
