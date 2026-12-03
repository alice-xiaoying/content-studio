<template>
  <div class="amp">
    <!-- ============ 顶栏 ============ -->
    <header class="amp-head">
      <div class="amp-head-txt">
        <h2>AI 模型</h2>
        <p class="amp-sub">
          云端服务填 API Key；<b>本地模型（Ollama / LM Studio / llama.cpp / vLLM）可以不填 Key</b>，只要服务在本机跑着。
          配好后到下方「功能绑定」指定每个功能用哪个模型。
        </p>
        <p v-if="usage.total" class="amp-usage">
          累计调用 <b>{{ usage.total }}</b> 次 · 今日 <b>{{ usage.today.calls }}</b> 次
          <span v-if="usage.today.fails" class="bad">（失败 {{ usage.today.fails }}）</span>
          <span v-if="usage.today.tokens" class="dim"> · 今日 tokens {{ usage.today.tokens }}</span>
          <span v-if="usage.last_error" class="bad">
            · 最近一次失败：{{ usage.last_error.kind }}
          </span>
        </p>
      </div>
      <div class="amp-acts">
        <button class="btn ghost" @click="load" :disabled="busy">刷新</button>
        <button class="btn ghost" @click="testAll" :disabled="busy || !models.length">
          {{ testingAll ? '验证中…' : '全部验证' }}
        </button>
      </div>
    </header>

    <!-- ============ 供应商：云端 / 本地 / 本地生图 / 其它 ============ -->
    <div class="amp-prov-groups">
      <div v-for="g in providerGroups" :key="g.key" class="amp-prov-group">
        <div class="amp-prov-label">
          <span class="amp-prov-dot" :class="g.key"></span>{{ g.label }}
          <em>{{ g.hint }}</em>
        </div>
        <div class="amp-providers">
          <button v-for="p in g.items" :key="p.id" class="amp-prov"
                  :class="{ on: activeProvider === p.id }" @click="pickProvider(p.id)">
            <span class="amp-prov-name">{{ p.name }}</span>
            <span class="amp-prov-n">
              <!-- 生图引擎（ComfyUI）显示的是"跑没跑"，不是"配了几个对话模型" ——
                   以前这里写「未配置」，用户点进去却是个 /v1/chat/completions 表单，
                   只能再去「生图后端」配 → 这就是"踢皮球"的现场（用户 2026-11-03） -->
              <template v-if="p.kind === 'image'">
                <i class="amp-mini-dot" :class="comfyAvailable ? 'on' : 'off'"></i>{{ comfyAvailable ? '运行中' : '未运行' }}
              </template>
              <template v-else-if="countByProvider(p.id)">{{ countByProvider(p.id) }} 个已配</template>
              <template v-else>未配置</template>
            </span>
          </button>
        </div>
      </div>
    </div>

    <!-- ============ 本地 ComfyUI：就地配，不往别的页签踢 ============ -->
    <section v-if="isComfyProvider" class="amp-card amp-comfy">
      <div class="amp-card-head">
        <h3>本地 ComfyUI</h3>
        <span class="dim">本地生图引擎 · 不走对话接口，不需要 Key</span>
      </div>
      <div class="amp-comfy-status">
        <i class="amp-mini-dot" :class="comfyAvailable ? 'on' : 'off'"></i>
        <b>{{ comfyAvailable ? '运行中' : '未运行' }}</b>
        <span class="dim">{{ comfyDesc }}</span>
        <button class="btn ghost small" @click="loadComfyStatus" :disabled="comfyLoading">
          {{ comfyLoading ? '检查中…' : '刷新状态' }}
        </button>
        <button v-if="comfyAvailable" class="btn ghost small" @click="openComfy">打开 ComfyUI</button>
      </div>
      <p class="amp-comfy-note">
        ComfyUI 只负责<b>生图</b>，所以这里不会出现对话模型 —— 刚才在别处看到的「未配置」与语言模型无关。
        要让它认到你的模型，在下面把<b>模型目录</b>接进来（映射已有目录 / 直放），配完<b>重启 ComfyUI</b> 生效。
        生图工作流与出图入口在「生图工作台」，不在这里。
      </p>
      <ModelPathsPanel />
    </section>

    <!-- ============ 主体：左侧列表 + 右侧表单 ============ -->
    <div v-else class="amp-body">
      <!-- 左：模型列表（独立滚动） -->
      <aside class="amp-side">
        <div class="amp-side-head">
          <h3>模型 <span class="dim">{{ listForProvider.length }}</span></h3>
          <button class="btn small" @click="newModel()">+ 新建</button>
        </div>

        <input v-if="listForProvider.length > 5" v-model="keyword" class="amp-search"
               placeholder="搜索名称 / 模型标识（Esc 清空）"
               @keydown.esc="keyword = ''" />

        <div class="amp-side-list">
          <p v-if="!listForProvider.length" class="amp-empty">
            这个供应商还没有配置模型。<br />
            点「+ 新建」→ 填好 Key（本地模型可留空）→ 先「验证连接」→ 再保存。
          </p>

          <ul class="amp-list">
            <li v-for="m in filteredList" :key="m.id"
                :class="{ on: draft && draft.id === m.id, off: !m.enabled }">
              <div class="amp-row" @click="edit(m)">
                <span class="dot" :class="statusOf(m)"></span>
                <div class="amp-row-main">
                  <div class="amp-row-name">
                    {{ m.name }}
                    <em v-if="m.priority > 1">P{{ m.priority }}</em>
                  </div>
                  <div class="amp-row-meta">
                    <code>{{ m.model_name }}</code>
                    <span v-if="needKey(m.provider) && !m.has_key" class="warn">未填 Key</span>
                    <span v-if="effectiveFns(m.id).length" class="live"
                          :title="'当前生效：' + effectiveFns(m.id).join(' / ')">
                      生效 · {{ effectiveFns(m.id).join('/') }}
                    </span>
                    <span v-if="usesToday(m.id)" class="dim">今日 {{ usesToday(m.id) }} 次</span>
                    <span v-if="lastErrOf(m.id)" class="warn" :title="'最近失败：' + lastErrOf(m.id)">
                      {{ lastErrOf(m.id) }}
                    </span>
                  </div>
                </div>
                <div class="amp-row-acts" @click.stop>
                  <button class="mini" @click="verify(m)" :disabled="verifying === m.id">
                    {{ verifying === m.id ? '测…' : '测' }}
                  </button>
                  <label class="sw" :title="m.enabled ? '已启用' : '已停用'">
                    <input type="checkbox" :checked="m.enabled" @change="toggle(m)" />
                    <span></span>
                  </label>
                  <button class="mini danger" @click="remove(m)">删</button>
                </div>
              </div>
              <p v-if="test[m.id] && !test[m.id].ok" class="amp-fail">{{ test[m.id].message }}</p>
              <p v-else-if="test[m.id]" class="amp-ok">{{ test[m.id].message || '连通' }}</p>
            </li>
          </ul>

          <p v-if="listForProvider.length && !filteredList.length" class="amp-empty">
            没有匹配「{{ keyword }}」的模型。
          </p>
        </div>
      </aside>

      <!-- 右：编辑器（独立滚动） -->
      <section class="amp-card amp-editor">
        <div class="amp-card-head">
          <h3>{{ draft && draft.id ? '编辑模型' : '新建模型' }}</h3>
          <span v-if="draft" class="dim">{{ preset.name }} · {{ preset.local ? '本地' : '云端' }}</span>
        </div>

        <!-- D7：真在做事的模型要一眼看出来，别让用户猜「我配的那个到底生效没」 -->
        <div v-if="draft && draft.id" class="amp-live-line">
          <span class="dim">当前生效：</span>
          <template v-if="effectiveFns(draft.id).length">
            <span class="live">{{ effectiveFns(draft.id).join(' / ') }}</span>
            <span class="dim">（这些功能的请求会真的打到这个模型）</span>
          </template>
          <span v-else class="dim">
            没有被任何功能用到 —— 到下方「功能绑定」把它勾进某个功能才会生效
          </span>
        </div>

        <div v-if="!draft" class="amp-empty">从左边选一个模型编辑，或点「+ 新建」。</div>

        <div v-else class="amp-form">
          <!-- 兼容性：最容易踩坑的地方，放到最上面并写清楚 -->
          <div class="amp-compat" :class="{ local: preset.local }">
            <div class="amp-compat-title">
              {{ preset.local ? '本地服务 · 不需要 API Key' : '连接须知 · 兼容性' }}
            </div>
            <ul>
              <li>
                本面板统一按 <b>OpenAI 兼容协议</b> 调用
                <code>/v1/chat/completions</code> 与 <code>/v1/models</code>。
              </li>
              <li v-if="preset.local">
                Base URL 填服务地址即可（通常 <code>{{ preset.base_url || 'http://127.0.0.1:端口' }}</code>），
                末尾 <code>/v1</code> 会自动补；<b>Key 留空也能用</b>。
              </li>
              <li v-else>
                Base URL <b>留空用官方默认</b>；用中转/代理服务时通常要自带 <code>/v1</code>。
              </li>
              <li>
                模型标识必须<b>与服务端完全一致</b>（大小写、斜杠都算）。填不准会返回 404 ——
                可先点「拉取列表」从服务端读回来，避免手抄错。
              </li>
              <li v-if="preset.local">
                连不上先查服务是否启动、端口是否被占用；本地首次加载大模型可能等十几秒。
              </li>
              <li v-else>
                报 401 = Key 错，402/429 = 余额或限流，404 = 模型名或 <code>/v1</code> 路径不对。
              </li>
            </ul>
          </div>

          <div class="amp-fields">
            <label class="fld">
              <span>显示名称</span>
              <input v-model="draft.name" data-field="name" placeholder="如：DeepSeek 写作 / 本地 Qwen" @blur="touchSave()" />
            </label>

            <label class="fld">
              <span>供应商</span>
              <select v-model="draft.provider" data-field="provider" @change="onProviderChange">
                <optgroup label="云端（需要 Key）">
                  <option v-for="p in providers.filter(x => !x.local)" :key="p.id" :value="p.id">{{ p.name }}</option>
                </optgroup>
                <optgroup label="本地（Key 可留空）">
                  <option v-for="p in providers.filter(x => x.local)" :key="p.id" :value="p.id">{{ p.name }}</option>
                </optgroup>
              </select>
            </label>

            <label class="fld">
              <span>
                模型标识
                <a v-if="preset.docs" :href="preset.docs" target="_blank" class="link">去哪里拿模型 / 安装 ↗</a>
              </span>
              <div class="fld-row">
                <input v-model="draft.model_name" data-field="model-name" list="model-presets" @blur="touchSave()"
                       :placeholder="preset.models && preset.models.length ? preset.models[0] : '如：qwen2.5:7b'" />
                <datalist id="model-presets">
                  <option v-for="x in preset.models || []" :key="x" :value="x" />
                  <option v-for="x in probeIds" :key="'p' + x" :value="x" />
                </datalist>
                <button class="mini" @click="fetchRemote" :disabled="probing">
                  {{ probing ? '拉取…' : '拉取列表' }}
                </button>
              </div>
              <small v-if="probeMsg" :class="probeOk ? 'ok' : 'bad'">{{ probeMsg }}</small>
            </label>

            <label class="fld">
              <span>
                API Key
                <i v-if="draft.has_key" class="saved">已保存，留空则不改</i>
                <i v-else-if="preset.local" class="saved">本地服务可留空</i>
              </span>
              <div class="fld-row">
                <input v-model="draft.api_key" data-field="api-key" type="password" autocomplete="new-password"
                       :placeholder="draft.has_key ? '••••••••（留空保持不变）'
                         : (preset.local ? '本地一般不需要，留空即可' : '粘贴 Key')" />
                <button class="mini" @click="toggleKey">{{ showKey ? '隐藏' : '显示' }}</button>
              </div>
            </label>

            <label class="fld">
              <span>
                Base URL
                <i v-if="draft.base_url !== (preset.base_url || '')" class="saved" @click="resetBase">恢复默认</i>
              </span>
              <input v-model="draft.base_url" data-field="base-url" :placeholder="preset.base_url || 'https://…'" @blur="touchSave()" />
              <small class="dim">留空用默认；末尾 /v1 会自动补齐</small>
            </label>
          </div>

          <div class="amp-params">
            <h4>生成参数 <span class="dim">（写进该模型的默认调用参数，功能里没显式指定时生效）</span></h4>
            <div class="param-grid">
              <label class="fld">
                <span>temperature</span>
                <input v-model.number="draft.parameters.temperature" type="number" step="0.1" min="0" max="2" data-field="temperature" @blur="touchSave('params')" />
              </label>
              <label class="fld">
                <span>top_p</span>
                <input v-model.number="draft.parameters.top_p" type="number" step="0.05" min="0" max="1" data-field="top-p" @blur="touchSave('params')" />
              </label>
              <label class="fld">
                <span>max_tokens</span>
                <input v-model.number="draft.parameters.max_tokens" type="number" step="128" min="0" data-field="max-tokens" @blur="touchSave('params')" />
              </label>
              <label class="fld">
                <span>超时（秒）</span>
                <input v-model.number="draft.parameters.timeout" type="number" step="10" min="5" data-field="timeout" @blur="touchSave('params')" />
              </label>
            </div>
            <div class="amp-flags">
              <label class="chk">
                <input type="checkbox" v-model="draft.enabled" data-field="enabled" @change="touchSave()" />
                <span>启用这个模型</span>
              </label>
              <label class="fld tiny">
                <span>优先级（数字越小越优先）</span>
                <input v-model.number="draft.priority" type="number" min="1" max="99" data-field="priority" @blur="touchSave()" />
              </label>
            </div>
          </div>

          <!-- D14：生图参数并进模型编辑 —— 不再是设置页另一处"填了没人读"的开关 -->
          <div v-if="isImageModel" class="amp-params">
            <h4>生图参数 <span class="dim">（保存后真正下发给生图接口；留空用服务端默认）</span></h4>
            <div class="param-grid">
              <label class="fld">
                <span>尺寸 image_size</span>
                <input v-model="draft.parameters.image_size" data-field="image-size"
                       placeholder="1024x1024" @blur="touchSave('params')" />
              </label>
              <label class="fld">
                <span>步数 steps</span>
                <input v-model.number="draft.parameters.steps" type="number" min="1" max="80"
                       data-field="steps" @blur="touchSave('params')" />
              </label>
              <label class="fld">
                <span>CFG</span>
                <input v-model.number="draft.parameters.cfg" type="number" step="0.5" min="0"
                       data-field="cfg" @blur="touchSave('params')" />
              </label>
            </div>
            <label class="fld" style="margin-top: 8px;">
              <span>负面提示词 negative_prompt</span>
              <input v-model="draft.parameters.negative_prompt" data-field="negative"
                     placeholder="如：低清, 模糊, 变形" @blur="touchSave('params')" />
            </label>
          </div>

          <div class="amp-save">
            <button class="btn" @click="save" :disabled="saving || !draft.name || !draft.model_name">
              {{ saving ? '保存中…' : '保存' }}
            </button>
            <button class="btn ghost" @click="probeDraft" :disabled="probingDraft">
              {{ probingDraft ? '验证中…' : '验证连接' }}
            </button>
            <span v-if="savedFlash" class="res ok">{{ savedFlash }}</span>
            <span v-else-if="draft.id" class="dim">改了不用点保存，点到别处就自动存</span>
            <span v-if="draftResult" class="res" :class="draftResult.ok ? 'ok' : 'bad'">
              {{ draftResult.ok
                  ? `连通 ${draftResult.ms}ms${draftResult.sample ? ' · ' + draftResult.sample : ''}`
                  : draftResult.message }}
            </span>
          </div>
        </div>
      </section>
    </div>

    <!-- ============ 功能绑定 ============ -->
    <section class="amp-card amp-bind">
      <div class="amp-card-head">
        <h3>功能绑定</h3>
        <span class="dim">点一行展开「可回落候选」；没有默认值时按优先级取候选里第一个启用的</span>
      </div>
      <table class="amp-table">
        <thead>
          <tr><th>功能</th><th>默认模型</th><th>可回落</th><th>当前生效</th></tr>
        </thead>
        <tbody>
          <template v-for="f in functions" :key="f.function_name">
            <tr class="amp-bind-row" @click="toggleBind(f.function_name)">
              <td class="fn">
                <span class="caret">{{ openBind === f.function_name ? '▾' : '▸' }}</span>
                {{ f.display_name }}
              </td>
              <td @click.stop>
                <select :value="f.default_model" @change="bind(f, $event.target.value)">
                  <option value="">（自动）</option>
                  <option v-for="m in enabledModels" :key="m.id" :value="m.id">
                    {{ m.name }} · {{ m.model_name }}
                  </option>
                </select>
              </td>
              <td class="dim small">{{ (f.available_models || []).length || '未设' }} 个</td>
              <td class="dim small">{{ effectiveOf(f) }}</td>
            </tr>
            <tr v-if="openBind === f.function_name" class="amp-bind-expand">
              <td colspan="4">
                <div class="amp-cands">
                  <p class="dim small">勾选这个功能允许使用的模型（可多个，作为回落候选）：</p>
                  <label v-for="m in enabledModels" :key="m.id" class="amp-cand">
                    <input type="checkbox" :checked="(f.available_models || []).includes(m.id)"
                           @change="toggleCandidate(f, m.id)" />
                    <span>{{ m.name }} <code>{{ m.model_name }}</code></span>
                  </label>
                  <p v-if="!enabledModels.length" class="dim small">还没有启用的模型。</p>
                </div>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </section>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import ModelPathsPanel from './ModelPathsPanel.vue'

