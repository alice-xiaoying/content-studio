<template>
  <div class="comp-lib">
    <!-- 主题选择（分组下拉） -->
    <div class="cl-top">
      <n-select
        v-model:value="selTheme"
        :options="themeOptions"
        size="small"
        filterable
        placeholder="搜索/选择主题（44 套）"
        style="margin-bottom: 6px;"
      />
      <div class="cl-count">{{ comps.length }} 个组件 · {{ themeName }}</div>
    </div>

    <!-- 我的组件（链接导入自建，卡片预览） -->
    <div v-if="myComps.length" class="cl-my">
      <div class="cl-my-title">📁 我的组件（{{ myComps.length }}）
        <button class="cl-batch-btn" @click="myBatchMode = !myBatchMode">{{ myBatchMode ? '✕ 退出' : '☑ 批量' }}</button>
        <span v-if="myBatchMode" class="cl-batch-info">已选 {{ mySelected.size }}
          <button class="cl-batch-mini" @click="selectAllMy">全选</button>
          <button class="cl-batch-mini" @click="mySelected.clear()">清空</button>
          <button class="cl-batch-mini cl-batch-del" :disabled="!mySelected.size" @click="deleteSelectedMy">删除选中</button>
        </span>
      </div>
      <div class="cl-my-grid">
        <div v-for="c in myComps" :key="c.id" class="cl-my-card" :class="{ 'cl-my-selected': mySelected.has(c.id) }"
          :title="c.name" @click="myBatchMode ? toggleSelectMy(c.id) : insertMy(c)">
          <span v-if="myBatchMode" class="cl-my-check">{{ mySelected.has(c.id) ? '✅' : '⬜' }}</span>
          <div class="cl-my-preview">
            <iframe :srcdoc="previewDoc({ htmls: [c.html] })" sandbox="allow-same-origin" class="cl-frame" loading="lazy"></iframe>
          </div>
          <div class="cl-my-info">
            <span class="cl-my-name">{{ c.name }}</span>
            <span v-if="!myBatchMode" class="cl-my-add">＋插</span>
            <span v-if="!myBatchMode" class="cl-my-del" @click.stop="deleteMy(c)" title="删除此组件">🗑️</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 组件网格（iframe 缩略预览 + 点击插入） -->
    <div class="cl-grid">
      <div
        v-for="(comp, i) in comps" :key="i"
        class="cl-card"
        :title="comp.name"
        @click="insert(comp)"
      >
        <div class="cl-preview">
          <iframe
            :srcdoc="previewDoc(comp)"
            sandbox="allow-same-origin"
            class="cl-frame"
            loading="lazy"
          ></iframe>
        </div>
        <div class="cl-name">{{ comp.name }}<span v-if="comp.variants.length > 1" class="cl-variants">（{{ comp.variants.length }} 个变体）</span></div>
        <div class="cl-insert">＋ 插入</div>
      </div>
    </div>

    <div v-if="comps.length === 0" class="cl-empty">该主题暂无组件</div>

    <!-- 变体选择弹层 -->
    <div v-if="variantComp" class="cl-variant-mask" @click.self="variantComp = null">
      <div class="cl-variant-box">
        <div class="cl-variant-title">{{ variantComp.name }}</div>
        <div class="cl-variant-list">
          <div
            v-for="(v, i) in variantComp.variants" :key="i"
            class="cl-variant-item"
            @click="insertHtml(v.html, variantComp.name + (variantComp.variants.length > 1 ? '（变体' + (i + 1) + '）' : ''))"
          >
            <div class="cl-variant-preview">
              <iframe :srcdoc="previewDoc({ variants: [v] })" sandbox="allow-same-origin" class="cl-frame"></iframe>
            </div>
            <div class="cl-variant-btn">＋ 插入变体 {{ i + 1 }}<span v-if="v.note" class="cl-variant-note">{{ v.note }}</span></div>
          </div>
        </div>
        <div class="cl-variant-close" @click="variantComp = null">✕ 关闭</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { THEMES } from '../data/themeLibrary.js'

const emit = defineEmits(['insert'])

const selTheme = ref(THEMES.length ? THEMES[0].id : null)
const variantComp = ref(null)

// 我的组件（链接导入，localStorage）
const MY_COMPONENTS_KEY = 'my_components'
const myComps = ref([])
const myBatchMode = ref(false)
const mySelected = ref(new Set())
function refreshMy() {
  try { myComps.value = JSON.parse(localStorage.getItem(MY_COMPONENTS_KEY) || '[]') } catch { myComps.value = [] }
}
refreshMy()

