/**
 * 操作日志工具
 * 自动记录编辑器关键操作（插入/编辑/拖拽/删除/保存/错误），
 * 按文章分组存 localStorage（每篇文章独立日志，最多 1000 条），可一键导出 txt 文件供排查。
 */
const MAX = 1000
const KEY = 'content_studio_oplog'

// ⚠️ 每次构建发布时更新此版本号（写进日志，排查时确认用户加载的版本）
export const BUILD = '2026-08-05 21:50'

// 当前文章 id（null = 全局日志：APP_LOAD/JS_ERROR 等非文章操作）
let currentArticle = null

/**
 * 设置当前文章（切换文章时调用，日志按文章分组存储）
 */
export function setCurrentArticle(id) {
  currentArticle = id
}

function storageKey() {
  return currentArticle !== null ? `${KEY}_article_${currentArticle}` : `${KEY}_global`
}

function now() {
  const d = new Date()
  const p = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}.${String(d.getMilliseconds()).padStart(3, '0')}`
}

function fmt(detail) {
  if (detail === undefined || detail === null) return ''
  if (typeof detail === 'string') return detail
  try {
    const s = JSON.stringify(detail)
    return s && s.length > 500 ? s.slice(0, 500) + '…' : s
  } catch {
    return String(detail)
  }
}

/**
 * 记录一条日志
 * @param {string} action 操作名（如 INSERT_BLOCK / LAYER_DRAG）
 * @param {any} detail 详情（对象会自动 JSON 化，超长截断）
 */
export function log(action, detail) {
  try {
    const list = load()
    const entry = { t: now(), build: BUILD, action, detail: fmt(detail) }
    if (currentArticle !== null) entry.article = currentArticle
    list.push(entry)
    if (list.length > MAX) list.splice(0, list.length - MAX)
    if (!save(list)) {
      // localStorage 写满：裁剪一半再重试一次
      const half = list.slice(Math.floor(list.length / 2))
      if (!save(half)) console.warn('[oplog] 写入失败（localStorage 可能已满）')
    }
    // 控制台也输出（带 [oplog] 前缀方便筛选）
    console.log(`%c[oplog] %c${entry.t} %c${entry.action} %c${entry.detail}`,
      'color:#1a73e8;font-weight:bold', 'color:#999', 'color:#e65100;font-weight:bold', 'color:#333')
  } catch {}
}

/** 保存日志（返回是否成功） */
function save(list) {
  try {
    localStorage.setItem(storageKey(), JSON.stringify(list))
    return true
  } catch {
    return false
  }
}

/**
 * 读取当前分组（当前文章/全局）的日志
 */
export function load() {
  try {
    const arr = JSON.parse(localStorage.getItem(storageKey()) || '[]')
    return Array.isArray(arr) ? arr : []
  } catch {
    return []
  }
}

export function clearLog() {
  try { localStorage.removeItem(storageKey()) } catch {}
}

/** 删除某篇文章的日志（彻底删除文章时调用） */
export function removeArticleLog(id) {
  try { localStorage.removeItem(`${KEY}_article_${id}`) } catch {}
}

/** 列出所有文章日志 key（诊断用） */
export function listLogKeys() {
  const out = []
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i)
      if (k && k.startsWith(KEY)) out.push(k)
    }
  } catch {}
  return out
}

/**
 * 导出当前分组的日志为 txt 并下载
 */
export function downloadLog() {
  const list = load()
  const lines = [
    '================ Content-Studio 操作日志 ================',
    '导出时间: ' + now(),
    '文章: ' + (currentArticle !== null ? currentArticle : '（全局）'),
    '日志条数: ' + list.length,
    '页面地址: ' + (typeof location !== 'undefined' ? location.href : ''),
    '浏览器: ' + (typeof navigator !== 'undefined' ? navigator.userAgent : ''),
    '========================================================',
    '',
    ...list.map(e => `[${e.t}]${e.build ? ' [' + e.build + ']' : ''} ${e.action} ${e.detail}`),
  ]
  const blob = new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `content-studio-日志${currentArticle !== null ? '-文章' + currentArticle : ''}-${Date.now()}.txt`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}
