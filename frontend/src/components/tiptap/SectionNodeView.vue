<template>
  <node-view-wrapper
    as="section"
    class="sg-block"
    :class="{ 'sg-block-editing': editing, 'sg-block-selected': isStoreSelected, 'sg-dragging': dragging, 'sg-block-hidden': blockMeta.hidden, 'sg-block-locked': blockMeta.locked, 'sg-tf': !!tfInfo }"
    :style="nodeStyle"
    :data-box="dataBoxAttr"
    @mousedown.prevent.stop="onMouseDown"
    @mouseup="onMouseUp"
    @click="onClickAnim"
    @mouseenter="onAnimEnter"
    @mouseleave="onAnimLeave"
    @dblclick.stop="enterEdit($event)"
  >
    <!-- 图层增强徽标：锁定 / 隐藏（隐藏时整个块 display:none，这里仅给锁定的块一个可见提示） -->
    <div v-if="blockMeta.locked && !blockMeta.hidden" class="sg-block-badge" title="已锁定（不可选中/拖动）">
      <SgIcon name="lock" :size="12" />
    </div>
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
      @input.stop="onEditInput"
      @beforeinput.stop
    ></div>
    <!-- 显示模式：原样渲染内部 HTML + 嵌套子积木 -->
    <!-- 旋转/缩放作用在**这一层**（内容层），外壳 section 保持正、只做高度自适应（用户 2026-10-31 拍板） -->
    <div v-else class="sg-view" :style="viewStyle" v-html="viewHtml"></div>
  </node-view-wrapper>
</template>

<script setup>
import { ref, computed, nextTick, watch, onBeforeUnmount } from 'vue'
import { NodeViewWrapper } from '@tiptap/vue-3'
import { parseSectionFragment, serializeSectionData, serializeSectionDataWithPath, collectSectionTree, parseChildrenAttr, parseBox, parseAnimAttr, parseMetaAttr, blockStyleString, tfValues, tfInnerStyle } from './sectionTree.js'
import { animToStyleBlock, sceneToHtml, svgboardToHtml, scratchToSvg, pptboardToHtml } from '../animPresets.js'
import { useEditorStore } from '../../stores/editor'
import { log } from '../../utils/opLog.js'
import { feel, feelNum, FEEL_DEFAULTS } from '../../utils/feel.js'
import { setBlockEditing } from '../../utils/inlineEdit.js'
import SgIcon from '../SgIcon.vue'

defineOptions({ inheritAttrs: false })

const props = defineProps({
  node: { type: Object, required: true },
  updateAttributes: { type: Function, required: true },
  getPos: { type: Function, required: true },
  editor: { type: Object, required: true },
})

const store = useEditorStore()
const editing = ref(false)
// 说明（第 57 批 F2 更正）：这里以前有个 `editPath` ref，注释写着"双击落在嵌套积木上时只编辑那个积木"，
// 但**从未被赋值/读取** —— 实际行为一直是"双击任意位置都把整个顶层容器放进编辑框"。
// 光标位置由 focusEditBox 按双击坐标定位（那条修复是真的、有效的），所以用户感受上是"点哪编哪"。
// 真要做"只编辑嵌套块"需要另开编辑载体（嵌套块没有 NodeView），属行为改动，留待拍板，不在此处擅自改。
const editEl = ref(null)
// 进入编辑态后的"抢焦保护窗口"：浏览器双击会执行"选词"默认行为，把焦点拉回编辑器本体
// （实测 58ms focusin → 60ms focusout → 61ms 焦点回到 .ProseMirror），
// 窗口内的 blur 一律不当真（不退出编辑态），并补焦一次。
let editingFocusUntil = 0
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
    return (html || (anim.type === 'pptboard'
      ? '<div style="padding:40px 20px;text-align:center;color:#999;">📑 空 PPT 板（双击打开工作台编辑）</div>'
      : '<div style="padding:56px 20px;text-align:center;color:#9aa4b2;font-size:13px;line-height:1.9;">🎬 空动画画板<br>双击这块画板打开工作台，添加角色并搭动画积木</div>'))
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
// ⚠️ 合成口径统一走 blockStyleString（store 的 DOM 兜底同步也用它，两边绝不漂移）
const nodeStyle = computed(() => {
  return blockStyleString({
    style: props.node.attrs.style,
    box: props.node.attrs.box,
    children: parseChildrenAttr(props.node.attrs.children),
    anim: props.node.attrs.anim,
  }) || undefined
})

