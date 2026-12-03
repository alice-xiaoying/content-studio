/**
 * 布尔运算 + 文字转形状
 * - 形状图层 → 多边形（曲线折线近似）→ polygon-clipping 运算（并/差/交/异或）→ 新路径图层
 * - 文字图层 → opentype.js 解析字体 → 贝塞尔路径 → 形状图层
 * 结果都是标准 SVG <path>（微信兼容：运算在编辑器内完成，导出静态路径）
 */
import pcModule from 'polygon-clipping'
import * as opentypeNS from 'opentype.js'
import { fontFileFor } from './fonts.js'
import { heartPath } from './shapes.js'

// CJS/ESM interop 兼容（node/vite 下 default 结构可能不同）
const PC = (pcModule && pcModule.union) ? pcModule : (pcModule && pcModule.default) || pcModule

/** 运算类型（经典 4 种 + 排除=差集反向，常用 4 种足够） */
export const BOOLEAN_OPS = [
  { key: 'union', name: '并集（合并）' },
  { key: 'difference', name: '差集（A 减 B）' },
  { key: 'intersection', name: '交集（重叠区）' },
  { key: 'xor', name: '异或（排除重叠）' },
]

/** 贝塞尔三次曲线采样（20 段，保证差集后曲线边缘平滑无毛刺） */
function sampleCubic(p0, p1, p2, p3, steps = 20) {
  const pts = []
  for (let i = 1; i <= steps; i++) {
    const t = i / steps
    const mt = 1 - t
    const x = mt * mt * mt * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t * t * t * p3[0]
    const y = mt * mt * mt * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t * t * t * p3[1]
    pts.push([x, y])
  }
  return pts
}

/** 圆/椭圆折线近似（弧段数随半径） */
function arcPoints(cx, cy, rx, ry, start, end, steps) {
  const pts = []
  for (let i = 1; i <= steps; i++) {
    const a = start + ((end - start) * i) / steps
    pts.push([cx + rx * Math.cos(a), cy + ry * Math.sin(a)])
  }
  return pts
}

/** 环的有符号面积（>0 = 逆时针） */
function ringSignedArea(ring) {
  let area = 0
  for (let i = 0; i < ring.length; i++) {
    const p = ring[i], q = ring[(i + 1) % ring.length]
    area += p[0] * q[1] - q[0] * p[1]
  }
  return area
}

/** 轮廓膨胀：环沿角平分线外扩/内缩 dist（描边转几何用；CCW 外环 +dist，洞 -dist） */
function inflateRing(ring, dist) {
  if (!dist) return ring
  const n = ring.length
  if (n < 3) return ring
  const out = []
  for (let i = 0; i < n; i++) {
    const prev = ring[(i - 1 + n) % n]
    const cur = ring[i]
    const next = ring[(i + 1) % n]
    const e1 = [cur[0] - prev[0], cur[1] - prev[1]]
    const e2 = [next[0] - cur[0], next[1] - cur[1]]
    const l1 = Math.hypot(e1[0], e1[1]) || 1
    const l2 = Math.hypot(e2[0], e2[1]) || 1
    // 外法线（CCW 环 → (dy, -dx)，指向外部）
    const n1 = [e1[1] / l1, -e1[0] / l1]
    const n2 = [e2[1] / l2, -e2[0] / l2]
    const bis = [n1[0] + n2[0], n1[1] + n2[1]]
    const bl = Math.hypot(bis[0], bis[1])
    if (bl < 0.001) { out.push([cur[0], cur[1]]); continue }
    // 角平分线偏移：边外扩 = d·cos(θ/2)，cos(θ/2) = bl/2 → d = 2·dist/bl
    const d = (2 * dist) / Math.max(0.2, bl)
    out.push([cur[0] + (bis[0] / bl) * d, cur[1] + (bis[1] / bl) * d])
  }
  return out
}

