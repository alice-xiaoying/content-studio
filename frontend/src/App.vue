<template>
  <n-config-provider :locale="zhCN" :theme-overrides="themeOverrides">
    <n-message-provider placement="top-right" :max="3" :duration="2200">
      <n-layout style="height: 100vh">
        <!-- 顶部导航 -->
        <n-layout-header style="height: 56px; display: flex; align-items: center; padding: 0 20px; background: #fff; border-bottom: 1px solid #e5e5e5;">
          <div style="display: flex; align-items: center; gap: 8px; font-size: 18px; font-weight: 700; color: #1a73e8; margin-right: 32px; white-space: nowrap; line-height: 1;">
            <SgIcon name="write" :size="20" />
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
          <span style="font-weight: bold; display: inline-flex; align-items: center; gap: 6px;"><SgIcon name="tools" :size="16" /> 内容匠（公众号编辑器）</span>
          <span style="font-size: 12px; color: #999;">素材库/解析/AI 助手全功能 · 复制文章 HTML 后回到编辑器粘贴即可继续排版</span>
          <div style="flex: 1;"></div>
          <n-button size="small" @click="openCcNewTab">↗ 新窗口打开</n-button>
          <n-button size="small" type="primary" @click="showCcStudio = false"><SgIcon name="close" :size="14" /> 关闭</n-button>
        </div>
        <iframe :src="ccStudioUrl" style="flex: 1; border: 0; width: 100%;" allow="clipboard-read; clipboard-write"></iframe>
      </div>

      <!-- ══════════════════════════════════════════════════════════
           AI 聊天悬浮入口（可拖动，第 14 批）
           用户原话："那个浮球，我认为做成可以移动的更好，这样可以让用户自己决定它的位置。"
           · 位置用 left/top（不是 right/bottom），拖到哪存哪，写 chatFabPos（P4 起镜像 data/user_settings.json）
           · 位移 >4px 才算拖动，否则算点击 —— 否则想拖一下反而把聊天打开了
           · 拖出视口会被钳回来；窗口 resize 时也钳
           · 面板跟随浮球：在下半屏就向上开、在右半屏就向左开；放不下就翻面、再贴边钳回视口
           ══════════════════════════════════════════════════════════ -->
      <div
        class="chat-fab-wrap"
        :class="{ dragging: fabDragging }"
        :style="{ left: fab.x + 'px', top: fab.y + 'px' }"
        @mousedown="onFabDown">
        <transition name="chat-fade">
          <div v-if="showChat" class="chat-panel" :style="chatPanelStyle">
            <div class="chat-panel-head">
              <SgIcon name="chat" :size="15" />
              <span class="chat-panel-title">工作室助手</span>
              <span class="chat-panel-sub">监控/巡检/使用帮助</span>
              <span style="flex: 1;"></span>
              <n-button size="tiny" quaternary @click="openChatTab" title="新窗口打开">↗</n-button>
              <n-button size="tiny" quaternary @click="showChat = false" title="关闭"><SgIcon name="close" :size="13"/></n-button>
            </div>
            <iframe :src="chatUrl" style="flex: 1; border: 0; width: 100%; background: #fff;" allow="clipboard-read; clipboard-write"></iframe>
          </div>
        </transition>
        <button
          class="chat-fab"
          :title="fabDragging ? '' : '拖动可换位置 · 点击打开助手'"
          @click="onFabClick">
          <SgIcon name="chat" :size="22" />
        </button>
      </div>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup>
import { ref, computed, h, onMounted, onBeforeUnmount } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import SgIcon from './components/SgIcon.vue'
import userSettings from './utils/userSettings'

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

// ===== 可拖动浮球（第 14 批）=====
const FAB_SIZE = 48          // 浮球直径，与 CSS 里 .chat-fab 保持一致
const FAB_MARGIN = 10        // 离视口边缘的最小留白
const FAB_TOP_MIN = 56       // 不让拖进顶栏
const CHAT_W = 380           // 面板宽，与 CSS 保持一致
const CHAT_H = 560           // 面板高
// 视口尺寸提成 ref：缩放窗口时面板要跟着重算（computed 里裸读 innerWidth 不响应 resize）
const vw = ref(window.innerWidth)
const vh = ref(window.innerHeight)

function clampFab(x, y) {
  const maxX = Math.max(FAB_MARGIN, window.innerWidth - FAB_SIZE - FAB_MARGIN)
  const maxY = Math.max(FAB_TOP_MIN + FAB_MARGIN, window.innerHeight - FAB_SIZE - FAB_MARGIN)
  return {
    x: Math.min(Math.max(FAB_MARGIN, Math.round(x)), maxX),
    y: Math.min(Math.max(FAB_TOP_MIN + FAB_MARGIN, Math.round(y)), maxY),
  }
}

