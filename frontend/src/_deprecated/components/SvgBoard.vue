<template>
  <div class="sb" v-if="visible" @mousedown.stop @contextmenu.prevent>
    <!-- 顶部工具栏 -->
    <div class="sb-top">
      <span class="sb-title">🎬 SVG 画板（动画层 + 内容层 + 转场）</span>
      <div class="sb-tools">
        <button class="sb-btn" @click="previewNow">▶ 预览</button>
        <button class="sb-btn sb-btn-primary" @click="applyToArticle">💾 应用到文章</button>
        <button class="sb-btn" @click="exportCode">📋 导出代码</button>
        <button class="sb-btn sb-btn-close" @click="close">✕ 返回</button>
      </div>
    </div>

    <!-- 画板设置条 -->
    <div class="sb-bar">
      <span>宽高比</span>
      <select class="sb-input sb-ratio" v-model="board.ratio" @change="onRatio">
        <option value="16:9">16:9</option>
        <option value="1:1">1:1</option>
        <option value="9:16">9:16</option>
        <option value="custom">自定义</option>
      </select>
      <span>背景</span>
      <input type="color" class="sb-color" v-model="board.bg" @change="apply" />
      <span>宽</span>
      <input type="number" min="200" max="800" class="sb-input sb-num" v-model.number="board.width" @change="apply" />
      <span>高</span>
      <input type="number" min="100" max="800" class="sb-input sb-num" v-model.number="board.height" @change="apply" />
      <span class="sb-hint">（元素坐标基于画板尺寸）</span>
    </div>

    <!-- 上下两区：动画层 / 内容层 -->
    <div class="sb-body">
      <div class="sb-zone" :class="{ active: activeZone === 'cover' }" @click="activeZone = 'cover'">
        <div class="sb-zone-head">
          <span class="sb-zone-tag cover">◎ 动画层（封面）</span>
          <span class="sb-zone-desc">用户第一眼看到的内容，转场后消失</span>
        </div>
        <canvas-zone :zone="zoneLayers('cover')" :selected-id="selId('cover')" @select="(id) => sel('cover', id)" @drag="(l, x, y) => drag('cover', l, x, y)" :bg="board.bg" :w="board.width" :h="board.height" />
      </div>

      <div class="sb-zone" :class="{ active: activeZone === 'content' }" @click="activeZone = 'content'">
        <div class="sb-zone-head">
          <span class="sb-zone-tag content">○ 内容层（展开后）</span>
          <span class="sb-zone-desc">转场结束后显示的内容</span>
        </div>
        <canvas-zone :zone="zoneLayers('content')" :selected-id="selId('content')" @select="(id) => sel('content', id)" @drag="(l, x, y) => drag('content', l, x, y)" :bg="board.bg" :w="board.width" :h="board.height" />
      </div>
    </div>

    <!-- 添加元素 + 当前区图层 -->
    <div class="sb-bottom">
      <div class="sb-addrow">
        <span class="sb-label">添加到「{{ activeZone === 'cover' ? '动画层' : '内容层' }}」:</span>
        <button class="sb-add" @click="openGallery">🖼 图片</button>
        <button class="sb-add" @click="svgLibVisible = true">🧩 图形库</button>
        <button class="sb-add" @click="pickSvg">⬆ SVG</button>
        <button class="sb-add" @click="addLayer('text')">🔤 文字</button>
        <button class="sb-add" @click="addLayer('rect')">▭ 矩形</button>
        <button class="sb-add" @click="addLayer('circle')">◯ 圆形</button>
        <input ref="svgInput" type="file" accept=".svg" style="display:none" @change="onSvgFile" />
      </div>
      <div class="sb-layers">
        <span class="sb-label">图层（{{ activeZone === 'cover' ? '动画层' : '内容层' }} · {{ zoneLayers(activeZone).length }}）:</span>
        <div
          v-for="l in zoneLayers(activeZone)"
          :key="l.id"
          class="sb-li"
          :class="{ active: selId(activeZone) === l.id }"
          @click="sel(activeZone, l.id)"
        >
          <span class="sb-li-type">{{ layerIcon(l) }}</span>
          <span class="sb-li-name">{{ layerName(l) }}</span>
          <button class="sb-li-del" @click="removeLayer(l.id)">✕</button>
        </div>
        <span v-if="!zoneLayers(activeZone).length" class="sb-empty">（空）点上方按钮添加元素</span>
      </div>
    </div>

    <!-- 转场设置 -->
    <div class="sb-trans">
      <span class="sb-label">▼ 转场设置</span>
      <span>触发</span>
      <select class="sb-input" v-model="trans.trigger" @change="apply">
        <option value="click">点击展开（公众号可用）</option>
        <option value="auto">自动展开</option>
      </select>
      <span>效果</span>
      <select class="sb-input" v-model="trans.effect" @change="apply">
        <option v-for="e in BOARD_TRANSITIONS" :key="e.value" :value="e.value">{{ e.name }}</option>
      </select>
      <span>时长</span>
      <input type="number" min="100" step="100" class="sb-input sb-num" v-model.number="trans.duration" @change="apply" />
      <span>ms</span>
      <span>缓动</span>
      <select class="sb-input sb-ease" v-model="trans.easing" @change="apply">
        <option value="ease">ease</option>
        <option value="linear">linear</option>
        <option value="ease-in">ease-in</option>
        <option value="ease-out">ease-out</option>
        <option value="ease-in-out">ease-in-out</option>
      </select>
      <label v-if="trans.trigger === 'auto'" class="sb-delay">
        自动延迟
        <input type="number" min="0" step="100" class="sb-input sb-num" v-model.number="trans.delay" @change="apply" /> ms
      </label>
    </div>

    <!-- 图库弹窗 -->
    <n-modal v-model:show="galleryVisible" title="🖼 选择图片" style="width: 620px;" preset="card">
      <GalleryPicker @insert="onGalleryInsert" :columns="3" />
    </n-modal>

    <!-- SVG 图形库弹窗（webtopo 素材） -->
    <n-modal v-model:show="svgLibVisible" title="🧩 SVG 图形库（点击添加到当前层）" style="width: 640px;" preset="card">
      <div class="sb-lib">
        <div v-for="(svg, name) in svgLib" :key="name" class="sb-lib-item" @click="addSvgLayer(svg, name)" :title="name">
          <div class="sb-lib-thumb" v-html="svg"></div>
          <div class="sb-lib-name">{{ name.replace('.svg', '') }}</div>
        </div>
      </div>
    </n-modal>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onBeforeUnmount } from 'vue'