/** 多边形列表膨胀（外环外扩、洞内缩）；失败返回原样（降级不崩） */
function inflatePolys(polys, dist) {
  if (!dist) return polys
  try {
    return polys.map(poly => poly.map((ring, i) => inflateRing(ring, i === 0 ? dist : -dist)))
  } catch {
    return polys
  }
}

/** 保证外环逆时针（polygon-clipping 要求：有符号面积为正 = CCW） */
function ensureCCW(ring) {
  if (ringSignedArea(ring) < 0) ring.reverse()
  return ring
}

/** 射线法：点是否在环内 */
function pointInRing(p, ring) {
  let inside = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = p[0], yi = p[1]
    const xj = ring[j][0], yj = ring[j][1]
    const xi2 = ring[i][0], yi2 = ring[i][1]
    if (((yi2 > yi) !== (yj > yi)) && (xi < (xj - xi2) * (yi - yi2) / (yj - yi2) + xi2)) inside = !inside
  }
  return inside
}

/** 环列表 → 多边形列表（外环 + 洞）：按包含关系分组（文字等带空心/镂空的路径正确保留内部空隙）
 * 用"重心在外环内 + 面积小于外环"判断归属（比逐点测试稳，避免边界点误判） */
function organizeRings(rings) {
  const ringArea = ring => Math.abs(ringSignedArea(ring) / 2)
  const ringCenter = ring => {
    const xs = [], ys = []
    ring.forEach(p => { xs.push(p[0]); ys.push(p[1]) })
    return [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2]
  }
  const sorted = [...rings].sort((a, b) => ringArea(b) - ringArea(a))
  const polys = []
  sorted.forEach(ring => {
    const host = polys.find(poly => ring !== poly[0] && ringArea(ring) < ringArea(poly[0]) && pointInRing(ringCenter(ring), poly[0]))
    if (host) host.push(ring) // 洞：归入包含它的外环
    else polys.push([ring]) // 新外环
  })
  return polys
}

/** 形状图层 → 多边形环（画板绝对坐标；带描边时描边区域并入几何）；不可运算返回 null */
function shapeToPolygon(l) {
  if (!l) return null
  const x = l.x || 0, y = l.y || 0, w = l.w || 120, h = l.h || 90
  let result = null
  switch (l.type) {
    case 'rect': {
      const r = Math.min((l.radius || 0), w / 2, h / 2)
      if (!r) result = [[ensureCCW([[x, y], [x + w, y], [x + w, y + h], [x, y + h]])]]
      else {
        // 圆角矩形：4 段直边 + 4 个圆角弧
        const ring = []
        ring.push([x + r, y], ...arcPoints(x + w - r, y + r, r, r, -Math.PI / 2, 0, 4)) // 右上弧
        ring.push([x + w, y + h - r], ...arcPoints(x + w - r, y + h - r, r, r, 0, Math.PI / 2, 4)) // 右下
        ring.push([x + r, y + h], ...arcPoints(x + r, y + h - r, r, r, Math.PI / 2, Math.PI, 4)) // 左下
        ring.push([x, y + r], ...arcPoints(x + r, y + r, r, r, Math.PI, Math.PI * 1.5, 4)) // 左上
        result = [[ensureCCW(ring)]]
      }
      break
    }
    case 'circle': {
      const r = Math.min(w, h) / 2
      result = [[ensureCCW(arcPoints(x + w / 2, y + h / 2, r, r, 0, Math.PI * 2, 36))]]
      break
    }
    case 'ellipse':
      result = [[ensureCCW(arcPoints(x + w / 2, y + h / 2, w / 2, h / 2, 0, Math.PI * 2, 36))]]
      break
    case 'triangle':
    case 'pentagon':
    case 'hexagon':
    case 'star':
    case 'diamond': {
      // 复用形状库的顶点几何（外接椭圆）
      const cx = x + w / 2, cy = y + h / 2
      const rx = w / 2, ry = h / 2
      const n = { triangle: 3, pentagon: 5, hexagon: 6, star: 5, diamond: 4 }[l.type] || 3
      const inner = l.type === 'star' ? 0.4 : null
      const total = inner ? n * 2 : n
      const ring = []
      for (let i = 0; i < total; i++) {
        const k = inner && i % 2 === 1 ? inner : 1
        const a = (Math.PI * 2 * i) / total - Math.PI / 2
        ring.push([cx + rx * k * Math.cos(a), cy + ry * k * Math.sin(a)])
      }
      result = [[ensureCCW(ring)]]
      break
    }
    case 'heart': {
      // 旧实现是 13 个手写点凑的"心形"，和 shapes.js 真正渲染的贝塞尔心形**不是一条曲线**
      // （布尔一算完，形状就变了样）。这里直接按 heartPath 采样，两处永远一致。
      const ring = pathDToPolygon(heartPath(w, h), x, y)[0]
      if (!ring || ring.length < 3) return null
      result = [[ensureCCW(ring)]]
      break
    }
    case 'path':
      // 文字等镂空路径：按包含关系组织外环+洞（洞保持反向，避免把空心部分当实体剪掉）
      result = organizeRings(pathDToPolygon(l.pathD, x, y))
        .map(poly => poly.map((ring, i) => (i === 0 ? ensureCCW(ring) : ensureCCW(ring).reverse())))
      break
    default:
      return null // text/image/line/arrow/svg 不可直接布尔
  }
  // 描边纳入几何：轮廓膨胀 strokeWidth/2
  // ⚠️ 膨胀对角平分线法只对凸轮廓安全；文字/心形等复杂凹曲线路径膨胀会自交 → 产生碎片，不做
  const safeInflate = l.type !== 'path' && l.type !== 'heart'
  const sw = safeInflate && l.strokeWidth > 0 ? l.strokeWidth / 2 : 0
  if (sw) result = inflatePolys(result, sw)
  return result
}

