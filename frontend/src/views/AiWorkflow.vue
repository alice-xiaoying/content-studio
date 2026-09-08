<template>
  <div class="awf">
    <!-- 顶栏 -->
    <div class="awf-top">
      <div class="awf-title">🧩 AI 工作流</div>
      <div class="awf-mode-switch">
        <button class="awf-mode-btn" :class="{ active: flowMode === 'publish' }" @click="switchFlowMode('publish')">📝 推文制作</button>
        <button class="awf-mode-btn" :class="{ active: flowMode === 'learn' }" @click="switchFlowMode('learn')">📚 模板学习</button>
        <button class="awf-mode-btn" :class="{ active: flowMode === 'apply' }" @click="switchFlowMode('apply')">📋 模板套用</button>
      </div>
      <div class="awf-modes">
        <n-radio-group v-model:value="runMode" size="small">
          <n-radio-button value="auto">⚡ 自动流水</n-radio-button>
          <n-radio-button value="manual">👆 手动逐节点</n-radio-button>
        </n-radio-group>
      </div>
      <div class="awf-actions">
        <n-button size="small" secondary @click="saveFlow">💾 手动保存</n-button>
        <n-button size="small" secondary @click="loadFlow">📂 加载</n-button>
        <n-popconfirm @positive-click="clearFlow" positive-text="清空" negative-text="取消">
          <template #trigger>
            <n-button size="small" type="error" secondary>🧹 清空</n-button>
          </template>
          清空会删除所有节点内容和布局，回到默认工作流，确定吗？
        </n-popconfirm>
        <n-button size="small" type="primary" :loading="running" @click="runAll">▶ 执行全部</n-button>
        <n-button v-if="running || hasActiveNode" size="small" type="error" @click="stopFlow">⏹ 停止</n-button>
      </div>
    </div>

    <!-- 画布 -->
    <div class="awf-canvas">
      <VueFlow
        v-model:nodes="nodes"
        v-model:edges="edges"
        :default-viewport="{ zoom: 0.7 }"
        :fit-view-on-init="true"
        :min-zoom="0.2"
        :max-zoom="2"
        :nodes-draggable="false"
        @node-click="onNodeClick"
        @connect="onConnect"
      >
        <template #node-generic="props">
          <WorkflowNode :data="props.data" :id="props.id" :selected="props.selected" :run-mode="runMode" @exec="execNode" @open="openNode" @reassemble="reassemble" @continue="continueFromImage" @resave="resave" @revise="reviseArticle" />
        </template>
        <Background pattern-color="#aaa" :gap="16" />
        <Controls />
        <MiniMap />
      </VueFlow>
    </div>

    <!-- 底部状态栏 -->
    <div class="awf-bottom">
      <span>{{ statusText }}</span>
      <span v-if="running" class="awf-spin">⏳</span>
    </div>

    <!-- 节点配置弹窗 -->
    <n-modal v-model:show="configShow" preset="card" :title="configTitle" style="width: 480px;">
      <div v-if="configNode">
        <n-form label-placement="left" label-width="80">
          <n-form-item v-for="(val, key) in configNode.data.params" :key="key" :label="paramLabel(key)">
            <n-input v-model:value="configNode.data.params[key]" />
          </n-form-item>
        </n-form>
        <div style="text-align: right; margin-top: 8px;">
          <n-button type="primary" size="small" @click="configShow = false">完成</n-button>
        </div>
      </div>
    </n-modal>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { VueFlow, useVueFlow } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { MiniMap } from '@vue-flow/minimap'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import '@vue-flow/controls/dist/style.css'
import '@vue-flow/minimap/dist/style.css'
import WorkflowNode from '../components/workflow/WorkflowNode.vue'
import { useMessage } from 'naive-ui'

const message = useMessage()

// ===== 运行模式 =====
const runMode = ref('auto') // auto | manual
const running = ref(false)
const statusText = ref('就绪')

// ===== 停止控制（自动流水/手动执行均可随时中断）=====
const stopRequested = ref(false)
let abortCtrl = null
function abortSignal() { return abortCtrl ? abortCtrl.signal : undefined }

// 有节点在运行或等待（图片编排等人填图）→ 停止按钮保持可见，避免「按钮消失以为卡死」
const hasActiveNode = computed(() => nodes.value.some(n => ['running', 'waiting'].includes(n.data.status)))

// 停止：中断进行中的请求 + 停止扩散；当前正在跑的节点标记为已停止
function stopFlow() {
  stopRequested.value = true
  if (abortCtrl) abortCtrl.abort()
  nodes.value.forEach(n => { if (['running', 'waiting'].includes(n.data.status)) n.data.status = 'stopped' })
  running.value = false
  statusText.value = '已停止'
  message.info('已停止运行')
}
// 手动模式：停止后用户再次触发某个节点 = 新的一次运行，重置停止状态
function resetStopIfManual() {
  if (runMode.value === 'manual' && stopRequested.value) {
    stopRequested.value = false
    abortCtrl = new AbortController()
  }
}