import { useEditorStore } from '../stores/editor'
import { BOARD_TRANSITIONS, sceneLayerToHtml, svgboardToHtml } from './animPresets.js'
import GalleryPicker from './GalleryPicker.vue'
import { useMessage } from 'naive-ui'
import { log } from '../utils/opLog.js'

const props = defineProps({ visible: { type: Boolean, default: false } })
const emit = defineEmits(['update:visible', 'applied'])
const editorStore = useEditorStore()
const message = useMessage()

// ===== 数据 =====
let uidCounter = 0
const nextUid = () => ++uidCounter

function newLayer(type) {
  const zone = zoneLayers(activeZone.value)
  const n = zone.length
  const base = {
    id: 'ly' + nextUid(),
    type,
    x: 20 + (n % 3) * 40,
    y: 20 + (n % 2) * 40,
    w: type === 'text' ? 160 : 120,
    h: type === 'text' ? 40 : 90,
  }
  if (type === 'text') { base.text = '文字'; base.fontSize = 20; base.color = '#333333' }
  if (type === 'rect' || type === 'circle') { base.color = '#0078d4'; base.radius = 8 }
  return base
}

const board = reactive({
  type: 'svgboard',
  id: 'sgb' + Date.now().toString(36),
  ratio: '16:9',
  bg: '#ffffff',
  width: 640,
  height: 360,
  pages: [{
    cover: { layers: [] },
    content: { layers: [] },
    transition: { trigger: 'click', effect: 'fade', duration: 800, easing: 'ease-out', delay: 1200 },
  }],
})

