/**
 * 轻量国际化（第 101 批）
 *
 * 为什么不用 vue-i18n：项目里没有引入任何运行时 i18n 依赖，打包体积与启动开销都要顾；
 * 这里需要的只是「一个响应式 locale + 一张键值表 + 带参数的替换」，三十行足够，
 * 而且不引入新的构建插件。以后要换 vue-i18n，把 t() 的调用点保持不动即可。
 *
 * 用法：
 *   import { t, locale, setLocale } from '@/i18n'
 *   t('nav.editor')              → '写文章' / 'Write'
 *   t('agent.usage.turnsN', {n: 3})  → '3 轮'
 *
 * 响应式要点：t() 在渲染期间读 locale.value，模板即自动追踪；
 * 切换语言不需要刷新页面，也不需要给每个组件加 watch。
 *
 * 选择存在两处：localStorage（同步读，离线可用）+ user_settings.json（换电脑跟着走）。
 * 注意：只能在初始化时「读」，不能写 —— 模块加载期调 userSettings.set 会在水合前推后端。
 */
import { computed, ref } from 'vue'
import { enUS, dateEnUS, zhCN, dateZhCN } from 'naive-ui'
import userSettings from '../utils/userSettings'
import zh from './zh'
import en from './en'

export const LOCALE_LIST = [
  { id: 'zh', label: '中文', name: '简体中文' },
  { id: 'en', label: 'EN', name: 'English' },
]
export const LOCALES = ['zh', 'en']
const LS_KEY = 'cs_locale'

function readStored() {
  try {
    const v = localStorage.getItem(LS_KEY)
    if (v === 'zh' || v === 'en') return v
  } catch (_) { /* 隐私模式 / 存储禁用 */ }
  try {
    // 历史上这个键可能被 JSON 序列化过（userSettings 风格），两种都认
    const m = userSettings.getSync(LS_KEY, '')
    if (m === 'en' || m === 'zh') return m
  } catch (_) { /* 忽略 */ }
  return 'zh'
}

/** 当前语言。默认中文：未做过选择的用户、以及任何读取失败的情况都落到中文。 */
export const locale = ref(readStored())
export const isEn = computed(() => locale.value === 'en')

// 同步给 <html lang>：影响浏览器断词、朗读与 :lang() 选择器
if (typeof document !== 'undefined') {
  document.documentElement.lang = locale.value === 'en' ? 'en' : 'zh-CN'
}

export function setLocale(id) {
  const next = id === 'en' ? 'en' : 'zh'
  locale.value = next
  try { localStorage.setItem(LS_KEY, next) } catch (_) { /* 忽略 */ }
  try { userSettings.set(LS_KEY, next) } catch (_) { /* 忽略：本地已生效 */ }
  try { document.documentElement.lang = next === 'en' ? 'en' : 'zh-CN' } catch (_) { /* 忽略 */ }
}

/**
 * 取文案。缺键时回落中文，再不行返回键名本身 ——
 * 宁可显示中文，也不要在界面上露出 'agent.usage.title' 这种东西。
 */
export function t(key, params) {
  const dict = locale.value === 'en' ? en : zh
  // 英文单复数：调用方只要传了 n=1，就先找 "key#one"，找不到再用原键。
  // 中文没有单复数，词典里自然不需要这些键，回落即可。
  const k = params && Number(params.n) === 1 && (dict[key + '#one'] != null || zh[key + '#one'] != null)
    ? key + '#one'
    : key
  let s = dict[k]
  if (s == null) s = zh[k]
  if (s == null) return key
  if (params) {
    for (const p of Object.keys(params)) {
      s = s.split('{' + p + '}').join(String(params[p]))
    }
  }
  return s
}

/** 当前语言的 naive-ui 组件文案（分页、日期、空状态等） */
export const naiveLocale = computed(() => (locale.value === 'en' ? enUS : zhCN))
export const naiveDateLocale = computed(() => (locale.value === 'en' ? dateEnUS : dateZhCN))