const providers = ref([])
const models = ref([])
const functions = ref([])
const defaults = ref({})
const activeProvider = ref('deepseek')
const draft = ref(null)
const probeIds = ref([])
const test = reactive({})
const busy = ref(false)
const saving = ref(false)
const verifying = ref('')
const testingAll = ref(false)
const probing = ref(false)
const probeMsg = ref('')
const probeOk = ref(false)
const probingDraft = ref(false)
const draftResult = ref(null)
const showKey = ref(false)
const keyword = ref('')
const openBind = ref('')
const usage = ref({ total: 0, today: { calls: 0, fails: 0, tokens: 0 }, by_model: {}, last_error: null })
const savedFlash = ref('')
let savedTimer = null

const preset = computed(() =>
  providers.value.find(p => p.id === (draft.value ? draft.value.provider : activeProvider.value)) || {})

/** 生图模型：供应商带 image 能力（硅基流动同时有文本/生图，就要看模型标识） */
const isImageModel = computed(() => {
  const d = draft.value
  if (!d) return false
  if (d.provider === 'comfyui') return true
  const p = providers.value.find(x => x.id === d.provider) || {}
  if (p.image && !p.chat) return true
  const n = String(d.model_name || '').toLowerCase()
  return p.image === true && /flux|image|qwen-image|z-image|sd|kolors|wan2|hunyuan/.test(n)
})

