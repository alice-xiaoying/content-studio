/**
 * 微信/成品 HTML → 积木拆分（从 Editor.vue 抽出共享，模板库新建文章用）
 * 返回数组：每个元素 = 1 个独立积木的 section HTML
 */
const IMPORT_DEPTH_LIMIT = 5

export function importHasLayoutStyle(el) {
  const s = (el.getAttribute('style') || '').toLowerCase()
  return /background|border|padding|margin|width|height|display|flex|grid|position|box-shadow|border-radius|overflow|columns|column-count/.test(s)
}

export function importShouldPeel(node) {
  const kids = [...node.children]
  const style = (node.getAttribute('style') || '').toLowerCase()
  // 巨型内容容器（≥15 直接子元素 = 正文容器，装整篇内容）→ 剥壳（内容散开，内部定位容器仍保留）
  if (kids.length >= 15) return true
  // 无布局样式 → 纯文字样式壳，剥壳（text-align/font-size 等样式跟随内容）
  if (!importHasLayoutStyle(node)) return true
  // 强定位（grid/flex 结构、absolute、比例、百分比间距、grid 布局）→ 保留（拆了错位）
  if (/display:\s*(grid|flex)|position\s*:|aspect-ratio|grid-|margin[^:]*%|padding[^:]*%/.test(style)) return false
  // 非全宽百分比 width（图片宽度体系，如 50%/30%）→ 保留
  if (/width\s*:\s*\d{1,3}(\.\d+)?%/.test(style) && !/width\s*:\s*100%/.test(style)) return false
  // 弱定位（width:100%/max-width/inline-block/px 间距）→ 继续判定：独立积木上仍有效（100% 相对父容器）
  // 纯骨架容器（子元素全是 div/section）→ 剥壳（正文骨架等）
  if (kids.length && kids.every(c => c.tagName === 'SECTION' || c.tagName === 'DIV')) return true
  // 单内容壳（1 个块级内容/图片，弱定位）→ 剥壳，样式合并进内容积木
  if (kids.length === 1 && /^(P|H[1-6]|UL|OL|TABLE|BLOCKQUOTE|FIGURE|PRE|IMG)$/.test(kids[0].tagName)) return true
  // 其他（背景卡片/多内容容器/图文组合）→ 保留嵌套（保真优先）
  return false
}

// 剥壳链样式净化：过滤容器背景/边框/翻转 + 百分比 margin/padding（独立积木上错位）
export function importCleanShellStyle(s) {
  return (s || '').split(';').map(seg => {
    const t = seg.trim()
    if (/^(background|border|transform|-webkit-transform|-moz-transform|-o-transform)\b/.test(t)) return ''
    if (/^(margin|padding)\b/.test(t) && /%/.test(t)) return ''
    return seg
  }).join(';')
}

// 内容标签（img/p 等）style 净化：只清百分比 margin/padding
export function importCleanContentStyle(s) {
  return (s || '').split(';').map(seg => {
    const t = seg.trim()
    return (/^(margin|padding)\b/.test(t) && /%/.test(t)) ? '' : seg
  }).join(';')
}

export function importEscAttr(s) { return (s || '').replace(/"/g, '&quot;') }

// 返回【数组】——每个元素 = 一个独立积木的 section HTML
export function importNodeToHtml(node, depth, isRoot, inheritStyle, inContainer) {
  if (!node || node.nodeType !== 1) return []
  const tag = node.tagName.toLowerCase()
  // 1) 剥壳：根容器（isRoot）或无布局样式/纯骨架容器 → 子内容展开
  if ((tag === 'div' || tag === 'section') && (isRoot || importShouldPeel(node))) {
    let out = []
    const merged = inheritStyle
      ? inheritStyle + ';' + importCleanShellStyle(node.getAttribute('style'))
      : importCleanShellStyle(node.getAttribute('style'))
    for (const c of Array.from(node.childNodes)) {
      if (c.nodeType === 1) out = out.concat(importNodeToHtml(c, depth, false, merged, false))
      else if (c.nodeType === 3 && c.textContent.trim()) out.push(c.textContent.trim())
    }
    return out
  }
  // 2) 内容积木：非 div/section 一律整块
  if (tag !== 'div' && tag !== 'section') {
    let t = node.outerHTML.trim()
    if (!t) return []
    t = t.replace(/style="([^"]*)"/g, (m, s) => 'style="' + importCleanContentStyle(s) + '"')
    const style = inContainer
      ? (node.getAttribute('style') || '')
      : (inheritStyle ? `margin:6px 0;${inheritStyle}` : 'margin:6px 0;')
    return [`<section style="${importEscAttr(style)}">${t}</section>`]
  }
  // 3) 深度保护
  if (depth >= IMPORT_DEPTH_LIMIT) {
    return [`<section style="${importEscAttr(importCleanShellStyle(node.getAttribute('style')))}">${node.innerHTML}</section>`]
  }
  // 4) 强定位容器 → 保留为【容器积木】
  let inner = ''
  for (const c of Array.from(node.childNodes)) {
    if (c.nodeType === 1) inner += importNodeToHtml(c, depth + 1, false, '', true).join('')
    else if (c.nodeType === 3 && c.textContent.trim()) inner += c.textContent
  }
  const selfStyle = node.getAttribute('style') || ''
  return [`<section style="${importEscAttr(selfStyle)}">${inner}</section>`]
}

// 便捷入口：HTML 字符串 → 积木 section 数组
export function splitHtmlToBlocks(html) {
  const doc = new DOMParser().parseFromString(html || '', 'text/html')
  const root = doc.body
  // 剥掉 body 的包装，直接把根内容展开
  const blocks = []
  for (const c of Array.from(root.childNodes)) {
    if (c.nodeType === 1) blocks.push(...importNodeToHtml(c, 0, true, '', false))
    else if (c.nodeType === 3 && c.textContent.trim()) blocks.push(c.textContent.trim())
  }
  return blocks.filter(Boolean)
}
