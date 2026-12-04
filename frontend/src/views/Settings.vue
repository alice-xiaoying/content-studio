<template>
  <div class="settings-page">
    <h2 class="settings-title">{{ t('settings.title') }}</h2>

    <n-alert type="info" :show-icon="false" class="settings-hint" v-html="t('settings.introHtml')" />

    <!-- 界面语言（第 101 批）：放在页签之上，切完立刻能看出导航栏变了 -->
    <n-card size="small" class="settings-lang">
      <div class="settings-lang-row">
        <span class="settings-lang-t">{{ t('lang.title') }}</span>
        <n-space :size="8">
          <button v-for="l in LOCALE_LIST" :key="l.id" class="lang-opt"
                  :class="{ on: locale === l.id }" @click="pickLocale(l)">
            {{ l.id === 'zh' ? t('lang.zh') : t('lang.en') }}
          </button>
        </n-space>
        <span style="flex: 1;" />
        <span class="settings-lang-note">{{ locale === 'en' ? 'English' : '简体中文' }}</span>
      </div>
      <div class="settings-lang-desc">{{ t('lang.desc') }}</div>
    </n-card>

    <!-- 页签 5 个：不再横向溢出（原先 8 个 tab 在窄窗口下会被裁掉且没有滚动提示） -->
    <n-tabs v-model:value="tab" type="line" animated>
      <n-tab-pane name="models" :tab="t('settings.tab.models')">
        <AiModelPanel />
      </n-tab-pane>

      <n-tab-pane name="image" :tab="t('settings.tab.image')">
        <n-card title="生图方式" size="small" style="margin-bottom: 14px;">
          <n-space align="center">
            <n-switch v-model:value="sfEnabled" :loading="switching" @update:value="saveSfEnabled" />
            <span>启用云端生图（硅基流动 Qwen 系列）。关闭后仅用本地 ComfyUI。</span>
          </n-space>
          <n-text depth="3" style="font-size: 12px;">
            当前：本地 ComfyUI 可用时会优先本地；本地未启动/无模型时才走云端。
          </n-text>
        </n-card>

        <n-card title="ComfyUI 本地模型" size="small" style="margin-bottom: 14px;">
          <n-space vertical>
            <n-alert v-if="comfyDir" type="success" :show-icon="false" style="font-size: 12px;">
              状态：{{ comfyStatus }} ｜ 目录：{{ comfyDir }}
            </n-alert>
            <n-alert v-else type="warning" :show-icon="false" style="font-size: 12px;">
              未检测到 ComfyUI（{{ comfyStatus }}）。本地生图需安装 ComfyUI 插件并下载模型；
              未安装时请使用「云端生图」。
            </n-alert>
            <div style="display:flex; align-items:center; gap:10px;">
              <span style="font-weight:bold; white-space:nowrap;">默认 checkpoint：</span>
              <n-select v-model:value="defaultCkpt" :options="ckptOptions" placeholder="自动选择（按目录顺序）" style="flex:1" clearable filterable />
              <n-button size="small" @click="saveCkpt" type="primary" :loading="savingCkpt">保存</n-button>
              <n-button size="small" @click="loadComfy" :loading="loadingComfy">刷新</n-button>
            </div>
            <n-text depth="3" style="font-size: 12px;">
              模型放 <code>plugins/ComfyUI/models/checkpoints/</code>（或根目录 ComfyUI/…），
              保存后文生图/图生图未指定模型时将优先使用它。
            </n-text>
          </n-space>
        </n-card>
        <ModelPathsPanel />
      </n-tab-pane>

      <n-tab-pane name="feel" :tab="t('settings.tab.feel')">
        <FeelPanel />
      </n-tab-pane>

      <n-tab-pane name="agent" :tab="t('settings.tab.agent')">
        <AgentPanel />
      </n-tab-pane>

      <n-tab-pane name="update" :tab="t('settings.tab.update')">
        <n-card title="版本与更新" size="small" style="margin-bottom: 14px;">
          <div style="display:flex; align-items:center; gap:12px; flex-wrap:wrap;">
            <div>
              当前版本：<b>{{ currentVersion || '—' }}</b>
              <span v-if="updateInfo.channel" style="color:#999; margin-left:6px;">（{{ updateInfo.channel }} 渠道）</span>
            </div>
            <n-button size="small" type="primary" :loading="checking" @click="checkUpdate">检查更新</n-button>
            <n-tag v-if="updateInfo.source === 'none'" type="default" size="small">未配置更新源</n-tag>
            <n-tag v-else-if="updateInfo.source === 'placeholder' || updateInfo.demo" type="default" size="small">演示清单（未配置发布源）</n-tag>
            <n-tag v-else-if="!updateInfo.has_update" type="success" size="small">已是最新</n-tag>
            <n-tag v-else type="warning" size="small">有新版本</n-tag>
          </div>

          <n-alert v-if="updateError" type="error" :show-icon="false" style="margin-top:12px; font-size:12px;">
            {{ updateError }}
          </n-alert>

          <!-- 演示清单：诚实说明，绝不谎报"发现新版本"（否则用户点下载必然失败） -->
          <n-alert v-else-if="updateInfo.demo" type="default" :show-icon="false" style="margin-top:12px; font-size:12px;">
            <div style="font-weight:bold; margin-bottom:4px;">未配置正式发布源</div>
            本地清单是演示数据（版本 {{ updateInfo.latest }}，当前 {{ updateInfo.current }}），下载地址是占位域名，
            所以这里<b>不提供</b>在线升级。正式发版后由发布清单提供真实下载地址即可用。
          </n-alert>

          <n-alert v-else-if="updateInfo.has_update" type="warning" :show-icon="false" style="margin-top:12px;">
            <div style="font-weight:bold; margin-bottom:6px;">
              发现新版本 {{ updateInfo.latest }}（当前 {{ updateInfo.current }}）
            </div>
            <ul style="margin:0; padding-left:18px; line-height:1.7;">
              <li v-for="(n, i) in updateInfo.notes" :key="i">{{ n }}</li>
            </ul>
            <div v-if="updateInfo.published_at" style="margin-top:6px; color:#888;">发布于 {{ updateInfo.published_at }}</div>
            <div style="margin-top:10px; display:flex; gap:10px; flex-wrap:wrap;">
              <n-button v-if="updateInfo.download_url" type="primary" size="small"
                        :loading="downloading" :disabled="updateStatus.state === 'downloaded'"
                        @click="downloadUpdate">
                {{ updateStatus.state === 'downloaded' ? '升级包已就绪' : '下载升级包' }}
              </n-button>
              <n-button v-if="updateStatus.state === 'downloaded'" type="error" size="small"
                        :loading="applying" @click="applyUpdate">立即升级（自动备份，可回滚）</n-button>
              <n-button v-if="updateInfo.homepage" size="small" @click="openUrl(updateInfo.homepage)">查看详情</n-button>
            </div>
            <div style="margin-top:8px; color:#999; font-size:12px;">
              升级流程：下载并校验 sha256 → 杀旧进程 → 备份程序文件 → 原子替换 → 原样重启；任一步失败自动回滚。数据目录（文章 / 图片 / 设置）不参与升级，绝不丢失。
            </div>
          </n-alert>

          <n-alert v-else-if="checked && updateInfo.source !== 'none' && !updateInfo.demo" type="success" :show-icon="false" style="margin-top:12px; font-size:12px;">
            已是最新版本（{{ updateInfo.current }}）。
          </n-alert>

          <div v-if="updateStatus.state !== 'idle'" style="margin-top:12px; display:flex; align-items:center; gap:8px; font-size:12px;">
            <n-tag size="small" :type="updateStatus.state === 'error' ? 'error' : (updateStatus.state === 'applied' || updateStatus.state === 'downloaded' || updateStatus.state === 'rolled_back' ? 'success' : 'warning')">
              {{ { idle: '空闲', downloading: '下载中', verifying: '校验中', downloaded: '待升级', applying: '升级中', applied: '已升级', rolling_back: '回滚中', rolled_back: '已回滚', error: '失败' }[updateStatus.state] || updateStatus.state }}
            </n-tag>
            <span style="color:#666;">{{ updateStatus.message }}</span>
            <n-button v-if="updateStatus.state === 'applied'" size="tiny" :loading="rollingBack" @click="rollbackUpdate">回滚到升级前</n-button>
          </div>
        </n-card>

        <n-card title="内置 ComfyUI 更新（内核 / 受管插件）" size="small">
          <div style="display:flex; align-items:center; gap:12px; flex-wrap:wrap;">
            <div>
              当前内核：<b>{{ comfyUpdateInfo.current || '—' }}</b>
              <span style="color:#999; margin-left:6px;">清单收录插件 {{ comfyUpdateInfo.plugins.length }} 个</span>
            </div>
            <n-button size="small" :loading="checkingComfy" @click="checkComfyUpdate">检查 ComfyUI 更新</n-button>
            <n-tag v-if="comfyUpdateInfo.source === 'none'" type="default" size="small">未配置 ComfyUI 更新源</n-tag>
            <n-tag v-else-if="comfyUpdateInfo.source === 'placeholder' || comfyUpdateInfo.demo" type="default" size="small">演示清单（未配置发布源）</n-tag>
            <n-tag v-else-if="!comfyUpdateInfo.has_update" type="success" size="small">已是最新</n-tag>
            <n-tag v-else type="warning" size="small">有新版本</n-tag>
          </div>

          <!-- 演示清单：说明为什么不能点升级（包地址是 example.com 占位） -->
          <n-alert v-if="comfyUpdateInfo.demo" type="default" :show-icon="false" style="margin-top:12px; font-size:12px;">
            <div style="font-weight:bold; margin-bottom:4px;">未配置 ComfyUI 正式发布源</div>
            清单里内核版本是 {{ comfyUpdateInfo.latest }}（当前 {{ comfyUpdateInfo.current }}），但
            {{ comfyUpdateInfo.demo_reason || '下载地址不可用' }}，因此不提供在线升级。
            <span v-if="comfyUpdateInfo.git_ref_demo">清单里的「锁定 ref」也是演示占位，真实发版必须是经联测的 commit SHA。</span>
            离线升级可用启动器整包替换（见 `model_download_guide.md`）。
          </n-alert>

          <n-alert v-if="comfyUpdateInfo.has_update" type="warning" :show-icon="false" style="margin-top:12px;">
            <div style="font-weight:bold; margin-bottom:6px;">
              内核可升级 {{ comfyUpdateInfo.current }} → {{ comfyUpdateInfo.latest }}
            </div>
            <ul style="margin:0; padding-left:18px; line-height:1.7;">
              <li v-for="(n, i) in comfyUpdateInfo.notes" :key="i">{{ n }}</li>
            </ul>
            <div v-if="comfyUpdateInfo.git_ref" style="margin-top:6px; color:#888; font-size:12px;">
              锁定 ref：{{ comfyUpdateInfo.git_ref }}（经联测；来源 {{ comfyUpdateInfo.git_remote }}）
            </div>

            <div v-for="item in comfyPackEntries()" :key="item.pack"
                 style="margin-top:10px; padding-top:10px; border-top:1px dashed #e8e8e8; display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
              <n-tag size="small" :bordered="false">{{ item.pack }}</n-tag>
              <span style="font-size:12px; color:#666;">
                {{ item.pack === 'comfy-core' ? `${comfyUpdateInfo.current} → ${item.version}` : `受管插件集 v${item.version}` }}
              </span>
              <n-button size="tiny" type="primary"
                        :loading="comfyDownloading === item.pack"
                        :disabled="comfyUpStatus.state === 'downloaded' && comfyUpStatus.pack === item.pack"
                        @click="downloadComfyPack(item)">
                {{ comfyUpStatus.state === 'downloaded' && comfyUpStatus.pack === item.pack ? '已就绪' : '下载' }}
              </n-button>
              <n-button v-if="comfyUpStatus.state === 'downloaded' && comfyUpStatus.pack === item.pack"
                        size="tiny" type="error"
                        :loading="comfyApplying === item.pack"
                        @click="applyComfyPack(item.pack)">立即升级</n-button>
            </div>

            <div style="margin-top:10px; display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
              <n-button v-if="comfyUpdateInfo.requirements_changed" size="small"
                        :loading="comfyReinstalling" @click="reinstallComfyReqs">重装 Python 依赖</n-button>
              <span style="color:#999; font-size:12px;">
                升级会重启 ComfyUI（生图暂停约 1 分钟）；只替换受管条目，output / input / user / 模型路由 / 用户自装插件绝不碰，失败自动回滚。
              </span>
            </div>
          </n-alert>

          <div v-if="comfyUpStatus.state !== 'idle'" style="margin-top:12px; display:flex; align-items:center; gap:8px; font-size:12px;">
            <n-tag size="small" :type="comfyUpStatus.state === 'error' ? 'error' : (comfyUpStatus.state === 'applied' || comfyUpStatus.state === 'downloaded' || comfyUpStatus.state === 'rolled_back' ? 'success' : 'warning')">
              {{ { idle: '空闲', downloading: '下载中', verifying: '校验中', downloaded: '待升级', applying: '升级中', installing: '重装依赖中', applied: '已升级', rolling_back: '回滚中', rolled_back: '已回滚', error: '失败' }[comfyUpStatus.state] || comfyUpStatus.state }}
            </n-tag>
            <span style="color:#666;">{{ comfyUpStatus.message }}</span>
            <n-button v-if="comfyUpStatus.state === 'applied'" size="tiny" :loading="comfyRollingBack" @click="rollbackComfy">回滚到升级前</n-button>
          </div>

          <n-alert v-else-if="comfyChecked && comfyUpdateInfo.source !== 'none'" type="success" :show-icon="false" style="margin-top:12px; font-size:12px;">
            内置 ComfyUI 已是最新（{{ comfyUpdateInfo.current }}）。
          </n-alert>
        </n-card>

        <n-card title="数据备份与恢复（换电脑 / 重装不丢数据）" size="small" style="margin-top:14px;">
          <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
            <n-checkbox v-model:checked="backupWithUploads">包含图片（uploads，可能很大）</n-checkbox>
            <n-button size="small" type="primary" :loading="backingUp" @click="createBackup">创建备份</n-button>
            <n-button size="small" :loading="loadingBackups" @click="loadBackupList">刷新列表</n-button>
          </div>
          <n-text depth="3" style="font-size:12px; display:block; margin-top:6px;">
            备份内容：文章数据库 + 界面偏好 / 组件库 / AI 工作流 / 公众号凭证（user_settings.json）+ AI 学习库，可选带上图片。
            备份文件存在本机 <code>data/backups/</code>，也可下载到别处保管；升级流程两个域都不碰 data/。
          </n-text>

          <div v-if="backupFiles.length" style="margin-top:10px;">
            <div v-for="f in backupFiles" :key="f.name"
                 style="display:flex; align-items:center; gap:10px; padding:5px 0; font-size:12px; border-bottom:1px dashed #f0f0f0;">
              <span style="flex:1; word-break:break-all;">{{ f.name }}</span>
              <span style="color:#999; white-space:nowrap;">{{ (f.size / 1024 / 1024).toFixed(1) }} MB</span>
              <span style="color:#999; white-space:nowrap;">{{ f.mtime }}</span>
              <n-button size="tiny" @click="downloadBackup(f.name)">下载</n-button>
            </div>
          </div>

          <div style="margin-top:14px; padding-top:10px; border-top:1px solid #f0f0f0;">
            <div style="font-size:13px; font-weight:bold; margin-bottom:6px;">从备份恢复</div>
            <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap;">
              <input type="file" accept=".zip" @change="onRestoreFile" style="font-size:12px; max-width:340px;" />
              <n-button size="small" type="error" :loading="restoring" :disabled="!restoreFile" @click="doRestore">恢复</n-button>
            </div>
            <n-text depth="3" style="font-size:12px; display:block; margin-top:6px;">
              恢复前会先把当前数据打成安全备份（备份包含图片时，安全备份也含图片——这是唯一的后悔药）；
              随后数据库与设置被备份内容替换，建议重启应用。备份不含图片时不会动你现有的图片。
            </n-text>
          </div>
        </n-card>
      </n-tab-pane>

    </n-tabs>

    <n-card title="关于" size="small" style="margin-top: 16px;">
      <div style="color:#666; line-height:1.8;">
        <div>Content Studio 公众号内容生产系统</div>
        <div>AI 模型与 Key 配置存于 <code>data/settings.json</code>（混淆存储，仅本机可见；界面偏好与组件库等在 <code>data/user_settings.json</code>，可一键备份）</div>
        <div>图片编辑/放大/重绘/去水印 = 本地 ComfyUI；写作与云端生图 = 你配置的模型</div>
        <div>本地语言模型（Ollama / LM Studio / llama.cpp / vLLM）可直接填本机地址接入，无需 Key</div>
      </div>
    </n-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useMessage } from 'naive-ui'
