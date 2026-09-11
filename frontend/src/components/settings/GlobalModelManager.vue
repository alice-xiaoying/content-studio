<template>
  <div class="global-model-manager">
    <n-space vertical>
      <!-- 模型列表 -->
      <n-card title="已配置的模型">
        <n-list v-if="models.length > 0">
          <n-list-item v-for="model in models" :key="model.id">
            <template #suffix>
              <n-space>
                <n-switch 
                  v-model:value="model.enabled" 
                  @update:value="updateModelEnabled(model)"
                />
                <n-button size="small" @click="editModel(model)">编辑</n-button>
                <n-button size="small" @click="deleteModel(model.id)" type="error">删除</n-button>
              </n-space>
            </template>
            <n-thing>
              <template #header>
                {{ model.name }}
              </template>
              <template #description>
                <n-tag size="small" type="primary">{{ model.provider }}</n-tag>
                <n-tag size="small">{{ model.model_name }}</n-tag>
                <n-text :type="model.enabled ? 'success' : 'warning'">
                  {{ model.enabled ? '已启用' : '已禁用' }}
                </n-text>
              </template>
            </n-thing>
          </n-list-item>
        </n-list>
        <n-empty v-else description="暂无配置的模型">
          <template #extra>
            <n-text depth="3">请点击下方添加按钮配置第一个模型</n-text>
          </template>
        </n-empty>
      </n-card>
      
      <!-- 添加新模型 -->
      <n-card title="添加新模型">
        <n-form 
          :model="newModel" 
          label-placement="left" 
          label-width="120"
          :rules="rules"
        >
          <n-form-item label="模型名称" path="name">
            <n-input v-model:value="newModel.name" placeholder="如：DeepSeek写作专用" />
          </n-form-item>
          
          <n-form-item label="提供商" path="provider">
            <n-select 
              v-model:value="newModel.provider" 
              :options="providerOptions" 
              placeholder="选择AI提供商"
            />
          </n-form-item>
          
          <n-form-item label="模型标识" path="model_name">
            <n-input v-model:value="newModel.model_name" placeholder="如：deepseek-chat" />
          </n-form-item>
          
          <n-form-item label="API Key" path="api_key">
            <n-input 
              v-model:value="newModel.api_key" 
              type="password" 
              show-password-on="mousedown" 
              placeholder="输入API密钥"
            />
          </n-form-item>
          
          <n-form-item label="Base URL">
            <n-input v-model:value="newModel.base_url" placeholder="可选，留空使用默认地址" />
          </n-form-item>
          
          <n-form-item label="优先级">
            <n-input-number 
              v-model:value="newModel.priority" 
              :min="1" 
              :max="10"
              placeholder="数字越小优先级越高"
            />
          </n-form-item>
          
          <n-form-item>
            <n-button 
              @click="addModel" 
              type="primary"
              :loading="adding"
            >
              添加模型
            </n-button>
          </n-form-item>
        </n-form>
      </n-card>
      
      <!-- 编辑模态框 -->
      <n-modal v-model:show="showEditModal">
        <n-card
          style="width: 600px"
          title="编辑模型"
          :bordered="false"
          size="huge"
          role="dialog"
          aria-modal="true"
        >
          <n-form :model="editingModel" label-placement="left" label-width="120">
            <n-form-item label="模型名称">
              <n-input v-model:value="editingModel.name" />
            </n-form-item>
            
            <n-form-item label="提供商">
              <n-select v-model:value="editingModel.provider" :options="providerOptions" />
            </n-form-item>
            
            <n-form-item label="模型标识">
              <n-input v-model:value="editingModel.model_name" />
            </n-form-item>
            
            <n-form-item label="API Key">
              <n-input 
                v-model:value="editingModel.api_key" 
                type="password" 
                show-password-on="mousedown"
              />
            </n-form-item>
            
            <n-form-item label="Base URL">
              <n-input v-model:value="editingModel.base_url" />
            </n-form-item>
            
            <n-form-item label="优先级">
              <n-input-number v-model:value="editingModel.priority" :min="1" :max="10" />
            </n-form-item>
            
            <n-form-item label="启用状态">
              <n-switch v-model:value="editingModel.enabled" />
            </n-form-item>
            
            <n-form-item>
              <n-space>
                <n-button @click="saveEdit" type="primary">保存</n-button>
                <n-button @click="showEditModal = false">取消</n-button>
              </n-space>
            </n-form-item>
          </n-form>
        </n-card>
      </n-modal>
    </n-space>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { 
  NCard, NList, NListItem, NSpace, NSwitch, NButton, NTag, NText, 
  NEmpty, NForm, NFormItem, NInput, NSelect, NInputNumber, NModal 
} from 'naive-ui'
import { useMessage } from 'naive-ui'

