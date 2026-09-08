<template>
  <div style="padding: 20px; max-width: 900px; margin: 0 auto;">
    <h2>🛠️ AI 工具箱</h2>

    <n-tabs v-model:value="tab" type="line" animated>
      <!-- 1. 抠图 -->
      <n-tab-pane name="removebg" tab="✂️ 抠图">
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
                <img :src="removebgResult" style="max-width: 280px; max-height: 280px; border-radius: 8px; border: 1px solid #18a058;" />
              </div>
            </div>
            <div style="margin-top: 12px; display: flex; gap: 8px; justify-content: center;">
              <n-button size="small" @click="downloadUrl(removebgResult, 'removebg.png')">下载</n-button>
              <n-button size="small" @click="saveToGallery(removebgResult)">保存到图库</n-button>
              <n-button size="small" @click="undoBg" :disabled="!bgHistory.canUndo.value">撤销</n-button>
              <n-button size="small" @click="redoBg" :disabled="!bgHistory.canRedo.value">重做</n-button>
              <n-button size="small" @click="resetBg">重新选择</n-button>
            </div>
          </div>
          <template #footer>
            <n-button @click="doRemoveBg" :loading="bgLoading" type="primary" style="width: 100%;" :disabled="!removebgSrc">
              {{ bgLoading ? '处理中（下载模型约10秒）...' : '开始抠图' }}
            </n-button>
          </template>
        </n-card>
      </n-tab-pane>

      <!-- 2. 放大 -->
      <n-tab-pane name="upscale" tab="✨ 变清晰">
        <n-card title="AI 高清放大（4x）">
          <div v-if="!upscaleSrc">
            <div
              @click="$refs.upscaleInput.click()"
              @dragover.prevent
              @drop.prevent="onUpscaleDrop"
              style="border: 2px dashed #d9d9d9; border-radius: 8px; padding: 32px; text-align: center; cursor: pointer; transition: border-color 0.2s;"
              @mouseenter="$event.target.style.borderColor='#18a058'"
              @mouseleave="$event.target.style.borderColor='#d9d9d9'">
              <div style="font-size: 36px; line-height: 1; color: #bbb; margin-bottom: 8px;">+</div>
              <div style="font-size: 13px; color: #999;">请上传图片</div>
              <input ref="upscaleInput" type="file" accept="image/*" style="display:none" @change="onUpscaleFile" />
            </div>
          </div>

          <div v-else>
            <div style="display: flex; gap: 16px; flex-wrap: wrap; justify-content: center;">
              <div style="text-align: center;">
                <div style="font-size: 12px; color: #999; margin-bottom: 4px;">原图</div>
                <img :src="upscaleSrc" style="max-width: 240px; max-height: 240px; border-radius: 8px; border: 1px solid #e5e5e5;" />
              </div>
              <div style="display: flex; align-items: center; font-size: 24px; color: #ccc;">→</div>
              <div style="text-align: center;">
                <div style="font-size: 12px; color: #999; margin-bottom: 4px;">4x 放大</div>
                <img :src="upscaleResult" style="max-width: 240px; max-height: 240px; border-radius: 8px; border: 1px solid #18a058;" />
              </div>
            </div>
            <div style="margin-top: 12px; display: flex; gap: 8px; justify-content: center;">
              <n-button size="small" @click="downloadUrl(upscaleResult, 'upscale.png')">下载</n-button>
              <n-button size="small" @click="saveToGallery(upscaleResult)">保存到图库</n-button>
              <n-button size="small" @click="undoUpscale" :disabled="!upscaleHistory.canUndo.value">撤销</n-button>
              <n-button size="small" @click="redoUpscale" :disabled="!upscaleHistory.canRedo.value">重做</n-button>
              <n-button size="small" @click="resetUpscale">重新选择</n-button>
            </div>
          </div>
          <template #footer>
            <n-button @click="doUpscale" :loading="upscaleLoading" type="primary" style="width: 100%;" :disabled="!upscaleSrc">
              {{ upscaleLoading ? '放大中（约10~20秒）...' : '开始放大' }}
            </n-button>
          </template>
        </n-card>
      </n-tab-pane>

      <!-- 3. 去水印 -->
      <n-tab-pane name="inpaint" tab="🖌️ 去水印">
        <n-card title="涂抹要去除的区域">
          <div v-if="!inpaintResult">
            <div v-if="!inpaintSrc">
              <div
                @click="$refs.inpaintInput.click()"
                @dragover.prevent
                @drop.prevent="onInpaintDrop"
                style="border: 2px dashed #d9d9d9; border-radius: 8px; padding: 32px; text-align: center; cursor: pointer; transition: border-color 0.2s;"
                @mouseenter="$event.target.style.borderColor='#18a058'"
                @mouseleave="$event.target.style.borderColor='#d9d9d9'">
                <div style="font-size: 36px; line-height: 1; color: #bbb; margin-bottom: 8px;">+</div>
                <div style="font-size: 13px; color: #999;">请上传图片</div>
                <input ref="inpaintInput" type="file" accept="image/*" style="display:none" @change="onInpaintFile" />
              </div>
            </div>
            <div v-if="inpaintSrc && !inpaintResult" style="margin-bottom: 16px;">
              <n-button @click="doAutoWatermark" :loading="autoWmLoading" type="primary" secondary block>
                一键自动去水印
              </n-button>
            </div>
            <div v-if="inpaintSrc && !inpaintResult" style="text-align: center;">
              <canvas ref="inpaintCanvas" :width="canvasW" :height="canvasH" style="max-width: 100%; border: 1px solid #e5e5e5; border-radius: 8px; cursor: crosshair;" @mousedown="startPaint" @mousemove="doPaint" @mouseup="endPaint" @mouseleave="endPaint"></canvas>
              <div style="margin-top: 8px; display: flex; gap: 12px; justify-content: center; align-items: center;">
                <span style="font-size: 12px; color: #999;">画笔大小：</span>
                <n-slider v-model:value="brushSize" :min="10" :max="80" :step="5" style="width: 120px;" />
                <n-button size="tiny" @click="undoInpaintStroke" :disabled="!inpaintCanUndo">撤销</n-button>
                <n-button size="tiny" @click="redoInpaintStroke" :disabled="!inpaintCanRedo">重做</n-button>
                <n-button size="tiny" @click="clearMask">清除蒙版</n-button>
              </div>
            </div>
          </div>

          <div v-else>
            <div style="display: flex; gap: 16px; flex-wrap: wrap; justify-content: center;">
              <div style="text-align: center;">
                <div style="font-size: 12px; color: #999; margin-bottom: 4px;">处理前</div>
                <img :src="inpaintSrc" style="max-width: 240px; max-height: 240px; border-radius: 8px; border: 1px solid #e5e5e5;" />
              </div>
              <div style="display: flex; align-items: center; font-size: 24px; color: #ccc;">→</div>
              <div style="text-align: center;">
                <div style="font-size: 12px; color: #999; margin-bottom: 4px;">处理后</div>
                <img :src="inpaintResult" style="max-width: 240px; max-height: 240px; border-radius: 8px; border: 1px solid #18a058;" />
              </div>
            </div>
            <div style="margin-top: 12px; display: flex; gap: 8px; justify-content: center;">
              <n-button size="small" @click="downloadUrl(inpaintResult, 'inpaint.png')">下载</n-button>
              <n-button size="small" @click="saveToGallery(inpaintResult)">保存到图库</n-button>
              <n-button size="small" @click="undoInpaint" :disabled="!inpaintHistory.canUndo.value">撤销</n-button>
              <n-button size="small" @click="redoInpaint" :disabled="!inpaintHistory.canRedo.value">重做</n-button>
              <n-button size="small" @click="resetInpaint">重新选择</n-button>
            </div>
          </div>

          <template #footer>
            <n-button v-if="!inpaintResult && inpaintSrc" @click="doInpaint" :loading="inpaintLoading" type="primary" style="width: 100%;">
              {{ inpaintLoading ? '处理中（约20~40秒）...' : '开始去水印' }}
            </n-button>
          </template>
        </n-card>
      </n-tab-pane>

      <!-- 4. SAM 实时交互分割 -->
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

      <!-- 5. 压缩 -->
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
                <img :src="compressResult" style="max-width: 240px; max-height: 240px; border-radius: 8px; border: 1px solid #18a058;" />
              </div>
            </div>
            <div style="margin-top: 12px; display: flex; gap: 8px; justify-content: center;">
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

