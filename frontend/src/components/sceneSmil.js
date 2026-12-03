/**
 * 场景画板 → SVG + SMIL（第 56 批 C2）
 *
 * 问题：场景/画板的图层动画一直是「<style>@keyframes + 内联 animation」的纯 CSS，
 * 而微信公众号**整段丢弃 <style>**，于是"编辑器里会动、发出去不动"。
 *
 * 做法：把整块画板渲染成**一个 <svg viewBox>**，图层用 x/y 定位（不用 position:absolute），
 * 动画转成微信唯一认的 SMIL 原语：
 *   opacity              → <animate attributeName="opacity">
 *   位移                 → <animateTransform type="translate">
 *   缩放                 → <animateTransform type="scale">（外层 g 做中心补偿）
 *   旋转                 → <animateTransform type="rotate">（values 里带 cx cy）
 *
 * 只转译**确定能对上**的通道；3D（perspective/rotateX/rotateY）、skew、width/height、
 * background-position、stroke-dashoffset、filter 等一律**保留静态外观并报告**（degraded），
 * 不做"看起来动了其实错位"的伪转译。
 *
 * 关键一条：元素的 opacity/位置属性写**终态**，动画只是从初值演到终态。
 * 这样即使某个客户端把 SMIL 也剥了，内容仍然可见（不会停在 opacity:0 上变成空白）。
 */
import { SHAPE_TYPES, shapeSvg, shapeAttrs } from './shapes.js'
import { ANIM_PRESETS } from './animPresets.js'
import { compileLayerSmilParts } from './compileSmil.js'

const n = v => (Math.round(Number(v) * 100) / 100).toString()
const escXml = s => String(s ?? '')
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

/** CSS 缓动 → SMIL keySplines（拿不到就退回线性，并在报告里说明） */
const SPLINES = {
  linear: '0 0 1 1',
  ease: '0.25 0.1 0.25 1',
  'ease-in': '0.42 0 1 1',
  'ease-out': '0 0 0.58 1',
  'ease-in-out': '0.42 0 0.58 1',
}

/** 长度值 → px（支持 %，按图层宽/高换算） */
function lenPx(v, base) {
  const m = /^(-?[\d.]+)(px|%)?$/.exec(String(v ?? '').trim())
  if (!m) return 0
  const num = parseFloat(m[1])
  return m[2] === '%' ? (num / 100) * base : num
}

/** 解析一条 transform 串 → 通道值；不可转译的函数记进 bad */
function parseTransform(str, w, h) {
  const out = { tx: 0, ty: 0, sx: 1, sy: 1, rot: 0 }
  const bad = []
  const re = /([a-zA-Z0-9]+)\(([^)]*)\)/g
  let m
  while ((m = re.exec(String(str || '')))) {
    const name = m[1]
    const args = (m[2] || '').split(/[,\s]+/).filter(s => s !== '')
    if (name === 'translate') {
      out.tx += lenPx(args[0], w)
      out.ty += lenPx(args[1] ?? 0, h)
    } else if (name === 'translateX') {
      out.tx += lenPx(args[0], w)
    } else if (name === 'translateY') {
      out.ty += lenPx(args[0], h)
    } else if (name === 'scale') {
      const a = parseFloat(args[0])
      const b = args[1] !== undefined ? parseFloat(args[1]) : a
      if (!isNaN(a)) { out.sx *= a; out.sy *= isNaN(b) ? a : b }
    } else if (name === 'rotate' || name === 'rotateZ') {
      const a = parseFloat(args[0])
      if (!isNaN(a)) out.rot += a
    } else if (name === 'none') {
      /* 相当于单位变换 */
    } else {
      // perspective / rotateX / rotateY / matrix / skewX / skewY：二维 SMIL 表达不了
      bad.push(name)
    }
  }
  return { ...out, bad }
}

/** 不可转译的 CSS 属性名（保留静态外观） */
const UNSUPPORTED_PROPS = new Set([
  'width', 'height', 'backgroundPosition', 'strokeDashoffset', 'filter',
  'clipPath', 'boxShadow', 'color', 'backgroundColor', 'borderRadius', 'letterSpacing',
])

