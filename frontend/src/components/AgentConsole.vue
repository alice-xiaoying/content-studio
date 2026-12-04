<template>
  <div class="ac">
    <!-- 工具条：历史 / 新对话 -->
    <div class="ac-bar">
      <button class="ac-bar-btn" :class="{ on: showHistory }" @click="toggleHistory">
        <SgIcon name="logs" :size="13" /> {{ t('console.sessions') }}
        <span v-if="threads.length" class="ac-badge">{{ threads.length }}</span>
      </button>
      <button class="ac-bar-btn" @click="newChat"><SgIcon name="plus" :size="13" /> {{ t('console.newChat') }}</button>
      <span class="ac-grow" />
      <span v-if="threadTitle" class="ac-cur" :title="threadTitle">{{ threadTitle }}</span>
      <button v-if="memCount" class="ac-mem" :title="memTip" @click="toggleMem">
        <SgIcon name="blocks" :size="12" /> {{ t('console.memoryN', { n: memCount }) }}
      </button>
    </div>

    <!-- 记忆面板：系统到底记住了什么（事实/偏好/版式经验/做过的任务） -->
    <div v-if="showMem" class="ac-mem-panel">
      <div class="ac-mem-head">
        <SgIcon name="blocks" :size="13" />
        <span>工作室记忆</span>
        <span class="ac-dim">{{ memHint }}</span>
        <span class="ac-grow" />
        <button class="ac-mini" @click="showMem = false">收起</button>
      </div>
      <div class="ac-mem-sec">记住的事实与偏好（下次会自动遵守）</div>
      <div v-if="!memFacts.length" class="ac-empty-line">还没有。对它说“记住：…”，或说“以后都用…”，就会记下来。</div>
      <div v-for="f in memFacts" :key="f.kind + f.key" class="ac-mem-row">
        <span class="ac-mem-tag">{{ f.kind === 'pref' ? '偏好' : '事实' }}</span>
        <span class="ac-mem-text">{{ f.value }}</span>
        <button class="ac-hist-act del" title="忘掉这条" @click="forget(f)">×</button>
      </div>
      <div class="ac-mem-sec">做过的任务</div>
      <div v-if="!memRuns.length" class="ac-empty-line">还没有记录</div>
      <div v-for="(r, i) in memRuns" :key="'r' + i" class="ac-mem-row">
        <span class="ac-mem-tag">{{ r.ok ? '成功' : '没成' }}</span>
        <span class="ac-mem-text">{{ r.goal }}</span>
        <span class="ac-dim">{{ r.steps }} 步</span>
      </div>
      <div class="ac-mem-sec">版式经验</div>
      <div v-if="!memLayouts.length" class="ac-empty-line">还没有（跑成功一次排版后会开始积累）</div>
      <div v-for="(l, i) in memLayouts" :key="'l' + i" class="ac-mem-row">
        <span class="ac-mem-tag">版式</span>
        <span class="ac-mem-text">{{ l.key }}：{{ shortVal(l.value) }}</span>
      </div>
    </div>

    <!-- 会话管理（落盘的，重启也还在）：进行中 / 归档 / 搜索 / 批量 / 导出 -->
    <div v-if="showHistory" class="ac-history">
      <div class="ac-hist-tabs">
        <button class="ac-hist-tab" :class="{ on: histTab === 'active' }" @click="setHistTab('active')">
          {{ t('hist.active') }} <span>{{ Math.max(0, threadStats.total - threadStats.archived) }}</span>
        </button>
        <button class="ac-hist-tab" :class="{ on: histTab === 'archived' }" @click="setHistTab('archived')">
          {{ t('hist.archived') }} <span>{{ threadStats.archived }}</span>
        </button>
        <span class="ac-grow" />
        <button class="ac-mini" :class="{ on: bulkMode }" @click="bulkMode = !bulkMode">
          {{ bulkMode ? t('hist.done') : t('hist.bulk') }}
        </button>
      </div>
      <div class="ac-hist-search">
        <input v-model="searchQ" class="ac-hist-input" :placeholder="t('hist.search')" @input="onSearch" />
        <button class="ac-mini" @click="loadThreads()">{{ t('hist.refresh') }}</button>
      </div>
      <div v-if="bulkMode" class="ac-hist-bulk">
        <label class="ac-hist-check">
          <input type="checkbox" :checked="allSelected" @change="toggleSelectAll" /> {{ t('hist.selectAll') }}
        </label>
        <span class="ac-dim">{{ t('hist.selN', { n: selectedIds.length }) }}</span>
        <span class="ac-grow" />
        <button class="ac-mini" :disabled="!selectedIds.length" @click="bulkAction(histTab === 'archived' ? 'unarchive' : 'archive')">
          {{ histTab === 'archived' ? t('hist.restoreSel') : t('hist.archiveSel') }}
        </button>
        <button class="ac-mini danger" :disabled="!selectedIds.length" @click="bulkDelete">{{ t('hist.deleteSel') }}</button>
      </div>
      <template v-for="g in groupedThreads" :key="g.label">
        <div class="ac-hist-group">{{ g.label }} <span>{{ g.items.length }}</span></div>
        <div v-for="th in g.items" :key="th.id" class="ac-hist-item"
             :class="{ cur: th.id === threadId, sel: selectedIds.includes(th.id) }">
          <input v-if="bulkMode" type="checkbox" class="ac-hist-check"
                 :checked="selectedIds.includes(th.id)" @change="toggleSelect(th.id)" />
          <button class="ac-hist-main" @click="openThread(th)">
            <span class="ac-hist-goal">{{ th.title || t('hist.unnamed') }}</span>
            <span class="ac-hist-meta">
              {{ t('hist.count', { n: th.messages }) }} · {{ shortTime(th.updated) }}
              <template v-if="th.pinned"> · {{ t('hist.pinned') }}</template>
              <template v-if="th.archived"> · {{ t('hist.archivedTag') }}</template>
            </span>
          </button>
          <span v-if="!bulkMode" class="ac-hist-tools">
            <button class="ac-hist-act" :title="t('hist.op.rename')" @click.stop="startRename(th)">
              <SgIcon name="edit" :size="12" />
            </button>
            <button class="ac-hist-act" :class="{ pin: th.pinned }"
                    :title="th.pinned ? t('hist.op.unpin') : t('hist.op.pin')" @click.stop="pinThread(th)">
              <SgIcon name="pin" :size="12" />
            </button>
            <button v-if="histTab !== 'archived'" class="ac-hist-act" :title="t('hist.op.archive')"
                    @click.stop="archiveThread(th)"><SgIcon name="folder" :size="12" /></button>
            <button v-else class="ac-hist-act" :title="t('hist.op.restore')"
                    @click.stop="restoreThread(th)"><SgIcon name="undo" :size="12" /></button>
            <button class="ac-hist-act" :title="t('hist.op.export')" @click.stop="exportThread(th)">
              <SgIcon name="export" :size="12" />
            </button>
            <button v-if="histTab === 'archived'" class="ac-hist-act del"
                    :title="th.confirmDel ? t('hist.op.deleteConfirm') : t('hist.op.delete')"
                    @click.stop="delThread(th)">{{ th.confirmDel ? '?' : '×' }}</button>
          </span>
        </div>
      </template>
      <div v-if="!threads.length" class="ac-empty-line">
        {{ searchQ ? t('hist.emptySearch') : (histTab === 'archived' ? t('hist.emptyArchived') : t('hist.empty')) }}
      </div>
      <div v-if="histTab === 'archived'" class="ac-hist-warn">{{ t('hist.deleteWarn') }}</div>
    </div>

    <!-- 重命名弹层 -->
    <div v-if="renaming" class="ac-rename">
      <input v-model="renameText" class="ac-hist-input" @keydown.enter="doRename" @keydown.esc="renaming = null" />
      <button class="ac-mini" @click="doRename">保存</button>
      <button class="ac-mini" @click="renaming = null">取消</button>
    </div>

    <!-- 消息流 -->
    <div ref="scroller" class="ac-stream">
      <div v-if="!messages.length" class="ac-hello">
        <div class="ac-hello-title">{{ t('chat.title') }}</div>
        <div class="ac-hello-sub">{{ t('console.helloSub') }}</div>
        <div class="ac-caps">
          <button v-for="c in caps" :key="c.title" class="ac-cap" @click="runCap(c)">
            <SgIcon :name="c.icon" :size="15" class="ac-cap-ic" />
            <span class="ac-cap-t">{{ c.title }}</span>
            <span class="ac-cap-d">{{ c.desc }}</span>
          </button>
        </div>
        <div class="ac-chips">
          <button v-for="ex in examples" :key="ex" class="ac-chip" @click="fillExample(ex)">{{ ex }}</button>
        </div>
      </div>

      <div v-for="m in messages" :key="m.id" class="ac-msg" :class="'is-' + m.role">
        <!-- 用户 -->
        <div v-if="m.role === 'user'" class="ac-user">
          <div v-if="m.images && m.images.length" class="ac-user-imgs">
            <img v-for="(u, i) in m.images" :key="i" :src="u" class="ac-user-img" alt="" />
          </div>
          <div class="ac-user-text">{{ m.text }}</div>
          <div v-if="m.article || m.chars" class="ac-user-attach">
            <SgIcon name="doc" :size="12" /> 正文 {{ m.article ? m.article.length : m.chars }} 字
          </div>
          <div v-for="(d, i) in (m.docs || [])" :key="'d' + i" class="ac-user-attach">
            <SgIcon name="doc" :size="12" /> {{ d.name }}<template v-if="d.chars"> · {{ d.chars }} 字</template>
          </div>
        </div>

        <!-- 助手 -->
        <div v-else class="ac-assistant">
          <div class="ac-steps" v-if="m.events && m.events.length">
            <button class="ac-steps-head" @click="m.open = !m.open">
              <SgIcon :name="m.open ? 'caretDown' : 'caretRight'" :size="12" />
              <span class="ac-steps-title">
                {{ m.running ? t('console.running') : t('console.steps') }} · {{ t('console.stepsN', { n: stepCount(m) }) }}
              </span>
              <span class="ac-grow" />
              <span v-if="m.running" class="ac-live"><i class="ac-dot" />{{ m.elapsed }}s</span>
            </button>
            <div v-if="m.open" class="ac-steps-body">
              <div v-for="(st, i) in stepsOf(m)" :key="i" class="ac-step" :class="'st-' + st.state">
                <span class="ac-step-mark">{{ st.state === 'ok' ? '✓' : st.state === 'fail' ? '✗' : st.state === 'warn' ? '!' : '' }}</span>
                <SgIcon :name="st.icon" :size="12" class="ac-step-ic" />
                <span class="ac-step-name">{{ st.label }}</span>
                <span class="ac-step-arg">{{ st.arg }}</span>
                <span v-if="st.ms" class="ac-step-ms">{{ st.ms > 999 ? (st.ms / 1000).toFixed(1) + 's' : st.ms + 'ms' }}</span>
                <span v-else-if="st.state === 'run'" class="ac-step-run">…</span>
              </div>
            </div>
          </div>

          <div v-if="m.answer" class="ac-answer" v-html="fmt(m.answer)"></div>

          <div v-else-if="m.running" class="ac-thinking">
            <span class="ac-dot" />{{ m.hint || t('console.thinking') }}
          </div>

          <div v-if="m.error" class="ac-error">{{ m.error }}</div>

          <!-- 成品 -->
          <div v-if="m.html || m.htmlChars" class="ac-artifact">
            <div class="ac-artifact-head">
              <SgIcon name="doc" :size="13" />
              <span class="ac-artifact-title">{{ t('console.artifact') }}</span>
              <span class="ac-dim">{{ htmlSize(m) }}</span>
              <span class="ac-grow" />
              <button class="ac-mini" @click="togglePreview(m)">{{ m.preview ? t('console.collapse') : t('console.preview') }}</button>
              <button class="ac-mini" @click="copyHtml(m)">{{ m.copied ? t('console.copied') : t('console.copy') }}</button>
              <button class="ac-mini" @click="saveToLibrary(m)">{{ m.saved ? t('console.savedDraft') : t('console.saveDraft') }}</button>
            </div>
            <div v-if="m.preview" class="ac-preview-wrap">
              <div class="ac-preview-scale">
                <iframe class="ac-preview" :srcdoc="previewDoc(m.html)" />
              </div>
            </div>
          </div>

          <!-- 中断 / 可续跑 -->
          <button v-if="m.resumable" class="ac-resume" @click="resume(m)">
            <SgIcon name="play" :size="12" /> {{ t('console.resume') }}
          </button>
        </div>
      </div>
    </div>

    <!-- 输入区 -->
    <div class="ac-composer" @dragover.prevent="dragging = true" @dragleave="dragging = false"
         @drop.prevent="onDrop">
      <!-- 待发送的图片（选中即上传，发送时只带地址） -->
      <div v-if="imgs.length || uploading" class="ac-imgs">
        <div v-for="(im, i) in imgs" :key="im.url" class="ac-img-chip">
          <img :src="im.url" alt="" />
          <button class="ac-img-x" title="移除" @click="removeImg(i)">×</button>
        </div>
        <div v-if="uploading" class="ac-img-chip ac-img-loading"><span class="ac-dot" /></div>
      </div>

      <!-- 待发送的文档（上传即解析，发送时带正文） -->
      <div v-if="docs.length || docLoading" class="ac-docs">
        <span v-for="(d, i) in docs" :key="d.name + i" class="ac-doc-chip"
              :class="{ ocr: d.via === 'vision' }"
              :title="d.name + ' · ' + d.chars + ' 字'
                      + (d.via === 'vision' ? '（扫描件，逐页看图读出 ' + (d.ocrPages || 1) + ' 页）' : '')">
          <SgIcon name="doc" :size="12" />
          <span class="ac-doc-name">{{ d.name }}</span>
          <span class="ac-doc-meta">{{ fmtChars(d.chars) }}</span>
          <span v-if="d.via === 'vision'" class="ac-doc-ocr">看图 {{ d.ocrPages || 1 }}p</span>
          <button class="ac-doc-x" title="移除" @click="removeDoc(i)">×</button>
        </span>
        <span v-if="docLoading" class="ac-doc-chip loading"><span class="ac-dot" /> 正在解析…</span>
      </div>

      <!-- 语音输入中：把中间结果直接显示出来，点「结束」后文字留在输入框里 -->
      <div v-if="voiceOn" class="ac-voice">
        <span class="ac-voice-dot" />
        <span class="ac-voice-text">{{ voiceTranscript || t('voice.listening') }}</span>
        <button class="ac-voice-end" @click="stopVoice">{{ t('voice.stop') }}</button>
      </div>

      <textarea
        ref="inputEl"
        v-model="input"
        class="ac-text"
        :class="{ 'ac-drop': dragging, 'ac-text--voice': voiceOn }"
        rows="2"
        :readonly="voiceOn"
        :placeholder="t('console.placeholder')"
        @keydown="onKey"
        @input="autoGrow"
        @paste="onPaste" />
      <div class="ac-composer-bar">
        <button class="ac-attach" :class="{ on: showArticle }" @click="showArticle = !showArticle">
          <SgIcon name="doc" :size="13" />
          {{ article ? t('console.attachArticleN', { n: article.length }) : t('console.attachArticle') }}
        </button>
        <button class="ac-attach" :class="{ on: imgs.length }" :title="t('console.attachImageTip')"
                @click="pickImages">
          <SgIcon name="gallery" :size="13" />
          {{ imgs.length ? t('console.attachImageN', { n: imgs.length }) : t('console.attachImage') }}
        </button>
        <button class="ac-attach" :class="{ on: docs.length }"
                :title="t('console.attachDocTip')"
                @click="pickDocs">
          <SgIcon name="scrape" :size="13" />
          {{ docs.length ? t('console.attachDocN', { n: docs.length }) : t('console.attachDoc') }}
        </button>
        <input ref="fileEl" type="file" accept="image/*" multiple class="ac-file" @change="onFiles" />
        <input ref="docEl" type="file" accept=".doc,.docx,.pdf,.xls,.xlsx,.xlsm,.ppt,.pptx,.png,.jpg,.jpeg,.txt,.md,.markdown,.csv,.tsv,.json"
               multiple class="ac-file" @change="onDocFiles" />
        <button class="ac-attach ac-mic"
                :class="{ on: voiceOn, unsupported: !voiceSupported }"
                :title="voiceSupported ? (voiceOn ? t('voice.stop') : t('voice.start')) : t('voice.unsupported')"
                :disabled="!voiceSupported"
                @click="toggleVoice">
          <SgIcon name="mic" :size="13" />
          {{ voiceOn ? t('voice.listeningShort') : t('voice.label') }}
        </button>
        <span class="ac-grow" />
        <!-- 思考等级：快 = 少想快答；深 = 先列计划再动手 -->
        <button class="ac-effort" :title="EFFORT[effort].tip" @click="cycleEffort">
          {{ EFFORT[effort].label }}
        </button>
        <button v-if="busy" class="ac-stop" @click="stop"><span class="ac-stop-ic" />{{ t('console.stop') }}</button>
        <button v-else class="ac-send"
                :disabled="!input.trim() && !article.trim() && !imgs.length && !docs.length"
                @click="send">
          <SgIcon name="play" :size="13" /> {{ t('console.send') }}
        </button>
      </div>
      <textarea
        v-if="showArticle"
        v-model="article"
        class="ac-text ac-article"
        rows="4"
        :placeholder="t('console.articlePlaceholder')" />
    </div>

    <!-- 轻提示（上传失败等），2.6s 自动消失 -->
    <div v-if="toast" class="ac-toast">{{ toast }}</div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'
