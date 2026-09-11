<template>
  <div class="as" v-if="visible" @mousedown.stop @contextmenu.prevent>
    <!-- ===== 菜单栏 ===== -->
    <div class="as-menubar">
      <span class="as-title">🎬 SVG 动画工作台</span>
      <div class="as-menus">
        <div v-for="m in menus" :key="m.name" class="as-menu">
          <button class="as-menu-btn" @click.stop="toggleMenu(m.name)">{{ m.name }} ▾</button>
          <div v-if="openMenu === m.name" class="as-menu-drop">
            <div v-for="it in m.items" :key="it.label" class="as-menu-item" @click="runMenu(it)">{{ it.label }}</div>
          </div>
        </div>
      </div>
      <div class="as-menubar-right">
        <span class="as-autosave">🌙 自动保存</span>
        <button class="as-btn as-btn-primary" @click="exportWechat">🔗 导出公众号</button>
      </div>
    </div>

    <!-- ===== 工具栏 ===== -->
    <div class="as-toolbar">
      <button class="as-btn" @click="close">⬅ 返回</button>
      <span class="as-tb-sep"></span>
      <button class="as-btn" :class="{ on: st.playing }" @click="st.togglePlay()">{{ st.playing ? '⏹ 停止' : '🎬 播放' }}</button>
      <button class="as-btn" :class="{ on: st.previewLoop }" @click="st.previewLoop = !st.previewLoop" title="循环预览">🔁 循环</button>
      <span class="as-time">{{ st.fmtTime(st.playheadMs) }}</span>
      <span class="as-tb-sep"></span>
      <span class="as-tb-label">缩放</span>
      <input type="range" class="as-range-sm" min="50" max="200" v-model.number="st.canvasZoom" />
      <span class="as-tb-val">{{ st.canvasZoom }}%</span>
      <button class="as-btn" @click="fitCanvas">📐 适应画布</button>
      <span class="as-tb-sep"></span>
      <button class="as-btn" :class="{ on: st.showGrid }" @click="st.showGrid = !st.showGrid" title="网格">▦</button>
      <button class="as-btn" :class="{ on: st.showRulers }" @click="st.showRulers = !st.showRulers" title="标尺">📏</button>
    </div>

    <div class="as-body">
      <!-- ===== 左：素材 + 图层 ===== -->
      <div class="as-left">
        <div class="as-label">📁 素材库</div>
        <div class="as-add-grid">
          <button class="as-add" @click="st.openGallery()">🖼 图片</button>
          <button class="as-add" @click="pickSvg">🧩 SVG</button>
          <button class="as-add" @click="st.addLayer('text')">🔤 文字</button>
          <button class="as-add" @click="st.addLayer('rect')">▭ 矩形</button>
          <button class="as-add" @click="st.addLayer('circle')">◯ 圆形</button>
        </div>
        <input ref="svgInput" type="file" accept=".svg" style="display:none" @change="onSvgFile" />

        <div class="as-label">🎯 画板</div>
        <div class="as-board" :class="{ off: !st.targetEl }">{{ st.targetEl ? '■ 动画画板' : '⚠ 未找到画板' }}</div>

        <div class="as-label">图层（{{ st.layers.length }} · 上=顶层）</div>
        <div class="as-layers" @contextmenu.prevent="onLayersCtx($event)">
          <div
            v-for="(l, i) in st.layers"
            :key="l.id"
            class="as-li"
            :class="{ active: st.selectedLayerId === l.id, dragging: st.dragSortIdx === i }"
            @click="st.selectLayer(l.id)"
            @dblclick="st.startRename(l)"
            @mousedown="st.startLayerSort(i)"
          >
            <button class="as-li-eye" :class="{ off: l.visible === false }" @click.stop="st.toggleVisible(l)" :title="l.visible === false ? '显示' : '隐藏'">{{ l.visible === false ? '◌' : '●' }}</button>
            <button class="as-li-lock" :class="{ on: l.locked }" @click.stop="st.toggleLock(l)" title="锁定/解锁">🔒</button>
            <span class="as-li-color" :style="{ background: layerColor(l) }"></span>
            <span v-if="st.renamingId === l.id" class="as-li-rename">
              <input v-model="st.renameVal" @blur="st.finishRename(l)" @keydown.enter="st.finishRename(l)" @click.stop />
            </span>
            <span v-else class="as-li-name">{{ st.layerName(l) }}</span>
            <span class="as-li-type">{{ st.layerIcon(l) }}</span>
            <button class="as-li-del" @click.stop="st.removeLayer(l.id)" title="删除">✕</button>
          </div>
          <div v-if="!st.layers.length" class="as-li-empty">还没有元素，点上面添加</div>
        </div>
        <div class="as-tip">双击重命名 · 拖动排序 · 右键更多</div>
      </div>

      <!-- ===== 中：画布 ===== -->
      <div class="as-mid">
        <div class="as-mid-label">画布（640×360 · 拖拽移动 · 8点缩放 · 锚点拖拽）</div>
        <div class="as-stage" @mousedown="st.ctxMenu.show = false">
          <div class="as-canvas" ref="canvasEl" :style="{ transform: 'scale(' + st.canvasZoom / 100 + ')', transformOrigin: 'center' }" @mousedown="onCanvasMouseDown">
            <div v-if="st.showGrid" class="as-grid-overlay"></div>
            <div
              v-for="l in st.layers"
              :key="l.id"
              class="as-cl"
              :class="{ selected: st.selectedLayerId === l.id, hidden: l.visible === false }"
              :style="{ left: l.x + 'px', top: l.y + 'px', width: l.w + 'px', height: l.h + 'px', zIndex: st.layers.indexOf(l), transform: l.rotate ? 'rotate(' + l.rotate + 'deg)' : '' }"
              @mousedown.stop="st.startDragLayer(l, $event)"
              @click.stop="st.selectLayer(l.id)"
            >
              <img v-if="l.type === 'image' && l.src" :src="l.src" style="width:100%;height:100%;object-fit:cover;display:block;pointer-events:none;" />
              <div v-else-if="l.type === 'image'" class="as-ph">🖼</div>
              <div v-else-if="l.type === 'text'" class="as-tx" :style="{ fontSize: l.fontSize + 'px', color: l.color, fontWeight: l.bold ? 'bold' : 'normal' }">{{ l.text || '文字' }}</div>
              <div v-else-if="l.type === 'rect'" class="as-sh" :style="{ background: l.color, borderRadius: l.radius + 'px' }"></div>
              <div v-else-if="l.type === 'circle'" class="as-sh" :style="{ background: l.color, borderRadius: '50%' }"></div>
              <div v-else-if="l.type === 'svg'" class="as-svg" v-html="l.svg"></div>

              <!-- 锚点十字 -->
              <span v-if="st.selectedLayerId === l.id" class="as-anchor" :style="{ left: (l.originX !== undefined ? l.originX : Math.round(l.w / 2)) + 'px', top: (l.originY !== undefined ? l.originY : Math.round(l.h / 2)) + 'px' }" @mousedown.stop="st.startDragAnchor(l, $event)" title="锚点（旋转/缩放中心）"></span>
              <!-- 8 控制点 -->
              <template v-if="st.selectedLayerId === l.id && !l.locked">
                <span v-for="h in st.handles" :key="h" class="as-h" :class="'as-h-' + h" @mousedown.stop="st.startResize(h, $event)"></span>
              </template>
            </div>
            <div v-if="st.dragTip.show" class="as-dragtip" :style="{ left: st.dragTip.x + 'px', top: st.dragTip.y + 'px' }">{{ st.dragTip.text }}</div>
          </div>
        </div>
        <div class="as-mid-tip">隐藏图层画布显示虚线占位（导出不显示）· 预览效果在编辑器内画板播放</div>
      </div>

      <!-- ===== 右：属性 ===== -->
      <div class="as-right">
        <template v-if="st.cur">
          <details open class="as-group">
            <summary>▼ 变换 Transform</summary>
            <div class="as-grid">
              <label class="as-f"><span>X</span><input type="number" v-model.number="st.cur.x" @change="st.apply()" /></label>
              <label class="as-f"><span>Y</span><input type="number" v-model.number="st.cur.y" @change="st.apply()" /></label>
              <label class="as-f"><span>W</span><input type="number" min="10" v-model.number="st.cur.w" @change="st.apply()" /></label>
              <label class="as-f"><span>H</span><input type="number" min="10" v-model.number="st.cur.h" @change="st.apply()" /></label>
            </div>
            <label class="as-f"><span>旋转</span><input type="number" v-model.number="st.cur.rotate" @change="st.apply()" /><span class="as-unit">°</span></label>
            <label class="as-f"><span>透明度</span><input type="number" min="0" max="100" v-model.number="staticOpacity" @change="onStaticOpacity" /><span class="as-unit">%</span></label>
            <label class="as-f"><span>锚点X</span><input type="number" :value="st.cur.originX !== undefined ? st.cur.originX : Math.round(st.cur.w / 2)" @change="st.onOriginChange('originX', $event)" /></label>
            <label class="as-f"><span>锚点Y</span><input type="number" :value="st.cur.originY !== undefined ? st.cur.originY : Math.round(st.cur.h / 2)" @change="st.onOriginChange('originY', $event)" /></label>
          </details>

          <details open class="as-group">
            <summary>▼ 样式 Style</summary>
            <template v-if="st.cur.type === 'text'">
              <label class="as-f"><span>文字</span><input type="text" v-model="st.cur.text" @change="st.apply()" /></label>
              <label class="as-f"><span>字号</span><input type="number" min="8" v-model.number="st.cur.fontSize" @change="st.apply()" /></label>
              <label class="as-f"><span>颜色</span><input type="color" v-model="st.cur.color" @change="st.apply()" /></label>
              <label class="as-chk"><input type="checkbox" v-model="st.cur.bold" @change="st.apply()" /> 加粗</label>
            </template>
            <template v-else-if="st.cur.type === 'rect' || st.cur.type === 'circle'">
              <label class="as-f"><span>填充</span><input type="color" v-model="st.cur.color" @change="st.apply()" /></label>
              <label v-if="st.cur.type === 'rect'" class="as-f"><span>圆角</span><input type="number" min="0" v-model.number="st.cur.radius" @change="st.apply()" /><span class="as-unit">px</span></label>
            </template>
          </details>

          <details open class="as-group">
            <summary>▼ 动画 Animation</summary>
            <!-- 选中关键帧编辑 -->
            <div v-if="st.selectedKf" class="as-kf-edit">
              <span>帧：{{ propName(st.selectedKf.prop) }} @ {{ st.selectedKf.time }}ms</span>
              <input type="number" class="as-kf-edit-input" :value="st.selectedKf.value" @change="st.updateSelectedKfValue($event.target.value)" />
              <button class="as-btn as-btn-danger" @click="st.deleteKf()">🗑 删帧</button>
            </div>
            <!-- 属性行：当前值（播放头插值）+ ◇ 打关键帧 -->
            <div
              v-for="prop in st.ANIM_PROPS"
              :key="prop.key"
              class="as-prop-row"
              :class="{ active: st.hasKfs(st.cur, prop.key), sel: st.selectedKf && st.selectedKf.prop === prop.key }"
            >
              <span class="as-prop-name" :style="{ color: st.kfColor(prop.key) }">{{ prop.name }}</span>
              <span class="as-prop-val">{{ fmtPropValue(prop) }}</span>
              <button
                class="as-kf-btn"
                :class="{ has: st.hasKfs(st.cur, prop.key) }"
                @click="st.addKfToLayer(st.cur, prop.key, st.playheadMs)"
                :title="`在播放头 ${st.playheadMs}ms 给「${prop.name}」打关键帧`"
              >◇</button>
            </div>
            <div class="as-tip">◇ = 在播放头处给该属性打关键帧；同一属性两个关键帧之间自动补间；画布拖拽元素会自动记录位置关键帧。</div>
            <div class="as-label-sm">触发 / 参数（图层独立）</div>
            <div class="as-triggers">
              <button v-for="t in st.ANIM_TRIGGERS" :key="t.value" class="as-trigger" :class="{ active: st.curAnim.trigger === t.value }" @click="st.setLayerTrigger(t.value)">{{ t.name }}</button>
            </div>
            <label class="as-f"><span>时长</span><input type="number" min="100" step="100" v-model.number="st.curAnim.duration" @change="st.apply()" /><span class="as-unit">ms</span></label>
            <label class="as-f"><span>延迟</span><input type="number" min="0" step="100" v-model.number="st.curAnim.delay" @change="st.apply()" /><span class="as-unit">ms</span></label>
            <label class="as-f"><span>缓动</span>
              <select v-model="st.curAnim.easing" @change="st.apply()">
                <option v-for="e in st.ANIM_EASINGS" :key="e.value" :value="e.value">{{ e.name }}</option>
              </select>
            </label>
            <label class="as-f"><span>循环</span><input type="number" min="-1" v-model.number="st.curAnim.count" @change="st.apply()" /><span class="as-unit">-1无限</span></label>
          </details>
        </template>
        <div v-else class="as-right-empty">👆 点画布元素或左侧图层选中，再调整属性 / 做动画</div>
      </div>
    </div>

    <!-- ===== 时间轴 ===== -->
    <div class="as-tl">
      <div class="as-tl-head">
        <span>⏱ 时间轴 · 共 {{ st.layers.length }} 条轨道 · {{ st.curAnim.duration || 1000 }}ms</span>
        <span class="as-tl-tools">
          <label class="as-chk-sm"><input type="checkbox" v-model="st.snapEnabled" /> 对齐</label>
          <input type="range" class="as-range-sm" min="50" max="200" v-model.number="st.timelineZoom" title="时间轴缩放" />
        </span>
        <span class="as-tl-pos">{{ st.fmtTime(st.playheadMs) }}</span>
      </div>
      <div class="as-tl-scroll">
        <div class="as-tl-inner" ref="tlInner" :style="{ minWidth: (640 * st.timelineZoom / 100) + 'px' }">
          <div class="as-tl-ticks" @click="onTicksClick($event)">
            <span v-for="t in ticks" :key="t" class="as-tl-tick" :style="{ left: t + '%' }">{{ Math.round((st.curAnim.duration || 1000) * t / 100) }}ms</span>
          </div>
          <!-- 每图层一条主轨道：名称 + 合并关键帧；点开展开属性轨道 -->
          <div v-for="l in st.layers" :key="l.id" class="as-tl-layer" :class="{ active: st.selectedLayerId === l.id }">
            <div class="as-tr as-tr-main" @click="st.selectLayer(l.id)">
              <button class="as-tl-arrow" @click.stop="st.toggleExpand(l.id)" :title="st.isExpanded(l.id) ? '收起属性' : '展开属性'">{{ st.isExpanded(l.id) ? '▾' : '▸' }}</button>
              <span class="as-li-color" :style="{ background: layerColor(l) }"></span>
              <span class="as-tr-name as-tr-name-main">{{ st.layerName(l) }}</span>
              <div class="as-tr-lane" :ref="el => mainLanes[l.id] = el" @dblclick="onMainDblClick(l, $event)">
                <div
                  v-for="kf in st.allKfsFor(l)"
                  :key="kf.id"
                  class="as-kf as-kf-main"
                  :class="{ sel: st.selectedKf && st.selectedKf.id === kf.id }"
                  :style="{ left: kfTimePct(kf.time) + '%' }"
                  @mousedown.stop="st.startDragKf(kf, mainLanes[l.id])"
                  @click.stop="st.selectKf(kf)"
                  :title="`关键帧 @ ${kf.time}ms`"
                ></div>
              </div>
            </div>
            <!-- 展开：属性子轨道（位置X/位置Y/缩放/旋转/透明度） -->
            <template v-if="st.isExpanded(l.id)">
              <div v-for="prop in st.ANIM_PROPS" :key="l.id + '-' + prop.key" class="as-tr as-tr-sub" @dblclick="onTrackDblClick(l, prop, $event)">
                <span class="as-tr-name" :style="{ color: st.kfColor(prop.key) }">{{ prop.name }}</span>
                <div class="as-tr-lane" :ref="el => subLanes[l.id + '-' + prop.key] = el">
                  <div
                    v-for="kf in kfsForLayer(l, prop.key)"
                    :key="kf.id"
                    class="as-kf"
                    :class="{ sel: st.selectedKf && st.selectedKf.id === kf.id }"
                    :style="{ left: kfTimePct(kf.time) + '%', background: st.kfColor(prop.key) }"
                    @mousedown.stop="st.startDragKf(kf, subLanes[l.id + '-' + prop.key])"
                    @click.stop="st.selectKf(kf)"
                    :title="`${prop.name} @ ${kf.time}ms = ${kf.value}`"
                  ></div>
                </div>
              </div>
            </template>
          </div>
          <div class="as-playhead" :style="{ left: st.playheadPct + '%' }" @mousedown.stop="st.startDragPlayhead($event, tlInner)"></div>
        </div>
      </div>
      <div class="as-tl-footer">每图层一条主轨道 · ▸展开属性轨道 · 双击轨道打关键帧（两个关键帧之间自动补间）· 拖◇改时间 · 拖播放头预览</div>
    </div>

    <!-- ===== 状态栏 ===== -->
    <div class="as-status">
      <span>当前帧: {{ st.playheadMs.toFixed(0) }}ms</span>
      <span>选中: {{ st.cur ? st.layerName(st.cur) : '无' }}</span>
      <span>关键帧: {{ st.curKfs.length }}个</span>
      <span>图层: {{ st.layers.length }}个</span>
      <span class="as-status-r">项目: {{ st.projectName }} · {{ st.fps }}fps</span>
    </div>

    <!-- 右键菜单 -->
    <div v-if="st.ctxMenu.show" class="as-ctx" :style="{ left: st.ctxMenu.x + 'px', top: st.ctxMenu.y + 'px' }">
      <div class="as-ctx-item" @click="st.ctxCopy()">📋 复制图层</div>
      <div class="as-ctx-item" @click="st.ctxRename()">✏️ 重命名</div>
      <div class="as-ctx-item as-ctx-danger" @click="st.ctxDelete()">🗑 删除图层</div>
    </div>

    <!-- 图库弹窗 -->
    <n-modal v-model:show="st.galleryVisible" title="🖼 选择图片" style="width: 620px;" preset="card">
      <GalleryPicker @insert="st.onGalleryInsert" :columns="3" />
    </n-modal>
  </div>
