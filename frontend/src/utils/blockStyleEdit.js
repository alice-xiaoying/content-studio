/**
 * 积木 html 内的样式改写工具（属性面板「内容」组用：整块文字 / 图片）
 *
 * 设计要点（为什么这么写）：
 *
 * ① **只改 style 属性，不碰结构**。
 *    积木 html 是用户/模板生成的片段（含 <svg>、自定义属性、`<img>` 省略闭合）。
 *    过一遍 DOMParser + serialize 会规范化属性顺序、补闭合、丢自闭合写法
 *    → 用户只想调个字号，导出结果的结构却变了（公众号里会踩兼容性）。
 *    所以这里做纯字符串层面的 style 改写。
 *
 * ② **两条路径共用一套变换器**。
 *    积木不在编辑态 → 写 `data.html`（走字符串变换）；
 *    积木在编辑态（.sg-edit contenteditable 黑盒）→ 直接改活 DOM 的 style 属性
 *    （绝不 innerHTML 回写，否则光标丢失、用户正在打的字被打断）。
 *    两条路径都调同一批 `css*()` 变换器 → 结果必然一致。
 *
 * ③ 变换器签名统一：`(cssString) => cssString`，输入输出都是 `style` 属性的值。
 */

/* ===================== 基础 ===================== */

/** 数字取整（保留小数位，用于字号） */
const round = (n, d = 0) => {
  const p = Math.pow(10, d)
  return Math.round(n * p) / p
}

/** 读 style 里某属性（不区分大小写，取第一个） */
export function readCss(css, prop) {
  const re = new RegExp(`(?:^|;)\\s*${prop}\\s*:\\s*([^;]+)`, 'i')
  const m = re.exec(css || '')
  return m ? m[1].trim() : ''
}

/** 写/删 style 里某属性（value 为空 = 删除） */
function writeCss(css, prop, value) {
  const parts = String(css || '')
    .split(';')
    .map((s) => s.trim())
    .filter(Boolean)
    .filter((s) => s.split(':')[0].trim().toLowerCase() !== String(prop).toLowerCase())
  if (value !== '' && value !== null && value !== undefined) parts.push(`${prop}:${value}`)
  return parts.join(';')
}

/** 有没有这个属性（含已写在简写里的情况不做精确判断，够用即可） */
function hasCss(css, prop) {
  return new RegExp(`(?:^|;)\\s*${prop}\\s*:`, 'i').test(css || '')
}

/* ===================== 变换器（css → css） ===================== */

/** 字色：替换已有 color:（排除 background-color / border-color / -webkit-text-fill-color） */
export function cssTextColor(color, addIfMissing = false) {
  return (css) => {
    const re = /(?<![-\w])color\s*:\s*[^;]+/gi
    if (re.test(String(css || ''))) return String(css).replace(re, `color:${color}`)
    return addIfMissing ? writeCss(css, 'color', color) : css
  }
}

/** 字号绝对覆盖 */
export function cssFontSize(px) {
  const v = Number(px)
  return (css) => {
    if (!isFinite(v) || v <= 0) return css
    const re = /(font-size\s*:\s*)[\d.]+(px)/gi
    if (!re.test(String(css || ''))) return writeCss(css, 'font-size', `${round(v, 1)}px`)
    return String(css).replace(re, `$1${round(v, 1)}$2`)
  }
}

/** 字号按比例缩放（整块等比：标题 22→26.4、正文 15→18，比例不乱） */
function cssFontScale(factor) {
  const f = Number(factor)
  return (css) => {
    if (!isFinite(f) || f <= 0 || f === 1) return css
    return String(css || '').replace(
      /(font-size\s*:\s*)([\d.]+)(px)/gi,
      (m, a, num, unit) => `${a}${round(Number(num) * f, 1)}${unit}`
    )
  }
}

export function cssFontFamily(family) {
  return (css) => writeCss(css, 'font-family', family || '')
}

export function cssAlign(align) {
  return (css) => writeCss(css, 'text-align', align || '')
}

export function cssLineHeight(v) {
  return (css) => writeCss(css, 'line-height', v || '')
}

export function cssLetterSpacing(v) {
  return (css) => writeCss(css, 'letter-spacing', v || '')
}

export function cssTextIndent(v) {
  return (css) => writeCss(css, 'text-indent', v || '')
}

