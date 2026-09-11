/**
 * 积木树工具
 *
 * 积木（组件）以原子节点存在 ProseMirror 文档中（atom，内部 HTML 永不被 PM 解析），
 * 嵌套关系不存 PM 树，而是存在节点 attrs.children（JSON 数组）里。
 *
 * 注意：本文件依赖 animPresets.js（动画生成器），animPresets.js 不依赖本文件（无循环依赖）
 */

import { animToCss, animToStyleBlock, sceneToHtml, svgboardToHtml, scratchToSvg } from '../animPresets.js'

/**
 * 树节点数据格式：{ style, html, children: [...] }
 *  - style:   section 标签的 style 属性（可被颜色面板修改）
 *  - html:    section 内部 HTML（非 section 子元素，原样保存、原样渲染）
 *  - children: 嵌套子积木数组（递归同构）
 */

let uidCounter = 0

function nextUid() {
  return ++uidCounter
}

/* ================= 解析 ================= */

/**
 * 解析单个 <section> 元素 → { style, html, children, box, anim }
 */
export function parseSectionElement(sec) {
  const box = parseBox(sec.getAttribute('data-box'))
  const anim = parseAnimAttr(sec.getAttribute('data-anim'))
  const style = unbakeBoxStyle(sec.getAttribute('style'), box)
  let html = ''
  const children = []
  for (const child of Array.from(sec.childNodes)) {
    if (child.nodeType === 1 && child.tagName === 'SECTION') {
      children.push(parseSectionElement(child))
    } else {
      html += child.outerHTML !== undefined ? child.outerHTML : (child.textContent || '')
    }
  }
  return { style, html, children, box, anim }
}

/**
 * 解析任意 HTML 片段 → { html, children }
 * （把片段里的顶层 section 拆成 children，其余原样保留为 html）
 */
export function parseSectionFragment(html) {
  const wrap = document.createElement('div')
  wrap.innerHTML = html || ''
  let textHtml = ''
  const children = []
  for (const child of Array.from(wrap.childNodes)) {
    if (child.nodeType === 1 && child.tagName === 'SECTION') {
      children.push(parseSectionElement(child))
    } else {
      textHtml += child.outerHTML !== undefined ? child.outerHTML : (child.textContent || '')
    }
  }
  return { html: textHtml, children }
}

/**
 * 解析组件模板 HTML（首层必须是 <section>）→ { style, html, children } | null
 */
export function parseSectionHtml(html) {
  const wrap = document.createElement('div')
  wrap.innerHTML = html || ''
  const sec = wrap.querySelector(':scope > section')
  if (!sec) return null
  return parseSectionElement(sec)
}

/**
 * 解析动画 attr（防御：可能不是合法 JSON 字符串）
 */
export function parseAnimAttr(raw) {
  if (typeof raw !== 'string' || !raw) return null
  try {
    const obj = JSON.parse(raw)
    return obj && typeof obj === 'object' ? obj : null
  } catch {
    return null
  }
}

/* ================= 序列化 ================= */

function escapeAttr(s) {
  return String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;')
}

/**
 * HTML → 纯文本（复制积木时写进剪贴板 text/plain：外部粘贴得到干净文字，不是代码）
 */
export function extractPlainText(html) {
  const wrap = document.createElement('div')
  wrap.innerHTML = html || ''
  return (wrap.textContent || '').replace(/\s+/g, ' ').trim()
}

/**
 * 从积木内部 HTML 删除指定 src 的 img 标签（图片级删除/剪切用）
 * 只删 img 标签本身，不动其他内容；src 精确匹配
 */
export function removeImgBySrc(html, src) {
  if (!html || !src) return html
  // 兼容 src 在 HTML 原文中被转义（data URL/svg 里的 & 会写成 &amp;），
  // 先试原样，再试转义版本
  const variants = [src, src.replace(/&/g, '&amp;')]
  let out = html
  for (const v of variants) {
    const esc = v.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    const re = new RegExp(`<img[^>]*src=["']${esc}["'][^>]*>`, 'gi')
    if (re.test(out)) {
      out = out.replace(re, '')
      break
    }
  }
  return out
}

/* ================= 清理 ================= */

/* ================= box（尺寸锁定） ================= */