// naive-ui 已在 main.js 里 app.use(naive) 全局注册（所有视图都不逐个 import 组件），
// 这里原来还把 12 个组件 import 了一遍却一个都没用到 —— 删掉，别再有人以为要手动注册。
import AiModelPanel from '../components/settings/AiModelPanel.vue'
import ModelPathsPanel from '../components/settings/ModelPathsPanel.vue'
import FeelPanel from '../components/settings/FeelPanel.vue'
import AgentPanel from '../components/settings/AgentPanel.vue'
import { t, locale, setLocale, LOCALE_LIST } from '../i18n'

const message = useMessage()
const route = useRoute()

/** 切换界面语言：只改全局 locale，各页面自己响应（不刷新页面）。 */
function pickLocale(l) {
  setLocale(l.id)
  message.success(t('lang.saved', { name: l.id === 'zh' ? t('lang.zh') : t('lang.en') }))
}
// 深链支持：/settings?tab=models|image|feel|update
// 「去设置」按钮（AiBindingHint）靠这个直接落到 AI 模型页签，不再要用户自己找。
const TABS = ['models', 'image', 'feel', 'agent', 'update']
const tab = ref(TABS.includes(String(route.query.tab)) ? String(route.query.tab) : 'models')

// 云端生图开关（settings.json siliconflow_enabled，后端真正消费）
const sfEnabled = ref(true)
const switching = ref(false)