import SgIcon from './SgIcon.vue'
import { t, isEn } from '../i18n'

/* ============================================================
 * 工作室助手（第 79 批第 2 版）
 * 参考 Claude / Cursor / Manus 的做法：
 *   · 消息流（用户气泡 + 助手区），不是"输入框 + 事件列表"堆叠
 *   · 工具调用收进一条"执行过程"，默认折叠，点开逐条看
 *   · 成品单独一张卡（预览 / 复制 / 存草稿）
 *   · 历史会话可回放；断了能从检查点续跑
 * ============================================================ */

const examples = computed(() => [
  t('console.example1'), t('console.example2'), t('console.example3'), t('console.example4'),
])

/* 空态能力卡：比一串示例句更能说明"它能干什么" */
const caps = computed(() => [
  { icon: 'doc', title: t('console.cap.docTitle'), desc: t('console.cap.docDesc'), prompt: t('console.cap.docPrompt') },
  { icon: 'tools', title: t('console.cap.envTitle'), desc: t('console.cap.envDesc'), prompt: t('console.cap.envPrompt') },
  { icon: 'scrape', title: t('console.cap.wxTitle'), desc: t('console.cap.wxDesc'), prompt: t('console.cap.wxPrompt') },
  { icon: 'preview', title: t('console.cap.pageTitle'), desc: t('console.cap.pageDesc'), prompt: t('console.cap.pagePrompt') },
  { icon: 'brush', title: t('console.cap.layoutTitle'), desc: t('console.cap.layoutDesc'), prompt: t('console.cap.layoutPrompt') },
])

