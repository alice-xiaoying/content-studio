<template>
  <!--
    上下文工具条（v3.0 / Q6）：编辑区顶部那排里的六个动作 + 「📐 尺寸」工具。
    尺寸工具的浮动面板 —— 用户 2026-09-13 定：
      · 用“原来那套” = 直接设 box 的 w/h/mt/mb/ml/mr（和右侧尺寸面板同一套数据）
      · 每个值都给一个**拖动小手柄**，按住左右拖就能连续调、实时看效果，不用一个个点
      · 面板可拖动摆位；手柄只改数值，不改结构
  -->
  <!--
    始终渲染、未选中时用 visibility 隐藏（原来是 v-if）：一选中就整条冒出来会把顶部工具栏
    从 1 行撑成 2 行 → 画布整体下移 32px → 首次点击时内容在指针底下移位，mouseup 落到相邻
    积木上（选中/蓝框/快捷键全错位，2026-10-21 诊断 D6/D8/D9/D11）。占位不参与点击即可。
  -->
  <div class="ctx-bar" :class="{ 'ctx-off': !selected }" :style="selected ? null : { visibility: 'hidden' }">
    <span class="scope" :title="scopeTitle">作用于：{{ scopeText }}</span>
    <button v-if="hasParent" class="so" @click.stop="selectOuter" title="选中当前积木所在的容器（外层）">选中外层</button>
    <button v-if="isContainer" class="enter" @click.stop="enterDrill" title="进入这个容器，只看这一层（面包屑可返回）">进入</button>
    <button @click.stop="act('copy')" title="复制这个积木到剪贴板（Ctrl+V 粘在光标处）">复制</button>
    <button @click.stop="act('up')" title="上移一位（同级）">↑</button>
    <button @click.stop="act('down')" title="下移一位（同级）">↓</button>
    <button @click.stop="act('before')" title="在上方插入空行（可连续插）">＋上</button>
    <button @click.stop="act('after')" title="在下方插入空行（可连续插）">＋下</button>
    <!-- P3-3（2026-11-02）：尺寸与「更多」合并成**一个入口、一块面板** ——
         以前是「📐 尺寸」+「更多」两个按钮，前者弹浮动面板、后者跳右侧属性面板；
         现在一个按钮打开同一块面板，面板底部再给「打开属性面板 ↗」。
         ⚠️ 面板仍然**可拖动摆位**（2026-09-13 拍板），只是入口和"更多"合并了。 -->
    <button :class="{ on: sizeOpen }" @click.stop="toggleSize" title="尺寸 / 边距 / 更多（面板可拖动摆位；每个值都能左右拖）">📐 尺寸 / 更多</button>
    <button class="danger" @click.stop="act('del')" title="删除这个积木（可 Ctrl+Z 撤销）">删除</button>
  </div>

  <Teleport to="body">
    <div v-if="sizeOpen" ref="panelEl" class="size-float" :style="panelStyle">
      <div class="sz-head" @mousedown.stop.prevent="startPanelDrag">
        <span>📐 尺寸 / 边距</span>
        <span class="sz-x" @click.stop="toggleSize" title="关闭">✕</span>
      </div>
      <div class="sz-body">
        <div class="sz-hint">按住右边小方块左右拖 = 连续调，实时生效；也能直接填数字。Shift 拖 = 10 倍步长。</div>
        <div v-for="row in rows" :key="row.key" class="sz-row">
          <span class="sz-k">{{ row.label }}</span>
          <n-input-number
            v-model:value="vals[row.key]"
            size="small"
            :min="row.min"
            :max="row.max"
            :placeholder="row.ph || '自适应'"
            style="flex:1;"
            @update:value="commit(row.key)"
          />
          <em>px</em>
          <span
            class="sz-grip"
            :title="`按住左右拖动调「${row.label}」`"
            @mousedown.stop.prevent="startValueDrag($event, row.key)"
          >⇔</span>
        </div>
        <div class="sz-btns">
          <n-button size="tiny" @click="loadCurrent">读当前</n-button>
          <n-button size="tiny" quaternary @click="resetAll">恢复自适应</n-button>
          <n-button size="tiny" quaternary @click="openPropsFromPanel" title="跳到右侧「属性」面板（尺寸之外的外观/变换/动画都在那）">属性面板 ↗</n-button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useMessage } from 'naive-ui'
