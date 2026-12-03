<template>
  <!-- D6：AI-2「未绑定就地提示」
       以前没配模型时，用户只会在跑完之后看到一句红字（或者一篇假文章），
       然后得自己猜"该去哪配、配哪个功能"。这里把入口直接摆到出问题的地方。 -->
  <div v-if="show" class="aihint" :class="tone">
    <div class="aihint-main">
      <div class="aihint-title">
        <span class="aihint-dot"></span>
        {{ title }}
      </div>
      <p class="aihint-desc">{{ desc }}</p>
    </div>
    <div class="aihint-acts">
      <button class="aihint-btn" @click="goSettings">去设置</button>
      <button class="aihint-btn ghost" @click="recheck" :disabled="loading">
        {{ loading ? '检查中…' : '重新检查' }}
      </button>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'

const props = defineProps({
  /** 功能名：ai_writing / image_generation / image_editing / ai_analysis / ai_workflow / agent_assistant */
  functionName: { type: String, default: 'ai_writing' },
  /** 界面上叫它什么，用于文案：「AI 写作」 */
  label: { type: String, default: '' },
  /** 只有"未绑定"才显示；设为 true 则始终显示状态（含已绑定） */
  always: { type: Boolean, default: false },
  tone: { type: String, default: '' },   // '' | 'warn'
})

const router = useRouter()
const loading = ref(false)
const state = ref(null)      // 该功能的解析结果；null=还没拉到
const loaded = ref(false)

const label = computed(() => props.label || ({
  ai_writing: 'AI 写作', image_generation: '生图', image_editing: 'AI 修图',
  ai_analysis: 'AI 分析', ai_workflow: 'AI 工作流', agent_assistant: 'Agent 助手',
}[props.functionName] || props.functionName))

const resolvedName = computed(() => {
  const r = state.value && state.value.resolved
  return r ? `${r.name}（${r.provider} · ${r.model_name}）` : ''
})

const show = computed(() => {
  if (!loaded.value) return false              // 没拉到就不闪一下又消失
  if (state.value && state.value.resolved) return props.always
  return true
})

const title = computed(() => {
  if (state.value && state.value.resolved) return `「${label.value}」已绑定模型`
  return `「${label.value}」还没有绑定模型`
})

const desc = computed(() => {
  if (state.value && state.value.resolved) {
    return `当前生效：${resolvedName.value}。请求会真的打到这个模型。`
  }
  return `不配也能点执行，但结果只会是一句「未配置」——不会真的生成内容。`
    + ` 到 设置 →「AI 模型」添加一个模型（本地模型可不填 Key），再到「功能绑定」把它绑给「${label.value}」。`
})

function goSettings () {
  // 深链进设置页的 AI 模型页签（Settings 会读 ?tab=）
  router.push({ path: '/settings', query: { tab: 'models', fn: props.functionName } })
}

async function recheck () {
  loading.value = true
  try {
    const r = await fetch('/api/ai-config/state')
    const d = await r.json()
    const f = (d.functions || []).find(x => x.function_name === props.functionName)
    state.value = f || null
    loaded.value = true
  } catch (e) {
    loaded.value = true
  } finally {
    loading.value = false
  }
}

function onFocus () { recheck() }

onMounted(() => {
  recheck()
  window.addEventListener('focus', onFocus)
})

onBeforeUnmount(() => window.removeEventListener('focus', onFocus))
</script>

<style scoped>
.aihint { display: flex; gap: 12px; align-items: flex-start; justify-content: space-between;
  border: 1px solid #fde293; background: #fefdf6; border-radius: 10px; padding: 9px 12px;
  margin-bottom: 10px; }
.aihint.warn { border-color: #f3c2bd; background: #fdf7f6; }
.aihint-main { min-width: 0; }
.aihint-title { font-size: 12.5px; font-weight: 700; color: #8a6d00; display: flex;
  align-items: center; gap: 6px; }
.aihint.warn .aihint-title { color: #b42318; }
.aihint-dot { width: 7px; height: 7px; border-radius: 50%; background: #f9ab00; flex: none; }
.aihint-desc { margin: 3px 0 0; font-size: 11.5px; color: #5f6368; line-height: 1.7; }
.aihint-acts { display: flex; gap: 6px; flex: none; }
.aihint-btn { border: 0; background: #1a73e8; color: #fff; border-radius: 7px;
  padding: 5px 12px; font-size: 12px; cursor: pointer; white-space: nowrap; }
.aihint-btn:disabled { opacity: .55; cursor: not-allowed; }
.aihint-btn.ghost { background: #f1f3f4; color: #3c4043; }
</style>
