<template>
  <!--
    画布插入点（P1-6，秀米的灵魂交互）：
    鼠标停在两个积木之间的缝隙（距某积木上/下边缘 ≤18px）→ 浮现一条横线 + 「+」；
    点开组件选择浮层，选中即插到那个位置（锚点 = 该积木的 path + before/after）。

    定位方式刻意与选中蓝框同一套规矩（第 33 节 pitfalls）：
      · 指示线用 position:fixed + 视口坐标，但**只在滚动宿主可视范围内显示**
        （越界即隐藏）——等价于被滚动容器裁剪，不会像旧蓝框那样"穿透工具栏"；
      · 浮层是弹窗，本就该盖在一切之上（fixed）。
  -->
  <div class="cip-root">
    <!-- 缝隙指示线 + 加号 -->
    <div
      v-if="gap && !pickerOpen"
      class="cip-line"
      :style="{ top: gap.vy + 'px', left: gap.vx + 'px', width: gap.vw + 'px' }"
    >
      <button class="cip-plus" title="在此插入" @mousedown.stop.prevent @click.stop="openPicker">+</button>
    </div>

    <!-- 组件选择浮层 -->
    <div
      v-if="pickerOpen"
      class="cip-pop"
      :style="{ top: popPos.top + 'px', left: popPos.left + 'px' }"
      @mousedown.stop
    >
      <div class="cip-pop-head">
        <span class="cip-pop-title">插入到「{{ anchorLabel }}」{{ anchor ? (anchor.before ? '之前' : '之后') : '' }}</span>
        <button class="cip-pop-close" @click="closePicker">×</button>
      </div>
      <div class="cip-tabs">
        <button
          v-for="t in tabs" :key="t.key"
          class="cip-tab" :class="{ on: tab === t.key }"
          @click="tab = t.key"
        >{{ t.label }}</button>
      </div>
      <div class="cip-grid">
        <button
          v-for="it in items" :key="it.id"
          class="cip-item"
          :title="it.preview || it.name"
          @click="pick(it)"
        >
          <span class="cip-item-name">{{ it.name }}</span>
          <span v-if="it.preview" class="cip-item-prev">{{ it.preview }}</span>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { useMessage } from 'naive-ui'
import { useEditorStore } from '../stores/editor'
import { domToSectionPath, parseSectionHtml } from './tiptap/sectionTree.js'
import { isBlockEditing } from '../utils/inlineEdit.js'
import { log } from '../utils/opLog.js'
import { BLOCK_BUTTONS } from './blockButtons.js'
import { layoutComponents, componentCategories } from './layoutComponents.js'

const store = useEditorStore()
const message = useMessage()

// ── 缝隙状态 ──────────────────────────────────────────────
// gap: { el, before, vy, vx, vw }（vy/vx/vw 为视口坐标，fixed 定位用）
const gap = ref(null)
const pickerOpen = ref(false)
const anchor = ref(null)     // { path, before, label }
const tab = ref('basic')
const popPos = ref({ top: 200, left: 400 })
let mouseDown = false
let rafId = 0
let lastMove = null

const tabs = computed(() => [
  { key: 'basic', label: '基础' },
  ...componentCategories.map((c) => ({ key: c.key, label: c.label })),
])
const items = computed(() => {
  if (tab.value === 'basic') {
    return BLOCK_BUTTONS.map((b) => ({ id: b.id, name: b.label, preview: b.tip, html: b.html }))
  }
  return layoutComponents.filter((c) => c.category === tab.value)
})
const anchorLabel = computed(() => (anchor.value && anchor.value.label) || '此处')

/** 滚动宿主（与 overlayHost / scrollKeep 同源：walk-up） */
function scrollHost() {
  const ed = store.editor
  if (!ed || ed.isDestroyed || !ed.view || !ed.view.dom) return null
  let h = ed.view.dom
  while (h && h !== document.body) {
    const cs = window.getComputedStyle(h)
    if (cs.overflowY === 'auto' || cs.overflowY === 'scroll') return h
    h = h.parentElement
  }
  return null
}

/** 这一帧要不要出插入点（拖拽/编辑态/弹窗打开时不出，避免误触） */
function suppressed() {
  if (pickerOpen.value) return true
  if (isBlockEditing()) return true
  if (store.resizeMode) return true
  if (mouseDown) return true
  if (window.__sgDragJustEndedAt && Date.now() - window.__sgDragJustEndedAt < 300) return true
  if (document.querySelector('.n-modal, .n-base-select-menu, .n-dropdown-menu')) return true
  return false
}