const providerGroups = computed(() => {
  const g = [
    { key: 'cloud', label: '云端对话模型', hint: '需要 API Key', items: [] },
    { key: 'local', label: '本地对话模型', hint: '跑在本机，Key 可留空', items: [] },
    // ⚠️ 生图引擎必须跟"对话模型"分开列（用户 2026-11-03 报的"踢皮球"）：
    //    ComfyUI 只有生图、没有 /v1/chat/completions，混在"本地"里会让人点进去看见一张
    //    聊天模型表单，填不出来只能再去「生图后端」——来回踢。
    { key: 'image', label: '本地生图引擎', hint: 'ComfyUI · 只生图，不走对话接口', items: [] },
    { key: 'other', label: '其它', hint: '自建 / 兼容服务', items: [] },
  ]
  providers.value.forEach(p => {
    const k = p.kind === 'image' ? 'image' : (p.local ? 'local' : (p.id === 'custom' ? 'other' : 'cloud'))
    const t = g.find(x => x.key === k)
    if (t) t.items.push(p)
  })
  return g.filter(x => x.items.length)
})

/** 当前选中的是不是"生图引擎"（ComfyUI）——它走另一套卡片，不给聊天表单 */
const isComfyProvider = computed(() => {
  const p = providers.value.find(x => x.id === activeProvider.value) || {}
  return p.kind === 'image'
})

