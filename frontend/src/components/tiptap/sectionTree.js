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
  // 图层元数据（v3.1 D1/D2/D3）：data-sg-meta = JSON {hidden?,locked?,name?}，缺失即全部默认
  let meta = null
  try {
    const raw = sec.getAttribute('data-sg-meta')
    if (raw) {
      const m = JSON.parse(raw)
      if (m && typeof m === 'object') meta = m
    }
  } catch {}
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
  return { style, html, children, box, anim, meta }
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

// 图层元数据（v3.1 D1/D2/D3）：data-sg-meta = JSON {hidden?,locked?,name?}，缺失/非法即 null（=全部默认）
export function parseMetaAttr(raw) {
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
 * 布局模式（第 21 批 · S2 自由定位）
 * - `flow` 流式：默认，**字段缺失也按它算**（老文章零变化，红线）
 * - `offset` 偏移：声明式标记"这是个视觉变换块"（渲染与 flow+tf 相同，留给 S3 面板分组/reserve）
 * - `free` 自由：整数坐标绝对定位 + z-index，参照系 = 最近定位祖先
 */
export function normBoxMode(box) {
  const m = box && box.mode
  return (m === 'free' || m === 'offset') ? m : 'flow'
}

/**
 * free 参数归一化：坐标/尺寸一律整数 px（用户拍板的防跑偏口径），
 * 非法值 → null。x/y 缺失 → null → 调用方按 flow 处理（**绝不**默认 0,0 把积木弹到角上）。
 */
function normFree(f) {
  if (!f || typeof f !== 'object') return null
  const n = (v) => {
    if (v === null || v === undefined || v === '') return null
    const x = Number(v)
    return Number.isFinite(x) ? Math.round(x) : null
  }
  const x = n(f.x), y = n(f.y)
  if (x === null || y === null) return null
  return { x, y, w: n(f.w), h: n(f.h), z: n(f.z) }
}

/**
 * box → CSS（合并进 style 尾部；flex 子项用 flex:0 0 覆盖 flex-basis，普通块用 width）
 * box 字段：w/h/minH/mt/mr/mb/ml/pt/pr/pb/pl（px 数字），overflow('hidden')，
 *           mode('flow'|'offset'|'free') + free{x,y,w,h,z}（第 21 批）
 * @param {boolean} vCenter  固定高度时内容垂直居中（仅安全场景调用方传 true）
 */
export function boxToCss(box, vCenter) {
  if (!box || typeof box !== 'object') return ''
  const px = (v) => (v === null || v === undefined || v === '') ? null : (typeof v === 'number' ? `${v}px` : String(v))
  const parts = []
  // ── 自由定位（第 21 批）────────────────────────────────────────
  // 只写声明、不算像素：left/top 是整数 px，浏览器负责落地（防跑偏六约束的 1/3 条）。
  // 流式专属声明（flex/width/margin/minH）一律不发 —— 绝对定位下 margin 会二次偏移。
  // 定位父级由渲染链保证：顶层 = 白板 div（模板恒 relative），嵌套 = 父 section
  // （mergeBoxStyle 见有 free 子积木就补 /*sg:rel*/position:relative）。
  const free = normBoxMode(box) === 'free' ? normFree(box.free) : null
  if (free) {
    parts.push('position:absolute')
    parts.push(`left:${free.x}px`)
    parts.push(`top:${free.y}px`)
    if (free.w != null) parts.push(`width:${free.w}px`)
    if (free.h != null) parts.push(`height:${free.h}px`)
    if (free.z != null) parts.push(`z-index:${free.z}`)
  } else {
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
  }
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
  // overflow:hidden：流式看 box.h；自由定位看 free.h（有固定高才裁）
  if (box.overflow === 'hidden' && !(free ? free.h != null : px(box.h))) parts.push('overflow:hidden')

  // ── 变换（第 19 批）────────────────────────────────────────
  // rotate 精度 0.1°（用户拍板"算到小数点后一位，剩下的约掉"），其余一律取整。
  // ⚠️ transform 按 CSS 规范**不改变布局占位** → 旋转后视觉上会盖住邻居，
  //    这是语义而非 bug（Figma 同行为）。要"不重叠"请用位置/尺寸自行调开。
  // ⚠️ 带变换的积木**不参与嵌套传导**（nestedFit 里已豁免），因为 rect 会变成外接矩形。
  const tf = box.tf
  if (tf) {
    const deg = Math.round((Number(tf.rotate) || 0) * 10) / 10
    const norm = ((deg % 360) + 360) % 360
    const sx = tf.flipX ? -1 : 1
    const sy = tf.flipY ? -1 : 1
    const tfs = []
    if (norm !== 0) tfs.push(`rotate(${deg}deg)`)
    if (sx !== 1 || sy !== 1) tfs.push(`scale(${sx},${sy})`)
    if (tfs.length) {
      parts.push(`transform:${tfs.join(' ')}`)
      parts.push('transform-origin:center')   // 不锁中心的话，转完视觉位置会跑
    }
    const op = Number(tf.opacity)
    if (!Number.isNaN(op) && op >= 0 && op < 1) {
      parts.push(`opacity:${Math.round(op * 100) / 100}`)
    }
  }

  return parts.join(';')
}

/**
 * 基础 style + box 合并（box 片段在后，同属性后者生效；去掉基础样式尾部分号避免 ;;）
 * @param {object} [opts.children] 子积木数组（决定是否自动垂直居中；第 21 批起还决定
 *   是否补定位基准——有 free 子积木时父级必须 position:relative，否则绝对定位没有参照系）
 */
export function mergeBoxStyle(base, box, opts = {}) {
  const css = boxToCss(box, !!(box && (box.h || box.minH) && canVerticalCenter(base, opts.children)))
  let out = [ (base || '').replace(/;+\s*$/, ''), css ].filter(Boolean).join(';')
  // ── 自由定位的定位父级（第 21 批）──────────────────────────────
  // 用带注释的标记片段发出，好处：unbakeBoxStyle 能精确剥掉 → HTML 导入 round-trip
  // 不会把 position:relative 沉淀进 base style；注释在 style 属性里合法，导出无害。
  const kids = Array.isArray(opts.children) ? opts.children : []
  const hasFreeKid = kids.some((c) => normBoxMode(parseBox(c && c.box)) === 'free')
  if (hasFreeKid && !/position\s*:\s*relative/i.test(out)) {
    out = out ? `${out};/*sg:rel*/position:relative` : '/*sg:rel*/position:relative'
  }
  return out || null
}

/**
 * 积木外层 style 的**权威算法**——NodeView 渲染与 store 的 DOM 兜底同步共用同一份，防两处漂移：
 *   mergeBoxStyle(style, box, {children}) + 动画内联片段（auto/loop/delay 的 animation + 预设附加样式）
 * 与 SectionNodeView.nodeStyle 的合成口径逐行一致；返回 '' = 不该有内联样式（调用方移除 style 属性）。
 * @param {object} data { style, box, children, anim }——box/anim 传 JSON 字符串或已解析对象都行
 */
export function blockStyleString(data) {
  if (!data || typeof data !== 'object') return ''
  const base = mergeBoxStyle(data.style, parseBox(data.box), {
    children: Array.isArray(data.children) ? data.children : [],
  }) || ''
  const anim = (data.anim && typeof data.anim === 'object') ? data.anim : parseAnimAttr(data.anim)
  const animCss = anim ? animToCss(anim) : null
  let out = base
  if (animCss) {
    // auto/loop/delay：内联 animation（独立属性，微信兼容）；click/hover 由 class 规则驱动
    if (anim.trigger !== 'click' && anim.trigger !== 'hover' && animCss.animCss) {
      out = out ? `${out};${animCss.animCss}` : animCss.animCss
    }
    // 预设附加样式（打字效果的 overflow/white-space）始终内联
    if (animCss.extraCss) {
      out = out ? `${out};${animCss.extraCss}` : animCss.extraCss
    }
  }
  return out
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
  let out = style
  if (target) out = out.replace(target, '')
  // 第 21 批：父级定位基准标记也要剥掉。不剥的话它会在"保存→重开"里沉淀进 base style，
  // 之后子积木改回流式，position:relative 也永远跟着父级（数据脏 + 语义失真）。
  out = out.replace(/;?\s*\/\*sg:rel\*\/position\s*:\s*relative/gi, '')
  return out.replace(/^\s*;+/, '').replace(/;\s*;/g, ';').trim() || null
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
  const metaAttr = data.meta ? ` data-sg-meta="${escapeAttr(JSON.stringify(data.meta))}"` : ''
  return `<section${styleAttr}${boxAttr}${animAttr}${metaAttr}>${html}${childrenHtml}</section>`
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
  const metaAttr = data.meta ? ` data-sg-meta="${escapeAttr(JSON.stringify(data.meta))}"` : ''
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
  return `<section${finalStyleAttr}${boxAttr}${animAttr}${metaAttr}${pathAttr}>${body}</section>`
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
    meta: parseMetaAttr(node.attrs.meta),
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
        meta: parseMetaAttr(node.attrs.meta),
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

