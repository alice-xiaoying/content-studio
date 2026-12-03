<template>
  <div class="ie" :class="{ 'ie--embedded': embedded }">
    <!-- 工具条：返回 / 打开 / 保存（覆盖 or 另存）/ 下载 -->
    <div class="ie-bar">
      <div class="ie-left">
        <button v-if="embedded" class="ie-btn ie-btn-back" @click="emit('back')">
          ← 返回图库
        </button>
        <button class="ie-btn" @click="openLocalFile">打开本地</button>
        <!-- B（2026-11-02）：原来这里是个 <select> 把几百张图的文件名排成一列，等于"选不了"。
             现在改成按钮 → 展开左侧缩略图带（可搜索、可收起）。 -->
        <button class="ie-btn" :class="{ 'ie-btn-on': pickerOpen }" @click="togglePicker" title="在左侧缩略图带里选图（可搜索，点一张直接载入）">
          🖼 从图库选择
        </button>
      </div>

      <div class="ie-right">
        <span v-if="originName" class="ie-origin" :title="originName">当前：{{ originName }}</span>
        <button class="ie-btn" @click="downloadResult">下载</button>
        <button
          v-if="canOverwrite"
          class="ie-btn ie-btn-primary"
          :disabled="saving"
          @click="save(true)"
          :title="'用编辑结果覆盖这张图（路径不变，文章里的引用会跟着更新）'"
        >{{ saving ? '保存中…' : '覆盖原图' }}</button>
        <button class="ie-btn" :disabled="saving" @click="save(false)">
          {{ saving ? '保存中…' : '另存为新图' }}
        </button>
      </div>
    </div>

    <div class="ie-hint">
      编辑器来自 miniPaint（同源内嵌）。画完点「覆盖原图」就地更新，或「另存为新图」保留一份。
      <b>没有改动时不会让你白存一张。</b>
    </div>

    <div class="ie-body">
      <!-- 左侧：图库缩略图带（180px，可收起；点一张直接载入） -->
      <aside v-if="pickerOpen" class="ie-picker">
        <div class="ie-picker-head">
          <input v-model="pickerQ" class="ie-search" type="search" placeholder="搜索名称 / 标签" />
          <button class="ie-picker-x" @click="pickerOpen = false" title="收起（把宽度让给画布）">‹</button>
        </div>
        <div class="ie-picker-list">
          <button
            v-for="g in filteredGallery"
            :key="g.id"
            class="ie-thumb"
            :class="{ active: g.id === galleryImageId }"
            :title="g.name"
            @click="pickFromStrip(g.id)"
          >
            <img :src="g.thumb" loading="lazy" :alt="g.name" />
            <span class="ie-thumb-name">{{ g.name }}</span>
          </button>
          <div v-if="!filteredGallery.length" class="ie-thumb-empty">
            {{ galleryItems.length ? '没有匹配的图片' : '图库还没有图片' }}
          </div>
        </div>
        <div class="ie-picker-foot">共 {{ filteredGallery.length }} 张</div>
      </aside>

      <div class="ie-stage">
      <iframe
        ref="iframeRef"
        src="/minipaint/?lang=zh"
        class="ie-frame"
        @load="onIframeLoad"
      />
      </div>
    </div>
  </div>
</template>

<script setup>
/**
 * 图片编辑（miniPaint 内嵌）
 *
 * 这一版按用户反馈改了三处：
 *  ① 不再是一个"只能保存、退不出去"的孤立页 → 嵌进图库当第二个页签，顶部有「返回图库」；
 *  ② 没改动时不保存（原来点了就多一张一模一样的图）；
 *  ③ 保存分两种：覆盖原图（路径不变，文章引用跟着更新）/ 另存为新图。
 */
import { ref, computed, watch, onMounted, nextTick } from 'vue'
import { useMessage } from 'naive-ui'
import axios from 'axios'

const message = useMessage()

const props = defineProps({
  imageId: { type: [Number, String], default: null },
  embedded: { type: Boolean, default: false },
})
const emit = defineEmits(['back', 'saved'])