/** 找指针最近的积木边缘（≤18px）；同距离时取更"内层"的（插进容器里，符合秀米心智） */
function findGap(x, y) {
  const ed = store.editor
  if (!ed || ed.isDestroyed) return null
  const pm = ed.view.dom
  const secs = pm.querySelectorAll('section')
  let best = null
  for (const s of secs) {
    const r = s.getBoundingClientRect()
    if (r.width < 2 || r.height < 2) continue
    if (x < r.left - 48 || x > r.right + 48) continue
    const dTop = Math.abs(y - r.top)
    const dBot = Math.abs(y - r.bottom)
    const d = Math.min(dTop, dBot)
    if (d > 18) continue
    let depth = 0
    for (let p = s.parentElement; p && p !== pm; p = p.parentElement) if (p.tagName === 'SECTION') depth++
    if (!best || d < best.d - 3 || (d <= best.d + 3 && depth > best.depth)) {
      best = { el: s, before: dTop <= dBot, d, depth }
    }
  }
  return best
}

function refresh() {
  rafId = 0
  if (!lastMove) return
  const { x, y } = lastMove
  if (suppressed()) { gap.value = null; return }
  const hit = findGap(x, y)
  if (!hit) { gap.value = null; return }
  const r = hit.el.getBoundingClientRect()
  const host = scrollHost()
  const hr = host ? host.getBoundingClientRect() : { top: 0, bottom: window.innerHeight }
  const vy = hit.before ? r.top : r.bottom
  // 只在滚动宿主可视范围内显示（越界=被容器裁掉，绝不画到工具栏上）
  if (vy < hr.top + 2 || vy > hr.bottom - 2) { gap.value = null; return }
  gap.value = {
    el: hit.el,
    before: hit.before,
    vy: Math.round(vy),
    vx: Math.round(r.left),
    vw: Math.round(r.width),
  }
}

function onMove(e) {
  lastMove = { x: e.clientX, y: e.clientY }
  if (!rafId) rafId = requestAnimationFrame(refresh)
}
function onLeave() { gap.value = null }
function onScroll() {
  // 滚动时指示线要跟着走（鼠标没动但内容动了）；指针坐标沿用最后一次
  if (!rafId) rafId = requestAnimationFrame(refresh)
}

function openPicker() {
  const g = gap.value
  if (!g) return
  // 锚点 = 该积木的路径 + before/after（domToSectionPath 给绝对路径，insertBlockByPath 直接吃）
  const ed = store.editor
  let dp = null
  try { dp = domToSectionPath(ed, g.el) } catch {}
  if (!dp) { message.warning('找不到插入位置，请点积木之间的缝隙'); return }
  const label = (g.el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 12) || '积木'
  anchor.value = { path: dp.path, before: g.before, label }
  // 浮层锚在「+」附近（视口坐标），并留在屏幕内
  const popW = 420, popH = 320
  let left = g.vx + g.vw / 2 - popW / 2
  let top = g.vy + 14
  left = Math.max(8, Math.min(window.innerWidth - popW - 8, left))
  if (top + popH > window.innerHeight - 8) top = Math.max(8, g.vy - popH - 14)
  popPos.value = { top: Math.round(top), left: Math.round(left) }
  tab.value = 'basic'
  pickerOpen.value = true
}

function closePicker() {
  pickerOpen.value = false
  anchor.value = null
}

function pick(it) {
  const a = anchor.value
  if (!a) { closePicker(); return }
  const data = parseSectionHtml(it.html)
  if (!data) { message.warning('该组件没有可插入的内容'); return }
  const ok = store.insertBlockByPath(data, a.path, { before: a.before })
  if (ok) {
    message.success(`已插入「${it.name}」`)
    log('CIP_INSERT', { name: it.name, at: a.path.join('.'), before: a.before })
  } else {
    message.warning('插入失败（位置可能已变化）')
  }
  closePicker()
}

function onKey(e) {
  if (e.key === 'Escape' && pickerOpen.value) {
    closePicker()
    e.stopPropagation()
  }
}

