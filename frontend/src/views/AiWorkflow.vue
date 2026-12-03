<template>
  <div class="awf">
    <!-- 顶栏 -->
    <div class="awf-top">
      <div class="awf-title">AI 工作流</div>
      <div class="awf-mode-switch">
        <button class="awf-mode-btn" :class="{ active: flowMode === 'publish' }" title="从主题一路做到公众号文章"
                @click="switchFlowMode('publish')">推文制作</button>
        <button class="awf-mode-btn" :class="{ active: flowMode === 'apply' }" title="把文章套进你已有的模板排版（只换文字）"
                @click="switchFlowMode('apply')">模板套用</button>
      </div>
      <div class="awf-modes">
        <n-dropdown trigger="click" :options="historyOptions" @select="onHistorySelect">
          <n-button size="small" secondary title="恢复最近 5 次跑完的流程（含产物），点一条即回到当时的场景">历史快照 ({{ historyList.length }})</n-button>
        </n-dropdown>
      </div>
      <div class="awf-actions">
        <n-dropdown trigger="click" :options="moreOptions" @select="onMoreSelect">
          <n-button size="small" secondary title="保存 / 加载 / 清空当前工作流">更多</n-button>
        </n-dropdown>
        <n-button size="small" type="primary" :loading="running" title="从第一个节点一路跑到导出（通常 3~5 分钟）"
                  @click="runAll">执行全部</n-button>
        <n-button v-if="running || hasActiveNode" size="small" type="error" title="中断当前请求，已完成的节点保留产物"
                  @click="stopFlow">停止</n-button>
      </div>
    </div>

    <!-- 首次进入的三步引导：一条横条，不弹窗、不遮挡画布，读过就不再出现（E3） -->
    <div v-if="showGuide" class="awf-guide">
      <span class="awf-guide-title">第一次用？三步就够</span>
      <span class="awf-guide-i"><b>1</b> 在「主题输入」写下这次要写的题目</span>
      <span class="awf-guide-i"><b>2</b> 点右上「执行全部」，等它跑完</span>
      <span class="awf-guide-i"><b>3</b> 「图片编排」会停下等你填图，填好点「继续」</span>
      <button class="awf-guide-x" @click="dismissGuide">知道了</button>
    </div>

    <!-- D6：未绑定模型就地提示（AI-2）。配好了这里不占位 -->
    <AiBindingHint function-name="ai_writing" label="AI 写作" />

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
        @connect="onConnect"
      >
        <template #node-generic="props">
          <WorkflowNode :data="props.data" :id="props.id" :selected="props.selected" @exec="execOne" @open="openNode" @reassemble="reassemble" @continue="continueFromImage" @resave="resave" @revise="reviseArticle" />
        </template>
        <Background pattern-color="#aaa" :gap="16" />
        <Controls />
        <MiniMap />
      </VueFlow>
    </div>

    <!-- 底部状态栏：左边流程进度（六步一览、点一步定位），右边一句话行动指令（E3） -->
    <div class="awf-bottom">
      <div class="awf-steps">
        <button v-for="(s, i) in stepList" :key="s.key" class="awf-step" :class="'is-' + s.state"
                :title="`${s.label}：${stepStateText(s.state)}（点击定位到节点）`"
                @click="focusStep(s)">
          <span class="awf-step-no">{{ i + 1 }}</span>{{ s.label }}
        </button>
      </div>
      <div class="awf-statusline">
        <span v-if="running" class="awf-spin">⏳</span>
        <span class="awf-status">{{ statusLine }}</span>
        <span v-if="hintText" class="awf-hint">· {{ hintText }}</span>
      </div>
    </div>

    <!-- 节点配置弹窗：按节点类型渲染**结构化表单**（第 50 批，E1）。
         以前是 `v-for params` 盲渲染 n-input —— 图片清单（数组）会被写成 "[object Object]" 字符串，
         之后图片节点 `.splice` 直接崩；mode 也能被改成任意串。现在只放标量字段，
         数组/对象类参数一律不进通用弹窗（在卡片上编辑）。 -->
    <n-modal v-model:show="configShow" preset="card" :title="configTitle" style="width: 480px;">
      <div v-if="configNode">
        <n-form v-if="configFields.length" label-placement="left" :label-width="76">
          <n-form-item v-for="f in configFields" :key="f.key" :label="f.label">
            <n-input v-if="f.type === 'text'" v-model:value="configNode.data.params[f.key]"
                     :placeholder="f.placeholder || ''" />
            <n-input v-else-if="f.type === 'textarea'" type="textarea"
                     :autosize="{ minRows: 3, maxRows: 8 }"
                     v-model:value="configNode.data.params[f.key]" :placeholder="f.placeholder || ''" />
            <n-input-number v-else-if="f.type === 'number'" v-model:value="configNode.data.params[f.key]"
                            :min="f.min" :max="f.max" :step="f.step || 100" style="width: 100%" />
            <n-select v-else-if="f.type === 'select'" v-model:value="configNode.data.params[f.key]"
                      :options="f.options" />
            <!-- 第 55 批 C3：布尔开关；hint 放占位说明（弹窗里没有第二行位置） -->
            <div v-else-if="f.type === 'boolean'" class="awf-cfg-bool">
              <n-switch v-model:value="configNode.data.params[f.key]" size="small" />
              <span v-if="f.placeholder" class="awf-cfg-hint">{{ f.placeholder }}</span>
            </div>
          </n-form-item>
        </n-form>
        <div class="awf-cfg-tip">{{ configTip }}</div>
        <div style="text-align: right; margin-top: 8px;">
          <n-button type="primary" size="small" @click="configShow = false">完成</n-button>
        </div>
      </div>
    </n-modal>

    <!-- 清空确认（从「更多」下拉里进来）：naive-ui 只在 message-provider 内，没有 dialog-provider，
         所以用 n-modal 自带对话框，不引入新的 provider -->
    <n-modal v-model:show="clearConfirmShow" preset="dialog" type="warning" title="清空工作流？"
             content="会删除当前工作流所有节点的内容和布局，回到默认流程；已导出的文章不受影响。"
             positive-text="清空" negative-text="取消" @positive-click="confirmClear" />
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { VueFlow, useVueFlow } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { MiniMap } from '@vue-flow/minimap'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import '@vue-flow/controls/dist/style.css'
import '@vue-flow/minimap/dist/style.css'
import WorkflowNode from '../components/workflow/WorkflowNode.vue'
import AiBindingHint from '../components/AiBindingHint.vue'
import { normalizeArticleTopLevel, cjkCount } from '../utils/articleHtml.js'
import { useMessage } from 'naive-ui'
import userSettings from '../utils/userSettings'

