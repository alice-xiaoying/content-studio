/**
 * 积木脚本 → SMIL（微信公众号白名单兼容）
 *
 * 白名单依据（微信公众号 SVG 动画规范）：
 * - <animate>：x/y/width/height/opacity/fill/stroke-width
 * - <animateTransform>：translate/rotate/scale/skewX/skewY
 * - <set>：瞬间变化
 * - 触发：begin="click" / "mouseenter" / 时间偏移（如 click+0.5s）
 * - 禁：id/class/style/script/a、position:absolute（用 SVG x/y 定位）
 * - 无限循环用 repeatCount="999"（indefinite 可能受限）
 *
 * 输出：每图层一个 SMIL 标签串（嵌入 SVG 元素内部）
 */
import { BLOCK_DEFS } from './blockDefs.js'

/** 数值格式化 */
const n = v => (Math.round(v * 100) / 100).toString()

/** 时间基线：{ type:'time', base:秒 } 或 { type:'event', base:'click'|'mouseenter' } */
function parseBegin(b) {
  if (typeof b === 'string' && /^[a-z]/.test(b)) return { type: 'event', base: b }
  const m = /^([\d.]+)s?$/.exec(b || '')
  return { type: 'time', base: m ? parseFloat(m[1]) : 0 }
}
function addBegin(base, offset) {
  if (base.type === 'event') {
    return offset > 0 ? { type: 'event', base: `${base.base}+${n(offset)}s` } : base
  }
  return { type: 'time', base: base.base + offset }
}
function fmtBegin(base) {
  return base.type === 'event' ? base.base : `${n(base.base)}s`
}

/**
 * 编译单个图层脚本 → SMIL 标签串
 * layer.script.blocks = [帽子积木...]
 * center：旋转/缩放中心 {x,y}（蒙版嵌套 svg 内 = 图层局部中心；否则 = 画板绝对中心）
 */
export function compileLayerSmil(layer) {
  const p = compileLayerSmilParts(layer)
  return p.trans + p.outer + p.outerScale + p.other
}

/**
 * 分层编译：返回 { inner, outer }
 * - inner：塞进内容元素（translate/other/普通 rotate）
 * - outer：挂内容元素外层 g（rotate+translate 同时执行时的 rotate 动画，绕画布绝对中心）
 */
export function compileLayerSmilParts(layer) {
  const blocks = (layer && layer.script && layer.script.blocks) || []
  const hats = blocks.filter(b => BLOCK_DEFS[b.type] && BLOCK_DEFS[b.type].hat)
  const ww = layer.w || 120
  const hh = layer.h || 90
  const masked = layer.mask && layer.mask.type && layer.mask.type !== 'none'
  // 锚点：有 originX/originY 用锚点，否则用元素中心；蒙版嵌套 svg 内 = 相对坐标
  const hasAnchor = layer.originX !== undefined && layer.originY !== undefined && layer.originX !== '' && layer.originY !== '' && !isNaN(Number(layer.originX)) && !isNaN(Number(layer.originY))
  const ox = hasAnchor ? Number(layer.originX) : ww / 2
  const oy = hasAnchor ? Number(layer.originY) : hh / 2
  // SMIL rotate/scale 的 cx/cy 是相对内容元素本地坐标系（内容被 translate(x y) 包裹，
  // rect 本地 (0,0) = 画布 (x,y)）——所以中心用相对坐标 (ox, oy)，不能用画布坐标 (x+ox, y+oy)
  // （否则旋转中心偏了图层位置，即锚点偏差）
  const center = { x: ox, y: oy }
  // 画布绝对中心（外层 g 的 rotate 动画用）
  const absCenter = masked ? { x: ox, y: oy } : { x: (layer.x || 0) + ox, y: (layer.y || 0) + oy }
  const trans = []
  const other = []
  const outer = []
  const outerScale = []
  hats.forEach(hat => {
    const base = parseBegin(hat.type === 'onClick' ? 'click' : hat.type === 'onHover' ? 'mouseenter' : '0s')
    const r = compileSequenceSmil(hat.children || [], base, { tx: 0, ty: 0 }, center, absCenter)
    trans.push(r.trans)
    other.push(r.other)
    if (r.outer) outer.push(r.outer)
    if (r.outerScale) outerScale.push(r.outerScale)
  })
  return { trans: trans.join(''), other: other.join(''), outer: outer.join(''), outerScale: outerScale.join('') }
}