</template>

<script setup>
import { ref, reactive, watch, onBeforeUnmount, computed } from 'vue'
import { useAnimStudioStore, setAnimNotify } from '../stores/animStudio.js'
import { sceneToHtml } from './animPresets.js'
import GalleryPicker from './GalleryPicker.vue'
import { useMessage } from 'naive-ui'
import { log } from '../utils/opLog.js'

const props = defineProps({ visible: { type: Boolean, default: false } })
const emit = defineEmits(['update:visible', 'applied'])
const st = useAnimStudioStore()
const message = useMessage()
// 注入提示回调（Pinia store 内无法直接 useMessage）
setAnimNotify((msg, type) => type === 'warn' ? message.warning(msg) : message.success(msg))

// 可见性同步：visible prop → store.open/close
watch(() => props.visible, v => {
  if (v) { st.open() }
  else { st.close() }
})

// ===== 菜单栏 =====
const openMenu = ref(null)
const menus = [
  {
    name: '文件',
    items: [
      { label: '新建动画', fn: () => { st.anim.layers = []; st.apply(); message.success('已新建空白动画') } },
      { label: '导出公众号代码', fn: exportWechat },
    ],
  },
  {
    name: '编辑',
    items: [
      { label: '删除选中图层', fn: () => { if (st.cur) st.removeLayer(st.cur.id) } },
      { label: '复制选中图层', fn: st.ctxCopy },
    ],
  },
  {
    name: '视图',
    items: [
      { label: '显示网格', fn: () => { st.showGrid = !st.showGrid } },
      { label: '显示标尺', fn: () => { st.showRulers = !st.showRulers } },
      { label: '适应画布', fn: fitCanvas },
      { label: '缩放 100%', fn: () => { st.canvasZoom = 100 } },
    ],
  },
  {
    name: '插入',
    items: [
      { label: '🖼 图片', fn: st.openGallery },
      { label: '🔤 文字', fn: () => st.addLayer('text') },
      { label: '▭ 矩形', fn: () => st.addLayer('rect') },
      { label: '◯ 圆形', fn: () => st.addLayer('circle') },
      { label: '🧩 SVG', fn: pickSvg },
    ],
  },
  {
    name: '动画',
    items: [
      { label: '▶ 播放预览', fn: st.previewNow },
      { label: '🔁 循环预览', fn: () => { st.previewLoop = !st.previewLoop } },
      { label: '💾 应用到文章', fn: applyToArticle },
    ],
  },
]
function toggleMenu(name) {
  openMenu.value = openMenu.value === name ? null : name
}
function runMenu(it) {
  openMenu.value = null
  if (it.fn) it.fn()
}

