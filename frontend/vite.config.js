import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发服务器把 /api、/uploads、/minipaint 代理到后端。
// 后端（uvicorn main:app）跑在 8000，start.bat / 启动器 / dist 都走 8000，
// 所以这里默认也指 8000 —— 之前默认写 8010（早期的一个临时透传端口），
// 一旦那个透传进程没了，5173 上所有接口都会 ECONNREFUSED，看着像"后端全挂"。
// 后端在别的端口时用环境变量覆盖：API_PROXY_TARGET=http://localhost:8010 npm run dev
const API_TARGET = process.env.API_PROXY_TARGET || 'http://localhost:8000'

// 后端没起来时 vite 会吐一大坨 ECONNREFUSED 堆栈，看不出重点。这里换成一句人话。
const proxyErrorHint = {
  configure(proxy) {
    proxy.on('error', (err, _req, res) => {
      if (!res || typeof res.end !== 'function') return
      if (typeof res.writeHead === 'function' && !res.headersSent) {
        res.writeHead(502, { 'Content-Type': 'application/json; charset=utf-8' })
        res.end(JSON.stringify({ detail: `后端未响应（${API_TARGET}）：${err.code || err.message}。请先启动后端再刷新。` }))
      } else {
        try { res.end() } catch { /* 连接已断，忽略 */ }
      }
    })
  },
}

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    hmr: { overlay: false },
    proxy: {
      '/api': {
        target: API_TARGET,
        changeOrigin: true,
        ...proxyErrorHint,
      },
      '/uploads': {
        target: API_TARGET,
        changeOrigin: true,
        ...proxyErrorHint,
      },
      '/minipaint': {
        target: API_TARGET,
        changeOrigin: true,
        ...proxyErrorHint,
      },
    },
  },
})