const message = useMessage()

const models = ref([])
const newModel = ref({
  name: '',
  provider: '',
  model_name: '',
  api_key: '',
  base_url: '',
  priority: 1,
  enabled: true
})

const editingModel = ref({})
const showEditModal = ref(false)
const adding = ref(false)

const providerOptions = [
  { label: 'DeepSeek', value: 'deepseek' },
  { label: '硅基流动', value: 'siliconflow' },
  { label: 'OpenAI', value: 'openai' },
  { label: 'Anthropic', value: 'anthropic' }
  // 本地 Agent（CowAgent）不在这里配置：它有自己的控制台
  // （右下角聊天窗的「设置」页 → http://127.0.0.1:9899/config），模型与 Key 在那里单独配置。
]

const rules = {
  name: { required: true, message: '请输入模型名称', trigger: 'blur' },
  provider: { required: true, message: '请选择提供商', trigger: 'change' },
  model_name: { required: true, message: '请输入模型标识', trigger: 'blur' },
  api_key: { required: true, message: '请输入API密钥', trigger: 'blur' }
}

// 加载模型列表
async function loadModels() {
  try {
    const response = await fetch('/api/ai-config/models')
    if (response.ok) {
      models.value = await response.json()
    }
  } catch (error) {
    message.error('加载模型列表失败')
  }
}

// 添加新模型
async function addModel() {
  adding.value = true
  try {
    const modelConfig = {
      id: `model_${Date.now()}`,
      ...newModel.value
    }
    
    const response = await fetch('/api/ai-config/models', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(modelConfig)
    })
    
    if (response.ok) {
      message.success('模型添加成功')
      newModel.value = {
        name: '',
        provider: '',
        model_name: '',
        api_key: '',
        base_url: '',
        priority: 1,
        enabled: true
      }
      await loadModels()
    } else {
      message.error('模型添加失败')
    }
  } catch (error) {
    message.error('网络错误')
  }
  adding.value = false
}

// 编辑模型
function editModel(model) {
  editingModel.value = { ...model }
  showEditModal.value = true
}

// 保存编辑
async function saveEdit() {
  try {
    const response = await fetch(`/api/ai-config/models/${editingModel.value.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(editingModel.value)
    })
    
    if (response.ok) {
      message.success('模型更新成功')
      showEditModal.value = false
      await loadModels()
    } else {
      message.error('模型更新失败')
    }
  } catch (error) {
    message.error('网络错误')
  }
}

// 删除模型
async function deleteModel(modelId) {
  try {
    const response = await fetch(`/api/ai-config/models/${modelId}`, {
      method: 'DELETE'
    })
    
    if (response.ok) {
      message.success('模型删除成功')
      await loadModels()
    } else {
      message.error('模型删除失败')
    }
  } catch (error) {
    message.error('网络错误')
  }
}

// 更新模型启用状态
async function updateModelEnabled(model) {
  try {
    const updatedModel = { ...model, enabled: !model.enabled }
    const response = await fetch(`/api/ai-config/models/${model.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updatedModel)
    })
    
    if (!response.ok) {
      message.error('状态更新失败')
      await loadModels() // 重新加载恢复状态
    }
  } catch (error) {
    message.error('网络错误')
    await loadModels() // 重新加载恢复状态
  }
}

onMounted(() => {
  loadModels()
})
</script>

<style scoped>
.global-model-manager {
  padding: 10px;
}
</style>