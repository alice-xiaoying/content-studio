<template>
  <n-config-provider :locale="naiveLocale" :date-locale="naiveDateLocale" :theme-overrides="themeOverrides">
    <n-message-provider placement="top-right" :max="3" :duration="2200">
      <n-layout style="height: 100vh">
        <!-- 顶部导航 -->
        <n-layout-header style="height: 56px; display: flex; align-items: center; padding: 0 20px; background: #fff; border-bottom: 1px solid #e5e5e5;">
          <div style="display: flex; align-items: center; gap: 8px; font-size: 18px; font-weight: 700; color: #1a73e8; margin-right: 32px; white-space: nowrap; line-height: 1;">
            <img src="/app-icon.png" alt="" style="width: 24px; height: 24px; border-radius: 6px; display: block;" />
            <span style="line-height: 1;">{{ t('app.title') }}</span>
            <span v-if="isPreview && noticeDismissed" class="preview-badge" :title="t('app.previewBadgeTip')">{{ t('app.previewBadge') }}</span>
          </div>
          <n-menu v-model:value="activeKey" mode="horizontal" :options="menuOptions" style="flex: 1; min-width: 0;" />
          <!-- 语言切换：设置页里有完整说明，这里给一个随手可点的入口 -->
          <button class="lang-toggle" type="button" :title="t('app.langSwitch')" @click="toggleLocale">
            {{ isEn ? '中文' : 'EN' }}
          </button>
        </n-layout-header>

        <!-- 预览版提示（2026-12-04）：这一版改动面大，基础功能尚未逐项人工验收。
             可关闭；关闭后顶栏留下一个「预览版」小标签，信息不会彻底消失。 -->
        <div v-if="showPreviewNotice" class="preview-bar" role="status">
          <span class="preview-tag">{{ t('app.previewBadge') }}</span>
          <span class="preview-text">{{ t('app.previewNotice') }}</span>
          <button class="preview-close" type="button" @click="dismissPreviewNotice">{{ t('app.previewDismiss') }}</button>
        </div>

        <!-- 主体 -->
        <n-layout-content :style="{ height: showPreviewNotice ? 'calc(100vh - 90px)' : 'calc(100vh - 56px)', overflowY: 'auto' }">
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
              <span class="chat-panel-title">{{ t('chat.title') }}</span>
              <span class="chat-panel-sub">{{ t('chat.sub') }}</span>
              <span style="flex: 1;"></span>
              <n-button size="tiny" quaternary @click="showChat = false" :title="t('chat.close')"><SgIcon name="close" :size="13"/></n-button>
            </div>
            <AgentConsole />
            <div class="chat-resize" :title="t('chat.resizeTip')" @mousedown="onResizeDown"></div>
          </div>
        </transition>
        <button
          class="chat-fab"
          :title="fabDragging ? '' : t('chat.fabTip')"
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
// 2026-12-04 验收发现：模板里用了 zhCN 但从来没 import → Vue 警告
// "Property zhCN was accessed during render but is not defined"，naive-ui 退回英文。
// 第 101 批：locale 改由 i18n 模块给（中文 / English 两套），这里不再直接 import zhCN。
import SgIcon from './components/SgIcon.vue'
import AgentConsole from './components/AgentConsole.vue'
import userSettings from './utils/userSettings'
import { t, locale, setLocale, isEn, naiveLocale, naiveDateLocale } from './i18n'

const router = useRouter()
const route = useRoute()

// 导航 11 项 → 8 项：
//   模板库 + 风格库 合并成「模板与风格」；AI 生成 并入「AI 工作流」；
//   图片编辑 不再占导航位（从图库「去编辑」进入，这里把它高亮到图片库上，别让用户以为点丢了）。
const menuMap = {
  '/': 'editor', '/gallery': 'gallery', '/image-editor': 'gallery',
  '/ai-workflow': 'ai-workflow', '/scraper': 'scraper', '/trash': 'trash',
  '/templates': 'templates', '/settings': 'settings',
}

// 内容匠全屏工作台（iframe 内嵌，服务在 3001）
const showCcStudio = ref(false)
const ccStudioUrl = 'http://localhost:3001'
function openCcNewTab() { window.open(ccStudioUrl, '_blank') }

// AI 助手入口（第 79 批 P4：去掉外接 CowAgent 9899，改用内置 Agent 控制台）
const showChat = ref(false)

