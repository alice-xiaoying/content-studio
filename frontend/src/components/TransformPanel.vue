<template>
  <!--
    变换面板（第 19 批）
    用户拍板：旋转**允许任意角度，精度 0.1°**，"剩下的约掉"（坐标/尺寸一律取整）。

    ⚠️ 三条设计约束（写在最前面，改之前先读）：
    ① transform 按 CSS 规范**不改变布局占位** → 旋转后视觉上会盖住邻居。这是语义，不是 bug
       （Figma 同行为）。面板底部有一行提示，别删。
    ② 带 rotate/flip 的积木**不参与嵌套传导**（utils/nestedFit.js 里 hasTransform 已豁免），
       因为 getBoundingClientRect() 返回的是外接矩形，不代表占位。
    ③ 角度存 0.1° 精度（Math.round(deg*10)/10），其余进 web 的数值一律取整 ——
       浮点会累积误差，这正是用户说的"跑偏"的来源。
  -->
  <div v-if="hasSelection" class="tf-panel">
    <div class="tf-head">
      <SgIcon name="rotate" :size="13" />
      <span>变换</span>
    </div>

    <!-- 布局模式（第 21 批 · S2 自由定位）：
         流式 = 默认（老文章没有 mode 字段，一律按流式，渲染一字不差）
         偏移 = 声明"视觉变换块"（渲染同流式+tf，留给 reserve/S3 面板分组）
         自由 = 整数坐标绝对定位 + z-index，参照系 = 最近定位祖先 -->
    <div class="tf-modes">
      <button
        v-for="m in MODES"
        :key="m.v"
        class="tf-mbtn"
        :class="{ on: mode === m.v }"
        @click="setMode(m.v)">{{ m.t }}</button>
    </div>

    <!-- 自由定位参数 -->
    <div v-if="mode === 'free'" class="tf-free">
      <div class="tf-fcell">
        <span class="tf-flabel">X</span>
        <n-input-number v-model:value="freeX" size="small" :step="10" class="tf-num" @update:value="commitFree" />
      </div>
      <div class="tf-fcell">
        <span class="tf-flabel">Y</span>
        <n-input-number v-model:value="freeY" size="small" :step="10" class="tf-num" @update:value="commitFree" />
      </div>
      <div class="tf-fcell">
        <span class="tf-flabel">宽</span>
        <n-input-number v-model:value="freeW" size="small" :min="0" :step="10" placeholder="自动" class="tf-num" @update:value="commitFree" />
      </div>
      <div class="tf-fcell">
        <span class="tf-flabel">高</span>
        <n-input-number v-model:value="freeH" size="small" :min="0" :step="10" placeholder="自动" class="tf-num" @update:value="commitFree" />
      </div>
      <div class="tf-fcell">
        <span class="tf-flabel">层级</span>
        <n-input-number v-model:value="freeZ" size="small" :min="-99" :max="99" :step="1" class="tf-num" @update:value="commitFree" />
      </div>
    </div>
    <div v-if="mode === 'free'" class="tf-tip">
      自由定位：坐标相对定位容器（顶层=白板，嵌套=父积木），拖动可直接移动；
      不撑开父容器、不参与嵌套自适应
    </div>

    <!-- 旋转 -->
    <div class="tf-row">
      <span class="tf-label">旋转</span>
      <n-input-number
        v-model:value="rotate"
        size="small"
        :min="-360"
        :max="360"
        :step="15"
        :precision="1"
        class="tf-num"
        @update:value="onRotateInput" />
      <span class="tf-unit">°</span>
    </div>
    <div class="tf-quick">
      <button
        v-for="d in QUICK"
        :key="d"
        class="tf-qbtn"
        :class="{ on: normalizedRotate === d }"
        @click="setRotate(d)">{{ d }}°</button>
    </div>

    <!-- 镜像 -->
    <div class="tf-row tf-row-gap">
      <button class="tf-flip" :class="{ on: flipX }" @click="toggleFlip('x')" title="水平镜像（左右翻）">
        <SgIcon name="flipH" :size="14" /><span>水平</span>
      </button>
      <button class="tf-flip" :class="{ on: flipY }" @click="toggleFlip('y')" title="垂直镜像（上下翻）">
        <SgIcon name="flipV" :size="14" /><span>垂直</span>
      </button>
    </div>

    <!-- 不透明度 -->
    <div class="tf-row">
      <span class="tf-label">不透明度</span>
      <n-slider
        v-model:value="opacityPct"
        :min="0"
        :max="100"
        :step="1"
        class="tf-slider"
        @update:value="onOpacity" />
      <span class="tf-val">{{ opacityPct }}%</span>
    </div>

    <div class="tf-tip">旋转是视觉效果，不改变占位——可能盖住相邻积木</div>
  </div>
  <div v-else class="tf-empty">选中一个积木后可调变换</div>