// ===== 工具栏 =====
const canvasEl = ref(null)
function fitCanvas() {
  st.canvasZoom = 100
}
function onCanvasMouseDown(e) {
  if (e.target === canvasEl.value) st.selectedLayerId = null
  st.ctxMenu.show = false
}

// ===== 图层右键菜单 =====
function onLayersCtx(e) {
  const li = e.target.closest('.as-li')
  if (!li) return
  const idx = Array.from(li.parentElement.children).indexOf(li)
  const l = st.layers[idx]
  if (l) st.onLayersCtx(e, l.id)
}

// ===== SVG 导入 =====
const svgInput = ref(null)
function pickSvg() { svgInput.value && svgInput.value.click() }
function onSvgFile(e) {
  const file = e.target.files && e.target.files[0]
  e.target.value = ''
  if (!file) return
  const reader = new FileReader()
  reader.onload = () => st.onSvgFile(String(reader.result || ''))
  reader.readAsText(file)
}

// ===== 时间轴 =====
const tlInner = ref(null)
const mainLanes = reactive({})
const subLanes = reactive({})
const ticks = [0, 25, 50, 75, 100]
function onMainDblClick(l, e) {
  const lane = mainLanes[l.id]
  if (lane) st.onMainDblClick(l, e, lane)
}
function onTrackDblClick(l, prop, e) {
  const lane = subLanes[l.id + '-' + prop.key]
  if (lane) st.onTrackDblClick(l, prop, e, lane)
}
function kfsForLayer(l, key) {
  if (!l.anim || !Array.isArray(l.anim.keyframes)) return []
  return l.anim.keyframes.filter(k => k.prop === key).sort((a, b) => a.time - b.time)
}
function kfTimePct(time) {
  const d = st.curAnim.duration || 1000
  return d > 0 ? (time / d) * 100 : 0
}
function propName(key) {
  const p = st.ANIM_PROPS.find(x => x.key === key)
  return p ? p.name : key
}
function fmtPropValue(prop) {
  if (!st.cur) return '-'
  const v = st.getPropValueAt(st.cur, prop.key)
  return typeof v === 'number' ? Math.round(v * 100) / 100 : v
}
function onTicksClick(e) {
  if (!tlInner.value) return
  const rect = tlInner.value.getBoundingClientRect()
  if (!rect.width) return
  const p = Math.min(100, Math.max(0, ((e.clientX - rect.left) / rect.width) * 100))
  st.playheadMs = (p / 100) * (st.curAnim.duration || 1000)
  st.seekGsap(st.playheadMs)
}

