<template>
  <div class="size-panel" v-if="hasSelection" @click.stop>
    <div class="sp-head">📐 尺寸</div>

    <!-- 宽/高/最小高 -->
    <div class="sp-grid">
      <div class="sp-field">
        <span>宽度</span>
        <select class="sp-select" v-model="mode.w" @change="onModeChange('w')">
          <option value="auto">自动</option>
          <option value="custom">自定义</option>
        </select>
        <input v-if="mode.w === 'custom'" type="number" min="0" class="sp-input" v-model.number="box.w" placeholder="px" @change="commit" title="固定宽度（px）；flex 子项自动写 flex:0 0" />
      </div>
      <div class="sp-field">
        <span>高度</span>
        <select class="sp-select" v-model="mode.h" @change="onModeChange('h')">
          <option value="auto">自动</option>
          <option value="custom">自定义</option>
        </select>
        <input v-if="mode.h === 'custom'" type="number" min="0" class="sp-input" v-model.number="box.h" placeholder="px" @change="commit" title="固定高度（px）：内容超出自动隐藏（PS 式）；高度 0 = 全部隐藏" />
      </div>
      <div class="sp-field">
        <span>最小高</span>
        <select class="sp-select" v-model="mode.minH" @change="onModeChange('minH')">
          <option value="auto">自动</option>
          <option value="custom">自定义</option>
        </select>
        <input v-if="mode.minH === 'custom'" type="number" min="0" class="sp-input" v-model.number="box.minH" placeholder="px" @change="commit" title="最小高度（px）：保底下限，框不会塌；内容超出时长高，不裁剪" />
      </div>
    </div>

    <!-- 圆角：方角 / 圆角 + 半径 + 四角独立 -->
    <div class="sp-section">
      <div class="sp-label">圆角</div>
      <div class="sp-field">
        <select class="sp-select sp-select-wide" v-model="mode.br" @change="onBrModeChange">
          <option value="square">方角</option>
          <option value="round">圆角</option>
        </select>
        <template v-if="mode.br === 'round'">
          <input type="number" min="0" class="sp-input" v-model.number="box.br" placeholder="8" @change="commitBr" title="圆角半径（px）" />
          <span class="sp-unit">px</span>
        </template>
      </div>
      <div v-if="mode.br === 'round'" class="sp-grid">
        <label class="sp-field" v-for="(label, i) in cornerLabels" :key="i">
          <span>{{ label }}</span>
          <input type="number" min="0" class="sp-input" v-model.number="box.corners[i]" @change="commitBr" title="该角圆角半径（px），0=方角" />
          <span class="sp-unit">px</span>
        </label>
      </div>
    </div>

    <!-- 阴影：无 / 外阴影 / 内阴影 -->
    <div class="sp-section">
      <div class="sp-label">阴影</div>
      <div class="sp-field">
        <select class="sp-select sp-select-wide" v-model="mode.shadow" @change="onShadowModeChange">
          <option value="none">无阴影</option>
          <option value="outer">外阴影</option>
          <option value="inset">内阴影</option>
        </select>
      </div>
      <div v-if="mode.shadow !== 'none'" class="sp-grid">
        <label class="sp-field">
          <span>大小</span>
          <input type="number" min="0" class="sp-input" v-model.number="shadow.blur" placeholder="12" @change="commitShadow" title="阴影模糊大小（px）" />
        </label>
        <label class="sp-field">
          <span>偏移X</span>
          <input type="number" class="sp-input" v-model.number="shadow.x" placeholder="0" @change="commitShadow" title="水平偏移（px，负=向左）" />
        </label>
        <label class="sp-field">
          <span>偏移Y</span>
          <input type="number" class="sp-input" v-model.number="shadow.y" placeholder="4" @change="commitShadow" title="垂直偏移（px，负=向上）" />
        </label>
        <label class="sp-field">
          <span>透明</span>
          <input type="number" min="0" max="100" class="sp-input" v-model.number="shadow.opacity" placeholder="20" @change="commitShadow" title="阴影透明度（%，0=全透明）" />
          <span class="sp-unit">%</span>
        </label>
        <label class="sp-field sp-field-wide">
          <span>颜色</span>
          <input type="color" :value="shadowColorValue" @input="shadow.color = $event.target.value; commitShadow()" class="sp-picker" />
        </label>
      </div>
    </div>

    <!-- 内容约束（等比约束：图片装进框、不裁切） -->
    <div class="sp-section">
      <div class="sp-label">内容约束</div>
      <select class="sp-select" v-model="mode.fit" @change="onFitChange">
        <option value="auto">自适应（默认：框随内容长高）</option>
        <option value="contain">等比约束（图片装进框，不裁切）</option>
      </select>
      <div style="font-size:11px;color:#8a8a8a;line-height:1.5;margin:4px 0 0;">只对<b>显式设了宽/高</b>的框生效；等比约束 = 内部图片按比例缩进框内</div>
    </div>

    <!-- 四内边距（padding）：框内内容的留白 -->
    <div class="sp-section">
      <div class="sp-label">内边距</div>
      <div style="font-size:11px;color:#8a8a8a;line-height:1.5;margin:-2px 0 6px;">框里<b>内容到边框</b>的留白（padding）；要调框在页面上的位置，用下面的「边距」</div>
      <div class="sp-grid">
        <label class="sp-field">
          <span>上内边距</span>
          <input type="number" class="sp-input" v-model.number="box.pt" placeholder="0" @change="commit" />
        </label>
        <label class="sp-field">
          <span>下内边距</span>
          <input type="number" class="sp-input" v-model.number="box.pb" placeholder="0" @change="commit" />
        </label>
        <label class="sp-field">
          <span>左内边距</span>
          <input type="number" class="sp-input" v-model.number="box.pl" placeholder="0" @change="commit" />
        </label>
        <label class="sp-field">
          <span>右内边距</span>
          <input type="number" class="sp-input" v-model.number="box.pr" placeholder="0" @change="commit" />
        </label>
      </div>
    </div>

    <!-- 四边距 -->
    <div class="sp-section">
      <div class="sp-label">边距</div>
      <div style="font-size:11px;color:#8a8a8a;line-height:1.5;margin:-2px 0 6px;">作用于<b>框本身</b>（整块上下左右的位置）；框内内容的行距 / 段距 / 缩进请用「间距」面板</div>
      <div class="sp-grid">
        <label class="sp-field">
          <span>上边距</span>
          <input type="number" class="sp-input" v-model.number="box.mt" placeholder="0" @change="commit" />
        </label>
        <label class="sp-field">
          <span>下边距</span>
          <input type="number" class="sp-input" v-model.number="box.mb" placeholder="0" @change="commit" />
        </label>
        <label class="sp-field">
          <span>左边距</span>
          <input type="number" class="sp-input" v-model.number="box.ml" placeholder="0" @change="commit" />
        </label>
        <label class="sp-field">
          <span>右边距</span>
          <input type="number" class="sp-input" v-model.number="box.mr" placeholder="0" @change="commit" />
        </label>
      </div>
    </div>

    <div class="sp-row">
      <label class="sp-check">
        <input type="checkbox" :checked="box.overflow === 'hidden' || !!box.h" :disabled="!!box.h" @change="toggleOverflow($event.target.checked)" title="固定高度下自动裁剪（PS 式），无需手动开启" />
        <span>{{ box.h ? '固定高度下内容超出自动隐藏' : '溢出裁剪（内容超出框时隐藏）' }}</span>
      </label>
    </div>
    <div class="sp-actions">
      <button class="sp-btn sp-btn-primary" @click="reset">↺ 全部恢复自适应</button>
    </div>
    <div class="sp-tip">圆角作用于图片和边框（一起圆/方）；最小高只是保底下限，强制压缩请用高度；高度 &lt; 内容时整体隐藏（PS 式）。</div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, nextTick } from 'vue'