// 初始位置：读过就用读到的，没读过就默认右下角
const fabPos = (() => {
  const saved = userSettings.getSync('chatFabPos', null)
  if (saved && typeof saved.x === 'number' && typeof saved.y === 'number') return clampFab(saved.x, saved.y)
  return clampFab(window.innerWidth - FAB_SIZE - 20, window.innerHeight - FAB_SIZE - 20)
})()
const fab = ref(fabPos)
const fabDragging = ref(false)
let fabDrag = null
// ⚠️ 不能用"布尔标志位等浏览器补 click"来吞掉拖动后的那次 click：
// 如果鼠标松开时不在浮球上（拖到视口外被钳回来时就是这种情况），浏览器**不会**补 click
// → 标志位永远卡在 true → 之后所有真实点击都被吃掉，聊天再也点不开。
// 改用时间窗：拖动结束后 250ms 内的 click 视为"拖动尾部"，之后一律当真实点击。
let fabDragEndAt = 0

function onFabDown(e) {
  if (e.button !== 0) return
  e.preventDefault()                              // 防选中文字 / 图片拖影
  fabDrag = { sx: e.clientX, sy: e.clientY, ox: fab.value.x, oy: fab.value.y, moved: false }
  window.addEventListener('mousemove', onFabMove)
  window.addEventListener('mouseup', onFabUp)
}

function onFabMove(e) {
  if (!fabDrag) return
  const dx = e.clientX - fabDrag.sx
  const dy = e.clientY - fabDrag.sy
  // 阈值：小于 4px 视为手抖，仍然算点击（不然想点开助手会变成微移）
  if (!fabDrag.moved && Math.abs(dx) < 4 && Math.abs(dy) < 4) return
  fabDrag.moved = true
  fabDragging.value = true
  fab.value = clampFab(fabDrag.ox + dx, fabDrag.oy + dy)
}

function onFabUp() {
  const moved = !!(fabDrag && fabDrag.moved)
  fabDrag = null
  fabDragging.value = false
  window.removeEventListener('mousemove', onFabMove)
  window.removeEventListener('mouseup', onFabUp)
  if (moved) {
    fabDragEndAt = Date.now()
    userSettings.set('chatFabPos', fab.value)   // P4：镜像到 data/user_settings.json（换电脑不丢）
  }
}

function onFabClick() {
  // 拖动收尾的 click 吃掉（250ms 窗）；超出窗口的一律算真实点击
  if (Date.now() - fabDragEndAt < 250) return
  showChat.value = !showChat.value
}

// 面板跟随浮球：靠下就向上开、靠右就向左开；**放不下就翻面，翻完还放不下就贴边钳回视口**
// （旧代码只按"浮球在哪半屏"选方向、不校验真实空间：浮球刚过中线时 560 高的面板向上开
//  会探出顶界 100+px，标题栏被切掉 → 关不掉也拖不动；窄屏时左右同样会探出。pitfalls #67）
const chatPanelStyle = computed(() => {
  const GAP = 10                     // 面板与浮球的间距（与旧版一致：上/下都是 10px）
  const mg = 10                      // 面板离视口边缘的留白
  // 横向：默认朝屏幕中心展开（右半屏向左开、左半屏向右开），再整体钳回视口
  let px = fab.value.x > vw.value / 2 ? fab.value.x + FAB_SIZE - CHAT_W : fab.value.x
  px = Math.min(Math.max(mg, px), Math.max(mg, vw.value - CHAT_W - mg))
  // 纵向：浮球在下半屏向上开、上半屏向下开；哪面放得下放哪面，两面都放不下贴边钳
  const below = fab.value.y + FAB_SIZE + GAP
  const above = fab.value.y - GAP - CHAT_H
  let py
  if (below + CHAT_H <= vh.value - mg) py = below
  else if (above >= mg) py = above
  else py = Math.min(Math.max(mg, below), Math.max(mg, vh.value - CHAT_H - mg))
  // 面板是 .chat-fab-wrap（fixed 于浮球处）的 absolute 子元素 → 换算成相对容器的偏移
  return {
    width: CHAT_W + 'px',
    height: CHAT_H + 'px',
    left: (px - fab.value.x) + 'px',
    top: (py - fab.value.y) + 'px',
  }
})

function onWindowResize() {
  vw.value = window.innerWidth
  vh.value = window.innerHeight
  const c = clampFab(fab.value.x, fab.value.y)
  if (c.x !== fab.value.x || c.y !== fab.value.y) {
    fab.value = c
    userSettings.set('chatFabPos', c)
  }
}
onMounted(() => window.addEventListener('resize', onWindowResize))
onBeforeUnmount(() => {
  window.removeEventListener('resize', onWindowResize)
  window.removeEventListener('mousemove', onFabMove)
  window.removeEventListener('mouseup', onFabUp)
})

