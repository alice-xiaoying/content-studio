<template>
  <div style="padding: 20px; max-width: 800px; margin: 0 auto;">
    <h2>AI 生成</h2>

    <n-alert v-if="methodAllDisabled" type="warning" :show-icon="false" style="margin-bottom: 14px;">
      当前没有可用的生图方式：本地 ComfyUI 未运行，且尚未配置云端生图。
      请到「设置 → 云端AI模型」添加<b>硅基流动（生图）</b>模型并绑定到「云端生图」，或启动本地 ComfyUI。
    </n-alert>

    <!-- 模式切换: 文生图 / 图生图 -->
    <n-tabs v-model:value="activeTab" type="line" animated>
      <n-tab-pane name="txt2img" tab="文生图">
        <n-card title="AI 生成图片" style="margin-bottom: 20px;">
          <n-form>
            <n-form-item label="图片描述">
              <n-input v-model:value="imagePrompt" type="textarea" :rows="3"
                placeholder="描述想要的图片，如：红色教育主题海报，井冈山，水墨风格" />
            </n-form-item>
            <div style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center;">
              <n-form-item label="风格预设" style="margin-bottom: 8px;">
                <n-select v-model:value="selectedStyle" :options="stylePresetOptions" clearable placeholder="选择预设风格..." style="width: 160px;" />
              </n-form-item>
              <n-form-item label="尺寸">
                <n-select v-model:value="imageSize" :options="sizeOptions" style="width: 120px;" />
              </n-form-item>
              <n-form-item label="生图方式">
                <n-select v-model:value="genMethod" :options="methodOptions" style="width: 160px;" />
              </n-form-item>
            </div>
            <n-button @click="showPromptGen = true" size="small" secondary style="margin-top:8px;">AI 润色提示词</n-button>
          </n-form>
          <template #footer>
            <n-button @click="generateImage" :loading="imageLoading" type="primary" style="width: 100%;">
              {{ imageLoading ? '生成中（约15~30秒）...' : '生成图片' }}
            </n-button>
          </template>
        </n-card>
      </n-tab-pane>

      <n-tab-pane name="img2img" tab="图生图">
        <n-radio-group v-model:value="img2imgMode" style="margin-bottom: 16px;">
          <n-radio-button value="full">全部重绘</n-radio-button>
          <n-radio-button value="local">局部重绘</n-radio-button>
        </n-radio-group>

        <n-card title="图生图 — 基于原图生成新图" style="margin-bottom: 20px;">
          <n-form>
            <n-form-item label="上传原图">
              <div style="width: 100%;">
                <div v-if="!img2imgPreview"
                  @click="$refs.imgInput.click()"
                  @dragover.prevent
                  @drop.prevent="onImg2ImgDrop"
                  style="border: 2px dashed #d9d9d9; border-radius: 8px; padding: 32px; text-align: center; cursor: pointer; transition: border-color 0.2s;"
                  @mouseenter="$event.target.style.borderColor='#18a058'"
                  @mouseleave="$event.target.style.borderColor='#d9d9d9'">
                  <div style="font-size: 36px; line-height: 1; color: #bbb; margin-bottom: 8px;">+</div>
                  <div style="font-size: 13px; color: #999;">请上传图片</div>
                  <input ref="imgInput" type="file" accept="image/*" style="display:none" @change="onImg2ImgFile" />
                </div>
                <div v-else>
                  <div v-if="img2imgMode === 'full'" style="position: relative; display: inline-block;">
                    <img :src="img2imgPreview" style="max-width: 100%; max-height: 240px; border-radius: 8px; border: 1px solid #e5e5e5;" />
                    <div style="position: absolute; top: 4px; right: 4px;">
                      <n-button size="tiny" circle @click="onImg2ImgRemove" type="error" secondary>x</n-button>
                    </div>
                  </div>
                  <div v-else style="text-align: center;">
                    <canvas ref="localCanvas" :width="canvasW" :height="canvasH"
                      style="max-width: 100%; border: 1px solid #e5e5e5; border-radius: 8px; cursor: crosshair;"
                      @mousedown="startLocalPaint" @mousemove="doLocalPaint" @mouseup="endLocalPaint" @mouseleave="endLocalPaint"></canvas>
                    <div style="margin-top: 8px;">
                      <span style="font-size: 12px; color: #999; margin-right: 8px;">涂抹要重绘的区域：</span>
                      <n-button size="tiny" @click="undoLocalStroke" :disabled="!localCanUndo" style="margin-right: 4px;">撤销</n-button>
                      <n-button size="tiny" @click="redoLocalStroke" :disabled="!localCanRedo" style="margin-right: 8px;">重做</n-button>
                      <n-button size="tiny" @click="clearLocalMask" style="margin-right: 4px;">清除</n-button>
                      <n-button size="tiny" @click="removeImg2Img" type="error" secondary>重新上传</n-button>
                    </div>
                    <div style="margin-top: 4px; font-size: 12px; color: #999;">
                      用白色涂抹要 AI 重绘的区域，没涂的部分保持原样
                    </div>
                  </div>
                </div>
              </div>
            </n-form-item>
            <n-form-item label="修改描述">
              <n-input v-model:value="img2imgPrompt" type="textarea" :rows="3"
                placeholder="描述想要的改动，如：改为水墨风格 / 把背景改成校园操场 / 让图片更有节日气氛" />
              <n-button @click="showPromptGen = true" size="small" secondary style="margin-top: 8px;">AI 润色提示词</n-button>
            </n-form-item>
            <div style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center;">
              <n-form-item label="风格预设" style="margin-bottom: 8px;">
                <n-select v-model:value="selectedStyle" :options="stylePresetOptions" clearable placeholder="选择预设风格..." style="width: 160px;" />
              </n-form-item>
              <n-form-item label="改动强度" style="flex: 1; min-width: 150px;">
                <n-slider v-model:value="img2imgDenoise" :min="0.2" :max="0.95" :step="0.05" :format-tooltip="v => v.toFixed(2)" />
                <span style="margin-left: 8px; font-size: 12px; color: #999;">{{ img2imgDenoise.toFixed(2) }}</span>
              </n-form-item>
              <n-form-item label="生图方式">
                <n-select v-model:value="genMethod" :options="methodOptions" style="width: 160px;" />
              </n-form-item>
            </div>
            <div style="font-size: 12px; color: #999; margin-top: -8px;">
              强度 0.2=微调细节 0.5=中等改动 0.8=大幅重绘
            </div>
          </n-form>
          <template #footer>
            <n-button @click="generateImg2Img" :loading="img2imgLoading" type="primary" style="width: 100%;" :disabled="!img2imgPreview">
              {{ img2imgLoading ? '生成中（约15~30秒）...' : '开始图生图' }}
            </n-button>
          </template>
        </n-card>
      </n-tab-pane>

      <n-tab-pane name="workbench" tab="工作流/流程">
        <WorkbenchPanel />
      </n-tab-pane>
    </n-tabs>

    <n-card v-if="lastResult && activeTab === 'txt2img'" title="本次生成" style="margin-bottom: 20px;">
      <div style="text-align: center;">
        <n-image :src="getImageUrl(lastResult)" width="100%" style="max-width: 400px; border-radius: 8px;" />
        <div style="margin-top: 8px; display: flex; gap: 4px; justify-content: center;">
          <n-button size="tiny" @click="downloadImage(lastResult)">下载</n-button>
          <n-button size="tiny" @click="saveToGallery(lastResult)">保存到图库</n-button>
          <n-button size="tiny" @click="undoTxt2Img" :disabled="!txt2imgHistory.canUndo.value">撤销</n-button>
          <n-button size="tiny" @click="redoTxt2Img" :disabled="!txt2imgHistory.canRedo.value">重做</n-button>
        </div>
        <div style="font-size: 12px; color: #999; margin-top: 4px;">提示词: {{ lastPrompt }}</div>
      </div>
    </n-card>

    <n-card v-if="img2imgResult" title="图生图结果" style="margin-bottom: 20px;">
      <div style="display: flex; gap: 16px; flex-wrap: wrap; justify-content: center;">
        <div style="text-align: center;">
          <div style="font-size: 12px; color: #999; margin-bottom: 4px;">原图</div>
          <n-image :src="img2imgPreview" width="200px" style="border-radius: 8px; border: 2px solid #e5e5e5;" />
        </div>
        <div style="display: flex; align-items: center; font-size: 24px; color: #ccc;">→</div>
        <div style="text-align: center;">
          <div style="font-size: 12px; color: #999; margin-bottom: 4px;">生成结果</div>
          <n-image :src="getImageUrl(img2imgResult)" width="200px" style="border-radius: 8px; border: 2px solid #18a058;" />
        </div>
      </div>
      <div style="margin-top: 8px; display: flex; gap: 4px; justify-content: center;">
        <n-button size="tiny" @click="downloadImage(img2imgResult)">下载</n-button>
        <n-button size="tiny" @click="saveToGallery(img2imgResult)">保存到图库</n-button>
        <n-button size="tiny" @click="undoImg2Img" :disabled="!img2imgHistory.canUndo.value">撤销</n-button>
        <n-button size="tiny" @click="redoImg2Img" :disabled="!img2imgHistory.canRedo.value">重做</n-button>
      </div>
      <div style="font-size: 12px; color: #999; margin-top: 4px; text-align: center;">
        描述: {{ img2imgPrompt }} 强度: {{ img2imgDenoise.toFixed(2) }}
      </div>
    </n-card>

    <n-divider />

    <n-card title="历史记录">
      <n-empty v-if="history.length === 0" description="暂无生成历史" />
      <div v-for="item in history" :key="item.id" style="display: flex; gap: 16px; padding: 12px 0; border-bottom: 1px solid #f0f0f0;">
        <n-image :src="getImageUrl(item)" width="120px" height="90px" style="object-fit: cover; border-radius: 6px; flex-shrink: 0;" />
        <div style="flex: 1; min-width: 0;">
          <div style="font-size: 13px; color: #333; margin-bottom: 4px; word-break: break-all;">{{ item.prompt }}</div>
          <div style="font-size: 12px; color: #999; display: flex; gap: 12px; flex-wrap: wrap;">
            <span>{{ formatTime(item.created_at) }}</span>
            <span v-if="item.model">{{ item.model }}</span>
            <span v-if="item.size">{{ item.size }}</span>
          </div>
          <div style="margin-top: 6px; display: flex; gap: 4px;">
            <n-button size="tiny" @click="usePrompt(item.prompt)">复用提示词</n-button>
            <n-button size="tiny" @click="downloadImage(getImageUrl(item))">下载</n-button>
            <n-popconfirm @positive-click="deleteHistory(item.id)">
              <template #trigger><n-button size="tiny" type="error" secondary>删除</n-button></template>
              确定删除？
            </n-popconfirm>
          </div>
        </div>
      </div>
    </n-card>

    <n-modal v-model:show="showPromptGen" title="AI 润色提示词" style="width:500px;" preset="card">
      <n-form>
        <n-form-item label="简单描述想要的画面">
          <n-input v-model:value="promptDesc" type="textarea" :rows="3"
            placeholder="例如：一张校园运动会的照片，阳光明媚，红色跑道，学生们在奔跑，热烈的氛围" />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-button @click="generatePrompt" :loading="promptLoading" type="primary" style="width:100%;">
          {{ promptLoading ? '生成中...' : '生成提示词' }}
        </n-button>
      </template>
    </n-modal>

  </div>