import { useEditorStore } from '../stores/editor'

const store = useEditorStore()

const hasSelection = computed(() => {
  if (store.activeSectionPath && store.activeSectionPath.length) return true
  return store.activeSectionPos !== null && store.activeSectionPos !== undefined
})

const cornerLabels = ['左上', '右上', '右下', '左下']

const box = reactive({
  w: null, h: null, minH: null,
  mt: null, mr: null, mb: null, ml: null,
  pt: null, pr: null, pb: null, pl: null,
  fit: null,
  br: null, corners: [true, true, true, true],
  shadow: null,
  overflow: null,
})
const shadow = reactive({ type: 'outer', blur: 12, x: 0, y: 4, opacity: 20, color: '#000000' })
const mode = reactive({ w: 'auto', h: 'auto', minH: 'auto', br: 'square', shadow: 'none', fit: 'auto' })

const shadowColorValue = computed(() => {
  const c = shadow.color || '#000000'
  return /^#[0-9a-fA-F]{6}$/.test(c) ? c : '#000000'
})

function loadBox() {
  loadingBox = true
  const b = store.getActiveSectionBox() || {}
  box.w = b.w ?? null
  box.h = b.h ?? null
  box.minH = b.minH ?? null
  box.mt = b.mt ?? null
  box.mr = b.mr ?? null
  box.mb = b.mb ?? null
  box.ml = b.ml ?? null
  box.pt = b.pt ?? null
  box.pr = b.pr ?? null
  box.pb = b.pb ?? null
  box.pl = b.pl ?? null
  box.fit = b.fit || null
  mode.fit = box.fit === 'contain' ? 'contain' : 'auto'
  box.br = b.br ?? null
  // corners 数值数组（旧布尔数据转数值：true→br，false→0）
  if (Array.isArray(b.corners) && b.corners.length === 4) {
    box.corners = b.corners.map(c => (typeof c === 'boolean' ? (c ? (box.br || 8) : 0) : (c ?? 0)))
  } else {
    const r = box.br || 0 // 无圆角配置时四角全 0（不能默认 8，否则一改宽度积木就变圆角）
    box.corners = [r, r, r, r]
  }
  box.shadow = b.shadow || null
  box.overflow = b.overflow || null
  mode.w = box.w !== null ? 'custom' : 'auto'
  mode.h = box.h !== null ? 'custom' : 'auto'
  mode.minH = box.minH !== null ? 'custom' : 'auto'
  mode.br = (box.br !== null || box.corners.some(c => c > 0)) ? 'round' : 'square'
  mode.shadow = (box.shadow && box.shadow.type) || 'none'
  if (box.shadow) {
    shadow.type = box.shadow.type || 'outer'
    shadow.blur = box.shadow.blur ?? 12
    shadow.x = box.shadow.x ?? 0
    shadow.y = box.shadow.y ?? 4
    shadow.opacity = Math.round((box.shadow.opacity ?? 0.2) * 100)
    shadow.color = box.shadow.color || '#000000'
  }
  loadingBox = false
}