/** SVG path d（M/L/C/Q/Z）→ 多边形环（坐标 + 偏移量 ox,oy） */
function pathDToPolygon(d, ox = 0, oy = 0) {
  const cmds = d.match(/[MLCQZmlcqz][^MLCQZmlcqz]*/g) || []
  const rings = []
  let cur = null
  let start = null
  let pos = [0, 0]
  const P = (x, y) => [x + ox, y + oy]
  cmds.forEach(cmd => {
    const c = cmd[0]
    const nums = (cmd.slice(1).match(/-?[\d.]+/g) || []).map(Number)
    if (c === 'M' && nums.length >= 2) {
      if (cur && cur.length > 2) rings.push(cur)
      cur = [P(nums[0], nums[1])]
      start = P(nums[0], nums[1])
      pos = [nums[0], nums[1]]
    } else if (c === 'm' && nums.length >= 2) {
      if (cur && cur.length > 2) rings.push(cur)
      pos = [pos[0] + nums[0], pos[1] + nums[1]]
      cur = [P(pos[0], pos[1])]
      start = P(pos[0], pos[1])
    } else if (c === 'L' && nums.length >= 2) {
      pos = [nums[0], nums[1]]
      cur && cur.push(P(pos[0], pos[1]))
    } else if (c === 'l' && nums.length >= 2) {
      pos = [pos[0] + nums[0], pos[1] + nums[1]]
      cur && cur.push(P(pos[0], pos[1]))
    } else if (c === 'C' && nums.length >= 6) {
      const pts = sampleCubic(P(pos[0], pos[1]), P(nums[0], nums[1]), P(nums[2], nums[3]), P(nums[4], nums[5]))
      cur && cur.push(...pts)
      pos = [nums[4], nums[5]]
    } else if (c === 'c' && nums.length >= 6) {
      const rel = [[nums[0], nums[1]], [nums[2], nums[3]], [nums[4], nums[5]]].map(p => [pos[0] + p[0], pos[1] + p[1]])
      const pts = sampleCubic(P(pos[0], pos[1]), P(rel[0][0], rel[0][1]), P(rel[1][0], rel[1][1]), P(rel[2][0], rel[2][1]))
      cur && cur.push(...pts)
      pos = rel[2]
    } else if (c === 'Q' && nums.length >= 4) {
      // 二次贝塞尔 → 近似为三次
      const p0 = P(pos[0], pos[1])
      const q = P(nums[0], nums[1])
      const p3 = P(nums[2], nums[3])
      const p1 = [p0[0] + (2 / 3) * (q[0] - p0[0]), p0[1] + (2 / 3) * (q[1] - p0[1])]
      const p2 = [p3[0] + (2 / 3) * (q[0] - p3[0]), p3[1] + (2 / 3) * (q[1] - p3[1])]
      cur && cur.push(...sampleCubic(p0, p1, p2, p3))
      pos = [nums[2], nums[3]]
    } else if (c === 'Z' || c === 'z') {
      if (cur) { cur.push(cur[0]); rings.push(cur); cur = null; pos = start || [0, 0] }
    }
  })
  if (cur && cur.length > 2) rings.push(cur)
  return rings
}