/**
 * 编译动作序列 → SMIL 标签
 * base：绝对时间基线（子动画 begin = base + 子内 cursor）
 * init：进入序列时的位移累计 {tx,ty}；center：旋转/缩放中心
 */
function compileSequenceSmil(blocks, base, init = { tx: 0, ty: 0 }, center = { x: 60, y: 45 }, absCenter = null) {
  // fill 语义：事件触发（click/mouseenter）→ 演完回初状态（remove）；时间轴 → 保持末状态（freeze）。
  // 见 actionToSmil 顶部注释（2026-11-02 用户拍板）。
  const fillMode = base.type === 'event' ? 'remove' : 'freeze'
  const fzAttr = fillMode === 'remove' ? ' fill="remove"' : ' fill="freeze"'
  // ===== 全时间线预计算：整个脚本展开成绝对状态时间线（世界位移+角度）=====
  // 所有动作（顺序/同时/重复/等待/移动/旋转/浮动...）都更新一条时间线，
  // 最后输出恰好 1 个 rotate（挂外层 g）+ 1 个 translate（挂内容，全程预补偿）——
  // 无论嵌套多深只有一对 transform 动画，永不覆盖、永不累计错乱（根治滚雪球）
  const segs = [] // { t0, t1, dx, dy, rot, kind? }（段内线性插值）
  const others = [] // 非 transform 动作（fade/color/show/hide/scale 等）按 begin 独立
  const clock = { t: 0 }
  const addSeg = s => { if (s.t1 > s.t0) segs.push(s) }

  const walk = (blks) => {
    ;(blks || []).forEach(b => {
      const def = BLOCK_DEFS[b.type]
      if (!b || !def) return
      if (b.type === 'wait') { clock.t += (b.params && b.params.seconds) || 0; return }
      if (def.wrap) {
        if (b.type === 'sequence') {
          walk(b.children || [])
        } else if (b.type === 'parallel') {
          // 并行：所有子动作从同一时刻开始，各自推进；clock 取最长子时长
          const t0 = clock.t
          let maxEnd = t0
          ;(b.children || []).forEach(child => {
            const saved = clock.t
            clock.t = t0
            walk([child])
            maxEnd = Math.max(maxEnd, clock.t)
            clock.t = saved
          })
          clock.t = maxEnd
        } else if (b.type === 'forever') {
          // 无限循环：子块编译成独立动画 repeatCount=999（不进主时间线）
          const sub = compileSequenceSmil(b.children || [], addBegin(base, clock.t), { tx: init.tx, ty: init.ty }, center, absCenter)
          const rep = s => s.replace(/ repeatCount="1"/g, ' repeatCount="999"')
          sub.tags.forEach(t => { if (t) others.push({ html: rep(t) }) })
          if (sub.outer) others.push({ html: rep(sub.outer), outer: true })
          if (sub.outerScale) others.push({ html: rep(sub.outerScale), outerScale: true })
          clock.t += subCursorDur(b.children || [])
        } else {
          // repeat：展开 count 次进时间线（位移累计正确，比 repeatCount 回弹更优）
          // ⚠️ 变量名别用 n —— 模块顶上的 n() 是数值格式化函数，遮蔽后这块里再调 n(x) 会炸
          const cnt = (b.params && b.params.count) || 1
          for (let i = 0; i < cnt; i++) walk(b.children || [])
        }
      } else {
        const dur = (b.params && b.params.duration) || 0.5
        const t0 = clock.t
        const t1 = t0 + dur
        // end = 这个动作真正播完的时刻。多数动作就是 t0+dur，但 shake/wave/bounce 的
        // `times`（次数）会把时长拉长成 dur×times —— 指针必须按**真实**结束时间推进，
        // 否则后面的动作会在它还在播的时候就开始（同一 transform 属性上两个动画打架）。
        let end = t1
        switch (b.type) {
          case 'moveX': addSeg({ t0, t1, dx: (b.params && b.params.distance) || 0, dy: 0, rot: 0 }); break
          case 'moveY': addSeg({ t0, t1, dx: 0, dy: (b.params && b.params.distance) || 0, rot: 0 }); break
          case 'rotate': addSeg({ t0, t1, dx: 0, dy: 0, rot: (b.params && b.params.angle) || 360 }); break
          case 'swing': addSeg({ t0, t1, dx: 0, dy: 0, rot: 0, kind: 'swing', angle: (b.params && b.params.angle) || 12 }); break
          case 'scale': addSeg({ t0, t1, dx: 0, dy: 0, rot: 0, scTo: (b.params && b.params.to) || 1.5 }); break
          case 'scaleX': addSeg({ t0, t1, dx: 0, dy: 0, rot: 0, scTo: (b.params && b.params.to) || 1.5 }); break
          case 'scaleY': addSeg({ t0, t1, dx: 0, dy: 0, rot: 0, scTo: (b.params && b.params.to) || 1.5 }); break
          case 'pulse': addSeg({ t0, t1, dx: 0, dy: 0, rot: 0, kind: 'pulse', to: (b.params && b.params.to) || 1.06 }); break
          case 'heartbeat': addSeg({ t0, t1, dx: 0, dy: 0, rot: 0, kind: 'heartbeat', to: (b.params && b.params.to) || 1.2 }); break
          case 'flipX': addSeg({ t0, t1, dx: 0, dy: 0, rot: 0, kind: 'flipX' }); break
          case 'float':
          case 'bounce':
          case 'shake':
          case 'wave': {
            const kfs = translateKeyframes(b)
            if (kfs && kfs.length > 1) {
              for (let i = 1; i < kfs.length; i++) {
                const a = kfs[i - 1], c = kfs[i]
                addSeg({ t0: t0 + a.t, t1: t0 + c.t, dx: c.x - a.x, dy: c.y - a.y, rot: 0 })
              }
              // 关键帧的最后时刻才是真实时长（shake/wave/bounce 含 times 次重复）
              end = t0 + kfs[kfs.length - 1].t
            }
            break
          }
          default:
            // fade/color/show/hide 等：独立动画（非 transform）
            others.push({ b, t: t0 })
            break
        }
        clock.t = end
      }
    })
  }
  walk(blocks)

  // ===== 采样：所有段端点 + rotate/swing 段内部加密（平滑近似）=====
  const timeSet = new Set([0])
  segs.forEach(s => { timeSet.add(s.t0); timeSet.add(s.t1) })
  const curveSegs = segs.filter(s => s.kind === 'swing' || s.kind === 'pulse' || s.kind === 'heartbeat' || s.kind === 'flipX' || Math.abs(s.rot) > 0.01 || Math.abs(s.sc) > 0.01)
  curveSegs.forEach(s => { for (let i = 1; i <= 12; i++) timeSet.add(s.t0 + (s.t1 - s.t0) * i / 12) })
  const times = [...timeSet].sort((a, b) => a - b)
  const total = Math.max(times[times.length - 1] || 0, 0.01)

  const points = times.map(T => {
    let dx = 0, dy = 0, rot = 0
    // scale：绝对值语义——取 T 时刻前最后开始的 scale 段的目标值（覆盖式，像 rotate）
    let sc = 1
    let lastScSeg = null
    segs.forEach(s => {
      if (T <= s.t0) return
      const prog = Math.min((T - s.t0) / (s.t1 - s.t0), 1)
      if (s.kind === 'swing') rot += swingAngleAt({ angle: s.angle }, prog)
      else { dx += s.dx * prog; dy += s.dy * prog; rot += s.rot * prog }
      if (s.scTo !== undefined) lastScSeg = { s, prog }
      if (s.kind === 'pulse' || s.kind === 'heartbeat' || s.kind === 'flipX') lastScSeg = { s, prog }
    })
    if (lastScSeg) {
      const { s, prog } = lastScSeg
      if (s.scTo !== undefined) sc = 1 + (s.scTo - 1) * prog // 从 1 线性到目标
      else if (s.kind === 'pulse') sc = 1 + (s.to - 1) * pulseCurve(prog)
      else if (s.kind === 'heartbeat') sc = 1 + (s.to - 1) * heartbeatCurve(prog)
      else if (s.kind === 'flipX') sc = 1 - 2 * prog // 1 → -1
    }
    return { t: T, dx, dy, rot, sc }
  })

  // ===== 输出：恰一对 transform 动画 =====
  const transTags = [] // translate 动画（挂 translate 层 g，在 scale 层外）
  const otherTags = [] // 非 transform 独立动画（fade/color/show/hide，挂内容元素）
  let outer = '' // rotate 动画（最外层 g）
  let outerScale = '' // scale 动画（中间层 g，绕元素中心）
  const hasRot = points.some(p => Math.abs(p.rot) > 0.01)
  const hasSc = points.some(p => Math.abs(p.sc - 1) > 0.01)
  const keyTimes = points.map(p => n(p.t / total, 3)).join('; ')
  const beginStr = fmtBegin(base)
  if (points.length >= 2 && (points.some(p => Math.abs(p.dx) > 0.01 || Math.abs(p.dy) > 0.01) || hasRot || hasSc)) {
    const cx = absCenter ? n(absCenter.x) : n(center.x)
    const cy = absCenter ? n(absCenter.y) : n(center.y)
    if (hasRot) {
      // rotate 动画（外层 g，画布绝对中心）
      outer = `<animateTransform attributeName="transform" type="rotate" values="${points.map(p => `${n(p.rot)} ${cx} ${cy}`).join('; ')}" keyTimes="${keyTimes}" dur="${n(total)}s" begin="${beginStr}" repeatCount="1"${fzAttr}/>`
    }
    if (hasSc) {
      // scale 动画（中间层 g；flipX 用 scale(-1,1)）
      const hasFlip = points.some(p => p.sc < 0)
      const vals = hasFlip
        ? points.map(p => `${n(Math.max(-1, p.sc))},1`).join('; ')
        : points.map(p => `${n(p.sc)},${n(p.sc)}`).join('; ')
      outerScale = `<animateTransform attributeName="transform" type="scale" values="${vals}" keyTimes="${keyTimes}" dur="${n(total)}s" begin="${beginStr}" repeatCount="1"${fzAttr}/>`
    }
    // translate 全程预补偿：p = R(-θ)·(init + d)（位移在 scale 层外，不被缩放放大；只逆旋转）
    const values = points.map(p => {
      const th = p.rot * Math.PI / 180
      const cos = Math.cos(th), sin = Math.sin(th)
      const wx = init.tx + p.dx, wy = init.ty + p.dy
      return `${n(wx * cos + wy * sin)},${n(-wx * sin + wy * cos)}`
    }).join('; ')
    transTags.push(`<animateTransform attributeName="transform" type="translate" values="${values}" keyTimes="${keyTimes}" dur="${n(total)}s" begin="${beginStr}" repeatCount="1"${fzAttr}/>`)
  }
  // 独立动作（fade/color/show/hide 等）
  others.forEach(o => {
    if (o.html) { otherTags.push(o.html); return }
    const tag = actionToSmil(o.b, fmtBegin(addBegin(base, o.t)), { tx: init.tx, ty: init.ty }, center, fillMode)
    if (tag) otherTags.push(tag)
  })
  return { tags: transTags.concat(otherTags), trans: transTags.join(''), other: otherTags.join(''), outer, outerScale }
}

