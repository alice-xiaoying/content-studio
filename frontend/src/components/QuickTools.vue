<template>
  <div>
    <n-tabs v-model:value="tab" type="line" animated>
      <!-- 1. 一键抠图（浏览器端模型，不走 ComfyUI） -->
      <n-tab-pane name="removebg" tab="✂️ 一键抠图">
        <n-alert type="info" :show-icon="false" style="margin-bottom: 12px; font-size: 12px;">
          本工具在<b>浏览器本地</b>运行（@imgly/background-removal），<b>不经过 ComfyUI</b>。
          首次使用需<b>联网下载模型（约 40MB，之后有缓存）</b>，请确保网络可用。
          若想用本地 ComfyUI 抠图（BiRefNet，无需联网），请到「工作台」tab 使用「智能抠图」工作流。
        </n-alert>
        <n-card title="移除背景">
          <div v-if="!removebgSrc">
            <div
              @click="$refs.removebgInput.click()"
              @dragover.prevent
              @drop.prevent="onBgDrop"
              style="border: 2px dashed #d9d9d9; border-radius: 8px; padding: 32px; text-align: center; cursor: pointer; transition: border-color 0.2s;"
              @mouseenter="$event.target.style.borderColor='#18a058'"
              @mouseleave="$event.target.style.borderColor='#d9d9d9'">
              <div style="font-size: 36px; line-height: 1; color: #bbb; margin-bottom: 8px;">+</div>
              <div style="font-size: 13px; color: #999;">请上传图片</div>
              <input ref="removebgInput" type="file" accept="image/*" style="display:none" @change="onBgFile" />
            </div>
          </div>

          <div v-else>
            <div style="display: flex; gap: 16px; flex-wrap: wrap; justify-content: center;">
              <div style="text-align: center;">
                <div style="font-size: 12px; color: #999; margin-bottom: 4px;">原图</div>
                <img :src="removebgSrc" style="max-width: 280px; max-height: 280px; border-radius: 8px; border: 1px solid #e5e5e5;" />
              </div>
              <div style="display: flex; align-items: center; font-size: 24px; color: #ccc;">→</div>
              <div style="text-align: center;">
                <div style="font-size: 12px; color: #999; margin-bottom: 4px;">抠图结果</div>
                <img v-if="removebgResult" :src="removebgResult" style="max-width: 280px; max-height: 280px; border-radius: 8px; border: 1px solid #18a058;" />
                <div v-else style="width: 200px; height: 200px; display: flex; align-items: center; justify-content: center; color: #ccc; border: 1px dashed #e5e5e5; border-radius: 8px; font-size: 12px;">待生成</div>
              </div>
            </div>
            <div v-if="removebgResult" style="margin-top: 12px; display: flex; gap: 8px; justify-content: center;">
              <n-button size="small" @click="downloadUrl(removebgResult, 'removebg.png')">下载</n-button>
              <n-button size="small" @click="saveToGallery(removebgResult)">保存到图库</n-button>
              <n-button size="small" @click="undoBg" :disabled="!bgHistory.canUndo.value">撤销</n-button>
              <n-button size="small" @click="redoBg" :disabled="!bgHistory.canRedo.value">重做</n-button>
              <n-button size="small" @click="resetBg">重新选择</n-button>
            </div>
          </div>
          <template #footer>
            <n-button @click="doRemoveBg" :loading="bgLoading" type="primary" style="width: 100%;" :disabled="!removebgSrc">
              {{ bgLoading ? '处理中（首次需联网下载模型约10秒）...' : '开始抠图' }}
            </n-button>
          </template>
        </n-card>
      </n-tab-pane>

      <!-- 2. 实时分割 -->
      <n-tab-pane name="sam" tab="🎯 实时分割">
        <n-card title="SAM 实时交互分割">
          <div style="font-size: 13px; color: #666; margin-bottom: 12px;">
            每次点击自动实时分割，画面上直接显示绿/红色边界。
            <br/>
            <span style="background: #e8f5e9; padding: 2px 8px; border-radius: 3px;">🟢 左键点击=保留</span>
            <span style="background: #ffebee; padding: 2px 8px; border-radius: 3px; margin-left: 4px;">🔴 Shift+左键=去除</span>
            <span v-if="samCached" style="background: #e3f2fd; padding: 2px 8px; border-radius: 3px; margin-left: 4px; font-size: 12px;">⚡ 实时模式</span>
          </div>

          <div v-if="!samSrc">
            <div
              @click="$refs.samInput.click()"
              @dragover.prevent
              @drop.prevent="onSamDrop"
              style="border: 2px dashed #d9d9d9; border-radius: 8px; padding: 32px; text-align: center; cursor: pointer; transition: border-color 0.2s;"
              @mouseenter="$event.target.style.borderColor='#1a73e8'"
              @mouseleave="$event.target.style.borderColor='#d9d9d9'">
              <div style="font-size: 36px; line-height: 1; color: #bbb; margin-bottom: 8px;">🎯</div>
              <div style="font-size: 13px; color: #999;">上传需要精修的图片</div>
              <input ref="samInput" type="file" accept="image/*" style="display:none" @change="onSamFile" />
            </div>
          </div>

          <div v-else>
            <!-- 图片区域（包含叠加层） -->
            <div style="position: relative; display: inline-block; max-width: 100%; overflow: auto;">
              <!-- 原图（缩放通过改变显示尺寸，坐标自动跟随） -->
              <img :src="samSrc" ref="samImageRef"
                :style="{
                  maxWidth: Math.min(samZoom * 100, 400) + '%',
                  maxHeight: Math.min(samZoom * 500, 2000) + 'px',
                  borderRadius: '8px',
                  border: '1px solid #e5e5e5',
                  display: 'block',
                  cursor: 'crosshair',
                }"
                @click="onSamImageClick" />

              <!-- SAM 叠加层（半透明绿/红） -->
              <img v-if="samOverlay" :src="samOverlay"
                style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; pointer-events: none; border-radius: 8px;" />

              <!-- 操作提示浮层 -->
              <div v-if="samPoints.length === 0 && !samFirstRun"
                style="position: absolute; bottom: 8px; left: 50%; transform: translateX(-50%);
                  background: rgba(0,0,0,0.7); color: white; padding: 4px 12px; border-radius: 16px;
                  font-size: 12px; pointer-events: none;">
                👆 点击图片选择主体
              </div>

              <!-- 状态信息 -->
              <div v-if="samLoading"
                style="position: absolute; top: 8px; left: 8px; background: rgba(0,0,0,0.6); color: white;
                  padding: 4px 10px; border-radius: 12px; font-size: 12px; pointer-events: none;">
                ⏳ 推理中...
              </div>
              <div v-if="samScore > 0"
                style="position: absolute; top: 8px; right: 8px; background: rgba(0,0,0,0.6); color: white;
                  padding: 4px 10px; border-radius: 12px; font-size: 12px; pointer-events: none;">
                置信度 {{ (samScore * 100).toFixed(0) }}%
              </div>

              <!-- 下载/保存按钮 -->
              <div v-if="samResult" style="position: absolute; bottom: 8px; right: 8px; display: flex; gap: 4px;">
                <n-button size="tiny" @click="samDownload" type="primary">下载</n-button>
                <n-button size="tiny" @click="samSaveToGallery" secondary>保存</n-button>
              </div>
            </div>

            <!-- 控制栏 -->
            <div style="margin-top: 12px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap;">
              <!-- 缩放 -->
              <n-button-group size="tiny">
                <n-button @click="samZoomOut" :disabled="samZoom <= 0.25">🔍-</n-button>
                <n-button disabled style="min-width: 50px;">{{ (samZoom * 100).toFixed(0) }}%</n-button>
                <n-button @click="samZoomIn" :disabled="samZoom >= 4">🔍+</n-button>
                <n-button @click="samZoom = 1">1:1</n-button>
              </n-button-group>

              <n-divider vertical />

              <!-- 点信息 -->
              <span style="font-size: 13px; color: #666;">已选 {{ samPoints.length }} 个点</span>

              <!-- 撤销/重做 -->
              <n-button size="tiny" @click="undoSamPoint" :disabled="samPointUndoStack.length === 0">↩ 撤销</n-button>
              <n-button size="tiny" @click="redoSamPoint" :disabled="samPointRedoStack.length === 0">↪ 重做</n-button>

              <n-divider vertical />

              <!-- 操作 -->
              <n-button v-if="samPoints.length > 0" size="tiny" tertiary @click="clearAll">
                🗑️ 清除所有
              </n-button>
              <n-button v-if="samResult" size="tiny" @click="downloadResult">
                ⬇️ 下载抠图
              </n-button>
              <span v-if="samResult" style="font-size: 12px; color: #999;">
                抠图结果已生成
              </span>
            </div>
          </div>
        </n-card>
      </n-tab-pane>

      <!-- 3. 压缩 -->
      <n-tab-pane name="compress" tab="🗜️ 压缩">
        <n-card title="图片压缩">
          <div v-if="!compressSrc">
            <div
              @click="$refs.compressInput.click()"
              @dragover.prevent
              @drop.prevent="onCompressDrop"
              style="border: 2px dashed #d9d9d9; border-radius: 8px; padding: 32px; text-align: center; cursor: pointer; transition: border-color 0.2s;"
              @mouseenter="$event.target.style.borderColor='#18a058'"
              @mouseleave="$event.target.style.borderColor='#d9d9d9'">
              <div style="font-size: 36px; line-height: 1; color: #bbb; margin-bottom: 8px;">+</div>
              <div style="font-size: 13px; color: #999;">请上传图片</div>
              <input ref="compressInput" type="file" accept="image/*" style="display:none" @change="onCompressFile" />
            </div>
          </div>

          <div v-else>
            <div style="display: flex; gap: 16px; flex-wrap: wrap; justify-content: center;">
              <div style="text-align: center;">
                <div style="font-size: 12px; color: #999; margin-bottom: 4px;">原图（{{ formatSize(compressOriginalSize) }}）</div>
                <img :src="compressSrc" style="max-width: 240px; max-height: 240px; border-radius: 8px; border: 1px solid #e5e5e5;" />
              </div>
              <div style="display: flex; align-items: center; font-size: 24px; color: #ccc;">→</div>
              <div style="text-align: center;">
                <div style="font-size: 12px; color: #999; margin-bottom: 4px;">压缩后（{{ formatSize(compressResultSize) }}）</div>
                <img v-if="compressResult" :src="compressResult" style="max-width: 240px; max-height: 240px; border-radius: 8px; border: 1px solid #18a058;" />
                <div v-else style="width: 180px; height: 180px; display: flex; align-items: center; justify-content: center; color: #ccc; border: 1px dashed #e5e5e5; border-radius: 8px; font-size: 12px;">待压缩</div>
              </div>
            </div>
            <div v-if="compressResult" style="margin-top: 12px; display: flex; gap: 8px; justify-content: center;">
              <n-button size="small" @click="downloadUrl(compressResult, 'compressed.png')">下载</n-button>
              <n-button size="small" @click="saveToGallery(compressResult)">保存到图库</n-button>
              <n-button size="small" @click="undoCompress" :disabled="!compressHistory.canUndo.value">撤销</n-button>
              <n-button size="small" @click="redoCompress" :disabled="!compressHistory.canRedo.value">重做</n-button>
              <n-button size="small" @click="resetCompress">重新选择</n-button>
            </div>
          </div>

          <n-form-item v-if="compressSrc && !compressResult" label="压缩质量" style="margin-top: 12px;">
            <n-slider v-model:value="compressQuality" :min="10" :max="100" :step="5" />
            <span style="margin-left: 8px; font-size: 12px; color: #999;">{{ compressQuality }}%</span>
          </n-form-item>

          <template #footer>
            <n-button v-if="compressSrc && !compressResult" @click="doCompress" :loading="compressLoading" type="primary" style="width: 100%;">
              {{ compressLoading ? '压缩中...' : '开始压缩' }}
            </n-button>
          </template>
        </n-card>
      </n-tab-pane>
    </n-tabs>

    <n-divider />
    <n-card title="操作历史">
      <n-empty v-if="history.length === 0" description="暂无操作历史" />
      <div v-for="item in history" :key="item.id" style="display: flex; gap: 16px; padding: 12px 0; border-bottom: 1px solid #f0f0f0;">
        <n-image v-if="item.image_url" :src="item.image_url" width="80" height="80" style="object-fit: cover; border-radius: 6px; flex-shrink: 0;" />
        <div v-else style="width: 80px; height: 80px; background: #f5f5f5; border-radius: 6px; display: flex; align-items: center; justify-content: center; font-size: 24px; flex-shrink: 0;">🛠️</div>
        <div style="flex: 1; min-width: 0;">
          <div style="font-size: 13px; color: #333; margin-bottom: 4px;">
            <span v-if="item.tool_type" style="background: #e8f5e9; padding: 1px 6px; border-radius: 3px; font-size: 11px; margin-right: 6px;">{{ item.tool_type }}</span>
            {{ item.prompt }}
          </div>
          <div style="font-size: 12px; color: #999; display: flex; gap: 8px; align-items: center; flex-wrap: wrap;">
            <span>{{ formatTime(item.created_at) }}</span>
            <n-button v-if="item.image_url" size="tiny" @click="downloadUrl(item.image_url)">下载</n-button>
            <n-button v-if="item.image_url" size="tiny" @click="saveToGallery(item.image_url)">保存到图库</n-button>
            <n-popconfirm @positive-click="deleteHistoryItem(item.id)">
              <template #trigger><n-button size="tiny" type="error" secondary>删除</n-button></template>
              确定删除此条记录？
            </n-popconfirm>
          </div>
        </div>
      </div>
    </n-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useMessage } from 'naive-ui'