import { frameSize, isBareContent, tfOf } from '../../utils/overlayPlace.js'
import { useEditorStore } from '../../stores/editor'
import { collectSectionTree, getByPath } from './sectionTree.js'
import { startDrag } from '../../utils/dragEngine.js'
import { clampNested } from '../../utils/nestedFit.js'
import { log } from '../../utils/opLog.js'

const store = useEditorStore()
const message = useMessage()

const selected = computed(() => {
  if (store.activeSectionPos !== null && store.activeSectionPos !== undefined) return true
  if (store.activeSectionPath && store.activeSectionPath.length) return true
  return !!store.activeSectionDom
})
const scopeText = computed(() => (store.activeSectionPath && store.activeSectionPath.length ? '框（嵌套积木）' : '框'))
const scopeTitle = '工具条里的动作作用在“框”（选中的这块积木）本身；框里内容的字体/间距请在右侧「间距」面板调'

// 选中外层：当前选中的是嵌套积木（path 长度≥2）才有父容器可升
const hasParent = computed(() => !!(store.activeSectionPath && store.activeSectionPath.length >= 2))

// 进入容器（P2-3b drill-in）：选中的是"有子积木的容器"才出现
const isContainer = computed(() => {
  const d = store.getActiveSectionData ? store.getActiveSectionData() : null
  return !!(d && Array.isArray(d.children) && d.children.length)
})

// ===== 浮动尺寸/边距面板 =====
const sizeOpen = ref(false)
const panelEl = ref(null)                                  // .size-float 本体（量真实高度用）
const panelPos = ref({ x: 60, y: 120 })
const vals = ref({ w: null, h: null, mt: null, mb: null, ml: null, mr: null })

// 面板尺寸：宽与 CSS .size-float 的 width 对齐；高按内容定 → 现量，量不到用兜底值
const PANEL_W = 300
const PANEL_H_FALLBACK = 300
const PANEL_MARGIN = 8          // 离视口边缘的最小留白
const PANEL_TOP_MIN = 64        // 不停进顶栏（56px 顶栏 + 8px），与浮球 FAB_TOP_MIN 同一约定

function panelHeight() {
  const el = panelEl.value
  return el && el.offsetHeight ? el.offsetHeight : PANEL_H_FALLBACK
}

/**
 * 边界钳制：把面板左上角坐标夹进视口，保证**整个面板**都看得见。
 * ⚠️ 旧代码写死 innerWidth-120 / innerHeight-40：面板 300 宽却能探出右界 180px、
 *    探出下界 260px；初始定位 r.top-210 也不看面板高度 → pitfalls #67。
 */
function clampPanelPos(x, y) {
  const h = panelHeight()
  const maxX = Math.max(PANEL_MARGIN, window.innerWidth - PANEL_W - PANEL_MARGIN)
  const maxY = Math.max(PANEL_TOP_MIN, window.innerHeight - h - PANEL_MARGIN)
  return {
    x: Math.min(Math.max(PANEL_MARGIN, Math.round(x)), maxX),
    y: Math.min(Math.max(PANEL_TOP_MIN, Math.round(y)), maxY),
  }
}

const panelStyle = computed(() => ({ left: panelPos.value.x + 'px', top: panelPos.value.y + 'px' }))

/** 开面板时摆在积木右上角外侧（面板右边贴积木右边 +20、面板底贴积木顶 -10）；
 *  顶部被钳住且积木下方放得下 → 翻到积木下面，不挡着要调的那个积木 */
function placePanelNearBlock(r) {
  const h = panelHeight()
  const wantX = Math.round(r.right + 20 - PANEL_W)
  const wantY = Math.round(r.top - 10 - h)
  const c = clampPanelPos(wantX, wantY)
  if (wantY < PANEL_TOP_MIN && r.bottom + 10 + h <= window.innerHeight - PANEL_MARGIN) {
    c.y = Math.round(r.bottom + 10)
  }
  return c
}

