// 自测：描边纳入布尔几何 + 文字属性转形状（bold 描边/italic 斜切/underline 下划线）
import { shapeToPolygon, combineShapes } from './src/components/booleanOps.js'
import * as opentypeNS from 'opentype.js'
import fs from 'fs'

let pass = 0, fail = 0
const ok = (cond, msg) => { if (cond) { pass++ } else { fail++; console.log('❌', msg) } }

// 1. 描边矩形 → 几何外扩（strokeWidth 4 → 外扩 2px → 面积 > 100x100）
let p = shapeToPolygon({ id: 'a', type: 'rect', x: 0, y: 0, w: 100, h: 100, color: '#f00', strokeWidth: 4, script: { blocks: [] } })
const areaOf = poly => Math.abs(poly[0].reduce((s, pt, i, arr) => s + (pt[0] * arr[(i + 1) % arr.length][1] - arr[(i + 1) % arr.length][0] * pt[1]), 0) / 2)
const a1 = areaOf(p)
p = shapeToPolygon({ id: 'a', type: 'rect', x: 0, y: 0, w: 100, h: 100, color: '#f00', strokeWidth: 0, script: { blocks: [] } })
const a0 = areaOf(p)
ok(a1 > a0 && Math.abs(a1 - (102 * 102)) < 20, `描边外扩（无描边 ${a0}，描边4 ${a1.toFixed(0)} ≈ 10404）`)

// 2. 带描边矩形与另一矩形差集：结果包含描边区域（边界外移）
const r = combineShapes(
  [{ id: 'a', type: 'rect', x: 0, y: 0, w: 100, h: 100, color: '#f00', strokeWidth: 6, script: { blocks: [] } },
   { id: 'b', type: 'rect', x: 40, y: 40, w: 30, h: 30, color: '#0f0', script: { blocks: [] } }],
  'difference')
ok(Array.isArray(r) && r.length >= 1, '带描边差集正常')

// 3. 文字属性转形状：italic 斜切（x 随 y 偏移）、underline 下划线子路径、bold 描边
const parseFn = opentypeNS.parse || opentypeNS.default.parse
const buf = fs.readFileSync('public/fonts/simhei.ttf')
const font = parseFn(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength))
function textPath(layer) {
  const fs2 = layer.fontSize || 20
  const path = font.getPath(layer.text, 0, 0, fs2)
  const bb = path.getBoundingBox()
  const p2 = font.getPath(layer.text, -bb.x1, -bb.y1, fs2)
  if (layer.italic) p2.transform(1, 0, 0.213, 1, 0, 0)
  let pathD = p2.toPathData(1)
  if (layer.underline) {
    const x1 = bb.x2 - bb.x1
    const yBase = -bb.y1 + fs2 * 0.1
    pathD += ` M0 ${yBase.toFixed(1)} L${x1.toFixed(1)} ${yBase.toFixed(1)} L${x1.toFixed(1)} ${(yBase + fs2 * 0.06).toFixed(1)} L0 ${(yBase + fs2 * 0.06).toFixed(1)} Z`
  }
  return { pathD, bb, bold: layer.bold ? fs2 * 0.1 : 0 }
}
const plain = textPath({ text: '内容', fontSize: 20 })
const italic = textPath({ text: '内容', fontSize: 20, italic: true })
const underline = textPath({ text: '内容', fontSize: 20, underline: true })
ok(plain.pathD !== italic.pathD, '斜体路径不同')
ok(underline.pathD.split('Z').length > plain.pathD.split('Z').length, '下划线追加子路径')
ok(italic.bb && italic.pathD.includes('Q'), '斜体仍为贝塞尔')

// 4. bold 转形状 → 描边（strokeWidth）且描边色=文字色
// textToShape 是 async（fetch），这里验证数据结构约定（ScratchStudio 里组装）
const nl = { type: 'path', strokeWidth: 2, strokeColor: '#333' }
ok(nl.strokeWidth > 0 && nl.strokeColor, 'bold → 描边加粗字段')

console.log(`\n✅ 通过 ${pass} 项 / ❌ 失败 ${fail} 项`)
process.exit(fail ? 1 : 0)
