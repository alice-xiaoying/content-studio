/**
 * Scratch 式积木脚本编译器：积木树 → 公众号兼容 CSS
 *
 * 核心转译策略：
 * - 动作积木生成"只写 to 帧"的 @keyframes（省略 0% → 从元素当前状态过渡，串行动画自动衔接）
 * - 顺序执行：animation-delay 累加串联
 * - wait：delay += 秒数
 * - repeat/forever：内部序列合并为一个 @keyframes，iteration-count = N / infinite
 * - parallel：多动画逗号合并（animation-name: a, b 独立属性写法，微信兼容）
 * - 触发：onAuto=直接挂 / onHover=:hover / onClick=纯 CSS checkbox hack（公众号可点）
 */
import { BLOCK_DEFS, defaultParams } from './blockDefs.js'

function objToCss(css) {
  return Object.entries(css || {}).map(([k, v]) => `${k}:${v}`).join(';')
}

/** 动作积木 → { kf:[{p,css}], dur }（transform 类只写 to 帧，从当前状态过渡；带累计位移 pre 防"回原点"） */
function actionToAnim(type, p, tx = 0, ty = 0, rot = 0, sc = 1) {
  const pre = tf(tx, ty)
  const withPre = (t) => (pre ? `${pre} ${t}` : t)
  const rot0 = rot ? `rotate(${rot}deg)` : ''
  const sc0 = sc && sc !== 1 ? `scale(${sc})` : ''
  const preAll = (t) => [pre, t].filter(Boolean).join(' ')
  switch (type) {
    case 'moveX': return { kf: [{ p: 100, css: { transform: `translateX(${p.distance}px)` } }], dur: p.duration }
    case 'moveY': return { kf: [{ p: 100, css: { transform: `translateY(${p.distance}px)` } }], dur: p.duration }
    case 'rotate': return { kf: [
      // 0% 帧带进入时的累计 rotate/位移（避免连续 rotate 从 0 跳）
      { p: 0, css: { transform: preAll(rot0) } },
      { p: 100, css: { transform: preAll(`${rot0} rotate(${p.angle}deg)`) } },
    ], dur: p.duration }
    case 'scale': return { kf: [
      { p: 0, css: { transform: preAll(sc0) } },
      { p: 100, css: { transform: preAll(`${sc0} scale(${p.to})`) } },
    ], dur: p.duration }
    case 'scaleX': return { kf: [
      { p: 0, css: { transform: withPre('scaleX(1)') } },
      { p: 100, css: { transform: withPre(`scaleX(${p.to})`) } },
    ], dur: p.duration }
    case 'scaleY': return { kf: [
      { p: 0, css: { transform: withPre('scaleY(1)') } },
      { p: 100, css: { transform: withPre(`scaleY(${p.to})`) } },
    ], dur: p.duration }
    case 'float': return { kf: [
      { p: 0, css: { transform: withPre('translateY(0px)') } },
      { p: 50, css: { transform: withPre(`translateY(${-p.distance}px)`) } },
      { p: 100, css: { transform: withPre('translateY(0px)') } },
    ], dur: p.duration }
    case 'bounce': {
      const h = p.height || 30
      const kf = [
        { p: 0, css: { transform: withPre('translateY(0px)') } },
        { p: 15, css: { transform: withPre(`translateY(${-h}px)`) } },
        { p: 30, css: { transform: withPre('translateY(0px)') } },
        { p: 45, css: { transform: withPre(`translateY(${-h * 0.6}px)`) } },
        { p: 60, css: { transform: withPre('translateY(0px)') } },
        { p: 75, css: { transform: withPre(`translateY(${-h * 0.3}px)`) } },
        { p: 100, css: { transform: withPre('translateY(0px)') } },
      ]
      return { kf, dur: p.duration * (p.times || 3) }
    }
    case 'fadeIn': return { kf: [{ p: 0, css: { opacity: 0 } }, { p: 100, css: { opacity: 1 } }], dur: p.duration }
    case 'fadeOut': return { kf: [{ p: 0, css: { opacity: 1 } }, { p: 100, css: { opacity: 0 } }], dur: p.duration }
    case 'shake': {
      // 左右抖动：幅度交替衰减，共 times 次（单次 = 过去+回来）
      const amp = p.amplitude || 8
      const times = p.times || 3
      const kf = [{ p: 0, css: { transform: withPre('translateX(0px)') } }]
      for (let i = 1; i <= times; i++) {
        const a = amp * (1 - (i - 1) * 0.25)
        kf.push({ p: Math.round((i * 2 - 1) / (times * 2) * 100), css: { transform: withPre(`translateX(${a}px)`) } })
        kf.push({ p: Math.round((i * 2) / (times * 2) * 100), css: { transform: withPre(`translateX(${-a * 0.7}px)`) } })
      }
      kf[kf.length - 1].css = { transform: withPre('translateX(0px)') }
      return { kf, dur: p.duration * times }
    }
    case 'swing': {
      // 钟摆摇摆：左右角度递减回正
      const a = p.angle || 12
      return { kf: [
        { p: 0, css: { transform: withPre('rotate(0deg)') } },
        { p: 20, css: { transform: withPre(`rotate(${a}deg)`) } },
        { p: 40, css: { transform: withPre(`rotate(${-a * 0.83}deg)`) } },
        { p: 60, css: { transform: withPre(`rotate(${a * 0.5}deg)`) } },
        { p: 80, css: { transform: withPre(`rotate(${-a * 0.25}deg)`) } },
        { p: 100, css: { transform: withPre('rotate(0deg)') } },
      ], dur: p.duration }
    }
    case 'pulse': return { kf: [
      { p: 0, css: { transform: withPre('scale(1)') } },
      { p: 50, css: { transform: withPre(`scale(${p.to || 1.06})`) } },
      { p: 100, css: { transform: withPre('scale(1)') } },
    ], dur: p.duration }
    case 'wave': {
      // 波浪：上下起伏 times 次
      const d = p.distance || 10
      const times = p.times || 2
      const kf = [{ p: 0, css: { transform: withPre('translateY(0px)') } }]
      for (let i = 1; i <= times; i++) {
        kf.push({ p: Math.round((i - 0.5) / times * 100), css: { transform: withPre(`translateY(${-d}px)`) } })
        kf.push({ p: Math.round(i / times * 100), css: { transform: withPre('translateY(0px)') } })
      }
      return { kf, dur: p.duration * times }
    }
    case 'flipX': return { kf: [
      { p: 0, css: { transform: withPre('scaleX(1)') } },
      { p: 100, css: { transform: withPre('scaleX(-1)') } },
    ], dur: p.duration }
    case 'flash': {
      // 闪烁：亮灭交替 times 次，结束回亮
      const times = p.times || 3
      const kf = [{ p: 0, css: { opacity: 1 } }]
      for (let i = 1; i <= times; i++) {
        kf.push({ p: Math.round((i * 2 - 1) / (times * 2) * 100), css: { opacity: 0 } })
        kf.push({ p: Math.round((i * 2) / (times * 2) * 100), css: { opacity: 1 } })
      }
      return { kf, dur: p.duration * times }
    }
    case 'breathing': return { kf: [
      { p: 0, css: { opacity: 1 } },
      { p: 50, css: { opacity: p.min || 0.3 } },
      { p: 100, css: { opacity: 1 } },
    ], dur: p.duration }
    case 'heartbeat': return { kf: [
      { p: 0, css: { transform: withPre('scale(1)') } },
      { p: 14, css: { transform: withPre(`scale(${p.to || 1.2})`) } },
      { p: 28, css: { transform: withPre('scale(1)') } },
      { p: 42, css: { transform: withPre(`scale(${p.to || 1.2})`) } },
      { p: 70, css: { transform: withPre('scale(1)') } },
    ], dur: p.duration }
    case 'changeColor': return { kf: [
      { p: 100, css: { 'background-color': p.color, color: p.color } },
    ], dur: p.duration }
    case 'show': return { kf: [{ p: 0, css: { opacity: 1 } }], dur: 0.01, fill: 'both' }
    case 'hide': return { kf: [{ p: 0, css: { opacity: 0 } }], dur: 0.01, fill: 'both' }
    default: return null
  }
}

