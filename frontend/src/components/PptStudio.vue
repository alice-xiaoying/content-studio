<template>
  <StudioShell :visible="visible" title="PPT 板" tone="dark" storage-key="ppt"
              @update:visible="emit('update:visible', $event)" @close="close">
    <div class="ps" @mousedown.stop @contextmenu.prevent>
    <!-- 顶部工具栏 -->
    <div class="ps-top">
      <div class="ps-tools">
        <button class="ps-btn" :class="{ active: boardLocked }" @click="toggleBoardLock" :title="boardLocked ? '已全板锁定：所有图层不可移动/编辑，导出位置固定' : '未锁定：可自由移动/编辑；导出前建议锁定'">
          {{ boardLocked ? '🔒 已锁定（点击解锁）' : '🔓 未锁定（点击全板锁定）' }}
        </button>
        <span class="ps-hint">图层级锁定：图层栏🔒 · 全板锁定：导出前格式固定不乱跑</span>
        <button class="ps-btn ps-btn-primary" @click="applyToArticle">💾 应用到文章</button>
      </div>
    </div>

    <div class="ps-body">
      <!-- 左：图层栏 -->
      <div class="ps-layers" :style="{ width: layersWidth + 'px' }">
        <span class="ps-label">图层:</span>
        <div class="ps-layers-actions">
          <div class="ps-shape-wrap">
            <button class="ps-add" @click="shapeMenu = !shapeMenu">＋ 形状 ▾</button>
            <div v-if="shapeMenu" class="ps-shape-drop">
              <button v-for="s in SHAPES" :key="s.type" class="ps-shape-item" @click="addShape(s.type); shapeMenu = false">
                <span class="ps-shape-ic">{{ s.icon }}</span>{{ s.name }}
              </button>
            </div>
          </div>
          <button class="ps-add" @click="addText">🔤 文字</button>
          <button class="ps-add" @click="galleryVisible = true">🖼 图片（图库）</button>
          <button class="ps-add" @click="fileInput.click()">📤 上传 / GIF</button>
          <div class="ps-shape-wrap">
            <button class="ps-add" @click="compMenu = !compMenu">📦 组件 ▾</button>
            <div v-if="compMenu" class="ps-shape-drop ps-comp-drop">
              <div class="ps-comp-cat">
                <div class="ps-comp-cat-name">🧱 基础积木</div>
                <button v-for="b in BLOCK_BUTTONS" :key="b.id" class="ps-comp-item" @click="addComponent(b, b.label); compMenu = false">
                  {{ b.label }}
                </button>
              </div>
              <div v-for="cat in componentCategories" :key="cat.key" class="ps-comp-cat">
                <div class="ps-comp-cat-name">{{ cat.label }}</div>
                <button v-for="c in compsByCat(cat.key)" :key="c.id" class="ps-comp-item" @click="addComponent(c, c.name); compMenu = false">
                  {{ c.name }}
                </button>
              </div>
            </div>
          </div>
        </div>
        <div class="ps-li" :class="{ active: selectedLayerId === l.id }" v-for="l in board.layers" :key="l.id" @click="selectLayer(l)" :style="{ opacity: l.visible === false ? 0.5 : 1 }">
          <button class="ps-li-lock" :class="{ on: l.locked }" @click.stop="toggleLock(l)" :title="l.locked ? '已锁定，点击解锁' : '锁定：位置固定不可编辑'">{{ l.locked ? '🔒' : '🔓' }}</button>
          <button class="ps-li-eye" :class="{ off: l.visible === false }" @click.stop="toggleVisible(l)">{{ l.visible === false ? '◌' : '●' }}</button>
          <span class="ps-li-type">{{ layerIcon(l) }}</span>
          <span class="ps-li-name">{{ layerName(l) }}</span>
          <span class="ps-li-ops">
            <button class="ps-li-btn" @click.stop="moveLayer(l.id, -1)" title="上移（更上层）">↑</button>
            <button class="ps-li-btn" @click.stop="moveLayer(l.id, 1)" title="下移（更底层）">↓</button>
          </span>
          <button class="ps-li-del" @click.stop="removeLayer(l.id)">✕</button>
        </div>
        <span v-if="!board.layers.length" class="ps-li-empty">还没有内容，点上方按钮添加<br />组件库里的组件也能直接加进来</span>
        <input ref="fileInput" type="file" accept="image/*,.gif" style="display:none" @change="onLocalImage" />
      </div>
      <div class="ps-resizer-v" @mousedown="startResize('layers', $event)"></div>

      <!-- 中：画布 -->
      <div class="ps-mid">
        <div class="ps-canvas-wrap">
          <div class="ps-canvas" :style="{ width: board.width + 'px', height: board.height + 'px', background: board.bg }">
            <div
              v-for="l in board.layers"
              :key="l.id"
              class="ps-cl"
              :class="{ selected: selectedLayerId === l.id, hidden: l.visible === false, locked: l.locked }"
              :style="{ left: l.x + 'px', top: l.y + 'px', width: l.w + 'px', height: l.h + 'px', zIndex: board.layers.indexOf(l) }"
              @mousedown.stop="onLayerDown(l, $event)"
              @click.stop="onLayerClick(l, $event)"
            >
              <!-- 图层内容：与导出渲染一致（pptLayerToHtml），保证所见即所得；relative=外层 .ps-cl 已定位，内部铺满 -->
              <div class="ps-cl-content" v-html="pptLayerToHtml(l, { relative: true })"></div>
              <!-- 8 向缩放手柄 -->
              <template v-if="selectedLayerId === l.id && !l.locked">
                <span v-for="hk in resizeHandles" :key="hk" class="ps-rh" :class="'ps-rh-' + hk" @mousedown.stop="onResizeDown(l, hk, $event)"></span>
              </template>
              <!-- 组件内图片调整框（innerEdit 时叠加，相对组件内部） -->
              <template v-if="innerEditLayerId === l.id && l.innerImgs && l.innerImgs.length">
                <div v-for="(p, i) in l.innerImgs" :key="'ii-' + i" class="ps-inner-img"
                  :style="{ left: (p.x * 100) + '%', top: (p.y * 100) + '%', width: (p.w * 100) + '%', height: (p.h * 100) + '%' }"
                  @mousedown.stop="onInnerImgDown(l, i, $event)">
                  <span v-for="hk in resizeHandles" :key="hk" class="ps-rh" :class="'ps-rh-' + hk" @mousedown.stop="onInnerResizeDown(l, i, hk, $event)"></span>
                </div>
              </template>
            </div>
          </div>
          <div class="ps-canvas-tools">
            <button class="ps-btn" @click="board.height = Math.min(2000, board.height + 120)" :disabled="boardLocked">⬇ 加高 120px</button>
            <label class="ps-hint" style="display:flex;align-items:center;gap:4px;cursor:pointer;">背景
              <input type="color" class="ps-bg" v-model="board.bg" title="画板背景色（应用到文章后生效；也可在编辑器里用背景面板改）" />
            </label>
            <span class="ps-hint">{{ board.width }}×{{ board.height }} · 长图可加高 · 锁定后拖拽/编辑禁用</span>
          </div>
        </div>
      </div>
      <div class="ps-resizer-v" @mousedown="startResize('props', $event)"></div>

      <!-- 右：属性栏 -->
      <div class="ps-props" :style="{ width: propsWidth + 'px' }">
        <div class="ps-props-title">🎨 属性</div>
        <template v-if="curLayer">
          <button class="ps-lock-btn" :class="{ on: curLayer.locked }" @click="toggleLock(curLayer)">
            {{ curLayer.locked ? '🔒 已锁定（点击解锁）' : '🔓 未锁定（点击锁定）' }}
          </button>
          <div class="ps-grid">
            <label class="ps-f"><span>X</span><input type="number" v-model.number="curLayer.x" @change="apply" :disabled="curLayer.locked" /></label>
            <label class="ps-f"><span>Y</span><input type="number" v-model.number="curLayer.y" @change="apply" :disabled="curLayer.locked" /></label>
            <label class="ps-f"><span>宽</span><input type="number" min="10" v-model.number="curLayer.w" @change="apply" :disabled="curLayer.locked" /></label>
            <label class="ps-f"><span>高</span><input type="number" min="10" v-model.number="curLayer.h" @change="apply" :disabled="curLayer.locked" /></label>
          </div>
          <label class="ps-f"><span>旋转</span><input type="number" v-model.number="curLayer.rotate" @change="apply" :disabled="curLayer.locked" /><span class="ps-unit">°</span></label>
          <div class="ps-grid">
            <label class="ps-f"><span>透明</span><input type="number" min="0" max="100" v-model.number="curLayer.opacity" @change="apply" :disabled="curLayer.locked" /><span class="ps-unit">%</span></label>
            <label class="ps-f"><span>边框宽</span><input type="number" min="0" v-model.number="curLayer.borderWidth" @change="apply" :disabled="curLayer.locked" /><span class="ps-unit">px(0=无)</span></label>
            <label class="ps-f"><span>边框色</span><input type="color" v-model="curLayer.borderColor" @change="apply" :disabled="curLayer.locked" /></label>
            <label class="ps-f"><span>圆角</span><input type="number" min="0" v-model.number="curLayer.borderRadius" @change="apply" :disabled="curLayer.locked" /><span class="ps-unit">px</span></label>
          </div>
          <div class="ps-props-tip" v-if="curLayer.locked">已锁定：导出位置固定，解锁后可自由编辑</div>

          <template v-if="curLayer.type === 'text'">
            <label class="ps-f"><span>字体</span>
              <select v-model="curLayer.fontFamily" @change="apply" :disabled="curLayer.locked">
                <option v-for="f in FONTS" :key="f.value" :value="f.value">{{ f.name }}</option>
              </select>
            </label>
            <label class="ps-f"><span>字号</span><input type="number" min="8" v-model.number="curLayer.fontSize" @change="apply" :disabled="curLayer.locked" /><span class="ps-unit">px</span></label>
            <label class="ps-f"><span>颜色</span><input type="color" v-model="curLayer.color" @change="apply" :disabled="curLayer.locked" /></label>
            <label class="ps-f"><span>对齐</span>
              <select v-model="curLayer.align" @change="apply" :disabled="curLayer.locked">
                <option value="left">左对齐</option>
                <option value="center">居中</option>
                <option value="right">右对齐</option>
                <option value="justify">两端</option>
              </select>
            </label>
            <label class="ps-f"><span>行距</span>
              <select v-model="curLayer.lineHeight" @change="apply" :disabled="curLayer.locked">
                <option v-for="v in [1, 1.2, 1.5, 1.8, 2, 2.5]" :key="v" :value="v">{{ v }}</option>
              </select>
            </label>
            <label class="ps-f"><span>字距</span><input type="number" v-model.number="curLayer.letterSpacing" @change="apply" :disabled="curLayer.locked" /><span class="ps-unit">px</span></label>
            <label class="ps-f"><span>首行缩进</span><input type="number" min="0" step="0.5" v-model.number="curLayer.textIndent" @change="apply" :disabled="curLayer.locked" /><span class="ps-unit">em</span></label>
            <div class="ps-chks">
              <label class="ps-chk"><input type="checkbox" v-model="curLayer.bold" @change="apply" :disabled="curLayer.locked" /> 加粗</label>
              <label class="ps-chk"><input type="checkbox" v-model="curLayer.italic" @change="apply" :disabled="curLayer.locked" /> 斜体</label>
              <label class="ps-chk"><input type="checkbox" v-model="curLayer.underline" @change="apply" :disabled="curLayer.locked" /> 下划线</label>
            </div>
          </template>
          <template v-else-if="curLayer.type === 'image'">
            <div class="ps-props-tip">🖼 图片 / GIF 动图：gif 导出后仍会动（微信兼容）</div>
            <button class="ps-lock-btn" :class="{ on: curLayer.lockRatio }" @click="curLayer.lockRatio = !curLayer.lockRatio" :disabled="curLayer.locked">
              {{ curLayer.lockRatio ? '🔒 已锁定比例（缩放等比）' : '🔓 自由缩放（点角手柄+Shift 也可等比）' }}
            </button>
            <label class="ps-f"><span>自适应</span>
              <select v-model="curLayer.fit" @change="apply" :disabled="curLayer.locked">
                <option value="cover">裁切填满（默认）</option>
                <option value="contain">完整显示</option>
                <option value="fill">拉伸填满</option>
              </select>
            </label>
            <button class="ps-lock-btn" @click="galleryVisible = true" :disabled="curLayer.locked">🖼 从图库选择</button>
            <button class="ps-lock-btn" @click="fileInput.click()" :disabled="curLayer.locked">📤 本地上传 / GIF</button>
            <div class="ps-props-tip">尺寸用上面的 宽/高 调整（锁定比例后拖角手柄等比缩放）</div>
          </template>
          <template v-else-if="curLayer.type === 'component'">
            <div class="ps-props-tip">📦 组件快照：来自组件库「{{ compName(curLayer.sourceId) }}」<br />已转为独立图层，可随意编辑/移动</div>
            <button class="ps-lock-btn" :class="{ on: innerEditLayerId === curLayer.id }" @click="toggleInnerImgEdit(curLayer)" :disabled="curLayer.locked">
              {{ innerEditLayerId === curLayer.id ? '✅ 完成图片调整' : '🖼 调整组件内图片' }}
            </button>
            <div class="ps-props-tip" v-if="innerEditLayerId === curLayer.id">拖动蓝框移动图片，拖手柄调整大小（相对组件内部）</div>
            <button class="ps-lock-btn" @click="removeLayer(curLayer.id)" :disabled="curLayer.locked">🗑 删除该组件图层</button>
          </template>
          <template v-else>
            <div class="ps-f"><span>填充</span><input type="color" v-model="curLayer.color" @change="apply" :disabled="curLayer.locked" />
              <label class="ps-chk-inline"><input type="checkbox" v-model="curLayer.noFill" @change="apply" :disabled="curLayer.locked" /> 无</label>
            </div>
            <label class="ps-f"><span>边框宽</span><input type="number" min="0" v-model.number="curLayer.strokeWidth" @change="apply" :disabled="curLayer.locked" /><span class="ps-unit">px(0=无)</span></label>
            <label class="ps-f"><span>边框色</span><input type="color" v-model="curLayer.strokeColor" @change="apply" :disabled="curLayer.locked" /></label>
            <label v-if="curLayer.type === 'rect'" class="ps-f"><span>圆角</span><input type="number" min="0" v-model.number="curLayer.radius" @change="apply" :disabled="curLayer.locked" /><span class="ps-unit">px</span></label>
          </template>
        </template>
        <div v-else class="ps-props-empty">在画布上点选图层<br />或从左侧添加内容</div>
      </div>
    </div>
  </div>

  <!-- 图库弹层（z-index 高于面板 99990；自定义 mask，不用 n-modal） -->
  <div v-if="galleryVisible" class="ps-gal-mask" @mousedown.self="galleryVisible = false">
    <div class="ps-gal-box">
      <div class="ps-gal-head">🖼 图库
        <button class="ps-btn ps-btn-close" @click="galleryVisible = false">✕ 关闭</button>
      </div>
      <GalleryPicker :columns="4" @select="onGallerySelect" />
    </div>
  </div>
  </StudioShell>