/** 多边形数组 → SVG path d（polygon-clipping 结果 = [[环]]；外环+洞都输出，SVG nonzero 规则自动挖洞） */
function polygonsToPathD(polys) {
  return (polys || []).map(poly =>
    (poly || []).map(ring => {
      if (!ring || ring.length < 3) return ''
      const pts = ring.map(p => `${Math.round(p[0] * 10) / 10} ${Math.round(p[1] * 10) / 10}`)
      return `M${pts[0]} L${pts.slice(1).join(' L')} Z`
    }).filter(Boolean).join(' ')
  ).filter(Boolean).join(' ')
}

/**
 * 布尔运算：多个形状 → 新路径图层数据列表（WPS 式：第一个 = 主物体）
 * - union：全部合并；intersection：全部相交；xor：全部异或
 * - difference：主物体（第一个）减去其余所有（其余先合并为整体）
 * 按连通区域拆分：分离部分 = 多个独立图层。返回数组或 null
 */
export function combineShapes(layers, op) {
  if (!Array.isArray(layers) || layers.length < 2) return null
  const raw = layers.map(shapeToPolygon)
  if (raw.some(p => !p)) return null
  // 统一方向：外环 CCW、洞 CW（shapeToPolygon 已处理，这里再兜底）
  const polys = raw.map(ps => ps.map((ring, i) => (i === 0 ? ensureCCW(ring) : ensureCCW(ring).reverse())))
  let result
  try {
    if (op === 'union') result = PC.union(...polys)
    else if (op === 'difference') result = PC.difference(polys[0], ...polys.slice(1))
    else if (op === 'intersection') result = PC.intersection(...polys)
    else if (op === 'xor') result = PC.xor(...polys)
    else return null
  } catch {
    return null
  }
  if (!result || !result.length) return null
  // 每个多边形（外环+洞）→ 独立图层数据（各自归一化）
  const out = []
  result.forEach(poly => {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
    poly.forEach(ring => ring.forEach(p => {
      if (p[0] < minX) minX = p[0]
      if (p[1] < minY) minY = p[1]
      if (p[0] > maxX) maxX = p[0]
      if (p[1] > maxY) maxY = p[1]
    }))
    if (!isFinite(minX)) return
    const localPoly = poly.map(ring => ring.map(p => [p[0] - minX, p[1] - minY]))
    out.push({
      type: 'path',
      pathD: polygonsToPathD([localPoly]),
      x: Math.round(minX), y: Math.round(minY),
      w: Math.round(maxX - minX) || 10, h: Math.round(maxY - minY) || 10,
    })
  })
  return out.length ? out : null
}

/** SVG path d 斜切变换（x' = x + k·y，模拟斜体） */
function skewPathD(d, k) {
  return d.replace(/([MLCQZmlcqz])([^MLCQZmlcqz]*)/g, (m, cmd, rest) => {
    if (/[Zz]/.test(cmd)) return m
    const nums = (rest.match(/-?[\d.]+/g) || []).map(Number)
    for (let i = 0; i + 1 < nums.length; i += 2) nums[i] = nums[i] + k * nums[i + 1]
    return cmd + nums.map(n => String(Math.round(n * 1000) / 1000)).join(' ')
  })
}