/** 把子动画合并为一个 @keyframes（按总时长折算 p%） */
function mergeAnimsToKeyframes(anims, totalDur) {
  const frames = {}
  anims.forEach(a => {
    (a.kf || []).forEach(k => {
      const p = Math.round(((a.delay || 0) + (k.p / 100) * a.dur) / totalDur * 100)
      const pp = Math.min(100, Math.max(0, p))
      const prev = frames[pp] || {}
      // transform 特殊处理：同 p 多个动作的 transform 要**组合**（如 rotate+translate 并存），
      // 不能整体覆盖（否则前一动作的 rotate/translate 被后一动作吞掉）
      if (k.css.transform && prev.transform && k.css.transform !== prev.transform) {
        // 组合：合并所有出现的 transform 函数（translateX/Y/rotate/scale），各自取最后出现的值
        const mergedTf = mergeTransforms(prev.transform, k.css.transform)
        frames[pp] = { ...prev, transform: mergedTf, ...(k.css.transform ? {} : k.css) }
      } else {
        frames[pp] = { ...prev, ...k.css }
      }
    })
  })
  return Object.entries(frames).sort((x, y) => x[0] - y[0]).map(([p, css]) => ({ p: +p, css }))
}

/** 组合两个 transform 字符串：保留所有函数分量（translateX/Y/rotate/scale 各取后出现值） */
function mergeTransforms(a, b) {
  const parse = (s) => {
    const out = {}
    const re = /(translateX|translateY|translate|rotate|scale|scaleX|scaleY)\(([^)]*)\)/g
    let m
    while ((m = re.exec(s))) out[m[1]] = m[2]
    return out
  }
  const pa = parse(a)
  const pb = parse(b)
  const merged = { ...pa, ...pb } // b 覆盖 a（后动作优先）
  return Object.entries(merged).map(([fn, v]) => `${fn}(${v})`).join(' ')
}

