<template>
  <div class="wb-panel">
    <AiBindingHint function-name="image_generation" label="生图" />

    <div style="display:flex;align-items:center;gap:8px;margin-bottom:12px;flex-wrap:wrap;">
      <n-radio-group v-model:value="mode" size="small" style="margin-right:8px;">
        <n-radio-button value="workflow">工作流</n-radio-button>
        <n-radio-button value="flow">流程</n-radio-button>
      </n-radio-group>
      <n-button size="small" @click="loadAll" :loading="loading">刷新</n-button>
      <n-button size="small" secondary @click="openComfyUI">在 ComfyUI 中打开</n-button>
    </div>

    <!-- D9：插件状态可见（ComfyUI / 云端 / SAM），别等点了才报错 -->
    <div class="wb-status">
      <span v-for="m in aiMethods" :key="m.id" class="wb-st" :class="m.available ? 'on' : 'off'"
            :title="m.detail ? statusDetail(m) : m.description">
        <i class="wb-dot"></i>{{ m.name }}<b>{{ m.available ? '可用' : '不可用' }}</b>
        <em v-if="!m.available">{{ m.description }}</em>
      </span>
      <span v-if="!aiMethods.length" class="wb-st off"><i class="wb-dot"></i>状态未知<em>点「刷新」重试</em></span>
    </div>

    <!-- 画廊卡片 -->
    <div v-if="!selected" class="wb-grid">
      <div v-for="it in shownItems" :key="it.kind + it.id" class="wb-card" :class="{ disabled: it.available === false }"
        @click="pick(it)">
        <div class="wb-card-title">
          <n-tag size="tiny" :type="it.kind === 'flow' ? 'success' : 'info'" style="margin-right:6px;">
            {{ it.kind === 'flow' ? '流程' : '工作流' }}</n-tag>
          {{ it.name || it.id }}
        </div>
        <div class="wb-card-desc">{{ it.desc || '' }}</div>
        <div class="wb-card-meta">
          <span v-if="it.kind === 'flow'">步骤：{{ (it.step_names || []).join(' → ') }}</span>
          <span v-else>分类：{{ it.category || '未分类' }}</span>
          <n-tag v-if="it.available === false" size="tiny" type="error" style="margin-left:6px;">缺节点</n-tag>
        </div>
      </div>
      <div v-if="shownItems.length === 0 && !loading" style="color:#999;padding:24px;">
        没有可显示的{{ mode === 'flow' ? '流程' : '工作流' }}
      </div>
    </div>

    <!-- 参数表单 -->
    <div v-else>
      <n-card size="small" style="margin-bottom:12px;">
        <div style="display:flex;align-items:center;justify-content:space-between;">
          <div>
            <n-tag size="tiny" :type="selected.kind === 'flow' ? 'success' : 'info'" style="margin-right:6px;">
              {{ selected.kind === 'flow' ? '流程' : '工作流' }}</n-tag>
            <b>{{ selected.name || selected.id }}</b>
            <div style="font-size:12px;color:#888;margin-top:4px;">{{ selected.desc || '' }}</div>
          </div>
          <div style="display:flex;gap:8px;align-items:center;">
            <n-button size="small" tertiary @click="pushToComfyUI" :loading="pushing"
              :disabled="selected.available === false" title="把当前参数值的节点图写进 ComfyUI 的工作流列表，去 ComfyUI 里打开编辑">
              发送到 ComfyUI</n-button>
            <n-button size="small" @click="deselect">返回画廊</n-button>
          </div>
        </div>
      </n-card>

      <n-alert v-if="selected.available === false" type="error" style="margin-bottom:10px;">
        缺少节点：{{ (selected.missing_nodes || []).join('、') }}。请安装对应自定义节点包并重启 ComfyUI。
      </n-alert>

      <!-- 入口图（流程的原图，entry 参数从分步表单提出来单独放） -->
      <n-card v-if="entryParam" size="small" title="入口图（原图）" style="margin-bottom:10px;">
        <div style="display:flex;align-items:center;gap:10px;">
          <img v-if="vals[pk(entryParam.step, entryParam.p)]" :src="vals[pk(entryParam.step, entryParam.p)]?.url"
            style="width:96px;height:96px;object-fit:cover;border-radius:6px;border:1px solid #eee;" />
          <div>
            <n-button size="small" @click="openPickerFor(entryParam)">从图库选择</n-button>
            <n-button v-if="vals[pk(entryParam.step, entryParam.p)]" size="small" secondary style="margin-left:6px;"
              @click="vals[pk(entryParam.step, entryParam.p)] = null">清除</n-button>
          </div>
        </div>
      </n-card>

      <!-- 分步参数 -->
      <n-card v-for="step in formSteps" :key="step.step" size="small" style="margin-bottom:10px;">
        <template #header>
          <span style="font-size:13px;">{{ step.label }}</span>
          <span style="font-size:11px;color:#999;margin-left:8px;">{{ step.desc }}</span>
        </template>
        <n-form label-placement="left" label-width="auto" size="small">
          <n-form-item v-for="p in visibleParams(step)" :key="pk(step, p)" :label="p.label || p.key">
            <div v-if="p.type === 'textarea'" style="width:100%;">
              <n-input v-model:value="vals[pk(step, p)]" type="textarea" :rows="2"
                :placeholder="isPromptParam(p) ? '可用中文简单描述，点右侧「AI 润色」自动转成英文生图提示词' : (p.required ? '（必填）' : '')" />
              <n-button v-if="isPromptParam(p)" size="tiny" secondary style="margin-top:4px;"
                :loading="polishing[pk(step, p)]" @click="polishPrompt(step, p)">
                ✨ AI 润色（中文→英文提示词）
              </n-button>
            </div>
            <n-input-number v-else-if="p.type === 'int'" v-model:value="vals[pk(step, p)]"
              :min="p.min ?? undefined" :max="p.max ?? undefined" style="width:160px;" />
            <n-input-number v-else-if="p.type === 'float'" v-model:value="vals[pk(step, p)]" :step="0.1"
              :min="p.min ?? undefined" :max="p.max ?? undefined" style="width:160px;" />
            <n-input v-else-if="p.type === 'size'" v-model:value="vals[pk(step, p)]" placeholder="1024x1024" style="width:160px;" />
            <div v-else-if="p.type === 'seed'" style="display:flex;gap:6px;">
              <n-input-number v-model:value="vals[pk(step, p)]" :min="0" style="width:160px;" placeholder="留空=随机" />
              <n-button size="tiny" @click="vals[pk(step, p)] = null">随机</n-button>
            </div>
            <n-select v-else-if="p.type && p.type.startsWith('enum')" v-model:value="vals[pk(step, p)]"
              :options="enumOpts(p)" :loading="enumLoading[p.type]" style="width:220px;" filterable tag />
            <div v-else-if="p.type === 'image' || (p.type === 'mask' && p !== primaryMask(step))" style="display:flex;align-items:center;gap:8px;">
              <img v-if="vals[pk(step, p)]" :src="vals[pk(step, p)]?.url"
                style="width:56px;height:56px;object-fit:cover;border-radius:4px;border:1px solid #eee;" />
              <span v-else style="color:#999;font-size:12px;">未选择</span>
              <n-button size="tiny" @click="openPickerFor({ step, p })">从图库选择</n-button>
              <n-button v-if="vals[pk(step, p)]" size="tiny" secondary @click="vals[pk(step, p)] = null">清除</n-button>
            </div>
            <n-switch v-else-if="p.type === 'bool'" v-model:value="vals[pk(step, p)]" />
            <n-input v-else v-model:value="vals[pk(step, p)]" style="width:220px;" />
            <span v-if="p.required" style="color:#d03050;margin-left:2px;">*</span>
          </n-form-item>
        </n-form>

        <!-- 遮罩涂抹画布（AI 工具箱原版：白色=要抹掉的区域） -->
        <div v-if="primaryMask(step)" style="margin-top:10px;">
          <div style="font-size:12px;color:#666;margin-bottom:6px;">
            {{ primaryMask(step).label || primaryMask(step).key }}：在图上涂抹要去掉的区域（白色=抹掉）
          </div>
          <div v-if="paintSrc(step)" style="text-align:center;">
            <n-button size="tiny" secondary style="margin-bottom:8px;" :loading="autoWmLoading" @click="doAutoWatermark(step)">
              一键自动去水印
            </n-button>
            <canvas ref="paintCanvas" :width="canvasW" :height="canvasH"
              style="max-width:100%;border:1px solid #e5e5e5;border-radius:8px;cursor:crosshair;"
              @mousedown="startPaint" @mousemove="doPaint" @mouseup="endPaint" @mouseleave="endPaint"></canvas>
            <div style="margin-top:8px;display:flex;gap:12px;justify-content:center;align-items:center;flex-wrap:wrap;">
              <span style="font-size:12px;color:#999;">画笔大小：</span>
              <n-slider v-model:value="brushSize" :min="10" :max="80" :step="5" style="width:120px;" />
              <n-button size="tiny" @click="undoPaintStroke" :disabled="!paintCanUndo">撤销</n-button>
              <n-button size="tiny" @click="redoPaintStroke" :disabled="!paintCanRedo">重做</n-button>
              <n-button size="tiny" @click="clearPaintMask">清除蒙版</n-button>
              <n-button size="tiny" @click="openPickerFor({ step, p: primaryMask(step) })">改用图库遮罩</n-button>
            </div>
            <div v-if="vals[pk(step, primaryMask(step))]" style="margin-top:6px;font-size:12px;color:#18a058;">
              当前使用图库遮罩（涂抹将被忽略）·
              <a href="javascript:;" @click="vals[pk(step, primaryMask(step))] = null">改回涂抹</a>
            </div>
          </div>
          <div v-else style="color:#999;font-size:12px;">请先选择图片（入口图或本步的图片参数），再涂抹遮罩</div>
        </div>
      </n-card>

      <div style="display:flex;gap:8px;">
        <n-button type="primary" :loading="running" :disabled="selected.available === false || !comfyRunning" @click="run">
          {{ running ? '执行中…' : '开始执行' }}
        </n-button>
        <n-button @click="resetForm">重置参数</n-button>
      </div>
      <!-- ComfyUI 没起时以前点「开始执行」只是转一圈然后报一个 ComfyUI 内部错，
           用户看不出是环境问题（第 59 批 F4）。这里直接说清楚。 -->
      <div v-if="!comfyRunning" class="wb-offline">
        ComfyUI 没有在运行，执行会失败。请先启动 ComfyUI（启动器会一并拉起），再点「刷新」。
      </div>

      <n-alert v-if="job" :type="job.status === 'done' ? 'success' : job.status === 'error' ? 'error' : 'info'"
        style="margin-top:12px;">
        <template v-if="job.status === 'running'">执行中（可离开此页，产物会自动进图库）…</template>
        <template v-else-if="job.status === 'error'">{{ job.error }}</template>
        <template v-else>完成，产物 {{ (job.images || []).length }} 张已入库。</template>
      </n-alert>

      <div v-if="job && job.images && job.images.length" style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">
        <div v-for="(img, i) in job.images" :key="i" style="text-align:center;">
          <img :src="img.url" style="width:140px;height:140px;object-fit:contain;background:#f7f7f7;border-radius:6px;border:1px solid #eee;" />
          <div style="margin-top:4px;">
            <n-button size="tiny" @click="download(img.url)">下载</n-button>
          </div>
        </div>
      </div>

      <n-alert v-if="job && job.warnings && job.warnings.length" type="warning" style="margin-top:10px;">
        <div v-for="(w, i) in job.warnings" :key="i">{{ w }}</div>
      </n-alert>
    </div>

    <!-- 图库选择弹窗 -->
    <n-modal v-model:show="showPicker" preset="card" title="从图库选择" style="width:640px;">
      <GalleryPicker :columns="4" @select="onPick" />
    </n-modal>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import axios from 'axios'
