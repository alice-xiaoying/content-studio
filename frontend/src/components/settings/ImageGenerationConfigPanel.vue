<template>
  <div class="image-gen-config-panel">
    <n-space vertical>
      <n-card title="云端生图配置">
        <n-alert type="info" title="功能说明" class="mb-4">
          配置AI图片生成功能使用的模型，支持根据提示词生成图片
        </n-alert>
        
        <n-form :model="config" label-placement="left" label-width="120">
          <n-form-item label="默认生图模型">
            <n-select 
              v-model:value="config.default_model" 
              :options="allModelOptions" 
              filterable
              placeholder="选择默认生图模型"
            />
          </n-form-item>
          
                    <n-form-item label="可用模型">
            <n-select v-model:value="config.available_models" multiple filterable
              :options="allModelOptions" placeholder="多选该功能可用的模型（全部已有模型）"
              style="width: 100%;" />
          </n-form-item>
          
          <n-form-item label="图片参数">
            <n-space vertical>
              <n-input-group>
                <n-input-group-label>默认尺寸</n-input-group-label>
                <n-select 
                  v-model:value="config.settings.default_size" 
                  :options="sizeOptions" 
                  placeholder="选择默认图片尺寸"
                />
              </n-input-group>
              
              <n-input-group>
                <n-input-group-label>生成数量</n-input-group-label>
                <n-input-number 
                  v-model:value="config.settings.batch_size" 
                  :min="1" :max="4"
                  placeholder="1"
                />
              </n-input-group>
            </n-space>
          </n-form-item>
          
          <n-form-item>
            <n-button 
              @click="saveConfig" 
              type="primary"
              :loading="saving"
            >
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
  NInputNumber, NInputGroup, NInputGroupLabel, NButton, NTag, NText, NAlert 
} from 'naive-ui'
import { useMessage } from 'naive-ui'

const message = useMessage()

const config = ref({
  function_name: 'image_generation',
  display_name: '云端生图',
  available_models: [],
  default_model: '',
  settings: {
    default_size: '1024x1024',
    batch_size: 1
  }
})

const allModels = ref([])
const saving = ref(false)

const sizeOptions = [
  { label: '512x512', value: '512x512' },
  { label: '768x768', value: '768x768' },
  { label: '1024x1024', value: '1024x1024' },
  { label: '1024x576', value: '1024x576' },
  { label: '576x1024', value: '576x1024' }
]

// 计算可用的模型选项
const allModelOptions = computed(() => allModels.value.map(m => ({
  label: `${m.name} (${m.provider}) — ${m.model_name}` + (m.enabled ? '' : '（已禁用）'),
  value: m.id,
  disabled: !m.enabled,
})))

// 加载配置
async function loadConfig() {
  try {
    // 加载功能配置
    const funcResponse = await fetch('/api/ai-config/functions/image_generation')
    if (funcResponse.ok) {
      const funcConfig = await funcResponse.json()
      config.value = { ...config.value, ...funcConfig }
    }
    
    // 加载所有模型
    const modelsResponse = await fetch('/api/ai-config/models')
    if (modelsResponse.ok) {
      allModels.value = await modelsResponse.json()
    }
  } catch (error) {
    message.error('加载配置失败')
  }
}

// 保存配置
async function saveConfig() {
  saving.value = true
  try {
    const response = await fetch('/api/ai-config/functions/image_generation', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(config.value)
    })
    
    if (response.ok) {
      message.success('配置保存成功')
    } else {
      message.error('配置保存失败')
    }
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
.image-gen-config-panel {
  padding: 10px;
}

.mb-4 {
  margin-bottom: 16px;
}
</style>