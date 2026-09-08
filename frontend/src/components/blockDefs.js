/**
 * Scratch 式积木库定义（19 积木，MVP）
 * 分类：trigger(触发/紫·帽子) / motion(运动/蓝) / looks(外观/绿) / control(控制/黄·可包裹)
 * 参数：{ type:'number'|'color'|'easing', label, default, step }
 */
export const BLOCK_CATS = [
  { key: 'trigger', name: '触发', color: '#9966ff' },
  { key: 'motion', name: '运动', color: '#4c97ff' },
  { key: 'looks', name: '外观', color: '#4caf50' },
  { key: 'control', name: '控制', color: '#ffab19' },
]

const N = (label, def, step) => ({ type: 'number', label, default: def, step: step || 0.1 })
const E = () => ({ type: 'easing', label: '', default: 'ease-out' })
const C = (def) => ({ type: 'color', label: '', default: def })
// 下拉参数（触发区域等）：options = [[value, 显示名], ...]
const S = (def, options) => ({ type: 'select', label: '触发区域', default: def, options })

/** 触发区域选项（SMIL pointer-events）：
 *  painted=可见填充/描边区域（默认）；all=整个图层区域（含透明内部，noFill 时也能点）；visibleFill=仅填充；visibleStroke=仅描边；
 *  custom=用户自定义矩形区域（画板拖拽绘制，存帽子 params.areaRect={x,y,w,h}） */
export const TRIGGER_AREAS = [
  ['painted', '填充/描边区域'],
  ['all', '整个区域（含透明）'],
  ['visibleFill', '仅填充'],
  ['visibleStroke', '仅描边'],
  ['custom', '自定义矩形'],
]

export const BLOCK_DEFS = {
  // ===== 触发（帽子） =====
  onClick: { cat: 'trigger', name: '当点击时', hat: true, params: { area: S('painted', TRIGGER_AREAS) } },
  onAuto: { cat: 'trigger', name: '当自动时', hat: true, params: {} },
  onHover: { cat: 'trigger', name: '当悬停时', hat: true, params: { area: S('painted', TRIGGER_AREAS) } },
  // ===== 运动 =====
  moveX: { cat: 'motion', name: '移动X', params: { distance: N('px', 50, 5), duration: N('s', 0.5), easing: E() } },
  moveY: { cat: 'motion', name: '移动Y', params: { distance: N('px', 50, 5), duration: N('s', 0.5), easing: E() } },
  rotate: { cat: 'motion', name: '旋转', params: { angle: N('°', 360, 10), duration: N('s', 0.5), easing: E() } },
  scale: { cat: 'motion', name: '缩放', params: { to: N('倍', 1.5, 0.1), duration: N('s', 0.5), easing: E() } },
  scaleX: { cat: 'motion', name: '缩放X', params: { to: N('倍', 1.5, 0.1), duration: N('s', 0.5), easing: E() } },
  scaleY: { cat: 'motion', name: '缩放Y', params: { to: N('倍', 1.5, 0.1), duration: N('s', 0.5), easing: E() } },
  float: { cat: 'motion', name: '浮动', params: { distance: N('px', 20, 5), duration: N('s', 2), easing: E() } },
  bounce: { cat: 'motion', name: '弹跳', params: { height: N('px', 30, 5), times: N('次', 3, 1), duration: N('s', 1) } },
  shake: { cat: 'motion', name: '抖动', params: { amplitude: N('px', 8, 1), times: N('次', 3, 1), duration: N('s', 0.5) } },
  swing: { cat: 'motion', name: '摇摆', params: { angle: N('°', 12, 1), duration: N('s', 1), easing: E() } },
  pulse: { cat: 'motion', name: '呼吸', params: { to: N('倍', 1.06, 0.01), duration: N('s', 1), easing: E() } },
  wave: { cat: 'motion', name: '波浪', params: { distance: N('px', 10, 1), times: N('次', 2, 1), duration: N('s', 1) } },
  flipX: { cat: 'motion', name: '翻转', params: { duration: N('s', 0.6), easing: E() } },
  // ===== 外观 =====
  fadeIn: { cat: 'looks', name: '淡入', params: { duration: N('s', 0.8), easing: E() } },
  fadeOut: { cat: 'looks', name: '淡出', params: { duration: N('s', 0.8), easing: E() } },
  changeColor: { cat: 'looks', name: '变色', params: { color: C('#ff9800'), duration: N('s', 0.5), easing: E() } },
  show: { cat: 'looks', name: '显示', params: {} },
  hide: { cat: 'looks', name: '隐藏', params: {} },
  flash: { cat: 'looks', name: '闪烁', params: { times: N('次', 3, 1), duration: N('s', 0.4) } },
  breathing: { cat: 'looks', name: '呼吸灯', params: { min: N('透明', 0.3, 0.05), duration: N('s', 1) } },
  heartbeat: { cat: 'looks', name: '心跳', params: { to: N('倍', 1.2, 0.05), duration: N('s', 1), easing: E() } },
  // ===== 控制（可包裹 children） =====
  wait: { cat: 'control', name: '等待', params: { seconds: N('s', 0.5) } },
  repeat: { cat: 'control', name: '重复', wrap: true, params: { count: N('次', 3, 1) } },
  forever: { cat: 'control', name: '无限循环', wrap: true, params: {} },
  parallel: { cat: 'control', name: '同时执行', wrap: true, params: {} },
  sequence: { cat: 'control', name: '顺序执行', wrap: true, params: {} },
}

/** 默认参数值 */
export function defaultParams(type) {
  const def = BLOCK_DEFS[type]
  const out = {}
  if (def && def.params) {
    Object.entries(def.params).forEach(([k, v]) => { out[k] = v.default })
  }
  return out
}

/** 新建积木节点 */
export function newBlock(type, children = []) {
  return { id: 'b' + Math.random().toString(36).slice(2, 9), type, params: defaultParams(type), children }
}

/** 分类颜色 */
export function catColor(cat) {
  const c = BLOCK_CATS.find(x => x.key === cat)
  return c ? c.color : '#888'
}

/** 分类名 */
export function catName(cat) {
  const c = BLOCK_CATS.find(x => x.key === cat)
  return c ? c.name : cat
}

/** 积木可编辑参数列表（显示在积木上） */
export function blockParamEntries(type) {
  const def = BLOCK_DEFS[type]
  return def && def.params ? Object.entries(def.params) : []
}

/** 缓动选项 */
export const BLOCK_EASINGS = ['ease', 'linear', 'ease-in', 'ease-out', 'ease-in-out']