/** 文字 → 形状路径（opentype 解析字体，贝塞尔路径）
 * 用 fetch + parse（不依赖 opentype.load 的 CJS/ESM interop，最稳）
 * 属性保留：bold → 结果图层描边加粗（描边色=文字色，布尔时描边纳入几何）；italic → 路径斜切；underline → 下划线子路径 */
export async function textToShape(layer) {
  if (!layer || !layer.text) return null
  try {
    const resp = await fetch('/fonts/' + fontFileFor(layer.fontFamily))
    if (!resp.ok) { console.error('[textToShape] 字体加载失败:', resp.status); return null }
    const buf = await resp.arrayBuffer()
    const parseFn = opentypeNS.parse || (opentypeNS.default && opentypeNS.default.parse)
    if (!parseFn) { console.error('[textToShape] opentype.parse 不可用'); return null }
    const font = parseFn(buf)
    const fs = layer.fontSize || 20
    const path = font.getPath(layer.text, 0, 0, fs)
    const bb = path.getBoundingBox()
    if (!bb || bb.x2 <= bb.x1 || bb.y2 <= bb.y1) { console.error('[textToShape] 文字包围盒无效'); return null }
    const textW = bb.x2 - bb.x1
    const textH = bb.y2 - bb.y1
    // ⚠️ 坐标系必须对齐清楚（这里改过一次，旧实现把文字转出来是**看不见的**）：
    //   文字图层 `.ss-tx` 是 flex 居中（align-items:center / justify-content:center），
    //   而 path 图层渲染成 `<svg viewBox="0 0 w h"><path d="…"/></svg>`，
    //   pathD 的局部原点就是那个 box 的左上角。
    //   ⇒ ① pathD 必须以 (0,0) 起（不能把居中量 offX 烘进 pathD，否则字形跑到 viewBox 外面被裁掉）；
    //      ② 形状 box 的位置按"居中"反推；③ 垂直方向同样要居中，直接用 bb.y1 会正好差一个 ascender。
    const boxW = layer.w || textW
    const boxH = layer.h || textH
    const align = layer.align || 'center'
    let posX = layer.x
    if (align === 'center') posX = layer.x + (boxW - textW) / 2
    else if (align === 'right') posX = layer.x + boxW - textW
    const posY = layer.y + (boxH - textH) / 2
    const p2 = font.getPath(layer.text, -bb.x1, -bb.y1, fs)
    // 斜体：斜切变换（x' = x + tan(12°)·y，模拟 CSS italic）
    let pathD = p2.toPathData(1)
    if (layer.italic) pathD = skewPathD(pathD, 0.213)
    // 下划线：追加一条矩形子路径（基线下方；坐标同样是局部 0..textW）
    if (layer.underline) {
      const x0 = 0
      const x1 = textW
      const yBase = -bb.y1 + fs * 0.1 // 基线在局部坐标里的位置
      const thick = fs * 0.06
      pathD += ` M${x0.toFixed(1)} ${yBase.toFixed(1)} L${x1.toFixed(1)} ${yBase.toFixed(1)} L${x1.toFixed(1)} ${(yBase + thick).toFixed(1)} L${x0.toFixed(1)} ${(yBase + thick).toFixed(1)} Z`
    }
    // 加粗/粗细：描边加粗（描边色=文字色，视觉保留；布尔运算时描边自动纳入几何）
    const bold = layer.strokeWidth > 0 ? layer.strokeWidth : (layer.bold ? Math.max(1, fs * 0.1) : 0)
    return {
      type: 'path',
      pathD,
      x: Math.round(posX), y: Math.round(posY),
      w: Math.round(textW) || 10, h: Math.round(textH) || 10,
      strokeWidth: bold,
      strokeColor: bold ? (layer.color || '#333333') : undefined,
      strokeDash: '',
      noFill: false,
    }
  } catch (e) {
    console.error('[textToShape]', e)
    return null
  }
}
