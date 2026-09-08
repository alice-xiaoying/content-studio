<template>
  <n-card style="width: 280px; border-radius: 0; overflow-y: auto;" size="small" :bordered="false">
    <n-tabs v-model:value="activeTab" type="line" size="small">
      <n-tab-pane name="components" tab="🧩 组件">
        <!-- 分类切换 -->
        <div style="display: flex; gap: 4px; flex-wrap: wrap; margin-bottom: 12px;">
          <n-button
            v-for="cat in categories" :key="cat.key"
            size="tiny"
            :type="activeCategory === cat.key ? 'primary' : 'default'"
            @click="activeCategory = cat.key"
            style="margin-bottom: 2px;"
          >
            {{ cat.label }}
          </n-button>
        </div>

        <!-- 组件列表 -->
        <div style="display: flex; flex-direction: column; gap: 6px;">
          <div
            v-for="comp in filteredComponents" :key="comp.id"
            style="border: 1px solid #e8e8e8; border-radius: 8px; padding: 10px 12px; cursor: pointer; transition: all 0.15s;"
            @mouseenter="$event.currentTarget.style.borderColor='#1a73e8'; $event.currentTarget.style.boxShadow='0 0 0 2px rgba(26,115,232,0.08)'"
            @mouseleave="$event.currentTarget.style.borderColor='#e8e8e8'; $event.currentTarget.style.boxShadow='none'"
            @click="insertComponent(comp)"
          >
            <div style="display: flex; align-items: center; gap: 8px;">
              <div style="flex: 1; min-width: 0;">
                <div style="font-size: 13px; font-weight: 500; color: #333; margin-bottom: 2px;">{{ comp.name }}</div>
                <div style="font-size: 11px; color: #999;">{{ comp.preview }}</div>
              </div>
              <div style="font-size: 18px; color: #1a73e8; flex-shrink: 0;">+</div>
            </div>
          </div>
        </div>
        <div v-if="filteredComponents.length === 0" style="text-align: center; color: #999; font-size: 13px; padding: 24px 0;">
          暂无组件
        </div>
      </n-tab-pane>

      <n-tab-pane name="info" tab="📎 信息">
        <div style="font-size: 13px; color: #666; margin-bottom: 8px;">标签</div>
        <n-dynamic-tags :value="localTags" @update:value="onTagsChange" style="margin: 0 0 16px;" />

        <n-divider />

        <div style="font-size: 13px; color: #999;">
          <div style="margin-bottom: 6px;">状态：<n-tag :type="status === 'published' ? 'success' : 'info'" size="small">{{ status === 'published' ? '已发布' : '草稿' }}</n-tag></div>
          <div style="margin-bottom: 6px;">模板：<n-tag size="small">{{ templateName }}</n-tag></div>
        </div>
      </n-tab-pane>
    </n-tabs>
  </n-card>
</template>

<script setup>
import { ref, computed } from 'vue'
import { layoutComponents, componentCategories } from './layoutComponents.js'
import { useMessage } from 'naive-ui'

const props = defineProps({
  tags: { type: Array, default: () => [] },
  status: { type: String, default: 'draft' },
  templateName: { type: String, default: '简洁通知' },
})

const emit = defineEmits(['insert', 'update:tags'])

const message = useMessage()
const activeTab = ref('components')
const activeCategory = ref('header')

const categories = componentCategories

const filteredComponents = computed(() => {
  return layoutComponents.filter(c => c.category === activeCategory.value)
})

// 本地 tags（避免直接修改 prop）
const localTags = ref([...props.tags])
function onTagsChange(val) {
  localTags.value = val
  emit('update:tags', val)
}

function insertComponent(comp) {
  emit('insert', comp)
  message.success(`已插入「${comp.name}」`)
}
</script>
