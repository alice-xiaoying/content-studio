<template>
  <div class="layers-panel" ref="panelRef">
    <div class="lp-header"><SgIcon name="blocks" :size="13" /> 积木 <span class="lp-count">{{ items.length }}项</span>
      <span class="lp-hdr-acts">
        <button class="lp-mini" :class="{ on: focusActive }" @click="toggleFocus" title="只展开当前选中所在的路径（其余折叠），再点恢复">聚焦</button>
        <button class="lp-mini" @click="expandAll" title="全部展开">展开</button>
        <button class="lp-mini" @click="collapseAll" title="全部折叠">折叠</button>
      </span>
    </div>
    <!-- 视图偏好条（P2-1 双色框 / P2-3 布局模式）：两个开关都只影响"看得见什么、能不能嵌套"，
         不碰文档、不进撤销栈。默认：容器框开、布局模式关（关 = 拖拽只能同级，从根上防误嵌套）。 -->
    <div class="lp-viewbar">
      <button class="lp-chip" :class="{ on: store.showParentFrame }" @click="store.toggleParentFrame()"
        title="选中嵌套积木时，用青色虚线标出「它所在的容器」；点那条青线可直接切到容器">
        <span class="lp-chip-dot" style="background:#0d9488"></span>容器框
      </button>
      <button class="lp-chip" :class="{ on: store.layoutMode }" @click="store.toggleLayoutMode()"
        title="开：画布描出所有容器 + 允许把积木拖进容器；关：只显示当前块，拖拽只能同级移动">
        <span class="lp-chip-dot" style="background:#1a73e8"></span>布局模式
      </button>
      <span class="lp-viewbar-hint">{{ store.layoutMode ? '可拖入容器' : '拖拽仅同级' }}</span>
    </div>
    <!-- 面包屑：选中嵌套积木时显示它到根的整条路径，点任一节直接切到该层。
         图层行不再缩进（用户嫌啰嗦），所以深层位置全靠这一条。 -->
    <div class="lp-crumbs" v-if="layerCrumbs.length">
      <template v-for="(c, i) in layerCrumbs" :key="i">
        <span v-if="i" class="lp-crumb-sep">›</span>
        <button class="lp-crumb" :class="{ on: c.isCurrent }"
                :title="c.isCurrent ? '当前选中' : ('选中「' + c.label + '」这一层')"
                @click.stop="gotoCrumb(c)">{{ c.label }}</button>
      </template>
    </div>
    <div class="lp-list" ref="listRef" v-if="items.length > 0">
      <div v-for="item in items" :key="item.key"
        class="lp-layer"
        :class="rowClass(item)"
        :style="rowIndentStyle(item)"
        :data-path="item.key"
        :data-depth="item.depth"
        @mousedown="onLayerMouseDown($event, item)"
      >
        <div class="lp-arrow" v-if="item.hasChildren" @click.stop="toggleCollapse(item)"
          :title="item.collapsed ? ('展开 ' + item.hiddenCount + ' 个子积木') : '折叠'">
          <span class="lp-arrow-glyph">{{ item.collapsed ? '▶' : '▼' }}</span>
        </div>
        <div v-else class="lp-arrow-spacer"></div>
        <div class="lp-grip" :title="store.layoutMode ? '拖拽移动（左半=同级，右半=嵌套）' : '拖拽移动（布局模式关：只能同级；要嵌套请先开「布局模式」）'">⠿</div>
        <div class="lp-preview" :style="{ background: item.bgColor || 'transparent' }">
          <span class="lp-icon">◈</span>
        </div>
        <div class="lp-info">
          <input v-if="renamingKey === item.key" v-model="renameText" class="lp-rename" :ref="el => renameInputEl = el"
            @click.stop @blur="commitRename(item)" @keydown.enter.prevent="commitRename(item)" @keydown.esc.prevent="renamingKey = null" />
          <div v-else class="lp-name" @dblclick.stop="startRename(item)">{{ item.name }}<span v-if="item.hasChildren && item.collapsed && item.hiddenCount" class="lp-hidden-count"
            :title="'已折叠 ' + item.hiddenCount + ' 个子积木，点左侧小三角展开'">{{ item.hiddenCount }}</span></div>
          <div class="lp-preview-text">{{ item.preview }}</div>
        </div>
        <div class="lp-acts">
          <!-- 同级移动：确定性操作，解决"只能拖、拖完却不是想要的"
               hover / 选中时才显形，图层多的时候不给每行都塞两个箭头 -->
          <button class="lp-act lp-move" data-act="up" @click.stop="moveItem(item, -1)" title="上移一格（同一层级，Alt+↑）">
            <span class="lp-move-glyph">↑</span>
          </button>
          <button class="lp-act lp-move" data-act="down" @click.stop="moveItem(item, 1)" title="下移一格（同一层级，Alt+↓）">
            <span class="lp-move-glyph">↓</span>
          </button>
          <button class="lp-act" :class="{ on: item.hidden }" data-act="hidden" @click.stop="toggleHidden(item)" :title="item.hidden ? '显示' : '隐藏'">
            <SgIcon :name="item.hidden ? 'eyeOff' : 'eye'" :size="13" />
          </button>
          <button class="lp-act" :class="{ on: item.locked }" data-act="locked" @click.stop="toggleLocked(item)" :title="item.locked ? '解锁' : '锁定（防误拖）'">
            <SgIcon name="lock" :size="13" />
          </button>
        </div>
        <div class="lp-ins">
          <button v-if="item.path.length > 1" class="lp-ins-btn lp-out-btn" @click.stop="moveOutItem(item)" title="移出当前容器（升一级，Alt+Shift+↑）">⤴</button>
          <button class="lp-ins-btn" @click.stop="insertBefore(item)" title="前插空行">＋上</button>
          <button class="lp-ins-btn" @click.stop="insertAfter(item)" title="后插空行">＋下</button>
        </div>
        <div class="lp-del" @click.stop="removeItem(item)" title="删除">✕</div>
      </div>
    </div>
    <div class="lp-empty" v-else>
      <img class="lp-empty-art" :src="emptyArtUrl" alt="" @error="emptyArtFailed = true" v-show="!emptyArtFailed" />
      <svg v-if="emptyArtFailed" class="lp-empty-art" viewBox="0 0 120 80" role="img" aria-label="暂无积木">
        <rect x="14" y="14" width="42" height="52" rx="5" fill="none" stroke="#c7d2e3" stroke-width="1.5"/>
        <rect x="64" y="14" width="42" height="24" rx="5" fill="none" stroke="#c7d2e3" stroke-width="1.5"/>
        <rect x="64" y="42" width="42" height="24" rx="5" fill="none" stroke="#dbe4f0" stroke-width="1.5"/>
      </svg>
      <div class="lp-empty-title">暂无积木</div>
      <div class="lp-empty-hint">从右侧组件库插入，或从模板库套用一篇</div>
    </div>

    <div class="lp-drop-line" ref="dropLineRef" v-show="dragActive"
      :class="{ 'as-child': dropAsChild }"
      :style="{ top: dropY+'px', left: dropX+'px', width: dropW+'px' }">
      <div class="lp-drop-dot"></div>
    </div>
    <div class="lp-ghost" ref="ghostRef" v-show="dragActive"
      :style="{ top: ghostTop+'px', left:'4px', width: ghostW+'px' }">
      <div class="lp-ghost-inner">{{ ghostLabel }}</div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import { useMessage } from 'naive-ui'