// ── 变换（第 31 批：外壳不转、内容转）────────────────────────────────
// 用户拍板：选中容器/积木旋转时，转的是**里面的内容**；外壳永远是正的，
// 只做"高度自适应"包住旋转后的内容（高度由 Editor 的 fit 统一算，和嵌套块同一套）。
// 渲染口径与嵌套块共用 sectionTree.tfInnerStyle，两边绝不漂移。
const tfInfo = computed(() => tfValues(parseBox(props.node.attrs.box)))
const viewStyle = computed(() => tfInnerStyle(
  { style: props.node.attrs.style, children: parseChildrenAttr(props.node.attrs.children) },
  parseBox(props.node.attrs.box),
) || undefined)

// data-box 属性：编辑器内 PS 式隐藏检测（内容超出固定高度 → 整体隐藏）需要定位固定高度积木
const dataBoxAttr = computed(() => {
  const b = parseBox(props.node.attrs.box)
  return b ? JSON.stringify(b) : undefined
})

// 图层元数据（v3.1 D1/D2/D3）：hidden/locked/name
const blockMeta = computed(() => parseMetaAttr(props.node.attrs.meta) || {})

/**
 * 当前节点内容指纹（就地编辑缓冲只覆盖 html + children）。
 * 用途：判断"编辑框里的内容是不是已经过期"，见下面的 watch。
 */
function contentFingerprint() {
  const html = typeof props.node.attrs.html === 'string' ? props.node.attrs.html : ''
  const kids = typeof props.node.attrs.children === 'string' ? props.node.attrs.children : '[]'
  return html + '\u0000' + kids
}
let editSnapshot = ''

/**
 * 第 57 批（F2 实测）：编辑态下文档被**外部整体替换**（切换文章 / 导入 / 撤销到别的帧）时，
 * `.sg-edit` 里还是进入编辑那一刻的旧快照 —— 而 `saveEdit()` 在 blur 时会把它
 * `updateAttributes` 写回当前节点 → **上一篇文章的内容被写进新文章**（跨文章污染）。
 * 对策：一旦发现 html/children 已不是编辑起点那份，立刻退出编辑态（丢弃缓冲，不回写）。
 * 只在内容变了才退：改颜色/尺寸（style/box）不该打断正在打的字。
 */
watch(() => props.node, () => {
  if (!editing.value) return
  if (contentFingerprint() === editSnapshot) return
  editing.value = false
  setBlockEditing(false)
  store.setBlockEditingUi(false)
  log('EDIT_ABORT_REPLACED', { pos: myPos() })
})

function myPos() {
  try {
    const p = typeof props.getPos === 'function' ? props.getPos() : null
    return typeof p === 'number' ? p : null
  } catch {
    return null
  }
}

/**
 * 点击时按 DOM 反查顶层积木的 PM 位置。
 * 背景（2026-10-21 实测）：刚打开文章后的**第一次点击**会把选中落在"上一个积木"上——
 * 点第 2 个 → 蓝框、图层面板、Ctrl+X/Delete 全部作用在第 1 个上（诊断探针 D6/D8/D9）。
 * 根因是 props.getPos() 在首帧返回的位置滞后；以"点到的 DOM"为准就不受它影响，
 * 且与蓝框/快捷键既有口径（domToSectionPath：框什么就操作什么）一致。
 * 取不到（异常情况）时返回 null，调用方回退 myPos()。
 */
function clickTopPos(e) {
  try {
    const ed = props.editor
    const el = e && (e.currentTarget || e.target)
    if (!ed || !ed.view || !el || !el.tagName) return null
    const p = ed.view.posAtDOM(el, 0)
    if (typeof p !== 'number') return null
    const node = ed.state.doc.nodeAt(p)
    return node && node.type.name === 'section' ? p : null
  } catch {
    return null
  }
}

