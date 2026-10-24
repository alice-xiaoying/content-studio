<template>
  <div class="tpl-lib">
    <div class="tl-header">
      <h2>📚 模板库</h2>
      <span class="tl-sub">选主题 / 文章模板 → 一键新建文章。主题 = 整篇文章的视觉风格，文章模板 = 结构骨架。</span>
    </div>

    <!-- Tab：主题 / 文章模板 / 链接导入 / 学习库 -->
    <div class="tl-tabs">
      <button class="tl-tab" :class="{ active: tab === 'themes' }" @click="tab = 'themes'">🎨 主题（{{ themeGroupsTotal }}）</button>
      <button class="tl-tab" :class="{ active: tab === 'templates' }" @click="tab = 'templates'">📄 文章模板（{{ templates.length }}）</button>
      <button class="tl-tab" :class="{ active: tab === 'import' }" @click="tab = 'import'">🔗 链接转模板/组件</button>
      <button class="tl-tab" :class="{ active: tab === 'learned' }" @click="tab = 'learned'; loadLearned()">🧠 学习库（{{ learnedTemplates.length }}）</button>
    </div>

    <!-- ===== 主题 ===== -->
    <div v-if="tab === 'themes'" class="tl-body">
      <!-- 我的模板（链接导入自建） -->
      <div v-if="myTemplates.length" class="tl-group">
        <div class="tl-group-title">📁 我的模板（链接导入） <span class="tl-group-count">{{ myTemplates.length }} 份</span>
          <button class="tl-batch-btn" @click="toggleBatchMode('tpl')">{{ tplBatchMode ? '✕ 退出批量' : '☑ 批量管理' }}</button>
          <span v-if="tplBatchMode" class="tl-batch-info">已选 {{ tplSelected.size }} 项
            <button class="tl-batch-mini" @click="selectAllTpl">全选</button>
            <button class="tl-batch-mini" @click="tplSelected.clear()">清空</button>
            <button class="tl-batch-mini tl-batch-del" :disabled="!tplSelected.size" @click="deleteSelectedTpl">删除选中（{{ tplSelected.size }}）</button>
          </span>
        </div>
        <div class="tl-grid">
          <div v-for="t in myTemplates" :key="t.id" class="tl-card" :class="{ 'tl-batch-selected': tplSelected.has(t.id) }" @click="tplBatchMode ? toggleSelectTpl(t.id) : useMyTemplate(t)">
            <div v-if="tplBatchMode" class="tl-check">{{ tplSelected.has(t.id) ? '✅' : '⬜' }}</div>
            <div class="tl-card-preview">
              <div class="tl-preview-html" v-html="t.html.slice(0, 1500)"></div>
              <div class="tl-mask"></div>
            </div>
            <div class="tl-card-info">
              <div class="tl-card-name">{{ t.name }}</div>
              <div class="tl-card-meta">{{ (t.html.match(/<section/g) || []).length }} 个区块 · 链接导入</div>
            </div>
            <div v-if="!tplBatchMode" class="tl-use">＋ 用此模板新建文章</div>
            <div v-if="!tplBatchMode" class="tl-del" @click.stop="deleteMyTemplate(t)" title="删除此模板">🗑️</div>
          </div>
        </div>
      </div>

      <!-- 成品画廊（整篇文章模板） -->
      <div class="tl-group">
        <div class="tl-group-title">🖼 成品文章（完整文章，一键新建即得全文） <span class="tl-group-count">{{ gallery.length }} 篇</span></div>
        <div class="tl-grid">
          <div v-for="t in gallery" :key="t.id" class="tl-card" @click="useGallery(t)">
            <div class="tl-card-preview">
              <div class="tl-preview-html" v-html="t.fullHtml.slice(0, 1500)"></div>
              <div class="tl-mask"></div>
            </div>
            <div class="tl-card-info">
              <div class="tl-card-name">{{ galleryName(t) }}</div>
              <div class="tl-card-meta">{{ (t.fullHtml.match(/<section/g) || []).length }} 个区块 · 完整排版</div>
            </div>
            <div class="tl-use">＋ 用此文章新建</div>
          </div>
        </div>
      </div>

      <!-- 组件主题 -->
      <div class="tl-group" v-for="g in themeGroups" :key="g.key">
        <div class="tl-group-title">{{ g.label }} <span class="tl-group-count">{{ g.items.length }} 套</span></div>
        <div class="tl-grid">
          <div v-for="t in g.items" :key="t.id" class="tl-card" @click="useTheme(t)">
            <div class="tl-card-preview">
              <div class="tl-swatches">
                <span v-for="(v, i) in colorSwatches(t)" :key="i" class="tl-swatch" :style="{ background: v }" :title="v"></span>
                <span v-if="!colorSwatches(t).length" class="tl-no-color">主题</span>
              </div>
              <div class="tl-preview-html" v-html="themePreviewHtml(t)"></div>
            </div>
            <div class="tl-card-info">
              <div class="tl-card-name">{{ t.name }}</div>
              <div class="tl-card-meta">{{ t.components.length }} 个组件 · {{ sourceLabel(t.source) }}</div>
            </div>
            <div class="tl-use">＋ 用此主题新建文章</div>
          </div>
        </div>
      </div>
    </div>

    <!-- ===== 文章模板 ===== -->
    <div v-else-if="tab === 'templates'" class="tl-body">
      <div class="tl-grid tl-grid-tpl">
        <div v-for="t in templates" :key="t.id" class="tl-card tl-card-tpl" @click="useTemplate(t)">
          <div class="tl-card-info">
            <div class="tl-card-name">{{ t.name }}</div>
            <div class="tl-card-meta">{{ t.desc }}</div>
          </div>
          <div class="tl-modules">
            <span v-for="(m, i) in t.modules" :key="i" class="tl-module">{{ moduleIcon(m.type) }} {{ m.type }}</span>
          </div>
          <div class="tl-sections" v-if="t.sections && t.sections.length">
            <span v-for="(s, i) in t.sections" :key="i" class="tl-section"># {{ s }}</span>
          </div>
          <div class="tl-use">＋ 用此模板新建文章</div>
        </div>
      </div>
    </div>

    <!-- ===== 学习库（AI 从公众号链接学习的风格模板） ===== -->
    <div v-else-if="tab === 'learned'" class="tl-body">
      <div class="tl-group-title">🧠 学习模板（AI 从公众号文章提炼的风格） <span class="tl-group-count">{{ learnedTemplates.length }} 份</span></div>
      <div class="tl-batch-bar">
        <button class="tl-batch-btn" @click="toggleBatchMode('learn')">{{ learnBatchMode ? '✕ 退出批量' : '☑ 批量管理' }}</button>
        <span v-if="learnBatchMode" class="tl-batch-info">已选 {{ learnSelected.size }} 项</span>
        <template v-if="learnBatchMode">
          <button class="tl-batch-mini" @click="selectAllLearn">全选</button>
          <button class="tl-batch-mini" @click="learnSelected.clear()">清空</button>
          <button class="tl-batch-mini tl-batch-del" :disabled="!learnSelected.size" @click="deleteSelectedLearn">删除选中</button>
        </template>
      </div>
      <div v-if="learnedTemplates.length === 0" class="tl-empty-hint">
        还没有学习模板。去 AI 工作流的「📚 学模板」节点，粘贴一篇公众号文章链接，AI 会提炼它的风格存到这里。
      </div>
      <div v-for="t in learnedTemplates" :key="t.id" class="tl-learn-card" :class="{ 'tl-batch-selected': learnSelected.has(t.id) }" @click="learnBatchMode ? learnSelected.has(t.id) ? learnSelected.delete(t.id) : learnSelected.add(t.id) : toggleLearnDetail(t.id)">
        <div v-if="learnBatchMode" class="tl-check">{{ learnSelected.has(t.id) ? '☑' : '□' }}</div>
        <div class="tl-learn-head">
          <span v-if="!(editLearnId === t.id && editLearnField === 'category')" class="tl-learn-cat" title="点击改名" @click.stop="startEditLearn(t, 'category')">{{ t.category }}</span>
          <input v-else class="tl-learn-edit" v-model="t.category" @click.stop @keydown.enter="saveLearn(t)" @blur="saveLearn(t)" />
          <span v-if="!(editLearnId === t.id && editLearnField === 'name')" class="tl-learn-name" title="点击改名" @click.stop="startEditLearn(t, 'name')">{{ t.name }}</span>
          <input v-else class="tl-learn-edit" v-model="t.name" @click.stop @keydown.enter="saveLearn(t)" @blur="saveLearn(t)" />
          <span class="tl-learn-src">来源：{{ t.source_title || t.source_url || '' }}</span>
          <span class="tl-learn-time">{{ t.created_at || '' }}</span>
        </div>
        <div v-if="!learnBatchMode && learnOpen === t.id" class="tl-learn-detail">
          <div class="tl-learn-row"><b>标题风</b> {{ t.title_style }}</div>
          <div class="tl-learn-row"><b>结构</b> {{ t.structure }}</div>
          <div class="tl-learn-row"><b>写作</b> {{ t.writing_style }}</div>
          <div class="tl-learn-row"><b>排版</b> {{ t.layout }}</div>
          <div class="tl-learn-row"><b>示例</b> <span class="tl-learn-example">{{ t.example_snippet }}</span></div>
        </div>
        <div v-if="!learnBatchMode" class="tl-learn-del" @click.stop="deleteLearn(t)" title="删除">🗑️</div>
      </div>
    </div>
    <div v-else class="tl-body">
      <!-- 输入区 -->
      <div class="tl-import-box">
        <div class="tl-import-title">🔗 从公众号链接提取模板 + 组件</div>
        <div class="tl-import-desc">粘贴 mp.weixin.qq.com 文章链接 → 自动抓取 → 得到「整篇模板」（保真）+「拆分组件」（可编辑）。模板永不拆坏，组件可单独删除。</div>
        <div class="tl-import-row">
          <input v-model="importUrl" placeholder="https://mp.weixin.qq.com/s/..." class="tl-import-input" @keyup.enter="doImport" />
          <button class="tl-import-btn" :disabled="importing" @click="doImport">{{ importing ? '⏳ 抓取中...' : '🚀 抓取并拆分' }}</button>
        </div>
        <div v-if="importErr" class="tl-import-err">⚠️ {{ importErr }}</div>
      </div>

      <!-- 结果区 -->
      <div v-if="importResult" class="tl-import-result">
        <div class="tl-result-head">
          <div class="tl-result-title">📄 {{ importResult.title }}</div>
          <div class="tl-result-meta">模板 {{ importResult.templateHtml.length }}B · 拆出 {{ importResult.components.length }} 个组件</div>
          <div class="tl-result-actions">
            <button class="tl-import-btn" @click="saveAsTemplate">💾 存为模板</button>
            <button class="tl-import-btn" @click="saveAllComponents">💾 全部存为组件（{{ importResult.components.length }}）</button>
            <button class="tl-import-btn" @click="newArticleFromTemplate" title="用模板新建一篇文章">📝 用此模板新建文章</button>
          </div>
        </div>
        <div v-if="savedMsg" class="tl-saved-msg">✅ {{ savedMsg }}</div>

        <div class="tl-result-grid">
          <!-- 模板预览（iframe 完整渲染，可滚动） -->
          <div class="tl-result-col">
            <div class="tl-col-title">🧩 整篇模板（保真不拆）
              <button class="tl-col-link" @click="openTemplatePreview">↗ 整篇完整预览</button>
            </div>
            <iframe :srcdoc="templatePreviewDoc" class="tl-tpl-frame" sandbox="allow-same-origin"></iframe>
          </div>
          <!-- 组件列表（点击 → 弹窗预览 → 确认下载） -->
          <div class="tl-result-col">
            <div class="tl-col-title">📦 拆分组件（点击查看预览）
              <button class="tl-batch-btn tl-batch-btn-sm" @click="toggleBatchMode('comp')">{{ compBatchMode ? '✕ 退出批量' : '☑ 批量导入' }}</button>
              <span v-if="compBatchMode" class="tl-batch-info">
                已选 {{ compSelected.size }}
                <button class="tl-batch-mini" @click="selectAllComp">全选</button>
                <button class="tl-batch-mini tl-batch-del" :disabled="!compSelected.size" @click="saveSelectedComps">下载选中（{{ compSelected.size }}）</button>
              </span>
            </div>
            <div class="tl-comp-list">
              <div v-for="(c, i) in importResult.components" :key="i" class="tl-comp-item" :class="{ 'tl-batch-selected': compSelected.has(i) }" @click="compBatchMode ? toggleSelectComp(i) : previewComponent(c)" :title="compBatchMode ? '点击勾选' : '点击预览组件'">
                <span v-if="compBatchMode" class="tl-check">{{ compSelected.has(i) ? '✅' : '⬜' }}</span>
                <span class="tl-comp-name">{{ c.name }}</span>
                <span class="tl-comp-size">{{ c.html.length }}B</span>
                <span v-if="!compBatchMode" class="tl-comp-preview">👁 预览</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 整篇模板完整预览弹窗 -->
    <n-modal v-model:show="showTplPreview" preset="card" style="width: min(860px, 94vw); height: 88vh;" title="🧩 整篇模板完整预览">
      <div style="height: calc(88vh - 80px); overflow: hidden;">
        <iframe :srcdoc="templatePreviewDoc" class="tl-tpl-frame" style="width: 100%; height: 100%; border: 0;"></iframe>
      </div>
    </n-modal>

    <!-- 组件预览弹窗 -->
    <n-modal v-model:show="showCompPreview" preset="card" style="width: min(720px, 92vw); height: 80vh;" :title="previewComp ? previewComp.name : ''">
      <div style="height: calc(80vh - 100px); overflow: hidden;">
        <iframe :srcdoc="compPreviewDoc" class="tl-comp-frame" style="width: 100%; height: 100%; border: 0;"></iframe>
      </div>
      <div class="tl-comp-actions">
        <span class="tl-comp-info">{{ previewComp ? previewComp.html.length + 'B' : '' }}</span>
        <button class="tl-import-btn" @click="savePreviewedComponent">💾 下载到我的组件库</button>
        <button class="tl-import-btn tl-btn-ghost" @click="showCompPreview = false">关闭</button>
      </div>
    </n-modal>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'