</template>

<script setup>
import StudioShell from './StudioShell.vue'
import { ref, reactive, computed, watch, onBeforeUnmount, nextTick } from 'vue'
import { useEditorStore } from '../stores/editor'
import { SHAPES, SHAPE_TYPES, shapeSvg, shapeAttrs } from './shapes.js'
import { FONTS } from './fonts.js'
import { pptLayerToHtml } from './animPresets.js'
import { layoutComponents, componentCategories } from './layoutComponents.js'
import { BLOCK_BUTTONS } from './blockButtons.js'
import GalleryPicker from './GalleryPicker.vue'
import { useMessage } from 'naive-ui'
import { log } from '../utils/opLog.js'

const props = defineProps({ visible: { type: Boolean, default: false } })
const emit = defineEmits(['update:visible', 'applied'])
const store = useEditorStore()
const message = useMessage()

let uidCounter = 0
const nextUid = () => 'p' + Date.now().toString(36) + (++uidCounter)

const board = reactive({ type: 'pptboard', width: 640, height: 480, bg: '#ffffff', layers: [] })
const selectedLayerId = ref(null)
const boardLocked = ref(false)
const shapeMenu = ref(false)
const compMenu = ref(false)
const fileInput = ref(null)
const galleryVisible = ref(false)

// 布局尺寸
const layersWidth = ref(200)
const propsWidth = ref(230)
function startResize(which, e) {
  const startX = e.clientX
  const startW = which === 'layers' ? layersWidth.value : propsWidth.value
  const move = ev => {
    if (which === 'layers') layersWidth.value = Math.min(280, Math.max(140, startW + (ev.clientX - startX)))
    else propsWidth.value = Math.min(340, Math.max(170, startW - (ev.clientX - startX)))
  }
  const up = () => { document.removeEventListener('mousemove', move); document.removeEventListener('mouseup', up) }
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}

