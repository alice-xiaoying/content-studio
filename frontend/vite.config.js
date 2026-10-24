import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发服务器把 /api、/uploads、/minipaint 代理到后端。
// 后端当前实际跑在 8010（历史 8000 端口已弃用，详见项目记忆），
// 所以默认指 8010；若你的后端在别的端口，用环境变量覆盖：
//   API_PROXY_TARGET=http://localhost:8000 npm run dev
const API_TARGET = process.env.API_PROXY_TARGET || 'http://localhost:8010'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    hmr: { overlay: false },
    proxy: {
      '/api': {
        target: API_TARGET,
        changeOrigin: true,
      },
      '/uploads': {
        target: API_TARGET,
        changeOrigin: true,
      },
      '/minipaint': {
        target: API_TARGET,
        changeOrigin: true,
      },
    },
  },
})