const tab = ref('sam')
const history = ref([])

// 各个工具的撤销/重做
const bgHistory = useHistory()
const upscaleHistory = useHistory()
const inpaintHistory = useHistory()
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
    // Filter to show only toolbox operations and recent AI gen
    history.value = r.data.filter(i => i.tool_type).slice(0, 50)
  } catch {}
}

// 撤销/重做函数
function undoBg() { const prev = bgHistory.undo(); if (prev) removebgResult.value = prev }
function redoBg() { const next = bgHistory.redo(); if (next) removebgResult.value = next }
function undoUpscale() { const prev = upscaleHistory.undo(); if (prev) upscaleResult.value = prev }
function redoUpscale() { const next = upscaleHistory.redo(); if (next) upscaleResult.value = next }
function undoInpaint() { const prev = inpaintHistory.undo(); if (prev) inpaintResult.value = prev }
function redoInpaint() { const next = inpaintHistory.redo(); if (next) inpaintResult.value = next }
function undoCompress() { const prev = compressHistory.undo(); if (prev) compressResult.value = prev }
function redoCompress() { const next = compressHistory.redo(); if (next) compressResult.value = next }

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

function removeSamPoint(i) {
  samPointUndoStack.value.push([...samPoints.value])
  samPointRedoStack.value = []
  samPoints.value.splice(i, 1)
  if (samPoints.value.length > 0) {
    triggerSamSegmentation()
  } else {
    samOverlay.value = null; samResult.value = null; samScore.value = 0
  }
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

function loadFile(file, srcRef, fileRef) {
  fileRef.value = file
  const r = new FileReader()
  r.onload = e => { srcRef.value = e.target.result }
  r.readAsDataURL(file)
}

// ====== 抠图 ======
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
    saveToolHistory('抠图', '', '抠图')
    message.success('抠图完成')
  } catch (e) {
    message.error('抠图失败: ' + e.message)
  } finally { bgLoading.value = false }
}