const resizeHandles = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w']

const curLayer = computed(() => board.layers.find(l => l.id === selectedLayerId.value) || null)

/**
 * 属性面板 @change 的收口。
 * v-model 已经把值写进响应式图层（画布立刻重绘），这里只做数值兜底：
 * 输入框被清空时 v-model.number 会给出 ''，直接进数据会变成 NaN/0 → 图层尺寸塌成一条线，
 * 导出时 width:NaNpx 整块不显示。
 * ⚠️ 模板里 21 处 @change="apply" 以前**根本没定义**（每次改属性都在控制台抛
 *    TypeError: _ctx.apply is not a function），这条注释留作标记别再删掉函数。
 */
/** 上一次合法几何（按图层 id）：输入框被清空时用它回填，而不是塌到最小值 */
const lastGoodGeom = new Map()
function apply() {
  const l = curLayer.value
  if (!l) return
  const g = lastGoodGeom.get(l.id) || {}
  // '' / null / NaN 一律视为"没填"→ 用上次的值（原来 Number('')=0 会被当成合法值，
  // 清空宽度直接把图层缩成 10px，用户看到的是"元素突然没了"）
  const num = (v, d) => {
    if (v === '' || v === null || v === undefined) return d
    const n = Number(v)
    return Number.isFinite(n) ? n : d
  }
  l.w = Math.max(10, Math.round(num(l.w, g.w || 120)))
  l.h = Math.max(10, Math.round(num(l.h, g.h || 90)))
  l.x = Math.round(num(l.x, g.x || 0))
  l.y = Math.round(num(l.y, g.y || 0))
  l.rotate = num(l.rotate, 0)
  l.opacity = Math.min(100, Math.max(0, num(l.opacity, 100)))
  l.borderWidth = Math.max(0, num(l.borderWidth, 0))
  l.borderRadius = Math.max(0, num(l.borderRadius, 0))
  if (l.type === 'text') {
    l.fontSize = Math.max(8, Math.round(num(l.fontSize, 16)))
    l.lineHeight = num(l.lineHeight, 1.5) || 1.5
    l.letterSpacing = num(l.letterSpacing, 0)
    l.textIndent = Math.max(0, num(l.textIndent, 0))
  }
  lastGoodGeom.set(l.id, { w: l.w, h: l.h, x: l.x, y: l.y })
}
function compsByCat(key) { return layoutComponents.filter(c => c.category === key && !c.pptHide) }
function compName(id) {
  const c = layoutComponents.find(x => x.id === id)
  return c ? c.name : id
}
function layerIcon(l) {
  const map = { text: '🔤', image: '🖼', component: '📦', rect: '▭', circle: '◯', ellipse: '◯', triangle: '△', pentagon: '⬠', hexagon: '⬡', star: '★', heart: '♥', diamond: '◆', line: '—', arrow: '➤', svg: '🧩', path: '✒' }
  return map[l.type] || '⬜'
}
function layerName(l) {
  if (l.type === 'text') return (l.text || '文字').slice(0, 8)
  if (l.type === 'image') return '图片'
  if (l.type === 'component') return (l.name || '组件·' + (compName(l.sourceId) || '')).slice(0, 8)
  const s = SHAPES.find(x => x.type === l.type)
  return s ? s.name : l.type
}