</template>

<script setup>
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { useEditorStore } from '../stores/editor'
import { normBoxMode } from './tiptap/sectionTree.js'
import SgIcon from './SgIcon.vue'

const store = useEditorStore()

const rotate = ref(0)
const flipX = ref(false)
const flipY = ref(false)
const opacityPct = ref(100)

// ── 布局模式（第 21 批）─────────────────────────────────────────
const MODES = [
  { v: 'flow', t: '流式' },
  { v: 'offset', t: '偏移' },
  { v: 'free', t: '自由' },
]
const mode = ref('flow')
const freeX = ref(0)
const freeY = ref(0)
const freeW = ref(null)
const freeH = ref(null)
const freeZ = ref(1)

const QUICK = [0, 90, 180, 270]

// 选中态判定：顶层积木（activeSectionPos 有值）或嵌套积木（activeSectionPath 有长度）都算"已选中"。
// 旧写法只认 activeSectionPath → 顶层积木（含顶层容器）永远拿不到变换面板，表现为"容器本身不能旋转"。
const hasSelection = computed(() => !!(store.activeSectionPath && store.activeSectionPath.length) || store.activeSectionPos != null)

const normalizedRotate = computed(() => {
  const r = ((Math.round(Number(rotate.value) || 0) % 360) + 360) % 360
  return r
})

/**
 * 归一化：把面板状态压成"要写进 box.tf 的对象"。
 * - 角度保留 1 位小数（用户拍板），并归一到 0~360
 * - 全默认（0°/无镜像/100%）→ 返回 null → box 里不留 tf 字段（保持数据干净，老文章对比一致）
 */
function normTf(src) {
  if (!src) return null
  const deg = Math.round((Number(src.rotate) || 0) * 10) / 10
  const r = ((deg % 360) + 360) % 360
  const fx = !!src.flipX
  const fy = !!src.flipY
  let op = Number(src.opacity)
  if (Number.isNaN(op)) op = 1
  op = Math.round(Math.min(1, Math.max(0, op)) * 100) / 100
  // 整体缩放（拖手柄写进来的 box.tf.scale）：面板不改它，但要**原样保留**，
  // 否则调一下角度就把缩放抹了。缺省/≈1 视作没有。
  const sc = src.scale || {}
  const nx = Number(sc.x); const ny = Number(sc.y)
  const hasScale = (Number.isFinite(nx) && Math.abs(nx - 1) > 1e-6) || (Number.isFinite(ny) && Math.abs(ny - 1) > 1e-6)
  if (r === 0 && !fx && !fy && op === 1 && !hasScale) return null
  // 字段顺序固定，保证 JSON.stringify 判等可靠
  const out = { rotate: r, flipX: fx, flipY: fy, opacity: op }
  if (hasScale) out.scale = { x: Math.round((Number.isFinite(nx) ? nx : 1) * 1000) / 1000, y: Math.round((Number.isFinite(ny) ? ny : 1) * 1000) / 1000 }
  // 第 46 批：首次旋转时自动冻结的宽高原值，角度归零时据此精确撤销（不能拍脑袋清 w/h，
  // 那会连用户后来手填的尺寸一起抹掉）。旧文档没有这个字段 → 完全向后兼容。
  if (src && src.frozenSize && typeof src.frozenSize === 'object') out.frozenSize = src.frozenSize
  return out
}

function loadFromStore() {
  const b = store.getActiveSectionBox ? store.getActiveSectionBox() : null
  const t = (b && b.tf) || {}
  rotate.value = Number(t.rotate) || 0
  flipX.value = !!t.flipX
  flipY.value = !!t.flipY
  opacityPct.value = t.opacity == null ? 100 : Math.round(Number(t.opacity) * 100)
  // 布局模式 + 自由参数（第 21 批）
  mode.value = normBoxMode(b)
  const f = (b && b.free) || {}
  freeX.value = Number(f.x) || 0
  freeY.value = Number(f.y) || 0
  freeW.value = f.w == null ? null : Number(f.w)
  freeH.value = f.h == null ? null : Number(f.h)
  freeZ.value = f.z == null ? 1 : Number(f.z)
}