// ===== 统一 fetch：非 2xx → 抛友好中文错误（不再出现 "Unexpected token 'I'" 式 JSON 解析崩溃）=====
async function fetchJson(url, options = {}, timeoutMs = 150000) {
  let res
  // 超时保护：AI 调用最长 150s，超时报错（防止节点无限卡住）
  const timeoutCtrl = new AbortController()
  const timer = setTimeout(() => timeoutCtrl.abort(), timeoutMs)
  const sig = options.signal
  try {
    res = await fetch(url, {
      ...options,
      signal: sig ? AbortSignal.any([sig, timeoutCtrl.signal]) : timeoutCtrl.signal,
    })
  } catch (e) {
    if (e && e.name === 'AbortError' && !stopRequested.value) {
      throw new Error('请求超时（' + Math.round(timeoutMs / 1000) + 's）：AI 生成较慢或后端未响应。生成类任务可能需要 1-3 分钟，可重试；若经常超时可检查后端日志')
    }
    // 网络层失败（后端没起/崩了/连接被重置）或用户主动停止
    if (stopRequested.value) throw e
    throw new Error('无法连接后端服务（Failed to fetch），请检查后端是否运行')
  } finally {
    clearTimeout(timer)
  }
  const text = await res.text()
  let data = null
  try { data = text ? JSON.parse(text) : null } catch { data = null }
  if (!res.ok) {
    const detail = (data && (data.detail || data.error)) || `后端错误 ${res.status} ${res.statusText}`
    throw new Error(String(detail).slice(0, 200))
  }
  return data
}

// ===== 节点数据 =====
const nodes = ref([])
const edges = ref([])

// 预置工作流模板（v3 七节点）：主题输入 → 主题分析 + 文章生成（岔路）→ 图片编排 → 图文装配 → 预览 → 导出
// ===== 工作流模式：推文制作 / 模板学习 / 模板套用（三个独立工作流，顶部按钮切换） =====
const flowMode = ref(localStorage.getItem('awf-mode') || 'publish') // publish | learn | apply
const flowKey = () => flowMode.value === 'learn' ? 'awf-flow-learn' : (flowMode.value === 'apply' ? 'awf-flow-apply' : 'awf-flow')
const vf = useVueFlow()

const DEFAULT_FLOW = () => ({
  nodes: [
    { id: 'n-topic', type: 'generic', position: { x: 40, y: 320 }, data: { kind: 'topic', label: '📝 主题输入', params: { topic: '井冈山精神学习心得', content: '' }, status: 'idle' } },
    { id: 'n-theme', type: 'generic', position: { x: 500, y: 120 }, data: { kind: 'theme', label: '🎨 主题分析', params: { topic: '', content: '' }, status: 'idle', analysis: null } },
    { id: 'n-write', type: 'generic', position: { x: 500, y: 460 }, data: { kind: 'write', label: '📄 文章生成', params: { mode: 'ai', images: [{ name: '图1-活动合照', desc: '' }], templateId: '' }, status: 'idle', article: null, imageList: [] } },
    { id: 'n-image', type: 'generic', position: { x: 960, y: 280 }, data: { kind: 'image', label: '🖼 图片编排', params: {}, status: 'idle', images: [] } },
    { id: 'n-assemble', type: 'generic', position: { x: 1420, y: 240 }, data: { kind: 'assemble', label: '🧩 图文装配', params: { aesthetic: '平衡' }, status: 'idle', html: null } },
    { id: 'n-preview', type: 'generic', position: { x: 1880, y: 200 }, data: { kind: 'preview', label: '👀 预览', params: {}, status: 'idle' } },
    { id: 'n-export', type: 'generic', position: { x: 2600, y: 260 }, data: { kind: 'export', label: '💾 导出', params: { title: '' }, status: 'idle' } },
  ],
  edges: [
    { id: 'e1', source: 'n-topic', target: 'n-theme' },
    { id: 'e2', source: 'n-topic', target: 'n-write' },
    { id: 'e3', source: 'n-write', target: 'n-image' },
    { id: 'e4', source: 'n-theme', target: 'n-assemble' },
    { id: 'e5', source: 'n-image', target: 'n-assemble' },
    { id: 'e6', source: 'n-assemble', target: 'n-preview' },
    { id: 'e7', source: 'n-preview', target: 'n-export' },
  ],
})

// 模板套用工作流：模板输入 → 文章输入 → 套用（只替换文字）→ 预览 → 导出
const APPLY_FLOW = () => ({
  nodes: [
    { id: 'ap-input', type: 'generic', position: { x: 40, y: 260 }, data: { kind: 'apply-input', label: '📋 模板输入', params: { templateHtml: '' }, status: 'idle' } },
    { id: 'ap-article', type: 'generic', position: { x: 40, y: 560 }, data: { kind: 'apply-article', label: '📝 文章输入', params: { article: '' }, status: 'idle' } },
    { id: 'ap-apply', type: 'generic', position: { x: 460, y: 380 }, data: { kind: 'apply-template', label: '⚙️ 模板套用', params: {}, status: 'idle', html: null } },
    { id: 'ap-preview', type: 'generic', position: { x: 860, y: 360 }, data: { kind: 'apply-preview', label: '👀 预览', params: {}, status: 'idle' } },
    { id: 'ap-export', type: 'generic', position: { x: 1260, y: 380 }, data: { kind: 'apply-export', label: '💾 导出', params: { title: '' }, status: 'idle' } },
  ],
  edges: [
    { id: 'ap1', source: 'ap-input', target: 'ap-apply' },
    { id: 'ap2', source: 'ap-article', target: 'ap-apply' },
    { id: 'ap3', source: 'ap-apply', target: 'ap-preview' },
    { id: 'ap4', source: 'ap-preview', target: 'ap-export' },
  ],
})