// ComfyUI
const comfyStatus = ref('')
const comfyDir = ref('')
const defaultCkpt = ref('')
const ckptOptions = ref([])
const loadingComfy = ref(false)
const savingCkpt = ref(false)

// 更新检测（② 应用自身升级链路 第一步：检测 + 通知，不做下载/替换）
const currentVersion = ref('')
const checking = ref(false)
const checked = ref(false)
const updateInfo = ref({ source: 'none', current: '', latest: '', has_update: false, notes: [], channel: '' })
const updateError = ref('')

async function checkUpdate() {
  checking.value = true
  updateError.value = ''
  // 两个请求**分开容忍**：以前 Promise.all 一起 await，`/api/version` 抖一下就把
  // 「检查更新」整个判失败 —— 用户看到"检查更新失败：网络错误"，其实更新清单早拿到了。
  try {
    const vr = await fetch('/api/version')
    const vd = await vr.json()
    currentVersion.value = vd.version || ''
  } catch (e) { /* 版本号拿不到不影响下面的更新判定 */ }
  try {
    const ur = await fetch('/api/check_update')
    if (!ur.ok) throw new Error(`HTTP ${ur.status}`)
    const ud = await ur.json()
    updateInfo.value = {
      source: 'none', current: '', latest: '', has_update: false, notes: [], channel: '', ...ud
    }
    checked.value = true
  } catch (e) {
    updateError.value = '检查更新失败：' + (e && e.message ? e.message : '网络错误')
  } finally {
    checking.value = false
  }
}