/** 子序列总时长 */
function subCursorDur(blocks) {
  let d = 0
  ;(blocks || []).forEach(b => {
    if (!b) return
    const p = b.params || {}
    if (b.type === 'wait') d += p.seconds || 0
    else if (b.type === 'float' || b.type === 'bounce' || b.type === 'shake' || b.type === 'wave') {
      // 这四种的关键帧里已经含 times 次重复，必须按关键帧末时刻算（与 walk 口径一致，
      // 否则 forever 里的 shake 之后接的动作会提前开始）
      const kfs = translateKeyframes(b)
      d += kfs && kfs.length ? kfs[kfs.length - 1].t : (p.duration || 0.5)
    } else if (BLOCK_DEFS[b.type] && BLOCK_DEFS[b.type].wrap) d += subCursorDur(b.children || []) * ((b.params && b.params.count) || 1)
    else d += p.duration || 0.5
  })
  return d
}

/** translate 类动作 → 关键帧 [{t,x,y}]（t 为相对本动作起点的秒数，总时长=完整播放时长） */
function translateKeyframes(b) {
  const p = b.params || {}
  const dur = p.duration || 0.5
  switch (b.type) {
    case 'moveX': return [{ t: 0, x: 0, y: 0 }, { t: dur, x: p.distance || 0, y: 0 }]
    case 'moveY': return [{ t: 0, x: 0, y: 0 }, { t: dur, x: 0, y: p.distance || 0 }]
    case 'float': return [{ t: 0, x: 0, y: 0 }, { t: dur / 2, x: 0, y: -(p.distance || 20) }, { t: dur, x: 0, y: 0 }]
    case 'bounce': {
      const h = p.height || 30
      // times = 弹几下（积木面板「次」）。旧实现完全忽略它 → 用户设 3 次也只弹一下。
      const times = Math.max(1, Math.round(p.times || 1))
      const one = [
        { t: 0, y: 0 }, { t: dur / 6, y: -h },
        { t: dur / 3, y: 0 }, { t: dur / 2, y: -h * 0.6 },
        { t: dur * 2 / 3, y: 0 }, { t: dur * 5 / 6, y: -h * 0.3 },
        { t: dur, y: 0 },
      ]
      const frames = []
      for (let r = 0; r < times; r++) {
        one.forEach((f, i) => {
          if (r > 0 && i === 0) return // 与上一轮末帧同为 y=0，省略重复点
          frames.push({ t: f.t + r * dur, x: 0, y: f.y })
        })
      }
      return frames // 总时长 = dur * times
    }
    case 'shake': {
      const amp = p.amplitude || 8
      const times = p.times || 3
      const frames = [{ t: 0, x: 0, y: 0 }]
      for (let i = 1; i <= times; i++) {
        const a = amp * (1 - (i - 1) * 0.25)
        frames.push({ t: (dur * (i - 0.5)), x: a, y: 0 })
        frames.push({ t: (dur * i), x: i < times ? -a * 0.7 : 0, y: 0 })
      }
      return frames // 总时长 = dur * times（与 actionToSmil 一致）
    }
    case 'wave': {
      const d = p.distance || 10
      const times = p.times || 2
      const single = [{ t: 0, x: 0, y: 0 }, { t: dur / 2, x: 0, y: -d }, { t: dur, x: 0, y: 0 }]
      const frames = []
      for (let r = 0; r < times; r++) {
        single.forEach(f => frames.push({ t: f.t + r * dur, x: f.x, y: f.y }))
      }
      return frames // 总时长 = dur * times
    }
    default: return null
  }
}

