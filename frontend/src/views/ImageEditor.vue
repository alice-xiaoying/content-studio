<template>
  <div style="padding: 16px; max-width: 1400px; margin: 0 auto; height: calc(100vh - 88px); display: flex; flex-direction: column;">
    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; flex-wrap: wrap; gap: 6px;">
      <div style="display: flex; gap: 6px; align-items: center;">
        <n-button size="small" @click="openLocalFile">打开本地</n-button>
        <n-select v-model:value="galleryImageId" :options="galleryOptions" placeholder="从图库打开" style="width: 200px;" size="small" filterable @update:value="loadFromGallery" />
        <n-button size="small" @click="saveToGallery" :loading="saving">保存到图库</n-button>
        <n-button size="small" @click="downloadResult">下载</n-button>
      </div>
      <div style="font-size: 13px; color: #888;">
        <n-tag size="tiny" type="info">缩放清晰度增强 | imageSmoothingQuality=high</n-tag>
      </div>
    </div>

    <div style="flex: 1; border-radius: 8px; overflow: hidden; border: 1px solid #e0e0e0; background: #f0f0f0;">
      <iframe
        ref="iframeRef"
        src="/minipaint/?lang=zh"
        style="width: 100%; height: 100%; border: none;"
        @load="onIframeLoad"
      />
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useMessage } from 'naive-ui'
import { useRoute } from 'vue-router'
import axios from 'axios'

const message = useMessage()
const route = useRoute()
const iframeRef = ref(null)

const galleryImageId = ref(null)
const galleryOptions = ref([])
const saving = ref(false)
const iframeReady = ref(false)
let pendingImage = null

function onIframeLoad() {
  iframeReady.value = true
  if (pendingImage) {
    const img = pendingImage; pendingImage = null
    loadIntoMiniPaint(img)
  }
}

function getWin() { return iframeRef.value?.contentWindow }

function waitLayers(callback, tries = 0) {
  const win = getWin()
  if (win && win.Layers) { callback(win); return }
  if (tries > 60) { message.warning('编辑器加载超时'); return }
  setTimeout(() => waitLayers(callback, tries + 1), 300)
}

function loadIntoMiniPaint(imgEl) {
  waitLayers((win) => {
    const name = imgEl.src.split('/').pop() || 'image'
    win.Layers.insert({
      name: name, type: 'image', data: imgEl,
      width: imgEl.naturalWidth || imgEl.width,
      height: imgEl.naturalHeight || imgEl.height,
      width_original: imgEl.naturalWidth || imgEl.width,
      height_original: imgEl.naturalHeight || imgEl.height,
    })
    message.success('图片已加载')
  })
}

function openLocalFile() {
  const input = document.createElement('input')
  input.type = 'file'; input.accept = 'image/*'
  input.onchange = (e) => {
    const file = e.target.files[0]; if (!file) return
    const reader = new FileReader()
    reader.onload = (ev) => {
      const img = new Image()
      img.onload = () => loadIntoMiniPaint(img)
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
    // C1（休整批C，F1 前端版）：原来硬编码 http://localhost:8000/ —— 后端实际在 8010 时整个编辑器取不到图。
    // 前后端同源，直接用根相对路径（canvas/img 同源解析即可，还能保住 crossOrigin=anonymous）
    const url = '/' + String(r.data.filepath || '').replace(/\\/g, '/').replace(/^\/+/, '')
    const img = new Image(); img.crossOrigin = 'anonymous'
    img.onload = () => loadIntoMiniPaint(img)
    img.onerror = () => message.error('加载失败')
    img.src = url
  } catch { message.error('从图库加载失败') }
}

async function saveToGallery() {
  saving.value = true
  try {
    const win = getWin()
    if (!win || !win.Layers) { message.warning('编辑器未就绪'); return }

    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d')
    const dim = win.Layers.get_dimensions()
    canvas.width = dim.width; canvas.height = dim.height
    win.Layers.convert_layers_to_canvas(ctx)

    const blob = await new Promise(r => canvas.toBlob(r, 'image/png'))
    if (!blob) throw new Error('导出失败')

    const form = new FormData()
    form.append('file', blob, 'edited_' + Date.now() + '.png')
    form.append('tags', '编辑后')
    await axios.post('/api/images/upload', form)
    message.success('已保存到图库')
  } catch (e) {
    message.error('保存失败')
  } finally { saving.value = false }
}

function downloadResult() {
  const win = getWin()
  if (!win || !win.Layers) { message.warning('编辑器未就绪'); return }
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  const dim = win.Layers.get_dimensions()
  canvas.width = dim.width; canvas.height = dim.height
  win.Layers.convert_layers_to_canvas(ctx)
  const link = document.createElement('a')
  link.download = 'edited_' + Date.now() + '.png'
  link.href = canvas.toDataURL('image/png')
  link.click()
}

onMounted(async () => {
  try {
    const r = await axios.get('/api/images')
    galleryOptions.value = r.data.map(i => ({ label: i.original_name || i.filename, value: i.id }))
  } catch { /* */ }
  const imgId = route.query?.imageId
  if (imgId) { galleryImageId.value = parseInt(imgId); loadFromGallery(galleryImageId.value) }
})
</script>
