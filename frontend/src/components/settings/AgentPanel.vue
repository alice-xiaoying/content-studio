<template>
  <div class="ap">
    <!-- ① 用量统计：计费只在后台看，不显示在对话里 -->
    <n-card title="用量统计" size="small" class="ap-card">
      <template #header-extra>
        <n-space align="center" :size="8">
          <n-select v-model:value="days" :options="dayOptions" size="small" style="width:96px"
                    @update:value="loadUsage" />
          <n-button size="small" @click="loadUsage" :loading="loading">刷新</n-button>
        </n-space>
      </template>

      <n-alert type="default" :show-icon="false" class="ap-hint">
        计费只在这里看 —— 对话面板不再显示每轮的金额。花费 = 模型调用按 token 估 + 花钱工具标价。
      </n-alert>

      <div class="ap-stats">
        <div class="ap-stat">
          <div class="ap-stat-num">¥{{ total.cost }}</div>
          <div class="ap-stat-lbl">累计花费</div>
        </div>
        <div class="ap-stat">
          <div class="ap-stat-num">{{ total.turns }}</div>
          <div class="ap-stat-lbl">轮次</div>
        </div>
        <div class="ap-stat">
          <div class="ap-stat-num">{{ total.threads }}</div>
          <div class="ap-stat-lbl">会话</div>
        </div>
        <div class="ap-stat">
          <div class="ap-stat-num">¥{{ total.avg_cost }}</div>
          <div class="ap-stat-lbl">每轮均价</div>
        </div>
        <div class="ap-stat">
          <div class="ap-stat-num">{{ total.avg_steps }}</div>
          <div class="ap-stat-lbl">每轮步数</div>
        </div>
        <div class="ap-stat">
          <div class="ap-stat-num">{{ total.steps }}</div>
          <div class="ap-stat-lbl">总步数</div>
        </div>
      </div>

      <!-- 近 N 天柱状图：纯 div，不引图表库（面板要能在离线包里跑） -->
      <div class="ap-chart">
        <div v-for="(d, i) in byDay" :key="d.date" class="ap-bar-wrap" :title="d.date + ' · ¥' + d.cost + ' · ' + d.turns + ' 轮'">
          <div class="ap-bar" :style="{ height: barH(d.cost) }" :class="{ zero: !d.cost }"></div>
          <div class="ap-bar-x">{{ barLabel(i) }}</div>
        </div>
      </div>
      <div class="ap-legend">
        近 {{ days }} 天花费 ¥{{ total.window_cost }} · 按天看峰值在哪
      </div>

      <div class="ap-two">
        <div>
          <div class="ap-sec">按模式</div>
          <div v-if="!byMode.length" class="ap-empty">还没有记录</div>
          <div v-for="m in byMode" :key="m.mode" class="ap-row">
            <span class="ap-tag">{{ m.mode === 'article' ? '做推文' : '问答/巡检' }}</span>
            <span class="ap-row-txt">{{ m.turns }} 轮</span>
          </div>
        </div>
        <div>
          <div class="ap-sec">工具用得最多</div>
          <div v-if="!tools.length" class="ap-empty">还没有记录</div>
          <div v-for="t in tools" :key="t.name" class="ap-row">
            <span class="ap-tag gray">{{ toolName(t.name) }}</span>
            <span class="ap-row-txt">{{ t.n }} 次</span>
          </div>
        </div>
      </div>

      <div class="ap-sec">最近几轮</div>
      <div v-if="!recent.length" class="ap-empty">还没有跑过</div>
      <div v-for="(r, i) in recent" :key="i" class="ap-run">
        <span class="ap-dot" :class="r.ok ? 'ok' : 'bad'"></span>
        <span class="ap-run-goal">{{ r.goal }}</span>
        <span class="ap-run-meta">{{ r.steps }} 步 · ¥{{ r.cost }} · {{ fmtTime(r.t) }}</span>
      </div>
    </n-card>

    <!-- ② 文件权限 -->
    <n-card title="文件权限（三档：仅阅读 / 授权文件夹 / 完全权限）" size="small" class="ap-card">
      <div class="ap-levels">
        <button v-for="lv in levelList" :key="lv.id" class="ap-level"
                :class="{ on: level === lv.id, danger: lv.id === 'full' }"
                @click="pickLevel(lv.id)">
          <span class="ap-level-dot" />
          <span class="ap-level-t">{{ lv.name }}</span>
          <span class="ap-level-d">{{ lv.desc }}</span>
        </button>
      </div>
      <div v-if="level === 'full'" class="ap-warn">
        <b>完全权限已选：</b>助手可以读写整块硬盘上的文件（覆盖前仍会自动备份，
        系统目录与密钥文件仍然拒绝）。不确定时请用「授权文件夹」。
      </div>

      <n-alert type="default" :show-icon="false" class="ap-hint">
        默认只能写沙箱 <code>{{ sandbox }}</code>；其他文件夹要在这里显式加进「可写」。
        覆盖已有文件会先存一份 <code>.bak-时间戳</code>；<b>不提供删除</b>。
      </n-alert>

      <div class="ap-sec">可读目录</div>
      <div class="ap-chips">
        <span v-for="(p, i) in readDirs" :key="'r' + i" class="ap-chip">
          {{ p }}<button class="ap-chip-x" title="移除" @click="readDirs.splice(i, 1)">×</button>
        </span>
        <span v-if="!readDirs.length" class="ap-empty">（空）</span>
      </div>

      <div class="ap-sec">可写目录</div>
      <div class="ap-chips">
        <span v-for="(p, i) in writeDirs" :key="'w' + i" class="ap-chip write">
          {{ p }}<button v-if="p !== sandbox" class="ap-chip-x" title="移除"
                         @click="writeDirs.splice(i, 1)">×</button>
          <span v-else class="ap-chip-lock">固定</span>
        </span>
      </div>

      <div class="ap-add">
        <n-input v-model:value="newDir" size="small" placeholder="粘贴一个文件夹绝对路径，如 D:/我的文档/素材" />
        <n-select v-model:value="newMode" size="small" style="width:92px"
                  :options="[{ label: '可读', value: 'read' }, { label: '可写', value: 'write' }]" />
        <n-button size="small" type="primary" @click="addDir">添加</n-button>
        <n-button size="small" :loading="savingPerm" @click="savePerm">保存</n-button>
      </div>
      <div v-if="permMsg" class="ap-msg" :class="permErr ? 'bad' : 'ok'">{{ permMsg }}</div>
    </n-card>

    <!-- ③ 思考等级默认值 -->
    <n-card title="思考推理等级" size="small" class="ap-card">
      <n-alert type="default" :show-icon="false" class="ap-hint">
        这是默认档位；对话面板输入框右下角也能随时切。快/标准/深 改的是"想多久、给几轮、多少预算"，
        流程本身不变（做推文仍然是结构→渲染→闸门→看图四步）。
      </n-alert>
      <n-space>
        <n-button v-for="e in effortOptions" :key="e.value" size="small"
                  :type="effort === e.value ? 'primary' : 'default'"
                  @click="setEffort(e.value)">
          {{ e.label }}
        </n-button>
      </n-space>
      <div class="ap-effort-tip">{{ effortTip }}</div>
    </n-card>

    <!-- ④ 自升级：有快照、有哨兵，起不来会自动回滚 -->
    <n-card title="自升级（Agent 改自己，带刹车）" size="small" class="ap-card">
      <n-alert type="warning" :show-icon="false" class="ap-hint">
        让 Agent 直接改源码是"升级"也是"拆家"——写错一个缩进，下次启动整个工作室就没了。
        所以升级固定走四道闸：<b>暂存 → 编译/构建校验 → 快照后落盘 → 启动哨兵</b>。
        新代码起不来，下一次启动会自动还原上一版。
      </n-alert>
      <div class="ap-up">
        <div class="ap-up-row">
          <span class="ap-tag">当前版本</span>
          <span class="ap-up-ver">v{{ upgrade.version || '—' }}</span>
          <span class="ap-grow" />
          <n-button size="tiny" @click="loadUpgrade" :loading="upLoading">刷新</n-button>
        </div>
        <div v-if="upgrade.pending" class="ap-up-row">
          <span class="ap-tag gray">待确认</span>
          <span class="ap-row-txt">
            升级 {{ upgrade.pending.id }} 已落盘，重启后自动确认（起不来会回滚）
          </span>
        </div>
        <div v-if="upgrade.stage" class="ap-up-row">
          <span class="ap-tag gray">暂存中</span>
          <span class="ap-row-txt">
            {{ upgrade.stage.files.length }} 个文件 · {{ upgrade.stage.validated ? '已校验' : '未校验' }}
          </span>
        </div>
      </div>
      <div class="ap-sec">可回滚的快照</div>
      <div v-if="!upgrade.snapshots || !upgrade.snapshots.length" class="ap-empty">
        还没有升级过（第一次 apply 前会先存快照）
      </div>
      <div v-for="s in upgrade.snapshots" :key="s.id" class="ap-run">
        <span class="ap-dot ok"></span>
        <span class="ap-run-goal">{{ s.label || '未命名升级' }} · {{ s.files }} 个文件</span>
        <span class="ap-run-meta">{{ s.version }} · {{ fmtTime(s.ts) }}</span>
        <n-button size="tiny" :type="s.confirm ? 'error' : 'default'"
                  @click="doRollback(s)">{{ s.confirm ? '确认回滚?' : '回滚' }}</n-button>
      </div>
      <div v-if="upMsg" class="ap-msg" :class="upErr ? 'bad' : 'ok'">{{ upMsg }}</div>
    </n-card>

    <!-- ⑤ 能力边界：说清楚能做什么、什么做不到 -->
    <n-card title="能力边界（别指望它做不到的事）" size="small" class="ap-card">
      <div class="ap-cap"><b>发图片</b>：输入框「图片」按钮 / 直接粘贴截图 / 拖进面板。图片先落到
        <code>data/uploads/agent/</code>，助手用 <code>see_image</code> 真正看图（需要设置里有一个勾了
        「支持图片输入」的模型；没配时它会如实说看不见，不会瞎猜）。</div>
      <div class="ap-cap"><b>发文档</b>：输入框「文档」按钮 / 拖进面板，支持 Word(.doc/.docx)、PDF、
        Excel(.xls/.xlsx)、PPT(.ppt/.pptx)、图片与文本类。有文本层就直读；
        <b>扫描件 / 图片版 / 老格式会先转成 PDF、再逐页看图读</b>（Word/PPT/Excel 用本机 Office 转，
        最多先读 6 页）。</div>
      <div class="ap-cap"><b>读文件</b>：<code>read_file</code> / <code>list_dir</code> / <code>find_files</code>；
        要看版式、表格、图注用 <code>see_doc</code> 指定页码逐页看（默认 3 页）。
        写文件 <code>write_file</code> 只能写上面「可写目录」，覆盖前自动备份，<b>不支持删除</b>。
        <b>源码目录（backend/、frontend/src/）任何档位都不许直接写</b> —— 改代码只能走下面的升级链路。</div>
      <div class="ap-cap"><b>看页面</b>：<code>shot_page</code> 截真实编辑器/文章页，
        <code>wechat_inspect</code> 读公众号细节（作者/时间/字数/图数/字号颜色分布/小标题），
        模仿排版前先看这些，不靠猜。</div>
      <div class="ap-cap"><b>做不到</b>：装软件、改系统设置、动浏览器、执行任意命令 —— 这些需要专门的
        通道，当前有意不开。</div>
    </n-card>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'

