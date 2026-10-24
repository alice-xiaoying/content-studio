<template>
  <svg
    class="sg-icon"
    :class="dim ? 'sg-icon--dim' : null"
    :viewBox="'0 0 24 24'"
    :width="px"
    :height="px"
    :fill="icon.kind === 'fill' ? 'currentColor' : 'none'"
    :stroke="icon.kind === 'fill' ? 'none' : 'currentColor'"
    :stroke-width="icon.kind === 'fill' ? null : 1.75"
    stroke-linecap="round"
    stroke-linejoin="round"
    :role="title ? 'img' : 'presentation'"
    :aria-label="title || null"
    :aria-hidden="title ? null : 'true'"
    v-html="icon.body"
  ></svg>
</template>

<script setup>
/**
 * 统一图标组件（v3.1 P2-0 建立）。
 *
 * 为什么不用 emoji：见 docs/v3.1-editor-beautify-plan.md §2.1
 * （字形随平台变 / 基线不齐 / 灰度与颜色不可控 / 风格不搭）。
 *
 * 用法：
 *   <SgIcon name="size" />                      18px，继承文字色
 *   <SgIcon name="close" :size="16" />          16px
 *   <SgIcon name="blocks" :size="20" dim />     降到 --cs-text-3
 *   <SgIcon name="save" title="保存文章" />     带 tooltip + 读屏标签
 *
 * 规格见 src/assets/icons.js 头部注释；取值表见 docs/v3.1-visual-tokens.md §6。
 * ⚠️ 图标名写错会 console.warn 但**不静默失败**（项目铁律）——探针与真机都能立刻看见。
 */
import { computed } from 'vue'
import { getIcon, ICON_NOTES } from '../assets/icons.js'

/** 已告警过的图标名（去重，避免同一页刷屏） */
const warned = new Set()

const props = defineProps({
  /** 图标名，见 assets/icons.js 的 ICONS / ICONS_FILL */
  name: { type: String, required: true },
  /** 像素尺寸。省略时默认 18（按钮/标签档） */
  size: { type: [Number, String], default: null },
  /** 提供即当 tooltip + aria-label */
  title: { type: String, default: '' },
  /** 降一档灰度（用于次要位置的图标） */
  dim: { type: Boolean, default: false },
})

/** 查不到就渲染一个"问号方块"，并 console.warn —— 项目铁律：绝不静默失败 */
function warnMissing(name) {
  if (warned.has(name)) return
  warned.add(name)
  const note = ICON_NOTES[name] ? `（${ICON_NOTES[name]}）` : ''
  console.warn(`[SgIcon] 未知图标名 "${name}"${note} —— 请在 src/assets/icons.js 里补上`)
}

const icon = computed(() => {
  const got = getIcon(props.name)
  if (got) return got
  warnMissing(props.name)
  return {
    kind: 'stroke',
    body: '<path d="M9.5 9.5l5 5M14.5 9.5l-5 5"/><circle cx="12" cy="12" r="8.5"/>',
  }
})

const px = computed(() => {
  if (props.size) return Number(props.size) || 18
  return 18
})
</script>

<style scoped>
.sg-icon {
  display: inline-block;
  vertical-align: -0.125em; /* 与文字基线对齐，替代 emoji 的自带基线 */
  flex: none;
  pointer-events: none; /* 图标不该吃掉父元素的点击 */
}
.sg-icon--dim {
  color: var(--cs-text-3, #999);
}
</style>