// ===== 可拖动浮球（第 14 批）=====
const FAB_SIZE = 48          // 浮球直径，与 CSS 里 .chat-fab 保持一致
const FAB_MARGIN = 10        // 离视口边缘的最小留白
const FAB_TOP_MIN = 56       // 不让拖进顶栏
// 第 82 批：480×640 太挤 → 620×780；第 102 批：再加宽到 720（输入框要写得下长句）。
// 可以拖右下角改大小，尺寸记在 user_settings.json 里（换电脑也跟着走）。
const PANEL_W = 720
const PANEL_H = 780
const PANEL_MIN_W = 440
const PANEL_MIN_H = 520
const _savedSize = userSettings.getSync('chatPanelSize', null) || {}
function clampPanelW(w) {
  return Math.max(PANEL_MIN_W, Math.min(Math.round(w || PANEL_W), Math.max(PANEL_MIN_W, window.innerWidth - 20)))
}
function clampPanelH(h) {
  return Math.max(PANEL_MIN_H, Math.min(Math.round(h || PANEL_H), Math.max(PANEL_MIN_H, window.innerHeight - 20)))
}
// 620 是旧默认值：等于它说明用户没手动调过宽，直接升到新默认；
// 其他数值是用户自己拖出来的，原样保留。
const chatW = ref(clampPanelW(Number(_savedSize.w) === 620 ? PANEL_W : (_savedSize.w || PANEL_W)))
const chatH = ref(clampPanelH(_savedSize.h || PANEL_H))
let panelResize = null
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
  // 第 79 批：面板里现在有输入框，容器上的 mousedown 若 preventDefault，
  // 焦点永远进不去（外接 iframe 时代收不到外层事件，所以一直没暴露）。
  if (e.target && e.target.closest && e.target.closest('.chat-panel')) return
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
  const W = Math.min(chatW.value, vw.value - mg * 2)
  const H = Math.min(chatH.value, vh.value - mg * 2)
  let px = fab.value.x > vw.value / 2 ? fab.value.x + FAB_SIZE - W : fab.value.x
  px = Math.min(Math.max(mg, px), Math.max(mg, vw.value - W - mg))
  // 纵向：浮球在下半屏向上开、上半屏向下开；哪面放得下放哪面，两面都放不下贴边钳
  const below = fab.value.y + FAB_SIZE + GAP
  const above = fab.value.y - GAP - H
  let py
  if (below + H <= vh.value - mg) py = below
  else if (above >= mg) py = above
  else py = Math.min(Math.max(mg, below), Math.max(mg, vh.value - H - mg))
  // 面板是 .chat-fab-wrap（fixed 于浮球处）的 absolute 子元素 → 换算成相对容器的偏移
  return {
    width: W + 'px',
    height: H + 'px',
    left: (px - fab.value.x) + 'px',
    top: (py - fab.value.y) + 'px',
  }
})

// 预览版提示：/api/version 的 channel 为 preview 时出现。
// 关闭状态按版本号记（下次升级会重新出现，不会一辈子不再提示）。
const appVersion = ref('')
const isPreview = ref(false)
const noticeDismissed = ref(false)
const showPreviewNotice = computed(() => isPreview.value && !noticeDismissed.value)
const dismissPreviewNotice = () => {
  noticeDismissed.value = true
  try {
    userSettings.set('previewNoticeDismissed', 'v' + (appVersion.value || '0'))
  } catch { /* 本地存储不可用时只管本次会话 */ }
}
onMounted(async () => {
  try {
    const r = await fetch('/api/version')
    const d = await r.json()
    appVersion.value = d.version || ''
    isPreview.value = d.channel === 'preview'
    noticeDismissed.value = userSettings.getSync('previewNoticeDismissed', '') === 'v' + appVersion.value
  } catch { /* 后端未起时静默：不提示，也别挡住使用 */ }
})

/* 面板右下角拖拽改尺寸：尺寸落 user_settings.json，下次打开还是这么大 */
function onResizeDown(e) {
  if (e.button !== 0) return
  e.preventDefault()
  e.stopPropagation()
  panelResize = { sx: e.clientX, sy: e.clientY, ow: chatW.value, oh: chatH.value }
  window.addEventListener('mousemove', onResizeMove)
  window.addEventListener('mouseup', onResizeUp)
}
function onResizeMove(e) {
  if (!panelResize) return
  chatW.value = clampPanelW(panelResize.ow + (e.clientX - panelResize.sx))
  chatH.value = clampPanelH(panelResize.oh + (e.clientY - panelResize.sy))
}
function onResizeUp() {
  if (panelResize) userSettings.set('chatPanelSize', { w: chatW.value, h: chatH.value })
  panelResize = null
  window.removeEventListener('mousemove', onResizeMove)
  window.removeEventListener('mouseup', onResizeUp)
}

