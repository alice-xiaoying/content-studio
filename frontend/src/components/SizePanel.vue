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
        <input v-if="mode.w === 'custom'" type="number" min="0" class="sp-input" v-model.number="box.w" placeholder="px" @change="commit({ final: true })" title="固定宽度（px）；flex 子项自动写 flex:0 0" />
      </div>
      <div class="sp-field">
        <span>高度</span>
        <select class="sp-select" v-model="mode.h" @change="onModeChange('h')">
          <option value="auto">自动</option>
          <option value="custom">自定义</option>
        </select>
        <input v-if="mode.h === 'custom'" type="number" min="0" class="sp-input" v-model.number="box.h" placeholder="px" @change="commit({ final: true })" title="固定高度（px）：内容超出自动隐藏（PS 式）；高度 0 = 全部隐藏" />
      </div>
      <div class="sp-field">
        <span>最小高</span>
        <select class="sp-select" v-model="mode.minH" @change="onModeChange('minH')">
          <option value="auto">自动</option>
          <option value="custom">自定义</option>
        </select>
        <input v-if="mode.minH === 'custom'" type="number" min="0" class="sp-input" v-model.number="box.minH" placeholder="px" @change="commit({ final: true })" title="最小高度（px）：保底下限，框不会塌；内容超出时长高，不裁剪" />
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
          <input type="number" class="sp-input" v-model.number="box.pt" placeholder="0" @change="commit({ final: true })" />
        </label>
        <label class="sp-field">
          <span>下内边距</span>
          <input type="number" class="sp-input" v-model.number="box.pb" placeholder="0" @change="commit({ final: true })" />
        </label>
        <label class="sp-field">
          <span>左内边距</span>
          <input type="number" class="sp-input" v-model.number="box.pl" placeholder="0" @change="commit({ final: true })" />
        </label>
        <label class="sp-field">
          <span>右内边距</span>
          <input type="number" class="sp-input" v-model.number="box.pr" placeholder="0" @change="commit({ final: true })" />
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
          <input type="number" class="sp-input" v-model.number="box.mt" placeholder="0" @change="commit({ final: true })" />
        </label>
        <label class="sp-field">
          <span>下边距</span>
          <input type="number" class="sp-input" v-model.number="box.mb" placeholder="0" @change="commit({ final: true })" />
        </label>
        <label class="sp-field">
          <span>左边距</span>
          <input type="number" class="sp-input" v-model.number="box.ml" placeholder="0" @change="commit({ final: true })" />
        </label>
        <label class="sp-field">
          <span>右边距</span>
          <input type="number" class="sp-input" v-model.number="box.mr" placeholder="0" @change="commit({ final: true })" />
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
import { clampNested } from '../utils/nestedFit.js'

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