const iframeRef = ref(null)
const galleryImageId = ref(null)
const galleryOptions = ref([])
// ===== B（2026-11-02）：左侧缩略图带 =====
// 原来是一个 <select>，把图库几百张的文件名排成一列 —— 没缩略图、没法搜，等于选不了。
// 现在：左侧 180px 缩略图带（可收起 / 可搜索 / 点一张直接载入），并记住上次选的那张。
const galleryItems = ref([])      // { id, name, thumb, tags }
const pickerOpen = ref(false)
const pickerQ = ref('')
const LAST_IMAGE_KEY = 'cs_ie_last_image'
const filteredGallery = computed(() => {
  const q = pickerQ.value.trim().toLowerCase()
  if (!q) return galleryItems.value
  return galleryItems.value.filter((g) => (g.name + ' ' + (g.tags || '')).toLowerCase().includes(q))
})
function togglePicker() {
  pickerOpen.value = !pickerOpen.value
  if (pickerOpen.value) nextTick(() => {
    const el = document.querySelector('.ie-search')
    if (el) el.focus()
  })
}
async function pickFromStrip(id) {
  galleryImageId.value = id
  await loadFromGallery(id)
}
const saving = ref(false)
const iframeReady = ref(false)
const originName = ref('')
const originPath = ref('')

let pendingImage = null
// 有没有真的动过：只要在 iframe 里点过/按过键就算（宁可多算，也别让没改动的人白存一张）
let dirty = false

const canOverwrite = computed(() => !!galleryImageId.value && !!originPath.value)

function getWin() { return iframeRef.value?.contentWindow }

function waitLayers(callback, tries = 0) {
  const win = getWin()
  if (win && win.Layers) { callback(win); return }
  if (tries > 80) { console.warn('[image-editor] miniPaint 加载超时'); return }
  setTimeout(() => waitLayers(callback, tries + 1), 250)
}

/** 挂"改动"探针：同源 iframe，直接听内部事件 */
function markClean() { dirty = false }
function bindDirtyProbe() {
  const win = getWin()
  const doc = win && win.document
  if (!doc || doc.__ieProbeBound) return
  doc.__ieProbeBound = true
  const mark = () => { dirty = true }
  doc.addEventListener('pointerdown', mark, true)
  doc.addEventListener('keydown', mark, true)
  doc.addEventListener('wheel', mark, true)
}

function onIframeLoad() {
  iframeReady.value = true
  bindDirtyProbe()
  const win = getWin()
  if (win && win.Layers) {
    if (pendingImage) { const img = pendingImage; pendingImage = null; loadIntoMiniPaint(img) }
  } else {
    // 图层系统是异步初始化的，等它就绪再挂探针
    waitLayers(() => { bindDirtyProbe(); if (pendingImage) { const img = pendingImage; pendingImage = null; loadIntoMiniPaint(img) } })
  }
}

function loadIntoMiniPaint(imgEl) {
  waitLayers((win) => {
    const name = (imgEl.src || '').split('/').pop() || 'image'
    win.Layers.insert({
      name: name, type: 'image', data: imgEl,
      width: imgEl.naturalWidth || imgEl.width,
      height: imgEl.naturalHeight || imgEl.height,
      width_original: imgEl.naturalWidth || imgEl.width,
      height_original: imgEl.naturalHeight || imgEl.height,
    })
    markClean()
  })
}

/** 从 dataURL / 本地文件载入 */
function openLocalFile() {
  const input = document.createElement('input')
  input.type = 'file'; input.accept = 'image/*'
  input.onchange = (e) => {
    const file = e.target.files[0]; if (!file) return
    const reader = new FileReader()
    reader.onload = (ev) => {
      const img = new Image()
      img.onload = () => {
        originName.value = file.name
        originPath.value = ''
        galleryImageId.value = null
        loadIntoMiniPaint(img)
      }
      img.src = ev.target.result
    }
    reader.readAsDataURL(file)
  }
  input.click()
}

