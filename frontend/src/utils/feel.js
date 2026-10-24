/**
 * 手感参数（v3.0）
 *
 * 用户 2026-09-13 定：**沙盒页下线**（试过了、手感满意）→ 参数直接作为主编辑器默认值，写在这里集中维护。
 * 想再拧：临时把 views/FeelSandbox.vue 从 _deprecated/ 拿回来挂个路由即可（本文件不用改）。
 *
 * P4：持久层改走 userSettings（data/user_settings.json），localStorage 仅剩本地缓存。
 * 本文件是 import 期求值（早于 main.js 的 hydrate）→ 靠 cs-user-settings-hydrated 事件补刷。
 */
import { reactive, watch } from 'vue'
import userSettings from './userSettings'

const KEY = 'cs_feel_v1'

export const FEEL_DEFAULTS = {
  dragMode: 'threshold', // 'threshold' 移动即拖 | 'longpress' 长按后拖
  dragThresholdPx: 4,    // 移动多少像素开始拖（同时作为长按模式的防误拖阈值）
  longPressMs: 350,      // 长按激活时长（仅 longpress 模式）
  nudgeStep: 1,          // 方向键微调步长
  nudgeStepShift: 10,    // Shift + 方向键步长
  undoCoalesceMs: 400,   // 连续改动合并成一步撤销的时间窗（工作台/引擎共用）
}

function load() {
  return { ...FEEL_DEFAULTS, ...(userSettings.getSync(KEY, {}) || {}) }
}

export const feel = reactive(load())

watch(feel, (v) => {
  userSettings.set(KEY, { ...v })
}, { deep: true })

// import 期求值早于 hydrate → 水合完成后把后端值合进来（用户这 50ms 内改不动的，直接覆盖安全）
if (typeof window !== 'undefined') {
  window.addEventListener(userSettings.HYDRATED_EVENT, () => {
    Object.assign(feel, load())
  })
}

/** 取数值参数（带兜底，防手输空值） */
export function feelNum(key, fallback) {
  const n = Number(feel[key])
  return Number.isFinite(n) && n >= 0 ? n : fallback
}

export function resetFeel() {
  Object.assign(feel, FEEL_DEFAULTS)
}
