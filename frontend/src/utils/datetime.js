/**
 * 时间显示统一口径（第 57 批 F6）。
 *
 * 后端接口现在一律返回带时区的 ISO（`...Z`）；这里统一转成**本地时间**再显示。
 * 为什么不能直接 `iso.slice(0, 10)`：那是 UTC 日期，东八区凌晨 0~8 点会显示成"昨天"，
 * 回收站里"删除于"也会比实际早 8 小时（用户可见的错误）。
 */

function toDate(iso) {
  if (!iso) return null
  const d = iso instanceof Date ? iso : new Date(iso)
  return Number.isNaN(d.getTime()) ? null : d
}

const pad = (n) => String(n).padStart(2, '0')

/** 2026-11-28 */
export function fmtDate(iso) {
  const d = toDate(iso)
  if (!d) return ''
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** 2026-11-28 02:36 */
export function fmtDateTime(iso) {
  const d = toDate(iso)
  if (!d) return ''
  return `${fmtDate(d)} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

