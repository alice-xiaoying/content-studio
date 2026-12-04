<template>
  <div class="ap">
    <!-- ① 用量与费用：计费只在后台看，不显示在对话里 -->
    <n-card :title="t('agent.usage.title')" size="small" class="ap-card">
      <template #header-extra>
        <n-space align="center" :size="8">
          <n-select v-model:value="days" :options="dayOptions" size="small" style="width:126px"
                    @update:value="loadUsage" />
          <n-button size="small" @click="loadUsage" :loading="loading">{{ t('agent.usage.refresh') }}</n-button>
        </n-space>
      </template>

      <n-alert type="default" :show-icon="false" class="ap-hint" v-html="t('agent.usage.hintHtml')" />

      <div class="ap-stats">
        <div class="ap-stat">
          <div class="ap-stat-num">¥{{ total.cost }}</div>
          <div class="ap-stat-lbl">{{ t('agent.usage.total') }}</div>
        </div>
        <div class="ap-stat">
          <div class="ap-stat-num">{{ total.turns }}</div>
          <div class="ap-stat-lbl">{{ t('agent.usage.turns') }}</div>
        </div>
        <div class="ap-stat">
          <div class="ap-stat-num">{{ total.threads }}</div>
          <div class="ap-stat-lbl">{{ t('agent.usage.threads') }}</div>
        </div>
        <div class="ap-stat">
          <div class="ap-stat-num">¥{{ total.avg_cost }}</div>
          <div class="ap-stat-lbl">{{ t('agent.usage.avgCost') }}</div>
        </div>
        <div class="ap-stat">
          <div class="ap-stat-num">{{ total.avg_steps }}</div>
          <div class="ap-stat-lbl">{{ t('agent.usage.avgSteps') }}</div>
        </div>
        <div class="ap-stat">
          <div class="ap-stat-num">{{ total.steps }}</div>
          <div class="ap-stat-lbl">{{ t('agent.usage.steps') }}</div>
        </div>
      </div>

      <!-- 近 N 天柱状图：纯 div，不引图表库（面板要能在离线包里跑） -->
      <div class="ap-chart">
        <div v-for="(d, i) in byDay" :key="d.date" class="ap-bar-wrap"
             :title="d.date + ' · ¥' + d.cost + ' · ' + t('agent.usage.turnsN', { n: d.turns })">
          <div class="ap-bar" :style="{ height: barH(d.cost) }" :class="{ zero: !d.cost }"></div>
          <div class="ap-bar-x">{{ barLabel(i) }}</div>
        </div>
      </div>
      <div class="ap-legend">
        {{ t('agent.usage.legend', { days: days, cost: total.window_cost }) }}
      </div>

      <div class="ap-two">
        <div>
          <div class="ap-sec">{{ t('agent.usage.byMode') }}</div>
          <div v-if="!byMode.length" class="ap-empty">{{ t('agent.usage.empty') }}</div>
          <div v-for="m in byMode" :key="m.mode" class="ap-row">
            <span class="ap-tag">{{ m.mode === 'article' ? t('agent.usage.modeArticle') : t('agent.usage.modeQa') }}</span>
            <span class="ap-row-txt">{{ t('agent.usage.turnsN', { n: m.turns }) }}</span>
          </div>
        </div>
        <div>
          <div class="ap-sec">{{ t('agent.usage.mostUsed') }}</div>
          <div v-if="!tools.length" class="ap-empty">{{ t('agent.usage.empty') }}</div>
          <div v-for="tl in tools" :key="tl.name" class="ap-row">
            <span class="ap-tag gray">{{ toolName(tl.name) }}</span>
            <span class="ap-row-txt">{{ t('agent.usage.callsN', { n: tl.n }) }}</span>
          </div>
        </div>
      </div>

      <div class="ap-sec">{{ t('agent.usage.recent') }}</div>
      <div v-if="!recent.length" class="ap-empty">{{ t('agent.usage.empty') }}</div>
      <div v-for="(r, i) in recent" :key="i" class="ap-run">
        <span class="ap-dot" :class="r.ok ? 'ok' : 'bad'"></span>
        <span class="ap-run-goal">{{ r.goal }}</span>
        <span class="ap-run-meta">{{ t('agent.usage.stepsN', { n: r.steps }) }} · ¥{{ r.cost }} · {{ fmtTime(r.t) }}</span>
      </div>
    </n-card>

    <!-- ② 文件访问权限 -->
    <n-card :title="t('agent.perm.title')" size="small" class="ap-card">
      <div class="ap-levels">
        <button v-for="lv in levelList" :key="lv.id" class="ap-level"
                :class="{ on: level === lv.id, danger: lv.id === 'full' }"
                @click="pickLevel(lv.id)">
          <span class="ap-level-dot" />
          <span class="ap-level-t">{{ lv.name }}</span>
          <span class="ap-level-d">{{ lv.desc }}</span>
        </button>
      </div>
      <div v-if="level === 'full'" class="ap-warn" v-html="t('agent.perm.fullWarnHtml')" />

      <n-alert type="default" :show-icon="false" class="ap-hint"
               v-html="t('agent.perm.hintHtml', { sandbox: sandbox })" />

      <div class="ap-sec">{{ t('agent.perm.readDirs') }}</div>
      <div class="ap-chips">
        <span v-for="(p, i) in readDirs" :key="'r' + i" class="ap-chip">
          {{ p }}<button class="ap-chip-x" :title="t('agent.perm.remove')" @click="readDirs.splice(i, 1)">×</button>
        </span>
        <span v-if="!readDirs.length" class="ap-empty">{{ t('agent.perm.empty') }}</span>
      </div>

      <div class="ap-sec">{{ t('agent.perm.writeDirs') }}</div>
      <div class="ap-chips">
        <span v-for="(p, i) in writeDirs" :key="'w' + i" class="ap-chip write">
          {{ p }}<button v-if="p !== sandbox" class="ap-chip-x" :title="t('agent.perm.remove')"
                         @click="writeDirs.splice(i, 1)">×</button>
          <span v-else class="ap-chip-lock">{{ t('agent.perm.fixed') }}</span>
        </span>
      </div>

      <div class="ap-add">
        <n-input v-model:value="newDir" size="small" :placeholder="t('agent.perm.placeholder')" />
        <n-select v-model:value="newMode" size="small" style="width:92px"
                  :options="[{ label: t('agent.perm.modeRead'), value: 'read' }, { label: t('agent.perm.modeWrite'), value: 'write' }]" />
        <n-button size="small" type="primary" @click="addDir">{{ t('agent.perm.add') }}</n-button>
        <n-button size="small" :loading="savingPerm" @click="savePerm">{{ t('agent.perm.save') }}</n-button>
      </div>
      <div v-if="permMsg" class="ap-msg" :class="permErr ? 'bad' : 'ok'">{{ permMsg }}</div>
    </n-card>

    <!-- ③ 命令执行：装插件 / 配环境 / 起服务都走这一组 -->
    <n-card :title="t('agent.exec.title')" size="small" class="ap-card">
      <div class="ap-levels">
        <button v-for="lv in execList" :key="lv.id" class="ap-level"
                :class="{ on: execMode === lv.id, danger: lv.id === 'auto' }"
                @click="pickExec(lv.id)">
          <span class="ap-level-dot" />
          <span class="ap-level-t">{{ lv.name }}</span>
          <span class="ap-level-d">{{ lv.desc }}</span>
        </button>
      </div>
      <div v-if="execMode === 'auto'" class="ap-warn" v-html="t('agent.exec.autoWarnHtml')" />
      <n-alert type="default" :show-icon="false" class="ap-hint" v-html="t('agent.exec.hintHtml')" />
      <n-space align="center">
        <n-button size="small" type="primary" :loading="savingExec" @click="saveExec">{{ t('agent.exec.save') }}</n-button>
        <span class="ap-effort-tip">{{ t('agent.exec.noRestart') }}</span>
      </n-space>
      <div v-if="execMsg" class="ap-msg" :class="execErr ? 'bad' : 'ok'">{{ execMsg }}</div>
    </n-card>

    <!-- ④ 推理强度默认值 -->
    <n-card :title="t('agent.effort.title')" size="small" class="ap-card">
      <n-alert type="default" :show-icon="false" class="ap-hint" v-html="t('agent.effort.hintHtml')" />
      <n-space>
        <n-button v-for="e in effortOptions" :key="e.value" size="small"
                  :type="effort === e.value ? 'primary' : 'default'"
                  @click="setEffort(e.value)">
          {{ e.label }}
        </n-button>
      </n-space>
      <div class="ap-effort-tip">{{ effortTip }}</div>
    </n-card>

    <!-- ⑤ 自我升级：暂存 → 校验 → 快照落盘 → 启动哨兵 -->
    <n-card :title="t('agent.up.title')" size="small" class="ap-card">
      <n-alert type="warning" :show-icon="false" class="ap-hint" v-html="t('agent.up.warnHtml')" />
      <div class="ap-up">
        <div class="ap-up-row">
          <span class="ap-tag">{{ t('agent.up.current') }}</span>
          <span class="ap-up-ver">v{{ upgrade.version || '—' }}</span>
          <span class="ap-grow" />
          <n-button size="tiny" @click="loadUpgrade" :loading="upLoading">{{ t('agent.up.refresh') }}</n-button>
        </div>
        <div v-if="upgrade.pending" class="ap-up-row">
          <span class="ap-tag gray">{{ t('agent.up.pending') }}</span>
          <span class="ap-row-txt">{{ t('agent.up.pendingText', { id: upgrade.pending.id }) }}</span>
        </div>
        <div v-if="upgrade.stage" class="ap-up-row">
          <span class="ap-tag gray">{{ t('agent.up.staging') }}</span>
          <span class="ap-row-txt">
            {{ t('agent.up.stagingText', { n: upgrade.stage.files.length,
                 state: upgrade.stage.validated ? t('agent.up.validated') : t('agent.up.notValidated') }) }}
          </span>
        </div>
      </div>
      <div class="ap-sec">{{ t('agent.up.snapshots') }}</div>
      <div v-if="!upgrade.snapshots || !upgrade.snapshots.length" class="ap-empty">
        {{ t('agent.up.noSnapshots') }}
      </div>
      <div v-for="s in upgrade.snapshots" :key="s.id" class="ap-run">
        <span class="ap-dot ok"></span>
        <span class="ap-run-goal">{{ s.label || t('agent.up.unnamed') }} · {{ t('agent.up.filesN', { n: s.files }) }}</span>
        <span class="ap-run-meta">{{ s.version }} · {{ fmtTime(s.ts) }}</span>
        <n-button size="tiny" :type="s.confirm ? 'error' : 'default'"
                  @click="doRollback(s)">{{ s.confirm ? t('agent.up.rollbackConfirm') : t('agent.up.rollback') }}</n-button>
      </div>
      <div v-if="upMsg" class="ap-msg" :class="upErr ? 'bad' : 'ok'">{{ upMsg }}</div>
    </n-card>

    <!-- ⑥ 能力范围与限制：能做什么、什么不做 -->
    <n-card :title="t('agent.cap.title')" size="small" class="ap-card">
      <div class="ap-cap" v-html="t('agent.cap.imgHtml')" />
      <div class="ap-cap" v-html="t('agent.cap.docHtml')" />
      <div class="ap-cap" v-html="t('agent.cap.readHtml')" />
      <div class="ap-cap" v-html="t('agent.cap.pageHtml')" />
      <div class="ap-cap" v-html="t('agent.cap.execHtml')" />
      <div class="ap-cap" v-html="t('agent.cap.noHtml')" />
    </n-card>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { t, isEn } from '../../i18n'

