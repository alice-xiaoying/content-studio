import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', name: 'editor', component: () => import('../views/Editor.vue') },
  { path: '/gallery', name: 'gallery', component: () => import('../views/Gallery.vue') },
  // 「AI 生成」已并入「AI 工作流」：一个入口三块内容（文章流水线 / 生图工作台 / 快捷工具）
  { path: '/ai-workflow', name: 'ai-studio', component: () => import('../views/AiStudio.vue') },
  { path: '/ai', redirect: (to) => ({ path: '/ai-workflow', query: { ...to.query, tab: to.query.tab || 'workbench' } }) },
  { path: '/tools', redirect: (to) => ({ path: '/ai-workflow', query: { ...to.query, tab: 'tools' } }) },
  // 图片编辑已并入图库的第二个页签（原来是独立页、没有返回入口）。
  // 旧的 /image-editor 直链保留成重定向，书签不会失效。
  { path: '/image-editor', redirect: (to) => ({
    path: '/gallery',
    query: { tab: 'editor', ...(to.query.imageId ? { imageId: to.query.imageId } : {}) },
  }) },
  { path: '/scraper', name: 'scraper', component: () => import('../views/Scraper.vue') },
  { path: '/trash', name: 'trash', component: () => import('../views/Trash.vue') },
  // 「模板库」与「风格库」合并为一页（主题 / 文章模板 / 链接导入 / 风格库）
  { path: '/templates', name: 'templates', component: () => import('../views/TemplateLibrary.vue') },
  { path: '/style', redirect: (to) => ({ path: '/templates', query: { ...to.query, tab: 'style' } }) },
  { path: '/settings', name: 'settings', component: () => import('../views/Settings.vue') },
]

export default createRouter({
  history: createWebHistory(),
  routes,
})