function openUrl(u) {
  if (u) window.open(u, '_blank', 'noopener')
}

// 内置 ComfyUI 更新检测（② 域 B，移植绘世「频道清单 + 锁定 git ref」模型）
const comfyUpdateInfo = ref({ source: 'none', current: '', latest: '', has_update: false, notes: [], channel: '', git_remote: '', git_ref: '', plugins: [] })
const checkingComfy = ref(false)
const comfyChecked = ref(false)

async function checkComfyUpdate() {
  checkingComfy.value = true
  try {
    const r = await fetch('/api/check_comfy_update')
    if (!r.ok) throw new Error(`HTTP ${r.status}`)
    const cd = await r.json()
    comfyUpdateInfo.value = {
      source: 'none', current: '', latest: '', has_update: false, notes: [], channel: '',
      git_remote: '', git_ref: '', plugins: [], ...cd
    }
    comfyChecked.value = true
  } catch (e) {
    // 以前这里把 source 改写成 'none' 且不提示 → 界面显示"未配置 ComfyUI 更新源"，
    // 把"请求失败"伪装成"没配置发布源"，用户会去翻配置文件，方向完全错。
    // 现在：**不动已有状态**（保留上次检查结果），只补一条明确的错误提示。
    message.error('检查 ComfyUI 更新失败：' + (e && e.message ? e.message : '网络错误'))
  } finally {
    checkingComfy.value = false
  }
}