const TOOL_CN = {
  build_plan: '出结构', render_article: '渲染', quality_gate: '闸门',
  audit_layout: '查一致性', screenshot: '截图', vision_review: '看版面',
  web_search: '搜资料', fetch_article: '抓正文', list_articles: '列文章',
  get_article: '读文章', deco_pick: '挑花纹', list_images: '找配图',
  save_article: '存草稿', wechat_check: '微信体检', answer: '写结论',
  see_image: '看图', see_doc: '看页图', list_dir: '列文件夹', read_file: '读文件',
  find_files: '找文件', write_file: '写文件',
  shot_page: '截页面', wechat_inspect: '读公众号', upgrade_status: '升级状态',
  upgrade_begin: '升级开始', upgrade_write: '写暂存', upgrade_validate: '升级校验',
  upgrade_apply: '升级落盘', upgrade_rollback: '回滚',
}
function toolName(n) { return TOOL_CN[n] || n }

const days = ref(30)
const dayOptions = [
  { label: '近 7 天', value: 7 }, { label: '近 30 天', value: 30 },
  { label: '近 90 天', value: 90 },
]
const loading = ref(false)
const total = ref({ cost: 0, turns: 0, threads: 0, steps: 0, avg_cost: 0, avg_steps: 0, window_cost: 0 })
const byDay = ref([])
const byMode = ref([])
const tools = ref([])
const recent = ref([])

