<template>
  <div class="agent-config-panel">
    <n-space vertical>
      <n-card title="Agent助手配置">
        <n-alert type="info" title="功能说明" class="mb-4">
          配置 Agent 助手（本地 CowAgent / 云端模型）使用的默认模型
        </n-alert>

        <n-form :model="config" label-placement="left" label-width="120">
          <n-form-item label="默认 Agent 模型">
            <n-select
              v-model:value="config.default_model"
              :options="allModelOptions"
              filterable
              placeholder="选择默认 Agent 模型（留空=跟随 AI写作）"
            />
          </n-form-item>

                    <n-form-item label="可用模型">
            <n-select v-model:value="config.available_models" multiple filterable
              :options="allModelOptions" placeholder="多选该功能可用的模型（全部已有模型）"
              style="width: 100%;" />
          </n-form-item>

          <n-form-item>
            <n-button @click="saveConfig" type="primary" :loading="saving">
              保存配置
            </n-button>
          </n-form-item>
        </n-form>
      </n-card>
    </n-space>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import {
  NCard, NSpace, NForm, NFormItem, NSelect, NCheckboxGroup, NCheckbox,
  NButton, NTag, NText, NAlert
} from 'naive-ui'
import { useMessage } from 'naive-ui'

const message = useMessage()

const config = ref({
  function_name: 'agent_assistant',
  display_name: 'Agent助手',
  available_models: [],
  default_model: '',
  settings: {}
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
    const funcResponse = await fetch('/api/ai-config/functions/agent_assistant')
    if (funcResponse.ok) {
      const funcConfig = await funcResponse.json()
      config.value = { ...config.value, ...funcConfig }
    }
    const modelsResponse = await fetch('/api/ai-config/models')
    if (modelsResponse.ok) {
      allModels.value = await modelsResponse.json()
    }
  } catch (error) {
    message.error('加载配置失败')
  }
}

async function saveConfig() {
  saving.value = true
  try {
    const response = await fetch('/api/ai-config/functions/agent_assistant', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(config.value)
    })
    if (response.ok) message.success('配置保存成功')
    else message.error('配置保存失败')
  } catch (error) {
    message.error('网络错误')
  }
  saving.value = false
}

onMounted(() => {
  loadConfig()
})
</script>

<style scoped>
.agent-config-panel { padding: 10px; }
.mb-4 { margin-bottom: 16px; }
</style>