const rows = [
  { key: 'w', label: '宽', min: 20, max: 2000, ph: '自适应' },
  { key: 'h', label: '高', min: 20, max: 3000, ph: '自适应' },
  { key: 'mt', label: '上边距', min: -400, max: 2000, ph: '0' },
  { key: 'mb', label: '下边距', min: -400, max: 2000, ph: '0' },
  { key: 'ml', label: '左边距', min: -400, max: 2000, ph: '0' },
  { key: 'mr', label: '右边距', min: -400, max: 2000, ph: '0' },
]

function rectOfBlock() {
  // 三级兵底：activeSectionDom → 蓝框 → 按 data-sg-path / pos 反查
  // （没这个兵底时面板会预填 0 → 拖手柄就从 0 开始算 → “数值全乱套”）
  const dom = store.activeSectionDom
  if (dom && document.body.contains(dom)) return dom.getBoundingClientRect()
  const ed = store.editor
  if (ed && !ed.isDestroyed) {
    const p = store.activeSectionPath
    if (p && p.length) {
      const d = document.querySelector('.ProseMirror [data-sg-path="' + p.join('.') + '"]')
      if (d) { const s = d.closest('section') || d; return s.getBoundingClientRect() }
    }
    const pos = store.activeSectionPos
    if (pos !== null && pos !== undefined) {
      try {
        const d = ed.view.nodeDOM(pos)
        if (d) {
          const s = d.tagName === 'SECTION' ? d : (d.closest && d.closest('section'))
          if (s) return s.getBoundingClientRect()
        }
      } catch {}
    }
  }
  const ov = document.querySelector('#section-overlay')
  if (ov) {
    const r = ov.getBoundingClientRect()
    if (r.width > 0) return r
  }
  // 实在拿不到 → 在当前整篇正文里找第一个积木（至少不是 0）
  const any = document.querySelector('.ProseMirror section')
  return any ? any.getBoundingClientRect() : null
}

/** 读当前值（“原来那套”：w/h 为空时按实际渲染尺寸显示） */
function loadCurrent() {
  const box = (store.getActiveSectionBox && store.getActiveSectionBox()) || {}
  const r = rectOfBlock()
  // ⚠️ 宽高必须用 offsetWidth/Height（= 变换**前**的布局盒）。
  // rect 在积木被旋转/镜像后是**外接矩形**：转 30° 时 604×27 会读成 537×325，
  // 一下就把"宽"写成 537 —— 用户点个「读当前」就把尺寸改坏了（pitfall 56 同一类）。
  const dom = store.activeSectionDom
  const live = dom && document.body.contains(dom) ? dom : null
  // 「读当前」要读**你在画布上看到的那个框**：贴墨迹的块读出来是墨迹尺寸，
  // 不是撑满容器的 604 —— 否则用户看到 72 宽的框，点「读当前」却填进 604（第 20 批）。
  const tight = !!live && box.w == null && isBareContent(live)
  // ⚠️ 变换块必须读**布局尺寸**，不能读 frameSize 的视觉尺寸（=布局×|scale|）：
  // 这个面板写回的是 box.w/box.h（布局单位），拿视觉宽回填 → 再按 scale 放大一次（点一下「读当前」就变胖）。
  //  · 容器：box.w 语义 = 壳宽 → live.offsetWidth（外壳不转，就是壳宽）
  //  · 叶块：box.w 语义 = 内容盒宽 → .sg-view 的 offsetWidth（fit-content/100% 都以它为准）
  let fs = live ? frameSize(live, tight) : null
  if (live && tfOf(live)) {
    const wrap = live.querySelector(':scope > .sg-view')
    const isContainer = !!live.querySelector('section')
    fs = {
      w: isContainer ? live.offsetWidth : (wrap ? wrap.offsetWidth : live.offsetWidth),
      h: wrap ? wrap.offsetHeight : live.offsetHeight,
    }
  }
  const w0 = fs ? Math.round(fs.w) : (r ? Math.round(r.width) : null)
  const h0 = fs ? Math.round(fs.h) : (r ? Math.round(r.height) : null)
  vals.value = {
    w: box.w != null ? Number(box.w) : w0,
    h: box.h != null ? Number(box.h) : h0,
    mt: box.mt != null ? Number(box.mt) : null,
    mb: box.mb != null ? Number(box.mb) : null,
    ml: box.ml != null ? Number(box.ml) : null,
    mr: box.mr != null ? Number(box.mr) : null,
  }
}