function resetBg() { removebgSrc.value = null; removebgFile.value = null; removebgResult.value = null }

// ====== 放大 ======
const upscaleSrc = ref(null)
const upscaleFile = ref(null)
const upscaleResult = ref(null)
const upscaleLoading = ref(false)

function onUpscaleFile(e) { const f = e.target.files?.[0]; if (f) { upscaleResult.value = null; loadFile(f, upscaleSrc, upscaleFile) } }
function onUpscaleDrop(e) { const f = e.dataTransfer?.files?.[0]; if (f) { upscaleResult.value = null; loadFile(f, upscaleSrc, upscaleFile) } }

async function doUpscale() {
  if (!upscaleSrc.value) return
  upscaleLoading.value = true
  try {
    const form = new FormData()
    form.append('file', upscaleFile.value.file || upscaleFile.value, 'upscale_input.png')
    const upl = await axios.post('/api/images/upload', form)
    const r = await axios.post('/api/ai/upscale-image', { image_url: upl.data.url })
    upscaleResult.value = r.data.image_url
    upscaleHistory.record(upscaleResult.value)
    saveToolHistory('AI 高清放大', r.data.image_url, '变清晰')
    message.success('放大完成')
  } catch (e) {
    message.error('放大失败: ' + (e.response?.data?.detail || e.message))
  } finally { upscaleLoading.value = false }
}

function resetUpscale() { upscaleSrc.value = null; upscaleFile.value = null; upscaleResult.value = null }

// ====== 去水印 ======
const inpaintSrc = ref(null)
const inpaintFile = ref(null)
const inpaintResult = ref(null)
const inpaintLoading = ref(false)
const autoWmLoading = ref(false)
const inpaintCanvas = ref(null)
const canvasW = ref(800)
const canvasH = ref(600)
const brushSize = ref(30)
const isPainting = ref(false)
let origCanvasImg = null
let inpaintMaskCanvas = null
const inpaintUndoStack = ref([])
const inpaintRedoStack = ref([])
const inpaintCanUndo = ref(false)
const inpaintCanRedo = ref(false)