import { useEditorStore } from '../stores/editor'
import { collectSectionTree } from './tiptap/sectionTree.js'
import { log } from '../utils/opLog.js'
import SgIcon from './SgIcon.vue'

const store = useEditorStore()
const message = useMessage()
const panelRef = ref(null)
const listRef = ref(null)
const dropLineRef = ref(null)
const ghostRef = ref(null)

// 折叠状态按"节点指纹"持久化，不按路径：拖拽/增删会让同层路径整体漂移，
// 按路径存会把折叠态安到别的行上（矩阵探针 T8：往大容器开头插块后，右栏的折叠态跑到了左栏头上，
// 左栏被误折叠、右栏反而展开）。
// 指纹必须**递归含子积木内容**：两栏布局的左右栏 style 完全相同、html 都只有空白，
// 只哈希 style+html+子数会让两栏指纹相同（折叠一个=折叠一双，矩阵探针 T8 复现）。
// 两个完全相同的子树仍视为同一个（内容一模一样，用户也分不清拖的是哪一个）。
const collapsedPrints = ref(new Set())

// P2-4（2026-11-02）：**记住折叠状态**，下次打开不用重新折一遍。
// 存的是"指纹"（递归含内容），所以结构没变就能对上；换文章也复用同一份
// （两层不同文章里各有一模一样的两栏时，会一起折叠——内容相同用户也分不清，无害）。
// 只记最近 400 条，防止长期使用无限增长；默认仍是"全展开"，不动所有人的既有观感。
const FOLD_LS_KEY = 'cs_layer_folded'
const FOLD_LS_MAX = 400
function loadFolded() {
  try {
    const arr = JSON.parse(localStorage.getItem(FOLD_LS_KEY) || '[]')
    if (Array.isArray(arr)) return new Set(arr.filter((x) => typeof x === 'string'))
  } catch {}
  return new Set()
}
function saveFolded(set) {
  try {
    const arr = [...set].slice(-FOLD_LS_MAX)
    localStorage.setItem(FOLD_LS_KEY, JSON.stringify(arr))
  } catch {}
}
collapsedPrints.value = loadFolded()
watch(collapsedPrints, (s) => saveFolded(s))

// FNV-1a 32 位 → base36 短键（碰撞概率可忽略；真碰撞也只是两个节点一起折叠，无害）
function hashStr(s) {
  let h = 2166136261 >>> 0
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i)
    h = Math.imul(h, 16777619) >>> 0
  }
  return h.toString(36)
}

// 一次后序遍历算完整棵树的指纹存进 Map——与 computeHiddenCounts 同趟思路，O(子树总大小)
function computeNodePrints(nodes) {
  const m = new Map()
  const walk = (node) => {
    const kids = node.children || []
    const kidKeys = kids.map(walk)
    const key = hashStr((node.style || '') + '¦' + (node.html || '') + '¦' + kids.length + '¦' + kidKeys.join('§'))
    m.set(node, key)
    return key
  }
  nodes.forEach(walk)
  return m
}

const tree = ref([])          // 积木树（原始，含 uid/pos）
const items = ref([])         // 扁平化（含 depth/path）
const dragActive = ref(false)
const dropY = ref(0), dropX = ref(6), dropW = ref(200)
const ghostTop = ref(0), ghostW = ref(0), ghostLabel = ref('')

// 落点提示状态（去缩进后，层级靠"目标行高亮 + 虚线"表达；深度只在拖拽时临时预览）
const dropTargetKey = ref(null)     // 当前吸附行的 key
const dropAsChild = ref(false)      // 是否嵌套进目标行
const dropPreviewDepth = ref(0)     // 预览深度（拖拽时临时缩进用，松手即消失）

// 空状态插画：public/art/ 下由本地模型生成；加载失败自动回退内联 SVG（见模板 @error）
const emptyArtUrl = ref('/art/layers-empty.png')
const emptyArtFailed = ref(false)

let scanTimer = null

// ===== 数据收集 =====

// 嵌套的"纯装饰"子积木（编辑器里完全不可见）不在图层显示。
// ⚠️ 但**空容器必须显示**：子积木被拖走/删光后，容器在编辑器里依然占位（flex 栏、卡片盒），
// 面板若按旧口径把它藏了，用户就再也拖不回去——2026-10-21 用户报障，矩阵探针 T1/T2/T9/T11 全因此挂。
// 口径收紧为"真·隐形"：无文字、无图片、无子积木、且没有任何盒样式。
function isDecorNode(node, depth) {
  if (depth <= 0) return false
  const text = (node.html || '').replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim()
  if (text) return false
  if (/img|svg/i.test(node.html || '')) return false
  if (node.children && node.children.length) return false
  // 有盒样式（flex/padding/背景/边框/尺寸/margin…）= 编辑器里看得见的空盒 → 必须显示
  return !(node.style || '').trim()
}

// 折叠时告诉用户里面藏了多少个可见子积木（与 isDecor 过滤口径一致）。
// 一次后序遍历算完整棵树存进 Map——不要在 flatten 里对每个父行各算一遍，
// 否则深嵌套文章（链接导入实测 125–181 层）会变成 O(n²)，扫描卡顿。
function computeHiddenCounts(nodes) {
  const m = new Map()
  const walk = (node, depth) => {
    const kids = node.children || []
    let n = 0
    kids.forEach(k => {
      const d = depth + 1
      if (!isDecorNode(k, d)) n += 1
      n += walk(k, d)
    })
    m.set(node, n)
    return n
  }
  nodes.forEach(nd => walk(nd, 0))
  return m
}

let hiddenCounts = new Map()
let nodePrints = new Map()