// ComfyUI 实时状态（供应商芯片和卡片都用它，避免"未配置"这种错话）
const comfyAvailable = ref(false)
const comfyDesc = ref('还没检查')
const comfyLoading = ref(false)
async function loadComfyStatus () {
  comfyLoading.value = true
  try {
    const r = await fetch('/api/ai/status')
    const d = await r.json()
    const m = (d.methods || []).find(x => x.id === 'comfyui') || {}
    comfyAvailable.value = !!m.available
    comfyDesc.value = m.description || ''
  } catch {
    comfyAvailable.value = false
    comfyDesc.value = '状态未知（后端没响应）'
  } finally {
    comfyLoading.value = false
  }
}
function openComfy () {
  window.open('http://127.0.0.1:8188', '_blank')
}

const listForProvider = computed(() =>
  models.value.filter(m => m.provider === activeProvider.value)
    .sort((a, b) => (a.priority || 1) - (b.priority || 1) || String(a.name).localeCompare(String(b.name))))

const filteredList = computed(() => {
  const k = keyword.value.trim().toLowerCase()
  if (!k) return listForProvider.value
  return listForProvider.value.filter(m =>
    String(m.name || '').toLowerCase().includes(k) ||
    String(m.model_name || '').toLowerCase().includes(k))
})

const enabledModels = computed(() => models.value.filter(m => m.enabled))

function needKey (provider) {
  const p = providers.value.find(x => x.id === provider)
  return p ? !p.key_optional : true
}

function countByProvider (id) {
  return models.value.filter(m => m.provider === id).length
}

function statusOf (m) {
  const t = test[m.id]
  if (t) return t.ok ? 'ok' : 'bad'
  if (needKey(m.provider) && !m.has_key) return 'warn'
  return 'idle'
}

/** D7：当前这个模型被哪些功能真正用到（由后端 resolve 结果算，不在前端自己推） */
function effectiveFns (id) {
  return (functions.value || [])
    .filter(f => f.resolved && f.resolved.id === id)
    .map(f => f.display_name)
}

function usesToday (id) {
  const u = usage.value.by_model || {}
  const b = u[id]
  return b ? (b.today_calls || 0) : 0
}

function lastErrOf (id) {
  const u = usage.value.by_model || {}
  const b = u[id]
  return b ? (b.last_error || '') : ''
}

function effectiveOf (f) {
  if (f.resolved) return `${f.resolved.name} · ${f.source_text}`
  if (f.default_model) return '绑定的模型已删除/停用 —— 未生效'
  return '未绑定（用旧默认配置）'
}

async function load () {
  busy.value = true
  try {
    const r = await fetch('/api/ai-config/state')
    const d = await r.json()
    providers.value = d.providers || []
    models.value = d.models || []
    functions.value = d.functions || []
    defaults.value = d.defaults || {}
    usage.value = d.usage || usage.value
    if (!providers.value.find(p => p.id === activeProvider.value)) {
      activeProvider.value = providers.value[0]?.id || 'deepseek'
    }
    if (!draft.value) autoPick()
  } finally {
    busy.value = false
  }
}