/* 推理强度：前端只存选择，预算/轮次/温度由后端按档位计算（不在两端各维护一套） */
const EFFORT = computed(() => ({
  fast: { label: t('agent.effort.fast'), tip: t('agent.effort.fastTip') },
  standard: { label: t('agent.effort.standard'), tip: t('agent.effort.standardTip') },
  deep: { label: t('agent.effort.deep'), tip: t('agent.effort.deepTip') },
}))

const EFFORT_ORDER = ['fast', 'standard', 'deep']
const LS_EFFORT = 'cs_agent_effort'

const messages = ref([])
const input = ref('')
const article = ref('')
const showArticle = ref(false)
const busy = ref(false)
const showHistory = ref(false)
const threads = ref([])
const threadStats = ref({ total: 0, archived: 0 })
const histTab = ref('active')      // active / archived
const bulkMode = ref(false)
const selectedIds = ref([])
const allSelected = computed(() => threads.value.length > 0 && selectedIds.value.length === threads.value.length)
const imgs = ref([])              // 已上传的图片附件 {url,w,h,name}
const docs = ref([])              // 已解析的文档附件 {name,kind,chars,text}
const uploading = ref(false)
const docLoading = ref(false)
const dragging = ref(false)
const fileEl = ref(null)
const docEl = ref(null)
const effort = ref('standard')
const toast = ref('')
let toastTimer = null
const threadId = ref('')          // 当前会话：多轮共用，落盘在 data/agent_threads/<id>/
const threadTitle = ref('')
const searchQ = ref('')
const renaming = ref(null)        // 正在重命名的会话
const renameText = ref('')
const memCount = ref(0)
const memTip = ref('')
const showMem = ref(false)
const memFacts = ref([])
const memRuns = ref([])
const memLayouts = ref([])
const memHint = ref('')
const scroller = ref(null)
const inputEl = ref(null)
let abortCtrl = null
let pollTimer = null
let tickTimer = null
let searchTimer = null
const LS_KEY = 'cs_agent_thread'  // 只存"上次在哪个会话"，消息本体在后端

const TOOL_META = {
  build_plan: ['生成结构', 'write'],
  render_article: ['渲染 HTML', 'brush'],
  quality_gate: ['出厂校验', 'clean'],
  audit_layout: ['一致性检查', 'symbol'],
  screenshot: ['截图', 'preview'],
  vision_review: ['版面审阅', 'eye'],
  web_search: ['网络检索', 'find'],
  fetch_article: ['抓取正文', 'scrape'],
  list_articles: ['列出文章', 'doc'],
  get_article: ['读取文章', 'doc'],
  deco_pick: ['选择底纹', 'gallery'],
  list_images: ['检索配图', 'gallery'],
  save_article: ['保存草稿', 'save'],
  wechat_check: ['公众号校验', 'paste'],
  see_image: ['识别图片', 'gallery'],
  list_dir: ['列出目录', 'folder'],
  read_file: ['读取文件', 'doc'],
  see_doc: ['阅读页面图像', 'gallery'],
  find_files: ['查找文件', 'find'],
  write_file: ['写入文件', 'write'],
  shot_page: ['截取页面', 'preview'],
  wechat_inspect: ['读取公众号', 'scrape'],
  upgrade_status: ['升级状态', 'settings'],
  upgrade_begin: ['升级暂存', 'write'],
  upgrade_write: ['写入暂存区', 'write'],
  upgrade_validate: ['升级校验', 'clean'],
  upgrade_apply: ['写入并生效', 'save'],
  upgrade_rollback: ['版本回滚', 'redo'],
  run_command: ['执行命令', 'tools'],
  run_python: ['执行脚本', 'format'],
  pip_install: ['安装依赖', 'import'],
  start_process: ['启动服务', 'play'],
  list_processes: ['查看进程', 'table'],
  process_output: ['读取日志', 'logs'],
  stop_process: ['停止服务', 'close'],
  sysinfo: ['检测环境', 'settings'],
  check_port: ['检查端口', 'workflow'],
  http_request: ['调用接口', 'workflow'],
  open_url: ['打开页面', 'link'],
  get_time: ['读取时间', 'todo'],
  answer: ['输出结论', 'chat'],
}

/** 工具显示名：英文界面直接用工具 id（面向技术用户，比意译准确，也便于对照文档） */
function toolLabel(n) {
  if (isEn.value) return n || 'tool'
  return (TOOL_META[n] || [n || '工具'])[0]
}
function toolIcon(n) { return (TOOL_META[n] || [null, 'tools'])[1] }

let uid = 0
const nextId = () => 'm' + (++uid)

/** 轻量排版：先转义，再把 **粗体** / `代码` 变成标签。绝不直接吃模型返回的 HTML。 */
function fmt(text) {
  const esc = String(text || '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  return esc
    .replace(/\*\*([^*\n]{1,40})\*\*/g, '<b>$1</b>')
    .replace(/`([^`\n]{1,40})`/g, '<code>$1</code>')
}

function previewDoc(html) {
  return '<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{margin:0;background:#EDEDED}#wx{width:640px;margin:0 auto}</style></head><body><div id="wx">' + html + '</div></body></html>'
}

function shortTime(ts) {
  // 现在存的是 epoch 秒（thread.json 里 created/updated），老目录名也兼容
  if (/^\d{8}-\d{6}$/.test(ts || '')) return `${ts.slice(4, 6)}-${ts.slice(6, 8)} ${ts.slice(9, 11)}:${ts.slice(11, 13)}`
  const n = Number(ts)
  if (!n) return ''
  const d = new Date(n * 1000)
  const p = (x) => String(x).padStart(2, '0')
  return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

function makeSessionId() {
  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-` +
         `${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`
}

/* ---------- 事件 → 人类可读的步骤 ---------- */
function stepsOf(m) {
  const out = []
  const evs = m.events || []
  let pending = null
  for (const e of evs) {
    if (e.kind === 'tool/call') {
      // 缓存命中的重复调用不占一行（否则同一件事在时间线里出现两次）
      if (e.cached) continue
      const meta = [toolLabel(e.tool), toolIcon(e.tool)]
      pending = { label: meta[0], icon: meta[1], arg: argText(e), state: 'run', ms: 0, tool: e.tool, t: e.t }
      out.push(pending)
    } else if (e.kind === 'tool/result') {
      if (e.cached) continue
      const st = [...out].reverse().find((s) => s.state === 'run' && s.tool === e.tool) ||
                 [...out].reverse().find((s) => s.state === 'run')
      if (st) {
        st.state = e.ok === false ? 'fail' : 'ok'
        // 耗时用事件时间戳自己算：后端 _ms 有时是 0，显示不出来
        st.ms = e.t && st.t ? Math.max(1, Math.round((e.t - st.t) * 1000)) : (e.ms || 0)
      }
    } else if (e.kind === 'agent/self_heal') {
      out.push({ label: '自愈：重出结构', icon: 'clean', arg: (e.why || '').slice(0, 30), state: 'warn', ms: 0 })
    } else if (e.kind === 'agent/stall') {
      out.push({ label: '原地打转，收束', icon: 'clean', arg: e.tool || '', state: 'warn', ms: 0 })
    } else if (e.kind === 'agent/retry') {
      out.push({ label: '模型抖动，重试', icon: 'redo', arg: '', state: 'warn', ms: 0 })
    } else if (e.kind === 'agent/answer') {
      out.push({ label: '写结论', icon: 'chat', arg: e.chars ? e.chars + ' 字' : '', state: 'ok', ms: 0 })
    }
  }
  return out
}
function argText(e) {
  const a = e.args || {}
  const v = a.command || a.query || a.url || a.article_id || a.category || a.keyword ||
            a.title || a.path || a.port || a.id || a.tool || ''
  if (Array.isArray(a.packages)) return a.packages.join(' ').slice(0, 26)
  return v ? String(v).slice(0, 26) : ''
}
function stepCount(m) {
  // 与展开后看到的行数一致（缓存命中的重复调用不算）
  return stepsOf(m).length
}

