<template>
  <!-- 浮动工具栏 -->
  <teleport to="body">
    <div
      v-if="visible"
      class="section-toolbar"
      :style="toolbarStyle"
      @mousedown.prevent.stop
    >
      <button v-if="hasImage" class="st-btn" @click="editImage" title="编辑图片（裁剪/滤镜/涂鸦…）">✏️</button>
      <span v-if="hasImage" class="st-sep"></span>
      <button class="st-btn copy" @click="copyBlock" title="复制">📋</button>
      <span class="st-sep"></span>
      <button class="st-btn danger" @click="deleteBlock" title="删除">✕</button>
    </div>
  </teleport>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useEditorStore } from '../../stores/editor'
import { log } from '../../utils/opLog.js'

const emit = defineEmits(['edit-image'])

const props = defineProps({
  editor: { type: Object, required: true },
})

const store = useEditorStore()

const visible = ref(false)
const toolbarStyle = ref({})
const canMoveUp = ref(false)
const canMoveDown = ref(false)

// 选中积木含图片时显示"编辑图片"按钮
const hasImage = computed(() => {
  const data = store.getActiveSectionData()
  return !!(data && data.html && /<img/i.test(data.html))
})
function editImage() {
  emit('edit-image')
}

let activeSectionPos = null
let lastHighlightedEl = null

/**
 * 从光标位置向上查找最近的 section 节点
 */
function findActiveSection() {
  const ed = props.editor
  if (!ed || ed.isDestroyed) return null

  const { from } = ed.state.selection
  if (from === undefined || from === null) return null

  const doc = ed.state.doc
  const resolved = doc.resolve(from)

  for (let d = resolved.depth; d > 0; d--) {
    const node = resolved.node(d)
    if (node.type.name === 'section') {
      return { pos: resolved.before(d), node }
    }
  }

  let pos = from
  while (pos > 0) {
    const node = doc.nodeAt(pos)
    if (node && node.type.name === 'section') {
      return { pos, node }
    }
    pos--
  }

  return null
}

/**
 * 高亮 section 的 DOM 元素
 */
function highlightSection(pos) {
  clearHighlight()
  const ed = props.editor
  if (!ed || pos === null) return

  const dom = ed.view.nodeDOM(pos)
  if (!dom) return

  let el = dom
  if (el.tagName !== 'SECTION') {
    el = el.closest?.('section')
  }
  if (!el || !el.parentNode) return

  el.classList.add('sec-highlight')
  lastHighlightedEl = el
  return el
}

function clearHighlight() {
  if (lastHighlightedEl) {
    document.querySelectorAll('.sec-highlight').forEach(el => el.classList.remove('sec-highlight'))
  }
  lastHighlightedEl = null
}

/**
 * 更新工具栏位置
 */
function updateToolbar() {
  const ed = props.editor
  if (!ed || ed.isDestroyed) {
    hideToolbar()
    return
  }

  // 嵌套选中优先：编辑器内点击嵌套积木/图层面板选中时，不覆盖 activeSectionPath
  if (store.activeSectionPath && store.activeSectionPath.length) return

  const result = findActiveSection()
  if (!result) {
    hideToolbar()
    return
  }

  activeSectionPos = result.pos
  const el = highlightSection(result.pos)
  if (!el) {
    hideToolbar()
    return
  }

  const rect = el.getBoundingClientRect()
  if (!rect || rect.width === 0) {
    hideToolbar()
    return
  }

  store.activeSectionPos = result.pos
  store.activeSectionPath = null
  updateMoveState()

  toolbarStyle.value = {
    top: `${Math.max(rect.top + window.scrollY - 40, 6)}px`,
    left: `${rect.left + rect.width / 2}px`,
  }

  visible.value = true
}

function updateMoveState() {
  canMoveUp.value = store.canMoveAdjacent(-1)
  canMoveDown.value = store.canMoveAdjacent(1)
}

function hideToolbar() {
  visible.value = false
  if (!store.activeSectionDom) {
    activeSectionPos = null
    store.activeSectionPos = null
  }
  clearHighlight()
}

// ===== 操作（全部走积木树，不做 HTML 剪切粘贴） =====

function moveUp() {}
function moveDown() {}

function deleteBlock() {
  // 先记录删除前路径（删除后选中态已清空）
  const path = store.getActivePath()
  const ok = store.deleteActiveBlock()
  log('BLOCK_DELETE', { path: path ? path.join('.') : null, ok })
  if (ok) {
    hideToolbar()
    return
  }
  // 兜底：顶层 pos 删除
  if (activeSectionPos === null) return
  const node = props.editor.state.doc.nodeAt(activeSectionPos)
  if (!node) return
  const size = node.nodeSize
  props.editor.commands.deleteRange({
    from: activeSectionPos,
    to: activeSectionPos + size,
  })
  hideToolbar()
}

async function copyBlock() {
  const ok = await store.copyActiveBlock()
  log('BLOCK_COPY', { path: store.getActivePath(), ok })
}

// ===== 事件绑定 =====

function onSelectionUpdate() {
  if (!props.editor || props.editor.isDestroyed) return
  if (store.activeSectionDom) return
  nextTick(updateToolbar)
}

function onClickOutside(e) {
  if (!visible.value) return
  if (e.target.closest('.section-toolbar')) return
  if (lastHighlightedEl && (lastHighlightedEl === e.target || lastHighlightedEl.contains(e.target))) return
  hideToolbar()
}

/**
 * 点击 ProseMirror 中的 section 时选中它
 */