// ===== 静态透明度（元素基础属性） =====
const staticOpacity = computed(() => {
  const c = st.cur
  return c && c.opacity !== undefined ? Math.round(c.opacity * 100) : 100
})
function onStaticOpacity() {
  if (st.cur) {
    st.cur.opacity = Math.min(1, Math.max(0, staticOpacity.value / 100))
    st.apply()
  }
}

// ===== 图层颜色标记 =====
function layerColor(l) {
  const map = { image: '#e91e63', text: '#2196f3', rect: '#ff9800', circle: '#4caf50', svg: '#9c27b0' }
  return map[l.type] || '#888'
}

// ===== 导出公众号代码 =====
function exportWechat() {
  st.apply()
  const board = st.targetEl
  if (!board || !document.body.contains(board)) { message.warning('未找到画板，请先新建'); return }
  // 生成画板积木的动画 HTML（style + 图层）
  const animData = st.anim
  const inner = sceneToHtml(animData)
  const styleAttr = board.getAttribute('style') || ''
  const html = `<section style="${styleAttr.replace(/"/g, '&quot;')}">${inner}</section>`
  navigator.clipboard.writeText(html).then(() => {
    message.success('✅ 公众号代码已复制（SVG + CSS 动画）')
  }).catch(() => message.warning('复制失败'))
  log('ANIM_EXPORT', { layers: animData.layers.length })
}