/**
 * 工具中文名。英文界面直接显示工具 id ——
 * 助手面板的用户看的是"调用了什么"，run_command 比意译更准确，也方便对着文档查。
 */
const TOOL_ZH = {
  build_plan: '生成文章结构', render_article: '渲染文章', quality_gate: '质量校验',
  audit_layout: '版式一致性检查', screenshot: '页面截图', vision_review: '版面审阅',
  web_search: '网络检索', fetch_article: '抓取正文', list_articles: '列出文章',
  get_article: '读取文章', deco_pick: '选择底纹', list_images: '检索配图',
  save_article: '保存草稿', wechat_check: '公众号校验', answer: '输出结论',
  see_image: '识别图片', see_doc: '阅读页面图像', list_dir: '列出目录', read_file: '读取文件',
  find_files: '查找文件', write_file: '写入文件',
  shot_page: '截取页面', wechat_inspect: '读取公众号', upgrade_status: '升级状态',
  upgrade_begin: '升级暂存', upgrade_write: '写入暂存区', upgrade_validate: '升级校验',
  upgrade_apply: '写入并生效', upgrade_rollback: '版本回滚',
  run_command: '执行命令', run_python: '执行脚本', pip_install: '安装依赖',
  start_process: '启动服务', list_processes: '查看进程', process_output: '读取日志',
  stop_process: '停止服务', sysinfo: '检测环境', check_port: '检查端口',
  http_request: '调用接口', open_url: '打开页面', get_time: '读取时间',
}
function toolName(n) { return isEn.value ? n : (TOOL_ZH[n] || n) }