function nearBottom() {
  const el = scroller.value
  return el ? el.scrollHeight - el.scrollTop - el.clientHeight < 120 : true
}
async function scrollDown(force = false) {
  const stick = force || nearBottom()
  if (!stick) return
  await nextTick()
  const el = scroller.value
  if (el) el.scrollTop = el.scrollHeight
}

function toggleHistory() {
  showHistory.value = !showHistory.value
  if (showHistory.value) loadThreads()
}

/** 会话列表：来自 data/agent_threads/（落盘的，重启还在）。archived=2 只看归档 */
async function loadThreads() {
  try {
    const q = searchQ.value.trim()
    const mode = histTab.value === 'archived' ? 2 : 0
    const r = await fetch('/api/ai/agent-threads?limit=200&archived=' + mode +
                          (q ? '&q=' + encodeURIComponent(q) : ''))
    if (!r.ok) return
    const d = await r.json()
    threads.value = (d.threads || []).map((t) => ({ ...t, confirmDel: false }))
    if (d.stats) threadStats.value = d.stats
    selectedIds.value = selectedIds.value.filter((id) => threads.value.some((x) => x.id === id))
  } catch (_) { /* 后端没起时静默 */ }
}

function setHistTab(tab) {
  histTab.value = tab
  bulkMode.value = false
  selectedIds.value = []
  searchQ.value = ''
  loadThreads()
}

/** 按更新时间分组：置顶 / 今天 / 昨天 / 近 7 天 / 近 30 天 / 更早 */
const groupedThreads = computed(() => {
  const groups = []
  const put = (label, items) => { if (items.length) groups.push({ label, items }) }
  put(t('hist.group.pinned'), threads.value.filter((x) => x.pinned))
  const rest = threads.value.filter((x) => !x.pinned)
  const now = Date.now() / 1000
  const d = new Date(); d.setHours(0, 0, 0, 0)
  const today = d.getTime() / 1000
  const bucket = { today: [], yesterday: [], d7: [], d30: [], older: [] }
  rest.forEach((x) => {
    const u = Number(x.updated) || 0
    if (u >= today) bucket.today.push(x)
    else if (u >= today - 86400) bucket.yesterday.push(x)
    else if (u >= now - 7 * 86400) bucket.d7.push(x)
    else if (u >= now - 30 * 86400) bucket.d30.push(x)
    else bucket.older.push(x)
  })
  put(t('hist.group.today'), bucket.today)
  put(t('hist.group.yesterday'), bucket.yesterday)
  put(t('hist.group.d7'), bucket.d7)
  put(t('hist.group.d30'), bucket.d30)
  put(t('hist.group.older'), bucket.older)
  return groups
})

function onSearch() {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(loadThreads, 300)
}

function toggleSelect(id) {
  const i = selectedIds.value.indexOf(id)
  if (i < 0) selectedIds.value.push(id)
  else selectedIds.value.splice(i, 1)
}

function toggleSelectAll() {
  selectedIds.value = allSelected.value ? [] : threads.value.map((x) => x.id)
}

async function bulkAction(action) {
  const ids = selectedIds.value.slice()
  if (!ids.length) return
  try {
    const r = await fetch('/api/ai/agent-threads/bulk', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ids, action }),
    })
    const d = await r.json()
    pushToast(t('hist.toast.bulkDone', { n: (d.done || []).length }))
    selectedIds.value = []
    if (ids.includes(threadId.value) && action === 'delete') newChat()
    loadThreads()
  } catch (_) { /* 忽略 */ }
}

function bulkDelete() {
  if (!selectedIds.value.length) return
  if (!window.confirm(t('hist.bulkDeleteConfirm', { n: selectedIds.value.length }))) return
  bulkAction('delete')
}

/** 打开一个历史会话：消息从后端拉回来，刷新/重启后也能原样恢复 */
async function openThread(t) {
  if (busy.value) return
  showHistory.value = false
  try {
    const r = await fetch(`/api/ai/agent-threads/${t.id}`)
    if (!r.ok) return
    const d = await r.json()
    messages.value = []
    threadId.value = d.id
    threadTitle.value = (d.data && d.data.title) || t.title || ''
    try { localStorage.setItem(LS_KEY, d.id) } catch (_) { /* 隐私模式 */ }

    const msgs = d.messages || []
    msgs.forEach((msg, i) => {
      if (msg.role === 'user') {
        messages.value.push({ id: nextId(), role: 'user', text: msg.text,
                              article: '', chars: msg.article_chars || 0,
                              images: msg.images || [], docs: msg.docs || [] })
        return
      }
      messages.value.push({
        id: nextId(), role: 'assistant', events: [], answer: msg.answer || '',
        html: '', htmlIdx: msg.html_chars ? i : -1, htmlChars: msg.html_chars || 0,
        error: msg.error || '', running: false, elapsed: 0,
        open: false, preview: false, copied: false, saved: false,
        hint: '', resumable: !!msg.stopped, sessionId: msg.run || '',
      })
    })

    // 最近几条补上执行过程（历史里也能点开看当时调了什么）
    const tail = messages.value.filter((m) => m.sessionId).slice(-3)
    await Promise.all(tail.map(async (m) => {
      try {
        const rr = await fetch(`/api/ai/agent-session/${m.sessionId}`)
        if (!rr.ok) return
        const dd = await rr.json()
        m.events = dd.events || []
      } catch (_) { /* 运行目录可能被清过 */ }
    }))
    scrollDown(true)
  } catch (_) { /* 忽略 */ }
}

function startRename(t) {
  renaming.value = t
  renameText.value = t.title || ''
}

async function doRename() {
  const t = renaming.value
  const title = renameText.value.trim()
  renaming.value = null
  if (!t || !title) return
  try {
    await fetch(`/api/ai/agent-threads/${t.id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title }),
    })
    t.title = title
    if (t.id === threadId.value) threadTitle.value = title
    loadThreads()
  } catch (_) { /* 忽略 */ }
}

async function pinThread(t) {
  try {
    await fetch(`/api/ai/agent-threads/${t.id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pinned: !t.pinned }),
    })
    t.pinned = !t.pinned
    loadThreads()
  } catch (_) { /* 忽略 */ }
}

/** 归档是可逆的：进行中的会话收进「已归档」，不删数据 */
async function patchThread(th, body, toastKey) {
  try {
    const r = await fetch(`/api/ai/agent-threads/${th.id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (!r.ok) return
    if (toastKey) pushToast(t(toastKey))
    loadThreads()
  } catch (_) { /* 忽略 */ }
}

function archiveThread(th) { patchThread(th, { archived: true }, 'hist.toast.archived') }
function restoreThread(th) { patchThread(th, { archived: false }, 'hist.toast.restored') }

/** 导出 Markdown：直接触发浏览器下载，不落服务器文件 */
async function exportThread(th) {
  try {
    const r = await fetch(`/api/ai/agent-threads/${th.id}/export?format=md`)
    if (!r.ok) return
    const blob = await r.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${(th.title || 'thread').replace(/[\\/:*?"<>|]/g, '_')}-${th.id}.md`
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 2000)
    pushToast(t('hist.toast.exported'))
  } catch (_) { /* 忽略 */ }
}

/** 彻底删除（只在归档页出现）：第一下变成"?"，3 秒内再点才真删 */
async function delThread(th) {
  if (!th.confirmDel) {
    th.confirmDel = true
    setTimeout(() => { th.confirmDel = false }, 3000)
    return
  }
  try {
    await fetch(`/api/ai/agent-threads/${th.id}`, { method: 'DELETE' })
    threads.value = threads.value.filter((x) => x.id !== th.id)
    if (th.id === threadId.value) newChat()
  } catch (_) { /* 忽略 */ }
}

/** 上次在哪个会话 → 打开就接上（消息本体在后端，不在浏览器） */
async function restoreLast() {
  let tid = ''
  try { tid = localStorage.getItem(LS_KEY) || '' } catch (_) { return }
  if (!/^\d{8}-\d{6}$/.test(tid)) return
  try {
    const r = await fetch(`/api/ai/agent-threads/${tid}`)
    if (!r.ok) { localStorage.removeItem(LS_KEY); return }
    const d = await r.json()
    if (!(d.messages || []).length) return
    await openThread({ id: tid, title: (d.data && d.data.title) || '' })
  } catch (_) { /* 后端没起就等下次 */ }
}

