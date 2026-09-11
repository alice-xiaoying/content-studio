<template>
  <div class="layers-panel" ref="panelRef">
    <div class="lp-header">🧱 积木 <span class="lp-count">{{ items.length }}项</span></div>
    <div class="lp-list" ref="listRef" v-if="items.length > 0">
      <div v-for="item in visibleItems" :key="item.key"
        class="lp-layer"
        :class="{ active: isActive(item) }"
        :style="{ paddingLeft: (12 + item.depth * 14) + 'px' }"
        :data-path="item.key"
        :data-depth="item.depth"
        @mousedown="onLayerMouseDown($event, item)"
      >
        <div class="lp-arrow" v-if="item.hasChildren" @click.stop="toggleCollapse(item)">{{ item.collapsed ? '▶' : '▼' }}</div>
        <div v-else style="width:14px;flex-shrink:0;"></div>
        <div class="lp-grip" title="拖拽移动（左半=同级，右半=嵌套）">⠿</div>
        <div class="lp-preview" :style="{ background: item.bgColor || 'transparent' }">
          <span class="lp-icon">◈</span>
        </div>
        <div class="lp-info">
          <div class="lp-name">{{ item.name }}</div>
          <div class="lp-preview-text">{{ item.preview }}</div>
        </div>
        <div class="lp-ins">
          <button class="lp-ins-btn" @click.stop="insertBefore(item)" title="前插空行">＋上</button>
          <button class="lp-ins-btn" @click.stop="insertAfter(item)" title="后插空行">＋下</button>
        </div>
        <div class="lp-del" @click.stop="removeItem(item)" title="删除">✕</div>
      </div>
    </div>
    <div class="lp-empty" v-else>暂无积木（从右侧组件库插入）</div>

    <div class="lp-drop-line" ref="dropLineRef" v-show="dragActive"
      :style="{ top: dropY+'px', left: dropX+'px', width: dropW+'px' }">
      <div class="lp-drop-dot"></div>
    </div>
    <div class="lp-ghost" ref="ghostRef" v-show="dragActive"
      :style="{ top: ghostTop+'px', left:'4px', width: ghostW+'px' }">
      <div class="lp-ghost-inner">{{ ghostLabel }}</div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import { useEditorStore } from '../stores/editor'
import { collectSectionTree, isInside } from './tiptap/sectionTree.js'
import { log } from '../utils/opLog.js'

const store = useEditorStore()
const panelRef = ref(null)
const listRef = ref(null)
const dropLineRef = ref(null)
const ghostRef = ref(null)
const collapsedIds = ref(new Set())

const tree = ref([])          // 积木树（原始，含 uid/pos）
const items = ref([])         // 扁平化（含 depth/path）
const dragActive = ref(false)
const dropY = ref(0), dropX = ref(6), dropW = ref(200)
const ghostTop = ref(0), ghostW = ref(0), ghostLabel = ref('')

let scanTimer = null

// ===== 数据收集 =====

function flatten(nodes, depth, prefix) {
  const out = []
  nodes.forEach((node, i) => {
    const path = [...prefix, i]
    const key = path.join('.')
    const collapsed = collapsedIds.value.has(key)
    const text = (node.html || '').replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim()
    const hasChildren = node.children && node.children.length > 0

    // 嵌套的纯装饰子积木（无文字/图片/子积木，如两栏布局中间的 1px 分隔线）不在图层显示
    const isDecor = depth > 0 && !text && !/img|svg/i.test(node.html || '') && !hasChildren
    if (!isDecor) {
      out.push({
        uid: node.uid,
        pos: node.pos,
        path,
        key,
        depth,
        collapsed,
        hasChildren,
        name: guessName(node, text),
        preview: text.slice(0, 22) || (hasChildren ? `${node.children.length} 个子积木` : '（空）'),
        bgColor: extractBg(node.style || ''),
      })
    }
    if (hasChildren && !collapsed) {
      out.push(...flatten(node.children, depth + 1, path))
    }
  })
  return out
}