// 学习模板工作流：解析（含输入）→ 写作风格/版式/组件（并行）→ 存库
const LEARN_FLOW = () => ({
  nodes: [
    { id: 'ln-parse', type: 'generic', position: { x: 40, y: 300 }, data: { kind: 'learn-parse', label: '✂️ 解析分段', params: { url: '', category: '', name: '' }, status: 'idle', blocks: null, title: '' } },
    { id: 'ln-style', type: 'generic', position: { x: 520, y: 120 }, data: { kind: 'learn-style', label: '✒️ 写作风格', params: {}, status: 'idle', result: null } },
    { id: 'ln-layout', type: 'generic', position: { x: 520, y: 340 }, data: { kind: 'learn-layout', label: '📐 版式学习', params: {}, status: 'idle', result: null } },
    { id: 'ln-comp', type: 'generic', position: { x: 520, y: 560 }, data: { kind: 'learn-comp', label: '🧩 组件学习', params: {}, status: 'idle', result: null } },
    { id: 'ln-save', type: 'generic', position: { x: 1000, y: 300 }, data: { kind: 'learn-save', label: '💾 存入模板', params: {}, status: 'idle', result: null } },
  ],
  edges: [
    { id: 'le1', source: 'ln-parse', target: 'ln-style' },
    { id: 'le2', source: 'ln-parse', target: 'ln-layout' },
    { id: 'le3', source: 'ln-parse', target: 'ln-comp' },
    { id: 'le4', source: 'ln-style', target: 'ln-save' },
    { id: 'le5', source: 'ln-layout', target: 'ln-save' },
    { id: 'le6', source: 'ln-comp', target: 'ln-save' },
  ],
})

// 自动迁移：推文工作流里残留的旧「模板套用」节点（曾加在推文流程里，已移出）→ 剔除
function migrateFlow(f) {
  if (!f || !Array.isArray(f.nodes)) return f
  const bad = f.nodes.filter(n => n.data && n.data.kind === 'apply-template')
  if (bad.length) {
    const badIds = new Set(bad.map(n => n.id))
    f.nodes = f.nodes.filter(n => !badIds.has(n.id))
    f.edges = (f.edges || []).filter(e => !badIds.has(e.source) && !badIds.has(e.target))
  }
  return f
}

// 套用工作流加载：以标准 5 节点结构为准，localStorage 只迁移用户数据（模板/文章），结构永不残缺
function loadApplyFlow() {
  const f = APPLY_FLOW()
  let old = null
  try { old = localStorage.getItem('awf-flow-apply') ? JSON.parse(localStorage.getItem('awf-flow-apply')) : null } catch {}
  if (old && Array.isArray(old.nodes)) {
    const merge = (kind, targetId) => {
      const src = old.nodes.find(n => n.data && n.data.kind === kind)
      const t = f.nodes.find(n => n.id === targetId)
      if (!src || !t) return
      if (src.data.params) t.data.params = { ...t.data.params, ...src.data.params }
      if (src.data.html) t.data.html = src.data.html
    }
    merge('apply-input', 'ap-input')
    merge('apply-article', 'ap-article')
    merge('apply-template', 'ap-apply')
  }
  return f
}

onMounted(() => {
  if (flowMode.value === 'apply') {
    const f = loadApplyFlow()
    nodes.value = f.nodes
    edges.value = f.edges
  } else {
    const saved = localStorage.getItem(flowKey())
    if (saved) {
      try {
        const f = migrateFlow(JSON.parse(saved))
        nodes.value = f.nodes
        edges.value = f.edges
        setTimeout(() => {
          try { vf.updateNodeInternals(nodes.value.map(n => n.id)) } catch (e) {}
        }, 300)
        return
      } catch {}
    }
    const f = (flowMode.value === 'learn' ? LEARN_FLOW() : DEFAULT_FLOW())
    nodes.value = f.nodes
    edges.value = f.edges
  }
  // 刷新后等节点渲染完再重算内部尺寸（避免内容异步出现导致连线端点错位/断开）
  setTimeout(() => {
    try { vf.updateNodeInternals(nodes.value.map(n => n.id)) } catch (e) { console.warn('[awf] init updateNodeInternals:', e) }
  }, 300)
})

// 切换工作流模式（推文/学习/套用），各自独立保存
function switchFlowMode(mode) {
  if (mode === flowMode.value) return
  flowMode.value = mode
  localStorage.setItem('awf-mode', mode)
  if (mode === 'apply') {
    // 套用工作流：标准结构 + 迁移用户数据（结构永不残缺，连线不断）
    const f = loadApplyFlow()
    nodes.value = f.nodes
    edges.value = f.edges
    return
  }
  const saved = localStorage.getItem(flowKey())
  if (saved) {
    try {
      const f = migrateFlow(JSON.parse(saved))
      nodes.value = f.nodes
      edges.value = f.edges
      return
    } catch {}
  }
  const f = (mode === 'learn' ? LEARN_FLOW() : DEFAULT_FLOW())
  nodes.value = f.nodes
  edges.value = f.edges
}