/**
 * 固定高度/最小高度时是否自动垂直居中内容
 * 安全条件：无子积木（布局容器不居中）+ 基础样式没有 display:flex（横排模板不覆盖）
 */
export function canVerticalCenter(style, children) {
  if (children && children.length) return false
  if (style && /display\s*:\s*flex/i.test(style)) return false
  return true
}

/**
 * box → CSS（合并进 style 尾部；flex 子项用 flex:0 0 覆盖 flex-basis，普通块用 width）
 * box 字段：w/h/minH/mt/mr/mb/ml/pt/pr/pb/pl（px 数字），overflow('hidden')
 * @param {boolean} vCenter  固定高度时内容垂直居中（仅安全场景调用方传 true）
 */
export function boxToCss(box, vCenter) {
  if (!box || typeof box !== 'object') return ''
  const px = (v) => (v === null || v === undefined || v === '') ? null : (typeof v === 'number' ? `${v}px` : String(v))
  const parts = []
  const w = px(box.w)
  if (w) { parts.push(`flex:0 0 ${w}`, `width:${w}`) }
  const h = px(box.h)
  if (h) {
    parts.push(`height:${h}`)
    if (vCenter) parts.push('display:flex;flex-direction:column;justify-content:center')
    // PS 式裁剪：固定高度下内容超出即隐藏（不溢出到框外）
    parts.push('overflow:hidden')
  }
  const minH = px(box.minH)
  if (minH) {
    parts.push(`min-height:${minH}`)
    if (vCenter) parts.push('display:flex;flex-direction:column;justify-content:center')
  }
  const mt = px(box.mt); if (mt) parts.push(`margin-top:${mt}`)
  const mr = px(box.mr); if (mr) parts.push(`margin-right:${mr}`)
  const mb = px(box.mb); if (mb) parts.push(`margin-bottom:${mb}`)
  const ml = px(box.ml); if (ml) parts.push(`margin-left:${ml}`)
  // 内边距（padding）：框内内容到边框的留白
  const pt = px(box.pt); if (pt) parts.push(`padding-top:${pt}`)
  const pr = px(box.pr); if (pr) parts.push(`padding-right:${pr}`)
  const pb = px(box.pb); if (pb) parts.push(`padding-bottom:${pb}`)
  const pl = px(box.pl); if (pl) parts.push(`padding-left:${pl}`)
  // 圆角（四角独立）
  const brCss = borderRadiusCss(box.br, box.corners)
  if (brCss) parts.push(brCss)
  // 阴影（外/内、大小、偏移、透明度、颜色）
  const sh = box.shadow
  if (sh && sh.type && sh.type !== 'none') {
    const inset = sh.type === 'inset' ? 'inset ' : ''
    const x = Number(sh.x) || 0
    const y = Number(sh.y) || 0
    const blur = Number(sh.blur) || 0
    const op = Math.min(1, Math.max(0, Number(sh.opacity) ?? 0.2))
    parts.push(`box-shadow:${inset}${x}px ${y}px ${blur}px rgba(${hexToRgb(sh.color)},${op})`)
  }
  if (box.overflow === 'hidden' && !h) parts.push('overflow:hidden')
  return parts.join(';')
}

/**
 * 基础 style + box 合并（box 片段在后，同属性后者生效；去掉基础样式尾部分号避免 ;;）
 * @param {object} [opts.children] 子积木数组（决定是否自动垂直居中）
 */
export function mergeBoxStyle(base, box, opts = {}) {
  const css = boxToCss(box, !!(box && (box.h || box.minH) && canVerticalCenter(base, opts.children)))
  if (!css) return base || null
  const cleanBase = (base || '').replace(/;+\s*$/, '')
  return [cleanBase, css].filter(Boolean).join(';')
}

/**
 * data-box / attrs.box → box 对象（字符串或对象都接受）
 */
export function parseBox(raw) {
  if (!raw) return null
  if (typeof raw === 'object') return raw && typeof raw === 'object' ? raw : null
  try {
    const obj = JSON.parse(raw)
    return obj && typeof obj === 'object' ? obj : null
  } catch { return null }
}

/**
 * 从已合并 style 中还原基础样式（移除 boxToCss 生成的片段 → round-trip 无损）
 * 先试"最大片段"（含垂直居中）：bake 时居中过 → 完整移除；
 * 匹配不到再试"普通片段"（bake 时是布局容器没居中 → 只移除普通片段）
 */