const message = useMessage()

// 探针入口：`?sgdebug=1` 把收编函数挂到 window。
// A1 的守恒断言要直接调**真实实现**（不复制一份逻辑到探针里，避免"看着像其实不是"）。
if (typeof window !== 'undefined' && location.search.includes('sgdebug')) {
  window.__sgNormalize = normalizeArticleTopLevel
  window.__sgCjkCount = cjkCount
}

// ===== 运行状态（第 46 批：只保留自动流水，删掉「手动逐节点」）=====
const running = ref(false)
const statusText = ref('就绪')

// ===== 首次引导（E3）：localStorage 记已读，老用户不再出现 =====
const GUIDE_KEY = 'awf-guide-seen'
const showGuide = ref(false)
try { showGuide.value = !localStorage.getItem(GUIDE_KEY) } catch { showGuide.value = false }
function dismissGuide() {
  showGuide.value = false
  try { localStorage.setItem(GUIDE_KEY, '1') } catch {}
}

// ===== 流程进度（E3）：把「我现在走到哪、卡在哪」变成看得见的一排状态 ─────
// 步骤定义跟画布上的真实节点 kind 对齐，不另建一套数据；节点状态变了，进度自然跟着变。
const STEPS_PUBLISH = [
  { key: 'topic', label: '主题', kinds: ['topic'] },
  { key: 'plan', label: '分析/写作', kinds: ['theme', 'write'] },
  { key: 'image', label: '配图', kinds: ['image'] },
  { key: 'assemble', label: '装配', kinds: ['assemble'] },
  { key: 'preview', label: '预览', kinds: ['preview'] },
  { key: 'export', label: '导出', kinds: ['export'] },
]
const STEPS_APPLY = [
  { key: 'tpl', label: '模板', kinds: ['apply-input'] },
  { key: 'article', label: '文章', kinds: ['apply-article'] },
  { key: 'apply', label: '套用', kinds: ['apply-template'] },
  { key: 'preview', label: '预览', kinds: ['apply-preview'] },
  { key: 'export', label: '导出', kinds: ['apply-export'] },
]
const stepsDef = computed(() => (flowMode.value === 'apply' ? STEPS_APPLY : STEPS_PUBLISH))

function stepState(def) {
  const ns = (nodes.value || []).filter(n => n.data && def.kinds.includes(n.data.kind))
  if (!ns.length) return 'absent'
  const st = ns.map(n => n.data.status || 'idle')
  if (st.includes('error')) return 'error'
  if (st.includes('running')) return 'running'
  if (st.includes('waiting')) return 'waiting'
  if (st.every(s => s === 'done')) return 'done'
  if (st.includes('done')) return 'partial'
  if (st.includes('stopped')) return 'stopped'
  return 'idle'
}
const stepList = computed(() => stepsDef.value.map(d => ({ ...d, state: stepState(d) })))
function stepStateText(s) {
  return {
    done: '已完成', running: '运行中', waiting: '等你操作', error: '失败',
    partial: '部分完成', stopped: '已停止', idle: '未开始', absent: '当前流程没有这一步',
  }[s] || ''
}
// 点进度条上的一步 → 把画布对准那一步的节点（不是跳转页面，画布还在原地）
function focusStep(s) {
  const n = (nodes.value || []).find(x => x.data && s.kinds.includes(x.data.kind))
  if (!n) { message.info(`当前工作流里没有「${s.label}」这一步`); return }
  try { vf.fitView({ nodes: [n.id], duration: 400, maxZoom: 1.1, padding: 0.35 }) } catch (e) {
    console.warn('[awf] fitView:', e)
  }
}

// 一句话行动指令：只说「现在该做什么」，不复述状态
const hintText = computed(() => {
  const ns = nodes.value || []
  if (!ns.length) return ''
  if (running.value) return ''
  const err = ns.find(n => n.data && n.data.status === 'error')
  if (err) return '点这个节点看错误详情，改好参数后可以只重跑它'
  const wait = ns.find(n => n.data && n.data.status === 'waiting')
  if (wait) {
    const imgs = wait.data.images || []
    const filled = imgs.filter(i => i && i.url).length
    return imgs.length
      ? `${imgs.length} 个图位已填 ${filled} 个，填完点节点里的「继续」`
      : '填好图后点节点里的「继续」'
  }
  const done = ns.filter(n => n.data.status === 'done')
  if (!done.length) {
    const topic = ns.find(n => n.data.kind === 'topic')
    return String(topic?.data?.params?.topic || '').trim()
      ? '点右上「执行全部」开始'
      : '先在「主题输入」写下题目'
  }
  if (stopRequested.value) return '可以点单个节点的 ▶ 继续，或重新点「执行全部」'
  const exportKind = flowMode.value === 'apply' ? 'apply-export' : 'export'
  const exp = ns.find(n => n.data.kind === exportKind)
  if (exp && exp.data.status === 'done') return '已存成文章，可以回编辑器继续微调'
  return '接着跑：点节点的 ▶ 单步跑，或右上「执行全部」'
})

// 状态行：默认文本是「就绪」，但画布上可能已经有等待/失败（比如从历史快照恢复进来）。
// 这时只说「就绪」等于说谎——按画布现状给一句真话（E3）。
const statusLine = computed(() => {
  if (statusText.value && statusText.value !== '就绪') return statusText.value
  if (running.value) return '执行中…'
  const ns = nodes.value || []
  const err = ns.find(n => n.data && n.data.status === 'error')
  if (err) return `失败：${cleanLabel(err.data.label)}`
  const wait = ns.find(n => n.data && n.data.status === 'waiting')
  if (wait) return `等待你操作：${cleanLabel(wait.data.label)}`
  const done = ns.filter(n => n.data && n.data.status === 'done').length
  if (done) return `已完成 ${done} 个节点`
  return '就绪'
})