import { useMessage } from 'naive-ui'
import GalleryPicker from './GalleryPicker.vue'
import AiBindingHint from './AiBindingHint.vue'

const message = useMessage()
// C1（休整批C，DSH P0-2 修正方案）：从图库「去生图」跳 /ai?workflowId=img2img&imageId=X 进来。
// entryParam 在用户先选工作流后才诞生、本组件是自治组件不接受外部注入——所以预选/预填
// 必须在本组件内、列表加载后自行完成：选中指定工作流 → pick() 拿到 entryParam →
// 用 imageId 调 /api/images/{id} 取 filepath 按 onPick 同款格式 {url,value} 填入。
const props = defineProps({
  initialWorkflowId: { type: [String, Number], default: '' },
  initialImageId: { type: [String, Number], default: '' },
})
// 会审补（2026-10-25）：原来用一次性布尔，同路由只改 query（图库改成抽屉/弹层后就会出现）
// 时组件被复用 → 第二次「去生图」静默无效。改成按"workflowId|imageId"签名去重。
let lastConsumedSig = ''
const mode = ref('workflow')
const loading = ref(false)
const comfyRunning = ref(true)
// D9：插件/服务实时状态（/api/ai/status 已在后端检测 ComfyUI 与 SAM）
const aiMethods = ref([])