// ===== P2 应用升级执行链（下载 → 升级 → 回滚；后端 app_updater.py）=====
// 状态机：idle → downloading → verifying → downloaded → applying → applied
//         applying → rolled_back（失败自动回滚）/ rolling_back → rolled_back（手动回滚）
const updateStatus = ref({ state: 'idle', message: '' })
const downloading = ref(false)
const applying = ref(false)
const rollingBack = ref(false)

async function pollUpdateStatus() {
  try {
    const r = await fetch('/api/update/status')
    if (r.ok) updateStatus.value = { state: 'idle', message: '', ...(await r.json()) }
  } catch (e) { /* 后端重启中，忽略 */ }
}

async function downloadUpdate() {
  downloading.value = true
  try {
    const r = await fetch('/api/update/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        url: updateInfo.value.download_url || '',
        sha256: updateInfo.value.sha256 || '',
      }),
    })
    const d = await r.json()
    if (d.ok) {
      updateStatus.value = { state: 'downloaded', message: '发布包已就绪并校验通过，可以执行升级' }
      message.success('升级包已就绪')
    } else {
      message.error(d.error || '下载失败')
    }
  } catch (e) {
    message.error('下载失败：' + (e && e.message ? e.message : '网络错误'))
  } finally {
    downloading.value = false
  }
}