/** 粗体 / 斜体 / 下划线 / 删除线（undefined = 不改这一项） */
export function cssTextFace({ bold, italic, underline, strike }) {
  return (css) => {
    let out = css
    if (bold !== undefined) out = writeCss(out, 'font-weight', bold ? 'bold' : '')
    if (italic !== undefined) out = writeCss(out, 'font-style', italic ? 'italic' : '')
    if (underline !== undefined || strike !== undefined) {
      const cur = readCss(out, 'text-decoration')
      const set = new Set(String(cur || '').split(/\s+/).filter(Boolean))
      if (underline !== undefined) (underline ? set.add('underline') : set.delete('underline'))
      if (strike !== undefined) (strike ? set.add('line-through') : set.delete('line-through'))
      out = writeCss(out, 'text-decoration', [...set].join(' '))
    }
    return out
  }
}

/* ===================== 字符串路径 ===================== */

const STYLE_ATTR_RE = /style\s*=\s*(["'])([\s\S]*?)\1/gi

/** 把变换器套到 html 里每一个 style 属性上 */
function mapStyleAttrs(html, transform) {
  if (typeof html !== 'string' || !html) return html || ''
  return html.replace(STYLE_ATTR_RE, (m, q, css) => {
    const next = transform(css)
    if (next === undefined || next === null || next === css) return m
    return `style=${q}${next}${q}`
  })
}

/** 给没有 style 的块级文字元素补一个 style（对齐/行距这类继承属性需要落点） */
const BLOCK_TEXT_TAGS = 'p|div|h[1-6]|li|blockquote|section|span'
function mapBareBlocks(html, transform, tags = BLOCK_TEXT_TAGS) {
  if (!html) return html
  const re = new RegExp(`<(${tags})(\\s[^>]*?)?>`, 'gi')
  return html.replace(re, (m, tag, rest) => {
    const attrs = rest || ''
    if (/style\s*=/i.test(attrs)) return m
    const css = transform('')
    if (!css) return m
    const clean = attrs.replace(/\s*\/\s*$/, '')
    return `<${tag}${clean} style="${css}">`
  })
}

/**
 * 组合入口：对整段 html 应用一组变换
 * @param {string} html
 * @param {object} patch
 *   { scale, fontSize, color, family, align, lineHeight, letterSpacing, textIndent, bold, italic, underline, strike }
 *   `blockLevel: true` → 同时给没有 style 的块级元素补上（继承类属性需要）
 */
export function patchBlockText(html, patch = {}) {
  if (!html) return html
  const steps = []
  if (patch.scale && patch.scale !== 1) steps.push(cssFontScale(patch.scale))
  if (patch.fontSize) steps.push(cssFontSize(patch.fontSize))
  if (patch.family !== undefined) steps.push(cssFontFamily(patch.family))
  if (patch.color) steps.push(cssTextColor(patch.color))
  if (patch.align) steps.push(cssAlign(patch.align))
  if (patch.lineHeight !== undefined) steps.push(cssLineHeight(patch.lineHeight))
  if (patch.letterSpacing !== undefined) steps.push(cssLetterSpacing(patch.letterSpacing))
  if (patch.textIndent !== undefined) steps.push(cssTextIndent(patch.textIndent))
  if (patch.bold !== undefined || patch.italic !== undefined || patch.underline !== undefined || patch.strike !== undefined) {
    steps.push(cssTextFace(patch))
  }
  if (!steps.length) return html
  const run = (css) => steps.reduce((acc, f) => f(acc), css)
  let out = mapStyleAttrs(html, run)
  // 字号/字色/对齐/行距 —— 只有"补落点"才不会出现"改了没反应"
  if (patch.fontSize || patch.color || patch.align || patch.lineHeight !== undefined || patch.letterSpacing !== undefined) {
    out = mapBareBlocks(out, run)
  }
  return out
}

/* ===================== DOM 路径（编辑态） ===================== */

/**
 * 把变换器套到活 DOM（.sg-edit）里每个元素的 style 属性上
 * ⚠️ 只改 style 属性、不重建节点 → 光标/选区/正在输入的内容全部保住
 */
export function mapLiveDomStyles(root, transform) {
  if (!root || !root.querySelectorAll) return 0
  let n = 0
  const nodes = [root, ...root.querySelectorAll('*')]
  nodes.forEach((node) => {
    const tag = (node.tagName || '').toLowerCase()
    if (tag === 'svg') return           // svg 自身尺寸由 viewBox 管，不参与文字样式
    if (node.closest && node.closest('svg')) return  // svg 内部元素同理
    const cur = node.getAttribute('style') || ''
    const next = transform(cur)
    if (next !== undefined && next !== null && next !== cur) {
      if (next) node.setAttribute('style', next)
      else node.removeAttribute('style')
      n++
    }
  })
  return n
}

/* ===================== 图片 ===================== */

const IMG_TAG_RE = /<img\b[^>]*>/i

function findFirstImgTag(html) {
  const m = IMG_TAG_RE.exec(String(html || ''))
  return m ? m[0] : ''
}

/** 块里是否含图片（含占位 div） */
export function blockHasImage(html) {
  return /<img\b|class=["'][^"']*sg-img-ph/i.test(String(html || ''))
}

function readAttr(tag, name) {
  const re = new RegExp(`${name}\\s*=\\s*(["'])([\\s\\S]*?)\\1`, 'i')
  const m = re.exec(tag || '')
  return m ? m[2] : ''
}

function writeAttr(tag, name, value) {
  const re = new RegExp(`\\s${name}\\s*=\\s*(["'])([\\s\\S]*?)\\1`, 'i')
  if (value === '' || value === null || value === undefined) return tag.replace(re, '')
  if (re.test(tag)) return tag.replace(re, ` ${name}="${value}"`)
  const selfClose = /\/\s*>$/.test(tag)
  return tag.replace(/\s*\/?\s*>$/, (m) => ` ${name}="${value}"${selfClose ? ' />' : '>'}`)
}

/**
 * 改块内第一张图的外观
 * patch = { fit, position, radius, width, align, alt }
 */
export function patchFirstImg(html, patch = {}) {
  const src = String(html || '')
  const tag = findFirstImgTag(src)
  if (!tag) return html
  let next = tag
  let css = readAttr(next, 'style')
  if (patch.fit) css = writeCss(css, 'object-fit', patch.fit)
  if (patch.position) css = writeCss(css, 'object-position', patch.position)
  if (patch.radius !== undefined) {
    const r = Math.round(Number(patch.radius) || 0)
    css = writeCss(css, 'border-radius', r > 0 ? `${r}px` : '')
  }
  if (patch.width) {
    css = writeCss(css, 'width', patch.width)
    css = writeCss(css, 'max-width', '100%')
  }
  if (patch.align) {
    if (patch.align === 'center') { css = writeCss(css, 'margin-left', 'auto'); css = writeCss(css, 'margin-right', 'auto') }
    else if (patch.align === 'left') { css = writeCss(css, 'margin-left', '0'); css = writeCss(css, 'margin-right', 'auto') }
    else if (patch.align === 'right') { css = writeCss(css, 'margin-left', 'auto'); css = writeCss(css, 'margin-right', '0') }
  }
  if (css) next = writeAttr(next, 'style', css)
  if (patch.alt !== undefined) next = writeAttr(next, 'alt', patch.alt)
  return src.replace(tag, next)
}

/** 读第一张图现状（面板回填） */
export function readImgState(html) {
  const tag = findFirstImgTag(html)
  const css = readAttr(tag, 'style')
  return {
    has: !!tag,
    fit: readCss(css, 'object-fit') || 'fill',
    position: readCss(css, 'object-position') || '50% 50%',
    radius: Math.round(parseFloat(readCss(css, 'border-radius')) || 0),
    width: readCss(css, 'width') || '100%',
    alt: readAttr(tag, 'alt') || '',
    src: readAttr(tag, 'src') || '',
  }
}

/* ===================== 读现状（文字组回填） ===================== */

/** 块内第一个显式字号（px）；没有返回 0 */
export function readBaseFontSize(html, fallback = 15) {
  const re = /font-size\s*:\s*([\d.]+)px/i
  const m = re.exec(String(html || ''))
  if (m) return Math.round(parseFloat(m[1]) * 10) / 10
  return fallback
}

/** 块内最常见的字色（没写就返回空） */
export function readTextColor(html) {
  const re = /(?<![-\w])color\s*:\s*(#[0-9a-f]{3,8}|rgba?\([^)]+\))/i
  const m = re.exec(String(html || ''))
  return m ? m[1].trim() : ''
}

export function readAlign(html) {
  const m = /text-align\s*:\s*(left|center|right|justify)/i.exec(String(html || ''))
  return m ? m[1].toLowerCase() : ''
}