// ===== 自动保存：节点内容/位置/结果变化 → debounce 写 localStorage =====
let saveTimer = null
function persistFlow() {
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = setTimeout(() => {
    try {
      localStorage.setItem(flowKey(), JSON.stringify({
        nodes: nodes.value,
        edges: edges.value,
        savedAt: Date.now(),
      }))
      console.log('[awf] 已自动保存', flowMode.value)
    } catch (e) {
      console.warn('[awf] 自动保存失败:', e)
    }
  }, 500)
}
watch(() => nodes.value, persistFlow, { deep: true })
watch(() => edges.value, persistFlow, { deep: true })

// 手动清除：清空当前模式的工作流
function clearFlow() {
  localStorage.removeItem(flowKey())
  const f = (flowMode.value === 'learn' ? LEARN_FLOW() : (flowMode.value === 'apply' ? APPLY_FLOW() : DEFAULT_FLOW()))
  nodes.value = f.nodes
  edges.value = f.edges
  message.success('已清空，恢复默认工作流')
}

// ===== 节点执行 =====
async function execNode(id) {
  const node = nodes.value.find(n => n.id === id)
  if (!node) { console.log('[awf] execNode no node:', id); return }
  node.data.status = 'running'
  try {
    const res = await runNode(node)
    if (stopRequested.value) { node.data.status = 'stopped'; return } // 运行期间被请求停止
    node.data.status = 'done'
    node.data.errorMsg = '' // 成功后清除旧错误提示（避免「✅ 已生成 + ❌ 超时」并存）
    node.data.result = res
    if (node.data.kind === 'theme' && res && res.category) {
      node.data.analysis = res // 主题分析结果存节点内（可编辑）
    }
    // 图片编排节点：生成图片框后等待用户填图（人工确认点），不自动跑下游
    if (node.data.kind === 'image' && res && res.images) {
      node.data.status = 'waiting' // ⏸ 等用户填图后点「继续」
      console.log('[awf] image node 等待用户填图:', id)
      return
    }
    console.log('[awf] node done:', id, JSON.stringify(res).slice(0, 80))
    if (runMode.value === 'auto') {
      // 自动流水：执行所有下游（分岔分支都跑；合并点等所有上游完成）
      const nexts = edges.value.filter(e => e.source === id)
      for (const next of nexts) {
        if (stopRequested.value) return // 停止扩散：不再跑下游（当前节点已完成，保持 done 状态）
        const target = nodes.value.find(n => n.id === next.target)
        if (!target) continue
        // 合并点检查：所有上游节点是否都已完成
        const upstreams = edges.value.filter(e => e.target === target.id).map(e => e.source)
        const allUpstreamDone = upstreams.every(src => {
          if (src === id) return true // 当前刚跑完
          const sn = nodes.value.find(n => n.id === src)
          return sn && sn.data.status === 'done'
        })
        if (!allUpstreamDone) {
          console.log('[awf] 等待上游:', target.id)
          continue // 其他分支未完成，跳过
        }
        console.log('[awf] next edge for', id, ':', next.target)
        await execNode(next.target)
      }
    }
  } catch (e) {
    // 用户主动停止（AbortError）→ 标记已停止，不算错误
    if (stopRequested.value || (e && e.name === 'AbortError')) {
      node.data.status = 'stopped'
      console.log('[awf] node stopped:', id)
      return
    }
    node.data.status = 'error'
    node.data.errorMsg = String(e.message || e).slice(0, 120)
    console.log('[awf] node error:', id, String(e).slice(0, 100))
    message.error(`节点 ${node.data.label} 失败: ${e.message || e}`)
  }
}

