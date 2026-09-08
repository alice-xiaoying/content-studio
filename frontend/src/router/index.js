import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', name: 'editor', component: () => import('../views/Editor.vue') },
  { path: '/gallery', name: 'gallery', component: () => import('../views/Gallery.vue') },
  { path: '/ai', name: 'ai-generate', component: () => import('../views/AiGenerate.vue') },
  { path: '/ai-workflow', name: 'ai-workflow', component: () => import('../views/AiWorkflow.vue') },
  { path: '/image-editor', name: 'image-editor', component: () => import('../views/ImageEditor.vue') },
  { path: '/scraper', name: 'scraper', component: () => import('../views/Scraper.vue') },
  { path: '/tools', name: 'tools', component: () => import('../views/AITools.vue') },
  { path: '/trash', name: 'trash', component: () => import('../views/Trash.vue') },
  { path: '/templates', name: 'templates', component: () => import('../views/TemplateLibrary.vue') },
  { path: '/settings', name: 'settings', component: () => import('../views/Settings.vue') },
]

export default createRouter({
  history: createWebHistory(),
  routes,
})