// 当前积木在文档顶层的索引（供嵌套路径拼接）
function myTopIndex(posOverride) {
  const pos = posOverride !== undefined && posOverride !== null ? posOverride : myPos()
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
  // 锁定（D2）：不响应点击选中 / 不进入拖拽，避免拖拽误伤
  if (blockMeta.value.locked) {
    e.preventDefault()
    e.stopPropagation()
    return
  }
  // 拖拽激活：手感沙盒可调（/feel）——「移动即拖」（默认，过阈值就拖）或「长按后拖」
  dragStartX = e.clientX
  dragStartY = e.clientY
  clearTimeout(dragTimer)
  clearPreMove()
  document.removeEventListener('mouseup', onGlobalMouseUp)
  document.addEventListener('mouseup', onGlobalMouseUp) // 全局兜底：任何位置松开都取消计时
  window.removeEventListener('blur', onWindowBlur)
  window.addEventListener('blur', onWindowBlur)
  const activate = () => {
    // 尺寸工具（顶栏 📐 尺寸）开着时：不做“拖动移动/嵌套拖拽”
    // 否则在积木边框附近按住稍一移动就变成拖积木 → 闪一下嵌套目标再跳回（用户 2026-09-13 报）
    if (store.resizeMode) return
    const path = getActivePathForDrag()
    if (!path) return
    // 自由定位积木（第 21 批）：拖动 = 直接改 box.free.x/y，不走流式重排。
    // 拖拽开始时把 free 参数抓下来当基线（松手时的写入以它为基准 + 位移）。
    let freeBox = null
    try {
      const b = store.getBoxByPath ? store.getBoxByPath(path) : null
      if (b && b.mode === 'free') freeBox = b.free || null
    } catch {}
    dragState = { sourcePath: path, startX: e.clientX, startY: e.clientY, moved: false, free: freeBox, obsStopped: false }
    dragging.value = true
    window._editorDragTarget = null
    document.addEventListener('mousemove', onDragMoveThrottled)
    document.addEventListener('mouseup', onDragUp)
    lastDragEvt = { clientX: e.clientX, clientY: e.clientY }
    stopAutoScroll()
    autoScrollRAF = requestAnimationFrame(autoScrollTick)
    log('EDITOR_DRAG_START', { from: path.join('.'), mode: feel.dragMode })
  }
  if (store.resizeMode) {
    // 尺寸工具开着：不装拖动监听（下面的点击选中逻辑照旧生效）
    dragTimer = null
  } else if (feel.dragMode === 'longpress') {
    dragTimer = setTimeout(activate, feelNum('longPressMs', FEEL_DEFAULTS.longPressMs))
  } else {
    // 移动即拖：位移超过阈值立即激活（不用等长按；单击/双击仍不受影响）
    const th = feelNum('dragThresholdPx', FEEL_DEFAULTS.dragThresholdPx)
    dragTimer = null
    preMoveHandler = (ev) => {
      if (Math.hypot(ev.clientX - dragStartX, ev.clientY - dragStartY) < th) return
      clearPreMove()
      activate()
    }
    document.addEventListener('mousemove', preMoveHandler)
  }

  // 1) 点击到嵌套积木（v-html 里的 section 带 data-sg-path）→ 精确选中嵌套积木（所见即所得：点到哪层选哪层）
  let el = e.target
  while (el && el.tagName && el !== document.body) {
    if (el.tagName === 'SECTION') {
      const p = el.getAttribute && el.getAttribute('data-sg-path')
      if (p) {
        const rel = p.split('.').map(Number)
        const topPos = clickTopPos(e) ?? myPos()
        const fullPath = [myTopIndex(topPos), ...rel]
        store.activeSectionPath = fullPath
        store.activeSectionPos = topPos
        log('BLOCK_CLICK', { path: fullPath.join('.'), nested: true })
        focusEditor()
        return
      }
      break
    }
    el = el.parentElement
  }
  // 2) 顶层积木
  const pos = clickTopPos(e) ?? myPos()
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
// 「移动即拖」模式下的前置监听（位移过阈值才真正进入拖拽）
let preMoveHandler = null
function clearPreMove() {
  if (preMoveHandler) {
    document.removeEventListener('mousemove', preMoveHandler)
    preMoveHandler = null
  }
}

// 全局 mouseup 兜底：无论在哪松开都取消长按计时（防止 mousedown 在积木上、mouseup 在别处/丢失 →
// 350ms 计时器残留 → 之后随便动鼠标就触发拖拽的“粘连”）
function onGlobalMouseUp() {
  clearTimeout(dragTimer)
  clearPreMove()
  document.removeEventListener('mouseup', onGlobalMouseUp)
}
// window blur 兜底：窗口失焦时彻底取消拖拽（清监听，防粘连）
function onWindowBlur() {
  clearTimeout(dragTimer)
  clearPreMove()
  stopAutoScroll()
  if (dragState) {
    clearFreePreview(dragState)
    dragState = null
    window._editorDragTarget = null
    hideDragLine()
    document.removeEventListener('mousemove', onDragMoveThrottled)
    document.removeEventListener('mouseup', onDragUp)
    dragging.value = false
  }
}

// 自由定位拖拽的预览清理（第 21 批）：抹掉内联 left/top + 恢复 PM 的 DOM 观察器。
// 预览是直接改 DOM 的，不清掉的话重渲染后旧的 left/top 会盖住新写的值（Vue 只清自己设过的属性）。
function clearFreePreview(ds) {
  if (!ds || !ds.free) return
  try {
    const el = store.resolveSectionDomByPath ? store.resolveSectionDomByPath(ds.sourcePath) : null
    if (el) { el.style.left = ''; el.style.top = '' }
  } catch {}
  try {
    if (ds.obsStopped && props.editor && !props.editor.isDestroyed
        && props.editor.view && props.editor.view.domObserver) {
      props.editor.view.domObserver.start()
    }
  } catch {}
  ds.obsStopped = false
}
// Esc：取消进行中的拖拽（含长按计时阶段）→ 回到起点、不提交、不留撤销步
function onDragCancelKey(e) {
  if (e.key !== 'Escape' && e.key !== 'Esc') return
  if (!dragState && !dragTimer) return
  e.preventDefault()
  e.stopPropagation()
  clearTimeout(dragTimer)
  stopAutoScroll()
  if (dragMoveRAF) { cancelAnimationFrame(dragMoveRAF); dragMoveRAF = 0 }
  pendingDragEvt = null
  document.removeEventListener('mouseup', onGlobalMouseUp)
  document.removeEventListener('mousemove', onDragMoveThrottled)
  document.removeEventListener('mouseup', onDragUp)
  window.removeEventListener('blur', onWindowBlur)
  clearFreePreview(dragState)
  dragState = null
  window._editorDragTarget = null
  hideDragLine()
  dragging.value = false
  log('EDITOR_DRAG_CANCEL', {})
}
window.addEventListener('keydown', onDragCancelKey, true)

// ===== 拖拽自动滚动（问题⑦：拖到视口边缘自动滚动画布，不用手忙脚乱去拽滚动条）=====
// 思路：拖拽期间跑一个 rAF 循环，光标进入滚动宿主上/下边缘 SCROLL_EDGE 像素内就按比例滚动；
// 滚动后积木位置变了 → 用最后一次鼠标坐标重算落点（findDragTarget 走 elementFromPoint，天然跟随）。
const SCROLL_EDGE = 90
let autoScrollRAF = 0
let lastDragEvt = null
function dragScrollHost() {
  const ed = props.editor
  if (!ed || ed.isDestroyed || !ed.view || !ed.view.dom) return null
  let h = ed.view.dom
  while (h && h !== document.body) {
    const cs = window.getComputedStyle(h)
    if (cs.overflowY === 'auto' || cs.overflowY === 'scroll') return h
    h = h.parentElement
  }
  return null
}
function autoScrollTick() {
  autoScrollRAF = 0
  if (!dragState || !lastDragEvt) return
  const host = dragScrollHost()
  if (!host) return
  const r = host.getBoundingClientRect()
  const y = lastDragEvt.clientY
  let step = 0
  if (y < r.top + SCROLL_EDGE) step = -Math.ceil(((r.top + SCROLL_EDGE) - y) / SCROLL_EDGE * 22)
  else if (y > r.bottom - SCROLL_EDGE) step = Math.ceil((y - (r.bottom - SCROLL_EDGE)) / SCROLL_EDGE * 22)
  if (step !== 0) {
    host.scrollTop += step
    // 滚动后落点可能变了：用最后一次鼠标坐标重算插入线（free 拖拽也顺带滚动）
    const t = findDragTarget(lastDragEvt)
    window._editorDragTarget = t
    if (t && t.el) updateDragLine(t)
    else hideDragLine()
  }
  autoScrollRAF = requestAnimationFrame(autoScrollTick)
}
function stopAutoScroll() {
  if (autoScrollRAF) { cancelAnimationFrame(autoScrollRAF); autoScrollRAF = 0 }
}

// 组件卸载时清理全局监听
onBeforeUnmount(() => {
  clearTimeout(dragTimer)
  stopAutoScroll()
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
  // 顶层**容器**也能"拖进去"（用户 2026-11-03：「卡片不可以嵌套、SVG 动画不可以往里面挪」）。
  // 以前顶层一律 asChild:false —— 只有"已嵌套的子积木"能当落点，于是两栏布局/画板这类
  // 顶层容器成了"进不去的墙"，用户只能开图层面板的布局模式绕路。
  // 现在的落点语义（与 LayersPanel 右半拖拽一致）：中间 30%~70% = 放进容器；
  // 贴上下边缘 = 仍然按"插到它前面/后面"排，不影响纯排序操作。
  const canNest = !!(el.querySelector && el.querySelector('section'))
  if (canNest && forcedBefore === undefined && frac > 0.3 && frac < 0.7) {
    return { el, path: [idx], before: frac < 0.5, asChild: true }
  }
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
    // 放进容器：整框高亮，不画单线（单线会让人以为只是"插到前后"）
    line.style.display = 'none'
    updateDragBox(t)
    return
  } else {
    if (dragBox) dragBox.style.display = 'none'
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
  if (dragBox) dragBox.style.display = 'none'
}
// 「放进这个容器」时的落点提示：虚线框住整个容器（只画线的话用户分不清"放进"还是"排到前后"）
let dragBox = null
function ensureDragBox() {
  if (!dragBox) {
    dragBox = document.createElement('div')
    dragBox.style.cssText = 'position:fixed;z-index:99998;border:2px dashed #1a73e8;border-radius:8px;' +
      'background:rgba(26,115,232,.06);pointer-events:none;display:none;transition:none;'
    document.body.appendChild(dragBox)
  }
  return dragBox
}
function updateDragBox(t) {
  const box = ensureDragBox()
  const r = t.el.getBoundingClientRect()
  if (!r || !r.width) { box.style.display = 'none'; return }
  box.style.display = 'block'
  box.style.left = (r.left - 3) + 'px'
  box.style.top = (r.top - 3) + 'px'
  box.style.width = (r.width + 6) + 'px'
  box.style.height = (r.height + 6) + 'px'
}
function pathStartsWith(p, prefix) {
  if (!Array.isArray(p) || !Array.isArray(prefix)) return false
  if (prefix.length > p.length) return false
  for (let i = 0; i < prefix.length; i++) if (p[i] !== prefix[i]) return false
  return true
}

/**
 * 第 46 批：拖动延迟根因之一 —— 原来直接挂在 document.mousemove 上，
 * 每帧都跑 findDragTarget()（collectSectionTree 全文档遍历 + 对每个 .sg-block
 * getBoundingClientRect），SVG 画板节点一多就掉帧。改成 rAF 节流，一帧最多算一次。
 */
let dragMoveRAF = 0
let pendingDragEvt = null
function onDragMoveThrottled(e) {
  pendingDragEvt = { clientX: e.clientX, clientY: e.clientY }
  if (dragMoveRAF) return
  dragMoveRAF = requestAnimationFrame(() => {
    dragMoveRAF = 0
    if (pendingDragEvt && dragState) onDragMove(pendingDragEvt)
  })
}
function flushDragMove() {
  if (dragMoveRAF) { cancelAnimationFrame(dragMoveRAF); dragMoveRAF = 0 }
  if (pendingDragEvt && dragState) onDragMove(pendingDragEvt)
  pendingDragEvt = null
}

function onDragMove(e) {
  if (!dragState) return
  lastDragEvt = e
  // 位移阈值：长按激活后需移动 > 6px 才算真正拖动（防“按住没动、之后微动”误拖/粘连）
  if (!dragState.moved) {
    const th = Math.max(2, feelNum('dragThresholdPx', FEEL_DEFAULTS.dragThresholdPx))
    if (Math.abs(e.clientX - dragState.startX) < th && Math.abs(e.clientY - dragState.startY) < th) {
      hideDragLine()
      return
    }
    dragState.moved = true
  }
  // ── 自由定位拖拽（第 21 批）：只改 left/top 预览，不找流式落点、不显示插入线 ──
  if (dragState.free) {
    const dx = e.clientX - dragState.startX
    const dy = e.clientY - dragState.startY
    const el = store.resolveSectionDomByPath ? store.resolveSectionDomByPath(dragState.sourcePath) : null
    if (el) {
      // 直接改 DOM 做预览要停掉 PM 的 DOM 观察器，否则 PM 发现"DOM 和它的状态不一致"
      // 会把预览改回去（与画布缩放手柄同一套，见 Editor.vue _sgResizeHandled）
      if (!dragState.obsStopped) {
        try {
          if (props.editor && !props.editor.isDestroyed && props.editor.view && props.editor.view.domObserver) {
            props.editor.view.domObserver.stop()
            dragState.obsStopped = true
          }
        } catch {}
      }
      const f = dragState.free
      el.style.left = Math.round((Number(f.x) || 0) + dx) + 'px'
      el.style.top = Math.round((Number(f.y) || 0) + dy) + 'px'
    }
    window._editorDragTarget = null
    hideDragLine()
    return
  }
  const t = findDragTarget(e)
  // 不能"放进自己肚子里"（自己和自己的后代都不能当容器）→ 退回排序语义
  if (t && t.asChild && pathStartsWith(dragState.sourcePath || [], t.path || [])) t.asChild = false
  window._editorDragTarget = t
  if (t && t.el) updateDragLine(t)
  else hideDragLine()
}

function onDragUp(e) {
  clearTimeout(dragTimer)
  clearPreMove()
  stopAutoScroll()
  document.removeEventListener('mouseup', onGlobalMouseUp)
  window.removeEventListener('blur', onWindowBlur)
  // 松手前把最后一帧的落点算准，否则快速甩动时用的是上一帧的插入线位置
  flushDragMove()
  if (dragState) {
    const t = window._editorDragTarget
    let ok = false
    if (dragState.free) {
      // ── 自由定位：松手把预览位移写回 box.free（一次写入 = 一步撤销）──
      const f0 = dragState.free || {}
      const cx = e && e.clientX != null ? e.clientX : dragState.startX
      const cy = e && e.clientY != null ? e.clientY : dragState.startY
      const dx = cx - dragState.startX
      const dy = cy - dragState.startY
      // ⚠️ 第 46 批：先写文档、再撤预览。旧顺序是"先清 left/top 再写 box"，
      // 清完到重渲染之间有一帧 DOM 还停在旧坐标，200ms 定时/点边框会读到旧几何
      // 并把旧值回填 → 用户看到的「拖拽完成后一旦点击边框就又回去了」。
      if (dx !== 0 || dy !== 0) {
        const next = {
          ...f0,
          x: Math.round((Number(f0.x) || 0) + dx),
          y: Math.round((Number(f0.y) || 0) + dy),
        }
        ok = store.setBoxByPath(dragState.sourcePath, { free: next })
        if (store.markBlockOp) store.markBlockOp()
        if (store.reanchorSelection) store.reanchorSelection()
      }
      clearFreePreview(dragState)
      log('EDITOR_DRAG_END', {
        from: dragState.sourcePath.join('.'),
        free: true, dx, dy, ok,
      })
    } else {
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
    }
    dragState = null
    window._editorDragTarget = null
    hideDragLine()
    document.removeEventListener('mousemove', onDragMoveThrottled)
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

function enterEdit(e) {
  if (editing.value) return
  editing.value = true
  // 记下进入编辑时的内容指纹：文档被外部整体替换（切文章/导入/撤销）时要靠它发现"编辑框里是旧快照"
  editSnapshot = contentFingerprint()
  setBlockEditing(true)
  store.setBlockEditingUi(true)
  log('EDIT_ENTER', { pos: myPos() })
  // 记下双击的屏幕坐标：光标要落在双击处，而不是整块的末尾
  const px = e && typeof e.clientX === 'number' ? e.clientX : null
  const py = e && typeof e.clientY === 'number' ? e.clientY : null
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
    focusEditBox(el, px, py)
  })
}

/**
 * 编辑框聚焦（双击进入编辑态后调用）
 * ⚠️ 两个坑：① 原来一律 `collapse(false)` 到整块末尾 → 双击左栏，光标却落进右栏；
 *   ② 浏览器双击默认"选词"会把焦点拉回编辑器本体 → 刚打开的编辑框立刻 blur 关闭。
 * 对策：光标按双击坐标定位（取不到退回末尾）；进入编辑态开 300ms 抢焦窗口，
 *   窗口内的 blur 不当真（保留编辑态），并补焦一次。
 */
function focusEditBox(el, px, py) {
  const placeCaret = () => {
    try {
      let range = null
      if (px !== null && document.caretRangeFromPoint) range = document.caretRangeFromPoint(px, py)
      if (!range && px !== null && document.caretPositionFromPoint) {
        const p = document.caretPositionFromPoint(px, py)
        if (p) {
          range = document.createRange()
          range.setStart(p.offsetNode, p.offset)
          range.collapse(true)
        }
      }
      if (!range || !el.contains(range.startContainer)) {
        range = document.createRange()
        range.selectNodeContents(el)
        range.collapse(false) // 取不到才退回"末尾"（原行为）
      }
      const sel = window.getSelection()
      sel.removeAllRanges()
      sel.addRange(range)
    } catch {}
  }
  el.focus({ preventScroll: true })
  placeCaret()
  editingFocusUntil = Date.now() + 300
  setTimeout(() => {
    if (editing.value && document.activeElement !== el) {
      el.focus({ preventScroll: true })
      placeCaret()
    }
  }, 90)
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

// 积木内部打字：标记为文本操作（供 Ctrl+Z 路由判断；黑盒 contenteditable 不产生 PM transaction）
function onEditInput() {
  if (store.markInnerTextOp) store.markInnerTextOp()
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
  // 刚进入编辑态的一瞬间会被浏览器"双击选词"的默认行为抢走焦点
  // （实测：58ms focusin .sg-edit → 60ms focusout → 61ms 焦点回到 .ProseMirror）。
  // 这不是用户意图 → 窗口内不退出编辑态，并补焦回去，否则编辑框一闪就关、打的字全丢。
  if (Date.now() < editingFocusUntil) {
    nextTick(() => {
      const box = editEl.value
      if (box && document.activeElement !== box) box.focus({ preventScroll: true })
    })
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
function syncSelected() {  const pos = myPos()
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
/* ── 第 31 批：外壳不转、内容转 ───────────────────────────────────────
   有变换时 section 自身**不再吃 transform**（inline 里那份由 boxToCss 生成，供导出用，
   这里用 !important 压掉），变换改由内容层 .sg-view 承担 → 外壳永远横平竖直。
   .sg-view 同时从 display:contents 变成真实盒子，才能当变换载体。 */
.sg-tf {
  transform: none !important;
}
.sg-block.sg-tf > .sg-view,
.sg-tf > .sg-view {
  display: block;
}
/* 图层增强 D1：隐藏 → 整块从画布移除（仍可在图层面板管理/恢复） */
.sg-block-hidden {
  display: none !important;
}
/* 图层增强 D2：锁定 → 不响应画布上的点击/拖拽（解锁在图层面板操作） */
.sg-block-locked {
  pointer-events: none;
}
.sg-block-badge {
  position: absolute;
  top: 4px;
  right: 4px;
  z-index: 5;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border-radius: 4px;
  background: rgba(26, 115, 232, 0.92);
  color: #fff;
  pointer-events: none;
}
.sg-fit-hide > * {
  display: none !important;
}
</style>