</template>

<script setup>
import { ref, watch, onMounted, computed } from 'vue'
import { useMessage } from 'naive-ui'
import { useRouter } from 'vue-router'
import axios from 'axios'
import presetStyles from '../assets/styles.json'
import WorkbenchPanel from '../components/WorkbenchPanel.vue'
import { useHistory } from '../composables/useHistory.js'

const message = useMessage()
const router = useRouter()

const activeTab = ref('txt2img')

// 文生图
const imagePrompt = ref('')
const showPromptGen = ref(false)
const promptDesc = ref('')
const promptLoading = ref(false)
const genMethod = ref('auto')
const methodOptions = ref([
  { label: '自动选择', value: 'auto' },
  { label: '本地 ComfyUI', value: 'comfyui' },
  { label: '云端 API', value: 'cloud' },
])
const imageSize = ref('1024x1024')
const imageLoading = ref(false)
const lastResult = ref(null)
const lastPrompt = ref('')

// 图生图
const img2imgFile = ref(null)
const img2imgPreview = ref('')
const img2imgPrompt = ref('')
const img2imgDenoise = ref(0.6)
const img2imgLoading = ref(false)
const img2imgResult = ref(null)
const img2imgMode = ref('full')

// 局部重绘 canvas
const localCanvas = ref(null)
const canvasW = ref(800)
const canvasH = ref(600)
const isLocalPainting = ref(false)
let localOrigData = null
let localMaskCanvas = null
// 笔划撤销/重做
const localUndoStack = ref([])
const localRedoStack = ref([])
const localCanUndo = ref(false)
const localCanRedo = ref(false)