function flatten(nodes, depth, prefix) {
  const out = []
  nodes.forEach((node, i) => {
    const path = [...prefix, i]
    const key = path.join('.')
    const collapsed = collapsedPrints.value.has(nodePrints.get(node))
    const text = (node.html || '').replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim()
    const hasChildren = node.children && node.children.length > 0

    if (!isDecorNode(node, depth)) {
      const meta = (node.meta && typeof node.meta === 'object') ? node.meta : {}
      out.push({
        uid: node.uid,
        pos: node.pos,
        path,
        key,
        depth,
        collapsed,
        print: nodePrints.get(node),
        hasChildren,
        hiddenCount: hasChildren ? (hiddenCounts.get(node) || 0) : 0,
        hidden: !!meta.hidden,
        locked: !!meta.locked,
        name: (typeof meta.name === 'string' && meta.name.trim()) ? meta.name.trim() : guessName(node, text),
        preview: text.slice(0, 22) || (hasChildren ? `${node.children.length} 个子积木` : '（空）'),
        bgColor: extractBg(node.style || ''),
      })
    }
    if (hasChildren && !collapsed) {
      out.push(...flatten(node.children, depth + 1, path))
    }
  })
  return out
}

function scanEditor() {
  const ed = store.editor
  if (!ed || ed.isDestroyed) { tree.value = []; items.value = []; hiddenCounts = new Map(); nodePrints = new Map(); return }
  tree.value = collectSectionTree(ed)
  hiddenCounts = computeHiddenCounts(tree.value)
  nodePrints = computeNodePrints(tree.value)
  items.value = flatten(tree.value, 0, [])
}

function guessName(node, text) {
  if (node.children && node.children.length) return `容器（${node.children.length}）`
  const t = text || ''
  if (t) {
    if (/^(标题|卡片|引用|按钮|链接|页脚|图文|分割|图片)/.test(t)) return t.slice(0, 8)
    if (t.length > 8) return t.slice(0, 8)
    return '积木'
  }
  // 无文字：多半是拖空/删空的容器（栏、卡片盒）或分割线——给个认得出来的名字
  const s = node.style || ''
  if (/border-top|linear-gradient|height:\s*[12]px/.test(s)) return '分割线'
  if (/flex|padding|background|border|width|height|margin|min-width/i.test(s)) return '容器（空）'
  return '积木'
}