function saveInpaintState() {
  const c = inpaintCanvas.value
  if (!c || !inpaintMaskCanvas) return
  const ctx = c.getContext('2d')
  const mctx = inpaintMaskCanvas.getContext('2d')
  inpaintUndoStack.value.push({
    display: ctx.getImageData(0, 0, canvasW.value, canvasH.value),
    mask: mctx.getImageData(0, 0, canvasW.value, canvasH.value),
  })
  if (inpaintUndoStack.value.length > 30) inpaintUndoStack.value.shift()
  inpaintRedoStack.value = []
  inpaintCanUndo.value = inpaintUndoStack.value.length > 0
  inpaintCanRedo.value = false
}

function undoInpaintStroke() {
  if (inpaintUndoStack.value.length === 0) return
  const c = inpaintCanvas.value
  if (!c || !inpaintMaskCanvas) return
  const ctx = c.getContext('2d')
  const mctx = inpaintMaskCanvas.getContext('2d')
  inpaintRedoStack.value.push({
    display: ctx.getImageData(0, 0, canvasW.value, canvasH.value),
    mask: mctx.getImageData(0, 0, canvasW.value, canvasH.value),
  })
  const state = inpaintUndoStack.value.pop()
  if (state) { ctx.putImageData(state.display, 0, 0); mctx.putImageData(state.mask, 0, 0) }
  inpaintCanUndo.value = inpaintUndoStack.value.length > 0
  inpaintCanRedo.value = true
}

function redoInpaintStroke() {
  if (inpaintRedoStack.value.length === 0) return
  const c = inpaintCanvas.value
  if (!c || !inpaintMaskCanvas) return
  const ctx = c.getContext('2d')
  const mctx = inpaintMaskCanvas.getContext('2d')
  inpaintUndoStack.value.push({
    display: ctx.getImageData(0, 0, canvasW.value, canvasH.value),
    mask: mctx.getImageData(0, 0, canvasW.value, canvasH.value),
  })
  const state = inpaintRedoStack.value.pop()
  if (state) { ctx.putImageData(state.display, 0, 0); mctx.putImageData(state.mask, 0, 0) }
  inpaintCanUndo.value = true
  inpaintCanRedo.value = inpaintRedoStack.value.length > 0
}

function onInpaintFile(e) {
  const f = e.target.files?.[0]
  if (!f) return
  inpaintResult.value = null
  inpaintFile.value = f
  const r = new FileReader()
  r.onload = ev => {
    inpaintSrc.value = ev.target.result
    setTimeout(initInpaintCanvas, 100)
  }
  r.readAsDataURL(f)
}
function onInpaintDrop(e) {
  const f = e.dataTransfer?.files?.[0]
  if (!f) return
  inpaintResult.value = null
  inpaintFile.value = f
  const r = new FileReader()
  r.onload = ev => {
    inpaintSrc.value = ev.target.result
    setTimeout(initInpaintCanvas, 100)
  }
  r.readAsDataURL(f)
}

function initInpaintCanvas() {
  const img = new Image()
  img.onload = () => {
    const maxW = 600
    const scale = img.width > maxW ? maxW / img.width : 1
    canvasW.value = Math.round(img.width * scale)
    canvasH.value = Math.round(img.height * scale)
    setTimeout(() => {
      const c = inpaintCanvas.value
      if (!c) return
      const ctx = c.getContext('2d')
      ctx.drawImage(img, 0, 0, canvasW.value, canvasH.value)
      origCanvasImg = ctx.getImageData(0, 0, canvasW.value, canvasH.value)

      // 初始化隐藏蒙版（全黑）
      inpaintMaskCanvas = document.createElement('canvas')
      inpaintMaskCanvas.width = canvasW.value
      inpaintMaskCanvas.height = canvasH.value
    }, 50)
  }
  img.src = inpaintSrc.value
}