import axios from 'axios'
import { useHistory } from '../composables/useHistory.js'

const message = useMessage()

const tab = ref('removebg')
const history = ref([])

// 各个工具的撤销/重做
const bgHistory = useHistory()
const compressHistory = useHistory()

function formatTime(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

async function loadHistory() {
  try {
    const r = await axios.get('/api/ai-history')
    // 只显示工具箱类操作记录
    history.value = r.data.filter(i => i.tool_type).slice(0, 50)
  } catch {}
}

// 撤销/重做函数
function undoBg() { const prev = bgHistory.undo(); if (prev) removebgResult.value = prev }
function redoBg() { const next = bgHistory.redo(); if (next) removebgResult.value = next }
function undoCompress() { const prev = compressHistory.undo(); if (prev) compressResult.value = prev }
function redoCompress() { const next = compressHistory.redo(); if (next) compressResult.value = next }

function loadFile(file, srcRef, fileRef) {
  fileRef.value = file
  const r = new FileReader()
  r.onload = e => { srcRef.value = e.target.result }
  r.readAsDataURL(file)
}

// ====== 一键抠图（浏览器端 @imgly 模型，联网下载，不走 ComfyUI） ======
const removebgSrc = ref(null)
const removebgFile = ref(null)
const removebgResult = ref(null)
const bgLoading = ref(false)

function onBgFile(e) { const f = e.target.files?.[0]; if (f) { removebgResult.value = null; loadFile(f, removebgSrc, removebgFile) } }
function onBgDrop(e) { const f = e.dataTransfer?.files?.[0]; if (f) { removebgResult.value = null; loadFile(f, removebgSrc, removebgFile) } }

async function doRemoveBg() {
  if (!removebgSrc.value) return
  bgLoading.value = true
  try {
    const { removeBackground } = await import('@imgly/background-removal')
    const blob = await removeBackground(removebgSrc.value)
    removebgResult.value = URL.createObjectURL(blob)
    bgHistory.record(removebgResult.value)
    saveToolHistory('一键抠图（浏览器模型）', '', '抠图')
    message.success('抠图完成')
  } catch (e) {
    message.error('抠图失败: ' + e.message + '（首次使用需联网下载模型，请检查网络）')
  } finally { bgLoading.value = false }
}

function resetBg() { removebgSrc.value = null; removebgFile.value = null; removebgResult.value = null }

// ====== SAM 手动精修 ======
const samSrc = ref(null)
const samFile = ref(null)
const samImageRef = ref(null)
const samPoints = ref([])
// SAM 状态
const samLoading = ref(false)
const samFirstRun = ref(false)
const samCached = ref(false)
const samResult = ref(null)
const samOverlay = ref(null)
const samScore = ref(0)
const samImageUrl = ref('')
const samZoom = ref(1)
const samPointUndoStack = ref([])
const samPointRedoStack = ref([])
let samDebounceTimer = null
let samLastHistoryTime = 0

function samZoomIn() { samZoom.value = Math.min(samZoom.value * 1.5, 4) }
function samZoomOut() { samZoom.value = Math.max(samZoom.value / 1.5, 0.25) }

function undoSamPoint() {
  if (samPointUndoStack.value.length === 0) return
  samPointRedoStack.value.push([...samPoints.value])
  samPoints.value = samPointUndoStack.value.pop()
  if (samPoints.value.length > 0) {
    triggerSamSegmentation()
  } else {
    samOverlay.value = null; samResult.value = null; samScore.value = 0
  }
}

function redoSamPoint() {
  if (samPointRedoStack.value.length === 0) return
  samPointUndoStack.value.push([...samPoints.value])
  samPoints.value = samPointRedoStack.value.pop()
  if (samPoints.value.length > 0) {
    triggerSamSegmentation()
  } else {
    samOverlay.value = null; samResult.value = null; samScore.value = 0
  }
}

function onSamFile(e) {
  const f = e.target.files?.[0]
  if (!f) return
  clearAll()
  samFile.value = f
  const r = new FileReader()
  r.onload = ev => { samSrc.value = ev.target.result; samFirstRun.value = true }
  r.readAsDataURL(f)
}

function onSamDrop(e) {
  const f = e.dataTransfer?.files?.[0]
  if (!f) return
  clearAll()
  samFile.value = f
  const r = new FileReader()
  r.onload = ev => { samSrc.value = ev.target.result; samFirstRun.value = true }
  r.readAsDataURL(f)
}

function clearAll() {
  samPointUndoStack.value.push([...samPoints.value])
  samPointRedoStack.value = []
  samPoints.value = []
  samResult.value = null
  samOverlay.value = null
  samScore.value = 0
  samFirstRun.value = false
  samCached.value = false
  samImageUrl.value = ''
}

function onSamImageClick(e) {
  if (samLoading.value) return
  const img = samImageRef.value
  if (!img) return
  const rect = img.getBoundingClientRect()
  const scaleX = img.naturalWidth / rect.width
  const scaleY = img.naturalHeight / rect.height
  const clickX = Math.round((e.clientX - rect.left) * scaleX)
  const clickY = Math.round((e.clientY - rect.top) * scaleY)
  const label = e.shiftKey ? 0 : 1
  samPointUndoStack.value.push([...samPoints.value])
  samPointRedoStack.value = []
  samPoints.value.push({ x: clickX, y: clickY, label })
  triggerSamSegmentation()
}

function triggerSamSegmentation() {
  if (samDebounceTimer) clearTimeout(samDebounceTimer)
  samDebounceTimer = setTimeout(doSamRealtime, 300)
}

async function doSamRealtime() {
  if (!samSrc.value || samPoints.value.length === 0) return
  samLoading.value = true
  try {
    if (!samImageUrl.value) {
      const form = new FormData()
      form.append('file', samFile.value, 'sam_input.png')
      const upl = await axios.post('/api/images/upload', form)
      samImageUrl.value = upl.data.url
    }
    const points = samPoints.value.map(p => [p.x, p.y])
    const labels = samPoints.value.map(p => p.label)
    const resp = await axios.post('/api/sam/interactive', {
      image_url: samImageUrl.value, points, labels, multimask: true,
    })
    samOverlay.value = resp.data.overlay
    samResult.value = resp.data.result
    samScore.value = resp.data.score
    samFirstRun.value = false
    samCached.value = true
    const now = Date.now()
    if (!samLastHistoryTime || now - samLastHistoryTime > 2000) {
      samLastHistoryTime = now
      saveToolHistory(
        `SAM 实时分割 (${samPoints.value.length}个点, 置信度${(resp.data.score*100).toFixed(0)}%)`,
        resp.data.result, 'SAM精修'
      )
    }
  } catch (e) {
    message.error('分割失败: ' + (e.response?.data?.detail || e.message))
  } finally { samLoading.value = false }
}

function samDownload() {
  if (!samResult.value) return
  const a = document.createElement('a')
  a.href = samResult.value; a.download = 'sam_result.png'; a.click()
}
function downloadResult() { samDownload() }

async function samSaveToGallery() {
  if (!samResult.value) return
  try {
    const resp = await fetch(samResult.value)
    const blob = await resp.blob()
    const form = new FormData()
    form.append('file', blob, 'sam_' + Date.now() + '.png')
    form.append('tags', 'SAM精修,抠图')
    await axios.post('/api/images/upload', form)
    message.success('已保存到图库')
  } catch { message.error('保存失败') }
}

async function saveToolHistory(prompt, imageUrl, toolType) {
  try {
    await axios.post('/api/ai-history', { prompt, image_url: imageUrl || '', tool_type: toolType })
    await loadHistory()
  } catch {}
}

async function deleteHistoryItem(id) {
  try {
    await axios.delete('/api/ai-history/' + id)
    await loadHistory()
    message.success('已删除')
  } catch { message.error('删除失败') }
}

// ====== 压缩 ======
const compressSrc = ref(null)
const compressFile = ref(null)
const compressResult = ref(null)
const compressLoading = ref(false)
const compressQuality = ref(80)
const compressOriginalSize = ref(0)
const compressResultSize = ref(0)

function onCompressFile(e) {
  const f = e.target.files?.[0]
  if (!f) return
  compressResult.value = null
  compressOriginalSize.value = f.size
  loadFile(f, compressSrc, compressFile)
}
function onCompressDrop(e) {
  const f = e.dataTransfer?.files?.[0]
  if (!f) return
  compressResult.value = null
  compressOriginalSize.value = f.size
  loadFile(f, compressSrc, compressFile)
}

async function doCompress() {
  if (!compressSrc.value) return
  compressLoading.value = true
  try {
    const Compressor = (await import('compressorjs')).default
    const result = await new Promise((resolve, reject) => {
      new Compressor(compressFile.value.file || compressFile.value, {
        quality: compressQuality.value / 100,
        success: resolve,
        error: reject,
      })
    })
    compressResult.value = URL.createObjectURL(result)
    compressResultSize.value = result.size
    compressHistory.record(compressResult.value)
    saveToolHistory('图片压缩', '', '压缩')
    message.success('压缩完成')
  } catch (e) {
    message.error('压缩失败: ' + e.message)
  } finally { compressLoading.value = false }
}

function resetCompress() { compressSrc.value = null; compressFile.value = null; compressResult.value = null }

onMounted(() => { loadHistory() })

// ====== 通用 ======
function formatSize(bytes) {
  if (!bytes) return '0 B'
  if (bytes > 1e6) return (bytes / 1e6).toFixed(1) + ' MB'
  if (bytes > 1e3) return (bytes / 1e3).toFixed(0) + ' KB'
  return bytes + ' B'
}

function downloadUrl(url, name) {
  const a = document.createElement('a')
  a.href = url; a.download = name; a.click()
}

async function saveToGallery(url) {
  try {
    const resp = await fetch(url)
    const blob = await resp.blob()
    const form = new FormData()
    form.append('file', blob, 'ai_' + Date.now() + '.png')
    form.append('tags', '快捷工具')
    await axios.post('/api/images/upload', form)
    message.success('已保存到图库')
  } catch { message.error('保存失败') }
}
</script>