async function loadMemory() {
  try {
    const r = await fetch('/api/ai/agent-memory')
    if (!r.ok) return
    const d = await r.json()
    memCount.value = d.count || 0
    const runs = d.runs || []
    const facts = d.facts || []
    memRuns.value = runs.slice(0, 6)
    memFacts.value = facts
    memLayouts.value = (d.layouts || []).slice(0, 4)
    const th = d.threads || {}
    memHint.value = `会话 ${th.total || 0} 个 · 消息 ${th.messages || 0} 条`
    memTip.value = '会话 ' + (th.total || 0) + ' 个 · ' +
      (facts.length ? '记下的事实 ' + facts.length + ' 条' : '还没记下事实') +
      (runs.length ? ' · 最近：' + runs[0].goal : '')
  } catch (_) { /* 忽略 */ }
}

function toggleMem() {
  showMem.value = !showMem.value
  if (showMem.value) loadMemory()
}

function shortVal(v) {
  if (!v) return ''
  if (typeof v === 'object') {
    return Object.entries(v).slice(0, 4)
      .map(([k, x]) => k + '=' + String(x).slice(0, 18)).join(' ')
  }
  return String(v).slice(0, 60)
}

/** 忘掉一条记忆（用户自己删，不需要二次确认 —— 可再记一次） */
async function forget(f) {
  try {
    await fetch('/api/ai/agent-forget', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: f.kind, key: f.key }),
    })
    memFacts.value = memFacts.value.filter((x) => !(x.kind === f.kind && x.key === f.key))
    memCount.value = Math.max(0, memCount.value - 1)
  } catch (_) { /* 忽略 */ }
}

function fillExample(t) { input.value = t; inputEl.value && inputEl.value.focus() }

/* ---------- 图片附件 ---------- */
function pickImages() {
  if (busy.value) return
  fileEl.value && fileEl.value.click()
}

function onFiles(e) {
  const fs = Array.from((e.target && e.target.files) || [])
  e.target.value = ''            // 同一个文件再选一次也要触发 change
  addFiles(fs)
}

/** 粘贴：剪贴板里有图就直接收（截图发给助手是最常用的路径） */
function onPaste(e) {
  const items = (e.clipboardData && e.clipboardData.items) || []
  const files = []
  for (const it of items) {
    if (it.kind === 'file' && /^image\//.test(it.type)) {
      const f = it.getAsFile()
      if (f) files.push(f)
    }
  }
  if (files.length) {
    e.preventDefault()
    addFiles(files)
  }
}

function onDrop(e) {
  dragging.value = false
  const fs = Array.from((e.dataTransfer && e.dataTransfer.files) || [])
  const pics = fs.filter((f) => /^image\//.test(f.type))
  const dc = fs.filter((f) => DOC_EXT_RE.test(f.name || ''))
  if (pics.length) addFiles(pics)
  if (dc.length) addDocs(dc)
}

async function addFiles(files) {
  const ok = (files || []).filter((f) => f && /^image\//.test(f.type)).slice(0, 6 - imgs.value.length)
  if (!ok.length) return
  uploading.value = true
  for (const f of ok) {
    try {
      const fd = new FormData()
      fd.append('file', f)
      const r = await fetch('/api/ai/agent-upload', { method: 'POST', body: fd })
      const d = await r.json().catch(() => null)
      if (!r.ok || !d || !d.ok) {
        pushToast((d && (d.detail || d.error)) || '这张图没传上去')
        continue
      }
      imgs.value.push({ url: d.url, w: d.w || 0, h: d.h || 0, name: d.name || '图片' })
    } catch (err) {
      pushToast('上传失败：' + ((err && err.message) || err))
    }
  }
  uploading.value = false
  scrollDown()
}

function removeImg(i) { imgs.value.splice(i, 1) }

/* ---------- 文档附件（第 82 批）---------- */
const DOC_EXT_RE = /\.(doc|docx|pdf|xls|xlsx|xlsm|ppt|pptx|txt|md|markdown|csv|tsv|json)$/i

function pickDocs() {
  if (busy.value) return
  docEl.value && docEl.value.click()
}

function onDocFiles(e) {
  const fs = Array.from((e.target && e.target.files) || [])
  e.target.value = ''
  addDocs(fs)
}

function fmtChars(n) {
  n = Number(n) || 0
  if (n >= 10000) return (n / 10000).toFixed(1) + '万字'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'k 字'
  return n + ' 字'
}

/** 文档上传即解析：服务端抽正文，前端只留纯文本（对话里当上下文） */
async function addDocs(files) {
  const ok = (files || []).filter((f) => f && DOC_EXT_RE.test(f.name))
    .slice(0, 3 - docs.value.length)
  if (!ok.length) return
  docLoading.value = true
  for (const f of ok) {
    try {
      const fd = new FormData()
      fd.append('file', f)
      const r = await fetch('/api/ai/agent-upload-doc', { method: 'POST', body: fd })
      const d = await r.json().catch(() => null)
      if (!r.ok || !d || !d.ok) {
        pushToast((d && (d.detail || d.error)) || '这份文档没读出来')
        continue
      }
      docs.value.push({ name: d.name || f.name, kind: d.kind, chars: d.chars || 0,
                        text: d.text || '', truncated: !!d.truncated,
                        via: d.source === 'vision' ? 'vision' : 'text',
                        ocrPages: d.ocr_pages || 0 })
    } catch (err) {
      pushToast('文档解析失败：' + ((err && err.message) || err))
    }
  }
  docLoading.value = false
  scrollDown()
}

function removeDoc(i) { docs.value.splice(i, 1) }

/** 轻提示：不引 naive-ui 的 message（面板在 App 外层，拿不到 provider） */
function pushToast(t) {
  toast.value = String(t || '')
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { toast.value = '' }, 2600)
}

/* ---------- 思考等级 ---------- */
function cycleEffort() {
  const i = EFFORT_ORDER.indexOf(effort.value)
  effort.value = EFFORT_ORDER[(i + 1) % EFFORT_ORDER.length]
  try { localStorage.setItem(LS_EFFORT, effort.value) } catch (_) { /* 隐私模式 */ }
}

function newChat() {
  if (busy.value) return
  messages.value = []
  threadId.value = ''
  threadTitle.value = ''
  input.value = ''
  article.value = ''
  imgs.value = []
  docs.value = []
  showHistory.value = false
  try { localStorage.removeItem(LS_KEY) } catch (_) { /* 忽略 */ }
}

function onKey(e) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    send()
  }
}
/* ---------- 语音输入（浏览器 SpeechRecognition） ----------
 * 只把识别结果写进输入框，不自动发送；用户说完可以自己改再发。
 * 浏览器不支持时按钮直接禁用并给出说明，绝不静默失败。
 */
const SpeechCtor = typeof window !== 'undefined'
  ? (window.SpeechRecognition || window.webkitSpeechRecognition) : null
const voiceSupported = ref(!!SpeechCtor)
const voiceOn = ref(false)
const voiceTranscript = ref('')
let recognizer = null
let voiceBase = ''
let voiceFinal = ''

function ensureRecognizer() {
  if (!SpeechCtor) return null
  if (recognizer) return recognizer
  const r = new SpeechCtor()
  r.continuous = true
  r.interimResults = true
  r.maxAlternatives = 1
  r.onerror = (e) => {
    const key = {
      'not-allowed': 'voice.permission', 'service-not-allowed': 'voice.permission',
      network: 'voice.network', 'no-speech': 'voice.noSpeech',
    }[e && e.error]
    if (key) pushToast(t(key))
    voiceOn.value = false
    voiceTranscript.value = ''
  }
  r.onresult = (e) => {
    let interim = ''
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const seg = e.results[i]
      const text = (seg[0] && seg[0].transcript) || ''
      if (seg.isFinal) {
        voiceFinal += (voiceFinal && !/[，。！？,.!?\s]$/.test(voiceFinal) ? ' ' : '') + text
      } else {
        interim += text
      }
    }
    voiceTranscript.value = interim
    const joiner = voiceBase && !/\s$/.test(voiceBase) ? ' ' : ''
    input.value = voiceBase + joiner + voiceFinal
    nextTick(autoGrow)
  }
  r.onend = () => {
    if (voiceOn.value) {
      voiceOn.value = false          // 非主动停止（超时/断网）也要收尾
      voiceTranscript.value = ''
    }
  }
  recognizer = r
  return r
}

function startVoice() {
  if (!SpeechCtor || voiceOn.value) return
  const r = ensureRecognizer()
  if (!r) return
  voiceBase = input.value
  voiceFinal = ''
  voiceTranscript.value = ''
  r.lang = isEn.value ? 'en-US' : 'zh-CN'
  try {
    r.start()
    voiceOn.value = true
    nextTick(() => { inputEl.value && inputEl.value.focus() })
  } catch (_) {
    pushToast(t('voice.failed'))
  }
}

function stopVoice() {
  if (recognizer && voiceOn.value) {
    try { recognizer.stop() } catch (_) { /* 忽略 */ }
  }
  voiceOn.value = false
  voiceTranscript.value = ''
}

function toggleVoice() { voiceOn.value ? stopVoice() : startVoice() }