const activeKey = computed({
  get: () => menuMap[route.path] || 'editor',
  set: (key) => {
    if (key === 'contentcraft') { showCcStudio.value = true; return }
    const pathMap = { editor: '/', gallery: '/gallery', ai: '/ai', 'image-editor': '/image-editor', scraper: '/scraper', tools: '/tools', trash: '/trash', templates: '/templates', 'ai-workflow': '/ai-workflow', settings: '/settings' }
    router.push(pathMap[key] || '/')
  },
})

const menuOptions = [
  { label: '写文章', key: 'editor', icon: () => h(SgIcon, { name: 'write', size: 16 }) },
  { label: '图片库', key: 'gallery', icon: () => h(SgIcon, { name: 'gallery', size: 16 }) },
  { label: 'AI 生成', key: 'ai', icon: () => h(SgIcon, { name: 'ai', size: 16 }) },
  { label: '图片编辑', key: 'image-editor', icon: () => h(SgIcon, { name: 'imageEdit', size: 16 }) },
  { label: '图片采集', key: 'scraper', icon: () => h(SgIcon, { name: 'scrape', size: 16 }) },
  { label: 'AI 工具箱', key: 'tools', icon: () => h(SgIcon, { name: 'tools', size: 16 }) },
  { label: 'AI 工作流', key: 'ai-workflow', icon: () => h(SgIcon, { name: 'workflow', size: 16 }) },
  { label: '废稿区', key: 'trash', icon: () => h(SgIcon, { name: 'delete', size: 16 }) },
  { label: '内容匠', key: 'contentcraft', icon: () => h(SgIcon, { name: 'tools', size: 16 }) },
  { label: '模板库', key: 'templates', icon: () => h(SgIcon, { name: 'templates', size: 16 }) },
  { label: '设置', key: 'settings', icon: () => h(SgIcon, { name: 'settings', size: 16 }) },
]

const themeOverrides = {
  common: { primaryColor: '#1a73e8' },
  // 提示框：整体缩小（默认在页面正中央挡视线，已改为右上角，见 n-message-provider 的 placement）
  Message: { fontSize: '12px', padding: '6px 10px', iconSize: '16px', borderRadius: '6px', boxShadow: '0 2px 10px rgba(0,0,0,.12)' },
}
</script>

<style>
body { margin: 0; padding: 0; }
* { box-sizing: border-box; }
/* 蓝框上的 8 向缩放手柄：只在「尺寸工具」打开时显示（元件由 Editor.vue 命令式创建，所以放全局样式） */
#section-overlay [data-h] { display: none; }
#section-overlay.sg-resize-on [data-h] { display: block; }
.chat-fade-enter-active, .chat-fade-leave-active { transition: opacity .18s ease, transform .18s ease; }
.chat-fade-enter-from, .chat-fade-leave-to { opacity: 0; transform: translateY(10px); }

/* ============================================================
   可拖动 AI 聊天浮球（第 14 批）
   容器只有浮球那么大（48×48），面板用 absolute 溢出去 ——
   这样拖动的坐标数学最简单：容器 left/top 就是浮球位置。
   ============================================================ */
.chat-fab-wrap {
  position: fixed;
  z-index: 99998;
  width: 48px;
  height: 48px;
  user-select: none;
}
.chat-fab-wrap.dragging {
  cursor: grabbing;
}
.chat-fab {
  width: 48px;
  height: 48px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 50%;
  background: #1a73e8;
  color: #fff;
  cursor: grab;
  box-shadow: 0 4px 16px rgba(26, 115, 232, .4);
  transition: transform .12s, box-shadow .12s, background .12s;
  padding: 0;
}
.chat-fab:hover {
  background: #1765cc;
  box-shadow: 0 6px 20px rgba(26, 115, 232, .5);
}
.chat-fab:active,
.chat-fab-wrap.dragging .chat-fab {
  cursor: grabbing;
  transform: scale(.96);
  transition: none;         /* 拖动时别跟手做动画，会飘 */
}

/* 面板：absolute 溢出容器，位置由 chatPanelStyle 决定（上/下、左/右） */
.chat-panel {
  position: absolute;
  background: #fff;
  border: 1px solid #e0e0e0;
  border-radius: 12px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, .18);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.chat-panel-head {
  display: flex;
  align-items: center;
  padding: 8px 12px;
  background: #f6f6f6;
  border-bottom: 1px solid #eee;
  gap: 6px;
  color: #1a73e8;
}
.chat-panel-title {
  font-weight: 700;
  font-size: 13px;
  color: #1a73e8;
}
.chat-panel-sub {
  font-size: 11px;
  color: #999;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
