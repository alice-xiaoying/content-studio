<template>
  <div class="fr-bar" v-if="visible">
    <div class="fr-row">
      <input v-model="searchText" placeholder="查找..." class="fr-input" @keydown.enter="findNext" />
      <button class="fr-btn" @click="findPrev" title="上一个">▲</button>
      <button class="fr-btn" @click="findNext" title="下一个">▼</button>
      <span class="fr-count">{{ matches.length ? `${currentIdx+1}/${matches.length}` : '0/0' }}</span>
      <button class="fr-close" @click="close">✕</button>
    </div>
    <div class="fr-row" v-if="showReplace">
      <input v-model="replaceText" placeholder="替换为..." class="fr-input" @keydown.enter="replaceOne" />
      <button class="fr-btn fr-replace" @click="replaceOne">替换</button>
      <button class="fr-btn fr-replace-all" @click="replaceAll">全部替换</button>
    </div>
    <div class="fr-row fr-extra">
      <label><input type="checkbox" v-model="caseSensitive" /> 区分大小写</label>
      <label @click="showReplace = !showReplace" style="cursor:pointer;color:#1a73e8;">{{ showReplace ? '隐藏替换' : '替换 ▼' }}</label>
    </div>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { collectSectionTree, getByPath } from './sectionTree.js'
import { useEditorStore } from '../../stores/editor'

const props = defineProps({
  editor: { type: Object, required: true },
})
const store = useEditorStore()

const visible = defineModel('visible', { type: Boolean, default: false })
const searchText = ref('')
const replaceText = ref('')
const caseSensitive = ref(false)
const showReplace = ref(false)
const matches = ref([])
const currentIdx = ref(0)
// 是否已经定位过一次（决定第一次按"下一个"落在第一个还是第二个）
const started = ref(false)

/**
 * 收集命中项：**按积木树扫**，不是按 ProseMirror 文本位置。
 *
 * ⚠️ 这一版是重写（第 57 批 F2）。旧实现有两个致命前提都不成立：
 *   ① 用 `doc.textContent` 的 `match.index` 当 PM 文档位置 → 段落/积木边界会累积错位，
 *      `替换` 会 deleteRange 到错误区间（删错字）；
 *   ② 更根本：本编辑器的正文全部装在 `section` 积木的 `attrs.html` 里（atom 节点），
 *      **PM 文档里根本没有这些文本节点** → `doc.textContent` 只有零星几个空段落，
 *      于是"查找"永远 0 命中，这个功能此前对真实文章等于不存在。
 *
 * 现在的口径：遍历积木树（含嵌套 children），在每块的 html 里按**文本节点**匹配，
 * 命中项记 `{ path, nth }`（第 nth 次出现，从 1 起），替换时重写该块的 html。
 * 这样 HTML 标签/属性永远不会被误改，也不会跨块匹配。
 */
function findAll() {
  matches.value = []
  const needle = searchText.value
  if (!needle || !props.editor || props.editor.isDestroyed) return

  const hits = []
  const tree = collectSectionTree(props.editor)
  const walk = (node, path) => {
    if (!node) return
    const n = countInHtml(node.html || '', needle)
    for (let k = 1; k <= n; k++) hits.push({ path: [...path], nth: k })
    const kids = Array.isArray(node.children) ? node.children : []
    kids.forEach((c, i) => walk(c, [...path, i]))
  }
  tree.forEach((nd, i) => walk(nd, [i]))

  matches.value = hits
  // 结果集变了，索引夹回合法范围（不回 0：用户替换完下一个还能接着往下找）
  if (currentIdx.value >= hits.length) currentIdx.value = Math.max(0, hits.length - 1)
}

function findNext() {
  findAll()
  const n = matches.value.length
  if (n === 0) return
  // 第一次按「下一个」要落在**第一个**匹配上。旧实现在 findAll 里把 currentIdx 清 0，
  // 再 +1 → 永远从第二个开始，用户以为"漏了一个"。
  currentIdx.value = started.value ? (currentIdx.value + 1) % n : 0
  started.value = true
  highlight(currentIdx.value)
}

function findPrev() {
  findAll()
  const n = matches.value.length
  if (n === 0) return
  currentIdx.value = started.value ? (currentIdx.value - 1 + n) % n : n - 1
  started.value = true
  highlight(currentIdx.value)
}

/** 命中项 → 选中并滚到那个积木（atom 积木没有可 setTextSelection 的文本位置，只能定位到块） */
function highlight(idx) {
  const m = matches.value[idx]
  if (!m) return
  const tree = collectSectionTree(props.editor)
  const top = tree[m.path[0]]
  store.activeSectionPath = m.path.length > 1 ? [...m.path] : null
  if (top && typeof top.pos === 'number') store.activeSectionPos = top.pos
  const el = store.resolveSectionDomByPath(m.path)
  if (el && el.scrollIntoView) el.scrollIntoView({ block: 'center', behavior: 'smooth' })
}