// ===== 打开：从当前选中积木读 anim（Editor.vue 双击 pptboard 后打开） =====
// 打开时锁定的应用目标：浮窗形态下点到别的积木很常见，
// 不锁的话"应用到文章"会写到那块积木上
let lockedPos = null

watch(() => props.visible, (v) => {
  if (!v) return
  lockedPos = store.activeSectionPos ?? null
  const data = store.getActiveSectionData()
  if (data && data.anim && data.anim.type === 'pptboard') {
    const a = data.anim
    board.width = a.width || 640
    board.height = a.height || 480
    board.bg = a.bg || '#ffffff'
    board.layers.splice(0, board.layers.length, ...(a.layers || []).map(l => ({ ...l })))
    selectedLayerId.value = null
    boardLocked.value = false
    log('PPT_OPEN', { layers: board.layers.length })
  } else {
    log('PPT_OPEN_NO_BOARD', {})
  }
})

// ===== 图层增删 =====
function addLayer(partial) {
  const l = {
    id: nextUid(), x: 40 + (board.layers.length * 24) % 120, y: 40 + (board.layers.length * 20) % 100,
    w: 200, h: 100, visible: true, locked: false,
    opacity: 100, borderWidth: 0, borderColor: '#333333', borderRadius: 0, lockRatio: false,
    ...partial,
  }
  board.layers.push(l)
  selectedLayerId.value = l.id
  return l
}
function addText() {
  addLayer({ type: 'text', text: '双击编辑文字', fontSize: 18, color: '#333333', bold: false, italic: false, underline: false, align: 'left', lineHeight: 1.5, letterSpacing: 0, textIndent: 0, fontFamily: '' })
}
function addShape(type) {
  const isLine = type === 'line' || type === 'arrow'
  addLayer({ type, color: '#1a73e8', noFill: false, strokeWidth: isLine ? 2 : 0, strokeColor: '#1a73e8', strokeDash: '', radius: 0, w: isLine ? 160 : 120, h: isLine ? 40 : 90 })
}
async function addComponent(comp, name = '') {
  // 快照转图层：先量出组件实际高度，图层尺寸贴合内容
  const holder = document.createElement('div')
  holder.style.cssText = 'position:absolute;left:-9999px;top:0;width:300px;visibility:hidden;'
  holder.innerHTML = comp.html
  document.body.appendChild(holder)
  const h = holder.offsetHeight || 160
  document.body.removeChild(holder)
  const l = addLayer({ type: 'component', html: comp.html, sourceId: comp.id, name, w: 300, h: Math.min(600, Math.max(80, h)) })
  log('PPT_ADD_COMPONENT', { comp: comp.id, w: l.w, h: l.h })
}
function removeLayer(id) {
  const i = board.layers.findIndex(l => l.id === id)
  if (i >= 0) board.layers.splice(i, 1)
  if (selectedLayerId.value === id) selectedLayerId.value = null
}
function selectLayer(l) { selectedLayerId.value = l.id }
function moveLayer(id, dir) {
  const i = board.layers.findIndex(l => l.id === id)
  const j = i + dir
  if (i < 0 || j < 0 || j >= board.layers.length) return
  const [item] = board.layers.splice(i, 1)
  board.layers.splice(j, 0, item)
}
function toggleVisible(l) { l.visible = l.visible === false ? true : false }
function toggleLock(l) { l.locked = !l.locked }
function toggleBoardLock() {
  boardLocked.value = !boardLocked.value
  board.layers.forEach(l => { l.locked = boardLocked.value })
}

// ===== 图库选图（新图层 or 替换当前 image 图层 or 组件编辑态内替换 img/占位图 or 选中组件时替换组件内图片） =====
function onGallerySelect(img) {
  const src = img.filepath && img.filepath.startsWith('/') ? img.filepath : '/uploads/' + img.filename
  // 组件编辑态内双击的图片/占位图 → 精确替换该图
  if (pendingCompImg && pendingCompImg.target && document.body.contains(pendingCompImg.target)) {
    applyPendingImg(src)
    galleryVisible.value = false
    log('PPT_COMP_IMG_GALLERY', { file: img.filename })
    return
  }
  // 选中的是组件图层 → 图片插进组件里（替换组件内第一张图/占位图，可多次换图）
  if (curLayer.value && curLayer.value.type === 'component') {
    const ok = replaceComponentImg(curLayer.value, src)
    log('PPT_COMP_IMG_REPLACE', { file: img.filename, ok })
    galleryVisible.value = false
    return
  }
  if (curLayer.value && curLayer.value.type === 'image') {
    curLayer.value.src = src
  } else {
    addImageLayer(src)
  }
  galleryVisible.value = false
  log('PPT_GALLERY_PICK', { file: img.filename })
}