/** 提交一个字段（和右侧尺寸面板同一套写法和数据） */
function commit(key) {
  const v = vals.value[key]
  const patch = {}
  patch[key] = (v === null || v === undefined || v === '') ? null : Math.round(Number(v))
  // 与右侧 SizePanel 同一合并键：同一积木 1s 内的连续数值输入合并成一步撤销
  const p = store.activeSectionPath
  const coalesceKey = 'box:' + (p && p.length ? p.join('.') : String(store.activeSectionPos))
  store.setActiveSectionBox(patch, { coalesceKey })
  if (store.reanchorSelection) store.reanchorSelection()
  // ⚠️ 嵌套传导必须等 DOM 重渲染（rebuildSections）落地再量，否则量到改之前的旧矩形
  // → 外层不长大 / 内层不缩小。右侧 SizePanel.runNestedFit / 画布拖拽 onEnd 都走 rAF，这里保持一致
  requestAnimationFrame(() => clampNested(store, log))
}

/** 手柄：按住左右拖 → 连续调这个值（拖动中只改 DOM 预览，松手才写文档：治“卡 + 边框抖”） */
function startValueDrag(e, key) {
  const row = rows.find((r) => r.key === key)
  const startVal = vals.value[key] != null ? Number(vals.value[key]) : 0
  const dom = store.activeSectionDom
  const hasDom = !!(dom && document.body.contains(dom))
  const cssKey = { w: 'width', h: 'height', mt: 'marginTop', mb: 'marginBottom', ml: 'marginLeft', mr: 'marginRight' }[key]
  let last = startVal
  let pushed = false
  // 拖动中直接改 DOM 预览 → 暂停 PM 的 DOM 观察器，否则拖久一点 PM 会把预览改回去
  let observerStopped = false
  const ved = store.editor && store.editor.view
  try { if (ved && ved.domObserver) { ved.domObserver.stop(); observerStopped = true } } catch {}
  startDrag(e, {
    threshold: 0,
    onMove: (pt, meta) => {
      const mult = meta.ev && meta.ev.shiftKey ? 10 : 1
      let v = Math.round(startVal + pt.x * mult)
      v = Math.max(row.min, Math.min(row.max, v))
      if (v === last) return
      last = v
      vals.value[key] = v
      if (!pushed) { store.pushUndo(); pushed = true }
      // 拖动中：只改 DOM 预览（不写文档、不重渲染）+ 蓝框跟随
      if (hasDom && cssKey) {
        try {
          dom.style[cssKey] = v + 'px'
          if (key === 'w') dom.style.flex = '0 0 ' + v + 'px'
        } catch {}
        window.dispatchEvent(new Event('scroll'))
      }
    },
    onEnd: () => {
      if (hasDom) {
        try {
          if (cssKey) dom.style[cssKey] = ''
          if (key === 'w') dom.style.flex = ''
        } catch {}
      }
      try { if (observerStopped && ved && ved.domObserver) ved.domObserver.start() } catch {}
      if (pushed) {
        const patch = {}
        patch[key] = last
        store.setActiveSectionBox(patch, { noUndo: true }) // 松手才写文档（一次）
      }
      if (store.reanchorSelection) store.reanchorSelection()
      // 同 commit()：传导等下一帧 DOM 落地再量（拖拽松手才写文档，重渲染异步）
      requestAnimationFrame(() => clampNested(store, log))
      log('CTX_SIZE_DRAG', { key, value: last })
    },
  })
}

function startPanelDrag(e) {
  const o = { ...panelPos.value }
  startDrag(e, {
    threshold: 0,
    onMove: (pt) => {
      // 钳制必须按面板真实尺寸算（300 宽 × 现量高）：旧代码的 120/40 是拍脑袋数，
      // 往右拖能探出视口 180px、往下拖能探出 260px（pitfalls #67）
      panelPos.value = clampPanelPos(o.x + pt.x, o.y + pt.y)
    },
  })
}