function onMouseDown(event) {
  if (!props.editor || props.editor.isDestroyed) return
  if (!event.target) return

  let el = event.target
  while (el && el !== document.body) {
    if (el.tagName === 'SECTION' && el.closest('.ProseMirror')) {
      clearHighlight()
      el.classList.add('sec-highlight')
      lastHighlightedEl = el

      const view = props.editor.view
      try {
        const domPos = view.posAtDOM(el, 0)
        if (domPos !== null && domPos !== undefined) {
          const doc = view.state.doc
          const resolved = doc.resolve(domPos)
          for (let d = resolved.depth; d > 0; d--) {
            const node = resolved.node(d)
            if (node && node.type.name === 'section') {
              activeSectionPos = resolved.before(d)
              store.activeSectionPos = activeSectionPos
              store.activeSectionPath = null
              updateMoveState()
              const rect = el.getBoundingClientRect()
              if (rect && rect.width > 0) {
                toolbarStyle.value = {
                  top: `${Math.max(rect.top + window.scrollY - 40, 6)}px`,
                  left: `${rect.left + rect.width / 2}px`,
                }
                visible.value = true
              }
              return
            }
          }
        }
      } catch {}

      activeSectionPos = -1
      store.activeSectionPos = -1
      canMoveUp.value = false
      canMoveDown.value = false
      const rect = el.getBoundingClientRect()
      if (rect && rect.width > 0) {
        toolbarStyle.value = {
          top: `${Math.max(rect.top + window.scrollY - 40, 6)}px`,
          left: `${rect.left + rect.width / 2}px`,
        }
        visible.value = true
      }
      return
    }
    el = el.parentElement
  }
}

// 监听 store 中 activeSectionDom 的变化
watch(() => store.activeSectionDom, (el) => {
  if (!el) {
    hideToolbar()
    return
  }

  // 嵌套选中优先：已有 activeSectionPath 时只更新工具栏位置，不覆盖选中
  if (store.activeSectionPath && store.activeSectionPath.length) {
    lastHighlightedEl = el
    nextTick(updateToolbarPosition)
    return
  }

  document.querySelectorAll('section[data-selected]').forEach(s => {
    delete s.dataset.selected
  })

  if (!document.body.contains(el)) return

  el.dataset.selected = 'true'
  lastHighlightedEl = el

  const ed = props.editor
  if (ed && ed.view) {
    try {
      const domPos = ed.view.posAtDOM(el, 0)
      if (domPos !== null && domPos !== undefined) {
        const resolved = ed.view.state.doc.resolve(domPos)
        for (let d = resolved.depth; d > 0; d--) {
          if (resolved.node(d).type.name === 'section') {
            activeSectionPos = resolved.before(d)
            store.activeSectionPos = activeSectionPos
            store.activeSectionPath = null
            break
          }
        }
      }
    } catch {}
  }

  nextTick(updateToolbarPosition)
})

/**
 * 仅更新工具栏位置（不重新查找）
 */
function updateToolbarPosition() {
  if (!lastHighlightedEl) { hideToolbar(); return }

  const rect = lastHighlightedEl.getBoundingClientRect()
  if (!rect || rect.width === 0) { hideToolbar(); return }

  updateMoveState()

  toolbarStyle.value = {
    top: `${Math.max(rect.top + window.scrollY - 40, 6)}px`,
    left: `${rect.left + rect.width / 2}px`,
  }
  visible.value = true
}

onMounted(() => {
  if (props.editor) {
    props.editor.on('selectionUpdate', onSelectionUpdate)
  }
  document.addEventListener('mousedown', onClickOutside)
  // 同元素重复点击（选中态未变，watch 不触发）→ 重新定位显示工具栏
  document.addEventListener('sg-section-tap', onSectionTap)
})

onBeforeUnmount(() => {
  if (props.editor) {
    props.editor.off('selectionUpdate', onSelectionUpdate)
  }
  document.removeEventListener('mousedown', onClickOutside)
  document.removeEventListener('sg-section-tap', onSectionTap)
  clearHighlight()
})

/**
 * 重复点击已选中的积木：activeSectionDom 引用未变 → watch 不触发，
 * 由 Editor.vue 派发 sg-section-tap 事件，这里用事件携带的元素重新定位
 */
function onSectionTap(e) {
  const el = e.detail && e.detail.el
  if (!el || !document.body.contains(el)) return
  if (store.activeSectionPath && store.activeSectionPath.length) {
    // 嵌套选中：只更新位置（不覆盖 activeSectionPath）
    lastHighlightedEl = el
    nextTick(updateToolbarPosition)
    return
  }
  lastHighlightedEl = el
  nextTick(updateToolbarPosition)
}
</script>

<style>
/* 高亮样式 — 全局生效 */
.sec-highlight {
  outline: 2.5px solid #1a73e8 !important;
  outline-offset: 1px;
  border-radius: 6px;
  position: relative;
  transition: outline-color 0.12s;
  background-color: rgba(26, 115, 232, 0.04) !important;
}

/* 浮动工具栏 */
.section-toolbar {
  position: fixed;
  z-index: 99999;
  display: flex;
  align-items: center;
  gap: 2px;
  background: #fff;
  border: 1px solid #d0d5dd;
  border-radius: 8px;
  padding: 3px 5px;
  box-shadow: 0 3px 14px rgba(0, 0, 0, 0.13);
  pointer-events: auto;
}

.st-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border: none;
  border-radius: 6px;
  background: transparent;
  cursor: pointer;
  font-size: 12px;
  color: #555;
  transition: background 0.08s;
}
.st-btn:hover:not(:disabled) {
  background: #e8f0fe;
  color: #1a73e8;
}
.st-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}
.st-btn.danger:hover {
  background: #fce4ec;
  color: #d32f2f;
}

.st-sep {
  width: 1px;
  height: 18px;
  background: #e0e0e0;
  margin: 0 2px;
  flex-shrink: 0;
}
</style>