// apply / rollback 后本后端会自退 → 轮询 /api/version 等它回来 → 刷新页面
function waitForRestart() {
  let tries = 0
  const timer = setInterval(async () => {
    tries += 1
    try {
      const r = await fetch('/api/version')
      if (r.ok) {
        clearInterval(timer)
        message.success('应用已重启')
        setTimeout(() => location.reload(), 800)
        return
      }
    } catch (e) { /* 还没起来，继续等 */ }
    if (tries >= 60) {
      clearInterval(timer)
      applying.value = false
      rollingBack.value = false
      message.error('等待重启超时（2 分钟），请手动刷新页面；若仍异常可回滚')
    }
  }, 2000)
}

async function applyUpdate() {
  applying.value = true
  try {
    const r = await fetch('/api/update/apply', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ to_version: updateInfo.value.latest || '' }),
    })
    const d = await r.json()
    if (d.ok) {
      message.warning('升级已启动，应用即将重启，页面会自动刷新')
      waitForRestart()
    } else {
      applying.value = false
      message.error(d.error || '升级启动失败')
    }
  } catch (e) {
    // 连接被打断 = 后端已按计划自退，属正常路径
    waitForRestart()
  }
}

async function rollbackUpdate() {
  rollingBack.value = true
  try {
    const r = await fetch('/api/update/rollback', { method: 'POST' })
    const d = await r.json()
    if (d.ok) {
      message.warning('回滚已启动，应用即将重启，页面会自动刷新')
      waitForRestart()
    } else {
      rollingBack.value = false
      message.error(d.error || '回滚失败')
    }
  } catch (e) {
    waitForRestart()
  }
}

// ===== P3 域 B（内置 ComfyUI）升级执行链（后端 comfy_updater.py）=====
// 与域 A 差异：同步执行（后端不重启），但会重启 ComfyUI（生图暂停约 1 分钟）。
const comfyUpStatus = ref({ state: 'idle', message: '', pack: '' })
const comfyDownloading = ref('')
const comfyApplying = ref('')
const comfyRollingBack = ref(false)
const comfyReinstalling = ref(false)

async function pollComfyUpStatus() {
  try {
    const r = await fetch('/api/comfy_update/status')
    if (r.ok) comfyUpStatus.value = { state: 'idle', message: '', pack: '', ...(await r.json()) }
  } catch (e) { /* 忽略 */ }
}