function timing(anim, nVals) {
  const trig = anim.trigger || 'auto'
  const delay = Math.max(0, Number(anim.delay) || 0) / 1000
  const dur = Math.max(0.01, (Number(anim.duration) || 1000) / 1000)
  const count = anim.count
  const begin = trig === 'click' ? `click${delay > 0 ? `+${n(delay)}s` : ''}`
    : trig === 'hover' ? `mouseenter${delay > 0 ? `+${n(delay)}s` : ''}`
      : `${n(delay)}s`
  // 事件触发演完回初态（和积木板 compileSmil 的口径一致：click/hover → remove）
  const fill = (trig === 'click' || trig === 'hover') ? 'remove' : 'freeze'
  let repeat = ''
  if (count === -1 || count === 'infinite' || anim.loop) repeat = ' repeatCount="999"'
  else if (Number(count) > 1) repeat = ` repeatCount="${Math.round(Number(count))}"`
  const sp = SPLINES[String(anim.easing || 'ease').trim()]
  const spline = sp && nVals > 1 ? ` calcMode="spline" keySplines="${Array(nVals - 1).fill(sp).join(';')}"` : ''
  return { begin, dur, fill, repeat, spline, degradedEasing: !sp }
}

/**
 * 图层动画 → 五条通道序列（opacity / x / y / scale / rotate）
 *
 * ⚠️ 这里必须认全四种真实数据形态 —— 只认一种就会"静默不出动画"（本批踩过）：
 *   a) `anim.effect` 预设 id（图层动画最常见的存法，预设关键帧是 `{p, css}`）
 *   b) `anim.keyframes` 单属性帧 `{prop:'x|y|scale|rotate|opacity', time:ms, value}`（AE 式，现行模型）
 *   c) `anim.keyframes` 旧全属性帧 `{p, props:{x,y,scale,rotate,opacity}}`
 *   d) `anim.keyframes` 预设形帧 `{p, css:{transform, opacity}}`
 */
function resolveChannels(anim, w, h) {
  const a = anim || {}
  const degraded = new Set()
  const dur = Math.max(1, Number(a.duration) || 1000)
  const series = { opacity: [], x: [], y: [], scale: [], rotate: [] }
  const push = (key, t, v) => { if (v === undefined || v === null || isNaN(v)) return; series[key].push({ t, v: Number(v) }) }
  const kfs = (a.keyframes || []).filter(k => k && typeof k === 'object')

  const eatCss = (css, t) => {
    if (!css) return
    if (css.opacity !== undefined) push('opacity', t, parseFloat(css.opacity))
    if (css.transform !== undefined) {
      const tf = parseTransform(css.transform, w, h)
      ;(tf.bad || []).forEach(b => degraded.add(b))
      push('x', t, tf.tx); push('y', t, tf.ty)
      push('scale', t, tf.sx); push('rotate', t, tf.rot)
    }
    Object.keys(css).forEach(key => {
      if (key === 'opacity' || key === 'transform') return
      if (UNSUPPORTED_PROPS.has(key)) degraded.add(key)
    })
  }

  if (!kfs.length) {
    const preset = a.effect && ANIM_PRESETS[a.effect]
    if (!preset) return null
    ;(preset.keyframes || []).forEach(k => eatCss(k.css, (Number(k.p) || 0) / 100 * dur))
    return { dur, series, degraded: [...degraded] }
  }

  const isSingle = kfs[0].prop !== undefined && kfs[0].time !== undefined
  const isProps = !isSingle && kfs[0].props !== undefined
  kfs.forEach(k => {
    if (isSingle) {
      const t = Number(k.time) || 0
      const key = String(k.prop || '')
      if (['opacity', 'x', 'y', 'scale', 'rotate'].includes(key)) push(key, t, k.value)
      else degraded.add(key || 'unknown')
      return
    }
    const t = (Number(k.p) || 0) / 100 * dur
    if (isProps) {
      const pr = k.props || {}
      ;['opacity', 'x', 'y', 'scale', 'rotate'].forEach(key => push(key, t, pr[key]))
      return
    }
    eatCss(k.css, t)
  })
  return { dur, series, degraded: [...degraded] }
}