export function unbakeBoxStyle(style, box) {
  if (!style) return null
  const full = boxToCss(box, true)
  const plain = boxToCss(box, false)
  let target = null
  if (full && style.includes(full)) target = full
  else if (plain && style.includes(plain)) target = plain
  if (!target) return style
  return style.replace(target, '').replace(/;\s*;/g, ';').trim() || null
}

/**
 * 替换积木 html 中某张图片的 src（按旧 src 精确匹配，找不到则替换第一张）
 * 返回新 html；无 img 返回 null
 */
export function replaceImgSrcInHtml(html, oldSrc, newSrc) {
  if (!html || typeof html !== 'string') return null
  const doc = new DOMParser().parseFromString(html, 'text/html')
  const imgs = doc.querySelectorAll('img')
  if (!imgs.length) return null
  let target = null
  if (oldSrc) {
    for (const img of imgs) {
      const s = img.getAttribute('src') || ''
      if (s === oldSrc || s.endsWith(oldSrc)) { target = img; break }
    }
  }
  if (!target) target = imgs[0]
  target.setAttribute('src', newSrc)
  return doc.body.innerHTML
}

/**
 * 给积木 html 内所有 <img> 设置/清除圆角（图片块的圆角实际作用在 img 上）
 * 返回新 html；无 img 或未变化返回 null
 */
export function setImgRadiusInHtml(html, br, corners) {
  if (!html || typeof html !== 'string') return null
  const doc = new DOMParser().parseFromString(html, 'text/html')
  const imgs = doc.querySelectorAll('img')
  if (!imgs.length) return null
  const radius = borderRadiusCss(br, corners)
  let changed = false
  imgs.forEach(img => {
    const st = (img.getAttribute('style') || '').split(';').filter(d => d.trim() && !/^\s*border-radius/i.test(d))
    if (radius) st.push(radius)
    img.setAttribute('style', st.join(';'))
    changed = true
  })
  return changed ? doc.body.innerHTML : null
}

/**
 * 圆角 CSS（四角独立）：corners = [左上, 右上, 右下, 左下]
 * 数值数组：每角自己的圆角 px（0=方角）；布尔数组（旧数据）：true→br, false→0；缺省：全角 br
 */
export function borderRadiusCss(br, corners) {
  const base = (typeof br === 'number' ? br : parseInt(br, 10)) || 0
  let v = null
  if (Array.isArray(corners) && corners.length === 4) {
    v = corners.map(c => {
      if (typeof c === 'number') return Math.max(0, c || 0)
      return c ? base : 0 // 旧布尔数据兼容
    })
  } else if (base) {
    v = [base, base, base, base]
  }
  if (!v || v.every(x => x === 0)) return ''
  if (v.every(x => x === v[0])) return `border-radius:${v[0]}px`
  return `border-radius:${v[0]}px ${v[1]}px ${v[2]}px ${v[3]}px`
}

function hexToRgb(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || '').trim())
  if (!m) return '0,0,0'
  const n = parseInt(m[1], 16)
  return `${(n >> 16) & 255},${(n >> 8) & 255},${n & 255}`
}

/**
 * 清理文档里的空段落（保留 1 个兜底，防止文档无内容时报错）
 * 循环执行：PM 可能删除后自动补空段落，多轮清理直到干净（最多 5 轮）
 */
export function cleanupEmptyParagraphs(ed) {
  if (!ed || !ed.state || ed.isDestroyed) return 0
  let totalRemoved = 0
  for (let round = 0; round < 5; round++) {
    const doc = ed.state.doc
    const emptyParas = []
    let otherBlocks = false
    doc.descendants((node, pos) => {
      if (node.type.name === 'paragraph') {
        if (node.childCount === 0) emptyParas.push(pos)
        else otherBlocks = true
      } else if (!node.isText) {
        otherBlocks = true
      }
      return true
    })
    if (emptyParas.length === 0) break
    const tr = ed.state.tr
    emptyParas.sort((a, b) => b - a)
    let removed = 0
    emptyParas.forEach((pos, i) => {
      if (!otherBlocks && i === emptyParas.length - 1) return
      const node = doc.nodeAt(pos)
      if (node) {
        tr.delete(pos, pos + node.nodeSize)
        removed++
      }
    })
    if (removed === 0) break
    ed.view.dispatch(tr)
    totalRemoved += removed
  }
  return totalRemoved
}

