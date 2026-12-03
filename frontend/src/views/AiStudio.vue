<template>
  <div class="as">
    <!-- 顶部：三个入口。原先"AI 生成"与"AI 工作流"是两个独立导航项，
         其实一个是生图工作台、一个是文章流水线，放一起才符合心智。 -->
    <div class="as-bar">
      <button v-for="t in tabs" :key="t.key" class="as-tab" :class="{ on: tab === t.key }"
              @click="switchTab(t.key)">{{ t.label }}</button>
      <span class="as-hint">{{ currentHint }}</span>
    </div>

    <div class="as-body">
      <AiWorkflow v-if="tab === 'flow'" />
      <div v-else class="as-scroll">
        <WorkbenchPanel v-if="tab === 'workbench'"
                        :initial-workflow-id="route.query.workflowId"
                        :initial-image-id="route.query.imageId" />
        <QuickTools v-else />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AiWorkflow from './AiWorkflow.vue'
import WorkbenchPanel from '../components/WorkbenchPanel.vue'
import QuickTools from '../components/QuickTools.vue'

const route = useRoute()
const router = useRouter()

const tabs = [
  { key: 'flow', label: '文章流水线', hint: '主题 → 文章 → 配图 → 装配 → 导出；也可切「模板套用」把文章套进现成模板' },
  { key: 'workbench', label: '生图工作台', hint: '把你 ComfyUI 里的工作流转成分步表单，出图后进图库' },
  { key: 'tools', label: '快捷工具', hint: '去水印 / 放大 / 提取提示词等零散小工具' },
]
const KEYS = tabs.map(t => t.key)
const tab = ref(KEYS.includes(route.query.tab) ? route.query.tab : 'flow')
const currentHint = computed(() => (tabs.find(t => t.key === tab.value) || {}).hint || '')

function switchTab (k) {
  tab.value = k
  // 保留其它 query（workflowId / imageId 是图库跳过来的上下文）
  router.replace({ path: '/ai-workflow', query: { ...route.query, tab: k } })
}

// 外部（图库「去生图」）跳进来时 tab 会变，要跟上
watch(() => route.query.tab, (v) => {
  if (v && KEYS.includes(v) && v !== tab.value) tab.value = v
})
</script>

<style scoped>
/* height 必须是 100%（父级 n-layout-content 已经是 calc(100vh - 56px)）。
   写 100vh 会多出顶部导航那 56px —— 页面底部被裁掉，工作流的状态栏/进度条根本看不见（第 51 批，E3）。 */
.as { display: flex; flex-direction: column; height: 100%; background: #f5f5f5; }
.as-bar { display: flex; align-items: center; gap: 6px; padding: 7px 12px;
  background: #fff; border-bottom: 1px solid #e6e7eb; flex: none; }
.as-tab { border: 1px solid #e0e0e0; background: #fff; color: #555; border-radius: 7px;
  padding: 5px 14px; font-size: 13px; cursor: pointer; }
.as-tab:hover { border-color: #cfe0fb; }
.as-tab.on { background: #1a73e8; border-color: #1a73e8; color: #fff; }
.as-hint { margin-left: 10px; font-size: 11.5px; color: #9aa0a6;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.as-body { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.as-body > * { flex: 1; min-height: 0; }
.as-scroll { flex: 1; min-height: 0; overflow-y: auto; }
</style>