async function loadFromGallery(id) {
  if (!id) return
  try {
    const r = await axios.get('/api/images/' + id)
    const d = r.data
    // 后端在 8010 时绝对不能硬编码 8000；同源相对路径还能保住 crossOrigin=anonymous
    const url = '/' + String(d.filepath || '').replace(/\\/g, '/').replace(/^\/+/, '')
    const img = new Image(); img.crossOrigin = 'anonymous'
    img.onload = () => {
      originName.value = d.original_name || d.filename || ''
      originPath.value = d.filepath || ''
      loadIntoMiniPaint(img)
      // 记住这张（下次进编辑页默认带它）
      try { localStorage.setItem(LAST_IMAGE_KEY, String(id)) } catch {}
    }
    img.onerror = () => console.error('[image-editor] 图片加载失败:', url)
    img.src = url
  } catch (e) {
    console.error('[image-editor] 从图库加载失败:', e)
  }
}

/** 导出当前画布 blob（mime 跟随原图扩展名，别把 jpg 存成 png） */
async function exportBlob() {
  const win = getWin()
  if (!win || !win.Layers) throw new Error('编辑器还没有就绪')
  const dim = win.Layers.get_dimensions()
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, dim.width)
  canvas.height = Math.max(1, dim.height)
  const ctx = canvas.getContext('2d')
  win.Layers.convert_layers_to_canvas(ctx)

  const ext = (originPath.value.split('.').pop() || 'png').toLowerCase()
  const mime = ext === 'jpg' || ext === 'jpeg' ? 'image/jpeg'
    : ext === 'webp' ? 'image/webp'
      : 'image/png'
  const blob = await new Promise((res) => canvas.toBlob(res, mime, mime === 'image/jpeg' ? 0.92 : undefined))
  if (!blob) throw new Error('导出图片失败')
  return { blob, ext: mime === 'image/jpeg' ? 'jpg' : (mime === 'image/webp' ? 'webp' : 'png') }
}

/**
 * 保存
 * @param {boolean} overwrite true=覆盖原图（路径不变）/ false=另存为新图
 */
async function save(overwrite) {
  if (!iframeReady.value) { message.warning('编辑器还在加载，请稍候'); return }
  if (!dirty) {
    message.info('没有检测到改动，不需要保存')
    return
  }
  saving.value = true
  try {
    const { blob, ext } = await exportBlob()
    const form = new FormData()
    form.append('file', blob, `edited_${Date.now()}.${ext}`)

    if (overwrite && canOverwrite.value) {
      await axios.put(`/api/images/${galleryImageId.value}/content`, form)
      message.success(`已覆盖原图：${originName.value || '这张图'}`)
    } else {
      form.append('tags', '编辑后')
      await axios.post('/api/images/upload', form)
      message.success('已另存为新图（图库里多一张）')
    }
    markClean()
    emit('saved')
  } catch (e) {
    const msg = e?.response?.data?.detail || e?.message || '未知错误'
    message.error(`保存失败：${msg}`)
  } finally {
    saving.value = false
  }
}

function downloadResult() {
  const win = getWin()
  if (!win || !win.Layers) { message.warning('编辑器还没有就绪'); return }
  const dim = win.Layers.get_dimensions()
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, dim.width); canvas.height = Math.max(1, dim.height)
  win.Layers.convert_layers_to_canvas(canvas.getContext('2d'))
  const link = document.createElement('a')
  link.download = `edited_${Date.now()}.png`
  link.href = canvas.toDataURL('image/png')
  link.click()
}

async function reloadOptions() {
  try {
    const r = await axios.get('/api/images')
    const list = Array.isArray(r.data) ? r.data : []
    galleryOptions.value = list.map((i) => ({ label: i.original_name || i.filename, value: i.id }))
    galleryItems.value = list.map((i) => {
      const p = String(i.thumbnail_path || i.filepath || '').replace(/\\/g, '/').replace(/^\/+/, '')
      const tags = Array.isArray(i.tags) ? i.tags.map((t) => (t && t.name) || t).join(' ') : (i.tags || '')
      return { id: i.id, name: i.original_name || i.filename || ('#' + i.id), thumb: '/' + p, tags }
    })
  } catch { /* 列表拉不到不影响编辑 */ }
}

watch(() => props.imageId, (v) => {
  if (v) { galleryImageId.value = Number(v); loadFromGallery(galleryImageId.value) }
}, { immediate: true })