function pickProvider (id) {
  activeProvider.value = id
  keyword.value = ''
  draft.value = null
  probeIds.value = []
  probeMsg.value = ''
  draftResult.value = null
  autoPick()
}

/** 选中供应商后：有模型就打开第一个，没有就直接给一张空白草稿（少点一次「新建」） */
function autoPick () {
  const list = listForProvider.value
  if (list.length) edit(list[0])
  else newModel()
}

function newModel () {
  const p = preset.value
  draft.value = {
    provider: activeProvider.value,
    name: '',
    model_name: '',
    api_key: '',
    base_url: p.base_url || '',
    enabled: true,
    priority: 1,
    has_key: false,
    parameters: { temperature: 0.7, top_p: 1, max_tokens: 4096, timeout: 120, stream: false },
  }
  draftResult.value = null
  probeMsg.value = ''
  probeIds.value = []
}

function edit (m) {
  draft.value = {
    ...m,
    api_key: '',
    parameters: {
      temperature: 0.7, top_p: 1, max_tokens: 4096, timeout: 120, stream: false,
      ...(m.parameters || {}),
    },
  }
  draftResult.value = null
  probeMsg.value = ''
  probeIds.value = []
}

function onProviderChange () {
  const p = preset.value
  draft.value.base_url = p.base_url || ''
  probeIds.value = []
  probeMsg.value = ''
  draftResult.value = null
}

function resetBase () {
  draft.value.base_url = preset.value.base_url || ''
}

function toggleKey () { showKey.value = !showKey.value }

function toggleBind (name) {
  openBind.value = openBind.value === name ? '' : name
}

