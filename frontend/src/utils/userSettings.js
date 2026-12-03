/**
 * 用户设置镜像（P4/S2，v3.1-upgrade-strategy.md）
 *
 * 痛点：界面偏好/用户数据以前只存浏览器 localStorage——换电脑、清缓存、换浏览器即失
 *      （自建组件库、AI 工作流画布、微信密钥、浮球位置……全在里面）。
 * 方案：localStorage 降级为【本地缓存】（同步读、离线可用、行为零变化），
 *      data/user_settings.json 成为【持久层】（两域升级都永不触碰）。
 *
 * 用法：
 *   const v = us.getSync('my_components', [])      // 同步读（缓存）
 *   us.set('chatFabPos', { x, y })                 // 写缓存 + 防抖推后端
 *   us.remove('awf-flow-learn')                    // 删缓存 + 删后端
 *   await us.hydrate()                             // 启动时调用一次（main.js，mount 前）
 *
 * 受管键清单（MANAGED_KEYS）= 本批从 localStorage 迁出的全部键。
 * 操作日志 content_studio_oplog* 【故意不搬】：诊断缓存，语义即本地临时数据。
 */

const MANAGED_KEYS = [
  'chatFabPos',                                    // AI 浮球位置（App.vue）
  'cs_feel_v1',                                    // 手感参数（utils/feel.js）
  'awf-mode', 'awf-flow', 'awf-flow-apply',        // AI 工作流（awf-flow-learn 随「模板学习」模式一起下线）
  'layersWidth', 'rightWidth', 'csFolderOpen',     // 编辑器面板（Editor.vue）
  'cs_studio_shell',                               // 工作台外壳形态/尺寸（StudioShell：动画/PPT 板）
  'wx_appid', 'wx_secret',                         // 公众号密钥（Editor.vue，secret 后端混淆落盘）
  'my_components', 'my_templates',                 // 我的组件库 / 我的模板（ComponentLibraryPanel/TemplateLibrary）
]

const HYDRATE_EVENT = 'cs-user-settings-hydrated'
const FLUSH_DELAY = 500   // 与 AiWorkflow 画布自动保存同频，拖动时不打后端

let hydrated = false
const dirty = new Set()
let flushTimer = null
// 串行写队列：后端是同文件 read-modify-write，并发 PUT 会互相覆盖 → 全部排队
let chain = Promise.resolve()

function enqueue(task) {
  chain = chain.then(task, task)
  return chain
}

/** 同步读缓存。兼容两种历史格式：JSON 串（新）与裸字符串（旧代码直存）。 */
export function getSync(key, fallback = null) {
  let raw = null
  try { raw = localStorage.getItem(key) } catch { return fallback }
  if (raw === null) return fallback
  try { return JSON.parse(raw) } catch { return raw }
}

/** 写：先改缓存（UI 零等待），再防抖推后端。 */
export function set(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)) } catch { /* 存储满/禁用：缓存失败不阻断使用 */ }
  if (!hydrated) return          // hydrate 未完成不推送（hydrate 里的首迁会兜底）
  dirty.add(key)
  if (flushTimer) clearTimeout(flushTimer)
  flushTimer = setTimeout(flush, FLUSH_DELAY)
}

/** 删：缓存 + 后端。 */
export function remove(key) {
  try { localStorage.removeItem(key) } catch {}
  dirty.delete(key)
  if (!hydrated) return
  enqueue(async () => {
    try {
      await fetch(`/api/user_settings/${encodeURIComponent(key)}`, { method: 'DELETE' })
    } catch (e) { console.warn('[userSettings] 删除推送失败（本地已删）：', e) }
  })
}