/** 从元素 style 中提取尺寸约束（width/height/max 系列/aspect-ratio/flex 等），替换图时继承，防止撑爆组件布局 */
function sizeCssFromStyle(styleStr) {
  const keep = []
  ;['width', 'height', 'max-width', 'max-height', 'min-width', 'min-height', 'aspect-ratio', 'flex', 'flex-shrink', 'flex-grow', 'flex-basis'].forEach(p => {
    const m = new RegExp(`(?:^|;)\\s*${p}\\s*:\\s*([^;]+)`).exec(styleStr || '')
    if (m) keep.push(`${p}:${m[1].trim()}`)
  })
  return keep.join(';')
}

/** 替换组件图层内的第一张图片/占位图（支持多次换图）；返回是否替换成功 */
function replaceComponentImg(layer, src) {
  const host = document.createElement('div')
  host.innerHTML = layer.html || ''
  const img = host.querySelector('img')
  const ph = host.querySelector('.sg-img-ph')
  const target = img || ph
  if (!target) return false
  if (target.tagName === 'IMG') {
    target.setAttribute('src', src)
  } else {
    // 占位 div → img：继承占位尺寸约束（如 height:180px / 120×120），否则 img 按自然高度撑爆组件
    const size = sizeCssFromStyle(target.getAttribute('style') || '')
    const ni = document.createElement('img')
    ni.setAttribute('src', src)
    ni.setAttribute('style', `${size ? size + ';' : ''}object-fit:cover;display:block;`)
    target.replaceWith(ni)
  }
  layer.html = host.innerHTML
  return true
}

/** 新建图片图层：按图片实际宽高比自适应尺寸（长图竖图不截断），默认锁定比例 */
function addImageLayer(src) {
  const img = new Image()
  img.onload = () => {
    const nw = img.naturalWidth
    const nh = img.naturalHeight
    let w = 240
    let h = 160
    if (nw && nh) {
      const ratio = nh / nw
      if (ratio >= 1) { h = 320; w = Math.max(120, Math.round(h / ratio)) } // 竖图/方图
      else { w = 340; h = Math.max(80, Math.round(w * ratio)) } // 横图
      if (w > 400) { h = Math.round(h * 400 / w); w = 400 }
      if (h > 400) { w = Math.round(w * 400 / h); h = 400 }
    }
    addLayer({ type: 'image', src, w, h, lockRatio: true, fit: 'cover' })
  }
  img.onerror = () => addLayer({ type: 'image', src, w: 240, h: 160, lockRatio: true, fit: 'cover' })
  img.src = src
}

/** 组件编辑态内替换图片：img 换 src；占位 div（sg-img-ph）替换成 img 元素（继承占位尺寸约束） */
function applyPendingImg(src) {
  const { target, kind, layer } = pendingCompImg
  if (!target || !target.isConnected) return
  if (kind === 'img') {
    target.src = src
  } else {
    const size = sizeCssFromStyle(target.getAttribute('style') || '')
    const img = document.createElement('img')
    img.src = src
    img.style.cssText = `${size ? size + ';' : ''}object-fit:cover;display:block;`
    target.replaceWith(img)
  }
  const host = target.closest('.ps-cl-content')
  if (host) layer.html = host.innerHTML || ''
  pendingCompImg = null
}

// ===== 图片（本地/gif 上传；组件编辑态内双击图片=替换该图） =====
async function onLocalImage(e) {
  const file = e.target.files && e.target.files[0]
  e.target.value = ''
  if (!file) return
  const fd = new FormData()
  fd.append('file', file)
  try {
    const r = await fetch('/api/images/upload', { method: 'POST', body: fd })
    const j = await r.json()
    // 上传接口返回 { url: '/uploads/xxx' }；兼容旧字段
    const src = j.url || (j.filepath && j.filepath.startsWith('/') ? j.filepath : '/uploads/' + (j.filename || ''))
    // 组件编辑态内双击的图片/占位图 → 替换
    if (pendingCompImg && pendingCompImg.target) {
      applyPendingImg(src)
      log('PPT_COMP_IMG_REPLACE', { file: file.name, gif: /\.gif$/i.test(file.name) })
      return
    }
    if (curLayer.value && curLayer.value.type === 'image') {
      curLayer.value.src = src
    } else {
      addImageLayer(src)
    }
    log('PPT_ADD_IMAGE', { file: file.name, gif: /\.gif$/i.test(file.name) })
  } catch (err) {
    console.error('图片上传失败', err)
  }
}

// ===== 组件内图片调整（innerImgs 相对比例 0-1，图片与组件组合、内部可移动缩放） =====
const innerEditLayerId = ref(null)
const clamp01 = v => Math.max(0, Math.min(1, v))
function toggleInnerImgEdit(l) {
  if (innerEditLayerId.value === l.id) { innerEditLayerId.value = null; return }
  if (!l.innerImgs || !l.innerImgs.length) {
    // 按组件内图片/占位图的实际位置初始化（框一开始就精确框住图片，用户微调即可）
    const holder = document.createElement('div')
    holder.style.cssText = `position:absolute;left:-9999px;top:0;width:${l.w || 300}px;visibility:hidden;`
    holder.innerHTML = l.html || ''
    document.body.appendChild(holder)
    const targets = holder.querySelectorAll('img, .sg-img-ph')
    const cw = l.w || 300
    const ch = l.h || 160
    l.innerImgs = Array.from({ length: Math.max(1, targets.length) }, (_, i) => {
      const t = targets[i]
      if (t && t.offsetWidth && t.offsetHeight) {
        return {
          x: clamp01(t.offsetLeft / cw),
          y: clamp01(t.offsetTop / ch),
          w: clamp01(t.offsetWidth / cw),
          h: clamp01(t.offsetHeight / ch),
        }
      }
      return { x: 0, y: 0, w: 1, h: 1 }
    })
    document.body.removeChild(holder)
  }
  innerEditLayerId.value = l.id
}
let innerDrag = null
function onInnerImgDown(l, idx, e) {
  if (l.locked || boardLocked.value) return
  if (typeof e.preventDefault === 'function') e.preventDefault()
  const p = l.innerImgs[idx]
  if (!p) return
  innerDrag = { l, idx, sx: e.clientX, sy: e.clientY, ox: p.x, oy: p.y }
  const move = ev => {
    if (!innerDrag) return
    const q = innerDrag.l.innerImgs[innerDrag.idx]
    if (!q) return
    q.x = clamp01(innerDrag.ox + (ev.clientX - innerDrag.sx) / (innerDrag.l.w || 300))
    q.y = clamp01(innerDrag.oy + (ev.clientY - innerDrag.sy) / (innerDrag.l.h || 200))
  }
  const up = () => {
    innerDrag = null
    window.removeEventListener('blur', onBlur)
    document.removeEventListener('mousemove', move)
    document.removeEventListener('mouseup', up)
  }
  const onBlur = () => up()
  window.addEventListener('blur', onBlur)
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}
let innerResize = null
function onInnerResizeDown(l, idx, hk, e) {
  if (l.locked || boardLocked.value) return
  if (typeof e.preventDefault === 'function') e.preventDefault()
  e.stopPropagation()
  const p = l.innerImgs[idx]
  if (!p) return
  innerResize = { l, idx, hk, sx: e.clientX, sy: e.clientY, o: { x: p.x, y: p.y, w: p.w, h: p.h } }
  const move = ev => {
    if (!innerResize) return
    const q = innerResize.l.innerImgs[innerResize.idx]
    if (!q) return
    const dx = (ev.clientX - innerResize.sx) / (innerResize.l.w || 300)
    const dy = (ev.clientY - innerResize.sy) / (innerResize.l.h || 200)
    const { hk, o } = innerResize
    let { x, y, w, h } = { x: o.x, y: o.y, w: o.w, h: o.h }
    if (hk.includes('e')) w = o.w + dx
    if (hk.includes('s')) h = o.h + dy
    if (hk.includes('w')) { w = o.w - dx; x = o.x + dx }
    if (hk.includes('n')) { h = o.h - dy; y = o.y + dy }
    q.x = clamp01(x); q.y = clamp01(y)
    q.w = Math.max(0.05, clamp01(w)); q.h = Math.max(0.05, clamp01(h))
  }
  const up = () => {
    innerResize = null
    window.removeEventListener('blur', onBlur)
    document.removeEventListener('mousemove', move)
    document.removeEventListener('mouseup', up)
  }
  const onBlur = () => up()
  window.addEventListener('blur', onBlur)
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}