const days = ref(30)
const dayOptions = computed(() => [
  { label: t('agent.usage.days7'), value: 7 },
  { label: t('agent.usage.days30'), value: 30 },
  { label: t('agent.usage.days90'), value: 90 },
])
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
// 档位名与说明在前端维护：后端 EXEC_INFO / LEVEL_INFO 是给 API 与文档用的，
// 界面文案要跟着界面语言走，所以不从接口取。
const levelList = computed(() => [
  { id: 'read', name: t('agent.perm.read'), desc: t('agent.perm.readDesc') },
  { id: 'scoped', name: t('agent.perm.scoped'), desc: t('agent.perm.scopedDesc') },
  { id: 'full', name: t('agent.perm.full'), desc: t('agent.perm.fullDesc') },
])

/* ---------- 命令执行 ---------- */
const execMode = ref('ask')
const execList = computed(() => [
  { id: 'off', name: t('agent.exec.off'), desc: t('agent.exec.offDesc') },
  { id: 'ask', name: t('agent.exec.ask'), desc: t('agent.exec.askDesc') },
  { id: 'auto', name: t('agent.exec.auto'), desc: t('agent.exec.autoDesc') },
])
const savingExec = ref(false)
const execMsg = ref('')
const execErr = ref(false)

function pickExec(id) {
  execMode.value = id
  execErr.value = id === 'auto'
  execMsg.value = id === 'auto' ? t('agent.exec.pickAuto') : t('agent.exec.pickOther')
}

