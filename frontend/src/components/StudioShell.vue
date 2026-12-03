<template>
  <Teleport to="body">
    <Transition name="sshell">
      <div
        v-if="visible"
        ref="rootEl"
        class="sshell"
        :class="[`sshell--${mode}`, `sshell--${tone}`]"
        :style="shellStyle"
      >
        <!-- 拖拽/形态条：极薄一条，不与子组件自己的工具条抢视觉 -->
        <div class="sshell-bar" @pointerdown="onDragStart">
          <span class="sshell-grip" title="拖动移动面板"><i /><i /><i /><i /><i /><i /></span>
          <span v-if="title" class="sshell-title">{{ title }}</span>
          <span class="sshell-bar-fill" />
          <button
            v-for="m in MODES"
            :key="m.key"
            class="sshell-mode"
            :class="{ active: mode === m.key }"
            :title="m.tip"
            @pointerdown.stop
            @click="setMode(m.key)"
          >{{ m.label }}</button>
          <button class="sshell-close" title="关闭（Esc）" @pointerdown.stop @click="requestClose">✕</button>
        </div>

        <!-- 左侧（dock 形态拖宽度） -->
        <div v-if="mode === 'dock'" class="sshell-edge sshell-edge--l" @pointerdown.stop="onResizeStart($event, 'left')" />
        <!-- 右下角缩放 -->
        <div v-if="mode === 'float'" class="sshell-corner" @pointerdown.stop="onResizeStart($event, 'corner')" title="拖动缩放" />

        <div class="sshell-body">
          <slot />
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
/**
 * 通用「工作室外壳」——积木动画 / PPT 板等工作台共用。
 *
 * 为什么有这个东西：原来这些工作台点开就是 `position:fixed; inset:0` 全屏，
 * 编辑器和文章被整个盖住 —— 改动画时看不见真实版面，只能反复"应用到文章 → 关掉 → 看 → 再打开"。
 * 现在改成三形态，**默认浮窗**（编辑器仍可见可点，无遮罩），需要大画布时再主动全屏：
 *   float  浮窗：可拖、可缩放（默认）
 *   dock   停靠：贴右，可拖左边缘改宽度
 *   max    最大化：inset 8px（原来那种全屏，但现在是用户主动选的）
 *
 * 形态与尺寸按 tone 分组记忆（`cs_studio_shell`），下次打开还是上次的样子。
 * Esc：max → float（不丢工作）；float/dock → 请求关闭。
 */
import { ref, computed, watch, onBeforeUnmount, nextTick } from 'vue'
import { getSync, set as saveSetting } from '../utils/userSettings'

const props = defineProps({
  visible: { type: Boolean, default: false },
  title: { type: String, default: '' },
  tone: { type: String, default: 'dark' },        // dark | light（只影响这条外壳的配色）
  defaultMode: { type: String, default: 'float' },
  /** 记忆分组：不同工作台各记各的尺寸 */
  storageKey: { type: String, default: 'studio' },
  minWidth: { type: Number, default: 420 },
  minHeight: { type: Number, default: 320 },
})
const emit = defineEmits(['update:visible', 'close'])

const MODES = [
  { key: 'dock', label: '停靠', tip: '贴到右侧（编辑器仍可见）' },
  { key: 'float', label: '浮窗', tip: '浮动窗口，可拖动缩放' },
  { key: 'max', label: '全屏', tip: '铺满屏幕（需要大画布时用）' },
]

const rootEl = ref(null)
const mode = ref(props.defaultMode)
const pos = ref({ x: 0, y: 0, w: 900, h: 640 })
const dockW = ref(640)

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v))

function viewport() {
  return { w: window.innerWidth, h: window.innerHeight }
}

/** 首次打开时给一个"偏右、留出左侧编辑器"的默认位置 —— 而不是居中盖住文章 */
function ensureDefaultPos() {
  const { w, h } = viewport()
  const wantW = Math.min(1000, Math.round(w * 0.66))
  const wantH = Math.min(760, Math.round(h * 0.78))
  pos.value = {
    w: wantW,
    h: wantH,
    x: Math.round((w - wantW) / 2) + 60,
    y: Math.max(12, Math.round((h - wantH) / 2) - 10),
  }
}

const shellStyle = computed(() => {
  if (mode.value === 'max') return {}
  if (mode.value === 'dock') {
    return { width: `${dockW.value}px`, top: '8px', bottom: '8px', right: '8px', left: 'auto' }
  }
  return {
    left: `${pos.value.x}px`,
    top: `${pos.value.y}px`,
    width: `${pos.value.w}px`,
    height: `${pos.value.h}px`,
    right: 'auto',
    bottom: 'auto',
  }
})