function extractBg(s) {
  if (!s) return null
  const m = s.match(/background(?:-color)?\s*:\s*(#[0-9a-fA-F]+|rgba?\([^)]+\))/)
  return m ? m[1] : null
}

function isActive(item) {
  const p = store.activeSectionPath
  if (p && p.length) return p.join('.') === item.key
  return store.activeSectionPos !== null && store.activeSectionPos === item.pos
}

// 行样式类：选中 / 折叠父行 / 拖拽吸附目标（asChild 时高亮整行表示"要拖进它里面"）
function rowClass(item) {
  return {
    active: isActive(item),
    'is-collapsed': item.hasChildren && item.collapsed,
    'is-hidden': item.hidden,
    'is-locked': item.locked,
    'drop-child': dragActive.value && dropTargetKey.value === item.key && dropAsChild.value,
  }
}

// v3.1 起图层树不再用缩进表达层级（depth*14 的 paddingLeft 已移除，用户明确要求"太啰嗦"）。
// 层级只由行首小三角表达；这里唯一还会出现的缩进，是拖拽激活期间给目标行的临时深度预览，
// 松手 / Esc 取消后立即消失，静态观感保持零缩进。
function rowIndentStyle(item) {
  if (!dragActive.value || dropTargetKey.value !== item.key) return null
  const d = dropPreviewDepth.value
  if (!d || d <= 0) return null
  return { paddingLeft: (12 + d * 8) + 'px' }
}

function toggleCollapse(item) {
  const s = new Set(collapsedPrints.value)
  s.has(item.print) ? s.delete(item.print) : s.add(item.print)
  collapsedPrints.value = s
  scanEditor()
}

// ===== P2-4：路径面包屑 + 聚焦 / 全部展开 / 全部折叠 =====
// 聚焦默认关（保持"全部展开"的旧行为，避免打断既有图层探针）；开了才"只展开当前选中所在路径"。
const focusActive = ref(false)

function activePathResolved() {
  const ap = store.activeSectionPath
  if (ap && ap.length) return [...ap]
  if (store.activeSectionPos !== null && store.activeSectionPos !== undefined) {
    const idx = tree.value.findIndex((n) => n.pos === store.activeSectionPos)
    if (idx >= 0) return [idx]
  }
  return null
}

/**
 * 面包屑（"正文 › 卡片 › 标题"）—— 深层嵌套的**唯一定位手段**。
 *
 * 为什么必须有：v3.1 按用户要求去掉了图层行的缩进（"太啰嗦"），
 * 于是"当前选中的积木到底在第几层、它的祖先是谁"在列表里看不出来了 ——
 * 面包屑就是这个信息的最小载体，点任一节直接选中该层（=升到该祖先）。
 * 只在选中嵌套积木（path.length >= 2）时显示；顶层积木没有祖先可跳，不占高度。
 *
 * ⚠️ 历史坑：原来的 `gotoLayerCrumb()` 兜底调用 `store.reanchorSelection`，
 * 当时判断"该函数不存在"于是整段删了。**这个判断是错的** —— 它在
 * `stores/editor.js:1043` 有定义、`:794` 也在导出表里。现在改走 `selectItem()`，
 * 它比 reanchor 多做一件必要的事：滚动到可视区 + 同步蓝框 overlay。
 */
const layerCrumbs = computed(() => {
  const p = activePathResolved()
  if (!p || p.length < 2) return []   // 顶层没有祖先，面包屑无意义
  const out = [{ path: null, label: '正文' }]
  for (let i = 1; i <= p.length; i++) {
    const sub = p.slice(0, i)
    const it = items.value.find((x) => x.key === sub.join('.'))
    out.push({ path: sub, label: it ? it.name : '容器', isCurrent: i === p.length })
  }
  return out
})

/** 点面包屑 → 选中该祖先层。path=null 表示"正文"= 取消选中。 */
function gotoCrumb(crumb) {
  if (crumb.isCurrent) return
  if (!crumb.path) { store.clearSelection(); return }
  const key = crumb.path.join('.')
  const it = items.value.find((x) => x.key === key)
  if (it) { selectItem(it); return }
  // 列表被折叠/尚未扫到该层：直接按路径设选中态，再补一次扫描让行能显形
  store.activeSectionPath = [...crumb.path]
  const top = items.value.find((x) => x.depth === 0 && x.path[0] === crumb.path[0])
  if (top && top.pos !== undefined) store.activeSectionPos = top.pos
  nextTick(scanEditor)
}

function expandAll() {
  collapsedPrints.value = new Set()
  scanEditor()
}

function collapseAll() {
  const s = new Set()
  const walk = (nodes) => nodes.forEach((n) => {
    if (n.children && n.children.length) { const p = nodePrints.get(n); if (p) s.add(p); walk(n.children) }
  })
  walk(tree.value)
  collapsedPrints.value = s
  scanEditor()
}

// 只展开"当前选中所在的路径"，其余容器折叠（仅聚焦开启时调用）
function applyFocus() {
  const p = activePathResolved()
  const activeKey = p ? p.join('.') : null
  if (!activeKey) return
  const s = new Set(collapsedPrints.value)
  const walk = (nodes, prefix) => {
    nodes.forEach((n, i) => {
      const path = [...prefix, i]
      const key = path.join('.')
      const hasKids = n.children && n.children.length
      if (hasKids) {
        const pr = nodePrints.get(n)
        const isAncestor = activeKey.startsWith(key + '.')
        if (pr) { if (isAncestor) s.delete(pr); else s.add(pr) }
        walk(n.children, path)
      }
    })
  }
  walk(tree.value, [])
  collapsedPrints.value = s
  scanEditor()
}

function toggleFocus() {
  focusActive.value = !focusActive.value
  if (focusActive.value) applyFocus()
}

// 选中变化时：聚焦开着就自动重算"只展开当前路径"
watch(
  () => `${store.activeSectionPath ? store.activeSectionPath.join('.') : ''}#${store.activeSectionPos}`,
  () => { if (focusActive.value) applyFocus() }
)

// ===== 选中 =====

function selectItem(item) {
  store.activeSectionPath = [...item.path]
  if (item.pos !== undefined && item.pos !== null) {
    store.activeSectionPos = item.pos
  } else {
    // 嵌套积木：编辑器滚动到其顶层积木
    const top = items.value.find(i => i.depth === 0 && i.path[0] === item.path[0])
    if (top && top.pos !== undefined) store.activeSectionPos = top.pos
  }
  log('LAYER_SELECT', item.path.join('.'))
  // 蓝框标记：同步 overlay 到对应积木（顶层取 nodeDOM，嵌套按 data-sg-path 在顶层内查找）
  // 不聚焦编辑器：Delete 删除由面板自己的 keydown 处理（编辑器无焦点时），避免焦点链路失效
  const ed = store.editor
  if (ed?.view) {
    try {
      const topPos = typeof item.pos === 'number' ? item.pos : store.activeSectionPos
      const topDom = ed.view.nodeDOM(topPos)
      const base = topDom && topDom.tagName === 'SECTION' ? topDom : (topDom ? topDom.closest?.('section') : null)
      let el = null
      if (item.path.length > 1 && base && base.querySelector) {
        const rel = item.path.slice(1).join('.')
        el = base.querySelector(`[data-sg-path="${rel}"]`)
      } else {
        el = base
      }
      if (el) {
        store.activeSectionDom = el
        el.scrollIntoView?.({ behavior: 'smooth', block: 'center', inline: 'nearest' })
      }
    } catch {}
  }
}

function removeItem(item) {
  const ok = store.deleteBlockByPath(item.path)
  // 无论成败都刷新（路径失效时刷新后用户可重试）
  setTimeout(scanEditor, 50)
  log('LAYER_DELETE', { path: item.path.join('.'), ok })
}

// 秀米式：前插/后插空行（空积木占位，双击编辑填内容）
/**
 * 同级上移 / 下移一格
 *
 * 关键：moveAdjacent 依据"当前选中"，所以先把这一行选中再移；
 * 它只在本层级内交换，**不会**改变嵌套深度（这就是用户要的"往上挪一格"）。
 */
function moveItem(item, dir) {
  const parentKey = item.path.slice(0, -1).join('.')
  const sibs = items.value.filter((x) => x.path.slice(0, -1).join('.') === parentKey)
  const oldIdx = sibs.findIndex((x) => x.key === item.key)
  selectItem(item)
  const ok = store.moveAdjacent(dir)
  if (!ok) {
    message.warning(dir < 0
      ? '已经在最上面了（同一层级内没有更靠前的）'
      : '已经在最下面了（同一层级内没有更靠后的）')
    return
  }
  const label = dir < 0 ? '上移' : '下移'
  if (oldIdx >= 0 && sibs.length) {
    message.success(`已${label}：同级第 ${oldIdx + 1 + dir}/${sibs.length} 项`)
  } else {
    message.success(`已${label}`)
  }
  nextTick(scanEditor)
}

/** 移出当前容器（升一级，放到容器后面） */
function moveOutItem(item) {
  selectItem(item)
  if (store.moveOut()) {
    message.success('已移出到上一层（与外层同级）')
    nextTick(scanEditor)
  } else {
    message.warning('它已经在最外层，没有可移出的容器')
  }
}

function insertBefore(item) {
  store.insertEmptyBlockByPath(item.path, { before: true })
  setTimeout(scanEditor, 50)
}

function insertAfter(item) {
  store.insertEmptyBlockByPath(item.path, { before: false })
  setTimeout(scanEditor, 50)
}

// ===== 图层增强（v3.1 D1/D2/D3）：隐藏 / 锁定 / 重命名 =====
const renamingKey = ref(null)
const renameText = ref('')
const renameInputEl = ref(null)

function toggleHidden(item) {
  store.setSectionMetaByPath(item.path, { hidden: !item.hidden })
  setTimeout(scanEditor, 50)
  log('LAYER_TOGGLE_HIDDEN', { path: item.path.join('.'), hidden: !item.hidden })
}

function toggleLocked(item) {
  store.setSectionMetaByPath(item.path, { locked: !item.locked })
  setTimeout(scanEditor, 50)
  log('LAYER_TOGGLE_LOCKED', { path: item.path.join('.'), locked: !item.locked })
}

function startRename(item) {
  renamingKey.value = item.key
  renameText.value = item.name || ''
  nextTick(() => { try { renameInputEl.value && renameInputEl.value.select() } catch {} })
}

function commitRename(item) {
  const name = (renameText.value || '').trim()
  store.setSectionMetaByPath(item.path, { name: name || null })
  renamingKey.value = null
  setTimeout(scanEditor, 50)
  log('LAYER_RENAME', { path: item.path.join('.'), name })
}

// ===== 拖拽（路径版：路径在拖拽期间稳定，不依赖会失效的 uid） =====

let dragSourcePath = null
let dragSourceName = ''

// 找到最近的可滚动祖先（拖拽自动滚动用）
function getScrollParent(el) {
  let node = el
  while (node && node !== document.body) {
    try {
      const s = getComputedStyle(node).overflowY
      if (s === 'auto' || s === 'scroll') return node
    } catch {}
    node = node.parentElement
  }
  return null
}

// ===== 快捷键：面板选中行后 Delete/Backspace 删除 =====
// 编辑器无焦点时由面板处理（点击图层行不聚焦编辑器，Delete 直接删选中积木）
function onPanelKeydown(e) {
  if (e.key !== 'Delete' && e.key !== 'Backspace') return
  // 输入框/编辑模式里不拦截
  const ae = document.activeElement
  if (ae && ae.closest && ae.closest('input,textarea,[contenteditable]')) return
  // 编辑器有焦点 → 交给编辑器自己的快捷键（避免和文字删除冲突）
  const ed = store.editor
  if (ed && !ed.isDestroyed && ed.isFocused) return
  const path = store.getActivePath()
  if (!path) return
  e.preventDefault()
  const ok = store.deleteActiveBlock()
  log('LAYER_KEY_DELETE', { path: path.join('.'), ok })
  if (ok) setTimeout(scanEditor, 50)
}
document.addEventListener('keydown', onPanelKeydown)

// 拖拽会话追踪：精确记录鼠标轨迹与吸附判定（判定变化时记录，一条日志还原全程）
let dragSession = null
let lastTraceMark = ''
let lastTraceTime = 0

function recordDragTrace(e) {
  if (!dragSession) return
  const now = Date.now()
  if (now - lastTraceTime < 40) return
  lastTraceTime = now
  const t = window._dropTarget
  if (!t) return
  // 标记格式：目标路径 + 上下(↑↓) + 嵌套/同级(嵌同) + 鼠标坐标
  const mark = `${t.targetPath.join('.')}${t.before ? '↑' : '↓'}${t.asChild ? '嵌' : '同'}@${Math.round(e.clientX)},${Math.round(e.clientY)}`
  if (mark === lastTraceMark) return
  lastTraceMark = mark
  dragSession.trace.push(mark)
  if (dragSession.trace.length > 300) dragSession.trace.splice(0, 100)
}

function onLayerMouseDown(e, item) {
  if (!e.target.closest('.lp-grip')) { selectItem(item); return }
  // 阈值拖拽：先不激活（点一下 grip 就误移动图层是用户报的手感问题），
  // 鼠标移动超过 5px 才真正开始拖拽；原地松开 = 点击，不做任何移动
  dragStartX = e.clientX
  dragStartY = e.clientY
  dragCandidate = { path: [...item.path], name: item.name }
  dragMoved = false
  document.addEventListener('mousemove', onDragCheck)
  document.addEventListener('mouseup', onLayerMouseUp)
}

let dragStartX = 0
let dragStartY = 0
let dragCandidate = null
let dragMoved = false

// 移动超阈值 → 正式激活拖拽（原 onLayerMouseDown 的拖拽启动逻辑）
function onDragCheck(e) {
  if (dragMoved || !dragCandidate) return
  const dx = e.clientX - dragStartX
  const dy = e.clientY - dragStartY
  if (Math.abs(dx) + Math.abs(dy) <= 5) return
  dragMoved = true
  document.removeEventListener('mousemove', onDragCheck)
  document.removeEventListener('mouseup', onLayerMouseUp)
  const item = dragCandidate
  dragCandidate = null
  dragSourcePath = [...item.path]
  dragSourceName = item.name
  dragActive.value = true
  ghostLabel.value = item.name
  ghostW.value = panelRef.value?.clientWidth - 12 || 260
  // 开始拖拽会话（记录轨迹）
  dragSession = { from: item.path.join('.'), label: item.name, trace: [] }
  lastTraceMark = ''
  // 先注册监听，再计算指示器（避免异常导致监听未注册 → 蓝条残留）
  document.addEventListener('mousemove', onDrag)
  document.addEventListener('mouseup', onDrop)
  try {
    updateGhost(e)
    updateIndicator(e)
  } catch (err) {
    console.warn('updateIndicator 异常:', err)
    dragActive.value = false
    clearDropHint()
    document.removeEventListener('mousemove', onDrag)
    document.removeEventListener('mouseup', onDrop)
  }
}

// 原地松开（未超过阈值）= 点击 grip，不移动任何图层
function onLayerMouseUp() {
  document.removeEventListener('mousemove', onDragCheck)
  document.removeEventListener('mouseup', onLayerMouseUp)
  dragCandidate = null
}

// Esc：取消本次图层拖拽（未过阈值 → 取消候选；已激活 → 直接放弃，不移动）
function onLayerDragCancelKey(e) {
  if (e.key !== 'Escape' && e.key !== 'Esc') return
  if (!dragActive.value && !dragCandidate) return
  e.preventDefault()
  e.stopPropagation()
  document.removeEventListener('mousemove', onDragCheck)
  document.removeEventListener('mouseup', onLayerMouseUp)
  document.removeEventListener('mousemove', onDrag)
  document.removeEventListener('mouseup', onDrop)
  dragCandidate = null
  dragActive.value = false
  dragSourcePath = null
  dragSourceName = ''
  clearDropHint()
  dragSession = null
  log('LAYER_DRAG_CANCEL', {})
}
// 面板是常驻组件：Esc 只绑一次，避免重复注册
if (!window._lpDragEscBound) {
  window._lpDragEscBound = true
  window.addEventListener('keydown', onLayerDragCancelKey, true)
}

function onDrag(e) {
  if (!dragActive.value) return
  // rAF 节流：mousemove 事件合并到每帧一次，消除拖拽粘滞/延迟感
  lastDragEvent = e
  if (dragRAF) return
  dragRAF = requestAnimationFrame(() => {
    dragRAF = null
    const ev = lastDragEvent
    lastDragEvent = null
    if (!ev || !dragActive.value) return
    try {
      updateGhost(ev)
      updateIndicator(ev)
      recordDragTrace(ev)
    } catch (err) {
      console.warn('onDrag 异常:', err)
    }
  })
}

let dragRAF = null
let lastDragEvent = null

// 清掉落点提示（高亮 / 虚线 / 临时缩进预览）——松手、取消、异常都必须走到这里，
// 否则蓝条消了但目标行还高亮着（v3.1 新增状态，和老状态一起清）
function clearDropHint() {
  dropTargetKey.value = null
  dropAsChild.value = false
  dropPreviewDepth.value = 0
  window._dropTarget = null
}

function onDrop(e) {
  document.removeEventListener('mousemove', onDrag)
  document.removeEventListener('mouseup', onDrop)
  dragActive.value = false
  // 先取目标再清提示（clearDropHint 会清掉 window._dropTarget）
  const target = window._dropTarget
  const srcPath = dragSourcePath
  dragSourcePath = null
  clearDropHint()
  let ok = false
  if (target && target.targetPath) {
    try {
      ok = store.moveBlockByPath(srcPath, target.targetPath, {
        asChild: target.asChild,
        before: target.before,
      })
    } catch (err) {
      console.warn('moveBlockByPath 异常:', err)
    }
    // 拖进已折叠的父积木 → 自动展开：否则块被"吞"进折叠行里，用户看不到它去了哪
    // （矩阵探针 T3：块确实进了右栏，但面板不展开，像丢了一样）。
    // items 此刻还是移动前的快照（scanEditor 在 100ms 后），按 key 能找到目标行。
    if (ok && target.asChild) {
      const key = target.targetPath.join('.')
      const tItem = items.value.find((i) => i.key === key)
      if (tItem && tItem.collapsed) {
        const s = new Set(collapsedPrints.value)
        s.delete(tItem.print)
        collapsedPrints.value = s
        log('LAYER_AUTO_EXPAND', { path: key })
      }
    }
  }
  // 输出拖拽日志（含完整轨迹）
  const session = dragSession
  dragSession = null
  log('LAYER_DRAG', {
    from: srcPath ? srcPath.join('.') : null,
    to: target && target.targetPath ? target.targetPath.join('.') : null,
    asChild: target ? target.asChild : null,
    before: target ? target.before : null,
    ok,
    label: session ? session.label : null,
    trace: session && session.trace.length ? session.trace.join(' → ') : null,
  })
  setTimeout(scanEditor, 100)
}

function updateGhost(e) { ghostTop.value = e.clientY - 18 }

function updateIndicator(e) {
  const list = listRef.value
  if (!list) return

  // 拖拽自动滚动：鼠标靠近列表上下边缘时滚动，方便拖到视野外的行
  try {
    const scroller = getScrollParent(list)
    if (scroller) {
      const sr = scroller.getBoundingClientRect()
      if (e.clientY < sr.top + 26) scroller.scrollTop -= 14
      else if (e.clientY > sr.bottom - 26) scroller.scrollTop += 14
    }
  } catch {}

  const layers = list.querySelectorAll('.lp-layer')
  const srcKey = dragSourcePath ? dragSourcePath.join('.') : null

  // 优先用鼠标实际所在的行（elementFromPoint），避免行边缘重叠导致吸附到上一行（层级错位）
  let activeEl = null
  let hitSource = false
  try {
    const hit = document.elementFromPoint(e.clientX, e.clientY)
    if (hit && hit.closest) activeEl = hit.closest('.lp-layer')
  } catch {}
  if (activeEl && srcKey && activeEl.dataset.path === srcKey) { activeEl = null; hitSource = true }

  // 拖到自己身上 = 无落点（旧实现会继续走"最近行"兜底，吸附到相邻行 →
  // 松手后积木反而钻进邻居里。实测 2026-10-21 猎错探针 H7：右栏拖到自己身上 → 变成左栏的 0.0.0）
  if (hitSource) {
    clearDropHint()
    dropW.value = 0 // 隐藏落点线（离开源行后自然恢复）
    return
  }

  // fallback：最近行边缘
  if (!activeEl) {
    let bestEl = null, bestDist = Infinity
    layers.forEach(el => {
      if (srcKey && el.dataset.path === srcKey) return
      const r = el.getBoundingClientRect()
      const dTop = Math.abs(e.clientY - r.top)
      const dBot = Math.abs(e.clientY - r.bottom)
      if (dTop < bestDist) { bestDist = dTop; bestEl = el }
      if (dBot < bestDist) { bestDist = dBot; bestEl = el }
    })
    activeEl = bestEl
  }
  if (!activeEl) return

  // 从行数据找到目标积木（path 是行元素的 data-path）——必须先于 canNest 计算
  const key = activeEl.dataset.path
  const targetItem = items.value.find(i => i.key === key)
  if (!targetItem) return

  const r = activeEl.getBoundingClientRect()
  const panelRect = panelRef.value.getBoundingClientRect()

  // 鼠标在行上半 → 插到行前；下半 → 插到行后
  const atTop = (e.clientY - r.top) < r.height / 2
  const yPos = atTop ? r.top : r.bottom
  dropY.value = yPos - panelRect.top

  const baseDepth = parseInt(activeEl.dataset.depth) || 0
  const relX = e.clientX - r.left
  // 语义（v3.1 debug 后**所有行统一**，与 grip 标题"左半=同级，右半=嵌套"一致）：
  // - 右半 = 嵌套进该行；左半 = 与该行同级（上/下半决定插到它前/后）
  // - 旧实现只对顶层行区分左右、嵌套行一律嵌套 → ①左半拖拽和 tooltip 承诺不符；
  //   ②两栏没法互换；③内容没法放到"所在栏的行"上移出去，只能去找顶层行（矩阵探针 T6）
  //
  // 布局模式关闭（P2-3，默认）：拖拽**不许改变嵌套深度**。
  // ⚠️ 只把右半降级成"同级"是不够的（实测）：悬停行本身就在容器里时，
  //    "与它同级"= 落进那个容器 —— 深度照样从 0 变 1。所以关模式下还要**按源深度收敛**：
  //    · 悬停行比源深 → 上溯到"与源同深的那一级祖先"，落成它的前后邻居（等于"贴着容器放"）
  //    · 悬停行比源浅 → 拒绝（拖出容器是"开"模式的行为）
  const rightHalf = relX > r.width * 0.5
  const srcDepth = Math.max(0, (dragSourcePath ? dragSourcePath.length : 1) - 1)
  let asChild = store.layoutMode && rightHalf
  let effItem = targetItem
  let effBefore = atTop
  let blocked = false
  if (!store.layoutMode) {
    if (baseDepth >= srcDepth) {
      if (baseDepth > srcDepth) {
        const upPath = targetItem.path.slice(0, srcDepth + 1)
        const upItem = items.value.find((i) => i.key === upPath.join('.'))
        if (upItem) effItem = upItem
        // 指针在容器内部 → 落成"容器之后"，比按内部行的上下半判定更符合直觉
        effBefore = false
      }
    } else {
      blocked = true
    }
  }
  const targetDepth = (effItem.path.length - 1) + (asChild ? 1 : 0)

  if (blocked) {
    // 关模式下的"拖出容器"：不给落点、松手什么都不发生（⤴ 按钮才是移出的正路）
    clearDropHint()
    ghostLabel.value = '要拖出容器，请先开「布局模式」'
    return
  }

  // v3.1：缩进已移除，落点线不再随深度缩短（旧公式 lineWidth = panelW - 12 - depth*14）。
  // 层级改由"目标行高亮 + 虚线落点线 + ghost 文案"表达；深度仅在拖拽时以临时缩进
  // 预览出现在目标行上（rowIndentStyle）。left 仍保留 list.scrollLeft 补偿项不动。
  const lineWidth = panelRect.width - 12
  dropX.value = 6 - list.scrollLeft
  dropW.value = lineWidth

  dropTargetKey.value = effItem.key
  dropAsChild.value = asChild
  dropPreviewDepth.value = targetDepth
  // 文案要说清"这次会落到哪"：关模式下贴容器放 / 右半想嵌套被降级
  ghostLabel.value = asChild
    ? ('拖入「' + effItem.name + '」')
    : (rightHalf && !store.layoutMode ? '同级移动（布局模式关）' : dragSourceName)

  window._dropTarget = {
    targetPath: [...effItem.path],
    depth: targetDepth,
    before: effBefore,
    asChild,
  }
}

// ===== 生命周期 =====

function scheduleScan() {
  if (scanTimer) clearTimeout(scanTimer)
  scanTimer = setTimeout(() => { scanEditor(); scanTimer = null }, 300)
}

function tryInit(retries = 0) {
  const ed = store.editor
  if (ed && !ed.isDestroyed && ed.view) {
    scanEditor()
    ed.on('update', scheduleScan)
    return
  }
  if (retries < 20) setTimeout(() => tryInit(retries + 1), 200)
}

watch(() => store.activeSectionPath, () => {})

// 选中变化时把对应图层行滚动进视野（编辑器里点选/面板选中的双向体验）
function activeKey() {
  const p = store.activeSectionPath
  if (p && p.length) return p.join('.')
  if (store.activeSectionPos !== null) {
    const it = items.value.find(i => i.pos === store.activeSectionPos)
    return it ? it.key : null
  }
  return null
}
watch(() => [store.activeSectionPath, store.activeSectionPos], () => {
  nextTick(() => {
    const key = activeKey()
    if (!key || !listRef.value) return
    const el = listRef.value.querySelector(`[data-path="${key}"]`)
    if (el) {
      try { el.scrollIntoView({ block: 'nearest', inline: 'nearest' }) } catch {}
    }
  })
})

onMounted(() => { tryInit() })
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onPanelKeydown)
  const ed = store.editor
  if (ed) try { ed.off('update', scheduleScan) } catch {}
  if (scanTimer) clearTimeout(scanTimer)
})
</script>