// 换积木才作废合并键（否则"改 A 宽度"和"改 B 宽度"会被并成一步撤销）。
// ⚠️ 但**不能每次 loadBox 都作废**：写 box 会 ++boxRevision → 触发本函数的 reload →
// 若这里无条件 reset，自己刚设的合并键立刻被清掉 → 连续输入的快照合并完全失效（第 6 批实测踩到）。
let lastLoadedKey = null
function loadBox() {
  loadingBox = true
  const ap = store.activeSectionPath
  const key = ap && ap.length ? ap.join('.') : String(store.activeSectionPos)
  if (key !== lastLoadedKey) {
    lastLoadedKey = key
    if (store.resetCoalesce) store.resetCoalesce()
  }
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
// 画布上直接拖拽缩放（8 向手柄）会改 box → 面板跟着刷新成“自定义 + 当前尺寸”
watch(() => store.boxRevision, () => { if (store.boxRevision) reload() })

function onFitChange() {
  box.fit = mode.fit === 'contain' ? 'contain' : null
  commit({ final: true })
}

function onModeChange(key) {
  if (mode[key] === 'auto') box[key] = null
  commit({ final: true })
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
  const p = store.activeSectionPath
  const key = 'box:' + (p && p.length ? p.join('.') : String(store.activeSectionPos))
  store.setActiveSectionCorner(box.br, [...box.corners], { coalesceKey: key })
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

// 面板是「读取当前积木 box → 用户改数值 → 250ms 防抖后提交」的回路。
// ⚠️ 坑（2026-10-21 实测）：外部原因（切选中 / 文档变更 / 编辑态打字改了高度）触发 loadBox 时，
// 深监听照样会在 250ms 后把「刚读进来、一模一样的值」再提交一次 →
// ① 白白 pushUndo 一次（撤销栈里多一帧"看起来没变化"的快照，Ctrl+Z 像没反应）；
// ② pushUndo 把最近操作标成"积木操作" → Ctrl+Z 被路由到自定义快照栈，
//    而不是该走的 Tiptap 文字撤销（混合序列里打字撤不掉）。
// 所以：值跟积木上现存的 box 一致 → 什么都不做。
const BOX_KEYS = ['w', 'h', 'minH', 'mt', 'mr', 'mb', 'ml', 'pt', 'pr', 'pb', 'pl', 'fit', 'br', 'corners', 'shadow', 'overflow']
/**
 * 四角归零 = 方角 = 「没设圆角」，跟积木上"根本没有 corners 字段"是同一个意思。
 * ⚠️ 坑（2026-10-22 第 7 批实测）：原来只在**两边都缺失**时才算相等，
 * 于是「积木上有 w 但没 corners」+「面板状态 corners=[0,0,0,0]」被判成"值变了"
 * → 画布上拖完手柄（或手填宽度）后面板 reload 会再提交一次 → 白白多压一帧快照，
 * 且这一帧跟当前文档几乎一样 → Ctrl+Z 按下去"毫无变化"（嵌套拖拽实测撤不掉）。
 */
function normCorners(v) {
  if (!Array.isArray(v) || v.length !== 4) return null
  return v.every(c => !c) ? null : v
}
function sameBox(a, b) {
  return BOX_KEYS.every(k => {
    // corners：缺失 / 全 0 都算"没设圆角"，两边归一化后再比
    if (k === 'corners') return JSON.stringify(normCorners(a.corners)) === JSON.stringify(normCorners(b.corners))
    const va = a[k] === undefined ? null : a[k]
    const vb = b[k] === undefined ? null : b[k]
    if (Array.isArray(va) || Array.isArray(vb)) return JSON.stringify(va || null) === JSON.stringify(vb || null)
    if (va && typeof va === 'object' || vb && typeof vb === 'object') {
      return JSON.stringify(va || null) === JSON.stringify(vb || null)
    }
    return va === vb
  })
}
/**
 * 嵌套自适应传导（nestedFit 规则 1/3/10）：内层超界 → 外层长大 / 外层变小 → 内层缩小 / 多栏等比。
 * ⚠️ 只在**输入结束**（Enter / 失焦的 change）时跑，不在打字途中跑：
 * 面板是 250ms 防抖提交，逐字符传导会让外层尺寸来回抖，也容易跟规则 12 的收敛判定打架。
 * 传导内部一律 `setBoxByPath(..., { noUndo: true })` → 整次操作仍算**一步撤销**。
 *
 * ⚠️⚠️ 测量必须等 DOM 重渲染完（第 7 批实测）：
 * 面板提交是「嵌套 → rebuildSections → NodeView 重渲染」，重渲染是异步的（微任务/下一帧）。
 * 提交完立刻 getBoundingClientRect，量到的还是**改之前**的旧矩形
 * → 溢出量恒等于 0 → 传导永远不触发（外层不长大、内层不缩小，看起来像功能没做）。
 * 所以要放到 requestAnimationFrame 里，等这一轮渲染落地再量。
 */
let fitPending = false
function runNestedFit(ctx) {
  const p = store.activeSectionPath
  if (!p || !p.length) return
  const key = (ctx && ctx.coalesceKey) || null
  if (fitPending) return
  fitPending = true
  requestAnimationFrame(() => {
    fitPending = false
    const el = store.resolveSectionDomByPath ? store.resolveSectionDomByPath(p) : null
    if (!el || !document.body.contains(el)) return
    // 快照垫底：这次没真写 box（值已被 250ms 防抖提前写进去 / 用户只是按了个 Enter）
    // → 但传导若真改了外层，也得有帧垫底，否则这一步 Ctrl+Z 撤不回来
    if (ctx && ctx.noWrite && store.pushUndo) store.pushUndo({ coalesceKey: key })
    const n = clampNested(store, null, { path: p, el })
    if (n > 0 && store.reanchorSelection) store.reanchorSelection()
  })
}

function commit(opts = {}) {
  const patch = { ...box }
  Object.keys(patch).forEach(k => {
    if (patch[k] === '' || patch[k] === undefined) patch[k] = null
  })
  // 积木上根本没有 box，而这份补丁也是"全空"的（面板初始的 corners 被深监听当成改动）
  // → 什么都别写，也别压撤销快照
  const hasValue = BOX_KEYS.some(k => k !== 'corners' && patch[k] !== null && patch[k] !== undefined && patch[k] !== '')
  if (!hasValue) return
  const cur = store.getActiveSectionBox()
  // 连续输入（手填数值逐字符提交 / 连点圆角）算**一步撤销**：同一积木 1s 内的写入合并成同一帧
  const p = store.activeSectionPath
  const key = 'box:' + (p && p.length ? p.join('.') : String(store.activeSectionPos))
  // ⚠️ 不能再靠「值变了才写」把传导一起挡掉（第 7 批实测）：
  // 慢慢打字时 250ms 防抖早就把最终值写进文档了 → Enter 时 cur === patch → 直接 return
  // → 传导永远不跑。所以这里只挡"写"，不挡传导。
  const changed = !(cur && sameBox(cur, patch))
  if (changed) store.setActiveSectionBox(patch, { coalesceKey: key })
  // 输入结束（Enter / 失焦）才跑嵌套传导；打字途中只做实时预览
  if (opts && opts.final) runNestedFit({ noWrite: !changed, coalesceKey: key })
}

function toggleOverflow(on) {
  box.overflow = on ? 'hidden' : null
  commit()
}

function reset() {
  // ⚠️ 一次「恢复自适应」连着调了 clearActiveSectionBox + setActiveSectionCorner 两个写接口
  // → 会压 2～3 帧快照，且最后一帧就是"清空后的当前态" → Ctrl+Z 第一次按下毫无变化。
  // 这里改成：手动压 1 帧，后续两个子调用传 noUndo（沿用拖拽缩放那套"调用方先 pushUndo"的约定）。
  store.pushUndo()
  store.clearActiveSectionBox({ noUndo: true })
  store.setActiveSectionCorner(null, null, { noUndo: true })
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
/* ⚠️ 坑（2026-10-21 第 5 批实测）：`1fr` 的最小尺寸是 auto（= min-content），
   两列各 ~185px → 内容 390px 塞进 253px 的面板 → 横向溢出 137px，
   右列输入框被裁掉一大半（探针点不到「高度」输入框、真机上也只能横向滚着找）。
   改成 minmax(0, 1fr) → 轨道最小为 0，两列会乖乖收缩到面板宽度内。 */
.sp-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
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