function toggleSelectMy(id) {
  const s = new Set(mySelected.value)
  s.has(id) ? s.delete(id) : s.add(id)
  mySelected.value = s
}
function selectAllMy() {
  mySelected.value = new Set(myComps.value.map(c => c.id))
}
function deleteSelectedMy() {
  const ids = new Set(mySelected.value)
  if (!ids.size) return
  const list = JSON.parse(localStorage.getItem(MY_COMPONENTS_KEY) || '[]').filter(x => !ids.has(x.id))
  localStorage.setItem(MY_COMPONENTS_KEY, JSON.stringify(list))
  refreshMy()
  mySelected.value = new Set()
}

function insertMy(c) {
  if (!c || !c.html) return
  emit('insert', { name: c.name, html: wrapSection(c.html) })
}

function deleteMy(c) {
  const list = JSON.parse(localStorage.getItem(MY_COMPONENTS_KEY) || '[]').filter(x => x.id !== c.id)
  localStorage.setItem(MY_COMPONENTS_KEY, JSON.stringify(list))
  refreshMy()
}

const themeOptions = computed(() => {
  const groups = { formal: '正式主题', v1: '经典主题' }
  const bySrc = { formal: [], v1: [] }
  THEMES.forEach(t => { (bySrc[t.source] || bySrc.formal).push(t) })
  const out = []
  Object.keys(groups).forEach(k => {
    if (bySrc[k] && bySrc[k].length) {
      out.push({
        type: 'group',
        label: groups[k],
        key: 'g-' + k,
        children: bySrc[k].map(t => ({ label: `${t.name}（${t.components.length}）`, value: t.id })),
      })
    }
  })
  return out
})

const theme = computed(() => THEMES.find(t => t.id === selTheme.value) || THEMES[0])
const themeName = computed(() => theme.value ? theme.value.name : '')
const comps = computed(() => (theme.value && theme.value.components) || [])