import { THEMES, GALLERY } from '../data/themeLibrary.js'
import { TEMPLATES } from '../data/templateLibrary.js'
import { splitHtmlToBlocks } from '../utils/importHtml.js'
import { describeApiError } from '../utils/apiError.js'
import { useMessage } from 'naive-ui'
import userSettings from '../utils/userSettings'

const router = useRouter()
const message = useMessage()
const tab = ref('themes')

// ===== 学习库（AI 从公众号链接学习的风格模板） =====
const learnedTemplates = ref([])
const learnBatchMode = ref(false)
const learnSelected = ref(new Set())
const learnOpen = ref('')
async function loadLearned() {
  try {
    const r = await fetch('/api/templates')
    const d = await r.json()
    learnedTemplates.value = Array.isArray(d) ? d : []
  } catch {
    learnedTemplates.value = []
  }
}
function selectAllLearn() {
  learnSelected.value = new Set(learnedTemplates.value.map(t => t.id))
}
async function deleteLearn(t) {
  try {
    await fetch(`/api/templates/${t.id}`, { method: 'DELETE' })
    learnedTemplates.value = learnedTemplates.value.filter(x => x.id !== t.id)
    message.success('已删除模板')
  } catch {
    message.error('删除失败')
  }
}
async function deleteSelectedLearn() {
  for (const id of learnSelected.value) {
    try { await fetch(`/api/templates/${id}`, { method: 'DELETE' }) } catch {}
  }
  learnedTemplates.value = learnedTemplates.value.filter(t => !learnSelected.value.has(t.id))
  learnSelected.value = new Set()
  learnBatchMode.value = false
  message.success('已删除选中模板')
}
function toggleLearnDetail(id) {
  learnOpen.value = learnOpen.value === id ? '' : id
}
// 就地改名：分类/名称点击变输入框，回车/失焦保存 → 实时显示
const editLearnId = ref('')
const editLearnField = ref('')
function startEditLearn(t, field) {
  editLearnId.value = t.id
  editLearnField.value = field
}
async function saveLearn(t) {
  editLearnId.value = ''
  editLearnField.value = ''
  try {
    await fetch(`/api/templates/${t.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ category: t.category, name: t.name }),
    })
    message.success('已保存')
  } catch {
    message.error('保存失败')
  }
}

// ===== 链接转模板/组件 =====
const importUrl = ref('')
const importing = ref(false)
const importErr = ref('')
const importResult = ref(null)
const savedMsg = ref('')

// 预览弹窗
const showTplPreview = ref(false)
const showCompPreview = ref(false)
const previewComp = ref(null)

// iframe 预览文档（模板完整渲染 / 组件渲染）
const templatePreviewDoc = computed(() => {
  const h = (importResult.value && importResult.value.templateHtml) || ''
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>html,body{margin:0;padding:0;background:#fff;}body{zoom:0.5;}</style></head><body>${h}</body></html>`
})
const compPreviewDoc = computed(() => {
  const h = (previewComp.value && previewComp.value.html) || ''
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>html,body{margin:0;padding:0;background:#fff;}body{zoom:0.6;}</style></head><body>${h}</body></html>`
})

function openTemplatePreview() {
  showTplPreview.value = true
}

function previewComponent(c) {
  previewComp.value = c
  showCompPreview.value = true
}

function savePreviewedComponent() {
  if (!previewComp.value) return
  saveComponent(previewComp.value)
  showCompPreview.value = false
}

// 本地存储：我的模板 / 我的组件（P4 起经 userSettings 镜像到 data/user_settings.json）
const MY_TEMPLATES_KEY = 'my_templates'
const MY_COMPONENTS_KEY = 'my_components'

function loadMy(key) {
  return userSettings.getSync(key, []) || []
}
function saveMy(key, list) {
  userSettings.set(key, list)
}

async function doImport() {
  const url = importUrl.value.trim()
  if (!url) { importErr.value = '请输入链接'; return }
  importing.value = true
  importErr.value = ''
  savedMsg.value = ''
  try {
    const r = await axios.post('/api/library/import', { url })
    importResult.value = r.data
    message.success(`抓取成功：模板 1 份 + 组件 ${r.data.components.length} 个`)
  } catch (e) {
    importErr.value = e.response?.data?.detail || e.message || '抓取失败'
  } finally {
    importing.value = false
  }
}

function saveAsTemplate() {
  if (!importResult.value) return
  const list = loadMy(MY_TEMPLATES_KEY)
  const item = {
    id: 'my-tpl-' + Date.now(),
    name: importResult.value.title,
    html: importResult.value.templateHtml,
    source: '链接导入',
    createdAt: new Date().toISOString(),
  }
  list.unshift(item)
  saveMy(MY_TEMPLATES_KEY, list)
  refreshMyTemplates()
  savedMsg.value = `已存入「我的模板」（共 ${list.length} 份）`
  message.success('模板已存入我的模板库')
}

function saveComponent(c) {
  const list = loadMy(MY_COMPONENTS_KEY)
  const item = {
    id: 'my-comp-' + Date.now() + '-' + Math.floor(Math.random() * 1000),
    name: c.name,
    html: c.html,
    source: '链接导入',
    createdAt: new Date().toISOString(),
  }
  list.unshift(item)
  saveMy(MY_COMPONENTS_KEY, list)
  savedMsg.value = `已存入「我的组件」：${c.name}`
  message.success(`组件「${c.name}」已存入组件库`)
}

function saveAllComponents() {
  if (!importResult.value) return
  const list = loadMy(MY_COMPONENTS_KEY)
  importResult.value.components.forEach(c => {
    list.unshift({
      id: 'my-comp-' + Date.now() + '-' + Math.floor(Math.random() * 1000),
      name: c.name,
      html: c.html,
      source: '链接导入',
      createdAt: new Date().toISOString(),
    })
  })
  saveMy(MY_COMPONENTS_KEY, list)
  savedMsg.value = `已全部存入「我的组件」（共 ${list.length} 个）`
  message.success(`已存入 ${importResult.value.components.length} 个组件`)
}

// 批量下载选中的组件（import 结果区）
function saveSelectedComps() {
  if (!importResult.value) return
  const idxs = [...compSelected.value].sort((a, b) => a - b)
  if (!idxs.length) return
  const list = loadMy(MY_COMPONENTS_KEY)
  idxs.forEach(i => {
    const c = importResult.value.components[i]
    if (!c) return
    list.unshift({
      id: 'my-comp-' + Date.now() + '-' + Math.floor(Math.random() * 1000),
      name: c.name,
      html: c.html,
      source: '链接导入',
      createdAt: new Date().toISOString(),
    })
  })
  saveMy(MY_COMPONENTS_KEY, list)
  compSelected.value = new Set()
  savedMsg.value = `已批量存入 ${idxs.length} 个组件`
  message.success(`已批量存入 ${idxs.length} 个组件`)
}

function newArticleFromTemplate() {
  if (!importResult.value) return
  axios.post('/api/articles', { title: importResult.value.title, content: importResult.value.templateHtml })
    .then(r => {
      message.success('已用模板新建文章')
      router.push({ path: '/', query: { open: r.data.id } })
    })
    .catch((e) => message.error(describeApiError(e, '新建')))
}

const themes = THEMES
const gallery = GALLERY
const templates = TEMPLATES

const themeGroupsTotal = computed(() => themes.length + gallery.length)

// 我的模板（链接导入，经 userSettings 镜像 data/user_settings.json）
const myTemplates = ref([])
function refreshMyTemplates() {
  myTemplates.value = loadMy(MY_TEMPLATES_KEY)
}
refreshMyTemplates()

// ===== 批量管理（我的模板）=====
const tplBatchMode = ref(false)
const tplSelected = ref(new Set())
// learn 批量状态在顶部学习库区声明（learnBatchMode/learnSelected）；tpl/comp 逻辑在本函数
function toggleBatchMode(kind) {
  if (kind === 'learn') {
    learnBatchMode.value = !learnBatchMode.value
    learnSelected.value = new Set()
  } else if (kind === 'tpl') {
    tplBatchMode.value = !tplBatchMode.value
    if (!tplBatchMode.value) tplSelected.value = new Set()
  } else {
    compBatchMode.value = !compBatchMode.value
    if (!compBatchMode.value) compSelected.value = new Set()
  }
}
function toggleSelectTpl(id) {
  const s = new Set(tplSelected.value)
  s.has(id) ? s.delete(id) : s.add(id)
  tplSelected.value = s
}
function selectAllTpl() {
  tplSelected.value = new Set(myTemplates.value.map(t => t.id))
}
function deleteSelectedTpl() {
  const ids = new Set(tplSelected.value)
  if (!ids.size) return
  const list = loadMy(MY_TEMPLATES_KEY).filter(x => !ids.has(x.id))
  saveMy(MY_TEMPLATES_KEY, list)
  refreshMyTemplates()
  tplSelected.value = new Set()
  message.success(`已删除 ${ids.size} 份模板`)
}

// ===== 批量管理（我的组件，import 结果区）=====
const compBatchMode = ref(false)
const compSelected = ref(new Set())
function toggleSelectComp(id) {
  const s = new Set(compSelected.value)
  s.has(id) ? s.delete(id) : s.add(id)
  compSelected.value = s
}
function selectAllComp() {
  compSelected.value = new Set((importResult.value?.components || []).map((_, i) => i))
}
function deleteSelectedComp() {
  const ids = new Set(compSelected.value)
  if (!ids.size) return
  const list = loadMy(MY_COMPONENTS_KEY).filter(x => !ids.has(x.id))
  saveMy(MY_COMPONENTS_KEY, list)
  compSelected.value = new Set()
  message.success(`已删除 ${ids.size} 个组件`)
}

function useMyTemplate(t) {
  axios.post('/api/articles', { title: t.name, content: t.html })
    .then(r => {
      message.success(`已用模板「${t.name}」新建文章`)
      router.push({ path: '/', query: { open: r.data.id } })
    })
    .catch((e) => message.error(describeApiError(e, '新建')))
}

function deleteMyTemplate(t) {
  const list = loadMy(MY_TEMPLATES_KEY).filter(x => x.id !== t.id)
  saveMy(MY_TEMPLATES_KEY, list)
  refreshMyTemplates()
  message.success(`已删除模板「${t.name}」`)
}

const themeGroups = computed(() => {
  const groups = [
    { key: 'formal', label: '⭐ 正式主题（完整配方+骨架）', items: [] },
    { key: 'v1', label: '📦 经典主题（组件库）', items: [] },
  ]
  THEMES.forEach(t => {
    const g = groups.find(x => x.key === t.source)
    if (g) g.items.push(t)
  })
  return groups.filter(g => g.items.length)
})

// gallery 文件名 → 中文名（从 html 提取或映射）
function galleryName(t) {
  const map = {
    cardnote: '卡片手账', cream: '奶油温和', datainfo: '数据看板', dianlan: '靛蓝商务',
    graphite: '石墨极简', heibaihui: '黑白灰', heikeji: '黑科技', hongbai: '红白经典',
    hupo: '琥珀暖调', jiaotang: '焦糖棕', lvkeji: '绿科技', magfeature: '杂志专题',
    meigui: '玫瑰粉', mistblue: '雾霾蓝', qingshiban: '青石板', rich_hongbai: '浓郁红白',
    rich_morandi: '浓郁莫兰迪', rich_terminal: '终端风', rich_zen: '浓郁禅意', tianlan: '天蓝',
    zise: '紫色优雅',
  }
  return map[t.id] || t.id
}

function sourceLabel(s) {
  return { formal: '正式', v1: '经典' }[s] || s
}

function colorSwatches(t) {
  const c = t.colors || {}
  const keys = ['主色调', '主色', '主色调浅', '主色浅', '标题色', '正文色', '辅色', '黄色高亮', '浅绿装饰']
  const out = []
  keys.forEach(k => {
    const v = c[k]
    if (v && !out.includes(v)) out.push(v)
  })
  if (!out.length && t.components.length) {
    const html = (t.components[0].variants && t.components[0].variants[0] && t.components[0].variants[0].html) || ''
    const m = html.match(/#[0-9a-fA-F]{6}/g)
    if (m) m.slice(0, 5).forEach(v => { if (!out.includes('#' + v.toLowerCase())) out.push('#' + v.toLowerCase()) })
  }
  return out.slice(0, 6)
}

function themePreviewHtml(t) {
  if (!t.components || !t.components.length) return ''
  // 用第 2 个组件（通常是引言卡/封面）做预览，更有辨识度
  const comp = t.components[1] || t.components[0]
  const html = (comp.variants && comp.variants[0] && comp.variants[0].html) || ''
  return html.slice(0, 800)
}

function moduleIcon(type) {
  return { hero: '🚩', callout: '💡', 'step-list': '🪜', faq: '❓', checklist: '✅', cta: '👉', verdict: '⚖️', 'stat-row': '📊', 'comparison-table': '🔀' }[type] || '📌'
}

// ===== 用主题新建文章：全局容器 + 核心组件拼接成骨架 =====
function buildThemeContent(t) {
  const comps = t.components || []
  if (!comps.length) return ''
  const firstHtml = (comps[0] && comps[0].variants && comps[0].variants[0] && comps[0].variants[0].html) || ''
  const container = firstHtml
  if (!container) return comps.map(c => (c.variants && c.variants[0] && c.variants[0].html) || '').join('\n')

  // 按名称语义挑核心组件：引言卡/封面、目录、章节标题、正文、结尾
  const pick = (keys) => comps.find(c => keys.some(k => c.name.includes(k)))
  const intro = pick(['引言', '封面', '头图', 'hero', '开头'])
  const toc = pick(['目录', '导读', '前言'])
  const title = pick(['章节标题', 'chapter-title', '标题'])
  const para = pick(['正文', 'paragraph', '段落'])
  const ending = pick(['签名', '结尾', 'footer', 'END', '互动', '行动'])

  const h = c => (c && c.variants && c.variants[0] && c.variants[0].html) || ''
  const core = []
  if (intro) core.push(h(intro))
  if (toc) core.push(h(toc))
  if (title) core.push(h(title))
  if (para) core.push(h(para))
  if (ending) core.push(h(ending))

  // 把核心组件塞进容器（容器通常以 </section> 结尾，组件放中间）
  const inner = core.join('\n\n')
  if (container.includes('<!-- 所有组件放在这里 -->')) {
    return container.replace('<!-- 所有组件放在这里 -->', inner)
  }
  // 没有占位注释：在 </section> 前插入
  const m = container.match(/^(<section[^>]*>)([\s\S]*)(<\/section>)$/)
  if (m) return m[1] + '\n' + inner + '\n' + m[3]
  return container + '\n' + inner
}

// ===== 用成品文章新建：整篇 HTML 拆成积木（避免整篇一个大黑盒） =====
function useGallery(t) {
  const busy = message.loading(`正在创建「${galleryName(t)}」...`, { duration: 0 })
  try {
    const blocks = splitHtmlToBlocks(t.fullHtml)
    const content = blocks.join('\n')
    awaitPost(content, galleryName(t)).then(r => {
      message.destroyAll()
      message.success(`已创建文章「${galleryName(t)}」（${blocks.length} 个积木）`)
      router.push({ path: '/', query: { open: r.id } })
    }).catch((e) => {
      message.destroyAll()
      message.error(describeApiError(e, '新建'))
    })
  } catch (e) {
    message.destroyAll()
    message.error('拆分失败: ' + e.message)
  }
}

async function awaitPost(content, title) {
  const r = await axios.post('/api/articles', { title, content })
  return r.data
}

async function useTheme(t) {
  const busy = message.loading(`正在用主题「${t.name}」新建文章...`, { duration: 0 })
  try {
    const content = buildThemeContent(t)
    const r = await axios.post('/api/articles', { title: t.name, content })
    message.destroyAll()
    message.success(`已创建文章「${t.name}」`)
    router.push({ path: '/', query: { open: r.data.id } })
  } catch (e) {
    message.destroyAll()
    message.error(describeApiError(e, '新建'))
  }
}

// ===== 用文章模板新建：完整渲染模块结构 =====
function buildTemplateContent(t) {
  const parts = []
  // 开头说明（注释，不显示）
  parts.push(`<!-- 文章模板：${t.name}（${t.desc}） -->`)

  // 1. 每个模块渲染成一个结构化占位区块
  t.modules.forEach((m, idx) => {
    const lines = m.content.split('\n').filter(l => l.trim())
    parts.push(renderModuleBlock(m.type, lines, idx))
  })

  // 2. 章节标题 + 正文占位
  t.sections.forEach((s, i) => {
    parts.push(`<section style="margin:28px 0 14px;padding:10px 0 10px 14px;border-left:4px solid #1a73e8;background:#f8faff;">
  <h2 style="margin:0;font-size:19px;color:#24292f;font-weight:700;line-height:1.5;">${esc(s)}</h2>
</section>
<section style="margin:12px 0;padding:16px;background:#fff;border:1px solid #eef1f4;border-radius:10px;">
  <p style="margin:0;font-size:15px;line-height:1.9;color:#57606a;">这里写「${esc(s)}」的正文内容（双击编辑）</p>
</section>`)
  })

  // 3. 结尾 CTA（模板没有 cta 模块时补一个通用引导）
  if (!t.modules.some(m => m.type === 'cta')) {
    parts.push(`<section style="margin:28px 0;padding:18px 20px;background:#f6f8fa;border-radius:12px;text-align:center;">
  <p style="margin:0 0 8px;font-size:15px;color:#24292f;font-weight:600;">如果这篇文章对你有帮助，欢迎点赞、在看、转发</p>
  <p style="margin:0;font-size:13px;color:#8c959f;">点击分享给需要的朋友</p>
</section>`)
  }

  return parts.join('\n')
}

// 渲染一个结构模块为占位区块（解析 YAML 行）
function renderModuleBlock(type, lines, idx) {
  const icon = moduleIcon(type)
  const labelMap = { hero: '开篇引导', callout: '核心观点', 'step-list': '步骤清单', faq: '常见问题', checklist: '执行清单', cta: '行动召唤', verdict: '先给结论', 'stat-row': '数据行', 'comparison-table': '对比表格' }
  const label = labelMap[type] || type

  let body = ''
  // 解析 yaml 行：key: value / - title: xxx
  const rows = lines.map(l => l.trim())
  if (type === 'hero') {
    const eyebrow = pickVal(rows, 'eyebrow')
    const title = pickVal(rows, 'title')
    const subtitle = pickVal(rows, 'subtitle')
    body = `<p style="font-size:11px;color:#1a73e8;font-weight:700;letter-spacing:2px;margin:0 0 6px;">${esc(eyebrow || '')}</p>
  <p style="font-size:22px;color:#24292f;font-weight:800;margin:0 0 8px;line-height:1.4;">${esc(title || '文章标题')}</p>
  <p style="font-size:13px;color:#8c959f;margin:0;">${esc(subtitle || '副标题')}</p>`
  } else if (type === 'step-list') {
    const steps = rows.filter(l => /^-\s*title/.test(l)).map(l => l.replace(/^-\s*title\s*[:：]\s*/, '').replace(/["“”]/g, ''))
    body = steps.map((s, i) => `
  <p style="margin:0 0 8px;font-size:15px;color:#24292f;font-weight:600;">${i + 1}. ${esc(s)}</p>
  <p style="margin:0 0 14px;font-size:13px;color:#8c959f;">步骤说明（双击编辑）</p>`).join('')
  } else if (type === 'faq') {
    const qs = rows.filter(l => /^-\s*q\s*[:：]/.test(l)).map(l => l.replace(/^-\s*q\s*[:：]\s*/, '').replace(/["“”]/g, ''))
    body = qs.map((q, i) => `
  <p style="margin:0 0 4px;font-size:14px;color:#24292f;font-weight:600;">Q${i + 1}：${esc(q)}</p>
  <p style="margin:0 0 12px;font-size:13px;color:#8c959f;">A：回答内容（双击编辑）</p>`).join('')
  } else if (type === 'checklist') {
    const items = rows.filter(l => /^-\s*["“]?[^:：]+["”]?$/.test(l)).map(l => l.replace(/^-\s*/, '').replace(/["“”]/g, ''))
    body = items.map(it => `
  <p style="margin:0 0 8px;font-size:14px;color:#24292f;">☑ ${esc(it)}</p>`).join('')
  } else if (type === 'cta') {
    const text = pickVal(rows, 'text')
    const action = pickVal(rows, 'action')
    body = `<p style="margin:0 0 8px;font-size:15px;color:#24292f;font-weight:600;">${esc(text || '如果这篇文章对你有帮助，欢迎分享')}</p>
  <p style="margin:0;font-size:13px;color:#1a73e8;font-weight:600;">👉 ${esc(action || '点击分享')}</p>`
  } else {
    // callout / verdict / stat-row / comparison-table：显示键值行
    body = rows.map(l => {
      const m = l.match(/^([^:：]+)\s*[:：]\s*(.+)$/)
      if (m) return `<p style="margin:0 0 6px;font-size:14px;color:#57606a;"><span style="color:#1a73e8;font-weight:600;">${esc(m[1])}：</span>${esc(m[2].replace(/["“”]/g, ''))}</p>`
      return `<p style="margin:0 0 6px;font-size:14px;color:#57606a;">${esc(l.replace(/["“”]/g, ''))}</p>`
    }).join('')
  }

  return `<section style="margin:14px 0;padding:18px 20px;background:#fafbfc;border:1px dashed #d0d7de;border-radius:12px;">
  <p style="margin:0 0 10px;font-size:11px;color:#8c959f;font-weight:700;letter-spacing:1px;">${icon} ${label.toUpperCase()} 模块（双击编辑内容）</p>
  ${body}
</section>`
}

function pickVal(rows, key) {
  const l = rows.find(r => r.startsWith(key + ':'))
  if (!l) return ''
  return l.slice(key.length + 1).replace(/["“”]/g, '').trim()
}

function esc(s) {
  return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

async function useTemplate(t) {
  const busy = message.loading(`正在用模板「${t.name}」新建文章...`, { duration: 0 })
  try {
    const content = buildTemplateContent(t)
    const r = await axios.post('/api/articles', { title: t.name, content })
    message.destroyAll()
    message.success(`已创建文章「${t.name}」`)
    router.push({ path: '/', query: { open: r.data.id } })
  } catch (e) {
    message.destroyAll()
    message.error(describeApiError(e, '新建'))
  }
}
</script>

<style scoped>
.tpl-lib { padding: 20px 28px; max-width: 1300px; margin: 0 auto; }
.tl-header { margin-bottom: 16px; }
.tl-header h2 { margin: 0 0 4px; font-size: 22px; color: #1a73e8; }
.tl-sub { font-size: 13px; color: #999; }
.tl-tabs { display: flex; gap: 8px; margin-bottom: 18px; }
.tl-tab {
  padding: 7px 18px; border: 1px solid #e0e0e0; border-radius: 8px; background: #fff;
  cursor: pointer; font-size: 14px; color: #555;
}
.tl-tab.active { background: #1a73e8; color: #fff; border-color: #1a73e8; }
.tl-group { margin-bottom: 26px; }
.tl-group-title { font-size: 15px; font-weight: 600; color: #333; margin-bottom: 10px; }
.tl-group-count { font-size: 12px; color: #999; font-weight: 400; margin-left: 6px; }
.tl-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 14px; }
.tl-grid-tpl { grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); }
.tl-card {
  border: 1px solid #e8e8e8; border-radius: 12px; overflow: hidden; background: #fff;
  cursor: pointer; transition: all 0.15s; position: relative;
}
.tl-card:hover { border-color: #1a73e8; box-shadow: 0 4px 16px rgba(26,115,232,0.12); transform: translateY(-2px); }
.tl-card-preview { height: 170px; overflow: hidden; background: #fff; position: relative; }
.tl-preview-html { transform: scale(0.32); transform-origin: top left; width: 640px; pointer-events: none; }
.tl-mask { position: absolute; inset: 0; background: linear-gradient(to bottom, transparent 60%, rgba(255,255,255,0.85)); }
.tl-swatches { position: absolute; top: 6px; left: 6px; display: flex; gap: 3px; z-index: 2; }
.tl-swatch { width: 14px; height: 14px; border-radius: 4px; border: 1px solid rgba(0,0,0,0.08); }
.tl-no-color { font-size: 10px; color: #bbb; background: rgba(255,255,255,0.85); padding: 2px 6px; border-radius: 4px; }
.tl-card-info { padding: 10px 12px 8px; }
.tl-card-name { font-size: 14px; font-weight: 600; color: #333; margin-bottom: 2px; }
.tl-card-meta { font-size: 11px; color: #999; }
.tl-use {
  position: absolute; top: 8px; right: 8px; background: rgba(26,115,232,0.94); color: #fff;
  font-size: 11px; padding: 4px 10px; border-radius: 6px; opacity: 0; transition: opacity 0.15s; z-index: 3;
}
.tl-card:hover .tl-use { opacity: 1; }
.tl-del {
  position: absolute; top: 8px; left: 8px; background: rgba(255,255,255,0.92); color: #999;
  font-size: 12px; width: 24px; height: 24px; line-height: 24px; text-align: center;
  border-radius: 6px; cursor: pointer; opacity: 0; transition: all 0.15s; z-index: 3;
}
.tl-card:hover .tl-del { opacity: 1; }
.tl-del:hover { background: #fde8e8; color: #d93025; }
.tl-card-tpl { padding-bottom: 10px; }
.tl-modules { padding: 0 12px; display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 8px; }
.tl-module { font-size: 10px; background: #f0f6ff; color: #1a73e8; padding: 2px 7px; border-radius: 4px; }
.tl-sections { padding: 0 12px; display: flex; flex-wrap: wrap; gap: 4px; }
.tl-section { font-size: 10px; background: #f6f8fa; color: #57606a; padding: 2px 7px; border-radius: 4px; }

/* ===== 链接转模板/组件 ===== */
.tl-import-box { background: #f8faff; border: 1px solid #dbe4ff; border-radius: 12px; padding: 18px 20px; margin-bottom: 16px; }
.tl-import-title { font-size: 15px; font-weight: 600; color: #1a73e8; margin-bottom: 6px; }
.tl-import-desc { font-size: 12px; color: #888; margin-bottom: 12px; line-height: 1.7; }
.tl-import-row { display: flex; gap: 8px; }
.tl-import-input {
  flex: 1; padding: 9px 14px; border: 1px solid #d0d7de; border-radius: 8px;
  font-size: 14px; outline: none; min-width: 0;
}
.tl-import-input:focus { border-color: #1a73e8; box-shadow: 0 0 0 2px rgba(26,115,232,0.1); }
.tl-import-btn {
  padding: 8px 16px; background: #1a73e8; color: #fff; border: 0; border-radius: 8px;
  font-size: 13px; cursor: pointer; white-space: nowrap;
}
.tl-import-btn:disabled { background: #a8c7f5; cursor: wait; }
.tl-import-err { color: #d93025; font-size: 13px; margin-top: 8px; }
.tl-import-result { margin-top: 6px; }
.tl-result-head { background: #fff; border: 1px solid #e8e8e8; border-radius: 12px; padding: 14px 18px; margin-bottom: 14px; }
.tl-result-title { font-size: 16px; font-weight: 700; color: #333; margin-bottom: 4px; }
.tl-result-meta { font-size: 12px; color: #999; margin-bottom: 10px; }
.tl-result-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.tl-saved-msg { color: #188038; font-size: 13px; margin: 8px 0; }
.tl-result-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.tl-result-col { background: #fff; border: 1px solid #e8e8e8; border-radius: 12px; padding: 12px; min-height: 200px; }
.tl-col-title { font-size: 13px; font-weight: 600; color: #555; margin-bottom: 10px; }
.tl-col-preview { max-height: 400px; overflow-y: auto; border: 1px solid #f0f0f0; border-radius: 8px; padding: 10px; background: #fafbfc; }
.tl-col-preview section { max-width: 100% !important; }
.tl-col-preview img { max-width: 100%; height: auto; }
.tl-tpl-frame { width: 100%; height: 420px; border: 1px solid #eee; border-radius: 8px; background: #fff; }
.tl-col-link { float: right; font-size: 11px; color: #1a73e8; background: none; border: 1px solid #cfe0ff; border-radius: 6px; padding: 2px 8px; cursor: pointer; }
.tl-comp-actions { display: flex; align-items: center; gap: 10px; margin-top: 12px; }
.tl-comp-info { flex: 1; font-size: 12px; color: #999; }
.tl-btn-ghost { background: #fff; color: #555; border: 1px solid #d0d7de; }
.tl-comp-preview { font-size: 11px; color: #1a73e8; font-weight: 600; white-space: nowrap; }
.tl-batch-btn { margin-left: 8px; font-size: 11px; color: #1a73e8; background: #f0f6ff; border: 1px solid #cfe0ff; border-radius: 6px; padding: 2px 8px; cursor: pointer; }
.tl-batch-btn-sm { margin-left: 6px; }
.tl-batch-info { margin-left: 6px; font-size: 11px; color: #666; }
.tl-batch-mini { font-size: 11px; color: #1a73e8; background: none; border: 1px solid #d0d7de; border-radius: 4px; padding: 1px 6px; margin-left: 4px; cursor: pointer; }
.tl-batch-del { color: #d93025; border-color: #f0c0c0; }
.tl-batch-del:disabled { opacity: 0.4; cursor: not-allowed; }
.tl-batch-selected { border-color: #1a73e8 !important; box-shadow: 0 0 0 2px rgba(26,115,232,0.15) !important; }
/* 学习库卡片 */
.tl-learn-card {
  background: #fff; border: 1px solid #e0e0e0; border-radius: 10px;
  padding: 10px 12px; margin-bottom: 8px; cursor: pointer; position: relative;
}
.tl-learn-card:hover { border-color: #1a73e8; }
.tl-learn-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.tl-learn-cat { background: #e8f0fe; color: #1a73e8; border-radius: 4px; padding: 1px 8px; font-size: 12px; font-weight: 600; }
.tl-learn-name { font-weight: 600; font-size: 13px; }
.tl-learn-src { color: #999; font-size: 11px; max-width: 300px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tl-learn-time { margin-left: auto; color: #bbb; font-size: 11px; }
.tl-learn-detail { border-top: 1px dashed #e0e0e0; margin-top: 8px; padding-top: 8px; font-size: 12px; color: #444; }
.tl-learn-row { margin-bottom: 4px; line-height: 1.6; }
.tl-learn-row b { color: #888; margin-right: 6px; }
.tl-learn-example { background: #fafafa; border-left: 3px solid #1a73e8; padding: 4px 8px; display: block; color: #555; }
.tl-learn-del { position: absolute; top: 8px; right: 8px; cursor: pointer; opacity: 0.5; }
.tl-learn-del:hover { opacity: 1; }
.tl-learn-edit { font-size: 12px; padding: 2px 6px; border: 1px solid #1a73e8; border-radius: 4px; width: 120px; }
.tl-empty-hint { color: #999; font-size: 13px; padding: 24px 0; text-align: center; }
.tl-check { position: absolute; top: 6px; left: 6px; z-index: 4; font-size: 14px; background: rgba(255,255,255,0.9); border-radius: 4px; padding: 1px 3px; }
.tl-comp-list { max-height: 400px; overflow-y: auto; display: flex; flex-direction: column; gap: 4px; }
.tl-comp-item {
  display: flex; align-items: center; gap: 8px; padding: 7px 10px; border: 1px solid #eee;
  border-radius: 8px; cursor: pointer; transition: all 0.12s;
}
.tl-comp-item:hover { border-color: #1a73e8; background: #f0f6ff; }
.tl-comp-name { flex: 1; font-size: 12px; color: #333; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tl-comp-size { font-size: 10px; color: #aaa; }
.tl-comp-save { font-size: 11px; color: #1a73e8; font-weight: 600; }
@media (max-width: 900px) { .tl-result-grid { grid-template-columns: 1fr; } }
</style>