function statusDetail (m) {
  const d = m.detail || {}
  return Object.keys(d).length
    ? JSON.stringify(d, null, 0).replace(/[{}"]/g, '').replace(/,/g, ' · ')
    : (m.description || '')
}

/**
 * 状态带数据（ComfyUI / 云端生图 / 抠图）。
 * ⚠️ 失败要重试一次：后端同时在跑一次"假 Key 生成"时，/api/ai/status 会被堵住几秒，
 * 前端 axios 超时后只会得到"状态未知"——用户看到的是一条没有信息的黄条，还以为模型全挂了。
 * 重试一次基本就回来了；仍失败才显示"状态未知 + 点刷新"。
 */
async function loadStatus (retry = 1) {
  try {
    const r = await axios.get('/api/ai/status')
    const list = (r.data && r.data.methods) || []
    if (!list.length && retry > 0) {
      await new Promise((ok) => setTimeout(ok, 1200))
      return loadStatus(retry - 1)
    }
    aiMethods.value = list
  } catch (e) {
    if (retry > 0) {
      await new Promise((ok) => setTimeout(ok, 1200))
      return loadStatus(retry - 1)
    }
    aiMethods.value = []
  }
}
const workflows = ref([])
const flows = ref([])
// ComfyUI 真实基址（由 /api/workflows 带回）。以前两处写死 127.0.0.1:8188，
// 端口一改就打开空白页，用户却以为 ComfyUI 挂了（第 59 批 F4）。
const comfyUrl = ref('')
const selected = ref(null)
const formSteps = ref([])
const entryParam = ref(null)       // {step, p} 入口图参数（从表单里提出来）
const vals = ref({})               // key=`step.id::p.key` -> 值（image/mask 存 {url,value}）
const enumCache = ref({})
const enumLoading = ref({})
const showPicker = ref(false)
const pickerTarget = ref(null)     // {step,p} 或 {step,p,entry:true}
const running = ref(false)
const job = ref(null)
let pollTimer = null

const shownItems = computed(() => (mode.value === 'flow' ? flows.value : workflows.value))
const pk = (step, p) => `${step.step}::${p.key}`

onMounted(() => { loadAll(); loadStatus() })
onBeforeUnmount(() => { if (pollTimer) { clearInterval(pollTimer); pollTimer = null } })
watch(mode, () => { if (selected.value) deselect() })
// query（props）变化 → 重新消费一次（签名相同则跳过，避免重复压帧/重复预填）
watch(() => `${props.initialWorkflowId || ''}|${props.initialImageId || ''}`, () => { consumeInitial() })

async function loadAll() {
  loading.value = true
  loadStatus()
  try {
    const [w, f] = await Promise.all([axios.get('/api/workflows'), axios.get('/api/flows')])
    workflows.value = (w.data.workflows || []).map(x => ({ ...x, kind: 'workflow' }))
    flows.value = (f.data.flows || []).map(x => ({ ...x, kind: 'flow' }))
    comfyRunning.value = !!((w.data && w.data.comfyui_running) || (f.data && f.data.comfyui_running))
    comfyUrl.value = (w.data && w.data.comfyui_url) || (f.data && f.data.comfyui_url) || ''
  } catch (e) {
    message.error('加载列表失败：' + (e.response?.data?.detail || e.message))
  } finally {
    loading.value = false
  }
  await consumeInitial()
}

// C1：找「承接送进来的图」的槽位——优先流程的 entry 入口图（flows meta 的 entry 字段，
// pick() 已提出为 entryParam）；工作流没有 entry 概念，其图参数只是普通 type=image
// （img2img 的「原图」），所以退化取表单里第一个 image 参数。两者都没有则返回 null。
function findImageSlot() {
  if (entryParam.value) return entryParam.value
  for (const step of formSteps.value) {
    for (const p of step.params || []) {
      if (p.type === 'image') return { step, p }
    }
  }
  return null
}

// C1：消费一次「图库送生图」的预选/预填（在列表就绪后）
async function consumeInitial() {
  if (!props.initialWorkflowId) return
  const sig = `${props.initialWorkflowId || ''}|${props.initialImageId || ''}`
  if (sig === lastConsumedSig) return
  lastConsumedSig = sig
  const it = workflows.value.find(x => String(x.id) === String(props.initialWorkflowId))
  if (!it) {
    message.warning('指定的工作流不存在：' + props.initialWorkflowId)
    return
  }
  await pick(it)
  const slot = findImageSlot()
  if (props.initialImageId && slot) {
    try {
      const r = await axios.get('/api/images/' + props.initialImageId)
      const fp = (r.data.filepath || '').replace(/\\/g, '/')
      // 与 onPick 同款：filepath 相对路径直接作 url/value（后端注入吃 /uploads/ 前缀）
      vals.value[pk(slot.step, slot.p)] = { url: fp, value: fp }
      message.success('已带入图库图片，调好参数即可执行')
    } catch {
      message.warning('图库图片加载失败，请手动从图库选择')
    }
  } else if (props.initialImageId) {
    message.warning('该工作流没有图片输入位，请手动选择')
  }
}

async function pick(it) {
  if (it.available === false) {
    message.warning('缺少节点，无法执行：' + (it.missing_nodes || []).join('、'))
    return
  }
  selected.value = it
  try {
    const r = await axios.get(it.kind === 'flow' ? `/api/flows/${it.id}` : `/api/workflows/${it.id}/form`)
    formSteps.value = r.data.form || []
    const v = {}
    for (const step of formSteps.value) for (const p of step.params || []) {
      v[pk(step, p)] = p.default ?? (p.type === 'bool' ? false : null)
    }
    vals.value = v
    // entry 参数（流程的原图）从分步里提出来单独展示
    entryParam.value = null
    for (const step of formSteps.value) for (const p of step.params || []) {
      if (p.entry) entryParam.value = { step, p }
      if (p.type && p.type.startsWith('enum:')) ensureEnum(p.type)
    }
    job.value = null
    nextTick(maybeInitPaint)
  } catch (e) {
    message.error('读取参数失败：' + (e.response?.data?.detail || e.message))
    selected.value = null
    formSteps.value = []
  }
}

function visibleParams(step) {
  return (step.params || []).filter(p => !(entryParam.value && entryParam.value.p === p))
}

// ====== AI 润色提示词（中文描述 → 英文 SD 提示词，治"中文提示词模型看不懂"） ======
const polishing = ref({})

function isPromptParam(p) {
  return p.type === 'textarea' && /prompt|提示词/i.test((p.label || '') + (p.key || ''))
    && !/negativ|负向/i.test((p.label || '') + (p.key || ''))
}

async function polishPrompt(step, p) {
  const key = pk(step, p)
  const desc = (vals.value[key] || '').trim()
  if (!desc) { message.warning('先写一句想要的画面描述'); return }
  polishing.value = { ...polishing.value, [key]: true }
  try {
    // 步骤名带"图生图"→ img2img 模式（保留原图元素），否则 txt2img
    const mode = /图生图|img2img/i.test(step.label || '') ? 'img2img' : 'txt2img'
    const r = await axios.post('/api/ai/generate-prompt', { description: desc, mode })
    if (r.data.prompt) {
      vals.value[key] = r.data.prompt
      message.success('已润色为英文提示词')
    } else {
      message.warning('润色返回为空（检查「设置 → AI 模型」是否配置并绑定了对话模型）')
    }
  } catch (e) {
    message.error('润色失败：' + (e.response?.data?.detail || e.message))
  } finally {
    polishing.value = { ...polishing.value, [key]: false }
  }
}

// ====== 遮罩涂抹画布（AI 工具箱原版逻辑） ======
const paintCanvas = ref(null)
const canvasW = ref(800)
const canvasH = ref(600)
const brushSize = ref(30)
const isPainting = ref(false)
let origCanvasImg = null
let paintMaskCanvas = null
const paintUndoStack = ref([])
const paintRedoStack = ref([])
const paintCanUndo = ref(false)
const paintCanRedo = ref(false)
const autoWmLoading = ref(false)
const paintInitializedFor = ref('')   // 已初始化画布的图片来源 url，换图时重置
// 涂抹画布是**单例**（页面上只有一个 canvas）。记下它归属于哪一步的哪个 mask，
// 避免将来某个流程出现两个 mask 参数时，把同一张涂抹图悄悄塞给两个节点（第 59 批 F4）。
const paintOwnerKey = ref('')

function getPaintEl() {
  const v = paintCanvas.value
  if (!v) return null
  return Array.isArray(v) ? v[0] : v
}

function primaryMask(step) {
  return (step.params || []).find(p => p.type === 'mask') || null
}

function paintSrc(step) {
  // 画布底图 = 该步的 image 参数值，或流程入口图
  for (const p of step.params || []) {
    if (p.type === 'image') {
      const v = vals.value[pk(step, p)]
      if (v && v.url) return v.url
    }
  }
  // 入口图（流程级的原图）：以前这里有两个**完全相同**的分支
  // （一个多判 `entryParam.step === step.step`，但紧接着又无条件执行同一段），
  // 等于白写一遍。效果是：任何一步都能拿入口图当底图 —— 这是对的，保留语义、删掉重复。
  if (entryParam.value) {
    const v = vals.value[pk(entryParam.value.step, entryParam.value.p)]
    if (v && v.url) return v.url
  }
  return null
}

function maybeInitPaint() {
  for (const step of formSteps.value) {
    if (!primaryMask(step)) continue
    const src = paintSrc(step)
    if (src && src !== paintInitializedFor.value) {
      paintInitializedFor.value = src
      paintOwnerKey.value = pk(step, primaryMask(step))
      initPaintCanvas(src)
      return
    }
  }
}

function initPaintCanvas(src) {
  const img = new Image()
  img.onload = () => {
    const maxW = 800
    const scale = img.width > maxW ? maxW / img.width : 1
    canvasW.value = Math.round(img.width * scale)
    canvasH.value = Math.round(img.height * scale)
    setTimeout(() => {
      const c = getPaintEl()
      if (!c) return
      const ctx = c.getContext('2d')
      ctx.drawImage(img, 0, 0, canvasW.value, canvasH.value)
      origCanvasImg = ctx.getImageData(0, 0, canvasW.value, canvasH.value)
      paintMaskCanvas = document.createElement('canvas')
      paintMaskCanvas.width = canvasW.value
      paintMaskCanvas.height = canvasH.value
      paintUndoStack.value = []
      paintRedoStack.value = []
      paintCanUndo.value = false
      paintCanRedo.value = false
    }, 50)
  }
  img.src = src
}

function savePaintState() {
  const c = getPaintEl()
  if (!c || !paintMaskCanvas) return
  const ctx = c.getContext('2d')
  const mctx = paintMaskCanvas.getContext('2d')
  paintUndoStack.value.push({
    display: ctx.getImageData(0, 0, canvasW.value, canvasH.value),
    mask: mctx.getImageData(0, 0, canvasW.value, canvasH.value),
  })
  if (paintUndoStack.value.length > 30) paintUndoStack.value.shift()
  paintRedoStack.value = []
  paintCanUndo.value = paintUndoStack.value.length > 0
  paintCanRedo.value = false
}

function undoPaintStroke() {
  if (paintUndoStack.value.length === 0) return
  const c = getPaintEl()
  if (!c || !paintMaskCanvas) return
  const ctx = c.getContext('2d')
  const mctx = paintMaskCanvas.getContext('2d')
  paintRedoStack.value.push({
    display: ctx.getImageData(0, 0, canvasW.value, canvasH.value),
    mask: mctx.getImageData(0, 0, canvasW.value, canvasH.value),
  })
  const state = paintUndoStack.value.pop()
  if (state) { ctx.putImageData(state.display, 0, 0); mctx.putImageData(state.mask, 0, 0) }
  paintCanUndo.value = paintUndoStack.value.length > 0
  paintCanRedo.value = true
}

function redoPaintStroke() {
  if (paintRedoStack.value.length === 0) return
  const c = getPaintEl()
  if (!c || !paintMaskCanvas) return
  const ctx = c.getContext('2d')
  const mctx = paintMaskCanvas.getContext('2d')
  paintUndoStack.value.push({
    display: ctx.getImageData(0, 0, canvasW.value, canvasH.value),
    mask: mctx.getImageData(0, 0, canvasW.value, canvasH.value),
  })
  const state = paintRedoStack.value.pop()
  if (state) { ctx.putImageData(state.display, 0, 0); mctx.putImageData(state.mask, 0, 0) }
  paintCanUndo.value = true
  paintCanRedo.value = paintRedoStack.value.length > 0
}

function getCanvasPos(e) {
  const c = getPaintEl()
  const rect = c.getBoundingClientRect()
  const scaleX = canvasW.value / rect.width
  const scaleY = canvasH.value / rect.height
  return { x: Math.round((e.clientX - rect.left) * scaleX), y: Math.round((e.clientY - rect.top) * scaleY) }
}

function startPaint(e) {
  if (running.value || autoWmLoading.value) return
  savePaintState()
  isPainting.value = true
  paintAt(e)
}

function doPaint(e) {
  if (!isPainting.value || running.value || autoWmLoading.value) return
  paintAt(e)
}

function endPaint() { isPainting.value = false }

function paintAt(e) {
  const c = getPaintEl()
  if (!c) return
  const ctx = c.getContext('2d')
  const pos = getCanvasPos(e)
  const r = brushSize.value / 2
  ctx.fillStyle = 'rgba(255, 255, 255, 0.9)'
  ctx.beginPath()
  ctx.arc(pos.x, pos.y, r, 0, Math.PI * 2)
  ctx.fill()
  if (paintMaskCanvas) {
    const mctx = paintMaskCanvas.getContext('2d')
    mctx.fillStyle = 'white'
    mctx.beginPath()
    mctx.arc(pos.x, pos.y, r, 0, Math.PI * 2)
    mctx.fill()
  }
}

function clearPaintMask() {
  const c = getPaintEl()
  if (!c || !origCanvasImg) return
  const ctx = c.getContext('2d')
  ctx.putImageData(origCanvasImg, 0, 0)
  if (paintMaskCanvas) {
    paintMaskCanvas.getContext('2d').clearRect(0, 0, canvasW.value, canvasH.value)
  }
  savePaintState()
}

async function doAutoWatermark(step) {
  const src = paintSrc(step)
  if (!src) { message.warning('请先选择图片'); return }
  autoWmLoading.value = true
  try {
    const resp = await axios.post('/api/ai/auto-watermark', { image_url: src })
    if (resp.data?.error || !resp.data?.image_url) { message.error(resp.data?.error || '去水印未返回图片'); return }
    job.value = { status: 'done', images: [{ url: resp.data.image_url }], warnings: [] }
    message.success('一键去水印完成')
  } catch (e) {
    message.error('去水印失败: ' + (e.response?.data?.detail || e.message))
  } finally { autoWmLoading.value = false }
}

async function uploadPaintMask() {
  // 把隐藏蒙版画布导出 PNG 并上传，返回 {url, value}；没涂抹返回 null
  if (!paintMaskCanvas) return null
  const mctx = paintMaskCanvas.getContext('2d')
  const data = mctx.getImageData(0, 0, canvasW.value, canvasH.value).data
  let painted = false
  for (let i = 0; i < data.length; i += 4) {
    if (data[i] > 200) { painted = true; break }
  }
  if (!painted) return null
  const blob = await new Promise(resolve => paintMaskCanvas.toBlob(resolve, 'image/png'))
  const form = new FormData()
  form.append('file', blob, 'paint_mask_' + Date.now() + '.png')
  const r = await axios.post('/api/images/upload', form)
  return { url: r.data.url, value: r.data.url }
}

function deselect() {
  selected.value = null
  formSteps.value = []
  entryParam.value = null
  vals.value = {}
  job.value = null
  resetPaintState()
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
}

function resetForm() {
  for (const step of formSteps.value) for (const p of step.params || []) {
    vals.value[pk(step, p)] = p.default ?? (p.type === 'bool' ? false : null)
  }
  resetPaintState()
  nextTick(maybeInitPaint)
}

function resetPaintState() {
  paintInitializedFor.value = ''
  paintOwnerKey.value = ''
  origCanvasImg = null
  paintMaskCanvas = null
  paintUndoStack.value = []
  paintRedoStack.value = []
  paintCanUndo.value = false
  paintCanRedo.value = false
}

function enumOpts(p) {
  if (p.type === 'enum') return (p.options || []).map(o => ({ label: String(o), value: o }))
  return enumCache.value[p.type] || []
}

async function ensureEnum(kind) {
  if (enumCache.value[kind]) return
  enumLoading.value[kind] = true
  try {
    const short = kind.split(':')[1]
    const r = await axios.get(`/api/workflows/enums/${short}`)
    enumCache.value[kind] = (r.data.options || []).map(o => ({ label: String(o), value: o }))
    if (!(r.data.options || []).length) message.warning(`「${short}」模型列表为空——请确认外置盘已接入并重启 ComfyUI`)
  } catch (e) {
    message.error('读取枚举失败：' + (e.response?.data?.detail || e.message))
    enumCache.value[kind] = []
  } finally { enumLoading.value[kind] = false }
}

function openPickerFor(target) { pickerTarget.value = target; showPicker.value = true }
function onPick(img) {
  showPicker.value = false
  const t = pickerTarget.value
  if (!t) return
  vals.value[pk(t.step, t.p)] = { url: img.filepath, value: img.filepath }
  nextTick(maybeInitPaint)
}

// ComfyUI 基址：优先用后端带回的真实地址，兜底才是老默认值
function comfyBase() { return comfyUrl.value || 'http://127.0.0.1:8188' }
function openComfyUI() { window.open(comfyBase(), '_blank') }
const pushing = ref(false)
async function pushToComfyUI() {
  // 把当前参数值的工作流写进 ComfyUI 的 Workflows（content_studio 文件夹），再开 ComfyUI
  if (!selected.value) return
  pushing.value = true
  try {
    const body = collectBody({})
    const url = selected.value.kind === 'flow'
      ? `/api/flows/${selected.value.id}/push_comfyui`
      : `/api/workflows/${selected.value.id}/push_comfyui`
    const r = await axios.post(url, body)
    window.open(r.data.comfyui_url || comfyBase(), '_blank')
    message.success('已发送到 ComfyUI：左侧 Workflows → content_studio 文件夹里点开即可')
  } catch (e) {
    message.error('发送失败：' + (e.response?.data?.detail || e.message))
  } finally { pushing.value = false }
}
function download(url) {
  const a = document.createElement('a'); a.href = url; a.download = 'wf_' + Date.now() + '.png'; a.click()
}

// 表单值 → 提交体（run 与 pushToComfyUI 共用）：流程=按步嵌套，工作流=平铺 key
function collectBody(paintedMasks) {
  const body = {}
  const valOf = (step, p) => paintedMasks[pk(step, p)] || vals.value[pk(step, p)]
  if (selected.value.kind === 'flow') {
    for (const step of formSteps.value) {
      const bag = {}
      for (const p of step.params || []) {
        const v = valOf(step, p)
        if (v == null || v === '') continue
        if (p.type === 'image' || p.type === 'mask') {
          if (v.value) {
            bag[p.key] = v.value
            if (p.entry) body.image = v.value
          }
        } else bag[p.key] = v
      }
      if (Object.keys(bag).length) body[step.step] = bag
    }
  } else {
    for (const step of formSteps.value) for (const p of step.params || []) {
      const v = valOf(step, p)
      if (v == null || v === '') continue
      if (p.type === 'image' || p.type === 'mask') { if (v.value) body[p.key] = v.value }
      else body[p.key] = v
    }
  }
  return body
}

async function run() {
  if (!selected.value) return
  // 遮罩：没选图库遮罩时，把涂抹画布的蒙版上传成图片
  const paintedMasks = {}   // pk -> {url,value}
  for (const step of formSteps.value) {
    const mp = primaryMask(step)
    if (!mp) continue
    const key = pk(step, mp)
    if (vals.value[key]?.value) continue   // 已选图库遮罩，优先
    // 涂抹画布只属于它初始化时那一步：别的 mask 参数不能顺手拿走同一张图
    if (paintOwnerKey.value && paintOwnerKey.value !== key) continue
    try {
      const uploaded = await uploadPaintMask()
      if (uploaded) paintedMasks[key] = uploaded
    } catch { /* 上传失败走必填校验 */ }
  }
  for (const step of formSteps.value) for (const p of step.params || []) {
    const key = pk(step, p)
    const v = paintedMasks[key] || vals.value[key]
    const empty = v == null || v === '' || ((p.type === 'image' || p.type === 'mask') && !v?.value)
    if (p.required && empty) {
      message.warning(`请填写「${p.label || p.key}」${p.type === 'mask' ? '（在画布上涂抹要抹掉的区域）' : ''}`)
      return
    }
  }
  running.value = true
  job.value = { status: 'running', images: [], warnings: [] }
  try {
    const body = collectBody(paintedMasks)
    const url = selected.value.kind === 'flow' ? `/api/flows/${selected.value.id}/run` : `/api/workflows/${selected.value.id}/run`
    const r = await axios.post(url, body)
    startPoll(r.data.job_id)
  } catch (e) {
    job.value = { status: 'error', error: e.response?.data?.detail || e.message, images: [], warnings: [] }
    running.value = false
  }
}

function startPoll(jobId) {
  if (pollTimer) clearInterval(pollTimer)
  let netErrs = 0
  const startedAt = Date.now()
  pollTimer = setInterval(async () => {
    try {
      const r = await axios.get(`/api/workflows/jobs/${jobId}`)
      netErrs = 0
      job.value = r.data
      if (r.data.status === 'done' || r.data.status === 'error') {
        clearInterval(pollTimer); pollTimer = null
        running.value = false
        if (r.data.status === 'done') message.success('执行完成，产物已进图库')
      }
    } catch {
      // 网络抖动继续轮询 —— 但不能无限轮：后端重启/任务被清掉时，以前这条 setInterval
      // 会永远转下去，「开始执行」按钮永久禁用（只能刷新页面）。
      // 连续 8 次（约 20s）失败，或总时长超过 30 分钟 → 如实报错并解锁。
      netErrs++
      if (netErrs >= 8 || Date.now() - startedAt > 30 * 60 * 1000) {
        clearInterval(pollTimer); pollTimer = null
        running.value = false
        job.value = { status: 'error', error: '任务状态查询失败（后端可能已重启）。请刷新后重试，产物可能已进图库。', images: [], warnings: [] }
      }
    }
  }, 2500)
}
</script>

<style scoped>
/* D9：插件状态条 —— 一行看清 ComfyUI / 云端 / SAM 到底能不能用 */
.wb-status { display: flex; flex-wrap: wrap; gap: 6px 10px; margin-bottom: 12px; }
.wb-st { display: inline-flex; align-items: center; gap: 5px; font-size: 11.5px;
  border: 1px solid #e6e7eb; background: #fff; border-radius: 99px; padding: 2px 9px 2px 7px;
  color: #3c4043; max-width: 100%; }
.wb-st b { font-weight: 600; }
.wb-st.on b { color: #1e6b36; }
.wb-st.off b { color: #b42318; }
.wb-st em { font-style: normal; color: #9aa0a6; font-size: 10.5px; }
.wb-dot { width: 6px; height: 6px; border-radius: 50%; background: #dadce0; flex: none; }
.wb-st.on .wb-dot { background: #1e8e3e; }
.wb-st.off .wb-dot { background: #d93025; }

.wb-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 10px;
}
.wb-card {
  border: 1px solid #e5e5e5;
  border-radius: 8px;
  padding: 12px;
  cursor: pointer;
  transition: border-color .15s, box-shadow .15s;
}
.wb-card:hover { border-color: #18a058; box-shadow: 0 2px 8px rgba(0,0,0,.06); }
.wb-card.disabled { opacity: .55; cursor: not-allowed; }
.wb-card-title { font-size: 14px; font-weight: 500; margin-bottom: 6px; }
.wb-card-desc { font-size: 12px; color: #777; min-height: 32px; }
.wb-card-meta { font-size: 11px; color: #999; margin-top: 6px; }
/* ComfyUI 离线提示：一行琥珀色说明，不做成 alert 以免抢注意力 */
.wb-offline {
  margin-top: 8px; padding: 6px 10px; border-radius: 6px;
  background: #fff8e6; border: 1px solid #ffe0a3; color: #8a6100;
  font-size: 12px; line-height: 1.6;
}
</style>