const activeZone = ref('cover')
const selMap = reactive({ cover: null, content: null })

const page = computed(() => board.pages[0])
const trans = computed(() => page.value.transition)
function zoneLayers(zone) { return page.value[zone].layers }
function selId(zone) { return selMap[zone] }
function sel(zone, id) { selMap[zone] = id }
function layerName(l) { return { image: '图片', text: '文字', rect: '矩形', circle: '圆形', svg: 'SVG' }[l.type] + '' }
function layerIcon(l) { return { image: '🖼', text: '🔤', rect: '▭', circle: '◯', svg: '🧩' }[l.type] }

// ===== 图层操作 =====
function addLayer(type) {
  const l = newLayer(type)
  zoneLayers(activeZone.value).push(l)
  sel(activeZone.value, l.id)
  apply()
}
function removeLayer(id) {
  const zone = zoneLayers(activeZone.value)
  const idx = zone.findIndex(l => l.id === id)
  if (idx >= 0) zone.splice(idx, 1)
  if (selMap[activeZone.value] === id) selMap[activeZone.value] = null
  apply()
}

// ===== 键盘：Delete/Backspace 删选中元素；Ctrl+Z 还原刚删的（防误删） =====
// 注册在 window 捕获阶段：先于编辑器全局的 document 捕获处理器，
// 免得在画板里按 Delete 把正文里选中的积木删掉
let lastDeleted = null
function isTypingEl(el) {
  return !!el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT' || el.isContentEditable === true)
}
function onBoardKeydown(e) {
  if (!props.visible) return
  if (isTypingEl(document.activeElement)) return
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && (e.key === 'z' || e.key === 'Z')) {
    if (lastDeleted) {
      const { index, layer, zone } = lastDeleted
      lastDeleted = null
      const list = zoneLayers(zone)
      list.splice(Math.max(0, Math.min(index, list.length)), 0, layer)
      sel(zone, layer.id)
      apply()
      e.preventDefault()
      e.stopPropagation()
      message.success('已还原上次删除的元素')
    }
    return
  }
  if (e.key !== 'Delete' && e.key !== 'Backspace') return
  const zone = activeZone.value
  const id = selMap[zone]
  if (!id) return
  const list = zoneLayers(zone)
  const idx = list.findIndex(l => l.id === id)
  if (idx < 0) return
  e.preventDefault()
  e.stopPropagation()
  lastDeleted = { index: idx, zone, layer: JSON.parse(JSON.stringify(list[idx])) }
  removeLayer(id)
  message.success('已删除元素（Ctrl+Z 可还原）')
}
window.addEventListener('keydown', onBoardKeydown, true)
onBeforeUnmount(() => { window.removeEventListener('keydown', onBoardKeydown, true) })
function drag(zone, l, x, y) {
  l.x = x
  l.y = y
  apply()
}

// ===== 导入 =====
const galleryVisible = ref(false)
function openGallery() { galleryVisible.value = true }
function onGalleryInsert(img) {
  const url = img.filepath.startsWith('/') ? img.filepath : '/uploads/' + img.filename
  const l = newLayer('image')
  l.src = url
  l.w = 240
  l.h = 160
  zoneLayers(activeZone.value).push(l)
  sel(activeZone.value, l.id)
  apply()
  galleryVisible.value = false
}
const svgInput = ref(null)
function pickSvg() { svgInput.value && svgInput.value.click() }
function onSvgFile(e) {
  const file = e.target.files && e.target.files[0]
  e.target.value = ''
  if (!file) return
  const reader = new FileReader()
  reader.onload = () => {
    const svg = String(reader.result || '')
    if (!/<svg[\s>]/i.test(svg)) { message.warning('不是有效的 SVG 文件'); return }
    const l = newLayer('svg')
    l.svg = svg
    zoneLayers(activeZone.value).push(l)
    sel(activeZone.value, l.id)
    apply()
  }
  reader.readAsText(file)
}

