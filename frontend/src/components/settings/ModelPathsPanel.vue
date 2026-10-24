<template>
  <div class="model-paths-panel">
    <n-card title="模型路径管理" size="small">
      <n-alert type="info" :show-icon="false" style="margin-bottom: 12px; font-size: 12px; line-height: 1.7;">
        把你已有的模型文件夹接进 ComfyUI，两种方式：<br />
        ① <b>映射（推荐）</b>——模型留在原处，写进 ComfyUI 的 <code>extra_model_paths.yaml</code>，不占额外空间；<br />
        ② <b>直放</b>——打开 ComfyUI 的 models 目录，自己把模型文件拖进去。<br />
        映射支持<b>散装目录</b>：自动识别每个模型文件的类别（生图模型/LoRA/VAE/文本编码器…），
        在源目录内建硬链接镜像归类（不复制、不占空间），再按类别映射。改完需<b>重启 ComfyUI</b> 生效。
      </n-alert>

      <!-- 添加区 -->
      <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin-bottom:10px;">
        <n-input v-model:value="newPath" placeholder="模型文件夹的绝对路径，如 E:\AI\ComfyUI-models"
                 style="flex:1; min-width:280px;" size="small" @keyup.enter="doScan" />
        <n-button size="small" quaternary title="浏览…（弹出系统文件夹选择器）" @click="pickDir" :loading="picking">
          📁
        </n-button>
        <n-radio-group v-model:value="newMode" size="small">
          <n-radio-button value="map">映射</n-radio-button>
          <n-radio-button value="copy">直放</n-radio-button>
        </n-radio-group>
        <n-checkbox v-if="newMode === 'map'" v-model:checked="autoClassify" size="small">
          自动识别归类（散装目录必开）
        </n-checkbox>
        <n-button size="small" @click="doScan" :loading="scanning" :disabled="!newPath.trim()">预览扫描</n-button>
        <n-button size="small" type="primary" @click="doAdd" :loading="adding" :disabled="!newPath.trim()">添加</n-button>
      </div>

      <!-- 扫描预览 -->
      <n-card v-if="scanInfo" size="small" style="margin-bottom:10px;" :bordered="true">
        <template #header>
          <span style="font-size:13px;">扫描预览：{{ scanInfo.path }}</span>
        </template>
        <div style="font-size:12px; line-height:1.9;">
          <div>
            目录形态：<n-tag size="tiny" :type="scanInfo.mode === 'structured' ? 'success' : 'warning'">
              {{ scanInfo.mode === 'structured' ? '结构化（已按类别分好）' : '散装（文件混放）' }}
            </n-tag>
            ｜ 模型文件 {{ scanInfo.file_count }} 个 ｜ 共 {{ fmtSize(scanInfo.total_size) }}
            <span v-if="scanInfo.truncated" style="color:#d03050;">（超出扫描上限，仅列前 {{ scanInfo.file_count }} 个）</span>
          </div>
          <div v-if="scanInfo.mode === 'structured'">
            识别到的类别目录：<n-tag v-for="(sub, t) in scanInfo.structured_map" :key="t" size="tiny" style="margin:2px;">
              {{ t }} → {{ sub }}/
            </n-tag>
          </div>
          <div v-else-if="Object.keys(scanInfo.type_count || {}).length">
            自动分类结果：<n-tag v-for="(c, t) in scanInfo.type_count" :key="t" size="tiny"
                                  :type="t === 'unknown' ? 'error' : 'default'" style="margin:2px;">
              {{ t }} × {{ c }}
            </n-tag>
            <span style="color:#999;">（预览仅分类前 60 个文件；添加时全量分类）</span>
          </div>
        </div>
      </n-card>

      <!-- 已登记列表 -->
      <div v-if="!entries.length" style="color:#999; font-size:12px; padding:6px 0;">
        还没有登记任何模型路径。
      </div>
      <n-card v-for="e in entries" :key="e.id" size="small" style="margin-bottom:8px;">
        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
          <n-tag size="small" :type="e.mode === 'map' ? 'info' : 'default'">
            {{ e.mode === 'map' ? '映射' : '直放' }}
          </n-tag>
          <b style="font-size:13px;">{{ e.label || e.path }}</b>
          <n-tag v-if="!e.path_exists" size="small" type="error">路径当前不可达（外置盘没接？）</n-tag>
          <span style="flex:1;"></span>
          <n-button v-if="e.mode === 'map'" size="tiny" @click="doRefresh(e)" :loading="refreshing === e.id">
            重新识别
          </n-button>
          <n-button size="tiny" @click="doRemove(e)" :loading="removing === e.id">移除</n-button>
        </div>
        <div style="font-size:12px; color:#666; margin-top:4px; word-break:break-all;">{{ e.path }}</div>
        <div v-if="e.mode === 'map' && Object.keys(e.mapping || {}).length" style="font-size:12px; margin-top:4px;">
          已映射：
          <n-tag v-for="(sub, t) in e.mapping" :key="t" size="tiny" style="margin:2px;">{{ t }}</n-tag>
          <span v-if="e.mirror" style="color:#999;">（散装镜像 <code>_content_studio_sorted/</code>，
            {{ Object.values(e.mirror_count || {}).reduce((a, b) => a + b, 0) }} 个文件，硬链接不占空间）</span>
        </div>
        <n-alert v-if="(e.problems || []).length" type="warning" :show-icon="false" style="margin-top:6px; font-size:12px;">
          {{ e.problems.length }} 个文件未能自动归类（可手动放进 ComfyUI models 对应目录）：
          <div v-for="(p, i) in e.problems.slice(0, 3)" :key="i" style="color:#888;">· {{ p }}</div>
          <div v-if="e.problems.length > 3" style="color:#888;">…等共 {{ e.problems.length }} 条</div>
        </n-alert>
      </n-card>

      <!-- 直放辅助 -->
      <div style="display:flex; gap:8px; align-items:center; margin-top:10px; flex-wrap:wrap;">
        <n-button size="small" @click="openModelsDir('')">📂 打开 ComfyUI models 目录</n-button>
        <n-select v-model:value="openSub" size="small" style="width:190px;" :options="subOptions"
                  placeholder="选择类别子目录" clearable />
        <n-button size="small" :disabled="!openSub" @click="openModelsDir(openSub)">打开该类别目录</n-button>
        <n-text depth="3" style="font-size:12px;">直放模式：把模型文件拷进对应类别文件夹，ComfyUI 重启后即可见。</n-text>
      </div>
    </n-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useMessage } from 'naive-ui'