/** 长文本自动增高：2–8 行随写随长，超过上限改为框内滚动 */
function autoGrow() {
  const el = inputEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = Math.min(el.scrollHeight, 168) + 'px'
  el.style.overflowY = el.scrollHeight > 168 ? 'auto' : 'hidden'
}

/* ---------- 发送 ---------- */
async function send() {
  if (voiceOn.value) stopVoice()
  const text = input.value.trim()
  const body = article.value.trim()
  const pics = imgs.value.map((x) => x.url)
  const dcs = docs.value.map((d) => ({ name: d.name, kind: d.kind, chars: d.chars,
                                       text: d.text, truncated: d.truncated }))
  if (busy.value || (!text && !body && !pics.length && !dcs.length)) return
  if (uploading.value || docLoading.value) { pushToast('附件还在处理，稍等一下再发'); return }

  messages.value.push({
    id: nextId(), role: 'user',
    text: text || (pics.length ? '（看这几张图）' : dcs.length ? '（看这份文档）' : '（见正文）'),
    article: body, images: pics,
    docs: dcs.map((d) => ({ name: d.name, chars: d.chars })),
  })
  messages.value.push({
    id: nextId(), role: 'assistant', events: [], answer: '', html: '', error: '',
    running: true, elapsed: 0, open: true, preview: false,
    copied: false, saved: false, hint: '', resumable: false, sessionId: '',
  })
  // 必须拿数组里的代理对象再改 —— 直接改 push 进去的原始对象，Vue 不会重渲染
  const m = messages.value[messages.value.length - 1]
  input.value = ''
  imgs.value = []
  docs.value = []
  // 发出去就把正文收起来，把屏幕让给对话（正文还在，再点"正文"能看见）
  showArticle.value = false
  autoGrow()
  scrollDown(true)

  const sid = makeSessionId()
  m.sessionId = sid
  // 会话 id：第一次发送就用本轮 sid 建会话，之后多轮一直复用同一个
  if (!threadId.value) threadId.value = sid
  const history = messages.value
    .filter((x) => x !== m)
    .slice(-8)
    .map((x) => ({ role: x.role, text: x.role === 'user' ? x.text : (x.answer || '') }))

  // 预算/轮次/温度都由后端按 effort 档位定（前端不再拍数字，避免两头不一致）
  await startRun(m, '/api/ai/agent-chat', {
    goal: text, article: body, images: pics, docs: dcs, effort: effort.value,
    session_id: sid, thread_id: threadId.value, history,
  }, sid)
}

/** 一次运行：轮询事件 + 发请求 + 回填结果。send 和 resume 共用。 */
async function startRun(m, url, body, sid) {
  busy.value = true
  m.running = true
  const t0 = Date.now()
  tickTimer = setInterval(() => { m.elapsed = Math.round((Date.now() - t0) / 1000) }, 1000)

  // 边跑边看：后端每条事件都落盘，这里轮询会话文件（1.2s，几乎不花钱）
  pollTimer = setInterval(async () => {
    try {
      const r = await fetch(`/api/ai/agent-session/${sid}`)
      if (!r.ok) return
      const d = await r.json()
      if (Array.isArray(d.events) && d.events.length) {
        m.events = d.events
        m.hint = hintOf(d.events)
        scrollDown()
      }
    } catch (_) { /* 会话文件还没写出来 */ }
  }, 1200)

  try {
    abortCtrl = new AbortController()
    const to = setTimeout(() => abortCtrl.abort(), 420000)
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: abortCtrl.signal,
    }).finally(() => clearTimeout(to))
    const data = await res.json().catch(() => null)
    if (!res.ok) throw new Error((data && (data.detail || data.error)) || `后端错误 ${res.status}`)
    if (!data) throw new Error('后端没有返回内容')
    if (data.ok === false) {
      m.error = data.error || '这次没跑完'
      m.resumable = !!data.resumable
      return
    }
    m.answer = data.answer || ''
    m.html = data.html || ''
    m.events = data.events && data.events.length ? data.events : m.events
    // 会话身份：后端返回的 thread_id 才是权威（首次发送时由它建会话）
    if (data.thread_id) {
      threadId.value = data.thread_id
      try { localStorage.setItem(LS_KEY, data.thread_id) } catch (_) { /* 忽略 */ }
      if (data.thread_title) threadTitle.value = data.thread_title
    }
    if (!m.answer && !m.html) m.error = '这次没有产出，换个说法再试'
    // 跑完自动折叠执行过程（步骤多时把屏幕让给结论），随时可点开
    if (stepCount(m) >= 3) m.open = false
  } catch (e) {
    if (e && e.name === 'AbortError') {
      m.error = '已停止（后台可能仍在跑，稍后可从历史里查看）'
      m.resumable = true
    } else {
      m.error = e.message || String(e)
    }
  } finally {
    clearInterval(pollTimer)
    clearInterval(tickTimer)
    m.running = false
    busy.value = false
    abortCtrl = null
    scrollDown()
    loadMemory()
  }
}

function hintOf(evs) {
  const last = evs[evs.length - 1] || {}
  if (last.kind === 'tool/call') return (isEn.value ? 'Running ' : '正在') + toolLabel(last.tool) + '…'
  if (last.kind === 'tool/result') return '结果回来了，继续判断'
  if (last.kind === 'agent/decide') return '决定下一步…'
  return '想想下一步该做什么…'
}

function stop() {
  if (abortCtrl) abortCtrl.abort()
}

function htmlSize(m) {
  const n = (m.html && m.html.length) || m.htmlChars || 0
  return n ? Math.round(n / 1000) + 'k 字符' : ''
}

/** 历史消息的成品只在磁盘上，点预览/复制时才拉（thread.json 不塞大文本） */
async function ensureHtml(m) {
  if (m.html) return true
  if (!threadId.value || m.htmlIdx === undefined || m.htmlIdx < 0) return false
  try {
    const r = await fetch(`/api/ai/agent-threads/${threadId.value}/html/${m.htmlIdx}`)
    if (!r.ok) return false
    const d = await r.json()
    if (d.html) { m.html = d.html; return true }
  } catch (_) { /* 忽略 */ }
  return false
}

async function togglePreview(m) {
  if (m.preview) { m.preview = false; return }
  if (!(await ensureHtml(m))) { m.error = '这一轮的成品文件已经不在了'; return }
  m.preview = true
  nextTick(() => scrollDown(true))
}

/** 从检查点续跑：复用同一个 session_id，接上 state.json。 */
async function resume(m) {
  if (!m.sessionId || busy.value) return
  messages.value.push({
    id: nextId(), role: 'assistant', events: [], answer: '', html: '', error: '',
    running: true, elapsed: 0, open: true, preview: false,
    copied: false, saved: false, hint: '从检查点继续…', resumable: false,
    sessionId: m.sessionId,
  })
  const nm = messages.value[messages.value.length - 1]
  m.resumable = false
  await startRun(nm, '/api/ai/agent-resume', {
    session_id: m.sessionId, budget: 1.0, turns: 8, thread_id: threadId.value,
  }, m.sessionId)
}

/* ---------- 历史回放 ---------- */
async function copyHtml(m) {
  if (!(await ensureHtml(m))) { m.error = '这一轮的成品文件已经不在了'; return }
  try {
    await navigator.clipboard.writeText(m.html)
    m.copied = true
    setTimeout(() => { m.copied = false }, 1500)
  } catch (_) { m.error = '复制失败：浏览器不允许写剪贴板' }
}

async function saveToLibrary(m) {
  if (!(await ensureHtml(m))) { m.error = '这一轮的成品文件已经不在了'; return }
  try {
    const r = await fetch('/api/ai/agent-save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: firstLine(m.answer) || 'AI 生成的推文', html: m.html }),
    })
    const d = await r.json().catch(() => null)
    if (r.ok && d && d.ok) {
      m.saved = true
    } else {
      m.error = (d && (d.error || d.detail)) || '存草稿失败'
    }
  } catch (e) {
    m.error = '存草稿失败：' + (e.message || e)
  }
}