/** 关键帧插值：时刻 T 的位移（超时保持末帧） */
function interpKf(frames, T) {
  if (!frames.length) return { x: 0, y: 0 }
  if (T <= frames[0].t) return { x: frames[0].x, y: frames[0].y }
  for (let i = 1; i < frames.length; i++) {
    if (T <= frames[i].t) {
      const a = frames[i - 1], b = frames[i]
      const k = (T - a.t) / ((b.t - a.t) || 1)
      return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k }
    }
  }
  const last = frames[frames.length - 1]
  return { x: last.x, y: last.y }
}

/** swing 动画在进度 p（0~1）的角度（与 actionToSmil 的 values 帧一致：0→a→-0.83a→0.5a→-0.25a→0） */
function swingAngleAt(params, p) {
  const a = params.angle || 12
  const frames = [0, a, -a * 0.83, a * 0.5, -a * 0.25, 0]
  const seg = Math.min(Math.floor(p * 5), 4)
  const k = p * 5 - seg
  return frames[seg] + (frames[seg + 1] - frames[seg]) * k
}

/** pulse 缩放曲线：1→to→1（进度 p 0~1，中点峰值） */
function pulseCurve(p) {
  return Math.sin(Math.min(p, 1) * Math.PI)
}

/** heartbeat 缩放曲线：1→to→1→to→1（双峰） */
function heartbeatCurve(p) {
  const x = Math.min(p, 1) * Math.PI * 2
  return Math.sin(x) > 0 ? Math.sin(x) : 0 // 0-π 峰 1，π-2π 峰 2（取正半波）
}