// ===== 停止控制（任意时刻可中断）=====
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
// 停止后用户「继续/重新装配/再次保存」= 新的一次运行，重置停止状态
function resetStop() {
  if (stopRequested.value) {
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
// ===== 工作流模式：推文制作 / 模板套用（两个独立工作流，顶部按钮切换）
// 旧的「模板学习」模式已下线：学习统一走「风格库」（编译器量画像），不再用 LLM 写文字描述 =====
// 老用户缓存里可能是已下线的 'learn' → 归一到 publish，否则画布会空
const _savedMode = userSettings.getSync('awf-mode', 'publish')
const flowMode = ref(['publish', 'apply'].includes(_savedMode) ? _savedMode : 'publish')
const flowKey = () => flowMode.value === 'apply' ? 'awf-flow-apply' : 'awf-flow'
const vf = useVueFlow()

const DEFAULT_FLOW = () => ({
  nodes: [
    // 坐标按「卡片实际高度」留了间距：主题分析卡展开有 500+ px 高，
    // 以前它和写作卡同 x、y 只差 340 → 默认画布上两张卡直接叠在一起（D1 截图抓到）。
    { id: 'n-topic', type: 'generic', position: { x: 40, y: 340 }, data: { kind: 'topic', label: '📝 主题输入', params: { topic: '井冈山精神学习心得', content: '' }, status: 'idle' } },
    { id: 'n-theme', type: 'generic', position: { x: 470, y: 20 }, data: { kind: 'theme', label: '🎨 主题分析', params: { topic: '', content: '' }, status: 'idle', analysis: null } },
    { id: 'n-write', type: 'generic', position: { x: 470, y: 640 }, data: { kind: 'write', label: '📄 文章生成', params: { mode: 'ai', wordCount: 1800, images: [{ name: '图1-活动合照', desc: '' }], templateId: '' }, status: 'idle', article: null, imageList: [] } },
    { id: 'n-image', type: 'generic', position: { x: 1010, y: 320 }, data: { kind: 'image', label: '🖼 图片编排', params: {}, status: 'idle', images: [] } },
    { id: 'n-assemble', type: 'generic', position: { x: 1460, y: 280 }, data: { kind: 'assemble', label: '🧩 图文装配', params: { aesthetic: '平衡', animate: false }, status: 'idle', html: null } },
    { id: 'n-preview', type: 'generic', position: { x: 1960, y: 260 }, data: { kind: 'preview', label: '👀 预览', params: {}, status: 'idle' } },
    { id: 'n-export', type: 'generic', position: { x: 2420, y: 300 }, data: { kind: 'export', label: '💾 导出', params: { title: '' }, status: 'idle' } },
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
  try { old = userSettings.getSync('awf-flow-apply', null) } catch {}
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

// 刷新 / 切模式 / 恢复记忆之后：把「运行中」这类**瞬时**状态清掉。
// 以前 status 会被一起存进缓存，重进页面还挂着 ⏳，看着像卡死（第 50 批，E1）。
// waiting 要保留：图片编排在等用户填图，是有意义的状态。
function sanitizeStatuses(list) {
  ;(list || []).forEach(n => {
    const d = n.data || (n.data = {})
    if (d.status === 'running') d.status = 'idle'
    if (d.revising) d.revising = false
  })
  return list
}

onMounted(() => {
  if (flowMode.value === 'apply') {
    const f = loadApplyFlow()
    nodes.value = sanitizeStatuses(f.nodes)
    edges.value = f.edges
    reflowNodes()
    return
  }
  const saved = userSettings.getSync(flowKey(), null)
  if (saved) {
    try {
      // ⚠️ getSync 已经 JSON.parse 过了（userSettings.js:48），这里再 parse 会抛
      // "Unexpected token o" → 被 catch 静默吞掉 → 每次进页面都回退默认工作流，
      // 用户看到的正是「退出这个页面原有的没保存，工作到一半直接没有了」。
      const f = migrateFlow(saved)
      nodes.value = sanitizeStatuses(f.nodes)
      edges.value = f.edges
      reflowNodes()
      return
    } catch {}
  }
  const f = DEFAULT_FLOW()
  nodes.value = sanitizeStatuses(f.nodes)
  edges.value = f.edges
  reflowNodes()
})

// 切换工作流模式（推文/套用），各自独立保存
function switchFlowMode(mode) {
  if (mode === flowMode.value) return
  // ⚠️ 必须先把**当前**模式的内容立刻落盘再切（第 59 批 F4）。
  // 以前这里直接改 flowMode：500ms 防抖里挂着的那个 timer 会在切换后才执行，
  // 而回调里的 flowKey() 是按**切换后**的 flowMode 求值的 ——
  // 用户在推文页改完最后一句、半秒内切到套用页，那句改动就被写进了套用页的 key，
  // 推文页反而丢了。切模式前 flush 一次，两个模式各存各的。
  flushSaveNow()
  flowMode.value = mode
  userSettings.set('awf-mode', mode)
  if (mode === 'apply') {
    // 套用工作流：标准结构 + 迁移用户数据（结构永不残缺，连线不断）
    const f = loadApplyFlow()
    nodes.value = sanitizeStatuses(f.nodes)
    edges.value = f.edges
    reflowNodes()
    return
  }
  const saved = userSettings.getSync(flowKey(), null)
  if (saved) {
    try {
      const f = migrateFlow(saved)
      nodes.value = sanitizeStatuses(f.nodes)
      edges.value = f.edges
      reflowNodes()
      return
    } catch {}
  }
  const f = DEFAULT_FLOW()
  nodes.value = sanitizeStatuses(f.nodes)
  edges.value = f.edges
  reflowNodes()
}

// ===== 自动保存：节点内容/位置/结果变化 → debounce 写缓存 + 镜像后端 =====
let saveTimer = null
function persistFlow() {
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = setTimeout(() => {
    saveTimer = null
    writeFlowNow()
  }, 500)
}
/** 立刻落盘（切模式/离开页面前调；同时消掉挂起的防抖 timer，避免"迟到的写"覆盖新状态） */
function flushSaveNow() {
  if (saveTimer) { clearTimeout(saveTimer); saveTimer = null }
  writeFlowNow()
}
function writeFlowNow() {
  try {
    // 只落「画布真数据」：VueFlow 运行期会往节点上塞 dimensions / handleBounds /
    // computedPosition / events / dragging / resizing / initialized / isParent / selected。
    // 这些是**渲染缓存**：既白占体积（实测 awf-flow 里一半以上是它们），
    // 又会在恢复时把旧尺寸带回画布 → 连线端点按过期尺寸画，看着像"线断了"。
    // cleanFlow() 一直只给历史快照用，自动保存这里漏了（第 59 批 F4）。
    const f = cleanFlow()
    userSettings.set(flowKey(), { ...f, savedAt: Date.now() })
  } catch (e) {
    console.warn('[awf] 自动保存失败:', e)
  }
}
watch(() => nodes.value, persistFlow, { deep: true })
watch(() => edges.value, persistFlow, { deep: true })

/**
 * 换一批节点后让 VueFlow 重算连线端点。
 * 节点里大量内容是异步渲染的（预览 iframe / 分析结果 / 图片缩略图），
 * 换画布那一刻量到的高度是错的 —— 不重算就会出现「连线端点在卡片中间」或干脆断开。
 * 300ms 是等 v-html/iframe 首帧落定的经验值（原代码在 onMounted 里用的同一档）。
 */
function reflowNodes() {
  setTimeout(() => {
    try { vf.updateNodeInternals(nodes.value.map(n => n.id)) } catch (e) {
      console.warn('[awf] updateNodeInternals:', e)
    }
  }, 300)
}

// 离开页面（Vue Router 切换不触发 pagehide）时立刻落盘，别让 500ms 防抖丢掉最后一步编辑
onBeforeUnmount(() => {
  flushSaveNow()
})

// ===== 记忆模式：近 5 次「完整流程执行结束后的场景」=====
// 用裸 localStorage，不进 userSettings 的后端镜像：5 份画布 ≈ 85KB，
// 超过 pagehide keepalive 的 64KB 上限，镜像会静默丢包。
const HISTORY_KEY = 'awf-history'
const HISTORY_MAX = 5
const historyList = ref([])

function loadHistory() {
  try {
    const raw = localStorage.getItem(HISTORY_KEY)
    const arr = raw ? JSON.parse(raw) : []
    historyList.value = Array.isArray(arr) ? arr : []
  } catch { historyList.value = [] }
}

// 只留画布真数据：VueFlow 运行期会往节点上塞 dimensions/handleBounds/computedPosition，
// 这些是"渲染缓存"，存进去既占空间又会在恢复时把旧尺寸带回来。
function cleanFlow() {
  return {
    nodes: (nodes.value || []).map(n => ({
      id: n.id,
      type: n.type || 'generic',
      position: { x: n.position?.x ?? 0, y: n.position?.y ?? 0 },
      data: JSON.parse(JSON.stringify(n.data || {})),
    })),
    edges: (edges.value || []).map(e => ({ id: e.id, source: e.source, target: e.target })),
  }
}

function recordHistory(label = '完整流程') {
  try {
    const flow = cleanFlow()
    if (!flow.nodes.length) return
    const sig = JSON.stringify(flow)
    const list = [...historyList.value]
    // 与上一条完全相同（没改动又点了一次执行）→ 不重复占一格
    if (list.length && JSON.stringify(list[0].flow) === sig) return
    const topicNode = flow.nodes.find(n => n.data && n.data.kind === 'topic')
    const topic = String(topicNode?.data?.params?.topic || '').trim().slice(0, 12)
    list.unshift({
      id: 'h' + Date.now(),
      ts: Date.now(),
      mode: flowMode.value,
      label: topic ? `${label} · ${topic}` : label,
      flow,
    })
    const next = list.slice(0, HISTORY_MAX)
    localStorage.setItem(HISTORY_KEY, JSON.stringify(next))
    historyList.value = next
  } catch (e) { console.warn('[awf] 记录历史失败:', e) }
}

const historyOptions = computed(() => {
  const opts = historyList.value.map(e => ({
    label: `${new Date(e.ts).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })} · ${e.label}`,
    key: e.id,
  }))
  if (!opts.length) opts.push({ label: '暂无记录 · 执行一次流程后自动生成', key: '__none__', disabled: true })
  opts.push({ type: 'divider', key: '__div__' })
  opts.push({ label: '🗑 清空记忆记录', key: '__clear__' })
  return opts
})

function onHistorySelect(key) {
  if (key === '__clear__') {
    historyList.value = []
    try { localStorage.removeItem(HISTORY_KEY) } catch {}
    message.success('已清空记忆记录')
    return
  }
  if (key === '__none__' || key === '__div__') return
  const e = historyList.value.find(x => x.id === key)
  if (!e) return
  // 恢复前先把当前画布落盘（否则 500ms 后的防抖会把旧画布盖回这个 key）
  flushSaveNow()
  // 恢复「执行结束后的场景」：节点输入、AI 结果、装配 HTML、状态、连线、位置全量还原
  flowMode.value = ['publish', 'apply'].includes(e.mode) ? e.mode : 'publish'
  userSettings.set('awf-mode', flowMode.value)
  nodes.value = sanitizeStatuses(JSON.parse(JSON.stringify(e.flow.nodes)))
  edges.value = JSON.parse(JSON.stringify(e.flow.edges))
  // 同步写回当前工作区，避免切模式/重进页面时又读回旧画布
  writeFlowNow()
  reflowNodes()
  message.success(`已恢复：${e.label}`)
}

loadHistory()

// 手动清除：清空当前模式的工作流
function clearFlow() {
  // 先掐掉挂起的防抖写：否则刚清空、500ms 后旧画布又被写回这个 key
  if (saveTimer) { clearTimeout(saveTimer); saveTimer = null }
  userSettings.remove(flowKey())
  const f = (flowMode.value === 'apply' ? APPLY_FLOW() : DEFAULT_FLOW())
  nodes.value = sanitizeStatuses(f.nodes)
  edges.value = f.edges
  reflowNodes()
  message.success('已清空，恢复默认工作流')
}

// 顶栏「更多」：把保存/加载/清空收进下拉，主按钮位留给「执行全部」（E3）
// 以前四个按钮平铺，主操作和工具混在一起，新用户第一眼不知道点哪个。
const clearConfirmShow = ref(false)
const moreOptions = [
  { label: '保存当前工作流', key: 'save' },
  { label: '加载已保存的版本', key: 'load' },
  { type: 'divider', key: 'div' },
  { label: '清空工作流（回到默认）', key: 'clear' },
]
function onMoreSelect(key) {
  if (key === 'save') saveFlow()
  else if (key === 'load') loadFlow()
  else if (key === 'clear') clearConfirmShow.value = true
}
function confirmClear() {
  clearConfirmShow.value = false
  clearFlow()
}

// ===== 节点执行 =====
// opts.cascade=true（默认）：跑完继续往下游扩散（执行全部 / 继续 / 重装配 都要）
// opts.cascade=false：只跑这一个节点（节点标题条的 ▶ 单步执行）
// execNode 递归深度：>0 表示是下游子节点，不重复 flush（统一由最外层刷一次）
let execDepth = 0
async function execNode(id, opts = {}) {
  const cascade = opts.cascade !== false
  const node = nodes.value.find(n => n.id === id)
  if (!node) { console.log('[awf] execNode no node:', id); return }
  if (node.data.status === 'running') return // 防重入：同一节点不并发跑两遍
  node.data.status = 'running'
  const isOutermost = execDepth === 0
  execDepth++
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
    // 单步执行到此为止：下游保留原产物，方便对照（想跑下游就点顶栏「执行全部」）
    if (!cascade) return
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
  } finally {
    execDepth--
    // ⚠️ 每个执行路径的最外层都要立刻落盘一次（第 63 批，复现两次）：
    // 节点状态变化走 persistFlow 的 500ms 防抖，装配这种长节点跑完用户直接关页 →
    // user_settings.json 里 assemble 还是 running、export 还是 idle，明明文章已导出。
    // 这条 finally 覆盖 runAll / continueFromImage / execOne / resave 等所有入口，
    // 比在每个调用方补 flush 更可靠；递归子树不重复写（isOutermost 守卫）。
    if (isOutermost) flushSaveNow()
  }
}

// 节点标题去掉 emoji 前缀（状态栏文案用，避免「📄 文章生成」里再塞图标）
function cleanLabel(s) {
  return String(s || '').replace(/^[^\u4e00-\u9fa5A-Za-z0-9]+/, '').trim()
}

// 单步执行（节点标题条的 ▶）：只跑这一步，不向下游扩散。
// 这是 E1 补的第一个功能缺口——以前 `exec` 事件声明了却从未触发、父级还漏传 id，等于没有单步执行。
async function execOne(id) {
  if (running.value) { message.info('流程正在执行，请先停止再单步运行'); return }
  resetStop()
  abortCtrl = new AbortController()
  const node = nodes.value.find(n => n.id === id)
  if (!node) return
  const label = cleanLabel(node.data.label)
  running.value = true
  statusText.value = `执行「${label}」…`
  try {
    await execNode(id, { cascade: false })
    const st = node.data.status
    if (st === 'error') statusText.value = `「${label}」失败：${node.data.errorMsg || '未知原因'}`
    else if (st === 'waiting') statusText.value = `「${label}」在等你填图（填好后点标题栏的「继续」）`
    else if (st === 'stopped') statusText.value = `「${label}」已停止`
    else statusText.value = `「${label}」完成（下游未执行）`
  } finally {
    running.value = false
  }
}

// 一轮执行的结论：失败 / 等待人工 / 完成 —— 不再无条件报「完成」（第 50 批，E1）
function summarizeRun() {
  if (stopRequested.value) return { ok: false, short: '执行中断', text: '已停止' }
  const errs = nodes.value.filter(n => n.data.status === 'error')
  if (errs.length) {
    const first = errs[0]
    return {
      ok: false, short: `执行失败（${errs.length} 个节点）`,
      text: `失败 ${errs.length} 个节点：${errs.map(n => cleanLabel(n.data.label)).join('、')}`
        + (first.data.errorMsg ? ` —— ${first.data.errorMsg}` : ''),
    }
  }
  const waits = nodes.value.filter(n => n.data.status === 'waiting')
  if (waits.length) {
    return {
      ok: false, short: '等待人工填图',
      text: `等待你操作：${waits.map(n => cleanLabel(n.data.label)).join('、')}（填好图片后点节点标题栏的「继续」）`,
    }
  }
  return { ok: true, short: '执行完成', text: '完成' }
}

// 按类型往上找最近的节点。
// 以前是 `nodes.find(n => edges.some(e => e.source===n.id && e.target===node.id))`——
// 取的是"第一条入边"，多入边时抓到谁完全看连线顺序（第 50 批，F11）。
function findUp(kind, fromId) {
  const seen = new Set()
  const walk = (id) => {
    if (seen.has(id)) return undefined
    seen.add(id)
    for (const e of edges.value.filter(x => x.target === id)) {
      const n = nodes.value.find(x => x.id === e.source)
      if (!n) continue
      if (n.data && n.data.kind === kind) return n
      const deeper = walk(n.id)
      if (deeper) return deeper
    }
    return undefined
  }
  return walk(fromId)
}

async function runNode(node) {
  const kind = node.data.kind
  if (kind === 'topic') return node.data.params
  if (kind === 'apply-input') return node.data.params
  if (kind === 'apply-article') return { article: node.data.params.article || '' }
  if (kind === 'apply-template') {
    // 模板套用（只替换文字）：读上游 模板输入/文章输入
    // 用统一的 findUp（以前这里内联了一份 findUpDeep，两份逻辑迟早分叉）
    const input = findUp('apply-input', node.id)
    const articleNode = findUp('apply-article', node.id)
    const tpl = input?.data?.params?.templateHtml || node.data.params.templateHtml || ''
    if (!tpl.trim()) throw new Error('请先在「模板输入」粘贴模板 HTML')
    const article = articleNode?.data?.params?.article || ''
    // strategy=exact：编译器确定性填充（结构/样式 0 改动），后端失败会自动降级 rewrite
    const data = await fetchJson('/api/ai/apply-template', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        template_html: tpl, article, images: [], mode: 'article_only',
        strategy: node.data.params.strategy || 'exact',
      }),
      signal: abortSignal(),
    }, 300000)
    if (data.error) throw new Error(data.error)
    // 落库存**相对路径**（第 59 批 F4）：以前这里把 location.origin 烘进 node.data.html，
    // 换端口/换机器就整篇裂图，而且编辑器里刚好能显示、发现不了。
    node.data.html = data.html || ''
    node.data.fillInfo = {
      method: data.method || 'rewrite',
      slots_filled: data.slots_filled ?? null,
      slots_fillable: data.slots_fillable ?? null,
      coverage: data.coverage ?? null,
      appended: data.appended ?? 0,
      warnings: data.warnings || [],
    }
    return data
  }
  if (kind === 'apply-preview') {
    // 预览：取套用节点 HTML 渲染。落库存相对路径，绝对化交给渲染层（WorkflowNode）
    const apply = nodes.value.find(n => n.data.kind === 'apply-template')
    node.data.html = apply?.data?.html || ''
    return { html: node.data.html }
  }
  if (kind === 'apply-export') {
    // 导出：存为文章
    const apply = nodes.value.find(n => n.data.kind === 'apply-template')
    let html = apply?.data?.html || ''
    if (!html) throw new Error('请先运行「模板套用」')
    // 落库口径统一为相对路径（第 59 批 F4）；老数据里烘死的 localhost 也在这里抹回
    html = unabsolutizeLocal(html)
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
    // 上游主题输入节点的数据（按类型找，不按"第一条入边"猜）
    const topicNode = findUp('topic', node.id)
    const topic = node.data.params.topic || topicNode?.data?.params?.topic || ''
    const content = node.data.params.content || topicNode?.data?.params?.content || ''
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
    // 上游主题输入（按类型找）
    const topicNode = findUp('topic', node.id)
    const topic = topicNode?.data?.params?.topic || ''
    const content = topicNode?.data?.params?.content || ''
    const mode = node.data.params.mode || 'ai'
    if (mode === 'ai') {
      // AI 生成：用户定义的图片清单（图N-用途）→ AI 写文章 + 配图位标记
      const imgSpec = (node.data.params.images || []).map((im, i) => `${i + 1}. ${im.name || ''}${im.desc ? '（' + im.desc + '）' : ''}`).join('\n')
      const data = await fetchJson('/api/ai/generate-article', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic, content, image_spec: imgSpec,
          word_count: node.data.params.wordCount || 1800,
          template_id: node.data.params.templateId || '',
          style_profile_id: node.data.params.styleProfileId || '' }),
        signal: abortSignal(),
      }, 300000) // 4000 字上限 + 慢时段：默认 150s 会误报超时（第 50 批，F6）
      if (data.error) throw new Error(data.error)
      node.data.article = data.article
      node.data.imageList = data.image_list || []
      // 第 54/55 批：后端已经单独拆出标题（12~26 字，不含标点收尾），但这里原先只 return
      // {article, imageList} —— 标题被丢掉，卡片上的真标题和导出的默认标题都取不到。
      node.data.title = data.title || ''
      return { article: data.article, imageList: node.data.imageList, title: node.data.title }
    } else {
      // 我的文章：用户粘贴/上传 → AI 分析提取配图位
      const myArticle = node.data.params.myArticle || ''
      if (!myArticle) throw new Error('请粘贴或上传你的文章')
      const data = await fetchJson('/api/ai/analyze-article', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ article: myArticle }),
        signal: abortSignal(),
      }, 240000)
      if (data.error) throw new Error(data.error)
      node.data.article = data.article
      node.data.imageList = data.image_list || []
      node.data.title = data.title || ''
      return { article: data.article, imageList: node.data.imageList, title: node.data.title }
    }
  }
  if (kind === 'image') {
    // 图片编排：读上游文章生成节点的图片清单，动态生成图片框（按类型找 write）
    const writeUp = findUp('write', node.id)
    const imgList = writeUp?.data?.imageList || node.data.images || []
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
      body: JSON.stringify({ article, theme: themeWithComps, images,
          aesthetic: node.data.params.aesthetic || '平衡',
          // 第 78 批 P3：装配节点可切到 Agent 内循环（params.mode='agent'）。
          // 默认仍是 skeleton，老工作流零影响。
          mode: node.data.params.mode || 'skeleton',
          agent_budget: node.data.params.agentBudget || 2.0,
          agent_turns: node.data.params.agentTurns || 12,
          template_id: node.data.params.templateId || '',
          style_profile_id: node.data.params.styleProfileId || '',
          style_seed: node.data.styleSeed || 0,
          // 第 55 批 C3：装饰动画（SMIL 模板）+ 横幅用标题
          animate: !!node.data.params.animate,
          title: (writeNode?.data?.result?.title || writeNode?.data?.title || '').trim(),
          sign_text: (node.data.params.signText || '').trim() }),
      signal: abortSignal(),
    }, 470000) // 装配 Agent 两轮 DeepSeek：后端总预算 420s（长文慢时段实测单轮可到 326s），
               // 前端 fetch 要比它宽，否则会出现"后端还在跑、前端先断"（第 49 批）
    if (data.error) throw new Error(data.error)
    // 审美 Agent 信息（用到的组件/主题）
    node.data.usedComponents = data.used_components || []
    node.data.themeLabel = data.theme_label || ''
    node.data.generatedComponents = data.generated_components || []
    node.data.wxIssues = data.wx_issues || []
    node.data.retention = data.retention || null
    node.data.styleInfo = data.style || null
    node.data.anim = data.anim || null            // C3：插了哪些动画 / 几个可播
    node.data.wxReport = data.wx_report || null   // C1：发到公众号会掉什么
    node.data.agentUsed = !!(data.used_components && data.used_components.length)
    // 第 78 批 P3：Agent 内循环的步数/花费/事件流，供节点展示时间线
    node.data.skeletonInfo = data.skeleton || null
    // 兜底插图：代码强制把【插图N】替换为对应图片（不依赖 AI 是否正确处理）
    let html = data.html || ''
    images.forEach((img, idx) => {
      const marker = `【插图${idx + 1}】`
      if (img.url && html.includes(marker)) {
        html = html.replace(new RegExp(escapeRegExp(marker), 'g'), `<img src="${img.url}" style="max-width:100%;height:auto;display:block;border-radius:8px;margin:12px 0;" alt="${img.name || ''}"/>`)
      }
    })
    // 顶层规范化（第 52 批 A1）：旧实现只认顶层 <section>，其余顶层块（p/h2/ul/img）和 <style>
    // 会被整段丢掉——用户那次真实运行 430 字进、268 字出。现在全收编 + 汉字数守恒断言，不等就回退原 HTML。
    const norm = normalizeArticleTopLevel(html)
    html = norm.html
    node.data.extractedStyles = norm.styles || []
    node.data.htmlStats = norm.stats
    if (norm.stats && norm.stats.reverted) {
      node.data.wxIssues = [...(node.data.wxIssues || []), '顶层收编前后字数不等，已保留原始结构（未做整理）']
    }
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
    // 取上游装配节点的 HTML 渲染预览。**数据里保持相对路径**，
    // 绝对化只在 WorkflowNode 的 iframe srcdoc 里做（第 59 批 F4）
    const assembleNode = nodes.value.find(n => n.data.kind === 'assemble')
    const html = assembleNode?.data?.html || ''
    node.data.html = html
    return { html }
  }
  if (kind === 'export') {
    // 存文章进编辑器（POST /api/articles）——装配 HTML 本身是 section 结构（内联样式完整），
    // 直接存库（Tiptap section 扩展能识别为积木），不再拆积木（splitHtmlToBlocks 会清 background/border 样式）
    const assembleNode = nodes.value.find(n => n.data.kind === 'assemble')
    const writeNode = nodes.value.find(n => n.data.kind === 'write')
    let html = assembleNode?.data?.html || ''
    // 落库存相对路径：以前这里把 location.origin 烘进正文，换端口/换机器整篇裂图
    // （第 59 批 F4，库里实测 2 篇被污染）。老数据里的 localhost 绝对地址一并抹回。
    html = unabsolutizeLocal(html)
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
    const prevId = node.data.exportedId
    node.data.exported = true
    node.data.exportedId = data.id || node.data.exportedId
    // recreated：旧文章已不可用（被删/在废稿）→ 本次是新建的。以前先赋值再比较 → 恒 false
    return { exported: true, id: node.data.exportedId, recreated: !!prevId && data.id !== prevId }
  }
  return {}
}