// ===== 拖拽 / 缩放（document 监听 + window blur 兜底清理：拖出窗口松手也不粘连） =====
let drag = null
function onLayerDown(l, e) {
  // 组件内图片调整中：不拖组件本身
  if (innerEditLayerId.value === l.id) return
  if (l.locked || boardLocked.value) return
  // 编辑态（文字/组件就地编辑中）内点击不拖拽，专心编辑
  if (editingLayerId === l.id) return
  if (typeof e.preventDefault === 'function') e.preventDefault()
  drag = { id: l.id, startX: e.clientX, startY: e.clientY, ox: l.x, oy: l.y }
  const move = ev => {
    if (!drag || drag.id !== l.id) return
    const t = board.layers.find(x => x.id === drag.id)
    if (!t || t.locked) return
    t.x = Math.round(drag.ox + (ev.clientX - drag.startX))
    t.y = Math.round(drag.oy + (ev.clientY - drag.startY))
  }
  const up = () => {
    drag = null
    window.removeEventListener('blur', onBlur)
    document.removeEventListener('mousemove', move)
    document.removeEventListener('mouseup', up)
  }
  const onBlur = () => up() // 窗口失焦（鼠标拖出窗口松手）兜底清理，防止残留监听"粘连"
  window.addEventListener('blur', onBlur)
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}
let resize = null
function onResizeDown(l, hk, e) {
  if (l.locked || boardLocked.value) return
  e.stopPropagation()
  if (typeof e.preventDefault === 'function') e.preventDefault()
  resize = { id: l.id, hk, startX: e.clientX, startY: e.clientY, ox: l.x, oy: l.y, ow: l.w, oh: l.h }
  const move = ev => {
    if (!resize) return
    const t = board.layers.find(x => x.id === resize.id)
    if (!t || t.locked) return
    const dx = ev.clientX - resize.startX
    const dy = ev.clientY - resize.startY
    const { hk, ox, oy, ow, oh } = resize
    let { x, y, w, h } = { x: ox, y: oy, w: ow, h: oh }
    if (hk.includes('e')) w = Math.max(10, ow + dx)
    if (hk.includes('s')) h = Math.max(10, oh + dy)
    if (hk.includes('w')) { w = Math.max(10, ow - dx); x = ox + (ow - w) }
    if (hk.includes('n')) { h = Math.max(10, oh - dy); y = oy + (oh - h) }
    // 锁定比例：按初始宽高比同步另一边（角手柄最自然）
    if (t.lockRatio && hk.length === 2) {
      const ratio = oh > 0 ? ow / oh : 1
      if (hk.includes('e') || hk.includes('w')) { h = Math.max(10, Math.round(w / ratio)); if (hk.includes('n')) y = oy + (oh - h); if (hk.includes('s')) y = oy }
      else { w = Math.max(10, Math.round(h * ratio)); if (hk.includes('w')) x = ox + (ow - w); if (hk.includes('e')) x = ox }
    }
    t.x = Math.round(x); t.y = Math.round(y); t.w = Math.round(w); t.h = Math.round(h)
  }
  const up = () => {
    resize = null
    window.removeEventListener('blur', onBlur)
    document.removeEventListener('mousemove', move)
    document.removeEventListener('mouseup', up)
  }
  const onBlur = () => up()
  window.addEventListener('blur', onBlur)
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}

// ===== 点击/双击（不依赖原生 dblclick——用两次 click 间隔判定，任何浏览器可靠） =====
let lastClickTs = 0
let lastClickLayerId = null
function onLayerClick(l, e) {
  // 编辑态内点击不处理（专心编辑文字）
  if (editingLayerId === l.id) return
  // 组件内图片调整中：点击组件不切换选中
  if (innerEditLayerId.value === l.id) return
  const now = Date.now()
  if (lastClickLayerId === l.id && now - lastClickTs < 350) {
    // 双击同一图层 → 进入编辑
    lastClickTs = 0
    lastClickLayerId = null
    onLayerDblClick(l, e)
    return
  }
  lastClickTs = now
  lastClickLayerId = l.id
  selectLayer(l)
}