function reload() { nextTick(loadBox) }
// 输入即生效（实时）：面板数值一变，250ms 后自动提交（防抖，避免连打时狂写文档/狂压撤销）
let liveTimer = null
let loadingBox = false
function commitLive() {
  clearTimeout(liveTimer)
  liveTimer = setTimeout(() => { if (!loadingBox) commit() }, 250)
}
watch(box, () => commitLive(), { deep: true })
// immediate：面板挂载时立即读取当前积木 box（否则初始 reactive 值（含布尔 corners）会被第一次 commit 提交）
watch(() => store.activeSectionPath, reload, { immediate: true })
watch(() => store.activeSectionPos, reload, { immediate: true })

function onFitChange() {
  box.fit = mode.fit === 'contain' ? 'contain' : null
  commit()
}

function onModeChange(key) {
  if (mode[key] === 'auto') box[key] = null
  commit()
}

// ===== 圆角（四角各自数值，0=方角） =====
function onBrModeChange() {
  if (mode.br === 'square') {
    box.br = null
    box.corners = [0, 0, 0, 0]
    store.setActiveSectionCorner(null)
  } else {
    if (box.corners.every(c => c === 0)) box.corners = [8, 8, 8, 8]
    commitBr()
  }
}
function commitBr() {
  if (mode.br !== 'round') return
  box.br = Math.max(...box.corners) || null
  store.setActiveSectionCorner(box.br, [...box.corners])
}