/** 只替换某一块里第 nth 次出现（nth 从 1 开始；null = 全部） */
function replaceInHtml(html, needle, repl, onlyNth = null) {
  if (!html) return { html, count: 0 }
  const tpl = document.createElement('template')
  tpl.innerHTML = html
  const walker = document.createTreeWalker(tpl.content, NodeFilter.SHOW_TEXT)
  const nodes = []
  let t = walker.nextNode()
  while (t) { nodes.push(t); t = walker.nextNode() }
  let seen = 0
  let touched = false
  for (const node of nodes) {
    const val = node.nodeValue || ''
    const hay = caseSensitive.value ? val : val.toLowerCase()
    const nd = caseSensitive.value ? needle : needle.toLowerCase()
    let i = hay.indexOf(nd)
    if (i < 0) continue
    let out = ''
    let last = 0
    let hit = false
    while (i >= 0) {
      seen++
      if (onlyNth === null || seen === onlyNth) {
        out += val.slice(last, i) + repl
        last = i + nd.length
        hit = true
        touched = true
      }
      i = hay.indexOf(nd, i + nd.length)
    }
    if (hit) node.nodeValue = out + val.slice(last)
  }
  return { html: tpl.innerHTML, count: seen, touched }
}

/** 统计某块 html 里的命中次数（按文本节点算，不碰标签/属性） */
function countInHtml(html, needle) {
  if (!html) return 0
  const tpl = document.createElement('template')
  tpl.innerHTML = html
  const walker = document.createTreeWalker(tpl.content, NodeFilter.SHOW_TEXT)
  const nd = caseSensitive.value ? needle : needle.toLowerCase()
  let n = 0
  let t = walker.nextNode()
  while (t) {
    const hay = caseSensitive.value ? (t.nodeValue || '') : (t.nodeValue || '').toLowerCase()
    let i = hay.indexOf(nd)
    while (i >= 0) { n++; i = hay.indexOf(nd, i + nd.length) }
    t = walker.nextNode()
  }
  return n
}

function replaceOne() {
  const m = matches.value[currentIdx.value]
  if (!m) return
  const tree = collectSectionTree(props.editor)
  const node = getByPath(tree, m.path)
  if (!node) return
  const res = replaceInHtml(node.html || '', searchText.value, replaceText.value, m.nth)
  if (!res.touched) return
  store.updateBlockByPath(m.path, { html: res.html })
  findAll()
}

function replaceAll() {
  if (matches.value.length === 0) return
  const tree = collectSectionTree(props.editor)
  // 自后向前写，避免前面的路径在前面的写操作后失效（同层索引可能变化）
  const all = [...matches.value].reverse()
  const done = new Set()
  for (const m of all) {
    const key = m.path.join('.')
    if (done.has(key)) continue
    done.add(key)
    const node = getByPath(tree, m.path)
    if (!node) continue
    const res = replaceInHtml(node.html || '', searchText.value, replaceText.value, null)
    if (res.touched) store.updateBlockByPath(m.path, { html: res.html })
  }
  findAll()
}

watch(searchText, () => { started.value = false; findAll() })
watch(caseSensitive, () => { started.value = false; findAll() })

function close() {
  visible.value = false
}
</script>

<style scoped>
.fr-bar {
  background: #fff;
  border: 1px solid #e0e0e0;
  border-radius: 8px;
  padding: 8px 10px;
  margin-bottom: 6px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.06);
}
.fr-row {
  display: flex;
  gap: 4px;
  align-items: center;
  margin-bottom: 4px;
}
.fr-row:last-child { margin-bottom: 0; }
.fr-input {
  flex: 1;
  padding: 5px 8px;
  border: 1px solid #ddd;
  border-radius: 5px;
  font-size: 13px;
  outline: none;
  min-width: 120px;
}
.fr-input:focus { border-color: #1a73e8; }
.fr-btn {
  padding: 5px 8px;
  border: 1px solid #ddd;
  border-radius: 5px;
  background: #fff;
  cursor: pointer;
  font-size: 12px;
  color: #555;
  transition: all 0.1s;
}
.fr-btn:hover { background: #e8f0fe; border-color: #1a73e8; }
.fr-replace { color: #1a73e8; min-width: 48px; }
.fr-replace-all { color: #e53935; min-width: 72px; }
.fr-close { background: none; border: none; font-size: 16px; cursor: pointer; color: #999; padding: 4px; }
.fr-close:hover { color: #333; }
.fr-count { font-size: 11px; color: #999; min-width: 40px; text-align: center; }
.fr-extra { font-size: 12px; color: #666; justify-content: space-between; }
.fr-extra label { display: flex; align-items: center; gap: 4px; }
</style>