// ===== 双击编辑：文字就地编辑 / 组件黑盒编辑（与文章积木一致） =====
let editingLayerId = null
let pendingCompImg = null // 组件编辑态内双击的 img，等待选文件替换
function onLayerDblClick(l, e) {
  if (l.locked || boardLocked.value) return
  if (l.type === 'text') {
    e.preventDefault()
    editingLayerId = l.id
    const host = e.currentTarget.querySelector('.ps-cl-content [data-layer]')
    if (!host) return
    host.setAttribute('contenteditable', 'true')
    host.style.outline = '2px solid #1a73e8'
    host.focus()
    const finish = () => {
      host.removeAttribute('contenteditable')
      host.style.outline = ''
      l.text = host.textContent || ''
      editingLayerId = null
      host.removeEventListener('blur', finish)
    }
    host.addEventListener('blur', finish)
    return
  }
  if (l.type === 'image') {
    // 双击图片图层 → 打开图库换图（也可属性栏本地上传）
    e.preventDefault()
    galleryVisible.value = true
    return
  }
  if (l.type === 'component') {
    // 组件黑盒编辑：整块内容可编辑文字（与文章里组件积木单击编辑同一交互）
    e.preventDefault()
    editingLayerId = l.id
    const host = e.currentTarget.querySelector('.ps-cl-content')
    if (!host) return
    host.setAttribute('contenteditable', 'true')
    host.style.outline = '2px solid #1a73e8'
    host.focus()
    // 编辑态内双击图片/占位图 → 打开图库选图替换（先记下目标，选图后回填）
    const onImgDbl = (ev) => {
      const img = ev.target && ev.target.closest ? ev.target.closest('img') : null
      const ph = ev.target && ev.target.closest ? ev.target.closest('.sg-img-ph') : null
      if (!img && !ph) return
      pendingCompImg = { layer: l, target: img || ph, kind: img ? 'img' : 'ph' }
      galleryVisible.value = true
      ev.preventDefault()
      ev.stopPropagation()
    }
    host.addEventListener('dblclick', onImgDbl)
    const finish = () => {
      host.removeAttribute('contenteditable')
      host.style.outline = ''
      l.html = host.innerHTML || ''
      pendingCompImg = null
      editingLayerId = null
      host.removeEventListener('dblclick', onImgDbl)
      host.removeEventListener('blur', finish)
    }
    host.addEventListener('blur', finish)
    return
  }
}

// ===== 应用/关闭 =====
function applyToArticle() {
  if (lockedPos !== null && lockedPos !== undefined) {
    const live = store.getActiveSectionData()
    const liveIsBoard = !!(live && live.anim && live.anim.type === 'pptboard')
    if (!liveIsBoard) {
      store.activeSectionPos = lockedPos
      store.activeSectionPath = null
    }
  }
  const anim = {
    type: 'pptboard',
    width: board.width,
    height: board.height,
    bg: board.bg,
    layers: board.layers.map(l => ({ ...l })),
  }
  const ok = store.setActiveSectionAnim(anim)
  log('PPT_APPLY', { ok, layers: anim.layers.length })
  if (ok) {
    emit('applied')
    emit('update:visible', false)
  } else {
    // 绝不静默失败：以前这里什么都不说，用户以为存上了（工作台一样的问题，第 58 批一起修）
    message.warning('没有找到可写入的积木 —— 请在编辑器里选中这块 PPT 板后再打开工作台')
    log('PPT_APPLY_NO_TARGET', {})
  }
}
function close() {
  emit('update:visible', false)
}
onBeforeUnmount(() => { log('PPT_CLOSE', { layers: board.layers.length }) })
</script>