<style scoped>
.layers-panel { font-size:12px; position:relative; display:flex; flex-direction:column; flex:1; min-height:0; }
.lp-header { flex-shrink:0; display:flex; align-items:center; gap:4px; padding:6px 12px; font-size:11px; color:#999; border-bottom:1px solid #eee; }
.lp-count { font-size:10px; color:#ccc; }
.lp-hdr-acts { margin-left:auto; display:flex; gap:4px; }
.lp-mini {
  height:20px; padding:0 7px; font-size:11px; font-family:inherit; color:#666;
  background:#fff; border:1px solid #e3e6ea; border-radius:5px; cursor:pointer; line-height:1;
}
.lp-mini:hover { border-color:#bcd4fb; color:#1a73e8; }
.lp-mini.on { background:#1a73e8; border-color:#1a73e8; color:#fff; }
/* 视图偏好条（P2-1 / P2-3）：小圆点 = 颜色图例（青=容器、蓝=布局），on 时实心 */
.lp-viewbar { flex-shrink:0; display:flex; align-items:center; gap:4px; padding:4px 10px; background:#fafbfd; border-bottom:1px solid #f0f0f0; }
.lp-chip {
  display:inline-flex; align-items:center; gap:4px; height:18px; padding:0 6px;
  font-size:10px; font-family:inherit; line-height:1; color:#8a9199;
  background:#fff; border:1px solid #e3e6ea; border-radius:4px; cursor:pointer;
}
.lp-chip .lp-chip-dot { width:6px; height:6px; border-radius:50%; opacity:.3; }
.lp-chip.on { color:#374151; border-color:#cfd8e3; background:#f1f5f9; }
.lp-chip.on .lp-chip-dot { opacity:1; }
.lp-chip:hover { border-color:#bcd4fb; }
.lp-viewbar-hint { margin-left:auto; font-size:10px; color:#c2c8d0; white-space:nowrap; }
.lp-crumbs {
  flex-shrink: 0; display: flex; align-items: center; flex-wrap: nowrap; gap: 1px;
  height: 24px; box-sizing: border-box; padding: 0 10px; overflow: hidden;
  font-size: 11px; border-bottom: 1px solid #f0f0f0; background: #fafbfd;
}
.lp-crumb-sep { color:#c2c9d4; }
.lp-crumb {
  border:none; background:none; color:#1a73e8; cursor:pointer; font-size:11px;
  padding:1px 3px; border-radius:4px; max-width:120px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;
}
.lp-crumb:hover { background:#e8f0fe; }
.lp-crumb.on { color:#333; font-weight:600; cursor:default; }
/* 自包含滚动：列表内部自己滚，横向滚动条固定在面板可视区底部（不用翻到最底） */
.lp-list { flex:1; min-height:0; overflow-y:auto; overflow-x:scroll; scrollbar-width:thin; scrollbar-color:#b6c2d2 rgba(0,0,0,0.06); }
.lp-list::-webkit-scrollbar { height:8px; width:6px; }
.lp-list::-webkit-scrollbar-thumb { background:#b6c2d2; border-radius:4px; }
.lp-list::-webkit-scrollbar-thumb:hover { background:#9aa8ba; }
.lp-list::-webkit-scrollbar-track { background:rgba(0,0,0,0.04); }
.lp-layer { position:relative; display:flex; align-items:center; gap:4px; padding:3px 6px; cursor:pointer; border-bottom:1px solid #f5f5f5; user-select:none; min-height:24px; width:max-content; min-width:100%; }
.lp-layer:hover { background:#f0f4ff; }
.lp-layer.active { background:#e3edff; box-shadow:inset 2px 0 0 #1a73e8; }
/* 隐藏 / 锁定行：视觉降权，提示"这个块当前不在画布上 / 被锁" */
.lp-layer.is-hidden { opacity:.5; }
.lp-layer.is-hidden .lp-name { text-decoration: line-through; }
.lp-layer.is-locked .lp-name { color:#7d8798; }
/* 折叠父行：名字压暗一档，配合行尾的隐藏子数徽标，一眼看出"这里有东西被收起来了" */
.lp-layer.is-collapsed .lp-name { color:#5f6b7d; }
/* 拖拽吸附目标（asChild=嵌套进该行）：虚线外框 + 淡蓝底，与"实线=同级"区分 */
.lp-layer.drop-child { background:#eaf1ff; outline:1px dashed #1a73e8; outline-offset:-1px; }
/* 小三角是 v3.1 后唯一的层级线索，命中区从 14px 放大到 18px（原来 8px 字太小，点不准） */
.lp-arrow { width:18px;height:18px;border:none;background:transparent;cursor:pointer;padding:0;flex-shrink:0;display:flex;align-items:center;justify-content:center;border-radius:4px; }
.lp-arrow:hover { background:#e8eef7; color:#1a73e8; }
.lp-arrow-glyph { font-size:10px; color:#999; line-height:1; }
.lp-arrow:hover .lp-arrow-glyph { color:#1a73e8; }
.lp-arrow-spacer { width:18px; flex-shrink:0; }
.lp-hidden-count { display:inline-block; vertical-align:1px; font-size:10px; color:#7d8798; background:#eef2f8; border-radius:8px; padding:0 6px; line-height:15px; margin-left:5px; }
.lp-grip { font-size:10px; color:#aaa; cursor:grab; padding:0 2px; flex-shrink:0; }
.lp-preview { width:16px;height:16px;border-radius:3px;border:1px solid #e5e5e5;display:flex;align-items:center;justify-content:center;flex-shrink:0; }
.lp-icon { font-size:10px; font-weight:bold; color:#888; }
/* 关键：padding 恒定（不随 hover 变），否则行内容宽度变化 → 滚动条滑块变化 → hover 反馈环 → 颤动
   min-width:max-content + 名称不省略：行按内容自然宽度展开，超出部分由底部横向滚动条滚着看全名 */
.lp-info { flex:1 1 auto; min-width:max-content; padding-right:84px; }
.lp-name { font-size:12px; color:#333; white-space:nowrap; cursor:text; }
.lp-rename { font-size:12px; color:#333; border:1px solid #1a73e8; border-radius:4px; padding:0 4px; width:100%; min-width:80px; outline:none; }
.lp-preview-text { font-size:11px; color:#aaa; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
/* 操作按钮绝对定位在行右侧：✕ 永远可见（深嵌套也不被推出可视区），眼睛/锁常驻，＋上/＋下 hover 时出现 */
.lp-acts { position:absolute; right:24px; top:50%; transform:translateY(-50%); display:flex; gap:1px; flex-shrink:0; z-index:2; }
.lp-act { width:18px;height:18px;border:none;background:transparent;border-radius:4px;cursor:pointer;display:flex;align-items:center;justify-content:center;color:#9aa4b2;padding:0; }
.lp-act:hover { background:#e8eef7; color:#1a73e8; }
.lp-act.on { color:#1a73e8; background:#e3edff; }
/* 移动按钮：hover/选中才显形（图层多时减少视觉噪音），未显形时不挡点击 */
.lp-move { opacity:0; pointer-events:none; transition:opacity .12s; }
.lp-layer:hover .lp-move, .lp-layer.active .lp-move { opacity:1; pointer-events:auto; }
.lp-move-glyph { font-size:11px; font-weight:700; line-height:1; }
.lp-move:hover { background:#e8eef7; color:#1a73e8; }
.lp-out-btn { color:#7a5af8; border-color:#ddd6fe; }
.lp-out-btn:hover { background:#f3efff; border-color:#a78bfa; color:#6d28d9; }
.lp-del { position:absolute; right:4px; top:50%; transform:translateY(-50%); width:16px;height:16px;border-radius:4px;display:flex;align-items:center;justify-content:center;font-size:10px;color:#bbb;cursor:pointer;flex-shrink:0;z-index:2; }
.lp-del:hover { background:#fce4ec; color:#d32f2f; }
.lp-ins { position:absolute; right:60px; top:50%; transform:translateY(-50%); display:none; gap:2px; flex-shrink:0; z-index:2; }
/* ⚠️ 只在**选中行**显示，不要放 :hover（2026-11-02 实测坑）：
   面板收窄到 ~214px 时，这一组「⤴/＋上/＋下」正好压住行的点击中心（右 60px 起、宽约 90）。
   若 hover 就显形，用户"想点一下这行"的第一下会落在 ＋上/＋下 上 —— 表现是
   "我点了个图层，结果多出一个空积木"，而选中/删除全部失灵（矩阵探针 H11 就是这么红的）。
   改成选中后才出现：第一下永远是干净的选择，按钮出现时用户也看得见。 */
.lp-layer.active .lp-ins { display:flex; }
.lp-ins-btn { border:1px solid #e0e0e0; background:#fff; border-radius:4px; font-size:9px; color:#1a73e8; cursor:pointer; padding:1px 3px; line-height:1.4; }
.lp-ins-btn:hover { background:#e8f0fe; border-color:#1a73e8; }
.lp-empty { text-align:center; padding:26px 14px; }
.lp-empty-art { width:120px; height:80px; display:block; margin:0 auto 10px; opacity:.92; }
.lp-empty-title { font-size:13px; color:#66707e; margin-bottom:5px; }
.lp-empty-hint { font-size:11px; color:#a8b0bd; line-height:1.6; }
.lp-drop-line { position:absolute; height:2px; background:#1a73e8; z-index:100; pointer-events:none; display:flex; align-items:center; }
/* 嵌套落点 = 虚线（与目标行的虚线外框、ghost 的"拖入「X」"三者一致） */
.lp-drop-line.as-child { background:transparent; border-top:2px dashed #1a73e8; height:0; }
.lp-drop-dot { width:8px; height:8px; border-radius:50%; background:#1a73e8; position:absolute; left:-4px; top:-3px; }
.lp-ghost { position:fixed; z-index:99999; pointer-events:none; opacity:0.85; border:1.5px solid #1a73e8; border-radius:6px; background:#fff; box-shadow:0 4px 16px rgba(0,0,0,0.12); }
.lp-ghost-inner { padding:4px 8px; font-size:12px; color:#333; font-weight:500; }
</style>