function comfyPackEntries() {
  // manifest.packs → [{pack, version, url, sha256}]
  return Object.entries(comfyUpdateInfo.value.packs || {}).map(([pack, v]) => ({
    pack, version: (v && v.version) || '', url: (v && v.url) || '', sha256: (v && v.sha256) || '',
  }))
}

async function downloadComfyPack(item) {
  comfyDownloading.value = item.pack
  try {
    const r = await fetch('/api/comfy_update/download', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pack: item.pack, url: item.url, sha256: item.sha256 }),
    })
    const d = await r.json()
    if (d.ok) {
      message.success(`${item.pack} 升级包已就绪`)
      comfyUpStatus.value = { state: 'downloaded', message: `${item.pack} 已就绪并校验通过`, pack: item.pack }
    } else {
      message.error(d.error || '下载失败')
    }
  } catch (e) {
    message.error('下载失败：' + (e && e.message ? e.message : '网络错误'))
  } finally {
    comfyDownloading.value = ''
  }
}

async function applyComfyPack(pack) {
  comfyApplying.value = pack
  try {
    const r = await fetch('/api/comfy_update/apply', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pack }),
    })
    const d = await r.json()
    if (d.ok) {
      message.success(d.status && d.status.message ? d.status.message : '升级完成')
      comfyUpStatus.value = { state: 'applied', message: (d.status && d.status.message) || '', pack }
    } else {
      message.error(d.error || '升级失败')
    }
  } catch (e) {
    message.error('升级失败：' + (e && e.message ? e.message : '网络错误'))
  } finally {
    comfyApplying.value = ''
    pollComfyUpStatus()
  }
}

async function rollbackComfy() {
  comfyRollingBack.value = true
  try {
    const r = await fetch('/api/comfy_update/rollback', { method: 'POST' })
    const d = await r.json()
    if (d.ok) message.success('已回滚到升级前')
    else message.error(d.error || '回滚失败')
  } catch (e) {
    message.error('回滚失败：' + (e && e.message ? e.message : '网络错误'))
  } finally {
    comfyRollingBack.value = false
    pollComfyUpStatus()
  }
}

async function reinstallComfyReqs() {
  comfyReinstalling.value = true
  try {
    const r = await fetch('/api/comfy_update/requirements', { method: 'POST' })
    const d = await r.json()
    if (d.ok) message.info('已开始重装依赖，进度见上方状态行')
    else message.error(d.error || '启动重装失败')
  } catch (e) {
    message.error('启动重装失败：' + (e && e.message ? e.message : '网络错误'))
  } finally {
    comfyReinstalling.value = false
  }
}

// ===== P4 数据备份 / 恢复（backend/routes/backup.py；策略 §9 P4）=====
const backupWithUploads = ref(true)
const backingUp = ref(false)
const loadingBackups = ref(false)
const backupFiles = ref([])
const restoreFile = ref(null)
const restoring = ref(false)

async function loadBackupList() {
  loadingBackups.value = true
  try {
    const r = await fetch('/api/backup/list')
    const d = await r.json()
    if (d.ok) backupFiles.value = d.files || []
  } catch (e) { /* 后端未就绪时静默 */ } finally {
    loadingBackups.value = false
  }
}

async function createBackup() {
  backingUp.value = true
  try {
    const fd = new FormData()
    fd.append('include_uploads', String(backupWithUploads.value))
    const r = await fetch('/api/backup/create', { method: 'POST', body: fd })
    const d = await r.json()
    if (d.ok) {
      message.success(d.message || '备份完成')
      loadBackupList()
    } else {
      message.error(d.detail || '备份失败')
    }
  } catch (e) {
    message.error('备份失败：' + (e && e.message ? e.message : '网络错误'))
  } finally {
    backingUp.value = false
  }
}

function downloadBackup(name) {
  window.location.href = '/api/backup/download?name=' + encodeURIComponent(name)
}

function onRestoreFile(e) {
  restoreFile.value = (e.target.files && e.target.files[0]) || null
}

