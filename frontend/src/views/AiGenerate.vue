<template>
  <div style="padding: 20px; max-width: 900px; margin: 0 auto;">
    <h2>AI 生图</h2>

    <!-- 生图能力已全部并入「工作台」（工作流/流程）；旧「文生图/图生图」独立表单已下线 -->
    <n-tabs v-model:value="activeTab" type="line" animated>
      <n-tab-pane name="workbench" tab="工作台">
        <!-- C1（休整批C）：图库「去生图」带 imageId + workflowId 进来 → 预选工作流+预填入口图 -->
        <WorkbenchPanel :initial-workflow-id="route.query.workflowId" :initial-image-id="route.query.imageId" />
      </n-tab-pane>

      <n-tab-pane name="tools" tab="快捷工具">
        <QuickTools />
      </n-tab-pane>
    </n-tabs>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRoute } from 'vue-router'
import WorkbenchPanel from '../components/WorkbenchPanel.vue'
import QuickTools from '../components/QuickTools.vue'

const route = useRoute()
const activeTab = ref(route.query.tab === 'tools' ? 'tools' : 'workbench')
</script>