async function saveExec() {
  savingExec.value = true
  execErr.value = false
  execMsg.value = ''
  try {
    const r = await fetch('/api/ai/agent-fs-perm', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        level: level.value, exec: execMode.value,
        read: readDirs.value, write: writeDirs.value,
      }),
    })
    const d = await r.json().catch(() => null)
    if (!r.ok || !d || !d.ok) {
      execErr.value = true
      execMsg.value = (d && (d.detail || d.error)) || t('agent.perm.msgFail')
      return
    }
    execMode.value = d.exec || execMode.value
    execMsg.value = t('agent.exec.saved')
  } catch (e) {
    execErr.value = true
    execMsg.value = t('agent.perm.msgFail') + '：' + ((e && e.message) || e)
  } finally {
    savingExec.value = false
  }
}

function pickLevel(id) {
  level.value = id
  permMsg.value = id === 'full' ? t('agent.perm.msgPickFull') : t('agent.perm.msgPick')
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
    execMode.value = d.exec || 'ask'
  } catch (_) { /* 忽略 */ }
}

function addDir() {
  const p = (newDir.value || '').trim()
  permErr.value = false
  if (!p) { permMsg.value = t('agent.perm.msgNeedPath'); permErr.value = true; return }
  const arr = newMode.value === 'write' ? writeDirs : readDirs
  if (arr.value.includes(p)) { permMsg.value = t('agent.perm.msgDup'); return }
  arr.value.push(p)
  newDir.value = ''
  permMsg.value = t('agent.perm.msgAdded')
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
      permMsg.value = (d && (d.detail || d.error)) || t('agent.perm.msgFail')
      return
    }
    readDirs.value = d.read || readDirs.value
    writeDirs.value = d.write || writeDirs.value
    level.value = d.level || level.value
    permErr.value = false
    const lvName = level.value === 'full' ? t('agent.perm.full')
      : level.value === 'read' ? t('agent.perm.read') : t('agent.perm.scoped')
    permMsg.value = t('agent.perm.msgSaved', { level: lvName })
  } catch (e) {
    permErr.value = true
    permMsg.value = t('agent.perm.msgFail') + '：' + ((e && e.message) || e)
  } finally {
    savingPerm.value = false
  }
}

/* ---------- 自我升级 ---------- */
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

/** 回滚：第一次点击进入确认态，3 秒内再次点击才执行（误操作代价过高） */
async function doRollback(s) {
  if (!s.confirm) {
    s.confirm = true
    setTimeout(() => { s.confirm = false }, 3000)
    return
  }
  upErr.value = false
  upMsg.value = t('agent.up.rollingBack')
  try {
    const r = await fetch('/api/ai/agent-upgrade/rollback', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: s.id }),
    })
    const d = await r.json().catch(() => null)
    if (!r.ok || !d || !d.ok) {
      upErr.value = true
      upMsg.value = (d && (d.detail || d.error)) || t('agent.up.rollbackFail')
      return
    }
    upMsg.value = t('agent.up.rollbackDone')
    loadUpgrade()
  } catch (e) {
    upErr.value = true
    upMsg.value = t('agent.up.rollbackFail') + '：' + ((e && e.message) || e)
  }
}

/* ---------- 推理强度 ---------- */
const LS_EFFORT = 'cs_agent_effort'
const effort = ref('standard')
const effortOptions = computed(() => [
  { label: t('agent.effort.fast'), value: 'fast' },
  { label: t('agent.effort.standard'), value: 'standard' },
  { label: t('agent.effort.deep'), value: 'deep' },
])
const effortTip = computed(() => ({
  fast: t('agent.effort.fastTip'),
  standard: t('agent.effort.standardTip'),
  deep: t('agent.effort.deepTip'),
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
/* v-html 生成的内容拿不到 scoped 的 data 属性 → 必须用 :deep 才能命中 code。
   nowrap：代码片段横跨换行会断在奇怪的位置（".bak-" / "时间戳"），宁可整段换行。 */
.ap-cap :deep(code), .ap-hint :deep(code) { background: #f1f3f6; padding: 0 4px; border-radius: 4px; font-size: 11.5px; white-space: nowrap; word-break: keep-all; }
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