function firstLine(s) {
  return (s || '').split('\n').map((x) => x.replace(/[*#·\s]/g, '')).filter(Boolean)[0]?.slice(0, 24)
}

// 面板是 v-if 挂载的（App.vue），关掉就整个卸载。
// 以前没有任何卸载清理：420s 的 agent-chat 请求和 1.2s 的轮询会一直跑，
// 结果写进已销毁的实例；重开面板只 restoreLast() 拉一次历史，看不到这轮结果。
onBeforeUnmount(() => {
  stopVoice()                       // 关面板时别让麦克风一直亮着
  try { if (abortCtrl) abortCtrl.abort() } catch (_) { /* 忽略 */ }
  clearInterval(pollTimer)
  clearInterval(tickTimer)
  clearTimeout(searchTimer)
  clearTimeout(toastTimer)
})

onMounted(() => {
  try {
    const e = localStorage.getItem(LS_EFFORT)
    if (e && EFFORT.value[e]) effort.value = e
  } catch (_) { /* 隐私模式 */ }
  loadMemory()
  // 刷新/重启后接上上次那个会话（消息在后端，浏览器只存了一个 id）
  restoreLast()
})
</script>

<style scoped>
.ac { position: relative; flex: 1; display: flex; flex-direction: column; min-height: 0; background: #fff; }

/* 工具条 */
.ac-bar { display: flex; align-items: center; gap: 6px; padding: 6px 10px; border-bottom: 1px solid #f0f0f0; overflow: hidden; }
.ac-bar-btn { display: inline-flex; align-items: center; gap: 4px; border: 1px solid #e6e8eb; background: #fff; color: #555; border-radius: 14px; padding: 3px 9px; font-size: 11.5px; cursor: pointer; flex: 0 0 auto; }
.ac-bar-btn:hover, .ac-bar-btn.on { border-color: #1a73e8; color: #1a73e8; background: #f4f8ff; }
.ac-badge { background: #1a73e8; color: #fff; border-radius: 8px; padding: 0 5px; font-size: 10px; line-height: 14px; }
.ac-grow { flex: 1; }
.ac-mem { font-size: 11px; color: #999; display: inline-flex; align-items: center; gap: 3px; flex: 0 0 auto; cursor: pointer; border: none; background: none; padding: 2px 4px; border-radius: 6px; }
.ac-mem:hover { background: #f2f5f9; color: #1a73e8; }
/* 纯文本 + ellipsis：inline-flex 里的文字不会被 text-overflow 截断（实测溢出压到"记忆"上） */
.ac-cur { font-size: 11px; color: #6b7280; flex: 0 1 auto; min-width: 0; max-width: 118px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 16px; }

/* 会话管理 */
.ac-history { max-height: 300px; overflow-y: auto; border-bottom: 1px solid #eee; background: #fcfcfd; padding: 6px; }
.ac-hist-tabs { display: flex; align-items: center; gap: 4px; padding: 0 2px 6px; position: sticky; top: 0; background: #fcfcfd; z-index: 2; border-bottom: 1px solid #eef0f3; }
.ac-hist-tab { border: none; background: none; color: #7b8797; font-size: 11.5px; padding: 3px 8px; border-radius: 12px; cursor: pointer; }
.ac-hist-tab span { color: #a2aab5; font-size: 10px; }
.ac-hist-tab.on { background: #eaf2ff; color: #1a73e8; font-weight: 600; }
.ac-hist-tab.on span { color: #1a73e8; }
.ac-hist-search { display: flex; gap: 6px; padding: 6px 2px; position: sticky; top: 28px; background: #fcfcfd; z-index: 1; }
.ac-hist-input { flex: 1; min-width: 0; border: 1px solid #e6e8eb; border-radius: 6px; padding: 4px 8px; font-size: 11.5px; outline: none; background: #fff; }
.ac-hist-input:focus { border-color: #1a73e8; }
.ac-hist-bulk { display: flex; align-items: center; gap: 6px; padding: 4px 2px 7px; border-bottom: 1px dashed #e6e8eb; font-size: 11px; color: #5a6675; }
.ac-hist-check { display: inline-flex; align-items: center; gap: 3px; cursor: pointer; }
.ac-hist-check input { accent-color: #1a73e8; }
.ac-mini.on { border-color: #1a73e8; color: #1a73e8; background: #f2f7ff; }
.ac-mini.danger { color: #c0392b; border-color: #f0c9c4; }
.ac-mini:disabled { opacity: .45; cursor: not-allowed; }
.ac-hist-group { font-size: 10.5px; color: #98a2b0; padding: 7px 6px 3px; letter-spacing: .03em; }
.ac-hist-group span { color: #b9c0ca; }
.ac-hist-item { display: flex; align-items: center; gap: 4px; padding: 5px 6px; border-radius: 6px; }
.ac-hist-item:hover { background: #f0f5ff; }
.ac-hist-item.cur { background: #eef4ff; box-shadow: inset 2px 0 0 #1a73e8; }
.ac-hist-item.sel { background: #f5f8ff; }
.ac-hist-main { flex: 1; min-width: 0; text-align: left; border: none; background: none; padding: 0; cursor: pointer; display: flex; flex-direction: column; gap: 2px; }
.ac-hist-tools { display: flex; gap: 1px; opacity: 0; transition: opacity .15s; }
.ac-hist-item:hover .ac-hist-tools, .ac-hist-item.cur .ac-hist-tools { opacity: 1; }
.ac-hist-act { border: none; background: none; color: #9aa3af; cursor: pointer; font-size: 12px; padding: 2px 3px; border-radius: 4px; line-height: 1; display: inline-flex; }
.ac-hist-act:hover { background: #e6eefc; color: #1a73e8; }
.ac-hist-act.pin { color: #d08a00; }
.ac-hist-act.del:hover { background: #fdecec; color: #d93025; }
.ac-hist-warn { font-size: 10.5px; color: #a08a5a; padding: 7px 6px 2px; }
.ac-rename { display: flex; gap: 6px; padding: 6px 10px; border-bottom: 1px solid #eee; background: #fafbfc; }
.ac-hist-goal { font-size: 12px; color: #333; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ac-hist-meta { font-size: 10.5px; color: #999; }
.ac-empty-line { font-size: 12px; color: #999; padding: 8px; }

/* 记忆面板 */
.ac-mem-panel { max-height: 300px; overflow-y: auto; border-bottom: 1px solid #eee; background: #fbfcfe; padding: 8px 10px; }
.ac-mem-head { display: flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 600; color: #1f2329; margin-bottom: 4px; }
.ac-mem-sec { font-size: 10.5px; color: #8a93a0; margin: 8px 0 3px; letter-spacing: .3px; }
.ac-mem-row { display: flex; align-items: center; gap: 5px; padding: 3px 2px; font-size: 11.5px; color: #333; }
.ac-mem-tag { flex: 0 0 auto; font-size: 10px; color: #2c66c4; background: #eef4ff; border-radius: 4px; padding: 0 4px; line-height: 15px; }
.ac-mem-text { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* 消息流 */
.ac-stream { flex: 1; overflow-y: auto; padding: 10px; display: flex; flex-direction: column; gap: 10px; min-height: 0; }
.ac-hello { padding: 12px 4px 6px; display: flex; flex-direction: column; gap: 8px; }
.ac-hello-title { font-size: 16px; font-weight: 700; color: #1f2329; letter-spacing: .2px; }
.ac-hello-sub { font-size: 12.5px; color: #8a93a0; line-height: 1.65; }
/* 能力卡：两列，比一串示例句更能说明"它能干什么" */
.ac-caps { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 4px 0 2px; }
.ac-cap { display: grid; grid-template-columns: 16px 1fr; grid-template-rows: auto auto; column-gap: 7px; align-items: center; text-align: left; border: 1px solid #e6ecf5; background: linear-gradient(180deg, #fbfdff, #f6f9fe); border-radius: 10px; padding: 9px 10px; cursor: pointer; transition: border-color .15s, box-shadow .15s, transform .15s; }
.ac-cap:hover { border-color: #b9cff0; box-shadow: 0 3px 10px rgba(38, 84, 150, .08); transform: translateY(-1px); }
.ac-cap-ic { grid-row: 1 / span 2; color: #3f7ad1; }
.ac-cap-t { font-size: 12.5px; font-weight: 600; color: #2b3340; }
.ac-cap-d { font-size: 11px; color: #8a93a0; line-height: 1.45; }
.ac-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 2px; }
.ac-chip { align-self: flex-start; border: 1px dashed #cdd8e8; background: #f7faff; color: #2c66c4; border-radius: 14px; padding: 4px 10px; font-size: 11.5px; cursor: pointer; }
.ac-chip:hover { background: #eef5ff; border-style: solid; }

.ac-msg { display: flex; flex-direction: column; }
.ac-msg.is-user { align-items: flex-end; }
.ac-user { max-width: 86%; }
.ac-user-text { background: #eaf2ff; color: #17324f; border-radius: 12px 12px 4px 12px; padding: 7px 10px; font-size: 12.5px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; }
.ac-user-attach { margin-top: 3px; font-size: 10.5px; color: #8a93a0; display: flex; align-items: center; gap: 3px; justify-content: flex-end; }

.ac-assistant { width: 100%; display: flex; flex-direction: column; gap: 6px; }

/* 执行过程 */
.ac-steps { border: 1px solid #eef0f3; border-radius: 9px; background: #fbfbfc; overflow: hidden; }
.ac-steps-head { display: flex; align-items: center; gap: 5px; width: 100%; border: none; background: none; padding: 5px 8px; cursor: pointer; color: #6b7280; font-size: 11.5px; }
.ac-steps-head:hover { background: #f5f7fa; }
.ac-steps-title { color: #4b5563; }
.ac-live { display: inline-flex; align-items: center; gap: 4px; color: #1a73e8; font-variant-numeric: tabular-nums; }
.ac-steps-body { padding: 2px 8px 7px 12px; display: flex; flex-direction: column; gap: 3px; border-top: 1px dashed #eef0f3; }
.ac-step { display: flex; align-items: center; gap: 5px; font-size: 11.5px; color: #4b5563; line-height: 1.5; }
.ac-step-mark { flex: 0 0 10px; font-size: 10.5px; color: #b6bcc6; text-align: center; }
.ac-step.st-ok .ac-step-mark { color: #22a06b; }
.ac-step.st-fail .ac-step-mark { color: #c0392b; }
.ac-step.st-warn .ac-step-mark { color: #b07a12; }
.ac-step-ic { color: #8b95a5; flex: 0 0 12px; }
.ac-step-name { flex: 0 0 auto; }
.ac-step-arg { color: #a2a9b4; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 150px; }
.ac-step-ms { margin-left: auto; color: #b3b9c2; font-variant-numeric: tabular-nums; font-size: 10.5px; }
.ac-step-run { margin-left: auto; color: #1a73e8; }
.ac-step.st-ok .ac-step-ic { color: #22a06b; }
.ac-step.st-fail .ac-step-ic, .ac-step.st-fail .ac-step-name { color: #c0392b; }
.ac-step.st-warn .ac-step-name { color: #b07a12; }

/* 回答 */
.ac-answer { white-space: pre-wrap; font-size: 12.5px; line-height: 1.75; color: #222; padding: 1px 2px; word-break: break-word; }
.ac-answer b { font-weight: 600; color: #17324f; }
.ac-answer code { background: #f1f3f6; padding: 0 4px; border-radius: 4px; font-size: 11.5px; }
.ac-thinking { display: flex; align-items: center; gap: 6px; font-size: 12px; color: #8b95a5; padding: 2px; }
.ac-dot { width: 5px; height: 5px; border-radius: 50%; background: #1a73e8; display: inline-block; animation: ac-blink 1s infinite; }
@keyframes ac-blink { 0%, 100% { opacity: .25 } 50% { opacity: 1 } }
.ac-error { font-size: 12px; color: #c0392b; background: #fdf3f2; border: 1px solid #f3d6d1; border-radius: 8px; padding: 6px 9px; line-height: 1.55; }
.ac-resume { align-self: flex-start; display: inline-flex; align-items: center; gap: 4px; border: 1px solid #d6e2f5; background: #f6faff; color: #1a73e8; border-radius: 14px; padding: 4px 10px; font-size: 11.5px; cursor: pointer; }

/* 成品卡 */
.ac-artifact { border: 1px solid #e6ebf2; border-radius: 9px; overflow: hidden; }
.ac-artifact-head { display: flex; align-items: center; gap: 6px; padding: 6px 8px; background: #f9fbff; font-size: 11.5px; color: #33475f; }
.ac-artifact-title { font-weight: 600; }
.ac-dim { color: #99a3b0; font-size: 10.5px; }
.ac-mini { border: 1px solid #dfe6ef; background: #fff; color: #40546c; border-radius: 10px; padding: 1px 8px; font-size: 11px; cursor: pointer; }
.ac-mini:hover { border-color: #1a73e8; color: #1a73e8; }
.ac-preview-wrap { border-top: 1px solid #eef0f3; background: #EDEDED; height: 300px; overflow: hidden; }
.ac-preview-scale { width: 640px; height: 484px; transform: scale(0.62); transform-origin: top left; }
.ac-preview { width: 640px; height: 484px; border: 0; display: block; background: #EDEDED; }

/* 输入区 */
.ac-composer { border-top: 1px solid #eef0f3; padding: 8px 10px 10px; display: flex; flex-direction: column; gap: 6px; background: #fff; }
.ac-text { width: 100%; box-sizing: border-box; min-height: 54px; max-height: 168px; overflow-y: auto; border: 1px solid #dfe3e8; border-radius: 9px; padding: 9px 10px; font-size: 13px; line-height: 1.6; font-family: inherit; resize: none; outline: none; color: #222; }
.ac-text:focus { border-color: #1a73e8; box-shadow: 0 0 0 2px rgba(26, 115, 232, .12); }
.ac-text--voice, .ac-text--voice:focus { border-color: #d93025; box-shadow: 0 0 0 2px rgba(217, 48, 37, .1); }
.ac-article { background: #fafafa; min-height: 80px; }
.ac-voice { display: flex; align-items: center; gap: 7px; padding: 5px 9px; border: 1px solid #f3c6c2; border-radius: 9px; background: #fff6f5; color: #a3271f; font-size: 11.5px; }
.ac-voice-dot { width: 7px; height: 7px; border-radius: 50%; background: #d93025; flex: none; animation: ac-pulse 1s ease-in-out infinite; }
.ac-voice-text { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ac-voice-end { border: none; background: #d93025; color: #fff; border-radius: 10px; padding: 2px 9px; font-size: 11px; cursor: pointer; flex: none; }
@keyframes ac-pulse { 0%, 100% { opacity: 1; } 50% { opacity: .25; } }
.ac-composer-bar { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; row-gap: 5px; }
.ac-attach { display: inline-flex; align-items: center; gap: 4px; border: 1px solid #e6e8eb; background: #fff; color: #666; border-radius: 14px; padding: 3px 9px; font-size: 11.5px; cursor: pointer; }
.ac-attach.on { border-color: #1a73e8; color: #1a73e8; background: #f4f8ff; }
/* 必须排在 .ac-attach.on 后面：同为两级选择器，后写的赢 */
.ac-mic.on { border-color: #d93025; color: #d93025; background: #fff6f5; }
.ac-mic:disabled { opacity: .5; cursor: not-allowed; }
.ac-send { display: inline-flex; align-items: center; gap: 4px; border: none; border-radius: 15px; padding: 5px 14px; background: #1a73e8; color: #fff; font-size: 12px; cursor: pointer; }
.ac-send:disabled { background: #c3d4ef; cursor: not-allowed; }
/* 图片附件 */
.ac-imgs { display: flex; gap: 6px; flex-wrap: wrap; padding: 2px 0; }
/* 文档附件 */
.ac-docs { display: flex; gap: 6px; flex-wrap: wrap; padding: 2px 0; }
.ac-doc-chip { display: inline-flex; align-items: center; gap: 5px; max-width: 100%; font-size: 11.5px; color: #2f4058; background: #f3f7fd; border: 1px solid #dfe9f7; border-radius: 7px; padding: 3px 5px 3px 7px; }
.ac-doc-chip.loading { color: #7a8698; }
.ac-doc-ocr { font-size: 10px; color: #8a5a00; background: #fff4d6; border-radius: 4px; padding: 0 4px; flex: 0 0 auto; }
.ac-doc-name { max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ac-doc-meta { color: #8a93a0; font-size: 10.5px; flex: 0 0 auto; }
.ac-doc-x { border: none; background: none; color: #98a1ad; cursor: pointer; font-size: 12px; padding: 0 2px; line-height: 1; }
.ac-doc-x:hover { color: #d93025; }
.ac-img-chip { position: relative; width: 46px; height: 46px; border-radius: 7px; overflow: hidden; border: 1px solid #e2e7ee; background: #f6f8fb; }
.ac-img-chip img { width: 100%; height: 100%; object-fit: cover; display: block; }
.ac-img-x { position: absolute; top: 0; right: 0; width: 15px; height: 15px; border: none; border-radius: 0 0 0 6px; background: rgba(20, 28, 40, .62); color: #fff; font-size: 11px; line-height: 15px; padding: 0; cursor: pointer; }
.ac-img-loading { display: flex; align-items: center; justify-content: center; }
.ac-file { display: none; }
.ac-drop { border-color: #1a73e8 !important; background: #f4f8ff; }
.ac-effort { border: 1px solid #e6e8eb; background: #fff; color: #6b7280; border-radius: 12px; padding: 2px 8px; font-size: 11px; cursor: pointer; flex: 0 0 auto; }
.ac-effort:hover { border-color: #1a73e8; color: #1a73e8; background: #f4f8ff; }
/* 用户气泡里的图 */
.ac-user-imgs { display: flex; gap: 4px; justify-content: flex-end; margin-bottom: 3px; flex-wrap: wrap; }
.ac-user-img { width: 58px; height: 58px; object-fit: cover; border-radius: 8px; border: 1px solid #dbe6f6; background: #fff; }
.ac-toast { position: absolute; left: 50%; bottom: 96px; transform: translateX(-50%); background: rgba(28, 34, 44, .9); color: #fff; font-size: 12px; line-height: 1.5; padding: 5px 12px; border-radius: 8px; max-width: 86%; text-align: center; z-index: 6; pointer-events: none; }
.ac-stop { display: inline-flex; align-items: center; gap: 6px; border: 1px solid #f0c9c4; border-radius: 15px; padding: 4px 12px; background: #fff6f5; color: #c0392b; font-size: 12px; cursor: pointer; }
.ac-stop-ic { width: 8px; height: 8px; background: #c0392b; border-radius: 2px; }
</style>