// SVG 图形库（webtopo-svgeditor 素材，MIT）
const svgLibVisible = ref(false)
const svgLib = import.meta.glob('../assets/svg-library/*.svg', { query: '?raw', import: 'default', eager: true })
function addSvgLayer(svgContent, name) {
  const l = newLayer('svg')
  l.svg = svgContent
  l.name = name.replace('.svg', '')
  zoneLayers(activeZone.value).push(l)
  sel(activeZone.value, l.id)
  apply()
  svgLibVisible.value = false
  message.success('已添加图形到' + (activeZone.value === 'cover' ? '动画层' : '内容层'))
}

// ===== 画板设置 =====
function onRatio() {
  const r = { '16:9': [640, 360], '1:1': [480, 480], '9:16': [360, 640], custom: [board.width, board.height] }
  const wh = r[board.ratio]
  if (wh) { board.width = wh[0]; board.height = wh[1] }
  apply()
}

// ===== 应用 / 预览 / 导出 =====
function apply() {
  editorStore.setActiveSectionAnim({ ...board, pages: [{ cover: { layers: JSON.parse(JSON.stringify(page.value.cover.layers)) }, content: { layers: JSON.parse(JSON.stringify(page.value.content.layers)) }, transition: { ...page.value.transition } }] })
}
function applyToArticle() {
  apply()
  emit('applied')
  message.success('✅ SVG 画板已应用到文章')
}
function previewNow() {
  apply()
  message.success('已在编辑器内应用，可点击封面测试转场；「应用到文章」后导出公众号即可播')
}
function exportCode() {
  apply()
  const inner = svgboardToHtml({ ...board, pages: [{ ...page.value, cover: { layers: page.value.cover.layers }, content: { layers: page.value.content.layers } }] })
  const style = `position:relative;width:${board.width}px;height:${board.height}px;overflow:hidden;background:${board.bg};border-radius:8px;`
  const html = `<section style="${style}">${inner}</section>`
  navigator.clipboard.writeText(html).then(() => message.success('✅ 公众号代码已复制（SVG 画板 + 转场）')).catch(() => message.warning('复制失败'))
  log('SVGBOARD_EXPORT', { w: board.width, h: board.height })
}

function close() {
  emit('update:visible', false)
}

// ===== 打开：载入 =====
function open() {
  const a = editorStore.getActiveSectionAnim()
  if (a && a.type === 'svgboard') {
    board.id = a.id || board.id
    board.ratio = a.ratio || '16:9'
    board.bg = a.bg || '#ffffff'
    board.width = a.width || 640
    board.height = a.height || 360
    const p = (a.pages && a.pages[0]) || {}
    page.value.cover = { layers: (p.cover && p.cover.layers) || [] }
    page.value.content = { layers: (p.content && p.content.layers) || [] }
    page.value.transition = { trigger: 'click', effect: 'fade', duration: 800, easing: 'ease-out', delay: 1200, ...(p.transition || {}) }
  } else {
    page.value.cover = { layers: [] }
    page.value.content = { layers: [] }
    page.value.transition = { trigger: 'click', effect: 'fade', duration: 800, easing: 'ease-out', delay: 1200 }
  }
  selMap.cover = null
  selMap.content = null
}
watch(() => props.visible, v => { if (v) open() })

onBeforeUnmount(() => {})
</script>