function scanEditor() {
  const ed = store.editor
  if (!ed || ed.isDestroyed) { tree.value = []; items.value = []; return }
  tree.value = collectSectionTree(ed)
  items.value = flatten(tree.value, 0, [])
}

const visibleItems = computed(() => items.value)

function guessName(node, text) {
  if (node.children && node.children.length) return `容器（${node.children.length}）`
  const t = text || ''
  if (/^(标题|卡片|引用|按钮|链接|页脚|图文|分割|图片)/.test(t)) return t.slice(0, 8)
  if (t.length > 8) return t.slice(0, 8)
  return '积木'
}

function extractBg(s) {
  if (!s) return null
  const m = s.match(/background(?:-color)?\s*:\s*(#[0-9a-fA-F]+|rgba?\([^)]+\))/)
  return m ? m[1] : null
}

function isActive(item) {
  const p = store.activeSectionPath
  if (p && p.length) return p.join('.') === item.key
  return store.activeSectionPos !== null && store.activeSectionPos === item.pos
}

function toggleCollapse(item) {
  const s = new Set(collapsedIds.value)
  s.has(item.key) ? s.delete(item.key) : s.add(item.key)
  collapsedIds.value = s
  scanEditor()
}

// ===== 选中 =====

function selectItem(item) {
  store.activeSectionPath = [...item.path]
  if (item.pos !== undefined && item.pos !== null) {
    store.activeSectionPos = item.pos
  } else {
    // 嵌套积木：编辑器滚动到其顶层积木
    const top = items.value.find(i => i.depth === 0 && i.path[0] === item.path[0])
    if (top && top.pos !== undefined) store.activeSectionPos = top.pos
  }
  log('LAYER_SELECT', item.path.join('.'))
  // 蓝框标记：同步 overlay 到对应积木（顶层取 nodeDOM，嵌套按 data-sg-path 在顶层内查找）
  // 不聚焦编辑器：Delete 删除由面板自己的 keydown 处理（编辑器无焦点时），避免焦点链路失效
  const ed = store.editor
  if (ed?.view) {
    try {
      const topPos = typeof item.pos === 'number' ? item.pos : store.activeSectionPos
      const topDom = ed.view.nodeDOM(topPos)
      const base = topDom && topDom.tagName === 'SECTION' ? topDom : (topDom ? topDom.closest?.('section') : null)
      let el = null
      if (item.path.length > 1 && base && base.querySelector) {
        const rel = item.path.slice(1).join('.')
        el = base.querySelector(`[data-sg-path="${rel}"]`)
      } else {
        el = base
      }
      if (el) {
        store.activeSectionDom = el
        el.scrollIntoView?.({ behavior: 'smooth', block: 'center', inline: 'nearest' })
      }
    } catch {}
  }
}

function removeItem(item) {
  const ok = store.deleteBlockByPath(item.path)
  // 无论成败都刷新（路径失效时刷新后用户可重试）
  setTimeout(scanEditor, 50)
  log('LAYER_DELETE', { path: item.path.join('.'), ok })
}

// 秀米式：前插/后插空行（空积木占位，双击编辑填内容）
function insertBefore(item) {
  store.insertEmptyBlockByPath(item.path, { before: true })
  setTimeout(scanEditor, 50)
}

function insertAfter(item) {
  store.insertEmptyBlockByPath(item.path, { before: false })
  setTimeout(scanEditor, 50)
}

// ===== 拖拽（路径版：路径在拖拽期间稳定，不依赖会失效的 uid） =====

let dragSourcePath = null

// 找到最近的可滚动祖先（拖拽自动滚动用）
function getScrollParent(el) {
  let node = el
  while (node && node !== document.body) {
    try {
      const s = getComputedStyle(node).overflowY
      if (s === 'auto' || s === 'scroll') return node
    } catch {}
    node = node.parentElement
  }
  return null
}

// ===== 快捷键：面板选中行后 Delete/Backspace 删除 =====
// 编辑器无焦点时由面板处理（点击图层行不聚焦编辑器，Delete 直接删选中积木）
function onPanelKeydown(e) {
  if (e.key !== 'Delete' && e.key !== 'Backspace') return
  // 输入框/编辑模式里不拦截
  const ae = document.activeElement
  if (ae && ae.closest && ae.closest('input,textarea,[contenteditable]')) return
  // 编辑器有焦点 → 交给编辑器自己的快捷键（避免和文字删除冲突）
  const ed = store.editor
  if (ed && !ed.isDestroyed && ed.isFocused) return
  const path = store.getActivePath()
  if (!path) return
  e.preventDefault()
  const ok = store.deleteActiveBlock()
  log('LAYER_KEY_DELETE', { path: path.join('.'), ok })
  if (ok) setTimeout(scanEditor, 50)
}
document.addEventListener('keydown', onPanelKeydown)

// 拖拽会话追踪：精确记录鼠标轨迹与吸附判定（判定变化时记录，一条日志还原全程）
let dragSession = null
let lastTraceMark = ''
let lastTraceTime = 0

function recordDragTrace(e) {
  if (!dragSession) return
  const now = Date.now()
  if (now - lastTraceTime < 40) return
  lastTraceTime = now
  const t = window._dropTarget
  if (!t) return
  // 标记格式：目标路径 + 上下(↑↓) + 嵌套/同级(嵌同) + 鼠标坐标
  const mark = `${t.targetPath.join('.')}${t.before ? '↑' : '↓'}${t.asChild ? '嵌' : '同'}@${Math.round(e.clientX)},${Math.round(e.clientY)}`
  if (mark === lastTraceMark) return
  lastTraceMark = mark
  dragSession.trace.push(mark)
  if (dragSession.trace.length > 300) dragSession.trace.splice(0, 100)
}

function onLayerMouseDown(e, item) {
  if (!e.target.closest('.lp-grip')) { selectItem(item); return }
  // 阈值拖拽：先不激活（点一下 grip 就误移动图层是用户报的手感问题），
  // 鼠标移动超过 5px 才真正开始拖拽；原地松开 = 点击，不做任何移动
  dragStartX = e.clientX
  dragStartY = e.clientY
  dragCandidate = { path: [...item.path], name: item.name }
  dragMoved = false
  document.addEventListener('mousemove', onDragCheck)
  document.addEventListener('mouseup', onLayerMouseUp)
}

let dragStartX = 0
let dragStartY = 0
let dragCandidate = null
let dragMoved = false

// 移动超阈值 → 正式激活拖拽（原 onLayerMouseDown 的拖拽启动逻辑）
function onDragCheck(e) {
  if (dragMoved || !dragCandidate) return
  const dx = e.clientX - dragStartX
  const dy = e.clientY - dragStartY
  if (Math.abs(dx) + Math.abs(dy) <= 5) return
  dragMoved = true
  document.removeEventListener('mousemove', onDragCheck)
  document.removeEventListener('mouseup', onLayerMouseUp)
  const item = dragCandidate
  dragCandidate = null
  dragSourcePath = [...item.path]
  dragActive.value = true
  ghostLabel.value = item.name
  ghostW.value = panelRef.value?.clientWidth - 12 || 260
  // 开始拖拽会话（记录轨迹）
  dragSession = { from: item.path.join('.'), label: item.name, trace: [] }
  lastTraceMark = ''
  // 先注册监听，再计算指示器（避免异常导致监听未注册 → 蓝条残留）
  document.addEventListener('mousemove', onDrag)
  document.addEventListener('mouseup', onDrop)
  try {
    updateGhost(e)
    updateIndicator(e)
  } catch (err) {
    console.warn('updateIndicator 异常:', err)
    dragActive.value = false
    document.removeEventListener('mousemove', onDrag)
    document.removeEventListener('mouseup', onDrop)
  }
}

// 原地松开（未超过阈值）= 点击 grip，不移动任何图层
function onLayerMouseUp() {
  document.removeEventListener('mousemove', onDragCheck)
  document.removeEventListener('mouseup', onLayerMouseUp)
  dragCandidate = null
}

// Esc：取消本次图层拖拽（未过阈值 → 取消候选；已激活 → 直接放弃，不移动）
function onLayerDragCancelKey(e) {
  if (e.key !== 'Escape' && e.key !== 'Esc') return
  if (!dragActive.value && !dragCandidate) return
  e.preventDefault()
  e.stopPropagation()
  document.removeEventListener('mousemove', onDragCheck)
  document.removeEventListener('mouseup', onLayerMouseUp)
  document.removeEventListener('mousemove', onDrag)
  document.removeEventListener('mouseup', onDrop)
  dragCandidate = null
  dragActive.value = false
  dragSourcePath = null
  window._dropTarget = null
  dragSession = null
  log('LAYER_DRAG_CANCEL', {})
}
// 面板是常驻组件：Esc 只绑一次，避免重复注册
if (!window._lpDragEscBound) {
  window._lpDragEscBound = true
  window.addEventListener('keydown', onLayerDragCancelKey, true)
}

function onDrag(e) {
  if (!dragActive.value) return
  // rAF 节流：mousemove 事件合并到每帧一次，消除拖拽粘滞/延迟感
  lastDragEvent = e
  if (dragRAF) return
  dragRAF = requestAnimationFrame(() => {
    dragRAF = null
    const ev = lastDragEvent
    lastDragEvent = null
    if (!ev || !dragActive.value) return
    try {
      updateGhost(ev)
      updateIndicator(ev)
      recordDragTrace(ev)
    } catch (err) {
      console.warn('onDrag 异常:', err)
    }
  })
}

let dragRAF = null
let lastDragEvent = null

function onDrop(e) {
  document.removeEventListener('mousemove', onDrag)
  document.removeEventListener('mouseup', onDrop)
  dragActive.value = false
  const target = window._dropTarget
  const srcPath = dragSourcePath
  dragSourcePath = null
  window._dropTarget = null
  let ok = false
  if (target && target.targetPath) {
    try {
      ok = store.moveBlockByPath(srcPath, target.targetPath, {
        asChild: target.asChild,
        before: target.before,
      })
    } catch (err) {
      console.warn('moveBlockByPath 异常:', err)
    }
  }
  // 输出拖拽日志（含完整轨迹）
  const session = dragSession
  dragSession = null
  log('LAYER_DRAG', {
    from: srcPath ? srcPath.join('.') : null,
    to: target && target.targetPath ? target.targetPath.join('.') : null,
    asChild: target ? target.asChild : null,
    before: target ? target.before : null,
    ok,
    label: session ? session.label : null,
    trace: session && session.trace.length ? session.trace.join(' → ') : null,
  })
  setTimeout(scanEditor, 100)
}

function updateGhost(e) { ghostTop.value = e.clientY - 18 }

function updateIndicator(e) {
  const list = listRef.value
  if (!list) return

  // 拖拽自动滚动：鼠标靠近列表上下边缘时滚动，方便拖到视野外的行
  try {
    const scroller = getScrollParent(list)
    if (scroller) {
      const sr = scroller.getBoundingClientRect()
      if (e.clientY < sr.top + 26) scroller.scrollTop -= 14
      else if (e.clientY > sr.bottom - 26) scroller.scrollTop += 14
    }
  } catch {}

  const layers = list.querySelectorAll('.lp-layer')
  const srcKey = dragSourcePath ? dragSourcePath.join('.') : null

  // 优先用鼠标实际所在的行（elementFromPoint），避免行边缘重叠导致吸附到上一行（层级错位）
  let activeEl = null
  try {
    const hit = document.elementFromPoint(e.clientX, e.clientY)
    if (hit && hit.closest) activeEl = hit.closest('.lp-layer')
  } catch {}
  if (activeEl && srcKey && activeEl.dataset.path === srcKey) activeEl = null

  // fallback：最近行边缘
  if (!activeEl) {
    let bestEl = null, bestDist = Infinity
    layers.forEach(el => {
      if (srcKey && el.dataset.path === srcKey) return
      const r = el.getBoundingClientRect()
      const dTop = Math.abs(e.clientY - r.top)
      const dBot = Math.abs(e.clientY - r.bottom)
      if (dTop < bestDist) { bestDist = dTop; bestEl = el }
      if (dBot < bestDist) { bestDist = dBot; bestEl = el }
    })
    activeEl = bestEl
  }
  if (!activeEl) return

  // 从行数据找到目标积木（path 是行元素的 data-path）——必须先于 canNest 计算
  const key = activeEl.dataset.path
  const targetItem = items.value.find(i => i.key === key)
  if (!targetItem) return

  const r = activeEl.getBoundingClientRect()
  const panelRect = panelRef.value.getBoundingClientRect()

  // 鼠标在行上半 → 插到行前；下半 → 插到行后
  const atTop = (e.clientY - r.top) < r.height / 2
  const yPos = atTop ? r.top : r.bottom
  dropY.value = yPos - panelRect.top

  const baseDepth = parseInt(activeEl.dataset.depth)
  const relX = e.clientX - r.left
  // 语义（完整版）：
  // - 嵌套行（length>1）：不分左右，拖到上半=内容上方，下半=内容下方（进内容）
  // - 顶层行（length===1）：右半=嵌套进该行；左半=顶层移动（目标前/后）
  const isTopLevel = targetItem.path.length === 1
  const asChild = isTopLevel ? (relX > r.width * 0.5) : true
  const extraDepth = asChild ? 1 : 0
  const targetDepth = baseDepth + extraDepth

  const lineWidth = panelRect.width - 12 - targetDepth * 14
  // 面板横向滚动时，拖拽线同步偏移（相对面板定位）
  dropX.value = panelRect.width - lineWidth - 6 - list.scrollLeft
  dropW.value = lineWidth

  window._dropTarget = {
    targetPath: [...targetItem.path],
    depth: targetDepth,
    before: atTop,
    asChild,
  }
}

// ===== 生命周期 =====

function scheduleScan() {
  if (scanTimer) clearTimeout(scanTimer)
  scanTimer = setTimeout(() => { scanEditor(); scanTimer = null }, 300)
}

function tryInit(retries = 0) {
  const ed = store.editor
  if (ed && !ed.isDestroyed && ed.view) {
    scanEditor()
    ed.on('update', scheduleScan)
    return
  }
  if (retries < 20) setTimeout(() => tryInit(retries + 1), 200)
}

watch(() => store.activeSectionPath, () => {})

// 选中变化时把对应图层行滚动进视野（编辑器里点选/面板选中的双向体验）
function activeKey() {
  const p = store.activeSectionPath
  if (p && p.length) return p.join('.')
  if (store.activeSectionPos !== null) {
    const it = items.value.find(i => i.pos === store.activeSectionPos)
    return it ? it.key : null
  }
  return null
}
watch(() => [store.activeSectionPath, store.activeSectionPos], () => {
  nextTick(() => {
    const key = activeKey()
    if (!key || !listRef.value) return
    const el = listRef.value.querySelector(`[data-path="${key}"]`)
    if (el) {
      try { el.scrollIntoView({ block: 'nearest', inline: 'nearest' }) } catch {}
    }
  })
})

onMounted(() => { tryInit() })
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onPanelKeydown)
  const ed = store.editor
  if (ed) try { ed.off('update', scheduleScan) } catch {}
  if (scanTimer) clearTimeout(scanTimer)
})
</script>