/* ── 自由定位（第 21 批）──────────────────────────────────────── */

/** 面板值 → 要写进 box.free 的规范对象（字段顺序固定，判等可靠） */
function normFreeVals() {
  const n = (v) => { const x = Number(v); return Number.isFinite(x) ? Math.round(x) : null }
  return {
    x: n(freeX.value) ?? 0,
    y: n(freeY.value) ?? 0,
    w: n(freeW.value),
    h: n(freeH.value),
    z: n(freeZ.value) ?? 1,
  }
}
function sameFree(a, b) {
  if (!a || !b) return !a && !b
  return a.x === b.x && a.y === b.y && a.w === b.w && a.h === b.h && a.z === b.z
}

/**
 * 切"自由"时的初始坐标：用**中心法**从当前 DOM 反推。
 * origin:center 下旋转/镜像不改变中心 → AABB 中心 - 容器原点 - 半宽高，
 * 对旋转过的积木也精确（直接拿 rect.left 会在 45° 时偏一个鼓出量）。
 * 容器 = 顶层白板 div / 嵌套父 section（都由渲染链保证 position:relative）。
 */
function initFreeFromDom() {
  const zero = { x: 0, y: 0, w: null, h: null, z: 1 }
  const el = store.activeSectionDom
  if (!el || !document.body.contains(el)) return zero
  const w = Math.round(el.offsetWidth || 0)
  const h = Math.round(el.offsetHeight || 0)
  const parent = freeContainingBlock(el)
  if (!parent) return { ...zero, w, h }
  const r = el.getBoundingClientRect()
  const pr = parent.getBoundingClientRect()
  const ox = pr.left + (parent.clientLeft || 0)   // 容纳块 = 父级 padding box（border 内缘）
  const oy = pr.top + (parent.clientTop || 0)
  return {
    x: Math.round(r.left + r.width / 2 - ox - w / 2),
    y: Math.round(r.top + r.height / 2 - oy - h / 2),
    w, h,
    z: 1,
  }
}

/** 自由积木的定位父级：嵌套 = 父 section（跨过 .sg-view 包装层）；顶层 = 上溯到第一个定位祖先（白板） */
function freeContainingBlock(el) {
  let p = el && el.parentElement
  if (!p) return null
  if (p.classList && p.classList.contains('sg-view')) p = p.parentElement
  if (p && p.tagName === 'SECTION') return p
  while (p) {
    try { if (getComputedStyle(p).position !== 'static') return p } catch {}
    p = p.parentElement
  }
  return null
}

function setMode(m) {
  if (!hasSelection.value) return
  // ⚠️ 判重要用**文档里的真实模式**，不能用面板缓存 mode（第 44 批实测）：
  // 撤销一步之后 path/pos 没变、boxRevision 又没通知 → 面板可能停在旧值，
  // 这时点「流式」会被 `m === mode.value` 直接吞掉（用户看到的：点了没反应）。
  const live = normBoxMode(store.getActiveSectionBox ? store.getActiveSectionBox() : null)
  if (m === live) { mode.value = live; return }
  const key = 'mode:' + (store.activeSectionPath && store.activeSectionPath.length
    ? store.activeSectionPath.join('.') : String(store.activeSectionPos))
  if (m === 'free') {
    const f = initFreeFromDom()
    store.setActiveSectionBox({ mode: 'free', free: f }, { coalesceKey: key })
    mode.value = 'free'
    freeX.value = f.x; freeY.value = f.y
    freeW.value = f.w; freeH.value = f.h; freeZ.value = f.z
  } else if (m === 'offset') {
    store.setActiveSectionBox({ mode: 'offset', free: null }, { coalesceKey: key })
    mode.value = 'offset'
  } else {
    // 回流式：mode/free 一起清掉（applyBoxAtPath 删 null 键）→ 老数据形态
    store.setActiveSectionBox({ mode: null, free: null }, { coalesceKey: key })
    mode.value = 'flow'
  }
}

let freeTimer = null
function commitFree(immediate = false) {
  clearTimeout(freeTimer)
  const run = () => {
    if (!hasSelection.value || mode.value !== 'free') return
    const next = normFreeVals()
    const cur = store.getActiveSectionBox ? store.getActiveSectionBox() : null
    // 判等：一次没变就别写（白压撤销快照 + 误标积木操作，见 pitfalls 36）
    if (sameFree(next, cur && cur.free)) return
    const key = 'free:' + (store.activeSectionPath && store.activeSectionPath.length
      ? store.activeSectionPath.join('.') : String(store.activeSectionPos))
    store.setActiveSectionBox({ free: next }, { coalesceKey: key })
  }
  if (immediate) run()
  else freeTimer = setTimeout(run, 250)
}