/**
 * 「等比约束（装进去）」：给 section 内部的 <img> 补上内联的等比缩放样式
 * （微信后台拿不到 <style>/class，所以必须内联到 img 上）
 */
export function applyBoxFitImgs(html, box) {
  if (!html || !box || box.fit !== 'contain') return html
  return html.replace(/<img\b([^>]*)>/gi, (m, attrs) => {
    if (!/\bstyle\s*=/i.test(attrs)) return `<img${attrs} style="max-width:100%;height:auto;display:block;">`
    return m.replace(/\bstyle\s*=\s*"([^"]*)"/i, (mm, st) => {
      const merged = `${st.replace(/;+\s*$/, '')};max-width:100%;height:auto;display:block`
      return `style="${merged}"`
    })
  })
}

/**
 * 序列化 { style, html, children } → `<section style="...">html + children</section>`
 * 干净版（导出/保存/编辑模式用，无 data 标记）
 */
export function serializeSectionData(data) {
  if (!data || typeof data !== 'object') return '<section></section>'
  const childrenHtml = (Array.isArray(data.children) ? data.children : [])
    .map(serializeSectionData).join('')
  const box = parseBox(data.box)
  const style = mergeBoxStyle(data.style, box, { children: data.children })
  const styleAttr = style ? ` style="${escapeAttr(style)}"` : ''
  const boxAttr = box ? ` data-box="${escapeAttr(JSON.stringify(box))}"` : ''
  const animAttr = data.anim ? ` data-anim="${escapeAttr(JSON.stringify(data.anim))}"` : ''
  const html = applyBoxFitImgs(typeof data.html === 'string' ? data.html : '', box)
  return `<section${styleAttr}${boxAttr}${animAttr}>${html}${childrenHtml}</section>`
}

/**
 * 显示模式序列化：嵌套 section 带 data-sg-path（编辑器点击识别嵌套积木）
 * 只在 NodeView 显示时用；导出/保存走 serializeSectionData（干净版）
 */
export function serializeSectionDataWithPath(data, path = []) {
  if (!data || typeof data !== 'object') return '<section></section>'
  const childrenHtml = (Array.isArray(data.children) ? data.children : [])
    .map((c, i) => serializeSectionDataWithPath(c, [...path, i])).join('')
  const box = parseBox(data.box)
  const style = mergeBoxStyle(data.style, box, { children: data.children })
  const styleAttr = style ? ` style="${escapeAttr(style)}"` : ''
  const boxAttr = box ? ` data-box="${escapeAttr(JSON.stringify(box))}"` : ''
  const animAttr = data.anim ? ` data-anim="${escapeAttr(JSON.stringify(data.anim))}"` : ''
  const html = applyBoxFitImgs(typeof data.html === 'string' ? data.html : '', box)
  const pathAttr = path.length ? ` data-sg-path="${path.join('.')}"` : ''
  // 动画注入（嵌套积木没有 NodeView，显示时必须把 keyframes/style/animation 写进 HTML）：
  // styleBlock（@keyframes + click/hover 规则）+ animation 内联到 section style
  const animCss = data.anim && data.anim.trigger !== 'click' && data.anim.trigger !== 'hover' ? animToCss(data.anim) : null
  let styleStr = style ? escapeAttr(style) : ''
  if (animCss && animCss.animCss) styleStr = styleStr ? `${styleStr};${animCss.animCss}` : animCss.animCss
  if (animCss && animCss.extraCss) styleStr = styleStr ? `${styleStr};${animCss.extraCss}` : animCss.extraCss
  const styleBlock = animToStyleBlock(data.anim)
  const finalStyleAttr = styleStr ? ` style="${styleStr}"` : ''
  // 场景画板（多图层）：有图层时内容 = 图层渲染；空场景保留原 html（画板提示）
  const body = data.anim && (data.anim.type === 'scene' || data.anim.type === 'scratchboard')
    ? ((data.anim.layers && data.anim.layers.length) ? (data.anim.type === 'scratchboard' ? scratchToSvg(data.anim) : sceneToHtml(data.anim)) : html)
    : (data.anim && data.anim.type === 'svgboard' ? svgboardToHtml(data.anim) : (styleBlock || '') + html + childrenHtml)
  return `<section${finalStyleAttr}${boxAttr}${animAttr}${pathAttr}>${body}</section>`
}