function applyToArticle() {
  st.apply()
  emit('applied')
  message.success('✅ 动画已应用到文章画板（导出公众号同样可播）')
}

function close() {
  st.close()
  emit('update:visible', false)
}

onBeforeUnmount(() => { st.close() })

function isTypingTarget(el) {
  return !!el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT' || el.isContentEditable === true)
}
// 工作台打开时的键盘（注册在 window 捕获阶段：先于编辑器的 document 捕获处理器，
// 免得在面板里按 Delete 把正文里选中的积木删掉）
//   Delete/Backspace → 优先删选中关键帧；否则删选中图层（锁定图层不删）
//   Ctrl/Cmd+Z       → 还原上一次删掉的图层（目前只覆盖 "删除" 这一种操作）
function onKeydown(e) {
  if (!props.visible) return
  if (isTypingTarget(document.activeElement)) return
  // Ctrl/Cmd+Z：还原上次删的图层；拿不到可还原内容时放行走编辑器撤销
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && (e.key === 'z' || e.key === 'Z')) {
    if (st.restoreLastDeletedLayer && st.restoreLastDeletedLayer()) {
      e.preventDefault()
      e.stopPropagation()
      message.success('已还原上次删除的图层')
    }
    return
  }
  if (e.key !== 'Delete' && e.key !== 'Backspace') return
  // 1) 选中了关键帧 → 删关键帧（保持原行为）
  if (st.selectedKf && st.cur) {
    e.preventDefault()
    e.stopPropagation()
    st.deleteKf()
    return
  }
  // 2) 只选中了图层 → 删图层
  const l = st.cur
  if (l) {
    e.preventDefault()
    e.stopPropagation()
    if (l.locked) {
      message.warning('图层已锁定，先解锁再删（也可右键删除）')
      return
    }
    const nm = st.layerName ? st.layerName(l) : (l.name || l.type || '图层')
    if (st.removeLayer(l.id)) message.success('已删除图层：' + nm + '（Ctrl+Z 可还原）')
    return
  }
  // 3) 工作台开着但没选中任何图层 → 吞掉，别让正文里的积木被误删
  e.preventDefault()
  e.stopPropagation()
}
window.addEventListener('keydown', onKeydown, true)
onBeforeUnmount(() => {
  st.close()
  window.removeEventListener('keydown', onKeydown, true)
})
</script>