// ---------- 记忆 ----------
function loadPref() {
  const p = getSync('cs_studio_shell', null)
  const mine = p && p[props.storageKey]
  if (!mine) { ensureDefaultPos(); return }
  if (MODES.some((m) => m.key === mine.mode)) mode.value = mine.mode
  if (mine.dockW) dockW.value = mine.dockW
  if (mine.pos && typeof mine.pos.w === 'number') {
    pos.value = { ...pos.value, ...mine.pos }
  } else {
    ensureDefaultPos()
  }
}

let saveTimer = null
function remember() {
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = setTimeout(() => {
    const p = getSync('cs_studio_shell', {}) || {}
    // 「全屏」只是临时手段：别把 max 记成下次的默认形态，
    // 否则用户为了拖一下大画布点了全屏，下次打开又是全屏（正是他抱怨的那种体验）
    p[props.storageKey] = {
      mode: mode.value === 'max' ? 'float' : mode.value,
      dockW: dockW.value,
      pos: pos.value,
    }
    saveSetting('cs_studio_shell', p)
  }, 400)
}

function setMode(m) {
  mode.value = m
  remember()
}

// ---------- 打开时夹到视口内 ----------
function fitInViewport() {
  const { w, h } = viewport()
  if (mode.value === 'float') {
    pos.value.w = clamp(pos.value.w, props.minWidth, Math.max(props.minWidth, w - 24))
    pos.value.h = clamp(pos.value.h, props.minHeight, Math.max(props.minHeight, h - 24))
    pos.value.x = clamp(pos.value.x, 8, Math.max(8, w - pos.value.w - 8))
    pos.value.y = clamp(pos.value.y, 8, Math.max(8, h - pos.value.h - 8))
  }
  dockW.value = clamp(dockW.value, props.minWidth, Math.max(props.minWidth, w - 80))
}

// ---------- 拖动 / 缩放 ----------
// ⚠️ `dragging` 必须在下面那个 `{ immediate: true }` 的 watch **之前**声明：
//    immediate 会在 setup 期间立刻跑一次（visible 默认 false → 走 stopDrag() → 读 dragging），
//    声明在后面就是 TDZ：`Cannot access 'dragging' before initialization`（2026-11-02 修）。
let dragging = null

watch(() => props.visible, (v) => {
  if (v) {
    loadPref()
    nextTick(fitInViewport)
  } else {
    stopDrag()
  }
}, { immediate: true })

function onDragStart(e) {
  if (mode.value === 'max') return
  if (mode.value === 'dock') return        // 停靠形态位置固定，拖拽无意义
  if (e.button !== undefined && e.button !== 0) return
  dragging = { kind: 'move', sx: e.clientX, sy: e.clientY, ox: pos.value.x, oy: pos.value.y }
  bind()
  e.preventDefault()
}

function onResizeStart(e, edge) {
  if (e.button !== undefined && e.button !== 0) return
  dragging = {
    kind: edge, sx: e.clientX, sy: e.clientY,
    ox: pos.value.x, oy: pos.value.y, ow: pos.value.w, oh: pos.value.h,
    owDock: dockW.value,
  }
  bind()
  e.preventDefault()
}

function onMove(e) {
  if (!dragging) return
  const dx = e.clientX - dragging.sx
  const dy = e.clientY - dragging.sy
  const { w, h } = viewport()
  if (dragging.kind === 'move') {
    pos.value.x = clamp(dragging.ox + dx, 8, Math.max(8, w - pos.value.w - 8))
    pos.value.y = clamp(dragging.oy + dy, 8, Math.max(8, h - pos.value.h - 8))
  } else if (dragging.kind === 'corner') {
    pos.value.w = clamp(dragging.ow + dx, props.minWidth, w - pos.value.x - 8)
    pos.value.h = clamp(dragging.oh + dy, props.minHeight, h - pos.value.y - 8)
  } else if (dragging.kind === 'left') {
    // 往左拖 = 变宽（右边缘固定）
    dockW.value = clamp(dragging.owDock - dx, props.minWidth, w - 80)
  }
}

function onUp() {
  if (dragging) { remember(); stopDrag() }
}

function bind() {
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', onUp)
  window.addEventListener('pointercancel', onUp)
}

function stopDrag() {
  dragging = null
  window.removeEventListener('pointermove', onMove)
  window.removeEventListener('pointerup', onUp)
  window.removeEventListener('pointercancel', onUp)
}

// ---------- 键盘 ----------
function onKey(e) {
  if (!props.visible) return
  if (e.key !== 'Escape') return
  // naive-ui 的下拉/弹窗自己要用 Esc：让路，否则"先关下拉"变成"关掉整个工作台"
  if (document.querySelector('.n-base-select-menu, .n-popselect-menu, .n-dropdown-menu, .n-modal')) return

  if (mode.value === 'max') {
    // 全屏一律退回浮窗 —— 这一步不丢任何东西，所以不看焦点在哪
    // （用户很可能刚在"宽 640"这类输入框里改完数值就直接按了 Esc）
    setMode('float')
    e.stopPropagation()
    return
  }
  // 浮窗/停靠：关闭会丢掉"还没应用到文章"的编辑，所以只有在**没在输入**时才关
  const t = e.target
  if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return
  requestClose()
  e.stopPropagation()
}