async function loadUsage() {
  loading.value = true
  try {
    const r = await fetch('/api/ai/agent-usage?days=' + days.value)
    if (!r.ok) throw new Error('HTTP ' + r.status)
    const d = await r.json()
    total.value = d.total || total.value
    byDay.value = d.by_day || []
    byMode.value = d.by_mode || []
    tools.value = d.tools || []
    recent.value = d.recent || []
  } catch (_) {
    /* 后端没起时保持上次的数据，不弹错 */
  } finally {
    loading.value = false
  }
}

function barH(cost) {
  const max = Math.max(0.0001, ...byDay.value.map((d) => Number(d.cost) || 0))
  const h = Math.round((Number(cost) || 0) / max * 58)
  return (Number(cost) ? Math.max(3, h) : 2) + 'px'
}

/** 日期标签别一天一个：30/90 天时挤成一团，隔几天标一次就够 */
function barLabel(i) {
  const n = byDay.value.length
  const step = Math.max(1, Math.ceil(n / 6))
  if (i % step !== 0 && i !== n - 1) return ''
  return (byDay.value[i].date || '').slice(5)
}

function fmtTime(ts) {
  const n = Number(ts)
  if (!n) return ''
  const d = new Date(n * 1000)
  const p = (x) => String(x).padStart(2, '0')
  return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

/* ---------- 文件权限 ---------- */
const readDirs = ref([])
const writeDirs = ref([])
const sandbox = ref('')
const newDir = ref('')
const newMode = ref('read')
const savingPerm = ref(false)
const permMsg = ref('')
const permErr = ref(false)
const level = ref('scoped')
const levelList = [
  { id: 'read', name: '仅阅读', desc: '只能看授权目录，任何写入都拒绝' },
  { id: 'scoped', name: '授权文件夹', desc: '读授权目录，写只落在下面「可写」里（默认）' },
  { id: 'full', name: '完全权限', desc: '全盘可读写；系统目录/密钥仍拒绝' },
]

function pickLevel(id) {
  level.value = id
  permMsg.value = id === 'full'
    ? '已选完全权限：点「保存」后生效'
    : '记得点「保存」'
  permErr.value = id === 'full'
}

async function loadPerm() {
  try {
    const r = await fetch('/api/ai/agent-fs-perm')
    if (!r.ok) return
    const d = await r.json()
    readDirs.value = d.read || []
    writeDirs.value = d.write || []
    sandbox.value = d.sandbox || ''
    level.value = d.level || 'scoped'
  } catch (_) { /* 忽略 */ }
}

function addDir() {
  const p = (newDir.value || '').trim()
  permErr.value = false
  if (!p) { permMsg.value = '先粘一个文件夹路径'; permErr.value = true; return }
  const arr = newMode.value === 'write' ? writeDirs : readDirs
  if (arr.value.includes(p)) { permMsg.value = '这个已经在列表里了'; return }
  arr.value.push(p)
  newDir.value = ''
  permMsg.value = '已加入列表，记得点「保存」'
}

async function savePerm() {
  savingPerm.value = true
  permErr.value = false
  try {
    const r = await fetch('/api/ai/agent-fs-perm', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ level: level.value, read: readDirs.value, write: writeDirs.value }),
    })
    const d = await r.json().catch(() => null)
    if (!r.ok || !d || !d.ok) {
      permErr.value = true
      permMsg.value = (d && (d.detail || d.error)) || '保存失败'
      return
    }
    readDirs.value = d.read || readDirs.value
    writeDirs.value = d.write || writeDirs.value
    level.value = d.level || level.value
    permErr.value = false
    permMsg.value = `已保存（${level.value === 'full' ? '完全权限' : level.value === 'read' ? '仅阅读' : '授权文件夹'}），助手下一轮就按这个权限走`
  } catch (e) {
    permErr.value = true
    permMsg.value = '保存失败：' + ((e && e.message) || e)
  } finally {
    savingPerm.value = false
  }
}