function getCanvasPos(e) {
  const c = inpaintCanvas.value
  const rect = c.getBoundingClientRect()
  const scaleX = canvasW.value / rect.width
  const scaleY = canvasH.value / rect.height
  return { x: Math.round((e.clientX - rect.left) * scaleX), y: Math.round((e.clientY - rect.top) * scaleY) }
}

function startPaint(e) {
  if (inpaintLoading.value || autoWmLoading.value) return
  // 画之前保存状态
  saveInpaintState()
  isPainting.value = true
  paintAt(e)
}

function doPaint(e) {
  if (!isPainting.value || inpaintLoading.value || autoWmLoading.value) return
  paintAt(e)
}

function endPaint() { isPainting.value = false }

function paintAt(e) {
  const c = inpaintCanvas.value
  if (!c) return
  const ctx = c.getContext('2d')
  const pos = getCanvasPos(e)
  const r = brushSize.value / 2
  // 显示画布：半透明白
  ctx.fillStyle = 'rgba(255, 255, 255, 0.9)'
  ctx.beginPath()
  ctx.arc(pos.x, pos.y, r, 0, Math.PI * 2)
  ctx.fill()
  // 隐藏蒙版：纯白
  if (inpaintMaskCanvas) {
    const mctx = inpaintMaskCanvas.getContext('2d')
    mctx.fillStyle = 'white'
    mctx.beginPath()
    mctx.arc(pos.x, pos.y, r, 0, Math.PI * 2)
    mctx.fill()
  }
}

function clearMask() {
  const c = inpaintCanvas.value
  if (!c || !origCanvasImg) return
  const ctx = c.getContext('2d')
  ctx.putImageData(origCanvasImg, 0, 0)
  if (inpaintMaskCanvas) {
    inpaintMaskCanvas.getContext('2d').clearRect(0, 0, canvasW.value, canvasH.value)
  }
}

async function doAutoWatermark() {
  if (!inpaintSrc.value || !inpaintFile.value) { message.warning('请先上传图片'); return }
  autoWmLoading.value = true
  try {
    const form = new FormData()
    form.append('file', inpaintFile.value, inpaintFile.value.name || 'wm.png')
    const upl = await axios.post('/api/images/upload', form)
    const resp = await axios.post('/api/ai/auto-watermark', { image_url: upl.data.url })
    inpaintResult.value = resp.data.image_url
    inpaintHistory.record(inpaintResult.value)
    saveToolHistory('一键去水印', resp.data.image_url, '去水印')
    message.success('一键去水印完成')
  } catch (e) {
    message.error('去水印失败: ' + (e.response?.data?.detail || e.message))
  } finally { autoWmLoading.value = false }
}

async function doInpaint() {
  inpaintLoading.value = true
  try {
    // Upload original file
    const form = new FormData()
    form.append('file', inpaintFile.value.file || inpaintFile.value, 'inpaint_input.png')
    const upl = await axios.post('/api/images/upload', form)
    
    // Get mask as blob from canvas
    const c = inpaintCanvas.value
    // 从隐藏蒙版获取纯黑白 mask
    const maskSrc = inpaintMaskCanvas || c
    const blob = await new Promise(resolve => maskSrc.toBlob(resolve, 'image/png'))
    const maskForm = new FormData()
    maskForm.append('file', blob, 'mask.png')
    const maskUpl = await axios.post('/api/images/upload', maskForm)

    const resp = await axios.post('/api/ai/inpaint-image', {
      image_url: upl.data.url,
      mask_url: maskUpl.data.url,
      prompt: '',
      denoise: 0.65,
    })
    inpaintResult.value = resp.data.image_url
    inpaintHistory.record(inpaintResult.value)
    saveToolHistory('去水印', resp.data.image_url, '去水印')
    message.success('去水印完成')
  } catch (e) {
    message.error('去水印失败: ' + (e.response?.data?.detail || e.message))
  } finally { inpaintLoading.value = false }
}

function resetInpaint() { inpaintSrc.value = null; inpaintFile.value = null; inpaintResult.value = null; inpaintMaskCanvas = null }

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
    form.append('tags', 'AI工具箱')
    await axios.post('/api/images/upload', form)
    message.success('已保存到图库')
  } catch { message.error('保存失败') }
}
</script>