async function doRestore() {
  if (!restoreFile.value) return
  const fname = restoreFile.value.name
  if (!window.confirm(
    `确定用「${fname}」恢复数据吗？\n\n` +
    '当前数据会先被打成安全备份（data/backups/pre-restore-*.zip），随后被备份内容替换。\n' +
    '恢复完成后建议重启应用。')) return
  restoring.value = true
  try {
    const fd = new FormData()
    fd.append('file', restoreFile.value)
    const r = await fetch('/api/backup/restore', { method: 'POST', body: fd })
    const d = await r.json()
    if (d.ok) {
      message.success(d.message || '已恢复')
      loadBackupList()
    } else {
      message.error(d.detail || '恢复失败')
    }
  } catch (e) {
    message.error('恢复失败：' + (e && e.message ? e.message : '网络错误'))
  } finally {
    restoring.value = false
  }
}

async function saveSfEnabled(v) {
  switching.value = true
  try {
    const r = await fetch('/api/settings/ai', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ siliconflow_enabled: v })
    })
    if (!r.ok) { sfEnabled.value = !v; message.error('保存失败') }
    else message.success(v ? '云端生图已开启' : '云端生图已关闭')
  } catch (e) {
    sfEnabled.value = !v
    message.error('网络错误')
  } finally {
    switching.value = false
  }
}

async function loadComfy() {
  loadingComfy.value = true
  try {
    const [sr, ckr, st] = await Promise.all([
      fetch('/api/comfyui/models/checkpoints'),
      fetch('/api/comfyui/settings'),
      fetch('/api/comfyui/status')
    ])
    const sd = await sr.json()
    const cd = await ckr.json()
    const std = await st.json()
    const list = sd.models || []
    ckptOptions.value = list.map(m => ({ label: m.name, value: m.name }))
    defaultCkpt.value = cd.default_checkpoint || ''
    comfyStatus.value = std.status || (std.available ? '运行中' : '未运行')
    comfyDir.value = std.comfyui_dir || ''
  } catch (e) {
    comfyStatus.value = '加载失败'
    message.error('ComfyUI 状态加载失败')
  } finally {
    loadingComfy.value = false
  }
}

async function saveCkpt() {
  savingCkpt.value = true
  try {
    const r = await fetch('/api/comfyui/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ default_checkpoint: defaultCkpt.value || '' })
    })
    if (r.ok) message.success('默认模型已保存（生图时生效）')
    else message.error('保存失败')
  } catch (e) {
    message.error('网络错误')
  } finally {
    savingCkpt.value = false
  }
}

onMounted(async () => {
  try {
    const r = await fetch('/api/settings/ai')
    const d = await r.json()
    if (d && typeof d.siliconflow_enabled === 'boolean') sfEnabled.value = d.siliconflow_enabled
  } catch (e) { /* 忽略 */ }
  await loadComfy()
  await checkUpdate()
  await pollUpdateStatus()
  await checkComfyUpdate()
  await pollComfyUpStatus()
  await loadBackupList()
})
</script>

<style scoped>
/* 模型面板是两栏工作区，900px 会把它压窄并在右侧留大片空白 → 放宽到 1180px */
.settings-page { max-width: 1180px; margin: 0 auto; padding: 20px 20px 48px; }
.settings-title { margin: 0 0 14px; color: #1f2023; font-size: 19px; }
.settings-hint { margin-bottom: 6px; font-size: 12.5px; line-height: 1.75; }
/* 界面语言（第 101 批） */
.settings-lang { margin: 10px 0 12px; border-radius: 10px; }
.settings-lang-row { display: flex; align-items: center; gap: 12px; }
.settings-lang-t { font-size: 13px; font-weight: 600; color: #1f2023; }
.settings-lang-note { font-size: 11.5px; color: #8a93a0; }
.settings-lang-desc { font-size: 11.5px; color: #7c8593; line-height: 1.7; margin-top: 7px; }
.lang-opt { border: 1px solid #e2e7ee; background: #fbfcfe; color: #4a5361; border-radius: 7px; font-size: 12px; line-height: 1; padding: 6px 13px; cursor: pointer; transition: border-color .15s, background .15s, color .15s; }
.lang-opt:hover { border-color: #b9cff0; background: #f6f9ff; color: #1a73e8; }
.lang-opt.on { border-color: #1a73e8; background: #f2f7ff; color: #1a73e8; font-weight: 600; box-shadow: 0 0 0 1px #1a73e8 inset; }
</style>