const message = useMessage()

const entries = ref([])
const newPath = ref('')
const newMode = ref('map')
const autoClassify = ref(true)
const scanning = ref(false)
const adding = ref(false)
const picking = ref(false)
const removing = ref('')
const refreshing = ref('')
const scanInfo = ref(null)
const openSub = ref('')

const subOptions = [
  'checkpoints', 'diffusion_models', 'loras', 'vae', 'text_encoders', 'clip_vision',
  'controlnet', 'upscale_models', 'embeddings',
].map((t) => ({ label: t, value: t }))

function fmtSize(n) {
  if (!n) return '0 B'
  if (n > 1e12) return (n / 1e12).toFixed(1) + ' TB'
  if (n > 1e9) return (n / 1e9).toFixed(1) + ' GB'
  if (n > 1e6) return (n / 1e6).toFixed(1) + ' MB'
  return (n / 1e3).toFixed(0) + ' KB'
}

async function loadEntries() {
  try {
    const r = await fetch('/api/model_paths')
    const d = await r.json()
    entries.value = d.entries || []
  } catch (e) {
    message.error('模型路径列表加载失败')
  }
}

async function pickDir() {
  picking.value = true
  try {
    // 后端弹 tkinter 原生目录选择器（本地 Web 应用，前端拿不到真实路径）
    const r = await fetch('/api/model_paths/pick', { method: 'POST' })
    const d = await r.json()
    if (!r.ok) { message.error(d.detail || '选择器打开失败'); return }
    if (d.cancelled) return
    newPath.value = d.path || ''
    if (newPath.value) await doScan()
  } catch (e) {
    message.error('网络错误：' + e.message)
  } finally {
    picking.value = false
  }
}

async function doScan() {
  if (!newPath.value.trim()) return
  scanning.value = true
  scanInfo.value = null
  try {
    const r = await fetch('/api/model_paths/scan', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: newPath.value.trim() }),
    })
    const d = await r.json()
    if (!r.ok) { message.error(d.detail || '扫描失败'); return }
    scanInfo.value = d
    if (!d.file_count) message.warning('这个目录里没找到模型文件（认 .safetensors/.ckpt/.pt/.gguf/.bin 等）')
  } catch (e) {
    message.error('网络错误：' + e.message)
  } finally {
    scanning.value = false
  }
}

async function doAdd() {
  adding.value = true
  try {
    const r = await fetch('/api/model_paths', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        path: newPath.value.trim(), mode: newMode.value, auto_classify: autoClassify.value,
      }),
    })
    const d = await r.json()
    if (!r.ok) { message.error(d.detail || '添加失败'); return }
    const e = d.entry || {}
    const nMapped = Object.keys(e.mapping || {}).length
    message.success(newMode.value === 'copy'
      ? '已登记（直放模式）：打开 models 目录把文件拷进去即可'
      : `已映射 ${nMapped} 个类别${d.restart_needed ? '，重启 ComfyUI 后生效' : ''}`)
    if ((e.problems || []).length) message.warning(`${e.problems.length} 个文件未能自动归类，详见列表`)
    newPath.value = ''
    scanInfo.value = null
    await loadEntries()
  } catch (e) {
    message.error('网络错误：' + e.message)
  } finally {
    adding.value = false
  }
}

async function doRemove(e) {
  removing.value = e.id
  try {
    const r = await fetch('/api/model_paths/' + e.id, { method: 'DELETE' })
    const d = await r.json()
    if (!r.ok) { message.error(d.detail || '移除失败'); return }
    message.success(d.removed_mirror_files
      ? `已移除，并清掉 ${d.removed_mirror_files} 个镜像链接；重启 ComfyUI 后生效`
      : '已移除；重启 ComfyUI 后生效')
    await loadEntries()
  } catch (err) {
    message.error('网络错误：' + err.message)
  } finally {
    removing.value = ''
  }
}

async function doRefresh(e) {
  refreshing.value = e.id
  try {
    const r = await fetch(`/api/model_paths/${e.id}/refresh`, { method: 'POST' })
    const d = await r.json()
    if (!r.ok) { message.error(d.detail || '重新识别失败'); return }
    message.success('已重新识别；重启 ComfyUI 后生效')
    await loadEntries()
  } catch (err) {
    message.error('网络错误：' + err.message)
  } finally {
    refreshing.value = ''
  }
}

async function openModelsDir(sub) {
  try {
    const r = await fetch('/api/model_paths/open_comfyui_dir', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sub: sub || '' }),
    })
    const d = await r.json()
    if (!r.ok || !d.ok) message.error(d.detail || '打开目录失败')
  } catch (e) {
    message.error('网络错误：' + e.message)
  }
}

onMounted(loadEntries)
</script>
