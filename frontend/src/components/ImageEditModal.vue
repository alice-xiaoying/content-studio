<template>
  <n-modal v-model:show="show" title="✏️ 编辑图片（MiniPaint）" style="width: 1000px; max-width: 96vw;" preset="card" :mask-closable="false" @after-leave="cleanup">
    <div style="display: flex; gap: 12px; height: 600px;">
      <!-- MiniPaint 编辑器 -->
      <div style="flex: 1; border: 1px solid #e0e0e0; border-radius: 8px; overflow: hidden; background: #f0f0f0; min-width: 0;">
        <iframe :key="iframeKey" ref="iframeRef" src="/minipaint/?lang=zh" style="width: 100%; height: 100%; border: none;"></iframe>
      </div>

      <!-- 右侧：实时预览 + 操作 -->
      <div style="width: 240px; flex-shrink: 0; display: flex; flex-direction: column; gap: 10px;">
        <div>
          <div style="font-size: 12px; color: #999; margin-bottom: 4px;">处理效果（实时，文章宽度等比例）</div>
          <div style="background: #fff; border: 1px solid #e0e0e0; border-radius: 8px; padding: 8px; text-align: center;">
            <img :src="previewSrc || imgUrl" style="max-width: 100%; max-height: 220px; display: block; margin: 0 auto;" />
          </div>
        </div>
        <div>
          <div style="font-size: 12px; color: #999; margin-bottom: 4px;">原图</div>
          <div style="background: #fff; border: 1px solid #e0e0e0; border-radius: 8px; padding: 8px; text-align: center;">
            <img :src="imgUrl" style="max-width: 100%; max-height: 120px; display: block; margin: 0 auto;" />
          </div>
        </div>
        <div style="margin-top: auto; display: flex; flex-direction: column; gap: 6px;">
          <n-button type="primary" block :loading="applying" @click="apply">✅ 应用到文章</n-button>
          <n-button block @click="close">完成</n-button>
        </div>
        <div style="font-size: 11px; color: #aaa; line-height: 1.6;">
          编辑后点「应用到文章」实时更新文章里的图片；可反复调整、多次应用。
        </div>
      </div>
    </div>
  </n-modal>
</template>

<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import axios from 'axios'
import { useMessage } from 'naive-ui'

const props = defineProps({
  visible: { type: Boolean, default: false },
  imgUrl: { type: String, default: '' },
})
const emit = defineEmits(['update:visible', 'applied'])

const message = useMessage()
const iframeRef = ref(null)
const iframeKey = ref(0)
const previewSrc = ref('')
const applying = ref(false)
let pollTimer = null

const show = computed({
  get: () => props.visible,
  set: (v) => emit('update:visible', v),
})

function getWin() { return iframeRef.value?.contentWindow }

function waitLayers(callback, tries = 0) {
  const win = getWin()
  if (win && win.Layers) { callback(win); return }
  if (tries > 80) { message.warning('编辑器加载超时'); return }
  setTimeout(() => waitLayers(callback, tries + 1), 250)
}

function loadImage() {
  if (!props.imgUrl) return
  previewSrc.value = ''
  // C1（休整批C，F1 前端版）：不再写死 8000 —— 用页面同源（location.origin），
  // 后端换 8010/发布包换端口都不用改代码。相对路径 + 同源 = canvas 可用、crossOrigin 不失效。
  const url = props.imgUrl.startsWith('http') ? props.imgUrl : location.origin + '/' + String(props.imgUrl).replace(/^\/+/, '')
  const img = new Image()
  img.crossOrigin = 'anonymous'
  img.onload = () => {
    waitLayers((win) => {
      win.Layers.insert({
        name: 'image', type: 'image', data: img,
        width: img.naturalWidth || img.width,
        height: img.naturalHeight || img.height,
        width_original: img.naturalWidth || img.width,
        height_original: img.naturalHeight || img.height,
      })
      message.success('图片已载入编辑器')
      refreshPreview()
      startPoll()
    })
  }
  img.onerror = () => message.error('图片加载失败')
  img.src = url
}

// 实时预览：定时把 MiniPaint 画布导出到右侧预览图
function refreshPreview() {
  const win = getWin()
  if (!win || !win.Layers) return
  try {
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d')
    const dim = win.Layers.get_dimensions()
    if (!dim || !dim.width || !dim.height) return
    canvas.width = dim.width
    canvas.height = dim.height
    win.Layers.convert_layers_to_canvas(ctx)
    previewSrc.value = canvas.toDataURL('image/jpeg', 0.8)
  } catch {}
}
function startPoll() {
  stopPoll()
  pollTimer = setInterval(refreshPreview, 1200)
}
function stopPoll() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
}

async function apply() {
  const win = getWin()
  if (!win || !win.Layers) { message.warning('编辑器未就绪'); return }
  applying.value = true
  try {
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d')
    const dim = win.Layers.get_dimensions()
    canvas.width = dim.width
    canvas.height = dim.height
    win.Layers.convert_layers_to_canvas(ctx)
    const blob = await new Promise(r => canvas.toBlob(r, 'image/png'))
    if (!blob) throw new Error('导出失败')
    const form = new FormData()
    form.append('file', blob, 'edited_' + Date.now() + '.png')
    form.append('tags', '编辑后')
    const res = await axios.post('/api/images/upload', form)
    emit('applied', res.data.url)
    message.success('已应用到文章')
  } catch (e) {
    message.error('应用失败')
  } finally {
    applying.value = false
  }
}

function close() {
  emit('update:visible', false)
}

function cleanup() {
  stopPoll()
  previewSrc.value = ''
}

watch(() => props.visible, (v) => {
  if (v) {
    iframeKey.value++ // 每次打开重新挂载 iframe，保证干净状态
    nextTick(loadImage)
  } else {
    stopPoll()
  }
})
</script>