<!-- 画布区域组件（编辑区） -->
<script>
const CanvasZone = {
  name: 'CanvasZone',
  props: {
    zone: { type: Array, default: () => [] },
    selectedId: { type: String, default: null },
    bg: { type: String, default: '#ffffff' },
    w: { type: Number, default: 640 },
    h: { type: Number, default: 360 },
  },
  emits: ['select', 'drag'],
  data() {
    return { dragLayer: null, startX: 0, startY: 0, origX: 0, origY: 0 }
  },
  methods: {
    onLayerMouseDown(l, e) {
      this.$emit('select', l.id)
      this.dragLayer = l
      this.startX = e.clientX
      this.startY = e.clientY
      this.origX = l.x
      this.origY = l.y
      const move = ev => {
        if (!this.dragLayer) return
        const x = Math.round(Math.min(this.w - 10, Math.max(0, this.origX + ev.clientX - this.startX)))
        const y = Math.round(Math.min(this.h - 10, Math.max(0, this.origY + ev.clientY - this.startY)))
        this.$emit('drag', this.dragLayer, x, y)
      }
      const up = () => {
        this.dragLayer = null
        document.removeEventListener('mousemove', move)
        document.removeEventListener('mouseup', up)
      }
      document.addEventListener('mousemove', move)
      document.addEventListener('mouseup', up)
    },
    onBgClick() { this.$emit('select', null) },
  },
  template: `
    <div class="sb-canvas-wrap">
      <div class="sb-canvas" :style="{ width: w + 'px', height: h + 'px', background: bg }" @mousedown="onBgClick">
        <div
          v-for="l in zone"
          :key="l.id"
          class="sb-cl"
          :class="{ selected: selectedId === l.id }"
          :style="{ left: l.x + 'px', top: l.y + 'px', width: l.w + 'px', height: l.h + 'px', zIndex: zone.indexOf(l) }"
          @mousedown.stop="onLayerMouseDown(l, $event)"
        >
          <img v-if="l.type === 'image' && l.src" :src="l.src" style="width:100%;height:100%;object-fit:cover;display:block;pointer-events:none;" />
          <div v-else-if="l.type === 'image'" class="sb-ph">🖼</div>
          <div v-else-if="l.type === 'text'" class="sb-tx" :style="{ fontSize: l.fontSize + 'px', color: l.color, fontWeight: l.bold ? 'bold' : 'normal' }">{{ l.text || '文字' }}</div>
          <div v-else-if="l.type === 'rect'" class="sb-sh" :style="{ background: l.color, borderRadius: l.radius + 'px' }"></div>
          <div v-else-if="l.type === 'circle'" class="sb-sh" :style="{ background: l.color, borderRadius: '50%' }"></div>
          <div v-else-if="l.type === 'svg'" class="sb-svg" v-html="l.svg"></div>
        </div>
      </div>
      <div class="sb-canvas-tip">拖拽移动 · 点击选中 · 宽 {{ w }} × 高 {{ h }}</div>
    </div>
  `,
}
</script>