/**
 * 从 PM 节点序列化 → section HTML 字符串
 */
export function serializeSectionNode(node) {
  if (!node) return ''
  return serializeSectionData({
    style: node.attrs.style,
    html: typeof node.attrs.html === 'string' ? node.attrs.html : '',
    children: parseChildrenAttr(node.attrs.children),
    box: parseBox(node.attrs.box),
    anim: parseAnimAttr(node.attrs.anim),
  })
}

/**
 * 解析 children attr（防御：可能不是合法 JSON 字符串）
 */
export function parseChildrenAttr(raw) {
  if (typeof raw !== 'string') return []
  try {
    const arr = JSON.parse(raw)
    return Array.isArray(arr) ? arr : []
  } catch {
    return []
  }
}

/* ================= 收集 ================= */

/**
 * 从编辑器收集顶层积木树（每个顶层 section 一个节点，带 uid/pos）
 */
export function collectSectionTree(ed) {
  const tree = []
  if (!ed || !ed.state) return tree
  ed.state.doc.descendants((node, pos) => {
    if (node.type.name === 'section') {
      tree.push({
        uid: nextUid(),
        pos,
        style: node.attrs.style,
        html: typeof node.attrs.html === 'string' ? node.attrs.html : '',
        children: parseChildrenAttr(node.attrs.children),
        box: parseBox(node.attrs.box),
        anim: parseAnimAttr(node.attrs.anim),
      })
      return false
    }
    return true
  })
  return tree
}

/**
 * 读取 PM 节点 → 树数据
 */
export function getSectionData(node) {
  if (!node) return null
  return {
    style: node.attrs.style,
    html: typeof node.attrs.html === 'string' ? node.attrs.html : '',
    children: parseChildrenAttr(node.attrs.children),
    box: parseBox(node.attrs.box),
    anim: parseAnimAttr(node.attrs.anim),
  }
}

/**
 * 从 section DOM 元素 → 完整树路径 + 顶层 pos（蓝框框什么就操作什么，消除选中态不一致）
 * 嵌套按 data-sg-path + 顶层索引；顶层 posAtDOM 失败时兑底 posAtCoords 中心点
 */
export function domToSectionPath(ed, el) {
  if (!ed || !ed.view || !el) return null
  let sec = el.tagName === 'SECTION' ? el : (el.closest ? el.closest('section') : null)
  if (!sec || !sec.closest('.ProseMirror')) return null
  const rel = sec.getAttribute('data-sg-path')
  const topEl = rel ? sec.closest('.sg-block') : sec
  let topPos = null
  try {
    const p = ed.view.posAtDOM(topEl, 0)
    if (p !== null && p !== undefined) topPos = p
  } catch {}
  if (topPos === null) {
    // 兑底：posAtCoords 中心点 → innermost section（嵌套不在 PM doc，解析到顶层）
    try {
      const r = sec.getBoundingClientRect()
      if (r && r.width > 0) {
        const coords = ed.view.posAtCoords({ left: r.left + r.width / 2, top: r.top + r.height / 2 })
        if (coords && coords.pos !== null) {
          const resolved = ed.state.doc.resolve(coords.pos)
          for (let d = resolved.depth; d > 0; d--) {
            if (resolved.node(d).type.name === 'section') { topPos = resolved.before(d); break }
          }
        }
      }
    } catch {}
  }
  if (topPos === null) return null
  const tree = collectSectionTree(ed)
  const idx = tree.findIndex(t => t.pos === topPos)
  if (idx < 0) return null
  return { path: rel ? [idx, ...rel.split('.').map(Number)] : [idx], topPos }
}

/* ================= 树操作 ================= */

/* ================= 路径判断 ================= */

/**
 * source 是否是 target 的后代（source 在 target 内部）
 */
export function isInside(sourcePath, targetPath) {
  if (!sourcePath || !targetPath) return false
  if (targetPath.length >= sourcePath.length) return false
  for (let i = 0; i < targetPath.length; i++) {
    if (sourcePath[i] !== targetPath[i]) return false
  }
  return true
}

