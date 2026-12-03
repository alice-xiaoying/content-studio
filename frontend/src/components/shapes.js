/**
 * 形状库：Scratch 工作台可添加的形状图层
 * SHAPES 用于添加菜单；shapeSvg() 生成形状的 SVG 内部标签（舞台预览 + 公众号导出共用）
 * 注：rect/circle 是已有基础形状（rect 含圆角），其余为新增形状
 */
export const SHAPES = [
  { type: 'rect', name: '矩形', icon: '▭' },
  { type: 'circle', name: '圆形', icon: '◯' },
  { type: 'ellipse', name: '椭圆', icon: '⬭' },
  { type: 'triangle', name: '三角形', icon: '△' },
  { type: 'pentagon', name: '五边形', icon: '⬠' },
  { type: 'hexagon', name: '六边形', icon: '⬡' },
  { type: 'star', name: '五角星', icon: '★' },
  { type: 'heart', name: '心形', icon: '♥' },
  { type: 'diamond', name: '菱形', icon: '◇' },
  { type: 'line', name: '线条', icon: '╱' },
  { type: 'arrow', name: '箭头', icon: '➤' },
]

/** 全部形状类型（用于渲染分支判断） */
export const SHAPE_TYPES = SHAPES.map(s => s.type)

/** 多边形顶点（cx,cy 中心；rx/ry 外接椭圆半轴——宽高独立，拉方框形状跟随变形；r 内半径比例=星形） */
function polyPoints(cx, cy, rx, ry, n, r) {
  const pts = []
  const total = r ? n * 2 : n
  for (let i = 0; i < total; i++) {
    const k = r && i % 2 === 1 ? r : 1
    const a = (Math.PI * 2 * i) / total - Math.PI / 2
    pts.push(`${(cx + rx * k * Math.cos(a)).toFixed(1)},${(cy + ry * k * Math.sin(a)).toFixed(1)}`)
  }
  return pts.join(' ')
}

/** 心形 path（单位 100×100 缩放拉伸到 w×h——宽高独立变形）
 *  导出给 booleanOps 用：布尔运算必须按**同一条曲线**采样，否则运算结果和屏幕上看到的不是一个形状 */
export function heartPath(w, h) {
  const pt = (x, y) => `${(x * w / 100).toFixed(1)},${(y * h / 100).toFixed(1)}`
  return `M${pt(50, 88)} ` +
    `C${pt(8, 55)} ${pt(5, 20)} ${pt(30, 10)} ` +
    `C${pt(45, 3)} ${pt(50, 18)} ${pt(50, 18)} ` +
    `C${pt(55, 3)} ${pt(70, 10)} ${pt(95, 20)} ${pt(92, 55)} ` +
    `${pt(50, 88)} Z`
}

/**
 * 形状 → SVG 内部标签串（尺寸 = w×h，颜色 = color；rect 支持圆角 radius）
 * 多个元素（箭头=线+头）返回拼接串；调用处可对每个闭合标签插入 SMIL 动画
 */
export function shapeSvg(type, w, h, color, radius) {
  const c = color || '#0078d4'
  const W = w || 120
  const H = h || 90
  const cx = W / 2
  const cy = H / 2
  switch (type) {
    case 'rect':
      return `<rect x="0" y="0" width="${W}" height="${H}" rx="${radius || 0}"/>`
    case 'circle':
      // 圆形保持正圆（内切于短边），拉方框不影响圆的形状
      return `<circle cx="${cx}" cy="${cy}" r="${Math.min(W, H) / 2}"/>`
    case 'ellipse':
      return `<ellipse cx="${cx}" cy="${cy}" rx="${cx}" ry="${cy}"/>`
    case 'triangle':
      return `<polygon points="${polyPoints(cx, cy, cx, cy, 3)}"/>`
    case 'pentagon':
      return `<polygon points="${polyPoints(cx, cy, cx, cy, 5)}"/>`
    case 'hexagon':
      return `<polygon points="${polyPoints(cx, cy, cx, cy, 6)}"/>`
    case 'star':
      return `<polygon points="${polyPoints(cx, cy, cx, cy, 5, 0.4)}"/>`
    case 'heart':
      return `<path d="${heartPath(W, H)}"/>`
    case 'diamond':
      return `<polygon points="${polyPoints(cx, cy, cx, cy, 4)}"/>`
    case 'line': {
      return `<line x1="0" y1="${cy}" x2="${W}" y2="${cy}"/>`
    }
    case 'arrow': {
      const head = Math.max(8, Math.round(Math.min(W, H) * 0.28))
      const x2 = W - head * 0.4
      return `<line x1="0" y1="${cy}" x2="${x2}" y2="${cy}"/>` +
        `<polygon points="${x2},${cy - head / 2} ${W},${cy} ${x2},${cy + head / 2}"/>`
    }
    default:
      return `<rect x="0" y="0" width="${W}" height="${H}" rx="${radius || 0}"/>`
  }
}

/** 形状填充/边框属性串（fill/stroke/stroke-width/stroke-dasharray）
 *  填充：l.color（noFill=true 时 none）；边框：l.strokeColor + l.strokeWidth>0 才生效；线型：l.strokeDash
 *  线条类（line/arrow）：线色=填充色字段，线宽=strokeWidth（0 用默认），虚线可用 */
export function shapeAttrs(l, w, h) {
  const ww = w || 120
  const hh = h || 90
  const isLine = l.type === 'line' || l.type === 'arrow'
  if (isLine) {
    const sw = l.strokeWidth > 0 ? l.strokeWidth : Math.max(2, Math.round(Math.min(ww, hh) * 0.06))
    const dash = l.strokeDash ? ` stroke-dasharray="${l.strokeDash}"` : ''
    return ` fill="none" stroke="${l.color || '#0078d4'}" stroke-width="${sw}"${dash}`
  }
  const fill = l.noFill ? 'none' : (l.color || '#0078d4')
  const hasStroke = l.strokeColor && l.strokeWidth > 0
  const stroke = hasStroke ? l.strokeColor : 'none'
  const sw = hasStroke ? l.strokeWidth : 0
  const dash = hasStroke && l.strokeDash ? ` stroke-dasharray="${l.strokeDash}"` : ''
  return ` fill="${fill}" stroke="${stroke}" stroke-width="${sw}"${dash}`
}
