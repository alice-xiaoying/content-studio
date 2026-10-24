<template>
  <div class="feel">
    <div class="feel-head">
      <h2>🎛 手感沙盒</h2>
      <span class="sub">调这里的数值 → 回编辑器试手感。参数即时生效，只存在本机（不进文章数据）。</span>
      <div class="grow"></div>
      <n-button size="small" @click="resetFeel()">恢复默认</n-button>
      <n-button size="small" type="primary" @click="$router.push('/')">回编辑器试</n-button>
    </div>

    <div class="grid">
      <section class="card">
        <h3>拖拽激活</h3>
        <label class="row">
          <span class="k">模式</span>
          <select v-model="feel.dragMode">
            <option value="threshold">移动即拖（推荐）</option>
            <option value="longpress">长按后拖</option>
          </select>
        </label>
        <label class="row">
          <span class="k">移动阈值</span>
          <input type="number" min="1" max="40" v-model.number="feel.dragThresholdPx" />
          <em>px · 移动超过它就开始拖</em>
        </label>
        <label class="row" :class="{ dim: feel.dragMode !== 'longpress' }">
          <span class="k">长按时长</span>
          <input type="number" min="80" max="1200" step="10" v-model.number="feel.longPressMs" />
          <em>ms · 仅「长按后拖」模式生效</em>
        </label>
      </section>

      <section class="card">
        <h3>键盘微调</h3>
        <label class="row">
          <span class="k">方向键步长</span>
          <input type="number" min="1" max="50" v-model.number="feel.nudgeStep" />
          <em>px</em>
        </label>
        <label class="row">
          <span class="k">Shift 步长</span>
          <input type="number" min="1" max="200" v-model.number="feel.nudgeStepShift" />
          <em>px</em>
        </label>
        <p class="tip">编辑器里选中积木、积木画板里选中元素后，←→↑↓ 按这个步长微调。</p>
      </section>

      <section class="card">
        <h3>撤销合并</h3>
        <label class="row">
          <span class="k">时间窗</span>
          <input type="number" min="0" max="2000" step="50" v-model.number="feel.undoCoalesceMs" />
          <em>ms · 窗口内连续改动算一步撤销</em>
        </label>
      </section>

      <section class="card wide">
        <h3>试拖区</h3>
        <p class="tip">
          现在：{{ feel.dragMode === 'longpress' ? `长按 ${feel.longPressMs}ms 后开始拖` : `移动 ${feel.dragThresholdPx}px 即开始拖` }}
          —— 按住下面的方块拖一下，感受合不合手。
        </p>
        <div class="pad" @mousedown="onDown">
          <div class="box" :class="{ active: dragActive }" :style="{ left: x + 'px', top: y + 'px' }">
            {{ dragActive ? '拖拽中…' : '按住我拖' }}
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { ref, onBeforeUnmount } from 'vue'
import { feel, resetFeel, feelNum, FEEL_DEFAULTS } from '../utils/feel.js'

const x = ref(12)
const y = ref(12)
const dragActive = ref(false)

let timer = null
let start = null
let origin = null

function activate() {
  dragActive.value = true
  if (timer) { clearTimeout(timer); timer = null }
}

function onDown(e) {
  start = { x: e.clientX, y: e.clientY }
  origin = { x: x.value, y: y.value }
  dragActive.value = false
  if (feel.dragMode === 'longpress') {
    timer = setTimeout(activate, feelNum('longPressMs', FEEL_DEFAULTS.longPressMs))
  }
  window.addEventListener('mousemove', onMove, true)
  window.addEventListener('mouseup', onUp, true)
}
function onMove(e) {
  const dx = e.clientX - start.x
  const dy = e.clientY - start.y
  const th = feelNum('dragThresholdPx', FEEL_DEFAULTS.dragThresholdPx)
  if (!dragActive.value) {
    if (feel.dragMode === 'threshold' && Math.hypot(dx, dy) >= th) activate()
    else return
  }
  x.value = Math.max(0, origin.x + dx)
  y.value = Math.max(0, origin.y + dy)
}
function onUp() {
  if (timer) { clearTimeout(timer); timer = null }
  dragActive.value = false
  window.removeEventListener('mousemove', onMove, true)
  window.removeEventListener('mouseup', onUp, true)
}
onBeforeUnmount(onUp)
</script>

<style scoped>
.feel { padding: 18px 22px; }
.feel-head { display: flex; align-items: baseline; gap: 12px; margin-bottom: 14px; }
.feel-head h2 { margin: 0; font-size: 18px; }
.feel-head .sub { font-size: 12px; color: #888; }
.grow { flex: 1; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 14px; }
.card { border: 1px solid #e8e8e8; border-radius: 10px; padding: 12px 14px; background: #fff; }
.card h3 { margin: 0 0 10px; font-size: 14px; color: #333; }
.card.wide { grid-column: 1 / -1; }
.row { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; font-size: 13px; }
.row .k { width: 92px; color: #666; }
.row input[type="number"], .row select { width: 92px; padding: 4px 6px; border: 1px solid #d9d9d9; border-radius: 6px; font-size: 13px; }
.row em { color: #999; font-size: 11px; font-style: normal; }
.row.dim { opacity: .45; }
.tip { margin: 6px 0 0; font-size: 12px; color: #888; line-height: 1.6; }
.pad { position: relative; height: 200px; border: 1px dashed #cfcfcf; border-radius: 8px; background: #fafafa; overflow: hidden; }
.box { position: absolute; width: 110px; height: 56px; border-radius: 8px; background: #e8f0fe; border: 1px solid #1a73e8; color: #1a73e8; display: flex; align-items: center; justify-content: center; font-size: 13px; cursor: grab; user-select: none; }
.box.active { background: #1a73e8; color: #fff; cursor: grabbing; }
</style>