function onWindowResize() {
  vw.value = window.innerWidth
  vh.value = window.innerHeight
  chatW.value = clampPanelW(chatW.value)
  chatH.value = clampPanelH(chatH.value)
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
    const pathMap = { editor: '/', gallery: '/gallery', 'ai-workflow': '/ai-workflow',
      scraper: '/scraper', trash: '/trash', templates: '/templates', settings: '/settings' }
    router.push(pathMap[key] || '/')
  },
})

const menuOptions = computed(() => [
  { label: t('nav.editor'), key: 'editor', icon: () => h(SgIcon, { name: 'write', size: 16 }) },
  { label: t('nav.gallery'), key: 'gallery', icon: () => h(SgIcon, { name: 'gallery', size: 16 }) },
  { label: t('nav.workflow'), key: 'ai-workflow', icon: () => h(SgIcon, { name: 'workflow', size: 16 }) },
  { label: t('nav.scraper'), key: 'scraper', icon: () => h(SgIcon, { name: 'scrape', size: 16 }) },
  { label: t('nav.templates'), key: 'templates', icon: () => h(SgIcon, { name: 'templates', size: 16 }) },
  { label: t('nav.trash'), key: 'trash', icon: () => h(SgIcon, { name: 'delete', size: 16 }) },
  { label: t('nav.contentcraft'), key: 'contentcraft', icon: () => h(SgIcon, { name: 'tools', size: 16 }) },
  { label: t('nav.settings'), key: 'settings', icon: () => h(SgIcon, { name: 'settings', size: 16 }) },
])

/** 顶栏语言开关：中 ⇄ EN。完整说明在设置页，这里只管切换。 */
function toggleLocale() {
  setLocale(locale.value === 'en' ? 'zh' : 'en')
}

const themeOverrides = {
  common: { primaryColor: '#1a73e8' },
  // 提示框：整体缩小（默认在页面正中央挡视线，已改为右上角，见 n-message-provider 的 placement）
  Message: { fontSize: '12px', padding: '6px 10px', iconSize: '16px', borderRadius: '6px', boxShadow: '0 2px 10px rgba(0,0,0,.12)' },
}
</script>

<style>
body { margin: 0; padding: 0; }
* { box-sizing: border-box; }

/* ===== 预览版提示（2026-12-04）===== */
.preview-bar {
  height: 34px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 20px;
  background: #fff8e6;
  border-bottom: 1px solid #f0e2bd;
  color: #7a5d16;
  font-size: 12px;
  line-height: 1;
  flex: none;
}
.preview-tag {
  flex: none;
  padding: 3px 7px;
  border-radius: 4px;
  background: #f2b738;
  color: #fff;
  font-weight: 700;
  font-size: 11px;
  letter-spacing: .02em;
}
.preview-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.preview-close {
  flex: none;
  border: 1px solid #e0c88c;
  background: #fff;
  color: #7a5d16;
  border-radius: 5px;
  font-size: 12px;
  line-height: 1;
  padding: 4px 10px;
  cursor: pointer;
}
.preview-close:hover { background: #fffdf6; border-color: #cfae63; }
.preview-badge {
  flex: none;
  padding: 2px 6px;
  border-radius: 4px;
  background: #fff3d1;
  border: 1px solid #f0dca0;
  color: #9a7414;
  font-size: 10px;
  font-weight: 600;
  line-height: 1.5;
}
/* 顶栏语言开关（第 101 批）：小、安静，不跟主导航抢位置 */
.lang-toggle {
  flex: none;
  margin-left: 12px;
  padding: 3px 9px;
  border: 1px solid #dfe3ea;
  border-radius: 6px;
  background: #fff;
  color: #5b6472;
  font-size: 12px;
  line-height: 1.4;
  cursor: pointer;
  transition: border-color .15s, color .15s, background .15s;
}
.lang-toggle:hover { border-color: #a9c4ea; color: #1a73e8; background: #f7faff; }

@media (max-width: 720px) {
  .preview-text { font-size: 11px; }
}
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
.chat-resize { position: absolute; right: 0; bottom: 0; width: 16px; height: 16px; cursor: nwse-resize; z-index: 5; background: linear-gradient(135deg, transparent 46%, #ccd6e4 46%, #ccd6e4 56%, transparent 56%, transparent 68%, #ccd6e4 68%, #ccd6e4 78%, transparent 78%); border-bottom-right-radius: 12px; opacity: .75; }
.chat-resize:hover { opacity: 1; }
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