function saveLocalCanvasState() {
  const c = localCanvas.value
  if (!c || !localMaskCanvas) return
  const ctx = c.getContext('2d')
  const mctx = localMaskCanvas.getContext('2d')
  localUndoStack.value.push({
    display: ctx.getImageData(0, 0, canvasW.value, canvasH.value),
    mask: mctx.getImageData(0, 0, canvasW.value, canvasH.value),
  })
  if (localUndoStack.value.length > 30) localUndoStack.value.shift()
  localRedoStack.value = []
  localCanUndo.value = localUndoStack.value.length > 0
  localCanRedo.value = false
}

function undoLocalStroke() {
  if (localUndoStack.value.length === 0) return
  const c = localCanvas.value
  if (!c || !localMaskCanvas) return
  // 先把当前状态压入重做栈
  const ctx = c.getContext('2d')
  const mctx = localMaskCanvas.getContext('2d')
  localRedoStack.value.push({
    display: ctx.getImageData(0, 0, canvasW.value, canvasH.value),
    mask: mctx.getImageData(0, 0, canvasW.value, canvasH.value),
  })
  // 恢复上一个状态
  const state = localUndoStack.value.pop()
  if (state) {
    ctx.putImageData(state.display, 0, 0)
    mctx.putImageData(state.mask, 0, 0)
  }
  localCanUndo.value = localUndoStack.value.length > 0
  localCanRedo.value = true
}