// ===== 阴影 =====
function onShadowModeChange() {
  if (mode.shadow === 'none') {
    box.shadow = null
    commit()
  } else {
    shadow.type = mode.shadow
    box.shadow = {
      type: mode.shadow,
      blur: shadow.blur,
      x: shadow.x,
      y: shadow.y,
      opacity: (shadow.opacity ?? 20) / 100,
      color: shadow.color,
    }
    commit()
  }
}
function commitShadow() {
  if (mode.shadow === 'none') return
  box.shadow = {
    type: mode.shadow,
    blur: shadow.blur,
    x: shadow.x,
    y: shadow.y,
    opacity: (shadow.opacity ?? 20) / 100,
    color: shadow.color,
  }
  commit()
}

function commit() {
  const patch = { ...box }
  Object.keys(patch).forEach(k => {
    if (patch[k] === '' || patch[k] === undefined) patch[k] = null
  })
  store.setActiveSectionBox(patch)
}

function toggleOverflow(on) {
  box.overflow = on ? 'hidden' : null
  commit()
}

function reset() {
  store.clearActiveSectionBox()
  store.setActiveSectionCorner(null)
  loadBox()
}
</script>

<style scoped>
.size-panel {
  padding: 10px 12px;
  border-top: 1px solid #eee;
  font-size: 12px;
}
.sp-head {
  font-weight: 600;
  color: #333;
  margin-bottom: 8px;
}
.sp-section {
  margin-top: 8px;
}
.sp-label {
  color: #888;
  margin-bottom: 4px;
  font-size: 11px;
}
.sp-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px 8px;
}
.sp-field {
  display: flex;
  align-items: center;
  gap: 4px;
  color: #666;
}
.sp-field > span {
  width: 34px;
  flex-shrink: 0;
}
.sp-field-wide > span {
  width: 34px;
}
.sp-unit {
  color: #999;
  flex-shrink: 0;
}
.sp-select {
  flex: 0 0 52px;
  padding: 3px 2px;
  border: 1px solid #d0d5dd;
  border-radius: 5px;
  font-size: 12px;
  outline: none;
  background: #fff;
}
.sp-select-wide {
  flex: 0 0 76px;
}
.sp-input {
  flex: 1;
  min-width: 0;
  padding: 3px 6px;
  border: 1px solid #d0d5dd;
  border-radius: 5px;
  font-size: 12px;
  outline: none;
}
.sp-select:focus,
.sp-input:focus {
  border-color: #1a73e8;
}
.sp-picker {
  width: 34px;
  height: 24px;
  padding: 0;
  border: 1px solid #d0d5dd;
  border-radius: 5px;
  background: #fff;
  cursor: pointer;
}
.sp-corners {
  display: flex;
  gap: 10px;
  margin-top: 6px;
}
.sp-check {
  display: flex;
  align-items: center;
  gap: 4px;
  color: #555;
  cursor: pointer;
}
.sp-check input:disabled + span {
  color: #999;
}
.sp-row {
  margin-top: 10px;
}
.sp-actions {
  margin-top: 10px;
}
.sp-btn {
  width: 100%;
  padding: 5px 0;
  border: 1px solid #d0d5dd;
  border-radius: 6px;
  background: #fff;
  color: #555;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.1s;
}
.sp-btn:hover {
  border-color: #1a73e8;
  color: #1a73e8;
  background: #f5f9ff;
}
.sp-tip {
  margin-top: 8px;
  color: #999;
  line-height: 1.5;
}
</style>
