import { createApp } from 'vue'
import { createPinia } from 'pinia'
import naive from 'naive-ui'
import axios from 'axios'
import router from './router'
import App from './App.vue'
// 视觉 token（v3.1 P2-0）。⚠️ P2-0 只铺变量、不替换任何视觉；
// 替换从 P2-1 起按 docs/v3.1-editor-beautify-plan.md §7 分批走。
import './styles/tokens.css'
import userSettings from './utils/userSettings'

// 全局 axios 超时设置（AI 生图可能需 2 分钟）
axios.defaults.timeout = 180000

// P4：mount 前先把 data/user_settings.json 水合进 localStorage 缓存
// （同源本地 fetch 正常 <50ms；后端不可达 1.5s 超时放行，缓存照用，不白屏卡死）
userSettings.hydrate().finally(() => {
  const app = createApp(App)
  app.use(createPinia())
  app.use(router)
  app.use(naive)
  app.mount('#app')
})
