<template>
  <n-config-provider :locale="zhCN" :theme-overrides="themeOverrides">
    <n-message-provider>
      <n-layout style="height: 100vh">
        <!-- 顶部导航 -->
        <n-layout-header style="height: 56px; display: flex; align-items: center; padding: 0 20px; background: #fff; border-bottom: 1px solid #e5e5e5;">
          <div style="display: flex; align-items: center; gap: 8px; font-size: 18px; font-weight: 700; color: #1a73e8; margin-right: 32px; white-space: nowrap; line-height: 1;">
            <span style="font-size: 20px; line-height: 1;">📝</span>
            <span style="line-height: 1;">内容工作室</span>
          </div>
          <n-menu v-model:value="activeKey" mode="horizontal" :options="menuOptions" style="flex: 1; min-width: 0;" />
        </n-layout-header>

        <!-- 主体 -->
        <n-layout-content style="height: calc(100vh - 56px); overflow-y: auto;">
          <router-view />
        </n-layout-content>
      </n-layout>

      <!-- 内容匠全屏工作台（iframe 内嵌，素材库/解析/AI 助手全功能） -->
      <div v-if="showCcStudio" style="position: fixed; inset: 0; z-index: 99999; background: #fff; display: flex; flex-direction: column;">
        <div style="display: flex; align-items: center; padding: 8px 14px; background: #f5f5f5; border-bottom: 1px solid #ddd; gap: 10px; flex-wrap: wrap;">
          <span style="font-weight: bold;">🛠 内容匠（公众号编辑器）</span>
          <span style="font-size: 12px; color: #999;">素材库/解析/AI 助手全功能 · 复制文章 HTML 后回到编辑器粘贴即可继续排版</span>
          <div style="flex: 1;"></div>
          <n-button size="small" @click="openCcNewTab">↗ 新窗口打开</n-button>
          <n-button size="small" type="primary" @click="showCcStudio = false">✕ 关闭</n-button>
        </div>
        <iframe :src="ccStudioUrl" style="flex: 1; border: 0; width: 100%;" allow="clipboard-read; clipboard-write"></iframe>
      </div>

      <!-- 右下角 AI 聊天入口（内嵌 CowAgent 聊天） -->
      <div style="position: fixed; right: 20px; bottom: 20px; z-index: 99998; display: flex; flex-direction: column; align-items: flex-end; gap: 10px;">
        <transition name="chat-fade">
          <div v-if="showChat" style="width: 380px; height: 560px; background: #fff; border: 1px solid #e0e0e0; border-radius: 12px; box-shadow: 0 8px 32px rgba(0,0,0,.18); display: flex; flex-direction: column; overflow: hidden;">
            <div style="display: flex; align-items: center; padding: 8px 12px; background: #f6f6f6; border-bottom: 1px solid #eee; gap: 8px;">
              <span style="font-weight: 700; font-size: 14px; color: #1a73e8;">🤖 工作室助手</span>
              <span style="font-size: 11px; color: #999;">监控/巡检/使用帮助</span>
              <div style="flex: 1;"></div>
              <n-button size="tiny" quaternary @click="openChatTab">↗</n-button>
              <n-button size="tiny" quaternary @click="showChat = false">✕</n-button>
            </div>
            <iframe :src="chatUrl" style="flex: 1; border: 0; width: 100%; background: #fff;" allow="clipboard-read; clipboard-write"></iframe>
          </div>
        </transition>
        <n-button circle size="large" type="primary" :style="{ boxShadow: '0 4px 16px rgba(26,115,232,.4)' }" @click="showChat = !showChat">💬</n-button>
      </div>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup>
import { ref, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'

const router = useRouter()
const route = useRoute()

const menuMap = { '/': 'editor', '/gallery': 'gallery', '/ai': 'ai', '/image-editor': 'image-editor', '/scraper': 'scraper', '/tools': 'tools', '/trash': 'trash', '/templates': 'templates', '/ai-workflow': 'ai-workflow', '/settings': 'settings' }

// 内容匠全屏工作台（iframe 内嵌，服务在 3001）
const showCcStudio = ref(false)
const ccStudioUrl = 'http://localhost:3001'
function openCcNewTab() { window.open(ccStudioUrl, '_blank') }

// AI 聊天入口（内嵌 CowAgent，服务在 9899）
const showChat = ref(false)
const chatUrl = 'http://127.0.0.1:9899/chat'
function openChatTab() { window.open(chatUrl, '_blank') }

const activeKey = computed({
  get: () => menuMap[route.path] || 'editor',
  set: (key) => {
    if (key === 'contentcraft') { showCcStudio.value = true; return }
    const pathMap = { editor: '/', gallery: '/gallery', ai: '/ai', 'image-editor': '/image-editor', scraper: '/scraper', tools: '/tools', trash: '/trash', templates: '/templates', 'ai-workflow': '/ai-workflow', settings: '/settings' }
    router.push(pathMap[key] || '/')
  },
})

const menuOptions = [
  { label: '✍️ 写文章', key: 'editor' },
  { label: '🖼️ 图片库', key: 'gallery' },
  { label: '🤖 AI 生成', key: 'ai' },
  { label: '✂️ 图片编辑', key: 'image-editor' },
  { label: '🌐 图片采集', key: 'scraper' },
  { label: '🛠️ AI 工具箱', key: 'tools' },
  { label: '🧩 AI 工作流', key: 'ai-workflow' },
  { label: '🗑️ 废稿区', key: 'trash' },
  { label: '🛠 内容匠', key: 'contentcraft' },
  { label: '📚 模板库', key: 'templates' },
  { label: '⚙️ 设置', key: 'settings' },
]

const themeOverrides = {
  common: { primaryColor: '#1a73e8' },
}
</script>

<style>
body { margin: 0; padding: 0; }
* { box-sizing: border-box; }
.chat-fade-enter-active, .chat-fade-leave-active { transition: opacity .18s ease, transform .18s ease; }
.chat-fade-enter-from, .chat-fade-leave-to { opacity: 0; transform: translateY(10px); }
</style>