function previewDoc(comp) {
  let html = ''
  if (comp && comp.htmls && comp.htmls.length) {
    html = comp.htmls[0]
  } else {
    const v = (comp.variants && comp.variants[0]) || {}
    html = v.html || ''
  }
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    html,body{margin:0;padding:0;background:#fff;}
    body{transform-origin:top left;zoom:0.45;}
  </style></head><body>${html}</body></html>`
}

function insert(comp) {
  if (!comp.variants || !comp.variants.length) return
  if (comp.variants.length > 1) {
    variantComp.value = comp
    return
  }
  emit('insert', { name: comp.name, html: wrapSection(comp.variants[0].html) })
}

function insertHtml(html, name) {
  if (!html) return
  emit('insert', { name, html: wrapSection(html) })
  variantComp.value = null
}

// 关键修复：parseSectionHtml 只取第一个顶层 section，多个顶层 section 时后面的会被丢弃
// （如 emerald-tech 横向目录 = 面包屑行 + 绿色卡片组两段式）→ 统一包一层 section 再插入
function wrapSection(html) {
  const h = (html || '').trim()
  if (!h) return h
  const wrap = document.createElement('div')
  wrap.innerHTML = h
  const tops = [...wrap.children]
  // 恰好 1 个顶层 section 且无兄弟 → 原样返回（已是标准积木结构）
  if (tops.length === 1 && tops[0].tagName === 'SECTION') return h
  // 多顶层 / 非 section 开头 → 包一层（内部 section 会作为嵌套积木保留）
  return `<section style="margin:12px 0;">${h}</section>`
}
</script>

<style scoped>
.comp-lib { display: flex; flex-direction: column; height: 100%; }
.cl-top { padding: 8px 8px 6px; border-bottom: 1px solid #f0f0f0; }
.cl-count { font-size: 11px; color: #999; }
.cl-my { padding: 6px 8px; border-bottom: 1px solid #f0f0f0; max-height: 240px; overflow-y: auto; }
.cl-my-title { font-size: 11px; font-weight: 600; color: #1a73e8; margin-bottom: 6px; }
.cl-my-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.cl-my-card {
  border: 1px solid #e8e8e8; border-radius: 8px; overflow: hidden; cursor: pointer;
  background: #fff; transition: all 0.15s; position: relative;
}
.cl-my-card:hover { border-color: #1a73e8; box-shadow: 0 0 0 2px rgba(26,115,232,0.08); }
.cl-my-preview { height: 120px; overflow: hidden; background: #fff; }
.cl-my-preview .cl-frame { width: 700px; height: 260px; transform: scale(0.42); transform-origin: top left; }
.cl-my-info {
  display: flex; align-items: center; gap: 4px; padding: 3px 5px;
  font-size: 10px; color: #333; border-top: 1px solid #f5f5f5;
}
.cl-my-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cl-my-add { color: #1a73e8; font-weight: 600; flex-shrink: 0; }
.cl-my-del { color: #ccc; font-size: 10px; flex-shrink: 0; }
.cl-my-del:hover { color: #d93025; }
.cl-batch-btn { margin-left: 6px; font-size: 10px; color: #1a73e8; background: #f0f6ff; border: 1px solid #cfe0ff; border-radius: 4px; padding: 1px 6px; cursor: pointer; }
.cl-batch-info { margin-left: 4px; font-size: 10px; color: #666; }
.cl-batch-mini { font-size: 10px; color: #1a73e8; background: none; border: 1px solid #d0d7de; border-radius: 3px; padding: 0 5px; margin-left: 3px; cursor: pointer; }
.cl-batch-del { color: #d93025; border-color: #f0c0c0; }
.cl-batch-del:disabled { opacity: 0.4; cursor: not-allowed; }
.cl-my-selected { border-color: #1a73e8 !important; box-shadow: 0 0 0 2px rgba(26,115,232,0.15) !important; }
.cl-my-check { position: absolute; top: 4px; left: 4px; z-index: 2; font-size: 13px; background: rgba(255,255,255,0.9); border-radius: 4px; padding: 0 2px; }
.cl-grid { flex: 1; overflow-y: auto; padding: 8px; display: grid; grid-template-columns: 1fr 1fr; gap: 8px; align-content: start; }
.cl-card {
  border: 1px solid #e8e8e8; border-radius: 8px; overflow: hidden; cursor: pointer;
  background: #fff; transition: all 0.15s; position: relative;
}
.cl-card:hover { border-color: #1a73e8; box-shadow: 0 0 0 2px rgba(26,115,232,0.08); }
.cl-preview { height: 160px; overflow: hidden; background: #fff; }
.cl-frame { width: 700px; height: 300px; border: 0; transform: scale(0.52); transform-origin: top left; pointer-events: none; }
.cl-name {
  padding: 4px 6px; font-size: 11px; color: #333; line-height: 1.4;
  border-top: 1px solid #f5f5f5;
}
.cl-variants { font-size: 10px; color: #999; }
.cl-insert {
  position: absolute; top: 4px; right: 4px; background: rgba(26,115,232,0.92); color: #fff;
  font-size: 10px; padding: 2px 7px; border-radius: 4px; opacity: 0; transition: opacity 0.15s;
}
.cl-card:hover .cl-insert { opacity: 1; }
.cl-empty { padding: 30px; text-align: center; color: #999; font-size: 13px; }

.cl-variant-mask {
  position: fixed; inset: 0; background: rgba(0,0,0,0.35); z-index: 99999;
  display: flex; align-items: center; justify-content: center;
}
.cl-variant-box {
  background: #fff; border-radius: 12px; width: min(920px, 94vw); max-height: 86vh;
  display: flex; flex-direction: column; padding: 16px;
}
.cl-variant-title { font-size: 15px; font-weight: 600; color: #333; margin-bottom: 12px; }
.cl-variant-list { flex: 1; overflow-y: auto; display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.cl-variant-item { border: 1px solid #e8e8e8; border-radius: 10px; overflow: hidden; cursor: pointer; position: relative; }
.cl-variant-item:hover { border-color: #1a73e8; }
.cl-variant-preview { height: 300px; overflow: hidden; background: #fff; }
.cl-variant-preview .cl-frame { width: 900px; height: 500px; transform: scale(0.6); }
.cl-variant-btn {
  padding: 6px; text-align: center; background: #f0f6ff; color: #1a73e8;
  font-size: 12px; font-weight: 600;
}
.cl-variant-note { font-size: 10px; color: #e8590c; margin-left: 4px; font-weight: 400; }
.cl-variant-close {
  margin-top: 12px; text-align: center; color: #999; font-size: 13px; cursor: pointer; padding: 6px;
}
.cl-variant-close:hover { color: #333; }
</style>