async function runAll() {
  if (running.value) return
  stopRequested.value = false
  abortCtrl = new AbortController()
  running.value = true
  statusText.value = '执行中...'
  // 把上一轮遗留的 error / stopped 清掉：否则这一轮明明重跑成功了，
  // summarizeRun() 仍会看到旧的 error 节点，报「执行失败」并把这个结论记进历史
  // （第 59 批 F4）。waiting 保留 —— 图片编排确实还在等用户填图。
  nodes.value.forEach(n => {
    if (n.data && ['error', 'stopped'].includes(n.data.status)) {
      n.data.status = 'idle'
      n.data.errorMsg = ''
    }
  })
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
    const sum = summarizeRun()
    statusText.value = sum.text
    // 记忆只在「真的跑完」时记「执行完成」；有失败/等填图就如实写，别让历史里全是"完成"
    if (!stopRequested.value) recordHistory(sum.short)
  }
}

// 正则转义（装配兜底插图用）
function escapeRegExp(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

/**
 * 本地绝对地址 → 相对路径（**落库前必过**）。
 *
 * 第 59 批 F4：导出链以前是 `html.replace(... location.origin ...)` 然后**把结果写进
 * `node.data.html` 与 `/api/articles`**，于是 `http://localhost:8000/uploads/x.png`
 * 被永久烘进文章正文（库里实测 2 篇）。换端口、换机器、或者把文章发给别人 —— 全是裂图，
 * 而编辑器里"刚好"能显示，根本发现不了。
 *
 * 现在口径反过来：**数据永远存相对路径 `/uploads/x.png`**，绝对化只发生在渲染层
 * （WorkflowNode 的 iframe srcdoc 副本），不回写。
 * 这个函数同时负责把老数据里已经烘死的地址抹回来，让新旧走同一条链路。
 */
function unabsolutizeLocal(html) {
  if (!html) return ''
  return String(html).replace(
    /(src|href)="https?:\/\/(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?\/(uploads|api\/images|static)/g,
    (m, attr, p) => `${attr}="/${p}`,
  )
}

// 图片编排节点：用户填图后点「继续」→ 跑下游（装配→预览→导出）
async function continueFromImage() {
  resetStop()
  const imageNode = nodes.value.find(n => n.data.kind === 'image')
  if (!imageNode) return
  imageNode.data.status = 'done'
  statusText.value = '继续执行下游…'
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
  // 点「继续」之后同样要刷新状态文案：以前只有「执行全部」的 finally 会写，
  // 于是跑完全流程后底部还挂着「等待你操作：图片编排」（D1 截图里被抓到）。
  statusText.value = summarizeRun().text
  if (!stopRequested.value) recordHistory('图片编排后继续')
}

// 再次保存/直接导出：用当前装配 HTML 保存（不重跑装配，快且不依赖 AI）
async function resave() {
  resetStop()
  const exportNode = nodes.value.find(n => n.data.kind === 'export')
  const assembleNode = nodes.value.find(n => n.data.kind === 'assemble')
  if (!exportNode) return
  // 如果装配节点还没跑过，先装配；否则直接用现有 html
  if (assembleNode && !assembleNode.data.html) {
    message.info('正在装配...')
    // cascade:false —— 后面本来就要单独跑导出，让它自己扩散会白跑一遍下游
    try { await execNode(assembleNode.id, { cascade: false }) } catch (e) { console.warn('[awf] 装配失败:', e) }
  }
  await execNode(exportNode.id)
  const id = exportNode.data.exportedId
  if (id) { message.success(`已保存文章 #${id}`); if (!stopRequested.value) recordHistory('导出完成') }
  else message.error('导出失败，请查看导出节点错误信息')
}

// 组件选择后重新装配
async function reassemble() {
  resetStop()
  const assembleNode = nodes.value.find(n => n.data.kind === 'assemble')
  if (!assembleNode) return
  message.info('正在用所选组件重新装配...')
  await execNode(assembleNode.id, { cascade: false })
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
// 双击标题栏打开配置：节点组件 emit 的是 id（以前 emit 的 `node` 是个未定义变量 → 弹窗永远空白）
function openNode(id) {
  const node = nodes.value.find(n => n.id === id)
  if (!node) return
  configNode.value = node
  configShow.value = true
}
function saveFlow() {
  // 与自动保存同一口径（只存画布真数据，不带 VueFlow 渲染缓存）
  flushSaveNow()
  message.success('工作流已保存')
}
function loadFlow() {
  const saved = userSettings.getSync(flowKey(), null)
  if (saved) {
    // 先落盘当前画布，避免挂着的防抖把刚加载的内容盖回去
    flushSaveNow()
    nodes.value = sanitizeStatuses(saved.nodes)
    edges.value = saved.edges
    reflowNodes()
    message.success('已加载')
  } else {
    message.info('没有保存的工作流')
  }
}

// ===== 节点配置弹窗（结构化表单）=====
// 只声明**标量**字段；数组/对象类（图片清单、analysis、templateId 等）不进弹窗，
// 避免「盲遍历 params」把数组写成字符串、把数字写成文本（第 50 批，E1）。
const CONFIG_SCHEMA = {
  topic: [
    { key: 'topic', label: '主题', type: 'text', placeholder: '输入主题' },
    { key: 'content', label: '内容', type: 'textarea', placeholder: '补充说明（可选）' },
  ],
  theme: [
    { key: 'topic', label: '主题', type: 'text', placeholder: '留空则用上游' },
    { key: 'content', label: '内容', type: 'textarea', placeholder: '留空则用上游' },
  ],
  write: [
    { key: 'mode', label: '模式', type: 'select', options: [
      { label: 'AI 生成', value: 'ai' }, { label: '我的文章', value: 'mine' }] },
    { key: 'wordCount', label: '字数', type: 'number', min: 600, max: 4000, step: 200 },
    { key: 'myArticle', label: '我的文章', type: 'textarea', placeholder: '「我的文章」模式下粘贴原文' },
  ],
  assemble: [
    { key: 'aesthetic', label: '审美', type: 'select', options: [
      { label: '简洁', value: '简洁' }, { label: '平衡', value: '平衡' }, { label: '华丽', value: '华丽' }] },
    { key: 'animate', label: '装饰动画', type: 'boolean', placeholder: '横幅淡入 / 分隔呼吸 / 点击落款（SMIL，微信可播）' },
    { key: 'signText', label: '落款文案', type: 'text', placeholder: '留空则用文章标题' },
  ],
  export: [{ key: 'title', label: '标题', type: 'text', placeholder: '留空则用文章标题' }],
  'apply-input': [{ key: 'templateHtml', label: '模板', type: 'textarea', placeholder: '粘贴模板 HTML' }],
  'apply-article': [{ key: 'article', label: '文章', type: 'textarea', placeholder: '粘贴文章正文' }],
  'apply-template': [
    { key: 'strategy', label: '填充', type: 'select', options: [
      { label: '精确填充（结构不变）', value: 'exact' }, { label: 'AI 重写（结构可能变）', value: 'rewrite' }] },
  ],
  'apply-export': [{ key: 'title', label: '标题', type: 'text', placeholder: '留空则用默认标题' }],
}
const CONFIG_TIP = {
  image: '图片清单在卡片上一格一格填（上传或从图库选），这里没有可改的字段。',
  preview: '预览节点没有参数，内容取上游装配结果。',
  'apply-preview': '预览节点没有参数，内容取上游「模板套用」结果。',
}
const configShow = ref(false)
const configNode = ref(null)
const configTitle = computed(() => configNode.value ? configNode.value.data.label : '')
const configFields = computed(() => CONFIG_SCHEMA[configNode.value?.data?.kind] || [])
const configTip = computed(() => {
  const k = configNode.value?.data?.kind
  return CONFIG_TIP[k] || '复杂参数（图片清单、风格画像、组件勾选）在卡片上编辑；这里只放基础标量字段。'
})
</script>

<style scoped>
.awf { display: flex; flex-direction: column; height: 100%; min-height: 0; background: #f5f5f5; }
.awf-top { display: flex; align-items: center; gap: 12px; padding: 8px 12px; background: #fff; border-bottom: 1px solid #ddd; }
.awf-title { font-weight: 700; font-size: 14px; color: #333; white-space: nowrap; }
/* 模式切换：分段落式（不是两个独立按钮），当前模式才亮 */
.awf-mode-switch { display: inline-flex; background: #f0f1f3; border-radius: 7px; padding: 2px; }
.awf-mode-btn {
  appearance: none; border: 0; background: transparent; color: #666;
  font-size: 12px; padding: 4px 11px; border-radius: 5px; cursor: pointer;
  transition: background .15s, color .15s;
}
.awf-mode-btn:hover { color: #333; }
.awf-mode-btn.active { background: #fff; color: #1a73e8; font-weight: 600; box-shadow: 0 1px 3px rgba(0,0,0,.12); }
.awf-modes { flex: 1; }
.awf-actions { display: flex; gap: 6px; }
.awf-canvas { flex: 1; position: relative; }
/* 首次引导：一条横条，占文档流不遮画布 */
.awf-guide {
  display: flex; align-items: center; gap: 16px; flex-wrap: wrap;
  padding: 6px 12px; background: #f2f7fe; border-bottom: 1px solid #d7e6fb;
  font-size: 12px; color: #4a5a6d;
}
.awf-guide-title { font-weight: 700; color: #1a73e8; }
.awf-guide-i { display: inline-flex; align-items: center; gap: 4px; }
.awf-guide-i b {
  display: inline-flex; align-items: center; justify-content: center;
  width: 15px; height: 15px; border-radius: 50%;
  background: #1a73e8; color: #fff; font-size: 10px; font-weight: 700;
}
.awf-guide-x {
  margin-left: auto; appearance: none; cursor: pointer;
  border: 1px solid #c3d8f5; background: #fff; color: #1a73e8;
  border-radius: 4px; padding: 2px 9px; font-size: 11.5px;
}
.awf-guide-x:hover { background: #e8f0fe; }
/* 底部：左流程进度 + 右一句话指令 */
.awf-bottom {
  padding: 5px 72px 5px 12px; background: #fff; border-top: 1px solid #ddd;
  font-size: 12px; color: #666; display: flex; gap: 10px; align-items: center; flex-wrap: wrap;
}
.awf-steps { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.awf-step {
  appearance: none; cursor: pointer;
  display: inline-flex; align-items: center; gap: 5px;
  border: 1px solid #e2e2e2; background: #fafafa; color: #8a8a8a;
  border-radius: 12px; padding: 1px 9px 1px 2px; font-size: 11.5px; line-height: 18px;
  transition: border-color .15s, color .15s, background .15s;
}
.awf-step:hover { border-color: #c9d4e0; color: #444; }
.awf-step-no {
  display: inline-flex; align-items: center; justify-content: center;
  width: 15px; height: 15px; border-radius: 50%;
  background: #ededed; color: #8a8a8a; font-size: 10px; font-weight: 700;
}
.awf-step.is-done { color: #2e7d32; border-color: #c8e6c9; background: #f4faf3; }
.awf-step.is-done .awf-step-no { background: #2e7d32; color: #fff; }
.awf-step.is-running { color: #1565c0; border-color: #bbdefb; background: #f2f7fe; }
.awf-step.is-running .awf-step-no { background: #1565c0; color: #fff; }
.awf-step.is-waiting { color: #a15c00; border-color: #ffe0a3; background: #fff8e8; }
.awf-step.is-waiting .awf-step-no { background: #e08a00; color: #fff; }
.awf-step.is-error { color: #c62828; border-color: #ffcdd2; background: #fdf3f3; }
.awf-step.is-error .awf-step-no { background: #c62828; color: #fff; }
.awf-step.is-partial { color: #1565c0; border-color: #cfe3f7; background: #fbfdff; }
.awf-statusline { margin-left: auto; display: flex; align-items: center; gap: 6px; min-width: 0; }
.awf-status { color: #666; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 46vw; }
.awf-hint { color: #8a94a6; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 40vw; }
.awf-spin { animation: spin 1s linear infinite; }
.awf-cfg-tip { margin-top: 4px; font-size: 12px; line-height: 1.6; color: #888; }
.awf-cfg-bool { display: flex; align-items: center; gap: 8px; }
.awf-cfg-hint { font-size: 12px; color: #999; line-height: 1.5; }
@keyframes spin { to { transform: rotate(360deg); } }
</style>
