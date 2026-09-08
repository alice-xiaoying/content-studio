<template>
  <div class="workflow-config-panel">
    <n-space vertical>
      <n-card title="AI工作流配置">
        <n-alert type="info" :show-icon="false" style="margin-bottom: 14px; font-size: 13px;">
          配置AI工作流功能使用的模型，支持自动化文章生产流水线（结构策划→主题分析→图文装配）
        </n-alert>
        <n-form :model="config" label-placement="left" label-width="120">
          <n-form-item label="默认工作流模型">
            <n-select v-model:value="config.default_model" :options="allModelOptions" filterable placeholder="选择默认工作流模型" />
          </n-form-item>
                    <n-form-item label="可用模型">
            <n-select v-model:value="config.available_models" multiple filterable
              :options="allModelOptions" placeholder="多选该功能可用的模型（全部已有模型）"
              style="width: 100%;" />
          </n-form-item>
          <n-form-item label="工作流参数">
            <n-space vertical>
              <n-input-group>
                <n-input-group-label>温度</n-input-group-label>
                <n-input-number v-model:value="config.settings.temperature" :min="0" :max="2" :step="0.1" placeholder="0.7" />
                <n-input-group-label>最大长度</n-input-group-label>
                <n-input-number v-model:value="config.settings.max_tokens" :min="100" :max="4000" :step="100" placeholder="2000" />
              </n-input-group>
            </n-space>
          </n-form-item>
          <n-form-item>
            <n-button @click="saveConfig" type="primary" :loading="saving">保存配置</n-button>
          </n-form-item>
        </n-form>
      </n-card>
    </n-space>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { useMessage } from 'naive-ui'

const message = useMessage()
const config = ref({
  function_name: 'ai_workflow', display_name: 'AI工作流',
  available_models: [], default_model: '',
  settings: { temperature: 0.7, max_tokens: 2000 }
})
const allModels = ref([])
const saving = ref(false)

const allModelOptions = computed(() => allModels.value.map(m => ({
  label: `${m.name} (${m.provider}) — ${m.model_name}` + (m.enabled ? '' : '（已禁用）'),
  value: m.id,
  disabled: !m.enabled,
})))

async function loadConfig() {
  try {
    const [funcR, modelsR] = await Promise.all([
      fetch('/api/ai-config/functions/ai_workflow'),
      fetch('/api/ai-config/models')
    ])
    if (funcR.ok) config.value = { ...config.value, ...await funcR.json() }
    if (modelsR.ok) allModels.value = await modelsR.json()
  } catch (e) { message.error('加载配置失败') }
}

async function saveConfig() {
  saving.value = true
  try {
    const r = await fetch('/api/ai-config/functions/ai_workflow', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(config.value)
    })
    r.ok ? message.success('配置保存成功') : message.error('配置保存失败')
  } catch (e) { message.error('网络错误') }
  saving.value = false
}

onMounted(() => loadConfig())
</script>

<style scoped>
.workflow-config-panel { padding: 10px; }
</style>