<style scoped>
/* ===== 深色 AE 主题 ===== */
.as {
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
/* 菜单栏 */
.as-menubar {
  display: flex; align-items: center; gap: 8px;
  padding: 6px 12px;
  background: #252525;
  border-bottom: 1px solid #333;
}
.as-title { font-weight: 700; color: #fff; font-size: 13px; margin-right: 12px; }
.as-menus { display: flex; gap: 2px; flex: 1; }
.as-menu { position: relative; }
.as-menu-btn {
  background: none; border: none; color: #bbb; font-size: 12px;
  padding: 4px 8px; border-radius: 4px; cursor: pointer;
}
.as-menu-btn:hover { background: #333; color: #fff; }
.as-menu-drop {
  position: absolute; top: 100%; left: 0; z-index: 99996;
  background: #2d2d2d; border: 1px solid #444; border-radius: 6px;
  min-width: 150px; padding: 4px 0; box-shadow: 0 4px 16px rgba(0,0,0,0.5);
}
.as-menu-item { padding: 6px 14px; cursor: pointer; color: #ccc; }
.as-menu-item:hover { background: #0078d4; color: #fff; }
.as-menubar-right { display: flex; align-items: center; gap: 8px; }
.as-autosave { color: #666; font-size: 11px; }

/* 工具栏 */
.as-toolbar {
  display: flex; align-items: center; gap: 6px;
  padding: 5px 12px;
  background: #232323;
  border-bottom: 1px solid #333;
}
.as-tb-sep { width: 1px; height: 18px; background: #3a3a3a; margin: 0 4px; }
.as-tb-label { color: #888; font-size: 11px; }
.as-tb-val { color: #aaa; font-size: 11px; min-width: 34px; }
.as-time { color: #ff5252; font-family: monospace; font-size: 13px; min-width: 76px; }

.as-btn {
  padding: 4px 10px;
  border: 1px solid #444;
  border-radius: 5px;
  background: #2d2d2d;
  font-size: 12px;
  cursor: pointer;
  color: #ccc;
}
.as-btn:hover:not(:disabled) { border-color: #0078d4; color: #fff; }
.as-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.as-btn.on { background: #0078d4; color: #fff; border-color: #0078d4; }
.as-btn-primary { background: #0078d4; border-color: #0078d4; color: #fff; }
.as-btn-primary:hover:not(:disabled) { background: #1a86d8; color: #fff; }
.as-btn-danger { border-color: #5c2b2b; color: #ff8a8a; }
.as-btn-danger:hover:not(:disabled) { background: #3d2020; }
.as-range-sm { width: 90px; accent-color: #0078d4; }

/* 三区 */
.as-body { flex: 1; min-height: 0; display: flex; }
.as-left, .as-right { width: 215px; flex-shrink: 0; padding: 10px 12px; overflow-y: auto; background: #232323; }
.as-left { border-right: 1px solid #333; }
.as-right { border-left: 1px solid #333; }
.as-label { font-weight: 600; color: #888; font-size: 11px; margin: 10px 0 6px; text-transform: uppercase; letter-spacing: 0.5px; }
.as-label:first-child { margin-top: 0; }
.as-label-sm { color: #777; font-size: 11px; margin: 8px 0 4px; }
.as-board { padding: 6px 8px; border: 1px solid #444; border-radius: 6px; background: #2d2d2d; color: #ddd; }
.as-board.off { color: #ff8a8a; border-color: #5c2b2b; }

.as-add-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px; }
.as-add { padding: 6px 2px; border: 1px solid #444; border-radius: 6px; background: #2d2d2d; font-size: 11px; color: #ccc; cursor: pointer; }
.as-add:hover { border-color: #0078d4; color: #fff; }

.as-layers { max-height: 220px; overflow-y: auto; }
.as-li { display: flex; align-items: center; gap: 5px; padding: 4px 6px; border-radius: 5px; cursor: pointer; color: #bbb; border: 1px solid transparent; }
.as-li:hover { background: #2a2a2a; }
.as-li.active { background: #0f3554; border-color: #0078d4; color: #fff; }
.as-li.dragging { opacity: 0.5; border: 1px dashed #0078d4; }
.as-li-eye { border: none; background: none; color: #4caf50; cursor: pointer; font-size: 10px; padding: 0; }
.as-li-eye.off { color: #666; }
.as-li-lock { border: none; background: none; color: #777; cursor: pointer; font-size: 10px; padding: 0; }
.as-li-lock.on { color: #ff9800; }
.as-li-color { width: 8px; height: 8px; border-radius: 2px; flex-shrink: 0; }
.as-li-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.as-li-type { opacity: 0.5; }
.as-li-del { border: none; background: none; color: #666; cursor: pointer; font-size: 11px; padding: 0; }
.as-li-del:hover { color: #ff8a8a; }
.as-li-empty { color: #666; padding: 12px 0; text-align: center; }
.as-li-rename input { width: 100%; background: #1e1e1e; border: 1px solid #0078d4; color: #fff; border-radius: 4px; padding: 2px 4px; font-size: 12px; outline: none; }
.as-tip { color: #666; font-size: 10px; margin-top: 8px; line-height: 1.6; }

/* 画布 */
.as-mid { flex: 1; min-width: 0; display: flex; flex-direction: column; padding: 10px 14px; }
.as-mid-label { color: #888; font-size: 11px; margin-bottom: 8px; }
.as-stage { flex: 1; min-height: 0; background: #2a2a2a; border-radius: 8px; display: flex; align-items: center; justify-content: center; overflow: auto; }
.as-canvas {
  position: relative;
  width: 640px; height: 360px;
  background: #fff;
  border-radius: 4px;
  box-shadow: 0 4px 24px rgba(0,0,0,0.5);
  overflow: hidden;
  flex-shrink: 0;
  margin: 20px;
}
.as-grid-overlay {
  position: absolute; inset: 0; z-index: 0; pointer-events: none;
  background-image: linear-gradient(#eee 1px, transparent 1px), linear-gradient(90deg, #eee 1px, transparent 1px);
  background-size: 20px 20px;
}
.as-cl { position: absolute; box-sizing: border-box; cursor: move; }
.as-cl.selected { outline: 2px solid #0078d4; outline-offset: 1px; }
.as-cl.hidden { outline: 1px dashed #999 !important; opacity: 0.35; }
.as-ph { width: 100%; height: 100%; background: #e8eefb; display: flex; align-items: center; justify-content: center; font-size: 24px; color: #999; }
.as-tx { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; text-align: center; overflow: hidden; box-sizing: border-box; }
.as-sh { width: 100%; height: 100%; }
.as-svg { width: 100%; height: 100%; overflow: hidden; }
.as-svg :deep(svg) { width: 100%; height: 100%; display: block; }
.as-h { position: absolute; width: 8px; height: 8px; background: #fff; border: 1px solid #0078d4; border-radius: 1px; z-index: 5; }
.as-h-nw { left: -5px; top: -5px; cursor: nwse-resize; }
.as-h-n { left: 50%; top: -5px; transform: translateX(-50%); cursor: ns-resize; }
.as-h-ne { right: -5px; top: -5px; cursor: nesw-resize; }
.as-h-e { right: -5px; top: 50%; transform: translateY(-50%); cursor: ew-resize; }
.as-h-se { right: -5px; bottom: -5px; cursor: nwse-resize; }
.as-h-s { left: 50%; bottom: -5px; transform: translateX(-50%); cursor: ns-resize; }
.as-h-sw { left: -5px; bottom: -5px; cursor: nesw-resize; }
.as-h-w { left: -5px; top: 50%; transform: translateY(-50%); cursor: ew-resize; }
.as-anchor {
  position: absolute; width: 11px; height: 11px;
  transform: translate(-50%, -50%);
  border: 1px solid #ff5252; background: #fff; border-radius: 50%;
  cursor: crosshair; z-index: 6;
  box-shadow: 0 0 4px rgba(255,82,82,0.6);
}
.as-anchor::before, .as-anchor::after { content: ''; position: absolute; background: #ff5252; }
.as-anchor::before { left: 50%; top: -4px; width: 1px; height: 17px; transform: translateX(-50%); }
.as-anchor::after { top: 50%; left: -4px; height: 1px; width: 17px; transform: translateY(-50%); }
.as-dragtip { position: absolute; z-index: 10; background: rgba(0,0,0,0.8); color: #fff; font-size: 11px; padding: 2px 8px; border-radius: 4px; pointer-events: none; font-family: monospace; }
.as-mid-tip { color: #666; font-size: 10px; margin-top: 8px; }

/* 属性 */
.as-right-empty { color: #666; padding: 20px 6px; text-align: center; line-height: 1.8; }
.as-group { border: 1px solid #333; border-radius: 6px; margin-bottom: 8px; background: #262626; }
.as-group summary { padding: 6px 10px; cursor: pointer; color: #ddd; font-weight: 600; font-size: 12px; user-select: none; }
.as-group summary:hover { color: #fff; }
.as-group > div { padding: 6px 10px 8px; }
.as-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; padding: 6px 10px 8px; }
.as-f { display: flex; align-items: center; gap: 4px; margin-bottom: 5px; color: #aaa; }
.as-f > span { width: 46px; flex-shrink: 0; color: #888; }
.as-f input, .as-f select { flex: 1; min-width: 0; padding: 3px 6px; border: 1px solid #444; border-radius: 5px; font-size: 12px; outline: none; background: #1e1e1e; color: #eee; }
.as-f input:focus, .as-f select:focus { border-color: #0078d4; }
.as-f input[type="color"] { padding: 0; height: 26px; flex: 0 0 40px; }
.as-chk { display: flex; align-items: center; gap: 6px; color: #aaa; margin-bottom: 5px; }
.as-chk-sm { display: flex; align-items: center; gap: 4px; color: #888; font-size: 11px; }
.as-unit { color: #666; flex-shrink: 0; font-size: 11px; }
.as-triggers { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 6px; }
.as-trigger { padding: 3px 7px; border: 1px solid #444; border-radius: 11px; background: #2d2d2d; font-size: 11px; color: #aaa; cursor: pointer; }
.as-trigger.active { background: #0f3554; border-color: #0078d4; color: #fff; }
.as-prop { display: flex; align-items: center; gap: 5px; margin-bottom: 5px; }
.as-prop-name { width: 56px; flex-shrink: 0; font-size: 11px; }
.as-prop-row {
  display: flex; align-items: center; gap: 6px;
  padding: 4px 6px; border-radius: 5px; margin-bottom: 3px;
  border: 1px solid transparent;
}
.as-prop-row.active { border-color: #333; background: #262626; }
.as-prop-row.sel { border-color: #ff9800; background: #33280f; }
.as-prop-val {
  flex: 1; text-align: right; color: #aaa;
  font-family: monospace; font-size: 11px;
}
.as-kf-btn {
  width: 22px; height: 22px;
  border: 1px solid #444; border-radius: 4px;
  background: #2d2d2d; color: #666;
  cursor: pointer; font-size: 12px; line-height: 1;
}
.as-kf-btn:hover { border-color: #0078d4; color: #fff; }
.as-kf-btn.has { color: #ff9800; border-color: #ff9800; }
.as-kf-edit {
  display: flex; align-items: center; gap: 6px;
  background: #0f3554; border: 1px solid #0078d4;
  border-radius: 5px; padding: 5px 8px; margin-bottom: 8px;
  color: #ddd; font-size: 11px;
}
.as-kf-edit-input {
  width: 70px; padding: 2px 5px;
  border: 1px solid #444; border-radius: 4px;
  background: #1e1e1e; color: #eee; font-size: 12px; outline: none;
}
.as-kf-edit-input:focus { border-color: #0078d4; }
.as-range { flex: 1; min-width: 0; accent-color: #0078d4; }
.as-prop-input { width: 60px; padding: 2px 5px; border: 1px solid #444; border-radius: 5px; font-size: 12px; outline: none; background: #1e1e1e; color: #eee; }
.as-prop-input:disabled { opacity: 0.4; }
.as-kf-actions { display: flex; gap: 6px; margin-top: 8px; }

/* 时间轴 */
.as-tl { border-top: 1px solid #333; background: #232323; padding: 6px 12px 4px; }
.as-tl-head { display: flex; align-items: center; justify-content: space-between; color: #aaa; font-size: 11px; margin-bottom: 4px; }
.as-tl-tools { display: flex; align-items: center; gap: 10px; }
.as-tl-pos { color: #ff5252; font-family: monospace; }
.as-tl-scroll { overflow-x: auto; }
.as-tl-inner { position: relative; }
.as-tl-ticks { position: relative; height: 16px; }
.as-tl-tick { position: absolute; transform: translateX(-50%); color: #555; font-size: 9px; }
.as-tr { position: relative; display: flex; align-items: center; height: 22px; border-bottom: 1px solid #2c2c2c; }
.as-tr:hover { background: #272727; }
.as-tr-main { height: 28px; background: #262626; cursor: pointer; }
.as-tr-main:hover { background: #2d2d2d; }
.as-tl-layer.active .as-tr-main { background: #0f3554; }
.as-tl-layer.active .as-tr-main:hover { background: #123f60; }
.as-tr-sub { padding-left: 8px; }
.as-tl-arrow { border: none; background: none; color: #888; cursor: pointer; font-size: 9px; padding: 0 4px 0 2px; flex-shrink: 0; }
.as-tl-arrow:hover { color: #fff; }
.as-tr-name { width: 56px; flex-shrink: 0; font-size: 11px; padding-left: 4px; }
.as-tr-name-main { width: auto; min-width: 56px; font-weight: 600; color: #ddd; }
.as-tr-lane { position: relative; flex: 1; height: 100%; }
.as-kf {
  position: absolute; top: 50%; width: 8px; height: 8px;
  transform: translate(-50%, -50%) rotate(45deg);
  cursor: ew-resize; border: 1px solid #fff;
  box-shadow: 0 1px 3px rgba(0,0,0,0.5);
}
.as-kf.sel { outline: 2px solid #ff5252; }
.as-kf-main { width: 10px; height: 10px; background: #e0e0e0; border: 1px solid #888; }
.as-kf-main.sel { background: #ff5252; border-color: #fff; }
.as-playhead { position: absolute; top: 0; bottom: 0; width: 2px; background: #ff5252; pointer-events: none; z-index: 3; }
.as-playhead::after { content: ''; position: absolute; top: 0; left: 50%; transform: translateX(-50%); border: 5px solid transparent; border-top-color: #ff5252; }
.as-tl-footer { color: #555; font-size: 10px; margin-top: 4px; }

/* 状态栏 */
.as-status {
  display: flex; align-items: center; gap: 18px;
  padding: 4px 12px;
  background: #1a1a1a;
  border-top: 1px solid #333;
  color: #777; font-size: 11px;
}
.as-status-r { margin-left: auto; }

/* 右键菜单 */
.as-ctx { position: fixed; z-index: 99995; background: #2d2d2d; border: 1px solid #444; border-radius: 8px; box-shadow: 0 4px 20px rgba(0,0,0,0.5); padding: 4px 0; min-width: 130px; }
.as-ctx-item { padding: 6px 14px; cursor: pointer; color: #ccc; }
.as-ctx-item:hover { background: #0078d4; color: #fff; }
.as-ctx-danger { color: #ff8a8a; }
.as-ctx-danger:hover { background: #5c2b2b; color: #fff; }
</style>