let timer = null
function commit(immediate = false) {
  clearTimeout(timer)
  const run = () => {
    if (!hasSelection.value) return
    const cur = store.getActiveSectionBox ? store.getActiveSectionBox() : null
    const curTf = normTf(cur && cur.tf)
    const next = normTf({
      rotate: rotate.value,
      flipX: flipX.value,
      flipY: flipY.value,
      opacity: opacityPct.value / 100,
      // 拖手柄写进来的缩放在 box.tf.scale —— 面板改角度时原样带回去，别抹掉
      scale: cur && cur.tf ? cur.tf.scale : null,
      // 冻结标记也要跨角度改动保留（45°→90° 时不能丢），否则归零时无从撤销
      frozenSize: cur && cur.tf ? cur.tf.frozenSize : null,
    })
    // 判等：一次没变就别写（否则白压撤销快照 + 把最近操作误标成"积木操作"，
    // 导致接下来的打字 Ctrl+Z 撤不掉 —— 第 7 批踩过，见 pitfalls 36）
    if (JSON.stringify(next) === JSON.stringify(curTf)) return
    const p = store.activeSectionPath
    const key = 'tf:' + (p && p.length ? p.join('.') : String(store.activeSectionPos))
    const patch = { tf: next }
    // 问题 F「两栏图随改宽滑动」：嵌套**叶块**第一次被旋转时，把自身宽高冻结成当前实测值。
    // 否则它的箱体会随父容器（flex 列/行）重排 → 绕中心旋转 → 内容视觉位置漂移（实测 5~9px）。
    // 只冻叶块（有子积木的容器不冻，否则两栏布局被冻死）；只冻"从无转有"那一次。
    const nested = !!(p && p.length >= 2)
    const data = store.getActiveSectionData ? store.getActiveSectionData() : null
    const leaf = !(data && Array.isArray(data.children) && data.children.length)
    const wasRot = !!(cur && cur.tf && Number(cur.tf.rotate))
    const nowRot = !!(next && Number(next.rotate))
    const el = store.activeSectionDom
    const frozenBefore = (cur && cur.tf && cur.tf.frozenSize && typeof cur.tf.frozenSize === 'object')
      ? cur.tf.frozenSize : null
    if (nested && leaf && !wasRot && nowRot && el && el.offsetWidth) {
      const cb = cur || {}
      const frozen = {}
      if (cb.w == null) {
        const v = Math.round(el.offsetWidth)
        patch.w = v
        frozen.w = v
      }
      const media = !!(el.querySelector && el.querySelector('img,svg,video,canvas'))
      if (media && cb.h == null && el.offsetHeight) {
        const v = Math.round(el.offsetHeight)
        patch.h = v
        frozen.h = v
      }
      // 记下"这块是我们冻的、原值多少"，归零时只撤这些
      if (Object.keys(frozen).length && patch.tf) patch.tf = { ...patch.tf, frozenSize: frozen }
    }
    // 角度归零：把当初自动冻结的宽高撤掉 → 外壳重新自适应、位置不再被钉死。
    // 只撤"值仍等于冻结原值"的键，用户后来手填过的尺寸不动。
    // 用户 2026-11-07 复报：「调回去没有办法自适应，然后位置有所偏移」根因就在这里 ——
    // 旧实现只写 {tf:null}，被 mergeBoxStyle 抑制的 box.h 立刻变成生效的固定高，
    // 把外壳撑高并把下面内容推下去。
    if (next === null && frozenBefore) {
      for (const k of ['w', 'h']) {
        if (frozenBefore[k] != null && cur && cur[k] === frozenBefore[k]) patch[k] = null
      }
    }
    store.setActiveSectionBox(patch, { coalesceKey: key })
  }
  if (immediate) run()
  else timer = setTimeout(run, 250)
}

function onRotateInput() { commit() }
function onOpacity() { commit() }

function setRotate(deg) {
  rotate.value = deg
  commit(true)
}

function toggleFlip(axis) {
  if (axis === 'x') flipX.value = !flipX.value
  else flipY.value = !flipY.value
  commit(true)
}