const DEFAULTS = { opacity: 1, x: 0, y: 0, scale: 1, rotate: 0 }

/** 某时刻采样：首帧前取默认值、末帧后保持末值、中间线性（与编辑器 CSS 的口径一致） */
function sampleAt(list, t, def) {
  if (!list || !list.length) return def
  const s = list.every((p, i) => i === 0 || p.t >= list[i - 1].t) ? list : [...list].sort((p, q) => p.t - q.t)
  if (t < s[0].t) return def
  const last = s[s.length - 1]
  if (t >= last.t) return last.v
  for (let i = 0; i < s.length - 1; i++) {
    const a = s[i]
    const b = s[i + 1]
    if (t >= a.t && t <= b.t) {
      const span = b.t - a.t
      return span <= 0 ? b.v : a.v + (b.v - a.v) * ((t - a.t) / span)
    }
  }
  return last.v
}

/**
 * 图层动画 → SMIL 片段
 * 返回 { trans, outer, outerScale, other, used[], degraded[], initialOpacity }
 */
function keyframesToSmil(layer) {
  const a = (layer && layer.anim) || {}
  const w = layer.w || 120
  const h = layer.h || 90
  const empty = { trans: '', outer: '', outerScale: '', other: '', used: [], degraded: [], initialOpacity: 1 }
  const ch = resolveChannels(a, w, h)
  if (!ch) return empty

  // 时间网格：所有通道的时间点并集 + 首尾（SMIL keyTimes 必须首 0 末 1）
  const set = new Set([0, ch.dur])
  Object.values(ch.series).forEach(list => (list || []).forEach(p => set.add(Math.max(0, Math.min(ch.dur, p.t)))))
  const times = [...set].sort((p, q) => p - q)
  if (times.length < 2) return empty
  const keyTimes = times.map(t => n(t / ch.dur))
  keyTimes[0] = '0'
  keyTimes[keyTimes.length - 1] = '1'

  const vals = {}
  Object.keys(DEFAULTS).forEach(k => { vals[k] = times.map(t => sampleAt(ch.series[k], t, DEFAULTS[k])) })

  const varies = arr => arr.some(v => Math.abs(v - arr[0]) > 0.0005)
  const t = timing(a, keyTimes.length)
  const degraded = new Set(ch.degraded || [])
  if (t.degradedEasing) degraded.add('easing')

  const kt = ` keyTimes="${keyTimes.join(';')}"`
  const common = ` dur="${n(t.dur)}s" begin="${t.begin}" fill="${t.fill}"${t.repeat}${t.spline}`
  const out = { ...empty, degraded: [...degraded] }

  // 透明度（放进内容元素里）
  if (varies(vals.opacity)) {
    const fixed = vals.opacity.map(v => Math.max(0, Math.min(1, v)))
    out.other = `<animate attributeName="opacity" values="${fixed.map(n).join(';')}"${kt}${common}/>`
    out.used.push('opacity')
  }
  // 位移
  if (varies(vals.x) || varies(vals.y)) {
    out.trans = `<animateTransform attributeName="transform" type="translate" values="${
      times.map((_, i) => `${n(vals.x[i])} ${n(vals.y[i])}`).join(';')}"${kt}${common}/>`
    out.used.push('translate')
  }
  // 缩放（绕图层中心，外层 g 做中心补偿 —— 见 sceneLayerToSvg）
  if (varies(vals.scale)) {
    out.outerScale = `<animateTransform attributeName="transform" type="scale" values="${
      vals.scale.map(v => `${n(v)} ${n(v)}`).join(';')}"${kt}${common}/>`
    out.used.push('scale')
  }
  // 旋转（values 里直接带中心点，不需要包装 g）
  if (varies(vals.rotate)) {
    const cx = n((layer.x || 0) + w / 2)
    const cy = n((layer.y || 0) + h / 2)
    out.outer = `<animateTransform attributeName="transform" type="rotate" values="${
      vals.rotate.map(v => `${n(v)} ${cx} ${cy}`).join(';')}"${kt}${common}/>`
    out.used.push('rotate')
  }
  // 终态透明度：SMIL 被剥掉时也不至于空白
  out.initialOpacity = vals.opacity[vals.opacity.length - 1]
  return out
}

