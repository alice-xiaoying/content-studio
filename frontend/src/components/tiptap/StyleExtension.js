import { Mark } from '@tiptap/core'

/**
 * 自定义行内样式扩展
 * 支持 line-height, letter-spacing, text-shadow, word-spacing, vertical-align
 */
export const InlineStyle = Mark.create({
  name: 'inlineStyle',

  addAttributes() {
    return {
      style: {
        default: null,
        parseHTML: (el) => el.getAttribute('style'),
        renderHTML: (attrs) => {
          if (!attrs.style) return {}
          return { style: attrs.style }
        },
      },
    }
  },

  parseHTML() {
    return [
      {
        tag: 'span[style]',
        getAttrs: (el) => {
          const style = el.getAttribute('style') || ''
          // Only match if it contains our custom properties
          // font-size / font-family 也走这条（第 39 批）：正文文字的【字号】没有对应的 tiptap mark，
          // 靠 inlineStyle 承载；不列进来的话，复制粘贴 / 重新解析时这个 span 会被当普通 span
          // 丢掉样式（面板上看着生效、重新打开就没了）。
          // 第 46 批：文字底色支持带 alpha 的 rgba(...) 后，只写 background-color 的 span
          // 若不在白名单里，复制粘贴 / 重新解析时会把这个 span 丢掉 → "重新打开透明底就没了"。
          const customProps = ['line-height', 'letter-spacing', 'text-shadow', 'word-spacing', 'vertical-align', 'text-indent', 'font-size', 'font-family', 'background-color', 'background']
          const hasCustom = customProps.some(p => style.includes(p))
          return hasCustom ? { style } : false
        },
      },
    ]
  },

  renderHTML({ HTMLAttributes }) {
    return ['span', HTMLAttributes, 0]
  },
})

/**
 * 应用行内样式的辅助函数
 */
export function applyInlineStyle(editor, cssStyle) {
  if (!editor || editor.isDestroyed) return
  const { from, to } = editor.state.selection
  if (from === to) return
  const existingAttrs = editor.getAttributes('inlineStyle')
  const currentStyle = existingAttrs.style || ''
  // 合并样式：新样式覆盖旧样式
  const merged = mergeStyles(currentStyle, cssStyle)
  editor.chain().focus().setMark('inlineStyle', { style: merged }).run()
}

/**
 * 清除指定的行内样式属性
 */
export function removeInlineStyle(editor, cssProperty) {
  if (!editor || editor.isDestroyed) return
  const { from, to } = editor.state.selection
  if (from === to) return

  const existingAttrs = editor.getAttributes('inlineStyle')
  const currentStyle = existingAttrs.style || ''
  const cleaned = removeStyleProperty(currentStyle, cssProperty)

  if (!cleaned.trim()) {
    // 没有剩余样式了，移除整个 mark
    editor.chain().focus().unsetMark('inlineStyle').run()
  } else {
    editor.chain().focus().setMark('inlineStyle', { style: cleaned }).run()
  }
}

/**
 * 获取当前选中文字的指定行内样式值
 */
export function getInlineStyle(editor, cssProperty) {
  if (!editor || editor.isDestroyed) return null
  const attrs = editor.getAttributes('inlineStyle')
  const style = attrs.style || ''
  const match = style.match(new RegExp(`${cssProperty}\\s*:\\s*([^;]+)`))
  return match ? match[1].trim() : null
}

// ===== 辅助函数 =====

function mergeStyles(oldStyle, newStyle) {
  const map = new Map()
  // ⚠️ 只能按**第一个**冒号切：值里可能带冒号（`background-image:url(https://…)`、
  // `font-family:"a:b"`）。旧实现 `part.split(':')` 取 [key,val] 会把 `url(https:` 之后全丢掉，
  // 结果粘出来的是半截 URL（图片背景直接失效）。
  const eat = (s) => {
    String(s || '').split(';').forEach(part => {
      const i = part.indexOf(':')
      if (i < 0) return
      const key = part.slice(0, i).trim()
      const val = part.slice(i + 1).trim()
      if (key && val) map.set(key.toLowerCase(), val)
    })
  }
  eat(oldStyle)
  eat(newStyle)
  return Array.from(map.entries()).map(([k, v]) => `${k}:${v}`).join(';')
}

function removeStyleProperty(style, property) {
  return style
    .split(';')
    .map(s => s.trim())
    .filter(s => {
      const key = s.split(':')[0]?.trim().toLowerCase()
      return key && key !== property.toLowerCase()
    })
    .join(';')
}
