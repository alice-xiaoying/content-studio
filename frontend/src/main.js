import { createApp } from 'vue'
import { createPinia } from 'pinia'
import naive from 'naive-ui'
import axios from 'axios'
import router from './router'
import App from './App.vue'

// 全局 axios 超时设置（AI 生图可能需 2 分钟）
axios.defaults.timeout = 180000

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(naive)
app.mount('#app')