/** 按图层宽度粗略折行（中文字宽≈字号，西文≈0.55 字号）；只做显式换行 + 宽度折行 */
function wrapText(text, w, fs) {
  const raw = String(text ?? '').split(/\r?\n/)
  const perLine = Math.max(4, Math.floor(w / Math.max(6, fs)))
  const lines = []
  raw.forEach(line => {
    let cur = ''
    let units = 0
    for (const ch of line) {
      const u = /[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]/.test(ch) ? 1 : 0.55
      if (units + u > perLine && cur) { lines.push(cur); cur = ''; units = 0 }
      cur += ch
      units += u
    }
    if (cur) lines.push(cur)
  })
  return lines.length ? lines : ['']
}

/** 单个图层 → SVG 元素（SMIL 注入内容元素内部/外层 g） */
function sceneLayerToSvg(l, sp) {
  const x = Math.round(l.x || 0)
  const y = Math.round(l.y || 0)
  const ww = Math.round(l.w || 120)
  const hh = Math.round(l.h || 90)
  const opVal = l.opacity !== undefined && l.opacity < 100 ? l.opacity / 100 : 1
  const op = opVal !== 1 ? ` opacity="${n(opVal)}"` : ''
  const inner = sp.other || ''

  let content = ''
  if (l.type === 'image' && l.src) {
    content = `<image href="${escXml(l.src)}" x="${x}" y="${y}" width="${ww}" height="${hh}" preserveAspectRatio="xMidYMid slice"${op}>${inner}</image>`
  } else if (l.type === 'text') {
    const fs = l.fontSize || 16
    const lh = fs * 1.4
    const lines = wrapText(l.text, ww, fs)
    const top = y + hh / 2 - ((lines.length - 1) * lh) / 2 + fs * 0.36
    const align = l.align || 'center'
    const tx = align === 'left' ? x : align === 'right' ? x + ww : x + ww / 2
    const anchor = align === 'left' ? 'start' : align === 'right' ? 'end' : 'middle'
    const weight = l.bold ? 'bold' : 'normal'
    const tspans = lines.map((ln, i) => `<tspan x="${n(tx)}" y="${n(top + i * lh)}">${escXml(ln)}</tspan>`).join('')
    content = `<text x="${n(tx)}" y="${n(top)}" font-size="${fs}" fill="${escXml(l.color || '#333333')}" font-weight="${weight}" text-anchor="${anchor}"${op}>${tspans}${inner}</text>`
  } else if (l.type === 'svg' && l.svg) {
    const svgAttr = `x="${x}" y="${y}" width="${ww}" height="${hh}"`
    content = String(l.svg).replace(/<svg([^>]*)>/i, `<svg$1 ${svgAttr}>`)
      .replace(/<\/svg>/i, `${inner}</svg>`)
  } else if (SHAPE_TYPES.includes(l.type)) {
    const attrs = shapeAttrs(l, ww, hh)
    const shape = shapeSvg(l.type, ww, hh, l.color, l.radius)
      // ⚠️ SMIL 必须是子元素（自闭合标签里塞动画会被浏览器吞掉）
      .replace(/<([a-zA-Z]+)([^>]*)\/>/g, (m, tag, rest) => `<${tag}${rest}${attrs}${op}>${inner}</${tag}>`)
    content = `<g transform="translate(${x} ${y})">${shape}</g>`
  } else if (l.type === 'path' && l.pathD) {
    const attrs = shapeAttrs(l, ww, hh)
    content = `<g transform="translate(${x} ${y})"><path d="${escXml(l.pathD)}"${attrs}${op}>${inner}</path></g>`
  } else {
    return ''
  }

  const cx = x + ww / 2
  const cy = y + hh / 2
  // 缩放：绕图层中心 → 平移到中心、缩放、再移回（与积木板同一套包装）
  if (sp.outerScale) {
    content = `<g transform="translate(${n(cx)} ${n(cy)})"><g>${sp.outerScale}<g transform="translate(${n(-cx)} ${n(-cy)})">${content}</g></g></g>`
  }
  if (sp.trans) content = `<g>${sp.trans}${content}</g>`
  if (sp.outer) content = `<g>${sp.outer}${content}</g>`
  // 静态旋转（编辑器里设的角度）
  if (l.rotate) content = `<g transform="rotate(${n(l.rotate)} ${n(cx)} ${n(cy)})">${content}</g>`
  return content
}