/* ---------- 自升级 ---------- */
const upgrade = ref({ version: '', pending: null, stage: null, snapshots: [] })
const upLoading = ref(false)
const upMsg = ref('')
const upErr = ref(false)

async function loadUpgrade() {
  upLoading.value = true
  try {
    const r = await fetch('/api/ai/agent-upgrade')
    if (!r.ok) return
    const d = await r.json()
    upgrade.value = {
      version: d.version || '',
      pending: d.pending || null,
      stage: d.stage || null,
      snapshots: (d.snapshots || []).map((s) => ({ ...s, confirm: false })),
    }
  } catch (_) { /* 后端没起 */ } finally {
    upLoading.value = false
  }
}

/** 回滚：第一下变"确认回滚?"，3 秒内再点才真回滚（误点代价太大） */
async function doRollback(s) {
  if (!s.confirm) {
    s.confirm = true
    setTimeout(() => { s.confirm = false }, 3000)
    return
  }
  upErr.value = false
  upMsg.value = '正在还原…'
  try {
    const r = await fetch('/api/ai/agent-upgrade/rollback', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: s.id }),
    })
    const d = await r.json().catch(() => null)
    if (!r.ok || !d || !d.ok) {
      upErr.value = true
      upMsg.value = (d && (d.detail || d.error)) || '回滚失败'
      return
    }
    upMsg.value = '已还原到升级前，重启工作室后生效'
    loadUpgrade()
  } catch (e) {
    upErr.value = true
    upMsg.value = '回滚失败：' + ((e && e.message) || e)
  }
}