function redoLocalStroke() {
  if (localRedoStack.value.length === 0) return
  const c = localCanvas.value
  if (!c || !localMaskCanvas) return
  const ctx = c.getContext('2d')
  const mctx = localMaskCanvas.getContext('2d')
  // 保存当前到撤销栈
  localUndoStack.value.push({
    display: ctx.getImageData(0, 0, canvasW.value, canvasH.value),
    mask: mctx.getImageData(0, 0, canvasW.value, canvasH.value),
  })
  const state = localRedoStack.value.pop()
  if (state) {
    ctx.putImageData(state.display, 0, 0)
    mctx.putImageData(state.mask, 0, 0)
  }
  localCanUndo.value = true
  localCanRedo.value = localRedoStack.value.length > 0
}

// 风格预设
const selectedStyle = ref(null)
const stylePresetOptions = presetStyles.map(s => ({ label: s.name, value: s.name }))

watch(selectedStyle, (name) => {
  if (!name) return
  const style = presetStyles.find(s => s.name === name)
  if (!style) return
  const target = activeTab.value === 'txt2img' ? imagePrompt : img2imgPrompt
  target.value = target.value ? target.value + ', ' + style.positive : style.positive
  selectedStyle.value = null
  message.success('已应用「' + name + '」风格提示词')
})

const sizeOptions = [
  { label: '1024x1024', value: '1024x1024' },
  { label: '竖版 768x1024', value: '768x1024' },
  { label: '横版 1024x768', value: '1024x768' },
  { label: '1920x1080', value: '1920x1080' },
]

const history = ref([])

// 撤销/重做
const txt2imgHistory = useHistory()
const img2imgHistory = useHistory()

function undoTxt2Img() {
  const prev = txt2imgHistory.undo()
  if (prev) { lastResult.value = prev.url; lastPrompt.value = prev.prompt }
}

function redoTxt2Img() {
  const next = txt2imgHistory.redo()
  if (next) { lastResult.value = next.url; lastPrompt.value = next.prompt }
}

function undoImg2Img() {
  const prev = img2imgHistory.undo()
  if (prev) img2imgResult.value = prev
}

function redoImg2Img() {
  const next = img2imgHistory.redo()
  if (next) img2imgResult.value = next
}

const styleOptions = [
  { label: '通知公告', value: '通知公告' },
  { label: '活动宣传', value: '活动宣传' },
  { label: '节日问候', value: '节日问候' },
  { label: '新闻报道', value: '新闻报道' },
]