<style scoped>
.layers-panel { font-size:12px; position:relative; display:flex; flex-direction:column; flex:1; min-height:0; }
.lp-header { flex-shrink:0; padding:6px 12px; font-size:11px; color:#999; border-bottom:1px solid #eee; }
.lp-count { font-size:10px; color:#ccc; }
/* 自包含滚动：列表内部自己滚，横向滚动条固定在面板可视区底部（不用翻到最底） */
.lp-list { flex:1; min-height:0; overflow-y:auto; overflow-x:scroll; scrollbar-width:thin; scrollbar-color:#b6c2d2 rgba(0,0,0,0.06); }
.lp-list::-webkit-scrollbar { height:8px; width:6px; }
.lp-list::-webkit-scrollbar-thumb { background:#b6c2d2; border-radius:4px; }
.lp-list::-webkit-scrollbar-thumb:hover { background:#9aa8ba; }
.lp-list::-webkit-scrollbar-track { background:rgba(0,0,0,0.04); }
.lp-layer { position:relative; display:flex; align-items:center; gap:4px; padding:3px 4px; cursor:pointer; border-bottom:1px solid #f5f5f5; user-select:none; min-height:24px; width:max-content; min-width:100%; }
.lp-layer:hover { background:#f0f4ff; }
.lp-layer.active { background:#e3edff; box-shadow:inset 2px 0 0 #1a73e8; }
.lp-arrow { width:14px;height:14px;border:none;background:transparent;cursor:pointer;font-size:8px;color:#999;padding:0;flex-shrink:0;display:flex;align-items:center;justify-content:center; }
.lp-arrow:hover { color:#1a73e8; }
.lp-grip { font-size:10px; color:#aaa; cursor:grab; padding:0 2px; flex-shrink:0; }
.lp-preview { width:16px;height:16px;border-radius:3px;border:1px solid #e5e5e5;display:flex;align-items:center;justify-content:center;flex-shrink:0; }
.lp-icon { font-size:9px; font-weight:bold; color:#888; }
/* 关键：padding 恒定（不随 hover 变），否则行内容宽度变化 → 滚动条滑块变化 → hover 反馈环 → 颤动
   min-width:max-content + 名称不省略：行按内容自然宽度展开，超出部分由底部横向滚动条滚着看全名 */
.lp-info { flex:1 1 auto; min-width:max-content; padding-right:22px; }
.lp-name { font-size:12px; color:#333; white-space:nowrap; }
.lp-preview-text { font-size:10px; color:#aaa; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
/* 操作按钮绝对定位在行右侧：✕ 永远可见（深嵌套也不被推出可视区），＋上/＋下 hover 时出现在其左侧 */
.lp-del { position:absolute; right:4px; top:50%; transform:translateY(-50%); width:16px;height:16px;border-radius:4px;display:flex;align-items:center;justify-content:center;font-size:10px;color:#bbb;cursor:pointer;flex-shrink:0;z-index:2; }
.lp-del:hover { background:#fce4ec; color:#d32f2f; }
.lp-ins { position:absolute; right:22px; top:50%; transform:translateY(-50%); display:none; gap:2px; flex-shrink:0; z-index:2; }
.lp-layer:hover .lp-ins { display:flex; }
.lp-ins-btn { border:1px solid #e0e0e0; background:#fff; border-radius:4px; font-size:9px; color:#1a73e8; cursor:pointer; padding:1px 3px; line-height:1.4; }
.lp-ins-btn:hover { background:#e8f0fe; border-color:#1a73e8; }
.lp-empty { text-align:center; padding:12px; color:#ccc; font-size:12px; }
.lp-drop-line { position:absolute; height:2px; background:#1a73e8; z-index:100; pointer-events:none; display:flex; align-items:center; }
.lp-drop-dot { width:8px; height:8px; border-radius:50%; background:#1a73e8; position:absolute; left:-4px; top:-3px; }
.lp-ghost { position:fixed; z-index:99999; pointer-events:none; opacity:0.85; border:1.5px solid #1a73e8; border-radius:6px; background:#fff; box-shadow:0 4px 16px rgba(0,0,0,0.12); }
.lp-ghost-inner { padding:4px 8px; font-size:12px; color:#333; font-weight:500; }
</style>