<style scoped>
.sb {
  position: fixed;
  top: 8px; left: 8px; right: 8px; bottom: 8px;
  background: #1e1e1e;
  border: 1px solid #3a3a3a;
  border-radius: 12px;
  box-shadow: 0 8px 40px rgba(0,0,0,0.5);
  z-index: 99990;
  display: flex;
  flex-direction: column;
  font-size: 12px;
  color: #ccc;
  overflow: hidden;
}
.sb-top { display: flex; align-items: center; justify-content: space-between; padding: 8px 14px; background: #252525; border-bottom: 1px solid #333; }
.sb-title { font-weight: 700; color: #fff; font-size: 13px; }
.sb-tools { display: flex; gap: 6px; }
.sb-btn { padding: 5px 12px; border: 1px solid #444; border-radius: 6px; background: #2d2d2d; font-size: 12px; cursor: pointer; color: #ccc; }
.sb-btn:hover { border-color: #0078d4; color: #fff; }
.sb-btn-primary { background: #0078d4; border-color: #0078d4; color: #fff; }
.sb-btn-close { border-color: #5c2b2b; color: #ff8a8a; }
.sb-bar { display: flex; align-items: center; gap: 6px; padding: 6px 14px; background: #232323; border-bottom: 1px solid #333; color: #888; }
.sb-input { padding: 3px 6px; border: 1px solid #444; border-radius: 5px; background: #1e1e1e; color: #eee; font-size: 12px; outline: none; }
.sb-ratio { width: 64px; }
.sb-num { width: 60px; }
.sb-ease { width: 110px; }
.sb-color { width: 32px; height: 24px; padding: 0; border: 1px solid #444; border-radius: 4px; background: #1e1e1e; }
.sb-hint { color: #555; font-size: 10px; }

.sb-body { flex: 1; min-height: 0; display: flex; gap: 10px; padding: 10px 14px; overflow-y: auto; }
.sb-zone {
  flex: 1; min-width: 0;
  background: #262626; border: 1px solid #333; border-radius: 8px;
  padding: 8px; cursor: pointer;
}
.sb-zone.active { border-color: #0078d4; }
.sb-zone-head { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.sb-zone-tag { font-weight: 700; font-size: 12px; }
.sb-zone-tag.cover { color: #4fc3f7; }
.sb-zone-tag.content { color: #ffb74d; }
.sb-zone-desc { color: #666; font-size: 10px; }

.sb-canvas-wrap { display: flex; flex-direction: column; align-items: center; }
.sb-canvas { position: relative; border-radius: 4px; box-shadow: 0 2px 12px rgba(0,0,0,0.4); overflow: hidden; max-width: 100%; transform-origin: top center; }
.sb-cl { position: absolute; box-sizing: border-box; cursor: move; }
.sb-cl.selected { outline: 2px solid #0078d4; outline-offset: 1px; }
.sb-ph { width: 100%; height: 100%; background: #e8eefb; display: flex; align-items: center; justify-content: center; font-size: 22px; color: #999; }
.sb-tx { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; text-align: center; overflow: hidden; box-sizing: border-box; }
.sb-sh { width: 100%; height: 100%; }
.sb-svg { width: 100%; height: 100%; overflow: hidden; }
.sb-svg :deep(svg) { width: 100%; height: 100%; display: block; }
.sb-canvas-tip { color: #666; font-size: 10px; margin-top: 4px; }

.sb-bottom { padding: 6px 14px; background: #232323; border-top: 1px solid #333; }
.sb-addrow { display: flex; align-items: center; gap: 6px; margin-bottom: 6px; }
.sb-label { color: #999; font-size: 11px; margin-right: 4px; }
.sb-add { padding: 4px 10px; border: 1px solid #444; border-radius: 5px; background: #2d2d2d; font-size: 12px; color: #ccc; cursor: pointer; }
.sb-add:hover { border-color: #0078d4; color: #fff; }
.sb-layers { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.sb-li { display: flex; align-items: center; gap: 5px; padding: 3px 8px; border-radius: 5px; background: #2a2a2a; color: #bbb; cursor: pointer; }
.sb-li.active { background: #0f3554; color: #fff; }
.sb-li-type { opacity: 0.7; }
.sb-li-name { max-width: 90px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sb-li-del { border: none; background: none; color: #666; cursor: pointer; }
.sb-li-del:hover { color: #ff8a8a; }
.sb-empty { color: #555; font-size: 11px; }
.sb-lib { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; max-height: 420px; overflow-y: auto; }
.sb-lib-item { border: 1px solid #333; border-radius: 6px; padding: 8px; cursor: pointer; text-align: center; background: #262626; }
.sb-lib-item:hover { border-color: #0078d4; }
.sb-lib-thumb { height: 60px; display: flex; align-items: center; justify-content: center; }
.sb-lib-thumb :deep(svg) { max-width: 100%; max-height: 60px; }
.sb-lib-name { color: #999; font-size: 10px; margin-top: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.sb-trans { display: flex; align-items: center; gap: 6px; padding: 6px 14px; background: #1a1a1a; border-top: 1px solid #333; color: #888; flex-wrap: wrap; }
.sb-delay { display: flex; align-items: center; gap: 4px; color: #aaa; }
</style>