async function flush() {
  flushTimer = null
  const keys = [...dirty]
  dirty.clear()
  if (!keys.length) return
  await enqueue(async () => {
    for (const k of keys) {
      try {
        const v = getSync(k, null)
        await fetch(`/api/user_settings/${encodeURIComponent(k)}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ value: v }),
        })
      } catch (e) { console.warn('[userSettings] 推送失败（已留缓存）：', k, e) }
    }
  })
}

/**
 * pagehide 补刷（刷新/关页/切 tab 时触发）：
 * set() 有 500ms 防抖，拖完浮球立刻刷新会让最后一次修改还没推后端就丢
 * （旧代码同步写 localStorage 没这问题 → 这是 P4 引入的回归，必须补）。
 * keepalive=true 让请求活过页面卸载（Chromium 支持；上限 64KB，
 * 超大画布值失败就丢卒——缓存里还有，且画布自动保存频率远高于关页频率）。
 */
function flushOnLeave() {
  if (!hydrated || !dirty.size) return
  const keys = [...dirty]
  dirty.clear()
  for (const k of keys) {
    try {
      fetch(`/api/user_settings/${encodeURIComponent(k)}`, {
        method: 'PUT',
        keepalive: true,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ value: getSync(k, null) }),
      }).catch(() => {})
    } catch { /* 页面正在卸载，尽力而为 */ }
  }
}
if (typeof window !== 'undefined') {
  window.addEventListener('pagehide', flushOnLeave)
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flushOnLeave()
  })
}

/**
 * 启动水合（main.js 在 app.mount 前 await）：
 *  ① 拉后端全量 → 覆盖本地缓存（换电脑后缓存是空的，这里把数据带回来）
 *  ② 首迁：缓存里有、后端没有的受管键 → 推上去（老用户升级上来的路）
 *  ③ 派发事件（feel.js 等 import 期就读走的模块靠它刷新）
 * 后端不可达：1.5s 超时后放行（本地应用同源 fetch 正常 <50ms），缓存照用。
 */
export async function hydrate(timeoutMs = 1500) {
  let remote = null
  try {
    const timeout = new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), timeoutMs))
    const r = await Promise.race([fetch('/api/user_settings').then(r => r.json()), timeout])
    if (r && r.ok && r.data && typeof r.data === 'object') remote = r.data
  } catch (e) { /* 后端没起来/超时：纯缓存模式 */ }

  if (remote) {
    for (const [k, v] of Object.entries(remote)) {
      try { localStorage.setItem(k, JSON.stringify(v)) } catch {}
    }
  }
  hydrated = true

  // 首迁推送（排队，避免与后续用户写竞争）
  const toPush = MANAGED_KEYS.filter(k => {
    let has = false
    try { has = localStorage.getItem(k) !== null } catch {}
    return has && !(remote && Object.prototype.hasOwnProperty.call(remote, k))
  })
  if (toPush.length) {
    enqueue(async () => {
      for (const k of toPush) {
        try {
          await fetch(`/api/user_settings/${encodeURIComponent(k)}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ value: getSync(k, null) }),
          })
        } catch (e) { console.warn('[userSettings] 首迁失败（已留缓存）：', k, e) }
      }
    })
  }

  try {
    window.dispatchEvent(new CustomEvent(HYDRATE_EVENT, { detail: { pulled: remote ? Object.keys(remote).length : 0, pushed: toPush.length } }))
  } catch { /* 非浏览器环境（测试）不派发 */ }
  return { pulled: remote ? Object.keys(remote).length : 0, pushed: toPush.length }
}

// ⚠️ 这里原来还有 `const MANAGED = [...MANAGED_KEYS]`，只是为了在默认导出上凑一个
// 不叫 MANAGED_KEYS 的别名 —— 没有任何外部代码 import 过 `MANAGED`（C 档清理时核实）。
// 现在默认导出直接挂 MANAGED_KEYS 本身，少一层无意义的浅拷贝。
export const HYDRATED_EVENT = HYDRATE_EVENT

export default { getSync, set, remove, hydrate, MANAGED_KEYS, HYDRATED_EVENT: HYDRATE_EVENT }