<style scoped>
/* 形态由 StudioShell 管（浮窗/停靠/全屏），这里只管内部布局 */
.ps {
  position: relative; height: 100%;
  color: #ddd;
  display: flex; flex-direction: column;
  font-size: 12px;
}
.ps-top {
  display: flex; align-items: center; justify-content: space-between;
  padding: 8px 14px; background: #1f1f1f; border-bottom: 1px solid #333;
}
.ps-title { font-size: 15px; font-weight: 600; color: #fff; }
.ps-tools { display: flex; align-items: center; gap: 8px; }
.ps-btn {
  padding: 5px 14px; border: 1px solid #444; border-radius: 6px;
  background: #2a2a2a; color: #ccc; font-size: 12px; cursor: pointer;
}
.ps-btn:hover { border-color: #0078d4; color: #fff; }
.ps-btn.active { background: #0f3554; border-color: #ff8a3c; color: #ffd9a8; }
.ps-btn-primary { background: #0078d4; border-color: #0078d4; color: #fff; }
.ps-btn-close { background: #3a1d1d; border-color: #6b2a2a; color: #ff9b9b; }
.ps-hint { color: #777; font-size: 11px; }

.ps-body { flex: 1; min-height: 0; display: flex; }
.ps-layers {
  flex-shrink: 0; overflow-y: auto; background: #1f1f1f; border-right: 1px solid #333;
  padding: 8px; display: flex; flex-direction: column; gap: 5px;
}
.ps-label { color: #999; font-size: 11px; }
.ps-layers-actions { display: flex; flex-direction: column; gap: 5px; border-bottom: 1px solid #333; padding-bottom: 8px; margin-bottom: 4px; }
.ps-add { padding: 4px 10px; border: 1px solid #4caf50; border-radius: 5px; background: #2d2d2d; color: #8fd98f; font-size: 11px; cursor: pointer; text-align: left; }
.ps-shape-wrap { position: relative; }
.ps-shape-drop {
  position: absolute; top: 100%; left: 0; z-index: 300;
  background: #232323; border: 1px solid #444; border-radius: 8px; padding: 6px; width: 180px;
  display: grid; grid-template-columns: 1fr 1fr; gap: 4px;
  box-shadow: 0 6px 20px rgba(0,0,0,0.5);
}
.ps-comp-drop { width: 230px; max-height: 70vh; overflow-y: auto; display: block; }
.ps-comp-cat { margin-bottom: 6px; }
.ps-comp-cat-name { color: #888; font-size: 11px; padding: 2px 4px; }
.ps-comp-item { display: block; width: 100%; text-align: left; padding: 4px 8px; border: 1px solid #3a3a3a; border-radius: 5px; background: #2d2d2d; color: #ddd; font-size: 11px; cursor: pointer; margin-bottom: 3px; }
.ps-comp-item:hover { border-color: #0078d4; color: #fff; }
.ps-shape-item { display: flex; align-items: center; gap: 6px; padding: 5px 8px; border: 1px solid #3a3a3a; border-radius: 5px; background: #2d2d2d; color: #ddd; font-size: 11px; cursor: pointer; }
.ps-shape-item:hover { border-color: #0078d4; color: #fff; }
.ps-shape-ic { width: 16px; text-align: center; color: #ffd9a8; }
.ps-li { display: flex; align-items: center; gap: 4px; padding: 3px 6px; border-radius: 5px; background: #2a2a2a; color: #bbb; cursor: pointer; }
.ps-li.active { background: #0f3554; color: #fff; }
.ps-li-lock { border: none; background: none; cursor: pointer; font-size: 10px; color: #666; }
.ps-li-lock.on { color: #ff8a3c; }
.ps-li-eye { border: none; background: none; color: #4caf50; cursor: pointer; font-size: 10px; }
.ps-li-eye.off { color: #666; }
.ps-li-type { opacity: 0.7; }
.ps-li-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ps-li-ops { display: flex; gap: 2px; }
.ps-li-btn { border: none; background: #2d2d2d; color: #999; border-radius: 3px; font-size: 10px; width: 18px; height: 18px; cursor: pointer; }
.ps-li-btn:hover { background: #0078d4; color: #fff; }
.ps-li-del { border: none; background: none; color: #666; cursor: pointer; }
.ps-li-del:hover { color: #ff8a8a; }
.ps-li-empty { color: #666; font-size: 11px; line-height: 1.6; padding: 8px 2px; }

.ps-mid { flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: center; overflow-y: auto; padding: 10px; }
.ps-canvas-wrap { display: flex; flex-direction: column; align-items: center; gap: 8px; }
.ps-canvas {
  position: relative; flex-shrink: 0;
  box-shadow: 0 4px 24px rgba(0,0,0,0.5); border-radius: 4px; overflow: hidden;
}
.ps-cl { position: absolute; cursor: move; }
.ps-cl.selected { outline: 2px solid #0078d4; outline-offset: -1px; }
.ps-cl.hidden { display: none; }
.ps-cl.locked { cursor: default; }
.ps-cl.locked.selected { outline: 2px solid #ff8a3c; }
.ps-inner-img {
  position: absolute; border: 2px dashed #4fc3f7; box-sizing: border-box;
  background: rgba(79, 195, 247, 0.08); cursor: move; z-index: 6;
}
.ps-cl-content { width: 100%; height: 100%; }
.ps-cl-content :deep([data-layer]) { width: 100%; height: 100%; box-sizing: border-box; }
.ps-rh {
  position: absolute; width: 8px; height: 8px; background: #fff;
  border: 1px solid #0078d4; border-radius: 2px; z-index: 5;
}
.ps-rh-nw { left: -5px; top: -5px; cursor: nwse-resize; }
.ps-rh-n  { left: 50%; margin-left: -4px; top: -5px; cursor: ns-resize; }
.ps-rh-ne { right: -5px; top: -5px; cursor: nesw-resize; }
.ps-rh-e  { right: -5px; top: 50%; margin-top: -4px; cursor: ew-resize; }
.ps-rh-se { right: -5px; bottom: -5px; cursor: nwse-resize; }
.ps-rh-s  { left: 50%; margin-left: -4px; bottom: -5px; cursor: ns-resize; }
.ps-rh-sw { left: -5px; bottom: -5px; cursor: nesw-resize; }
.ps-rh-w  { left: -5px; top: 50%; margin-top: -4px; cursor: ew-resize; }
.ps-canvas-tools { display: flex; align-items: center; gap: 10px; }
.ps-bg { width: 34px; height: 26px; padding: 0; border: 1px solid #444; border-radius: 4px; background: #2a2a2a; cursor: pointer; }

.ps-props {
  flex-shrink: 0; overflow-y: auto; background: #1f1f1f; border-left: 1px solid #333;
  padding: 10px;
}
.ps-props-title { font-weight: 600; color: #fff; margin-bottom: 8px; }
.ps-props-empty { color: #666; text-align: center; padding: 30px 0; line-height: 1.8; }
.ps-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 5px 8px; }
.ps-f { display: flex; align-items: center; gap: 4px; margin-bottom: 5px; color: #aaa; }
.ps-f > span { width: 52px; flex-shrink: 0; }
.ps-f select, .ps-f input[type="number"], .ps-f input[type="text"] {
  flex: 1; min-width: 0; padding: 3px 5px; border: 1px solid #444; border-radius: 4px;
  background: #2a2a2a; color: #eee; font-size: 12px;
}
.ps-f input[type="color"] { width: 36px; height: 26px; padding: 0; border: 1px solid #444; border-radius: 4px; background: #2a2a2a; }
.ps-unit { color: #777; flex-shrink: 0; }
.ps-lock-btn {
  width: 100%; margin-bottom: 8px; padding: 5px 0;
  border: 1px solid #444; border-radius: 5px; background: #2d2d2d; color: #aaa; font-size: 11px; cursor: pointer;
}
.ps-lock-btn.on { background: #0f3554; border-color: #ff8a3c; color: #ffd9a8; }
.ps-chks { display: flex; gap: 10px; margin: 6px 0; }
.ps-chk { display: flex; align-items: center; gap: 3px; color: #aaa; cursor: pointer; }
.ps-chk-inline { display: flex; align-items: center; gap: 3px; color: #aaa; cursor: pointer; }
.ps-props-tip { color: #888; font-size: 11px; line-height: 1.6; margin: 6px 0; }
.ps-resizer-v { width: 5px; flex-shrink: 0; cursor: col-resize; background: #2a2a2a; }
.ps-resizer-v:hover { background: #0078d4; }
/* 图库弹层：z-index 必须高于面板 99990（n-modal 只有 2000 会被盖住） */
.ps-gal-mask {
  position: fixed; inset: 0; z-index: 100001;
  background: rgba(0,0,0,0.55);
  display: flex; align-items: center; justify-content: center;
}
.ps-gal-box {
  background: #1f1f1f; border: 1px solid #444; border-radius: 12px;
  width: 640px; max-width: 92vw; max-height: 82vh;
  display: flex; flex-direction: column; overflow: hidden;
  box-shadow: 0 10px 40px rgba(0,0,0,0.6);
}
.ps-gal-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 10px 14px; border-bottom: 1px solid #333; color: #fff; font-weight: 600;
}
.ps-gal-box :deep(.n-card) { background: transparent; }
.ps-gal-box :deep(.n-tabs-tab) { color: #bbb; }
.ps-gal-box :deep(.n-tabs-tab--active) { color: #fff; }
.ps-gal-box :deep(.gp-item) { border-color: #3a3a3a; background: #2a2a2a; }
</style>