/**
 * 按路径取节点：path = [顶层索引, 子索引, ...]
 */
export function getByPath(tree, path) {
  let node = null
  let arr = tree
  for (let k = 0; k < (path || []).length; k++) {
    const i = path[k]
    if (!arr || i >= arr.length) return null
    node = arr[i]
    arr = node.children
  }
  return node
}

/**
 * 按对象引用找路径（=== 比较，用于移除节点后重新定位目标）
 */
export function findPathByRef(tree, node, prefix = []) {
  for (let i = 0; i < tree.length; i++) {
    const item = tree[i]
    if (item === node) return [...prefix, i]
    if (item.children && item.children.length) {
      const found = findPathByRef(item.children, node, [...prefix, i])
      if (found) return found
    }
  }
  return null
}

/**
 * 按 uid 找路径（递归）
 */
export function findPathByUid(tree, uid, prefix = []) {
  for (let i = 0; i < tree.length; i++) {
    const item = tree[i]
    if (item.uid === uid) return [...prefix, i]
    if (item.children && item.children.length) {
      const found = findPathByUid(item.children, uid, [...prefix, i])
      if (found) return found
    }
  }
  return null
}

/**
 * 按 uid 移除节点 → { tree, item, parentPath }
 */
export function removeByUid(tree, uid, parentPath = []) {
  for (let i = 0; i < tree.length; i++) {
    const item = tree[i]
    if (item.uid === uid) {
      const removed = tree.splice(i, 1)[0]
      return { tree, item: removed, parentPath }
    }
    if (item.children && item.children.length) {
      const res = removeByUid(item.children, uid, [...parentPath, i])
      if (res) return res
    }
  }
  return null
}

/**
 * 在目标路径处插入节点，返回插入后的路径
 * @param opts.asChild  true=作为目标的子积木（追加到末尾）；false=与目标同级
 * @param opts.before   true=插到目标前面；false=插到目标后面（asChild 时忽略）
 */
export function insertAtPath(tree, targetPath, opts, item) {
  const { asChild = false, before = true } = opts || {}
  if (!targetPath || !targetPath.length) {
    tree.push(item)
    return [tree.length - 1]
  }
  const parentPath = targetPath.slice(0, -1)
  const idx = targetPath[targetPath.length - 1]
  const parent = parentPath.length ? getByPath(tree, parentPath) : null
  const arr = parent ? parent.children : tree
  if (!arr) {
    tree.push(item)
    return [tree.length - 1]
  }
  if (asChild) {
    const target = arr[idx]
    if (target && target.children) {
      // before=true（拖到行上方）→ 嵌套到目标 children 开头（内容上面）；否则末尾（内容下面）
      if (before) {
        target.children.unshift(item)
        return [...targetPath, 0]
      }
      target.children.push(item)
      return [...targetPath, target.children.length - 1]
    }
    arr.splice(idx + 1, 0, item)
    return [...parentPath, idx + 1]
  }
  const insertIdx = before ? idx : idx + 1
  arr.splice(insertIdx, 0, item)
  return [...parentPath, insertIdx]
}

/* ================= 重建 ================= */

/**
 * 把积木树写回编辑器（顶层顺序 = 树的顺序，只改 attrs，不动文档结构）
 */
export function rebuildSections(ed, tree) {
  if (!ed || !ed.state) return
  const tr = ed.state.tr
  const positions = []
  ed.state.doc.descendants((node, pos) => {
    if (node.type.name === 'section') { positions.push(pos); return false }
    return true
  })
  positions.forEach((pos, i) => {
    const item = tree[i]
    if (!item) return
    tr.setNodeMarkup(pos, null, {
      style: item.style,
      html: item.html,
      children: JSON.stringify(item.children || []),
      box: item.box ? JSON.stringify(item.box) : null,
      anim: item.anim ? JSON.stringify(item.anim) : null,
    })
  })
  ed.view.dispatch(tr)
}

/**
 * 顶层删除（结构变化）：直接删除 PM 节点
 */
export function deleteTopLevel(ed, pos) {
  if (!ed || !ed.state) return
  const node = ed.state.doc.nodeAt(pos)
  if (!node) return
  ed.commands.deleteRange({ from: pos, to: pos + node.nodeSize })
}