/* ---------- 思考等级 ---------- */
const LS_EFFORT = 'cs_agent_effort'
const effort = ref('standard')
const effortOptions = [
  { label: '快 · 少想', value: 'fast' },
  { label: '标准', value: 'standard' },
  { label: '深 · 先想', value: 'deep' },
]
const effortTip = computed(() => ({
  fast: '快：预算 0.6 元 / 6 轮，问答和巡检够用；复杂排版容易只做一半。',
  standard: '标准：问答 1 元 8 轮，做推文 2 元 12 轮 —— 与之前的行为一致。',
  deep: '深：问答 2 元 14 轮、做推文 3 元 16 轮，并要求它先列计划再动手。',
}[effort.value] || ''))

function setEffort(v) {
  effort.value = v
  try { localStorage.setItem(LS_EFFORT, v) } catch (_) { /* 隐私模式 */ }
}

onMounted(() => {
  try { effort.value = localStorage.getItem(LS_EFFORT) || 'standard' } catch (_) { /* 忽略 */ }
  loadUsage()
  loadPerm()
  loadUpgrade()
})
</script>

<style scoped>
.ap { display: flex; flex-direction: column; gap: 14px; }
.ap-card { border-radius: 10px; }
.ap-hint { font-size: 12px; margin-bottom: 10px; }
.ap-stats { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 8px; margin-bottom: 12px; }
.ap-stat { background: #f6f8fb; border: 1px solid #eef1f5; border-radius: 8px; padding: 8px 6px; text-align: center; }
.ap-stat-num { font-size: 16px; font-weight: 600; color: #1f2329; font-variant-numeric: tabular-nums; }
.ap-stat-lbl { font-size: 11px; color: #8a93a0; margin-top: 2px; }
.ap-chart { display: flex; align-items: flex-end; gap: 3px; height: 74px; padding: 4px 2px 0; border-bottom: 1px solid #eef1f5; }
.ap-bar-wrap { flex: 1; min-width: 0; display: flex; flex-direction: column; justify-content: flex-end; align-items: center; height: 100%; position: relative; }
.ap-bar-wrap::after { content: ''; position: absolute; left: 0; right: 0; bottom: 12px; height: 1px; background: #f0f3f7; }
.ap-bar { width: 100%; max-width: 18px; background: #7aa7e8; border-radius: 2px 2px 0 0; }
.ap-bar.zero { background: #e3e8f0; }
.ap-bar-x { font-size: 9px; color: #b3b9c2; white-space: nowrap; height: 12px; line-height: 12px; }
.ap-legend { font-size: 11px; color: #8a93a0; margin: 6px 0 12px; }
.ap-two { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-bottom: 10px; }
.ap-sec { font-size: 11px; color: #8a93a0; margin: 8px 0 4px; letter-spacing: .3px; }
.ap-row { display: flex; align-items: center; gap: 6px; font-size: 12px; padding: 2px 0; color: #333; }
.ap-row-txt { color: #667; }
.ap-tag { font-size: 10.5px; color: #2c66c4; background: #eef4ff; border-radius: 4px; padding: 0 5px; line-height: 16px; }
.ap-tag.gray { color: #626c7a; background: #f1f3f6; }
.ap-run { display: flex; align-items: center; gap: 6px; font-size: 12px; padding: 3px 0; border-top: 1px dashed #f2f4f7; }
.ap-run-goal { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #333; }
.ap-run-meta { color: #98a1ad; font-size: 11px; flex: 0 0 auto; }
.ap-dot { width: 6px; height: 6px; border-radius: 50%; background: #c9ced6; flex: 0 0 6px; }
.ap-dot.ok { background: #22a06b; }
.ap-dot.bad { background: #d98b1c; }
.ap-empty { font-size: 12px; color: #a2a9b4; padding: 3px 0; }
.ap-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.ap-chip { display: inline-flex; align-items: center; gap: 2px; font-size: 11.5px; color: #33475f; background: #f4f7fb; border: 1px solid #e4eaf3; border-radius: 6px; padding: 2px 4px 2px 7px; max-width: 100%; word-break: break-all; }
.ap-chip.write { background: #fdf6ec; border-color: #f2e3c8; color: #7a5a1e; }
.ap-chip-x { border: none; background: none; color: #98a1ad; cursor: pointer; font-size: 12px; padding: 0 3px; }
.ap-chip-x:hover { color: #d93025; }
.ap-chip-lock { font-size: 9.5px; color: #b38a3c; border-left: 1px solid #eddcbe; padding-left: 4px; margin-left: 2px; }
.ap-add { display: flex; gap: 6px; margin-top: 10px; align-items: center; }
.ap-msg { font-size: 11.5px; margin-top: 6px; }
.ap-msg.ok { color: #22a06b; }
.ap-msg.bad { color: #c0392b; }
.ap-effort-tip { font-size: 11.5px; color: #8a93a0; margin-top: 8px; }
.ap-cap { font-size: 12px; color: #4b5563; line-height: 1.75; margin-bottom: 4px; }
.ap-cap code, .ap-hint code { background: #f1f3f6; padding: 0 4px; border-radius: 4px; font-size: 11.5px; }
/* 三档权限 */
.ap-levels { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-bottom: 10px; }
.ap-level { text-align: left; border: 1px solid #e6eaf1; background: #fbfcfe; border-radius: 9px; padding: 9px 10px 10px; cursor: pointer; display: flex; flex-direction: column; gap: 3px; transition: border-color .15s, background .15s, box-shadow .15s; }
.ap-level:hover { border-color: #b9cff0; background: #f6f9ff; }
.ap-level.on { border-color: #1a73e8; background: #f2f7ff; box-shadow: 0 0 0 1px #1a73e8 inset; }
.ap-level.danger.on { border-color: #d9534f; background: #fff6f6; box-shadow: 0 0 0 1px #d9534f inset; }
.ap-level-dot { width: 7px; height: 7px; border-radius: 50%; background: #cdd4de; }
.ap-level.on .ap-level-dot { background: #1a73e8; }
.ap-level.danger.on .ap-level-dot { background: #d9534f; }
.ap-level-t { font-size: 12.5px; font-weight: 600; color: #2b3340; }
.ap-level-d { font-size: 11px; color: #8a93a0; line-height: 1.45; }
.ap-warn { font-size: 11.5px; line-height: 1.6; color: #8a3b32; background: #fff5f4; border: 1px solid #f6d6d2; border-radius: 8px; padding: 7px 10px; margin-bottom: 10px; }
/* 自升级 */
.ap-up { margin-bottom: 4px; }
.ap-up-row { display: flex; align-items: center; gap: 8px; font-size: 12px; padding: 3px 0; }
.ap-up-ver { font-weight: 600; color: #1f2329; font-variant-numeric: tabular-nums; }
.ap-grow { flex: 1; }
</style>