// ⚠️ 挂载时序坑（2026-10-30 实测）：本组件是 Editor 的子组件，子 onMounted 先跑，
// 而 PM 的视图 DOM 由 <editor-content> 挂进文档（更晚）—— 此时 scrollHost() 从
// ed.view.dom 向上走不到带 overflow 的祖先，绑定直接落空 → 鼠标怎么移都没「+」。
// 对策：mousemove 一律走 **window 级**（不依赖宿主），只有 scroll 监听需要宿主 ——
// 用「懒绑定 + 重试」拿到就算。
let boundHost = null
function bindHostScroll() {
  if (boundHost) return true
  const host = scrollHost()
  if (!host) return false
  host.addEventListener('scroll', onScroll, true)
  boundHost = host
  return true
}
function onWinDown(e) {
  mouseDown = true
  // 点在画布区域内的按下 → 立刻收掉指示线（别让「+」挡在落点上）
  const t = e.target
  if (t && t.closest && t.closest('.ProseMirror')) gap.value = null
}
function onWinUp() { setTimeout(() => { mouseDown = false }, 60) }
function onWinLeave() { gap.value = null }

onMounted(() => {
  bindHostScroll()
  // PM 视图就绪后再试几次（nextTick + 定时兜底）
  nextTick(() => bindHostScroll())
  const retry = setInterval(() => { if (bindHostScroll()) clearInterval(retry) }, 250)
  setTimeout(() => clearInterval(retry), 5000)
  window.addEventListener('mousemove', onMove, true)
  window.addEventListener('mousedown', onWinDown, true)
  window.addEventListener('mouseup', onWinUp, true)
  window.addEventListener('keydown', onKey, true)
  window.addEventListener('resize', onLeave)
  window.addEventListener('blur', onWinLeave)
})
onBeforeUnmount(() => {
  if (boundHost) {
    boundHost.removeEventListener('scroll', onScroll, true)
    boundHost = null
  }
  window.removeEventListener('mousemove', onMove, true)
  window.removeEventListener('mousedown', onWinDown, true)
  window.removeEventListener('mouseup', onWinUp, true)
  window.removeEventListener('keydown', onKey, true)
  window.removeEventListener('resize', onLeave)
  window.removeEventListener('blur', onWinLeave)
  if (rafId) cancelAnimationFrame(rafId)
})
</script>

<style scoped>
.cip-root { position: static; }

/* 缝隙指示线：fixed + 只在滚动宿主可视范围内显示（refresh 里已裁） */
.cip-line {
  position: fixed;
  height: 0;
  border-top: 2px solid #1a73e8;
  z-index: 60;              /* 低于选中蓝框 500/面板，高于内容（组件已下线，仅存档） */
  pointer-events: none;
}
.cip-plus {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: 2px solid #1a73e8;
  background: #fff;
  color: #1a73e8;
  font-size: 15px;
  font-weight: 700;
  line-height: 1;
  cursor: pointer;
  pointer-events: auto;
  padding: 0;
  box-shadow: 0 2px 8px rgba(26, 115, 232, .25);
}
.cip-plus:hover { background: #1a73e8; color: #fff; }

/* 组件选择浮层 */
.cip-pop {
  position: fixed;
  z-index: 9990;
  width: 420px;
  background: #fff;
  border: 1px solid #e2e6ec;
  border-radius: 10px;
  box-shadow: 0 12px 36px rgba(20, 30, 50, .16);
  overflow: hidden;
}
.cip-pop-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 8px 12px; border-bottom: 1px solid #eef1f5; background: #fafbfd;
}
.cip-pop-title { font-size: 12px; color: #666; }
.cip-pop-close {
  border: none; background: none; font-size: 16px; color: #999;
  cursor: pointer; line-height: 1; padding: 0 4px;
}
.cip-pop-close:hover { color: #333; }
.cip-tabs {
  display: flex; gap: 4px; padding: 8px 10px 0; flex-wrap: wrap;
}
.cip-tab {
  height: 24px; padding: 0 10px; border-radius: 12px; cursor: pointer;
  border: 1px solid #e3e6eb; background: #fff; color: #555; font-size: 11.5px;
}
.cip-tab:hover { border-color: #bcd4fb; color: #1a73e8; }
.cip-tab.on { background: #1a73e8; border-color: #1a73e8; color: #fff; }
.cip-grid {
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px;
  padding: 10px; max-height: 250px; overflow-y: auto;
}
.cip-item {
  display: flex; flex-direction: column; align-items: flex-start; gap: 2px;
  padding: 7px 9px; min-height: 42px; border-radius: 7px; cursor: pointer;
  border: 1px solid #e6e9ee; background: #fff; text-align: left;
}
.cip-item:hover { border-color: #1a73e8; background: #f3f8ff; }
.cip-item-name { font-size: 12px; color: #333; font-weight: 500; }
.cip-item-prev {
  font-size: 10px; color: #999; max-width: 100%;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
</style>