onMounted(async () => {
  await reloadOptions()
  // 「记住上次选的那张」：没有指定 imageId 时，进来就带上次那张（省得每次重新找）
  if (!props.imageId) {
    try {
      const last = localStorage.getItem(LAST_IMAGE_KEY)
      if (last && galleryItems.value.some((g) => String(g.id) === String(last))) {
        galleryImageId.value = Number(last)
        loadFromGallery(galleryImageId.value)
      }
    } catch {}
  }
})
defineExpose({ reloadOptions })
</script>

<style scoped>
.ie { display: flex; flex-direction: column; height: 100%; min-height: 0; }
.ie--embedded { height: calc(100vh - 190px); }
.ie-bar {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  flex-wrap: wrap; padding: 8px 0 6px;
}
.ie-left, .ie-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.ie-btn {
  height: 30px; padding: 0 12px; border-radius: 7px; border: 1px solid #dcdfe6;
  background: #fff; color: #333; font-size: 12.5px; cursor: pointer;
}
.ie-btn:hover { border-color: #b7d0f8; color: #1a73e8; }
.ie-btn:disabled { opacity: 0.55; cursor: default; }
.ie-btn-primary { background: #1a73e8; border-color: #1a73e8; color: #fff; }
.ie-btn-primary:hover { background: #1967d2; color: #fff; }
.ie-btn-back { border-color: #d7dbe3; }
.ie-select {
  height: 30px; max-width: 220px; border-radius: 7px; border: 1px solid #dcdfe6;
  background: #fff; font-size: 12.5px; padding: 0 8px; color: #333;
}
.ie-origin {
  max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  font-size: 12px; color: #888;
}
.ie-hint { font-size: 11.5px; color: #999; padding-bottom: 8px; }
/* B：左侧缩略图带（180px，可收起） */
.ie-body { flex: 1; min-height: 0; display: flex; gap: 8px; }
.ie-picker {
  width: 180px; flex-shrink: 0; display: flex; flex-direction: column; min-height: 0;
  border: 1px solid #e0e0e0; border-radius: 8px; background: #fafbfd; overflow: hidden;
}
.ie-picker-head { display: flex; align-items: center; gap: 4px; padding: 6px; border-bottom: 1px solid #eef0f3; }
.ie-search {
  flex: 1; min-width: 0; height: 26px; border-radius: 6px; border: 1px solid #dcdfe6;
  background: #fff; font-size: 12px; padding: 0 8px; color: #333;
}
.ie-picker-x {
  width: 22px; height: 26px; flex-shrink: 0; border-radius: 6px; border: 1px solid #dcdfe6;
  background: #fff; color: #666; cursor: pointer; font-size: 13px; line-height: 1;
}
.ie-picker-x:hover { border-color: #b7d0f8; color: #1a73e8; }
.ie-picker-list { flex: 1; min-height: 0; overflow-y: auto; padding: 6px; display: flex; flex-direction: column; gap: 6px; }
.ie-thumb {
  display: flex; flex-direction: column; gap: 3px; padding: 4px; border-radius: 7px;
  border: 1px solid #e6e8ec; background: #fff; cursor: pointer; text-align: left;
}
.ie-thumb:hover { border-color: #b7d0f8; }
.ie-thumb.active { border-color: #1a73e8; box-shadow: 0 0 0 1px #1a73e8 inset; }
.ie-thumb img { width: 100%; height: 78px; object-fit: cover; border-radius: 4px; display: block; background: #f2f4f7; }
.ie-thumb-name {
  font-size: 10.5px; color: #666; overflow: hidden; text-overflow: ellipsis;
  white-space: nowrap; line-height: 1.3;
}
.ie-thumb-empty { font-size: 11px; color: #a8b0bd; text-align: center; padding: 14px 6px; line-height: 1.6; }
.ie-picker-foot { padding: 4px 8px; border-top: 1px solid #eef0f3; font-size: 10.5px; color: #b0b6bf; }
.ie-btn-on { border-color: #1a73e8; color: #1a73e8; background: #eef4ff; }
.ie-stage {
  flex: 1; min-height: 0; border-radius: 8px; overflow: hidden;
  border: 1px solid #e0e0e0; background: #f0f0f0;
}
.ie-frame { width: 100%; height: 100%; border: none; display: block; }
</style>