async function runNode(node) {
  const kind = node.data.kind
  if (kind === 'topic') return node.data.params
  if (kind === 'learn') {
    // 学习模板：粘贴公众号链接 → AI 提炼风格 → 存模板库
    const url = node.data.params.url || ''
    if (!url.trim()) throw new Error('请先粘贴公众号文章链接')
    const data = await fetchJson('/api/templates/learn', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, category: node.data.params.category || '', name: node.data.params.name || '' }),
      signal: abortSignal(),
    }, 180000)
    if (data.error) throw new Error(data.error)
    node.data.result = data.template
    return data.template
  }
  if (kind === 'learn-parse') {
    // 解析分段：抓取文章 → 拆成段落块 + HTML 结构块（含输入：url/分类/名称）
    const url = node.data.params.url || ''
    if (!url.trim()) throw new Error('请先粘贴公众号文章链接')
    const data = await fetchJson('/api/templates/parse', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
      signal: abortSignal(),
    }, 90000)
    if (data.error) throw new Error(data.error)
    node.data.blocks = data.blocks || []
    node.data.html_blocks = data.html_blocks || []
    node.data.title = data.title || ''
    return data
  }
  if (kind === 'learn-style') {
    // 写作风格学习（循环两轮：初析 → 深化）
    const parse = nodes.value.find(n => n.data.kind === 'learn-parse')
    const blocks = parse?.data?.blocks || []
    if (!blocks.length) throw new Error('请先运行「解析分段」')
    const data = await fetchJson('/api/templates/learn-style', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: parse.data.title || '', blocks }),
      signal: abortSignal(),
    }, 150000)
    if (data.error) throw new Error(data.error)
    node.data.result = data
    node.data.learnedUrl = parse?.data?.params?.url || '' // 记录本次结果对应的学习链接（供保存时校验新鲜度）
    return data
  }
  if (kind === 'learn-layout') {
    // 版式学习：结构模型/骨架/配方/设计变量
    const parse = nodes.value.find(n => n.data.kind === 'learn-parse')
    const blocks = parse?.data?.blocks || []
    if (!blocks.length) throw new Error('请先运行「解析分段」')
    const data = await fetchJson('/api/templates/learn-layout', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ blocks, html_blocks: parse?.data?.html_blocks || [] }),
      signal: abortSignal(),
    }, 180000)
    if (data.error) throw new Error(data.error)
    node.data.result = data
    node.data.learnedUrl = parse?.data?.params?.url || '' // 记录本次结果对应的学习链接（供保存时校验新鲜度）
    return data
  }
  if (kind === 'learn-comp') {
    // 深度组件学习：从 HTML 结构块识别真实组件（保真，动图/小元素不放大）
    const parse = nodes.value.find(n => n.data.kind === 'learn-parse')
    let htmlBlocks = parse?.data?.html_blocks || []
    // 容错：旧解析结果没有 HTML 块 → 自动重新解析（用解析节点的链接）
    if (!htmlBlocks.length && parse?.data?.params?.url) {
      const p2 = await fetchJson('/api/templates/parse', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: parse.data.params.url }),
        signal: abortSignal(),
      }, 90000)
      if (p2 && !p2.error) {
        parse.data.blocks = p2.blocks || []
        parse.data.html_blocks = p2.html_blocks || []
        parse.data.title = p2.title || ''
        htmlBlocks = p2.html_blocks || []
      }
    }
    if (!htmlBlocks.length) throw new Error('解析结果没有 HTML 结构块，请检查链接或重跑「解析分段」')
    const data = await fetchJson('/api/templates/learn-comp-deep', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ html_blocks: htmlBlocks }),
      signal: abortSignal(),
    }, 180000)
    if (data.error) throw new Error(data.error)
    node.data.result = data
    node.data.learnedUrl = parse?.data?.params?.url || '' // 记录本次结果对应的学习链接（供保存时校验新鲜度）
    return data
  }
  if (kind === 'learn-save') {
    // 存入模板：综合 输入+风格+版式+组件（含真实组件 HTML） → 存库
    const parse = nodes.value.find(n => n.data.kind === 'learn-parse')
    const style = nodes.value.find(n => n.data.kind === 'learn-style')
    const layout = nodes.value.find(n => n.data.kind === 'learn-layout')
    const comp = nodes.value.find(n => n.data.kind === 'learn-comp')
    if (!style?.data?.result || !layout?.data?.result || !comp?.data?.result) throw new Error('请先完成 风格/版式/组件 学习')
    // 防重复：同一 URL 已保存过（且未重新解析）→ 跳过，避免重复入库
    const url = parse?.data?.params?.url || ''
    if (node.data.savedUrl === url && node.data.result) {
      console.log('[awf] learn-save 已保存过同 URL，跳过:', url)
      return node.data.result
    }
    // 完整性防护：任一上游失败/中断/未完成 → 本次学习不保存（不产生部分模板、不计 learn_count）
    const statusBad = [parse, style, layout, comp].find(n => n && ['error', 'stopped', 'running', 'waiting'].includes(n.data.status))
    if (statusBad) throw new Error(`「${statusBad.data.label}」未成功完成，本次学习不保存（修复后重新执行再保存）`)
    // 数据新鲜度：风格/版式/组件必须是当前解析（同链接）的结果——换链接后没重新学习就保存，会把旧分析存进新模板
    const stale = [style, layout, comp].find(n => n.data.learnedUrl && n.data.learnedUrl !== url)
    if (stale) throw new Error(`「${stale.data.label}」还是旧链接的学习结果，请重新执行该节点后再保存`)
    const data = await fetchJson('/api/templates/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        url,
        category: parse?.data?.params?.category || '',
        name: parse?.data?.params?.name || '',
        source_title: parse?.data?.title || '',
        writing: style.data.result,
        layout: layout.data.result,
        components: comp.data.result,
        components_html: (comp.data.result.components_html || []).slice(0, 8),
        merge_template_id: parse?.data?.params?.mergeTemplateId || '',
      }),
      signal: abortSignal(),
    }, 60000)
    if (data.error) throw new Error(data.error)
    node.data.result = data.template
    node.data.merged = !!data.merged
    node.data.savedUrl = url
    if (data.deduped) console.log('[awf] learn-save 后端去重命中')
    return data.template
  }
  if (kind === 'apply-input') return node.data.params
  if (kind === 'apply-article') return { article: node.data.params.article || '' }
  if (kind === 'apply-template') {
    // 模板套用（只替换文字）：读上游 模板输入/文章输入
    const findUpDeep = (k, from = node.id, seen = new Set()) => {
      if (seen.has(from)) return undefined
      seen.add(from)
      const ups = edges.value.filter(e => e.target === from).map(e => e.source)
      for (const u of ups) {
        const un = nodes.value.find(n => n.id === u)
        if (un && un.data.kind === k) return un
        const deeper = findUpDeep(k, u, seen)
        if (deeper) return deeper
      }
      return undefined
    }
    const input = findUpDeep('apply-input')
    const articleNode = findUpDeep('apply-article')
    const tpl = input?.data?.params?.templateHtml || node.data.params.templateHtml || ''
    if (!tpl.trim()) throw new Error('请先在「模板输入」粘贴模板 HTML')
    const article = articleNode?.data?.params?.article || ''
    const data = await fetchJson('/api/ai/apply-template', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ template_html: tpl, article, images: [], mode: 'article_only' }),
      signal: abortSignal(),
    }, 300000)
    if (data.error) throw new Error(data.error)
    let html = data.html || ''
    html = html.replace(/(src|href)="\/(uploads|api\/images|static)/g, (m, attr, p) => `${attr}="http://localhost:8000/${p}`)
    node.data.html = html
    return data
  }
  if (kind === 'apply-preview') {
    // 预览：取套用节点 HTML 渲染
    const apply = nodes.value.find(n => n.data.kind === 'apply-template')
    node.data.html = apply?.data?.html || ''
    return { html: node.data.html }
  }
  if (kind === 'apply-export') {
    // 导出：存为文章
    const apply = nodes.value.find(n => n.data.kind === 'apply-template')
    const input = nodes.value.find(n => n.data.kind === 'apply-input')
    let html = apply?.data?.html || ''
    if (!html) throw new Error('请先运行「模板套用」')
    html = html.replace(/(src|href)="\/(uploads|api\/images|static)/g, (m, attr, p) => `${attr}="http://localhost:8000/${p}`)
    const title = node.data.params.title || '模板套用文章'
    const res = await fetch('/api/articles', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, content: html }),
      signal: abortSignal(),
    })
    const d = await res.json()
    if (!res.ok) throw new Error(d.detail || '保存失败')
    node.data.exportedId = d.id
    node.data.exported = true
    return { id: d.id }
  }
  if (kind === 'theme') {
    // 上游主题输入节点的数据
    const upstream = nodes.value.find(n => edges.value.some(e => e.source === n.id && e.target === node.id))
    const topic = node.data.params.topic || upstream?.data?.params?.topic || ''
    const content = node.data.params.content || upstream?.data?.params?.content || ''
    const data = await fetchJson('/api/ai/analyze-theme', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topic, content }),
      signal: abortSignal(),
    })
    if (data.error) throw new Error(data.error)
    return data.theme
  }
  if (kind === 'write') {
    // 上游主题输入
    const upstream = nodes.value.find(n => edges.value.some(e => e.source === n.id && e.target === node.id))
    const topic = upstream?.data?.params?.topic || ''
    const content = upstream?.data?.params?.content || ''
    const mode = node.data.params.mode || 'ai'
    if (mode === 'ai') {
      // AI 生成：用户定义的图片清单（图N-用途）→ AI 写文章 + 配图位标记
      const imgSpec = (node.data.params.images || []).map((im, i) => `${i + 1}. ${im.name || ''}${im.desc ? '（' + im.desc + '）' : ''}`).join('\n')
      const data = await fetchJson('/api/ai/generate-article', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic, content, image_spec: imgSpec, template_id: node.data.params.templateId || '' }),
        signal: abortSignal(),
      })
      if (data.error) throw new Error(data.error)
      node.data.article = data.article
      node.data.imageList = data.image_list || []
      return { article: data.article, imageList: node.data.imageList }
    } else {
      // 我的文章：用户粘贴/上传 → AI 分析提取配图位
      const myArticle = node.data.params.myArticle || ''
      if (!myArticle) throw new Error('请粘贴或上传你的文章')
      const data = await fetchJson('/api/ai/analyze-article', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ article: myArticle }),
        signal: abortSignal(),
      })
      if (data.error) throw new Error(data.error)
      node.data.article = data.article
      node.data.imageList = data.image_list || []
      return { article: data.article, imageList: node.data.imageList }
    }
  }
  if (kind === 'image') {
    // 图片编排：读上游文章生成节点的图片清单，动态生成图片框
    const upstream = nodes.value.find(n => edges.value.some(e => e.source === n.id && e.target === node.id))
    const imgList = upstream?.data?.imageList || node.data.images || []
    const filled = node.data.images || []
    // 保留用户已填的图（按 name 匹配），新图位补空框
    const list = imgList.map((item, i) => {
      const name = typeof item === 'string' ? item : (item.name || `图${i + 1}`)
      const prev = filled.find(f => f.name === name) || filled[i]
      return {
        name,
        desc: typeof item === 'string' ? '' : (item.desc || ''),
        url: prev?.url || '',
      }
    })
    node.data.images = list
    return { images: list }
  }
  if (kind === 'assemble') {
    // 图文装配：②分析 + ③文章 + ④图片 → 带主题样式的完整 HTML（AI 装配 + 组件可选）
    const themeNode = nodes.value.find(n => n.data.kind === 'theme')
    const writeNode = nodes.value.find(n => n.data.kind === 'write')
    const imageNode = nodes.value.find(n => n.data.kind === 'image')
    const article = writeNode?.data?.article || ''
    const theme = themeNode?.data?.analysis || {}
    const images = (imageNode?.data?.images || []).filter(im => im.url)
    if (!article) throw new Error('上游文章为空')
    // 用户选择的组件（若有）追加到主题方案
    const selectedComps = node.data.selectedComponents || []
    const themeWithComps = { ...theme }
    if (selectedComps.length) themeWithComps.components = selectedComps
    const data = await fetchJson('/api/ai/assemble-article', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ article, theme: themeWithComps, images, aesthetic: node.data.params.aesthetic || '平衡', template_id: node.data.params.templateId || '' }),
      signal: abortSignal(),
    }, 300000) // 装配 Agent 两轮 DeepSeek，总耗时可达 2-3 分钟，超时放宽到 300s
    if (data.error) throw new Error(data.error)
    // 审美 Agent 信息（用到的组件/主题）
    node.data.usedComponents = data.used_components || []
    node.data.themeLabel = data.theme_label || ''
    node.data.generatedComponents = data.generated_components || []
    node.data.wxIssues = data.wx_issues || []
    node.data.agentUsed = !!(data.used_components && data.used_components.length)
    // 兜底插图：代码强制把【插图N】替换为对应图片（不依赖 AI 是否正确处理）
    let html = data.html || ''
    images.forEach((img, idx) => {
      const marker = `【插图${idx + 1}】`
      if (img.url && html.includes(marker)) {
        html = html.replace(new RegExp(escapeRegExp(marker), 'g'), `<img src="${img.url}" style="max-width:100%;border-radius:8px;margin:12px 0;" alt="${img.name || ''}"/>`)
      }
    })
    // 顶层规范化：AI 若包了 div 容器，拆开只保留顶层 section 序列（编辑器识别为积木）
    html = normalizeTopLevel(html)
    node.data.html = html
    node.data.rawHtml = data.html || ''
    // 可用组件列表（首次运行时填充；用户选择后重装配）
    if (!node.data.availableComponents || !node.data.selectedComponents) {
      node.data.availableComponents = data.available_components || []
      node.data.selectedComponents = [...(data.available_components || [])]
    }
    return { html: data.html, components: node.data.availableComponents }
  }
  if (kind === 'preview') {
    // 取上游装配节点的 HTML 渲染预览
    const assembleNode = nodes.value.find(n => n.data.kind === 'assemble')
    let html = assembleNode?.data?.html || ''
    // iframe 内相对路径图片解析失败 → 转绝对 URL（与导出一致）
    if (html) {
      html = html.replace(/(src|href)="\/(uploads|api\/images|static)/g, (m, attr, p) => `${attr}="http://localhost:8000/${p}`)
    }
    node.data.html = html
    return { html }
  }
  if (kind === 'export') {
    // 存文章进编辑器（POST /api/articles）——装配 HTML 本身是 section 结构（内联样式完整），
    // 直接存库（Tiptap section 扩展能识别为积木），不再拆积木（splitHtmlToBlocks 会清 background/border 样式）
    const assembleNode = nodes.value.find(n => n.data.kind === 'assemble')
    const writeNode = nodes.value.find(n => n.data.kind === 'write')
    let html = assembleNode?.data?.html || ''
    // 图片相对路径转绝对（与预览一致，编辑器内能加载）
    if (html) {
      html = html.replace(/(src|href)="\/(uploads|api\/images|static)/g, (m, attr, p) => `${attr}="http://localhost:8000/${p}`)
    }
    const title = node.data.params.title || writeNode?.data?.result?.title || 'AI 生成文章'
    if (!html) throw new Error('上游没有可导出的内容')
    // 已有导出 id → 检查文章是否有效（非 trash 且存在）→ 更新；否则新建
    let data = null
    if (node.data.exportedId) {
      // 先查原文章状态
      let valid = false
      try {
        const info = await fetchJson(`/api/articles/${node.data.exportedId}`, { signal: abortSignal() })
        valid = info.status !== 'trash'
      } catch { valid = false }
      if (valid) {
        try {
          data = await fetchJson(`/api/articles/${node.data.exportedId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ title, content: html }),
            signal: abortSignal(),
          })
        } catch { data = null }
      }
      if (!data) {
        // 文章被删/在废稿 → 新建一篇
        console.warn('[awf] 原文章不可用（trash/不存在），重新新建:', node.data.exportedId)
        data = await fetchJson('/api/articles', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title, content: html }),
          signal: abortSignal(),
        })
      }
    } else {
      data = await fetchJson('/api/articles', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, content: html }),
        signal: abortSignal(),
      })
    }
    node.data.exported = true
    node.data.exportedId = data.id || node.data.exportedId
    return { exported: true, id: node.data.exportedId, recreated: !!data.id && data.id !== node.data.exportedId }
  }
  return {}
}

async function runAll() {
  if (running.value) return
  stopRequested.value = false
  abortCtrl = new AbortController()
  running.value = true
  statusText.value = '执行中...'
  try {
    // 执行所有无入边节点（推文=1 个起点；套用=3 个输入节点，都要跑）
    const starts = nodes.value.filter(n => !edges.value.some(e => e.target === n.id))
    console.log('[awf] runAll starts:', starts.map(s => s.id).join(','), 'nodes:', nodes.value.length, 'edges:', edges.value.length)
    for (const s of starts) {
      if (stopRequested.value) break
      await execNode(s.id)
    }
  } finally {
    running.value = false
    statusText.value = stopRequested.value ? '已停止' : '完成'
  }
}

// 正则转义（装配兜底插图用）
function escapeRegExp(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

// 顶层规范化：AI 若用 div 包裹，拆开只保留顶层 section 序列（编辑器识别为积木）
function normalizeTopLevel(html) {
  try {
    const doc = new DOMParser().parseFromString(html || '', 'text/html')
    const root = doc.body
    const sections = []
    // 收集顶层 section；div 容器剥壳取其内 section
    const collect = (node) => {
      for (const child of Array.from(node.children)) {
        if (child.tagName === 'SECTION') {
          sections.push(child.outerHTML)
        } else if (child.tagName === 'DIV' || child.tagName === 'MAIN') {
          collect(child)
        }
      }
    }
    collect(root)
    if (sections.length) return sections.join('\n')
  } catch (e) {
    console.warn('[awf] normalizeTopLevel 失败:', e)
  }
  return html
}

// 图片编排节点：用户填图后点「继续」→ 跑下游（装配→预览→导出）
async function continueFromImage() {
  resetStopIfManual()
  const imageNode = nodes.value.find(n => n.data.kind === 'image')
  if (!imageNode) return
  imageNode.data.status = 'done'
  if (runMode.value === 'auto') {
    const nexts = edges.value.filter(e => e.source === imageNode.id)
    for (const next of nexts) {
      if (stopRequested.value) return
      const target = nodes.value.find(n => n.id === next.target)
      if (!target) continue
      const upstreams = edges.value.filter(e => e.target === target.id).map(e => e.source)
      const allUpstreamDone = upstreams.every(src => {
        if (src === imageNode.id) return true
        const sn = nodes.value.find(n => n.id === src)
        return sn && sn.data.status === 'done'
      })
      if (allUpstreamDone) await execNode(next.target)
    }
  }
}

// 再次保存/直接导出：用当前装配 HTML 保存（不重跑装配，快且不依赖 AI）
async function resave() {
  resetStopIfManual()
  const exportNode = nodes.value.find(n => n.data.kind === 'export')
  const assembleNode = nodes.value.find(n => n.data.kind === 'assemble')
  if (!exportNode) return
  // 如果装配节点还没跑过，先装配；否则直接用现有 html
  if (assembleNode && !assembleNode.data.html) {
    message.info('正在装配...')
    try { await execNode(assembleNode.id) } catch (e) { console.warn('[awf] 装配失败:', e) }
  }
  await execNode(exportNode.id)
  const id = exportNode.data.exportedId
  if (id) message.success(`已保存文章 #${id}`)
  else message.error('导出失败，请查看导出节点错误信息')
}

// 组件选择后重新装配
async function reassemble() {
  resetStopIfManual()
  const assembleNode = nodes.value.find(n => n.data.kind === 'assemble')
  if (!assembleNode) return
  message.info('正在用所选组件重新装配...')
  await execNode(assembleNode.id)
  // 重跑下游（预览/导出）
  const nexts = edges.value.filter(e => e.source === assembleNode.id)
  for (const next of nexts) {
    if (stopRequested.value) return
    await execNode(next.target)
  }
}

// 文章按意见迭代修改（AI 继续调，保留配图位）
async function reviseArticle() {
  const writeNode = nodes.value.find(n => n.data.kind === 'write')
  if (!writeNode) return
  const instruction = writeNode.data.params.revision || ''
  if (!instruction.trim()) { message.info('请先输入修改意见'); return }
  if (!writeNode.data.article) { message.info('还没有文章可修改'); return }
  writeNode.data.revising = true
  writeNode.data.status = 'running'
  try {
    const data = await fetchJson('/api/ai/revise-article', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ article: writeNode.data.article, instruction }),
      signal: abortSignal(),
    }, 120000)
    if (data.error) throw new Error(data.error)
    writeNode.data.article = data.article || writeNode.data.article
    writeNode.data.params.revision = ''
    writeNode.data.status = 'done'
    writeNode.data.errorMsg = ''
    message.success('已按意见修改')
    console.log('[awf] revise done, len:', writeNode.data.article.length)
  } catch (e) {
    writeNode.data.status = 'error'
    writeNode.data.errorMsg = String(e.message || e).slice(0, 120)
    message.error('修改失败: ' + (e.message || e))
  } finally {
    writeNode.data.revising = false
  }
}

// ===== 交互 =====
function onConnect(conn) {
  edges.value.push({ id: `e${Date.now()}`, ...conn })
}
function onNodeClick({ node }) {
  if (runMode.value === 'manual') {
    resetStopIfManual()
    execNode(node.id)
  }
}
function openNode(node) {
  configNode.value = node
  configShow.value = true
}
function saveFlow() {
  localStorage.setItem(flowKey(), JSON.stringify({ nodes: nodes.value, edges: edges.value }))
  message.success('工作流已保存')
}
function loadFlow() {
  const saved = localStorage.getItem(flowKey())
  if (saved) {
    const f = JSON.parse(saved)
    nodes.value = f.nodes
    edges.value = f.edges
    message.success('已加载')
  } else {
    message.info('没有保存的工作流')
  }
}

// 配置弹窗
const configShow = ref(false)
const configNode = ref(null)
const configTitle = computed(() => configNode.value ? configNode.value.data.label : '')
function paramLabel(key) {
  const labels = { topic: '主题', style: '风格', wordCount: '字数', theme: '主题包', count: '图片数', size: '尺寸', title: '标题' }
  return labels[key] || key
}
</script>

<style scoped>
.awf { display: flex; flex-direction: column; height: 100vh; background: #f5f5f5; }
.awf-top { display: flex; align-items: center; gap: 12px; padding: 8px 12px; background: #fff; border-bottom: 1px solid #ddd; }
.awf-title { font-weight: 700; font-size: 15px; }
.awf-modes { flex: 1; }
.awf-actions { display: flex; gap: 6px; }
.awf-canvas { flex: 1; position: relative; }
.awf-bottom { padding: 4px 12px; background: #fff; border-top: 1px solid #ddd; font-size: 12px; color: #666; display: flex; gap: 8px; align-items: center; }
.awf-spin { animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
</style>