/** 动作积木 → SMIL 标签
 *
 * fill 语义（2026-11-02 用户拍板）：
 * - 时间轴动画（自动播放）→ `freeze`：结束保持末状态，移动不回弹（原来的一贯行为）。
 * - **点击/悬停触发**（begin="click" / "mouseenter"）→ `remove`：演完**自动回到初状态**。
 *   用户原话："点击完之后它会处于一个末状态，我想要的是它点击完之后回到初状态，而不是停留在末状态"。
 *   fill="remove" 正是 SMIL 里"演完撤销动画、属性回到基线值"的标准写法，
 *   而且撤销后动画重新变为"未激活"→ 再点一次 beginElement() 仍能从初态重播（点击重播不受影响）。
 *
 * rotate 绕元素中心（values 带 cx,cy），scale/flipX 用 translate 补偿绕中心，防"回原点/绕画板原点"。
 * center：旋转/缩放中心（画板绝对坐标或蒙版嵌套局部坐标）
 * fillMode：'freeze' | 'remove'（见上）
 */
function actionToSmil(b, begin, pos, center = { x: 60, y: 45 }, fillMode = 'freeze') {
  const p = b.params || {}
  const dur = `${n(p.duration || 0.5)}s`
  const rc = ' repeatCount="1"'
  const fz = fillMode === 'remove' ? ' fill="remove"' : ' fill="freeze"'
  const beginAttr = ` begin="${begin}"`
  const cx = n(center.x)
  const cy = n(center.y)

  /** 绕中心缩放：translate 补偿（M = T(comp)·S，中心不动）+ scale 双动画 */
  const scaleAround = (to, scaleVals) => {
    const compX = n((1 - to) * center.x)
    const compY = n((1 - to) * center.y)
    return `<animateTransform attributeName="transform" type="translate" values="0,0; ${compX},${compY}" dur="${dur}"${beginAttr}${rc}${fz}/>` +
      `<animateTransform attributeName="transform" type="scale" values="${scaleVals}" dur="${dur}"${beginAttr}${rc}${fz}/>`
  }
  /** 自由缩放（X/Y 分量独立）：scale values 两分量 + 对应方向补偿 */
  const scaleAroundXY = (sx, sy) => {
    const compX = n((1 - sx) * center.x)
    const compY = n((1 - sy) * center.y)
    return `<animateTransform attributeName="transform" type="translate" values="0,0; ${compX},${compY}" dur="${dur}"${beginAttr}${rc}${fz}/>` +
      `<animateTransform attributeName="transform" type="scale" values="1,1; ${n(sx)},${n(sy)}" dur="${dur}"${beginAttr}${rc}${fz}/>`
  }

  switch (b.type) {
    case 'moveX': {
      const nx = pos.tx + (p.distance || 0)
      return `<animateTransform attributeName="transform" type="translate" values="${n(pos.tx)},${n(pos.ty)}; ${n(nx)},${n(pos.ty)}" dur="${dur}"${beginAttr}${rc}${fz}/>`
    }
    case 'moveY': {
      const ny = pos.ty + (p.distance || 0)
      return `<animateTransform attributeName="transform" type="translate" values="${n(pos.tx)},${n(pos.ty)}; ${n(pos.tx)},${n(ny)}" dur="${dur}"${beginAttr}${rc}${fz}/>`
    }
    case 'rotate':
      return `<animateTransform attributeName="transform" type="rotate" values="0 ${cx} ${cy}; ${n(p.angle || 360)} ${cx} ${cy}" dur="${dur}"${beginAttr}${rc}${fz}/>`
    case 'scale':
      return scaleAroundXY(p.to || 1.5, p.to || 1.5)
    case 'scaleX':
      return scaleAroundXY(p.to || 1.5, 1)
    case 'scaleY':
      return scaleAroundXY(1, p.to || 1.5)
    case 'float':
      return `<animateTransform attributeName="transform" type="translate" values="0,0; 0,${n(-(p.distance || 20))}; 0,0" dur="${dur}"${beginAttr}${rc}${fz}/>`
    case 'bounce': {
      const h = p.height || 30
      const values = `0,0; 0,${n(-h)}; 0,0; 0,${n(-h * 0.6)}; 0,0; 0,${n(-h * 0.3)}; 0,0`
      return `<animateTransform attributeName="transform" type="translate" values="${values}" dur="${dur}"${beginAttr}${rc}${fz}/>`
    }
    case 'fadeIn':
      return `<animate attributeName="opacity" values="0; 1" dur="${dur}"${beginAttr}${rc}${fz}/>`
    case 'fadeOut':
      return `<animate attributeName="opacity" values="1; 0" dur="${dur}"${beginAttr}${rc}${fz}/>`
    case 'shake': {
      // 左右抖动：幅度交替衰减
      const amp = p.amplitude || 8
      const times = p.times || 3
      const vals = ['0,0']
      for (let i = 1; i <= times; i++) {
        const a = amp * (1 - (i - 1) * 0.25)
        vals.push(`${n(a)},0`)
        vals.push(i < times ? `${n(-a * 0.7)},0` : '0,0')
      }
      return `<animateTransform attributeName="transform" type="translate" values="${vals.join('; ')}" dur="${n((p.duration || 0.5) * times)}s"${beginAttr}${rc}${fz}/>`
    }
    case 'swing': {
      const a = p.angle || 12
      return `<animateTransform attributeName="transform" type="rotate" values="0 ${cx} ${cy}; ${n(a)} ${cx} ${cy}; ${n(-a * 0.83)} ${cx} ${cy}; ${n(a * 0.5)} ${cx} ${cy}; ${n(-a * 0.25)} ${cx} ${cy}; 0 ${cx} ${cy}" dur="${dur}"${beginAttr}${rc}${fz}/>`
    }
    case 'pulse': {
      const to = p.to || 1.06
      return scaleAround(to, `1; ${n(to)}; 1`)
    }
    case 'wave': {
      const d = p.distance || 10
      const times = p.times || 2
      return `<animateTransform attributeName="transform" type="translate" values="0,0; 0,${n(-d)}; 0,0" dur="${dur}"${beginAttr} repeatCount="${times}"${fz}/>`
    }
    case 'flipX': {
      // 绕元素中心水平翻转：translate 补偿 2cx（M = T(comp)·S(-1,1)）
      const compX = n(2 * center.x)
      return `<animateTransform attributeName="transform" type="translate" values="0,0; ${compX},0" dur="${dur}"${beginAttr}${rc}${fz}/>` +
        `<animateTransform attributeName="transform" type="scale" values="1,1; -1,1" dur="${dur}"${beginAttr}${rc}${fz}/>`
    }
    case 'flash': {
      const times = p.times || 3
      const vals = ['1']
      for (let i = 1; i <= times; i++) { vals.push('0', '1') }
      return `<animate attributeName="opacity" values="${vals.join('; ')}" dur="${n((p.duration || 0.4) * times)}s"${beginAttr}${rc}${fz}/>`
    }
    case 'breathing':
      return `<animate attributeName="opacity" values="1; ${n(p.min || 0.3)}; 1" dur="${dur}"${beginAttr}${rc}${fz}/>`
    case 'heartbeat': {
      const to = p.to || 1.2
      return scaleAround(to, `1; ${n(to)}; 1; ${n(to)}; 1`)
    }
    case 'changeColor':
      return `<animate attributeName="fill" to="${p.color || '#ff9800'}" dur="${dur}"${beginAttr}${rc}${fz}/>`
    case 'show':
      return `<set attributeName="opacity" to="1"${beginAttr}/>`
    case 'hide':
      return `<set attributeName="opacity" to="0"${beginAttr}/>`
    default:
      return ''
  }
}
