<template>
  <div class="writing-config-panel">
    <n-space vertical>
      <n-card title="AI写作配置">
        <n-alert type="info" title="功能说明" class="mb-4">
          配置AI写作功能使用的模型，支持文章生成、续写、改写等文本创作任务
        </n-alert>
        
        <n-form :model="config" label-placement="left" label-width="120">
          <n-form-item label="默认写作模型">
            <n-select 
              v-model:value="config.default_model" 
              :options="allModelOptions" 
              filterable
              placeholder="选择默认写作模型"
            />
          </n-form-item>
          
                    <n-form-item label="可用模型">
            <n-select v-model:value="config.available_models" multiple filterable
              :options="allModelOptions" placeholder="多选该功能可用的模型（全部已有模型）"
              style="width: 100%;" />
          </n-form-item>
          
          <n-form-item label="写作参数">
            <n-space vertical>
              <n-input-group>
                <n-input-group-label>温度</n-input-group-label>
                <n-input-number 
                  v-model:value="config.settings.temperature" 
                  :min="0" :max="2" :step="0.1"
                  placeholder="0.7"
                />
                <n-input-group-label>最大长度</n-input-group-label>
                <n-input-number 
                  v-model:value="config.settings.max_tokens" 
                  :min="100" :max="4000" :step="100"
                  placeholder="2000"
                />
              </n-input-group>
              
              <n-input-group>
                <n-input-group-label>top_p</n-input-group-label>
                <n-input-number 
                  v-model:value="config.settings.top_p" 
                  :min="0" :max="1" :step="0.1"
                  placeholder="1.0"
                />
                <n-input-group-label>频率惩罚</n-input-group-label>
                <n-input-number 
                  v-model:value="config.settings.frequency_penalty" 
                  :min="-2" :max="2" :step="0.1"
                  placeholder="0"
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
      
      <!-- 模型测试区域 -->
      <n-card title="模型测试">
        <n-form :model="testForm" label-placement="left">
          <n-form-item label="测试提示">
            <n-input
              v-model:value="testForm.prompt"
              type="textarea"
              placeholder="输入测试提示词"
              :rows="3"
            />
          </n-form-item>
          
          <n-form-item label="选择模型">
            <n-select 
              v-model:value="testForm.model_id" 
              :options="allModelOptions" 
              placeholder="选择测试模型"
            />
          </n-form-item>
          
          <n-form-item>
            <n-button 
              @click="testModel" 
              :loading="testing"
            >
              测试模型
            </n-button>
          </n-form-item>
        </n-form>
        
        <n-divider />
        
        <n-alert v-if="testResult" :title="testSuccess ? '测试成功' : '测试失败'" :type="testSuccess ? 'success' : 'error'">
          <pre class="test-result">{{ testResult }}</pre>
        </n-alert>
      </n-card>
    </n-space>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { 
  NCard, NSpace, NForm, NFormItem, NSelect, NCheckboxGroup, NCheckbox, 
  NInput, NInputNumber, NInputGroup, NInputGroupLabel, NButton, NTag, 
  NText, NAlert, NDivider 
} from 'naive-ui'
import { useMessage } from 'naive-ui'

const message = useMessage()

const config = ref({
  function_name: 'ai_writing',
  display_name: 'AI写作',
  available_models: [],
  default_model: '',
  settings: {
    temperature: 0.7,
    max_tokens: 2000,
    top_p: 1.0,
    frequency_penalty: 0
  }
})

const allModels = ref([])
const saving = ref(false)
const testForm = ref({
  prompt: '请写一篇关于人工智能的简短介绍',
  model_id: ''
})
const testResult = ref('')
const testSuccess = ref(false)
const testing = ref(false)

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
    const funcResponse = await fetch('/api/ai-config/functions/ai_writing')
    if (funcResponse.ok) {
      const funcConfig = await funcResponse.json()
      config.value = {
        ...config.value,
        ...funcConfig,
        settings: { ...config.value.settings, ...(funcConfig.settings || {}) }
      }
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
    const response = await fetch('/api/ai-config/functions/ai_writing', {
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

// 测试模型
async function testModel() {
  if (!testForm.value.model_id) {
    message.error('请选择测试模型')
    return
  }
  
  testing.value = true
  testResult.value = ''
  
  try {
    const response = await fetch('/api/ai/call', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        function_name: 'ai_writing',
        prompt: testForm.value.prompt,
        model_id: testForm.value.model_id,
        temperature: config.value.settings.temperature,
        max_tokens: config.value.settings.max_tokens
      })
    })
    
    if (response.ok) {
      const result = await response.json()
      testSuccess.value = !!result.ok
      testResult.value = result.text || result.response || '（无返回内容）'
      if (testSuccess.value) message.success('测试成功')
      else message.error('模型不可用（详见下方输出）')
    } else {
      testResult.value = `测试失败: ${response.status} ${response.statusText}`
      testSuccess.value = false
      message.error('测试失败')
    }
  } catch (error) {
    testResult.value = `网络错误: ${error.message}`
    testSuccess.value = false
    message.error('网络错误')
  }
  testing.value = false
}

onMounted(() => {
  loadConfig()
})
</script>

<style scoped>
.writing-config-panel {
  padding: 10px;
}

.mb-4 {
  margin-bottom: 16px;
}

.test-result {
  white-space: pre-wrap;
  word-break: break-word;
  font-family: monospace;
  font-size: 12px;
}
</style>