function requestClose() {
  emit('close')
  emit('update:visible', false)
}

watch(() => props.visible, (v) => {
  if (v) window.addEventListener('keydown', onKey, true)
  else window.removeEventListener('keydown', onKey, true)
}, { immediate: true })

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey, true)
  stopDrag()
})
</script>

<style scoped>
.sshell {
  position: fixed;
  z-index: 99990;
  display: flex;
  flex-direction: column;
  border-radius: 12px;
  overflow: hidden;
  /* 浮窗形态靠阴影和描边区分层次，不盖遮罩 */
  box-shadow: 0 10px 48px rgba(0, 0, 0, 0.34), 0 2px 8px rgba(0, 0, 0, 0.18);
}
.sshell--max { inset: 8px; border-radius: 12px; }
.sshell--dark { background: #1e1e1e; border: 1px solid #3a3a3a; color: #ccc; }
.sshell--light { background: #fff; border: 1px solid #e4e6eb; color: #333; }

/* 顶部：极薄一条，只放拖拽点 + 形态 + 关闭；标题可选 */
.sshell-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 26px;
  padding: 0 6px 0 8px;
  flex-shrink: 0;
  cursor: move;
  user-select: none;
}
.sshell--dark .sshell-bar { background: #171717; border-bottom: 1px solid #2c2c2c; }
.sshell--light .sshell-bar { background: #f6f7f9; border-bottom: 1px solid #ececf0; }
.sshell--max .sshell-bar { cursor: default; }
.sshell--dock .sshell-bar { cursor: default; }

.sshell-grip { display: grid; grid-template-columns: repeat(3, 2px); gap: 2px; opacity: 0.5; }
.sshell-grip i { width: 2px; height: 2px; border-radius: 50%; background: currentColor; }
.sshell-title { font-size: 11.5px; font-weight: 600; letter-spacing: 0.2px; opacity: 0.85; }
.sshell-bar-fill { flex: 1; }

.sshell-mode {
  font-size: 11px;
  line-height: 1;
  padding: 4px 8px;
  border-radius: 5px;
  border: 1px solid transparent;
  background: transparent;
  color: inherit;
  opacity: 0.62;
  cursor: pointer;
}
.sshell-mode:hover { opacity: 1; }
.sshell--dark .sshell-mode:hover { background: #2a2a2a; }
.sshell--light .sshell-mode:hover { background: #e9ecf1; }
.sshell-mode.active { opacity: 1; }
.sshell--dark .sshell-mode.active { background: #12324a; border-color: #2d6f9e; color: #cfe6ff; }
.sshell--light .sshell-mode.active { background: #e3edff; border-color: #b7d0f8; color: #1a5fd0; }

.sshell-close {
  width: 22px; height: 20px;
  border-radius: 5px;
  border: 1px solid transparent;
  background: transparent;
  color: inherit;
  opacity: 0.66;
  cursor: pointer;
  font-size: 11px;
  line-height: 1;
}
.sshell-close:hover { opacity: 1; }
.sshell--dark .sshell-close:hover { background: #4a2020; border-color: #7a3232; color: #ffb4b4; }
.sshell--light .sshell-close:hover { background: #fdecec; border-color: #f3c2c2; color: #c22; }

.sshell-body { flex: 1; min-height: 0; display: flex; flex-direction: column; overflow: hidden; }

/* 拖拽热区 */
.sshell-edge { position: absolute; top: 26px; bottom: 0; width: 8px; z-index: 5; cursor: ew-resize; }
.sshell-edge--l { left: -2px; }
.sshell-edge:hover { background: linear-gradient(90deg, rgba(0, 120, 212, 0.35), transparent); }
.sshell-corner {
  position: absolute; right: 0; bottom: 0; width: 18px; height: 18px;
  cursor: nwse-resize; z-index: 5;
}
.sshell-corner::after {
  content: ''; position: absolute; right: 3px; bottom: 3px; width: 8px; height: 8px;
  border-right: 2px solid currentColor; border-bottom: 2px solid currentColor;
  opacity: 0.32;
}

/* 打开过渡：从略小略透明淡入，别"啪"一下糊满屏幕 */
.sshell-enter-active, .sshell-leave-active { transition: opacity 0.16s ease, transform 0.16s ease; }
.sshell-enter-from, .sshell-leave-to { opacity: 0; transform: scale(0.985); }
</style>