// 切换选中 / 文档被别的途径改了 → 重新读（和 SizePanel 同一套）
watch(hasSelection, (v) => { if (v) loadFromStore() })
// 选中键 = 嵌套路径 + 顶层 pos（顶层积木 activeSectionPath 为 null，仅靠 activeSectionPos 区分，
// 不把它并进 key 会在两个顶层积木间切换时读不到新值 —— 修了 container 旋转后顶层也会进面板）
watch(() => `${store.activeSectionPath ? store.activeSectionPath.join('.') : ''}#${store.activeSectionPos}`, () => loadFromStore())
watch(() => store.boxRevision, () => {
  // 自己刚写完也会触发；只在值确实不同时才覆盖面板，避免打断正在输入的数字
  const b = store.getActiveSectionBox ? store.getActiveSectionBox() : null
  const next = normTf((b && b.tf) || {})
  // 面板自己不存缩放：拿文档里当前的 scale 参与判等，避免"一拖手柄就误判成面板值变了 → 重读打断"
  const cur = normTf({ rotate: rotate.value, flipX: flipX.value, flipY: flipY.value, opacity: opacityPct.value / 100, scale: b && b.tf ? b.tf.scale : null })
  // 第 21 批：模式/自由参数也要跟着文档走（拖拽改的是 box.free，面板得跟上）
  const modeChanged = normBoxMode(b) !== mode.value
  const freeChanged = !sameFree(normFreeVals(), b && b.free)
  if (JSON.stringify(next) !== JSON.stringify(cur) || modeChanged || freeChanged) loadFromStore()
})

onBeforeUnmount(() => { clearTimeout(timer); clearTimeout(freeTimer) })
</script>

<style scoped>
.tf-panel {
  padding: 10px 12px;
  border-top: 1px solid #f0f0f0;
}
.tf-modes {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 4px;
  margin-bottom: 10px;
}
.tf-mbtn {
  height: 26px;
  font-size: 12px;
  font-family: inherit;
  color: #666;
  background: #fff;
  border: 1px solid #dcdcdc;
  border-radius: 4px;
  cursor: pointer;
  padding: 0;
  transition: border-color .12s, color .12s, background .12s;
}
.tf-mbtn:hover {
  border-color: #1a73e8;
  color: #1a73e8;
}
.tf-mbtn.on {
  background: #1a73e8;
  border-color: #1a73e8;
  color: #fff;
}
.tf-free {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
  margin-bottom: 8px;
}
.tf-fcell {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
}
.tf-fcell:last-child:nth-child(odd) {
  grid-column: span 2;
}
.tf-flabel {
  font-size: 12px;
  color: #888;
  width: 28px;
  flex-shrink: 0;
}
.tf-head {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  font-weight: 600;
  color: #444;
  margin-bottom: 10px;
}
.tf-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
}
.tf-row-gap {
  gap: 8px;
}
.tf-label {
  font-size: 12px;
  color: #888;
  width: 56px;
  flex-shrink: 0;
}
.tf-num {
  width: 92px;
}
.tf-unit {
  font-size: 12px;
  color: #aaa;
  margin-left: -2px;
}
.tf-quick {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 4px;
  margin: 0 0 10px 62px;
}
.tf-qbtn {
  height: 24px;
  font-size: 11px;
  font-family: inherit;
  color: #666;
  background: #fff;
  border: 1px solid #dcdcdc;
  border-radius: 4px;
  cursor: pointer;
  padding: 0;
  transition: border-color .12s, color .12s, background .12s;
}
.tf-qbtn:hover {
  border-color: #1a73e8;
  color: #1a73e8;
}
.tf-qbtn.on {
  background: #1a73e8;
  border-color: #1a73e8;
  color: #fff;
}
.tf-flip {
  flex: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  height: 28px;
  font-size: 12px;
  font-family: inherit;
  color: #555;
  background: #fff;
  border: 1px solid #dcdcdc;
  border-radius: 4px;
  cursor: pointer;
  transition: border-color .12s, color .12s, background .12s;
}
.tf-flip:hover {
  border-color: #1a73e8;
  color: #1a73e8;
}
.tf-flip.on {
  background: #1a73e8;
  border-color: #1a73e8;
  color: #fff;
}
.tf-slider {
  flex: 1;
  min-width: 0;
}
.tf-val {
  font-size: 11px;
  color: #999;
  width: 34px;
  text-align: right;
  flex-shrink: 0;
}
.tf-tip {
  font-size: 11px;
  color: #b8b8b8;
  line-height: 1.5;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed #f0f0f0;
}
.tf-empty {
  padding: 14px 12px;
  font-size: 11px;
  color: #bbb;
  text-align: center;
}
</style>