function resetAll() {
  store.setActiveSectionBox({ w: null, h: null, mt: null, mr: null, mb: null, ml: null })
  loadCurrent()
  if (store.reanchorSelection) store.reanchorSelection()
  log('CTX_SIZE_RESET', {})
}

function syncHandles() {
  const ov = document.querySelector('#section-overlay')
  // 手柄恒显示（与 Editor.updateOverlayOnScroll 同口径，见那里的注释）
  if (ov) { ov.classList.add('sg-resize-on'); ov.classList.toggle('sg-size-tool', !!store.resizeMode) }
}

function toggleSize() {
  sizeOpen.value = !sizeOpen.value
  store.resizeMode = sizeOpen.value
  syncHandles()
  if (sizeOpen.value) {
    const r = rectOfBlock()
    loadCurrent()
    if (r) panelPos.value = placePanelNearBlock(r)   // 先用兜底高落位，避免闪在旧位置
    nextTick(() => {                                 // 挂载后量到真实高，再校正一次
      if (!sizeOpen.value) return
      if (r) panelPos.value = placePanelNearBlock(r)
    })
  }
  window.dispatchEvent(new Event('scroll'))
  log('CTX_SIZE_TOOL', { open: sizeOpen.value })
}

/** 面板里的「属性面板 ↗」：打开右侧属性面板并收起这块浮动面板（一个入口两件事，别让两个面板叠着） */
function openPropsFromPanel() {
  try { act('more') } catch {}
  if (sizeOpen.value) toggleSize()
}

// 拖画布手柄改尺寸时 → 面板数值同步
watch(() => store.boxRevision, () => { if (sizeOpen.value) loadCurrent() })

// 窗口缩放 → 面板可能掉出新界；开着就重钳（与浮球 onWindowResize 同一套路）
function onWindowResize() {
  if (!sizeOpen.value) return
  const c = clampPanelPos(panelPos.value.x, panelPos.value.y)
  if (c.x !== panelPos.value.x || c.y !== panelPos.value.y) panelPos.value = c
}
onMounted(() => window.addEventListener('resize', onWindowResize))
onBeforeUnmount(() => {
  window.removeEventListener('resize', onWindowResize)
  store.resizeMode = false
  syncHandles()
})

// ===== 其它动作 =====
function selectOuter() {
  const ok = store.selectParentSection && store.selectParentSection()
  if (!ok) message.warning('已经是顶层，没有外层')
  log('CTX_SELECT_OUTER', { ok })
}

function enterDrill() {
  const p = store.getActivePath ? store.getActivePath() : null
  const d = store.getActiveSectionData ? store.getActiveSectionData() : null
  if (!p || !d || !Array.isArray(d.children) || !d.children.length) { message.warning('这块不是容器，进不去'); return }
  store.drillPath = [...p]
  log('CTX_DRILL_ENTER', { path: p.join('.') })
}

function act(kind) {
  const ed = store.editor
  const path = store.getActivePath ? store.getActivePath() : null
  if (!path || !ed) return
  // ＋上 / ＋下：在锚点前/后插空行（与图层行的 ＋上/＋下 同源，都走 insertBlockByPath）
  if (kind === 'before' || kind === 'after') {
    const before = kind === 'before'
    const ok = store.insertEmptyBlockByPath(path, { before })
    log('CTX_BAR', { act: kind, path: path.join('.'), ok })
    message[ok ? 'success' : 'warning'](ok
      ? (before ? '已在上方插入空行' : '已在下方插入空行')
      : '插入失败')
    return
  }
  if (kind === 'copy') {
    store.copyBlockByPath(path)
    log('CTX_BAR', { act: 'copy', path: path.join('.') })
    return
  }
  if (kind === 'del') {
    const ok = store.deleteBlockByPath(path)
    if (ok) { store.activeSectionPos = null; store.activeSectionPath = null; store.activeSectionDom = null }
    if (sizeOpen.value) toggleSize()
    log('CTX_BAR', { act: 'del', path: path.join('.'), ok })
    return
  }
  if (kind === 'up' || kind === 'down') {
    const parent = path.slice(0, -1)
    const idx = path[path.length - 1]
    const tree = collectSectionTree(ed)
    const node = getByPath(tree, parent)
    const siblings = parent.length ? (node && node.children) : tree
    if (!Array.isArray(siblings)) return
    const target = kind === 'up' ? idx - 1 : idx + 1
    if (target < 0 || target >= siblings.length) return
    const toPath = [...parent, target]
    const ok = store.moveBlockByPath(path, toPath, { asChild: false, before: kind === 'up' })
    log('CTX_BAR', { act: kind, from: path.join('.'), to: toPath.join('.'), ok })
    return
  }
  if (kind === 'more') {
    const t = [...document.querySelectorAll('.rp-vtab, [class*="vtab"]')].find((b) => /属性|尺寸|格式/.test(b.textContent || ''))
    if (t) t.click()
    log('CTX_BAR', { act: 'more', clicked: !!t })
  }
}
</script>

