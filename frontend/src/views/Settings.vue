<template>
  <div style="max-width: 900px; margin: 0 auto; padding: 24px 16px;">
    <h2 style="margin: 0 0 20px; color: #333;">⚙️ 设置</h2>

    <n-alert type="info" :show-icon="false" style="margin-bottom: 14px; font-size: 13px;">
      云端 AI 总调度：先在「🤖 云端AI模型」添加多家模型（每家可多个 Key），
      再到各功能页绑定默认模型——写作/生图/修图等请求会<b>真正按你的绑定路由</b>。
      未绑定的功能自动用默认 DeepSeek 配置。
    </n-alert>

    <n-tabs type="line" animated>
      <n-tab-pane name="cloud-ai" tab="🤖 云端AI模型">
        <GlobalModelManager />
      </n-tab-pane>

      <n-tab-pane name="writing" tab="✍️ AI写作">
        <WritingConfigPanel />
      </n-tab-pane>

      <n-tab-pane name="image-gen" tab="🎨 云端生图">
        <n-card title="生图方式" size="small" style="margin-bottom: 14px;">
          <n-space align="center">
            <n-switch v-model:value="sfEnabled" :loading="switching" @update:value="saveSfEnabled" />
            <span>启用云端生图（硅基流动 Qwen 系列）。关闭后仅用本地 ComfyUI。</span>
          </n-space>
          <n-text depth="3" style="font-size: 12px;">
            当前：本地 ComfyUI 可用时会优先本地；本地未启动/无模型时才走云端。
          </n-text>
        </n-card>
        <ImageGenerationConfigPanel />
      </n-tab-pane>

      <n-tab-pane name="image-edit" tab="🖌️ AI修图">
        <ImageEditingConfigPanel />
      </n-tab-pane>

      <n-tab-pane name="agent" tab="🤝 Agent助手">
        <AgentAssistantConfigPanel />
      </n-tab-pane>

      <n-tab-pane name="analysis" tab="🔍 AI分析">
        <AnalysisConfigPanel />
      </n-tab-pane>

      <n-tab-pane name="workflow" tab="⚡ AI工作流">
        <WorkflowConfigPanel />
      </n-tab-pane>

      <n-tab-pane name="comfyui" tab="🖥️ 本地ComfyUI">
        <n-card title="ComfyUI 本地模型" size="small" style="margin-bottom: 14px;">
          <n-space vertical>
            <n-alert v-if="comfyDir" type="success" :show-icon="false" style="font-size: 12px;">
              状态：{{ comfyStatus }} ｜ 目录：{{ comfyDir }}
            </n-alert>
            <n-alert v-else type="warning" :show-icon="false" style="font-size: 12px;">
              未检测到 ComfyUI（{{ comfyStatus }}）。本地生图需安装 ComfyUI 插件并下载模型；
              未安装时请使用「云端生图」。
            </n-alert>
            <div style="display:flex; align-items:center; gap:10px;">
              <span style="font-weight:bold; white-space:nowrap;">默认 checkpoint：</span>
              <n-select v-model:value="defaultCkpt" :options="ckptOptions" placeholder="自动选择（按目录顺序）" style="flex:1" clearable filterable />
              <n-button size="small" @click="saveCkpt" type="primary" :loading="savingCkpt">保存</n-button>
              <n-button size="small" @click="loadComfy" :loading="loadingComfy">刷新</n-button>
            </div>
            <n-text depth="3" style="font-size: 12px;">
              模型放 <code>plugins/ComfyUI/models/checkpoints/</code>（或根目录 ComfyUI/…），
              保存后文生图/图生图未指定模型时将优先使用它。
            </n-text>
          </n-space>
        </n-card>
      </n-tab-pane>
    </n-tabs>

    <n-card title="ℹ️ 关于" size="small" style="margin-top: 16px;">
      <div style="color:#666; line-height:1.8;">
        <div>Content Studio 公众号内容生产系统</div>
        <div>AI 模型与 Key 配置存于 <code>backend/settings.json</code>（混淆存储，仅本机可见）</div>
        <div>图片编辑/放大/重绘/去水印 = 本地 ComfyUI；写作与云端生图 = 你配置的模型</div>
      </div>
    </n-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useMessage } from 'naive-ui'
import {
  NCard, NSpace, NAlert, NTabs, NTabPane, NSwitch, NSelect,
  NButton, NText
} from 'naive-ui'
import GlobalModelManager from '../components/settings/GlobalModelManager.vue'
import WritingConfigPanel from '../components/settings/WritingConfigPanel.vue'
import ImageGenerationConfigPanel from '../components/settings/ImageGenerationConfigPanel.vue'
import ImageEditingConfigPanel from '../components/settings/ImageEditingConfigPanel.vue'
import AgentAssistantConfigPanel from '../components/settings/AgentAssistantConfigPanel.vue'
import AnalysisConfigPanel from '../components/settings/AnalysisConfigPanel.vue'
import WorkflowConfigPanel from '../components/settings/WorkflowConfigPanel.vue'

const message = useMessage()

// 云端生图开关（settings.json siliconflow_enabled，后端真正消费）
const sfEnabled = ref(true)
const switching = ref(false)

// ComfyUI
const comfyStatus = ref('')
const comfyDir = ref('')
const defaultCkpt = ref('')
const ckptOptions = ref([])
const loadingComfy = ref(false)
const savingCkpt = ref(false)

async function saveSfEnabled(v) {
  switching.value = true
  try {
    const r = await fetch('/api/settings/ai', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ siliconflow_enabled: v })
    })
    if (!r.ok) { sfEnabled.value = !v; message.error('保存失败') }
    else message.success(v ? '云端生图已开启' : '云端生图已关闭')
  } catch (e) {
    sfEnabled.value = !v
    message.error('网络错误')
  } finally {
    switching.value = false
  }
}

async function loadComfy() {
  loadingComfy.value = true
  try {
    const [sr, ckr, st] = await Promise.all([
      fetch('/api/comfyui/models/checkpoints'),
      fetch('/api/comfyui/settings'),
      fetch('/api/comfyui/status')
    ])
    const sd = await sr.json()
    const cd = await ckr.json()
    const std = await st.json()
    const list = sd.models || []
    ckptOptions.value = list.map(m => ({ label: m.name, value: m.name }))
    defaultCkpt.value = cd.default_checkpoint || ''
    comfyStatus.value = std.status || (std.available ? '运行中' : '未运行')
    comfyDir.value = std.comfyui_dir || ''
  } catch (e) {
    comfyStatus.value = '加载失败'
    message.error('ComfyUI 状态加载失败')
  } finally {
    loadingComfy.value = false
  }
}

async function saveCkpt() {
  savingCkpt.value = true
  try {
    const r = await fetch('/api/comfyui/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ default_checkpoint: defaultCkpt.value || '' })
    })
    if (r.ok) message.success('默认模型已保存（生图时生效）')
    else message.error('保存失败')
  } catch (e) {
    message.error('网络错误')
  } finally {
    savingCkpt.value = false
  }
}

onMounted(async () => {
  try {
    const r = await fetch('/api/settings/ai')
    const d = await r.json()
    if (d && typeof d.siliconflow_enabled === 'boolean') sfEnabled.value = d.siliconflow_enabled
  } catch (e) { /* 忽略 */ }
  await loadComfy()
})
</script>