function getImageUrl(item) {
  if (!item) return ''
  const url = item.image_url || item.local_path || item
  if (typeof url !== 'string') return ''
  if (url.includes('127.0.0.1:8188/view')) {
    const match = url.match(/filename=([^&]+)/)
    if (match) return '/comfyui-image/' + encodeURIComponent(match[1])
  }
  return url.replace(/\\/g, '/')
}

function formatTime(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

async function loadHistory() {
  try { const r = await axios.get('/api/ai-history'); history.value = r.data } catch {}
}

async function generatePrompt() {
  if (!promptDesc.value) { message.warning('请输入画面描述'); return }
  promptLoading.value = true
  try {
    const mode = activeTab.value === 'txt2img' ? 'txt2img' : 'img2img'
    const r = await axios.post('/api/ai/generate-prompt', { description: promptDesc.value, mode })
    if (activeTab.value === 'txt2img') imagePrompt.value = r.data.prompt
    else img2imgPrompt.value = r.data.prompt
    showPromptGen.value = false
    message.success('提示词已生成')
  } catch { message.error('生成失败') }
  finally { promptLoading.value = false }
}

async function generateImage() {
  if (!imagePrompt.value) { message.warning('请输入图片描述'); return }
  imageLoading.value = true
  try {
    const r = await axios.post('/api/ai/generate-image', { prompt: imagePrompt.value, method: genMethod.value, size: imageSize.value })
    const url = r.data.images?.[0] || r.data.image_url
    txt2imgHistory.record({ url, prompt: imagePrompt.value })
    lastResult.value = url
    lastPrompt.value = imagePrompt.value
    try { await axios.post('/api/ai-history', { prompt: imagePrompt.value, image_url: url, size: imageSize.value }) } catch {}
    await loadHistory()
    message.success('生成完成')
  } catch (e) {
    message.error('生成图片失败: ' + (e.response?.data?.detail || e.message || ''))
  } finally { imageLoading.value = false }
}

function usePrompt(prompt) { imagePrompt.value = prompt; document.querySelector('textarea')?.focus() }

function downloadImage(url) {
  const a = document.createElement('a'); a.href = url; a.download = 'ai_' + Date.now() + '.png'; a.click()
}

async function saveToGallery(url) {
  try {
    const blob = await (await fetch(url)).blob()
    const form = new FormData()
    form.append('file', blob, 'ai_' + Date.now() + '.png')
    form.append('tags', 'AI生成')
    await axios.post('/api/images/upload', form)
    message.success('已保存到图库')
  } catch { message.error('保存失败') }
}

function onImg2ImgFile(e) { const f = e.target.files?.[0]; if (f) loadImg2ImgPreview(f) }
function onImg2ImgDrop(e) { const f = e.dataTransfer?.files?.[0]; if (f) loadImg2ImgPreview(f) }

function loadImg2ImgPreview(file) {
  img2imgFile.value = file
  const reader = new FileReader()
  reader.onload = (ev) => {
    img2imgPreview.value = ev.target.result
    if (img2imgMode.value === 'local') setTimeout(initLocalCanvas, 200)
  }
  reader.readAsDataURL(file)
}

function initLocalCanvas() {
  const img = new Image()
  img.onload = () => {
    const maxW = 500
    const scale = img.width > maxW ? maxW / img.width : 1
    canvasW.value = Math.round(img.width * scale)
    canvasH.value = Math.round(img.height * scale)
    setTimeout(() => {
      const c = localCanvas.value
      if (!c) return
      const ctx = c.getContext('2d')
      ctx.drawImage(img, 0, 0, canvasW.value, canvasH.value)
      localOrigData = ctx.getImageData(0, 0, canvasW.value, canvasH.value)
      localMaskCanvas = document.createElement('canvas')
      localMaskCanvas.width = canvasW.value
      localMaskCanvas.height = canvasH.value
    }, 50)
  }
  img.src = img2imgPreview.value
}

function getLocalPos(e) {
  const c = localCanvas.value
  if (!c) return {x:0,y:0}
  const rect = c.getBoundingClientRect()
  return { x: Math.round((e.clientX - rect.left) * canvasW.value / rect.width), y: Math.round((e.clientY - rect.top) * canvasH.value / rect.height) }
}

function startLocalPaint(e) {
  if (img2imgLoading.value) return
  saveLocalCanvasState()
  isLocalPainting.value = true
  paintLocalAt(e)
}
function doLocalPaint(e) { if (isLocalPainting.value && !img2imgLoading.value) paintLocalAt(e) }
function endLocalPaint() { isLocalPainting.value = false }

function paintLocalAt(e) {
  const c = localCanvas.value
  if (!c) return
  const ctx = c.getContext('2d')
  const pos = getLocalPos(e)
  ctx.fillStyle = 'rgba(255,255,255,0.85)'
  ctx.beginPath(); ctx.arc(pos.x, pos.y, 20, 0, Math.PI * 2); ctx.fill()
  if (localMaskCanvas) {
    const mctx = localMaskCanvas.getContext('2d')
    mctx.fillStyle = 'white'
    mctx.beginPath(); mctx.arc(pos.x, pos.y, 20, 0, Math.PI * 2); mctx.fill()
  }
}

function clearLocalMask() {
  const c = localCanvas.value
  if (!c || !localOrigData) return
  c.getContext('2d').putImageData(localOrigData, 0, 0)
  if (localMaskCanvas) localMaskCanvas.getContext('2d').clearRect(0, 0, canvasW.value, canvasH.value)
}

function onImg2ImgRemove() { img2imgFile.value = null; img2imgPreview.value = ''; img2imgResult.value = null; localOrigData = null; localMaskCanvas = null }
function removeImg2Img() { onImg2ImgRemove() }

async function generateImg2Img() {
  if (!img2imgFile.value) { message.warning('请先上传原图'); return }
  if (!img2imgPrompt.value) { message.warning('请输入修改描述'); return }
  img2imgLoading.value = true
  try {
    const form = new FormData()
    form.append('file', img2imgFile.value, img2imgFile.value.name || 'img2img_input.png')
    const uploadResp = await axios.post('/api/images/upload', form)
    const uploadedUrl = uploadResp.data.url

    if (img2imgMode.value === 'local') {
      const c = localCanvas.value
      if (!c) { message.error('请先涂抹要重绘的区域'); img2imgLoading.value = false; return }
      const maskBlob = await new Promise(resolve => (localMaskCanvas || c).toBlob(resolve, 'image/png'))
      const maskForm = new FormData()
      maskForm.append('file', maskBlob, 'mask.png')
      const maskResp = await axios.post('/api/images/upload', maskForm)
      const resultResp = await axios.post('/api/ai/inpaint-image', {
        prompt: img2imgPrompt.value,
        image_url: uploadedUrl,
        mask_url: maskResp.data.url,
      })
      img2imgResult.value = resultResp.data.image_url
    } else {
      const r = await axios.post('/api/ai/edit-image', {
        prompt: img2imgPrompt.value,
        image_url: uploadedUrl,
        method: genMethod.value,
        denoise: img2imgDenoise.value,
      })
      img2imgResult.value = r.data.image_url
    }

    img2imgHistory.record(img2imgResult.value)

    try {
      await axios.post('/api/ai-history', {
        prompt: '[图生图] ' + img2imgPrompt.value,
        image_url: img2imgResult.value,
        model: genMethod.value,
        size: 'img2img',
      })
    } catch {}
    message.success('图生图完成')
  } catch (e) {
    message.error('图生图失败: ' + (e.response?.data?.detail || e.message))
  } finally { img2imgLoading.value = false }
}

async function deleteHistory(id) {
  try { await axios.delete('/api/ai-history/' + id); await loadHistory(); message.success('已删除') }
  catch { message.error('删除失败') }
}

async function checkStatus() {
  try {
    const r = await axios.get('/api/ai/status')
    methodOptions.value = r.data.methods.map(m => ({ label: m.name + (m.available ? '' : ' (不可用)'), value: m.id, disabled: !m.available }))
    genMethod.value = r.data.default
  } catch {}
}

// 没有任何可用生图方式时给出引导（避免两个灰选项让人困惑）
const methodAllDisabled = computed(() =>
  methodOptions.value.length > 0 && methodOptions.value.every(o => o.disabled)
)

watch(img2imgMode, (val) => { if (val === 'local' && img2imgPreview.value) setTimeout(initLocalCanvas, 200) })

onMounted(() => { loadHistory(); checkStatus() })
</script>
