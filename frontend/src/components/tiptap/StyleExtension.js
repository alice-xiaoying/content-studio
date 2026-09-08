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
          const customProps = ['line-height', 'letter-spacing', 'text-shadow', 'word-spacing', 'vertical-align', 'text-indent']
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
  // 解析旧样式
  oldStyle.split(';').forEach(part => {
    const [key, val] = part.split(':').map(s => s.trim())
    if (key && val) map.set(key.toLowerCase(), val)
  })
  // 新样式覆盖
  newStyle.split(';').forEach(part => {
    const [key, val] = part.split(':').map(s => s.trim())
    if (key && val) map.set(key.toLowerCase(), val)
  })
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