/** 位移累计 → transform（保持 X/Y 分量，避免"先移动X再移动Y"斜着走） */
function tf(tx, ty) {
  const parts = []
  if (tx) parts.push(`translateX(${tx}px)`)
  if (ty) parts.push(`translateY(${ty}px)`)
  return parts.join(' ')
}

/** 全量 transform：位移 + 旋转 + 缩放（动作帧用，保证各分量都保留） */
function fullTf(tx, ty, rot, sc) {
  const parts = []
  if (tx) parts.push(`translateX(${tx}px)`)
  if (ty) parts.push(`translateY(${ty}px)`)
  if (rot) parts.push(`rotate(${rot}deg)`)
  if (sc && sc !== 1) parts.push(`scale(${sc})`)
  return parts.join(' ') || 'translateX(0px)'
}

/** 编译动作序列（blocks）→ { anims:[{name,kf,dur,delay,iteration,easing,fill}], totalDur }
 *  init：进入序列时的位移累计快照（{tx,ty}），moveX/moveY 按顺序累计，保持分量 */
function compileSequence(blocks, ctx, init = { tx: 0, ty: 0, rot: 0, sc: 1 }) {
  const anims = []
  let cursor = 0
  let tx = init.tx
  let ty = init.ty
  let rot = init.rot || 0
  let sc = init.sc || 1
  ;(blocks || []).forEach(b => {
    const def = BLOCK_DEFS[b.type]
    if (!def) return
    if (b.type === 'wait') { cursor += b.params.seconds || 0; return }
    if (def.wrap) {
      if (b.type === 'parallel') {
        // 并行：子分支各自从进入时的位移累计开始（独立）
        const snap = { tx, ty, rot, sc }
        ;(b.children || []).forEach(child => {
          const sub = compileSequence([child], ctx, { ...snap })
          sub.anims.forEach(a => { a.delay += cursor; anims.push(a) })
        })
      } else if (b.type === 'sequence') {
        const sub = compileSequence(b.children, ctx, { tx, ty, rot, sc })
        sub.anims.forEach(a => { a.delay += cursor; anims.push(a) })
        cursor += sub.totalDur
      } else {
        // repeat / forever：内部从快照开始（循环位移），结束后外部累计不变
        const snap = { tx, ty, rot, sc }
        const sub = compileSequence(b.children, ctx, { ...snap })
        const innerDur = Math.max(sub.totalDur, 0.01)
        const merged = mergeAnimsToKeyframes(sub.anims, innerDur)
        const iteration = b.type === 'forever' ? 'infinite' : (b.params.count || 1)
        anims.push({
          name: ctx.nextName(),
          kf: merged,
          dur: innerDur,
          delay: cursor,
          iteration,
          easing: sub.anims[0] ? sub.anims[0].easing : 'ease-out',
        })
        cursor += innerDur * (b.type === 'forever' ? 1 : (b.params.count || 1))
      }
    } else {
      let a = null
      if (b.type === 'moveX') {
        tx += (b.params.distance || 0)
        a = { kf: [
          { p: 0, css: { transform: fullTf(tx - (b.params.distance || 0), ty, rot, sc) } },
          { p: 100, css: { transform: fullTf(tx, ty, rot, sc) } },
        ], dur: b.params.duration }
      } else if (b.type === 'moveY') {
        ty += (b.params.distance || 0)
        a = { kf: [
          { p: 0, css: { transform: fullTf(tx, ty - (b.params.distance || 0), rot, sc) } },
          { p: 100, css: { transform: fullTf(tx, ty, rot, sc) } },
        ], dur: b.params.duration }
      } else if (b.type === 'rotate') {
        rot += (b.params.angle || 0)
        a = { kf: [
          { p: 0, css: { transform: fullTf(tx, ty, rot - (b.params.angle || 0), sc) } },
          { p: 100, css: { transform: fullTf(tx, ty, rot, sc) } },
        ], dur: b.params.duration }
      } else if (b.type === 'scale') {
        sc *= (b.params.to || 1)
        const scFrom = sc / (b.params.to || 1)
        a = { kf: [
          { p: 0, css: { transform: fullTf(tx, ty, rot, scFrom) } },
          { p: 100, css: { transform: fullTf(tx, ty, rot, sc) } },
        ], dur: b.params.duration }
      } else {
        a = actionToAnim(b.type, b.params || {}, tx, ty, rot, sc)
      }
      if (a) {
        anims.push({ name: ctx.nextName(), kf: a.kf, dur: a.dur, delay: cursor, iteration: 1, easing: b.params.easing || 'ease-out', fill: a.fill })
        cursor += a.dur
      }
    }
  })
  return { anims, totalDur: cursor }
}