<style scoped>
.ctx-bar {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 6px;
  margin-left: 8px;
  border: 1px solid #dfe4ea;
  background: #f6f8fb;
  border-radius: 8px;
  font-size: 12px;
  white-space: nowrap;
  user-select: none;
}
.ctx-bar .scope { color: #888; margin-right: 4px; }
.ctx-bar button {
  background: #fff; color: #333; border-radius: 5px;
  padding: 2px 7px; font-size: 12px; cursor: pointer; line-height: 18px;
  border: 1px solid #e3e6ea;
}
.ctx-bar button:hover { background: #e8f0fe; color: #1a73e8; border-color: #bcd4fb; }
.ctx-bar button.on { background: #1a73e8; color: #fff; border-color: #1a73e8; }
.ctx-bar button.danger:hover { background: #fdecec; color: #d93025; border-color: #f3c2c2; }
</style>

<style>
/* 未选中时：浮条不占位（仍留在 DOM 里，探针/尺寸面板照常可用）。
   2026-10-31：工具栏改成两行后，这条视觉隐藏的浮条仍会吃掉 414px 宽 → 把「⋯」挤到第二行、
   工具栏在"没选中"时看着像漏了一行。挪出文档流即可：高度仍由 .tf-bar 的 min-height 兜住，
   选中/取消选中都不会改变工具栏高度（这条必须保住，见下面 2026-10-21 D6/D8/D9 的注释）。 */
.ctx-bar.ctx-off {
  position: absolute;
  left: -99999px;
  top: 0;
}
.size-float {
  position: fixed;
  z-index: 9997;
  width: 300px;
  background: #fff;
  border: 1px solid #dfe4ea;
  border-radius: 10px;
  box-shadow: 0 8px 28px rgba(0, 0, 0, .16);
  font-size: 12px;
  color: #333;
}
.size-float .sz-head {
  display: flex; align-items: center; gap: 6px;
  padding: 6px 10px; cursor: move; user-select: none;
  background: #f6f8fb; border-bottom: 1px solid #eef1f5; border-radius: 10px 10px 0 0;
  font-weight: 600;
}
.size-float .sz-head .sz-x { margin-left: auto; cursor: pointer; color: #999; padding: 0 4px; }
.size-float .sz-head .sz-x:hover { color: #d93025; }
.size-float .sz-body { padding: 8px 10px 10px; display: flex; flex-direction: column; gap: 7px; }
.size-float .sz-hint { color: #999; font-size: 11px; line-height: 1.6; }
.size-float .sz-row { display: flex; align-items: center; gap: 6px; }
.size-float .sz-row .sz-k { width: 48px; color: #666; }
.size-float .sz-row em { color: #999; font-style: normal; }
.size-float .sz-grip {
  cursor: ew-resize; user-select: none; color: #1a73e8; opacity: .55;
  padding: 0 3px; font-weight: 700; line-height: 18px;
}
.size-float .sz-grip:hover { opacity: 1; background: #e8f0fe; border-radius: 4px; }
.size-float .sz-btns { display: flex; gap: 6px; }
</style>
