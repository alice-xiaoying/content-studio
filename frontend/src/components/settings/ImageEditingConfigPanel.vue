<template>
  <div class="image-editing-config-panel">
    <n-space vertical>
      <n-card title="AI修图配置">
        <n-alert type="info" :show-icon="false" style="margin-bottom: 14px; font-size: 13px;">
          配置AI修图功能使用的模型，支持图生图、局部重绘、超分辨率等图片编辑任务
        </n-alert>
        <n-form :model="config" label-placement="left" label-width="120">
          <n-form-item label="默认修图模型">
            <n-select v-model:value="config.default_model" :options="allModelOptions" filterable placeholder="选择默认修图模型" />
          </n-form-item>
                    <n-form-item label="可用模型">
            <n-select v-model:value="config.available_models" multiple filterable
              :options="allModelOptions" placeholder="多选该功能可用的模型（全部已有模型）"
              style="width: 100%;" />
          </n-form-item>
          <n-form-item label="修图参数">
            <n-space vertical>
              <n-input-group>
                <n-input-group-label>默认重绘强度</n-input-group-label>
                <n-input-number v-model:value="config.settings.default_denoise" :min="0.1" :max="1.0" :step="0.05" placeholder="0.7" />
              </n-input-group>
              <n-input-group>
                <n-input-group-label>超分模型</n-input-group-label>
                <n-select v-model:value="config.settings.upscale_model" :options="upscaleModelOptions" placeholder="选择超分模型" />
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
  function_name: 'image_editing', display_name: 'AI修图',
  available_models: [], default_model: '',
  settings: { default_denoise: 0.7, upscale_model: '4x_NMKD-Superscale-SP_178000_G.pth' }
})
const allModels = ref([])
const saving = ref(false)

const upscaleModelOptions = [
  { label: '4x NMKD Superscale SP', value: '4x_NMKD-Superscale-SP_178000_G.pth' },
  { label: '4x UltraSharp', value: '4x-UltraSharp.pth' },
  { label: '2x Remacri', value: 'Remacri_2x.pth' },
]

const allModelOptions = computed(() => allModels.value.map(m => ({
  label: `${m.name} (${m.provider}) — ${m.model_name}` + (m.enabled ? '' : '（已禁用）'),
  value: m.id,
  disabled: !m.enabled,
})))

async function loadConfig() {
  try {
    const [funcR, modelsR] = await Promise.all([
      fetch('/api/ai-config/functions/image_editing'),
      fetch('/api/ai-config/models')
    ])
    if (funcR.ok) config.value = { ...config.value, ...await funcR.json() }
    if (modelsR.ok) allModels.value = await modelsR.json()
  } catch (e) { message.error('加载配置失败') }
}

async function saveConfig() {
  saving.value = true
  try {
    const r = await fetch('/api/ai-config/functions/image_editing', {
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
.image-editing-config-panel { padding: 10px; }
</style>