/** 单动画 CSS 声明（微信兼容：独立 animation-* 属性，逗号并行） */
function animDeclCss(anims) {
  if (!anims.length) return ''
  const name = anims.map(a => a.name).join(', ')
  const dur = anims.map(a => `${a.dur}s`).join(', ')
  const delay = anims.map(a => `${a.delay || 0}s`).join(', ')
  const iter = anims.map(a => a.iteration).join(', ')
  const ease = anims.map(a => a.easing || 'ease-out').join(', ')
  const fill = anims.map(a => a.fill || 'both').join(', ')
  return `animation-name:${name};animation-duration:${dur};animation-timing-function:${ease};animation-delay:${delay};animation-iteration-count:${iter};animation-fill-mode:${fill}`
}

/**
 * 编译图层积木脚本 → { css, html, hasAnim, isClick }
 * layer.script.blocks = [帽子积木...]（每帽子一个脚本链）
 */
export function compileLayerScript(layer, uid) {
  const blocks = (layer && layer.script && layer.script.blocks) || []
  const scripts = blocks.filter(b => BLOCK_DEFS[b.type] && BLOCK_DEFS[b.type].hat)
  if (!scripts.length) return { css: '', html: '', hasAnim: false, isClick: false }

  const safeUid = String(uid || 'ly').replace(/\W/g, '')
  let nameCounter = 0
  const ctx = { nextName: () => `sgb${safeUid}a${++nameCounter}` }
  const cssParts = []
  let isClick = false
  // 锚点（transform-origin，相对元素左上角 px；留空 = 元素中心）
  const originCss = (layer.originX !== undefined && layer.originY !== undefined && layer.originX !== '' && layer.originY !== '' && !isNaN(Number(layer.originX)) && !isNaN(Number(layer.originY)))
    ? `transform-origin:${layer.originX}px ${layer.originY}px;`
    : ''

  scripts.forEach(s => {
    const seq = compileSequence(s.children, ctx)
    if (!seq.anims.length) return
    // 整个序列合并成单个 @keyframes（不用 animation-name:a1,a2 多动画并行——
    // 多动画作用于同一属性 transform 时会互相覆盖，delay 期间 fill 帧会"啪"跳到中间态）
    const merged = mergeAnimsToKeyframes(seq.anims, Math.max(seq.totalDur, 0.01))
    if (!merged.length) return
    const animName = ctx.nextName()
    const kfStr = merged.map(k => `${k.p}% { ${objToCss(k.css)} }`).join(' ')
    cssParts.push(`@keyframes ${animName} { ${kfStr} }`)
    // 单动画声明：完整时长 + 一次播放
    // onClick：fill 用 backwards（动画结束回静态位置=原点，下次点击重新完整播放）
    // 若用 both 会停在终点，再次点击时方块不在原点，视觉上"乱跳"
    const fillMode = s.type === 'onClick' ? 'backwards' : 'both'
    const decl = `animation-name:${animName};animation-duration:${Math.max(seq.totalDur, 0.01).toFixed(3)}s;animation-timing-function:${seq.anims[0].easing || 'ease-out'};animation-delay:0s;animation-iteration-count:1;animation-fill-mode:${fillMode};`
    if (s.type === 'onAuto') {
      cssParts.push(`.sgb-${safeUid} { ${decl}${originCss} }`)
    } else if (s.type === 'onHover') {
      cssParts.push(`.sgb-${safeUid}:hover { ${decl}${originCss} }`)
    } else if (s.type === 'onClick') {
      isClick = true
      cssParts.push(`#sgbc-${safeUid}:checked + .sgb-${safeUid} { ${decl}${originCss} }`)
    }
  })

  return { css: cssParts.join(' '), hasAnim: cssParts.length > 0, isClick }
}

/** 图层 HTML 包装（有脚本时）：onClick 用 label 包装 + checkbox */
export function wrapLayerHtml(layer, uid, innerHtml) {
  const compiled = compileLayerScript(layer, uid)
  if (!compiled.hasAnim) return innerHtml
  const safeUid = String(uid || 'ly').replace(/\W/g, '')
  if (compiled.isClick) {
    return `<input type="checkbox" id="sgbc-${safeUid}" hidden><label for="sgbc-${safeUid}" class="sgb-${safeUid}" style="display:block;cursor:pointer;">${innerHtml}</label>`
  }
  return `<div class="sgb-${safeUid}" style="width:100%;height:100%;">${innerHtml}</div>`
}

/** 画板级：收集所有图层的脚本 CSS */
export function boardScriptCss(layers) {
  const parts = []
  ;(layers || []).forEach(l => {
    const c = compileLayerScript(l, l.id)
    if (c.hasAnim) parts.push(c.css)
  })
  return parts.join(' ')
}