async function save () {
  saving.value = true
  draftResult.value = null
  try {
    const body = {
      name: draft.value.name,
      provider: draft.value.provider,
      model_name: draft.value.model_name,
      api_key: draft.value.api_key || undefined,
      base_url: draft.value.base_url || undefined,
      enabled: draft.value.enabled,
      priority: draft.value.priority,
      parameters: draft.value.parameters,
    }
    let r
    if (draft.value.id) {
      Object.keys(body).forEach(k => body[k] === undefined && delete body[k])
      r = await fetch(`/api/ai-config/models/${draft.value.id}`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
    } else {
      r = await fetch('/api/ai-config/models', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
    }
    const d = await r.json()
    if (!r.ok) throw new Error(d.detail || '保存失败')
    await load()
    const id = d.id || draft.value.id
    const saved = models.value.find(m => m.id === id)
    if (saved) {
      // ⚠️ 必须把左侧分组切到"它所在的供应商"（用户 2026-11-03：
      //    "添加了一个新模型之后，它的模型显示还是 0"——模型存进去了，
      //    但左栏还在原来那个供应商分组里过滤，看起来像没加上、像页面被刷新了）
      activeProvider.value = saved.provider
      edit(saved)
    }
    draftResult.value = { ok: true, ms: 0, sample: '已保存' }
  } catch (e) {
    draftResult.value = { ok: false, message: e.message }
  } finally {
    saving.value = false
  }
}

function flashSaved (text = '已存') {
  savedFlash.value = text
  clearTimeout(savedTimer)
  savedTimer = setTimeout(() => { savedFlash.value = '' }, 1600)
}

/**
 * D11：失焦即存（DeepSeek Harness 式）。
 *
 * 两条硬约束：
 * 1. **新建时不能自动存** —— 后端要靠 POST 生成 id，半成品（没名字/没模型标识）
 *    存进去会在列表里留一堆垃圾。
 * 2. **只提交真正变了的字段** —— 这里不是省流量，而是避免每次失焦都整体重写
 *    settings.json（里面有加密后的 Key，写太频繁容易和别的保存撞车）。
 */
async function touchSave (kind) {
  const d = draft.value
  if (!d || !d.id) return
  if (!d.name || !d.model_name) return
  const cur = models.value.find(m => m.id === d.id)
  if (!cur) return

  const patch = {}
  if (d.name !== cur.name) patch.name = d.name
  if (d.model_name !== cur.model_name) patch.model_name = d.model_name
  if ((d.base_url || '') !== (cur.base_url || '')) patch.base_url = d.base_url || ''
  if (!!d.enabled !== !!cur.enabled) patch.enabled = !!d.enabled
  if (Number(d.priority || 1) !== Number(cur.priority || 1)) patch.priority = Number(d.priority) || 1
  if (d.api_key) patch.api_key = d.api_key           // 只有用户真的填了新 Key 才提交
  // ⚠️ 第 46 批：原来这里无条件塞 parameters，导致 8 个参数输入框**只要失焦就 PATCH 一次**，
  // 用户看到的访问日志里那几行重复 `PATCH /api/ai-config/models/...` 就是它。
  // 后端每次 PATCH 都会重写整个 settings.json（含加密 Key），也容易和别的保存撞车。
  // 改成深比较，只有真改了才提交。
  if (kind === 'params') {
    const a = JSON.stringify(d.parameters || {})
    const b = JSON.stringify(cur.parameters || {})
    if (a !== b) patch.parameters = d.parameters
  }

  if (!Object.keys(patch).length) return
  try {
    const r = await fetch(`/api/ai-config/models/${d.id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    })
    const res = await r.json().catch(() => ({}))
    if (!r.ok) throw new Error(res.detail || `HTTP ${r.status}`)
    Object.assign(cur, patch)
    if (patch.api_key) { cur.has_key = true; d.api_key = ''; d.has_key = true }
    // 启停会改变"哪个模型在生效"，必须让后端重算一遍（其它字段不用）
    if (patch.enabled !== undefined) await load()
    flashSaved()
  } catch (e) {
    draftResult.value = { ok: false, message: '自动保存失败：' + e.message }
  }
}

async function remove (m) {
  if (!window.confirm(`删除模型「${m.name}」？绑定它的功能会自动解绑。`)) return
  const r = await fetch(`/api/ai-config/models/${m.id}`, { method: 'DELETE' })
  if (r.ok) {
    delete test[m.id]
    if (draft.value && draft.value.id === m.id) draft.value = null
    await load()
    if (!draft.value) autoPick()
  }
}

async function toggle (m) {
  await fetch(`/api/ai-config/models/${m.id}`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled: !m.enabled }),
  })
  await load()
}

async function verify (m) {
  verifying.value = m.id
  try {
    const r = await fetch(`/api/ai-config/models/${m.id}/verify`, { method: 'POST' })
    test[m.id] = await r.json()
  } catch (e) {
    test[m.id] = { ok: false, message: e.message, ms: 0 }
  } finally {
    verifying.value = ''
  }
}

async function testAll () {
  testingAll.value = true
  try {
    for (const m of models.value) {
      if (!m.enabled) continue
      // 串行：避免把用户额度一次打光，也让结果按顺序出现
      await verify(m)
    }
  } finally {
    testingAll.value = false
  }
}

async function probeDraft () {
  probingDraft.value = true
  draftResult.value = null
  try {
    // 编辑已有模型时 Key 输入框是空的（后端只回掩码）→ 必须用已保存的配置测，
    // 否则会拿空 Key 去请求，永远 401，看起来像"面板坏了"
    if (draft.value.id && !draft.value.api_key) {
      const rr = await fetch(`/api/ai-config/models/${draft.value.id}/verify`, { method: 'POST' })
      draftResult.value = await rr.json()
      return
    }
    const r = await fetch('/api/ai-config/probe', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        provider: draft.value.provider,
        base_url: draft.value.base_url || null,
        api_key: draft.value.api_key || '',
        model_name: draft.value.model_name || '',
      }),
    })
    draftResult.value = await r.json()
  } catch (e) {
    draftResult.value = { ok: false, message: e.message }
  } finally {
    probingDraft.value = false
  }
}

async function fetchRemote () {
  probing.value = true
  probeMsg.value = ''
  try {
    const r = await fetch('/api/ai-config/probe', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        provider: draft.value.provider,
        base_url: draft.value.base_url || null,
        api_key: draft.value.api_key || '',
        model_name: '',
      }),
    })
    const d = await r.json()
    probeOk.value = !!d.ok
    if (d.ok) {
      probeIds.value = d.models || []
      probeMsg.value = `拉到 ${probeIds.value.length} 个模型，模型标识输入框可下拉选择`
    } else {
      probeMsg.value = d.message || '拉取失败'
    }
  } catch (e) {
    probeOk.value = false
    probeMsg.value = e.message
  } finally {
    probing.value = false
  }
}

async function bind (f, modelId) {
  await fetch(`/api/ai-config/functions/${f.function_name}`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ default_model: modelId || '' }),
  })
  await load()
}

async function toggleCandidate (f, modelId) {
  const cur = new Set(f.available_models || [])
  if (cur.has(modelId)) cur.delete(modelId)
  else cur.add(modelId)
  await fetch(`/api/ai-config/functions/${f.function_name}`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ available_models: [...cur] }),
  })
  await load()
}

onMounted(() => {
  load()
  loadComfyStatus()
})
</script>

<style scoped>
.amp { padding: 2px 2px 32px; color: #1f2023; }

/* ── 顶栏 ── */
.amp-head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; margin-bottom: 12px; }
.amp-head h2 { margin: 0 0 5px; font-size: 16px; }
.amp-sub { margin: 0; font-size: 12.5px; color: #6b7280; line-height: 1.7; max-width: 780px; }
.amp-usage { margin: 6px 0 0; font-size: 11.5px; color: #5f6368; display: flex; gap: 4px; flex-wrap: wrap;
  align-items: baseline; }
.amp-usage b { color: #1f2023; }
.amp-live-line { display: flex; gap: 6px; align-items: baseline; flex-wrap: wrap;
  font-size: 11.5px; margin: -4px 0 8px; padding: 5px 9px; background: #f7f9fc;
  border: 1px solid #eaf0f8; border-radius: 8px; }
/* 「生效 · AI写作」这类标签：绿底，一眼看出这行真的在干活 */
.live { background: #e8f5ec; color: #1e6b36; border-radius: 4px; padding: 0 5px;
  font-size: 10.5px; font-weight: 600; }
.amp-acts { display: flex; gap: 8px; flex: none; }

.btn { white-space: nowrap; background: #1a73e8; color: #fff; border: 0; border-radius: 8px;
  padding: 7px 16px; font-size: 13px; cursor: pointer; }
.btn:disabled { opacity: .5; cursor: not-allowed; }
.btn.ghost { background: #f1f3f4; color: #3c4043; }
.btn.small { padding: 4px 10px; font-size: 12px; }

/* ── 供应商分组 ── */
/* 分组自适应列数（原来写死 1fr 1.35fr 0.8fr = 三列，第 39 批把"本地生图"单列出来后
   变成四组 → 第四组被挤到下一行只占 0.8fr，于是 Anthropic / CowAgent 各自掉到第二行孤零零一个）。
   改成 auto-fit：四组在宽屏一行排开，窄屏自动变两行，都不会出现"一行只有一个按钮"。 */
.amp-prov-groups { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 10px 14px; margin-bottom: 12px; align-items: start; }
@media (max-width: 1080px) { .amp-prov-groups { grid-template-columns: 1fr; } }
.amp-prov-label { display: flex; align-items: center; gap: 6px; font-size: 11.5px; font-weight: 600;
  color: #3c4043; margin-bottom: 5px; }
.amp-prov-label em { font-style: normal; font-weight: 400; color: #9aa0a6; }
.amp-prov-dot { width: 6px; height: 6px; border-radius: 50%; }
.amp-prov-dot.cloud { background: #1a73e8; }
.amp-prov-dot.local { background: #1e8e3e; }
.amp-prov-dot.other { background: #9aa0a6; }
.amp-prov-dot.image { background: #d97706; }
.amp-providers { display: flex; flex-wrap: wrap; gap: 6px; }
.amp-prov { flex: 1 1 96px; max-width: 100%; text-align: left; border: 1px solid #e6e7eb;
  background: #fff; border-radius: 8px; padding: 6px 9px; cursor: pointer;
  display: flex; align-items: baseline; justify-content: space-between; gap: 6px; min-height: 32px;
  box-sizing: border-box; }
.amp-prov:hover { border-color: #cfe0fb; }
.amp-prov.on { border-color: #1a73e8; background: #f5f9ff; box-shadow: 0 0 0 1px #1a73e8 inset; }
.amp-prov-name { font-size: 12.5px; font-weight: 600; }
.amp-prov-n { font-size: 10.5px; color: #9aa0a6; white-space: nowrap; }

/* ── 两栏主体 ── */
/* 左栏随宽度增长（原来死钉 268px，宽屏下右栏 850+，左右严重失衡） */
.amp-body { display: grid; grid-template-columns: minmax(280px, 0.34fr) minmax(0, 1fr); gap: 12px; align-items: start; }
/* 右侧表单别铺满整块（输入框拉到 800px 宽既难看也难读） */
.amp-editor { max-width: 760px; }
/* 宽屏下把 760 让给左栏一点，别让右侧空出一大条 */
@media (min-width: 1400px) {
  .amp-body { grid-template-columns: minmax(320px, 0.3fr) minmax(0, 1fr); }
  .amp-editor { max-width: 820px; }
}
/* ── 本地 ComfyUI 卡片（就地配置，不踢页签）── */
.amp-comfy { max-width: 980px; }
.amp-comfy-status { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin: 6px 0 10px; font-size: 13px; }
.amp-comfy-note { margin: 0 0 12px; font-size: 12px; line-height: 1.8; color: #5f6368;
  background: #f8f9fb; border: 1px solid #ecedf1; border-radius: 8px; padding: 8px 10px; }
.amp-mini-dot { width: 7px; height: 7px; border-radius: 50%; display: inline-block; margin-right: 4px;
  background: #c4c7cc; vertical-align: 1px; }
.amp-mini-dot.on { background: #1e8e3e; }
.amp-mini-dot.off { background: #d93025; }
@media (max-width: 1000px) { .amp-body { grid-template-columns: 1fr; } }

.amp-side { background: #fff; border: 1px solid #e6e7eb; border-radius: 12px; padding: 12px;
  position: sticky; top: 8px; display: flex; flex-direction: column;
  max-height: calc(100vh - 190px); }
.amp-side-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.amp-side-head h3 { margin: 0; font-size: 13.5px; }
.amp-search { border: 1px solid #dcdfe4; border-radius: 7px; padding: 5px 9px; font-size: 12px;
  font-family: inherit; margin-bottom: 8px; width: 100%; box-sizing: border-box; background: #fff; color: #1f2023; }
.amp-search:focus { outline: 0; border-color: #1a73e8; box-shadow: 0 0 0 3px #e8f0fe; }

/* 侧栏列表：独立滚动条。Windows 上 overlay 滚动条会自己隐藏，
   这里显式样式化，保证「看得见、能拖」——用户反馈过"只有滚轮、没有下拉条"。 */
.amp-side-list { overflow-y: auto; overflow-x: hidden; flex: 1; min-height: 0; padding-right: 4px;
  scrollbar-gutter: stable; }
.amp-side-list::-webkit-scrollbar, .amp-editor::-webkit-scrollbar { width: 9px; }
.amp-side-list::-webkit-scrollbar-track, .amp-editor::-webkit-scrollbar-track {
  background: #f4f5f7; border-radius: 99px; }
.amp-side-list::-webkit-scrollbar-thumb, .amp-editor::-webkit-scrollbar-thumb {
  background: #c8ccd4; border-radius: 99px; border: 2px solid #f4f5f7; }
.amp-side-list::-webkit-scrollbar-thumb:hover, .amp-editor::-webkit-scrollbar-thumb:hover {
  background: #a8adb8; }

.amp-card { background: #fff; border: 1px solid #e6e7eb; border-radius: 12px; padding: 13px 15px; }
.amp-card-head { display: flex; align-items: center; justify-content: space-between; gap: 10px;
  margin-bottom: 10px; }
.amp-card-head h3 { margin: 0; font-size: 13.5px; }
.dim { color: #9aa0a6; font-size: 11.5px; font-weight: 400; }
.small { font-size: 11.5px; }

/* 右侧编辑器：内容超出视口时自己出滚动条，不再出现"保存按钮在屏幕外" */
.amp-editor { max-height: calc(100vh - 190px); overflow-y: auto; scrollbar-gutter: stable; }

.amp-empty { color: #9aa0a6; font-size: 12.5px; line-height: 1.85; margin: 4px 0; }

.amp-list { list-style: none; margin: 0; padding: 0; }
.amp-list li { border: 1px solid #eef0f3; border-radius: 9px; margin-bottom: 7px; overflow: hidden; }
.amp-list li.on { border-color: #1a73e8; }
.amp-list li.off { opacity: .62; }
.amp-row { display: flex; align-items: center; gap: 8px; padding: 7px 9px; cursor: pointer; }
.amp-row:hover { background: #fafbfc; }
.amp-row-main { flex: 1; min-width: 0; }
.amp-row-name { font-size: 12.5px; font-weight: 600; display: flex; align-items: center; gap: 5px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.amp-row-name em { font-style: normal; font-size: 9.5px; background: #f1f3f4; color: #5f6368;
  border-radius: 4px; padding: 0 4px; }
.amp-row-meta { font-size: 11px; color: #80868b; display: flex; gap: 6px; align-items: center;
  margin-top: 1px; flex-wrap: wrap; }
.amp-row-meta code { background: #f6f7f9; border-radius: 4px; padding: 0 4px; font-size: 10.5px;
  max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.amp-row-acts { display: flex; align-items: center; gap: 4px; flex: none; }
.mini { border: 1px solid #e6e7eb; background: #fff; border-radius: 6px; font-size: 11px;
  padding: 2px 7px; cursor: pointer; color: #3c4043; }
.mini:hover { border-color: #cfe0fb; }
.mini.danger:hover { border-color: #f3c2bd; color: #b42318; }
.mini:disabled { opacity: .5; }

.sw { position: relative; display: inline-block; width: 28px; height: 16px; flex: none; }
.sw input { opacity: 0; width: 0; height: 0; }
.sw span { position: absolute; inset: 0; background: #dcdfe4; border-radius: 99px; transition: .15s; }
.sw span::after { content: ''; position: absolute; width: 12px; height: 12px; left: 2px; top: 2px;
  background: #fff; border-radius: 50%; transition: .15s; }
.sw input:checked + span { background: #1a73e8; }
.sw input:checked + span::after { transform: translateX(12px); }

.dot { width: 7px; height: 7px; border-radius: 50%; flex: none; }
.dot.ok { background: #1e8e3e; }
.dot.bad { background: #d93025; }
.dot.warn { background: #f9ab00; }
.dot.idle { background: #dadce0; }

.res { font-size: 11.5px; }
.res.ok, .ok { color: #1e8e3e; }
.res.bad, .bad { color: #d93025; }
.warn { color: #b06000; background: #fef7e0; border-radius: 4px; padding: 0 4px; font-size: 10.5px; }
.amp-fail { margin: 0; padding: 0 9px 7px 24px; font-size: 11px; color: #d93025; line-height: 1.55; }
.amp-ok { margin: 0; padding: 0 9px 7px 24px; font-size: 11px; color: #1e8e3e; line-height: 1.55; }

/* ── 表单 ── */
.amp-form { display: flex; flex-direction: column; gap: 11px; }

/* 兼容性说明：最容易踩坑的地方，做成显眼块而不是一行灰字 */
.amp-compat { border: 1px solid #fde293; background: #fefdf6; border-radius: 10px; padding: 9px 12px; }
.amp-compat.local { border-color: #b7dfc3; background: #f6fbf7; }
.amp-compat-title { font-size: 12px; font-weight: 700; color: #8a6d00; margin-bottom: 4px; }
.amp-compat.local .amp-compat-title { color: #1e6b36; }
.amp-compat ul { margin: 0; padding-left: 16px; }
.amp-compat li { font-size: 11.5px; color: #5f6368; line-height: 1.75; }
.amp-compat code { background: #fff; border: 1px solid #eceef1; border-radius: 4px;
  padding: 0 4px; font-size: 11px; }

.amp-fields { display: grid; grid-template-columns: 1fr 1fr; gap: 9px; }
.amp-fields > .fld:nth-child(1),
.amp-fields > .fld:nth-child(3),
.amp-fields > .fld:nth-child(4),
.amp-fields > .fld:nth-child(5) { grid-column: 1 / -1; }
@media (max-width: 760px) { .amp-fields { grid-template-columns: 1fr; } }

.fld { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.fld > span { font-size: 11.5px; color: #5f6368; display: flex; align-items: center; gap: 8px; }
.fld input, .fld select, .amp-table select {
  border: 1px solid #dcdfe4; border-radius: 7px; padding: 6px 9px; font-size: 12.5px;
  font-family: inherit; background: #fff; color: #1f2023; min-width: 0; }
.fld input:focus, .fld select:focus { outline: 0; border-color: #1a73e8; box-shadow: 0 0 0 3px #e8f0fe; }
.fld-row { display: flex; gap: 6px; }
.fld-row input { flex: 1; min-width: 0; }
.saved { font-style: normal; font-size: 10.5px; color: #1a73e8; cursor: default; }
.link { font-size: 10.5px; color: #1a73e8; text-decoration: none; }
.amp-params { border-top: 1px dashed #eceef1; padding-top: 10px; }
.amp-params h4 { margin: 0 0 7px; font-size: 12px; color: #3c4043; display: flex; gap: 6px;
  align-items: baseline; flex-wrap: wrap; }
.param-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.amp-flags { display: flex; align-items: flex-end; gap: 18px; margin-top: 9px; flex-wrap: wrap; }
.chk { display: flex; align-items: center; gap: 6px; font-size: 12px; color: #3c4043; }
.fld.tiny { max-width: 200px; }
.amp-save { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 2px;
  position: sticky; bottom: 0; background: #fff; padding: 8px 0 2px; }

/* ── 功能绑定 ── */
.amp-bind { margin-top: 12px; }
.amp-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.amp-table th { text-align: left; font-weight: 600; color: #5f6368; font-size: 11.5px;
  padding: 6px 8px; border-bottom: 1px solid #eef0f3; }
.amp-table td { padding: 6px 8px; border-bottom: 1px solid #f4f5f7; vertical-align: middle; }
.amp-bind-row { cursor: pointer; }
.amp-bind-row:hover { background: #fafbfc; }
.amp-table .fn { font-weight: 600; width: 152px; }
.caret { color: #9aa0a6; font-size: 10px; margin-right: 3px; }
.amp-table select { min-width: 220px; max-width: 100%; }
.amp-bind-expand td { background: #fafbfc; padding: 8px 10px 10px 26px; }
.amp-cands { display: flex; flex-wrap: wrap; gap: 6px 16px; align-items: center; }
.amp-cands > p { flex: 1 0 100%; margin: 0 0 2px; }
.amp-cand { display: flex; align-items: center; gap: 5px; font-size: 12px; color: #3c4043; }
.amp-cand code { background: #f1f3f4; border-radius: 4px; padding: 0 4px; font-size: 10.5px; color: #5f6368; }
</style>