/**
 * 整块场景画板 → <svg> + SMIL
 * opts.bg：画板背景色；opts.fitHeight：撑满外层固定高（否则按宽等比）
 */
export function sceneToSvg(anim, opts = {}) {
  const w = Math.round(anim.width || 640)
  const h = Math.round(anim.height || 360)
  const parts = []
  const report = []
  // 背景：调用方（Section.js）会把"样式里已是用户改过的背景"传空串来让位，
  // 所以这里用 ?? —— 空串是"明确不要"，undefined 才回落到画板自己的 bg
  const bg = opts.bg !== undefined ? opts.bg : (anim.bg || '')
  const style = `${bg ? `background:${bg};` : ''}${opts.fitHeight ? 'width:100%;height:100%;display:block;' : 'width:100%;height:auto;display:block;'}`
  ;(anim.layers || []).forEach(l => {
    if (!l || l.id === undefined || l.visible === false) return
    let sp = { trans: '', outer: '', outerScale: '', other: '', used: [], degraded: [] }
    // 积木脚本（Scratch 式）走现成编译器；自定义关键帧走本文件的 keyframesToSmil
    if (l.script && (l.script.blocks || []).length) {
      const p = compileLayerSmilParts(l)
      sp = { trans: p.trans || '', outer: p.outer || '', outerScale: p.outerScale || '', other: p.other || '', used: ['script'], degraded: [] }
    } else if (l.anim) {
      // ⚠️ 判据必须只看"有没有 anim"，不能写成 `l.anim.keyframes.length` ——
      // effect 预设（{effect:'fadeInUp'}）没有 keyframes 字段，那样会被静默跳过，
      // 而 hasSmilAnim 用的是通道解析（认得预设）→ 结果"画板转成了 svg 却一点动画都没有"。
      sp = keyframesToSmil(l)
    }
    const el = sceneLayerToSvg(l, sp)
    if (!el) return
    parts.push(el)
    if ((sp.used || []).length || (sp.degraded || []).length) {
      report.push({ id: l.id, type: l.type, used: sp.used || [], degraded: sp.degraded || [] })
    }
  })
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid meet" style="${style}">${parts.join('')}</svg>`
  return { svg, report }
}

/** 这块画板是否值得转成 SVG+SMIL（有真动画才转，纯静态保持原来的 HTML 渲染） */
export function hasSmilAnim(anim) {
  if (!anim || !Array.isArray(anim.layers)) return false
  return anim.layers.some(l => {
    if (!l || l.visible === false) return false
    if (l.script && (l.script.blocks || []).length) return true
    if (!l.anim) return false
    // 走同一套通道解析：effect 预设 / 单属性帧 / 旧 props 帧 / 预设形帧都能识别；
    // 只有 3D（flipInX 之类）或纯 width 的动画解析不出通道 → 不转（转也是静态）
    const ch = resolveChannels(l.anim, l.w || 120, l.h || 90)
    if (!ch) return false
    return Object.values(ch.series).some(list => (list || []).length >= 2)
  })
}
