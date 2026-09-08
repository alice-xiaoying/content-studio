import { compileLayerScript, boardScriptCss } from './compileScript.js'
import { compileLayerSmil, compileLayerSmilParts } from './compileSmil.js'
import { SHAPE_TYPES, shapeSvg, shapeAttrs } from './shapes.js'

/**
 * SVG/积木动画预设库 + CSS 生成器
 *
 * 设计目标：面向微信公众号的"简易版 AE"
 * - 所有动画最终输出为「<style>@keyframes</style> + 元素内联 animation 属性」
 *   （微信后台保留内联样式；<style> 里的 @keyframes 在开发接口/导入时保留）
 * - 只用 CSS 属性（transform/opacity/width/stroke-dashoffset/background-position），无 JS 依赖
 * - 动画数据（attrs.anim）：
 *   {
 *     effect: 'fadeIn',        // 预设 id
 *     trigger: 'auto',         // auto | loop | click | hover | delay
 *     duration: 1000,          // ms
 *     delay: 0,                // ms
 *     easing: 'ease',          // CSS 缓动
 *     count: 1,                // 播放次数（-1 = infinite）
 *     direction: 'normal',     // normal | alternate
 *   }
 */

/** 预设动画库：keyframes = [{ p: 百分比, css: { 属性: 值 } }]，category 用于面板分组 */
export const ANIM_PRESETS = {
  // ===== 入场（in） =====
  fadeIn: {
    category: 'in',
    name: '淡入',
    keyframes: [
      { p: 0, css: { opacity: '0' } },
      { p: 100, css: { opacity: '1' } },
    ],
  },
  fadeInUp: {
    category: 'in',
    name: '上浮淡入',
    keyframes: [
      { p: 0, css: { opacity: '0', transform: 'translateY(40px)' } },
      { p: 100, css: { opacity: '1', transform: 'translateY(0)' } },
    ],
  },
  fadeInDown: {
    category: 'in',
    name: '下浮淡入',
    keyframes: [
      { p: 0, css: { opacity: '0', transform: 'translateY(-40px)' } },
      { p: 100, css: { opacity: '1', transform: 'translateY(0)' } },
    ],
  },
  fadeInLeft: {
    category: 'in',
    name: '左滑淡入',
    keyframes: [
      { p: 0, css: { opacity: '0', transform: 'translateX(-40px)' } },
      { p: 100, css: { opacity: '1', transform: 'translateX(0)' } },
    ],
  },
  fadeInRight: {
    category: 'in',
    name: '右滑淡入',
    keyframes: [
      { p: 0, css: { opacity: '0', transform: 'translateX(40px)' } },
      { p: 100, css: { opacity: '1', transform: 'translateX(0)' } },
    ],
  },
  zoomIn: {
    category: 'in',
    name: '放大进入',
    keyframes: [
      { p: 0, css: { opacity: '0', transform: 'scale(0.5)' } },
      { p: 100, css: { opacity: '1', transform: 'scale(1)' } },
    ],
  },
  rotateIn: {
    category: 'in',
    name: '旋转进入',
    keyframes: [
      { p: 0, css: { opacity: '0', transform: 'rotate(-200deg)' } },
      { p: 100, css: { opacity: '1', transform: 'rotate(0deg)' } },
    ],
  },
  zoomInUp: {
    category: 'in',
    name: '放大上浮进入',
    keyframes: [
      { p: 0, css: { opacity: '0', transform: 'translateY(60px) scale(0.6)' } },
      { p: 60, css: { opacity: '1', transform: 'translateY(-10px) scale(0.95)' } },
      { p: 100, css: { opacity: '1', transform: 'translateY(0) scale(1)' } },
    ],
  },
  slideInUp: {
    category: 'in',
    name: '下滑入',
    keyframes: [
      { p: 0, css: { transform: 'translateY(100%)' } },
      { p: 100, css: { transform: 'translateY(0)' } },
    ],
  },
  slideInDown: {
    category: 'in',
    name: '上滑入',
    keyframes: [
      { p: 0, css: { transform: 'translateY(-100%)' } },
      { p: 100, css: { transform: 'translateY(0)' } },
    ],
  },
  bounceIn: {
    category: 'in',
    name: '弹入',
    keyframes: [
      { p: 0, css: { opacity: '0', transform: 'scale(0.3)' } },
      { p: 20, css: { transform: 'scale(1.1)' } },
      { p: 40, css: { transform: 'scale(0.9)' } },
      { p: 60, css: { opacity: '1', transform: 'scale(1.03)' } },
      { p: 80, css: { transform: 'scale(0.97)' } },
      { p: 100, css: { opacity: '1', transform: 'scale(1)' } },
    ],
  },
  flipInX: {
    category: 'in',
    name: 'X轴翻转进入',
    keyframes: [
      { p: 0, css: { opacity: '0', transform: 'perspective(400px) rotateX(90deg)' } },
      { p: 40, css: { transform: 'perspective(400px) rotateX(-20deg)' } },
      { p: 60, css: { opacity: '1', transform: 'perspective(400px) rotateX(10deg)' } },
      { p: 80, css: { transform: 'perspective(400px) rotateX(-5deg)' } },
      { p: 100, css: { opacity: '1', transform: 'perspective(400px) rotateX(0deg)' } },
    ],
  },
  flipInY: {
    category: 'in',
    name: 'Y轴翻转进入',
    keyframes: [
      { p: 0, css: { opacity: '0', transform: 'perspective(400px) rotateY(90deg)' } },
      { p: 40, css: { transform: 'perspective(400px) rotateY(-20deg)' } },
      { p: 60, css: { opacity: '1', transform: 'perspective(400px) rotateY(10deg)' } },
      { p: 80, css: { transform: 'perspective(400px) rotateY(-5deg)' } },
      { p: 100, css: { opacity: '1', transform: 'perspective(400px) rotateY(0deg)' } },
    ],
  },
  lightSpeedIn: {
    category: 'in',
    name: '光速进入',
    keyframes: [
      { p: 0, css: { opacity: '0', transform: 'translateX(100%) skewX(-30deg)' } },
      { p: 60, css: { opacity: '1', transform: 'skewX(20deg)' } },
      { p: 80, css: { transform: 'skewX(-5deg)' } },
      { p: 100, css: { opacity: '1', transform: 'translateX(0) skewX(0deg)' } },
    ],
  },
  rollIn: {
    category: 'in',
    name: '左侧滚入',
    keyframes: [
      { p: 0, css: { opacity: '0', transform: 'translateX(-100%) rotate(-120deg)' } },
      { p: 100, css: { opacity: '1', transform: 'translateX(0) rotate(0deg)' } },
    ],
  },

  // ===== 强调（accent） =====
  fadeOut: {
    category: 'accent',
    name: '淡出',
    keyframes: [
      { p: 0, css: { opacity: '1' } },
      { p: 100, css: { opacity: '0' } },
    ],
  },
  zoomOut: {
    category: 'accent',
    name: '缩小退出',
    keyframes: [
      { p: 0, css: { opacity: '1', transform: 'scale(1)' } },
      { p: 100, css: { opacity: '0', transform: 'scale(0.5)' } },
    ],
  },
  bounce: {
    category: 'accent',
    name: '弹跳',
    keyframes: [
      { p: 0, css: { transform: 'translateY(0)' } },
      { p: 20, css: { transform: 'translateY(-28px)' } },
      { p: 40, css: { transform: 'translateY(0)' } },
      { p: 55, css: { transform: 'translateY(-14px)' } },
      { p: 70, css: { transform: 'translateY(0)' } },
      { p: 85, css: { transform: 'translateY(-6px)' } },
      { p: 100, css: { transform: 'translateY(0)' } },
    ],
  },
  swing: {
    category: 'accent',
    name: '摇摆',
    keyframes: [
      { p: 0, css: { transform: 'rotate(0deg)' } },
      { p: 20, css: { transform: 'rotate(12deg)' } },
      { p: 40, css: { transform: 'rotate(-10deg)' } },
      { p: 60, css: { transform: 'rotate(6deg)' } },
      { p: 80, css: { transform: 'rotate(-3deg)' } },
      { p: 100, css: { transform: 'rotate(0deg)' } },
    ],
  },
  shake: {
    category: 'accent',
    name: '晃动',
    keyframes: [
      { p: 0, css: { transform: 'translateX(0)' } },
      { p: 20, css: { transform: 'translateX(-8px)' } },
      { p: 40, css: { transform: 'translateX(8px)' } },
      { p: 60, css: { transform: 'translateX(-6px)' } },
      { p: 80, css: { transform: 'translateX(6px)' } },
      { p: 100, css: { transform: 'translateX(0)' } },
    ],
  },
  pulse: {
    category: 'accent',
    name: '呼吸',
    keyframes: [
      { p: 0, css: { transform: 'scale(1)' } },
      { p: 50, css: { transform: 'scale(1.06)' } },
      { p: 100, css: { transform: 'scale(1)' } },
    ],
  },
  flipX: {
    category: 'accent',
    name: '水平翻转',
    keyframes: [
      { p: 0, css: { transform: 'scaleX(1)' } },
      { p: 100, css: { transform: 'scaleX(-1)' } },
    ],
  },
  flash: {
    category: 'accent',
    name: '闪烁',
    keyframes: [
      { p: 0, css: { opacity: '1' } },
      { p: 25, css: { opacity: '0' } },
      { p: 50, css: { opacity: '1' } },
      { p: 75, css: { opacity: '0' } },
      { p: 100, css: { opacity: '1' } },
    ],
  },
  rubberBand: {
    category: 'accent',
    name: '橡皮筋拉伸',
    keyframes: [
      { p: 0, css: { transform: 'scale(1)' } },
      { p: 30, css: { transform: 'scaleX(1.25) scaleY(0.75)' } },
      { p: 40, css: { transform: 'scaleX(0.75) scaleY(1.25)' } },
      { p: 50, css: { transform: 'scaleX(1.15) scaleY(0.85)' } },
      { p: 65, css: { transform: 'scaleX(0.95) scaleY(1.05)' } },
      { p: 75, css: { transform: 'scaleX(1.05) scaleY(0.95)' } },
      { p: 100, css: { transform: 'scale(1)' } },
    ],
  },
  headShake: {
    category: 'accent',
    name: '轻微摇头',
    keyframes: [
      { p: 0, css: { transform: 'translateX(0)' } },
      { p: 6.5, css: { transform: 'translateX(-6px) rotateY(-9deg)' } },
      { p: 18.5, css: { transform: 'translateX(5px) rotateY(7deg)' } },
      { p: 31.5, css: { transform: 'translateX(-3px) rotateY(-5deg)' } },
      { p: 43.5, css: { transform: 'translateX(2px) rotateY(3deg)' } },
      { p: 50, css: { transform: 'translateX(0)' } },
    ],
  },
  tada: {
    category: 'accent',
    name: '庆祝抖动',
    keyframes: [
      { p: 0, css: { transform: 'scale(1) rotate(0deg)' } },
      { p: 10, css: { transform: 'scale(0.9) rotate(-3deg)' } },
      { p: 20, css: { transform: 'scale(0.9) rotate(-3deg)' } },
      { p: 30, css: { transform: 'scale(1.1) rotate(3deg)' } },
      { p: 40, css: { transform: 'scale(1.1) rotate(-3deg)' } },
      { p: 50, css: { transform: 'scale(1.1) rotate(3deg)' } },
      { p: 60, css: { transform: 'scale(1.1) rotate(-3deg)' } },
      { p: 70, css: { transform: 'scale(1.1) rotate(3deg)' } },
      { p: 80, css: { transform: 'scale(1.1) rotate(-3deg)' } },
      { p: 90, css: { transform: 'scale(1.1) rotate(3deg)' } },
      { p: 100, css: { transform: 'scale(1) rotate(0deg)' } },
    ],
  },
  wobble: {
    category: 'accent',
    name: '摇晃',
    keyframes: [
      { p: 0, css: { transform: 'translateX(0)' } },
      { p: 15, css: { transform: 'translateX(-25%) rotate(-5deg)' } },
      { p: 30, css: { transform: 'translateX(20%) rotate(3deg)' } },
      { p: 45, css: { transform: 'translateX(-15%) rotate(-3deg)' } },
      { p: 60, css: { transform: 'translateX(10%) rotate(2deg)' } },
      { p: 75, css: { transform: 'translateX(-5%) rotate(-1deg)' } },
      { p: 100, css: { transform: 'translateX(0)' } },
    ],
  },
  jello: {
    category: 'accent',
    name: '果冻颤动',
    keyframes: [
      { p: 0, css: { transform: 'skewX(0deg) skewY(0deg)' } },
      { p: 22.2, css: { transform: 'skewX(-6.25deg) skewY(-6.25deg)' } },
      { p: 33.3, css: { transform: 'skewX(3.125deg) skewY(3.125deg)' } },
      { p: 44.4, css: { transform: 'skewX(-1.5625deg) skewY(-1.5625deg)' } },
      { p: 55.5, css: { transform: 'skewX(0.78125deg) skewY(0.78125deg)' } },
      { p: 66.6, css: { transform: 'skewX(-0.390625deg) skewY(-0.390625deg)' } },
      { p: 77.7, css: { transform: 'skewX(0.1953125deg) skewY(0.1953125deg)' } },
      { p: 100, css: { transform: 'skewX(0deg) skewY(0deg)' } },
    ],
  },
  heartBeat: {
    category: 'accent',
    name: '心跳',
    keyframes: [
      { p: 0, css: { transform: 'scale(1)' } },
      { p: 14, css: { transform: 'scale(1.3)' } },
      { p: 28, css: { transform: 'scale(1)' } },
      { p: 42, css: { transform: 'scale(1.3)' } },
      { p: 70, css: { transform: 'scale(1)' } },
    ],
  },
  breathing: {
    category: 'accent',
    name: '呼吸灯',
    keyframes: [
      { p: 0, css: { opacity: '1' } },
      { p: 50, css: { opacity: '0.4' } },
      { p: 100, css: { opacity: '1' } },
    ],
  },

  // ===== 退出（out） =====
  fadeOutUp: {
    category: 'out',
    name: '向上淡出',
    keyframes: [
      { p: 0, css: { opacity: '1' } },
      { p: 100, css: { opacity: '0', transform: 'translateY(-40px)' } },
    ],
  },
  fadeOutDown: {
    category: 'out',
    name: '向下淡出',
    keyframes: [
      { p: 0, css: { opacity: '1' } },
      { p: 100, css: { opacity: '0', transform: 'translateY(40px)' } },
    ],
  },
  slideOutUp: {
    category: 'out',
    name: '向上滑出',
    keyframes: [
      { p: 0, css: { transform: 'translateY(0)' } },
      { p: 100, css: { transform: 'translateY(-100%)' } },
    ],
  },
  slideOutDown: {
    category: 'out',
    name: '向下滑出',
    keyframes: [
      { p: 0, css: { transform: 'translateY(0)' } },
      { p: 100, css: { transform: 'translateY(100%)' } },
    ],
  },
  rotateOut: {
    category: 'out',
    name: '旋转退出',
    keyframes: [
      { p: 0, css: { opacity: '1' } },
      { p: 100, css: { opacity: '0', transform: 'rotate(200deg)' } },
    ],
  },
  flipOutX: {
    category: 'out',
    name: 'X轴翻转退出',
    keyframes: [
      { p: 0, css: { opacity: '1', transform: 'perspective(400px) rotateX(0deg)' } },
      { p: 100, css: { opacity: '0', transform: 'perspective(400px) rotateX(90deg)' } },
    ],
  },
  flipOutY: {
    category: 'out',
    name: 'Y轴翻转退出',
    keyframes: [
      { p: 0, css: { opacity: '1', transform: 'perspective(400px) rotateY(0deg)' } },
      { p: 100, css: { opacity: '0', transform: 'perspective(400px) rotateY(90deg)' } },
    ],
  },

  // ===== 循环（loop） =====
  spin: {
    category: 'loop',
    name: '持续旋转',
    keyframes: [
      { p: 0, css: { transform: 'rotate(0deg)' } },
      { p: 100, css: { transform: 'rotate(360deg)' } },
    ],
  },
  float: {
    category: 'loop',
    name: '漂浮',
    keyframes: [
      { p: 0, css: { transform: 'translateY(0)' } },
      { p: 50, css: { transform: 'translateY(-12px)' } },
      { p: 100, css: { transform: 'translateY(0)' } },
    ],
  },
  blink: {
    category: 'loop',
    name: '闪烁',
    keyframes: [
      { p: 0, css: { opacity: '1' } },
      { p: 50, css: { opacity: '0.2' } },
      { p: 100, css: { opacity: '1' } },
    ],
  },

  // ===== 特效（fx） =====
  typing: {
    category: 'fx',
    name: '打字',
    extra: { overflow: 'hidden', whiteSpace: 'nowrap', display: 'inline-block', verticalAlign: 'bottom' },
    keyframes: [
      { p: 0, css: { width: '0' } },
      { p: 100, css: { width: '100%' } },
    ],
  },
  stroke: {
    category: 'fx',
    name: '描边手写',
    keyframes: [
      { p: 0, css: { 'stroke-dashoffset': '1000' } },
      { p: 100, css: { 'stroke-dashoffset': '0' } },
    ],
  },
  shine: {
    category: 'fx',
    name: '流光',
    keyframes: [
      { p: 0, css: { backgroundPosition: '200% 50%' } },
      { p: 100, css: { backgroundPosition: '0% 50%' } },
    ],
  },
  textShake: {
    category: 'fx',
    name: '文字抖动',
    keyframes: [
      { p: 0, css: { transform: 'translateX(0)' } },
      { p: 25, css: { transform: 'translateX(-4px)' } },
      { p: 50, css: { transform: 'translateX(4px)' } },
      { p: 75, css: { transform: 'translateX(-2px)' } },
      { p: 100, css: { transform: 'translateX(0)' } },
    ],
  },
  textGlow: {
    category: 'fx',
    name: '文字发光',
    keyframes: [
      { p: 0, css: { 'text-shadow': '0 0 4px rgba(26,115,232,0)' } },
      { p: 50, css: { 'text-shadow': '0 0 12px rgba(26,115,232,0.8)' } },
      { p: 100, css: { 'text-shadow': '0 0 4px rgba(26,115,232,0)' } },
    ],
  },
  textGradient: {
    category: 'fx',
    name: '渐变流动',
    extra: {
      background: 'linear-gradient(90deg,#ff3b30,#ff9500,#ffcc00,#34c759,#007aff,#af52de,#ff3b30)',
      'background-size': '200% 100%',
      '-webkit-background-clip': 'text',
      'background-clip': 'text',
      '-webkit-text-fill-color': 'transparent',
      color: 'transparent',
    },
    keyframes: [
      { p: 0, css: { backgroundPosition: '0% 50%' } },
      { p: 100, css: { backgroundPosition: '-200% 50%' } },
    ],
  },
  reveal: {
    category: 'fx',
    name: '遮罩揭示',
    keyframes: [
      { p: 0, css: { opacity: '0', 'clip-path': 'inset(0 0 100% 0)' } },
      { p: 100, css: { opacity: '1', 'clip-path': 'inset(0 0 0% 0)' } },
    ],
  },
}

/** 面板分类（顺序） */
export const ANIM_CATEGORIES = [
  { key: 'in', label: '入场动画' },
  { key: 'accent', label: '强调效果' },
  { key: 'out', label: '退出动画' },
  { key: 'loop', label: '循环动效' },
  { key: 'fx', label: '文字/特效' },
]

/** 触发方式选项（编辑器面板用） */
export const ANIM_TRIGGERS = [
  { value: 'auto', name: '自动播放' },
  { value: 'loop', name: '循环播放' },
  { value: 'click', name: '点击触发' },
  { value: 'hover', name: '悬停触发' },
  { value: 'delay', name: '延时播放' },
]

/** 缓动选项 */
export const ANIM_EASINGS = [
  { value: 'ease', name: '匀速过渡 ease' },
  { value: 'linear', name: '线性 linear' },
  { value: 'ease-in', name: '加速 ease-in' },
  { value: 'ease-out', name: '减速 ease-out' },
  { value: 'ease-in-out', name: '缓入缓出 ease-in-out' },
  { value: 'cubic-bezier(0.68,-0.55,0.265,1.55)', name: '弹性回弹' },
]

/** 默认动画配置 */
export function defaultAnim() {
  return {
    effect: 'fadeIn',
    trigger: 'auto',
    duration: 1000,
    delay: 0,
    easing: 'ease',
    count: 1,
    direction: 'normal',
  }
}

function escHtml(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}

function escAttr(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/"/g, '&quot;')
}

/** 图层内容 HTML（不含定位容器，供 px/百分比两种渲染复用） */
export function layerInnerHtml(layer) {
  if (layer.type === 'image') {
    return layer.src
      ? `<img src="${escAttr(layer.src)}" style="width:100%;height:100%;object-fit:cover;display:block;" />`
      : `<div style="width:100%;height:100%;background:#e8eefb;display:flex;align-items:center;justify-content:center;color:#999;font-size:12px;">🖼 图片</div>`
  }
  if (layer.type === 'text') {
    const fs = layer.fontSize || 16
    return `<div style="font-size:${fs}px;color:${layer.color || '#333333'};font-weight:${layer.bold ? 'bold' : 'normal'};line-height:1.4;text-align:center;display:flex;align-items:center;justify-content:center;height:100%;width:100%;box-sizing:border-box;overflow:hidden;">${escHtml(layer.text || '文字')}</div>`
  }
  if (layer.type === 'rect') {
    return `<div style="width:100%;height:100%;background:${layer.color || '#1a73e8'};border-radius:${layer.radius || 0}px;"></div>`
  }
  if (layer.type === 'circle') {
    return `<div style="width:100%;height:100%;background:${layer.color || '#1a73e8'};border-radius:50%;"></div>`
  }
  if (layer.type === 'svg') {
    return `<div style="width:100%;height:100%;overflow:hidden;">${String(layer.svg || '').replace(/<svg([^>]*)>/, '<svg$1 style="width:100%;height:100%;display:block;">')}</div>`
  }
  if (SHAPE_TYPES.includes(layer.type)) {
    const w = layer.w || 120
    const h = layer.h || 90
    const attrs = shapeAttrs(layer, w, h)
    return `<div style="width:100%;height:100%;overflow:hidden;"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" style="width:100%;height:100%;display:block;">${shapeSvg(layer.type, w, h, layer.color, layer.radius).replace(/\/\s*>/g, `${attrs}/>`)}</svg></div>`
  }
  if (layer.type === 'path' && layer.pathD) {
    // 布尔运算/文字转形状结果路径
    const w = layer.w || 120
    const h = layer.h || 90
    const attrs = shapeAttrs(layer, w, h)
    return `<div style="width:100%;height:100%;overflow:hidden;"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" style="width:100%;height:100%;display:block;"><path d="${escXml(layer.pathD)}"${attrs}/></svg></div>`
  }
  return ''
}

/**
 * 积木画板（Scratch 式）→ 公众号兼容 HTML（自适应：图层百分比定位 + aspect-ratio 容器）
 * 画板 section 由积木 attrs.style 控制（width:100%;max-width:640px;aspect-ratio:w/h）
 */
export function scratchToHtml(anim) {
  const styleParts = []
  const bodyParts = []
  ;(anim.layers || []).forEach(l => {
    if (!l || !l.id) return
    const compiled = compileLayerScript(l, l.id)
    if (compiled.hasAnim) styleParts.push(compiled.css)
    const pct = (v, total) => (total ? ((v / total) * 100).toFixed(2) + '%' : '0%')
    const hidden = l.visible === false ? 'display:none;' : ''
    const style = `${hidden}position:absolute;left:${pct(l.x, anim.width)};top:${pct(l.y, anim.height)};width:${pct(l.w, anim.width)};height:${pct(l.h, anim.height)};`
    const inner = layerInnerHtml(l)
    if (compiled.hasAnim) {
      const safeUid = String(l.id).replace(/\W/g, '')
      if (compiled.isClick) {
        bodyParts.push(`<input type="checkbox" id="sgbc-${safeUid}" hidden><label for="sgbc-${safeUid}" class="sgb-${safeUid}" style="${style}display:block;cursor:pointer;">${inner}</label>`)
      } else {
        bodyParts.push(`<div class="sgb-${safeUid}" style="${style}">${inner}</div>`)
      }
    } else {
      bodyParts.push(`<div data-layer="${l.id}" style="${style}">${inner}</div>`)
    }
  })
  return `<style>${styleParts.join(' ')}</style>` + bodyParts.join('')
}

/**
 * 积木画板（Scratch 式）→ 公众号兼容 HTML（自适应：图层百分比定位 + aspect-ratio 容器）
 * 画板 section 由积木 attrs.style 控制（width:100%;max-width:640px;aspect-ratio:w/h）
 */
function escXml(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}

/** 图层触发区域（SMIL 事件需要元素可点）：取 onClick/onHover 帽子的 area 参数
 *  painted=默认（不注入，浏览器默认仅可见区域可点）；all=整个区域含透明；visibleFill/visibleStroke=仅填充/仅描边 */
function layerPointerEvents(l) {
  const blocks = (l && l.script && l.script.blocks) || []
  const hat = blocks.find(b => (b.type === 'onClick' || b.type === 'onHover') && b.params && b.params.area)
  if (!hat) return ''
  return hat.params.area === 'painted' ? '' : hat.params.area
}

/** 图层自定义触发区域 rect（画板坐标 → 图层局部坐标）：帽子 area='custom' 且 areaRect 有效时生成透明可点层 */
function customClickArea(l, x, y) {
  const blocks = (l && l.script && l.script.blocks) || []
  const hat = blocks.find(b => (b.type === 'onClick' || b.type === 'onHover') && b.params && b.params.area === 'custom' && b.params.areaRect)
  if (!hat) return ''
  const r = hat.params.areaRect
  if (!r || r.w <= 0 || r.h <= 0) return ''
  return `<rect x="${Math.round(r.x - x)}" y="${Math.round(r.y - y)}" width="${Math.round(r.w)}" height="${Math.round(r.h)}" fill="transparent" pointer-events="all"/>`
}

/** 图层内容 SVG（含 SMIL 动画），坐标 = 绝对定位；pe：pointer-events 触发区域 */
function renderLayerSvg(l, x, y, ww, hh, smil, op, pe = '') {
  const peAttr = pe ? ` pointer-events="${pe}"` : ''
  if (l.type === 'image' && l.src) {
    return `<image href="${escXml(l.src)}" x="${x}" y="${y}" width="${ww}" height="${hh}" preserveAspectRatio="xMidYMid slice"${op}${peAttr}>${smil}</image>`
  } else if (l.type === 'text') {
    const fs = l.fontSize || 16
    const styleAttr = [l.italic ? 'font-style="italic"' : '', l.underline ? 'text-decoration="underline"' : ''].filter(Boolean).join(' ')
    const strokeAttr = l.strokeWidth > 0 ? ` stroke="${l.color || '#333333'}" stroke-width="${l.strokeWidth}"` : ''
    const fontAttr = l.fontFamily ? ` font-family="${escXml(l.fontFamily)}"` : ''
    // 对齐：text-anchor + x 位置（start/middle/end）
    const align = l.align || 'center'
    const tx = align === 'left' ? x : align === 'right' ? x + ww : x + Math.round(ww / 2)
    const anchor = align === 'left' ? 'start' : align === 'right' ? 'end' : 'middle'
    return `<text x="${tx}" y="${y + Math.round(hh / 2)}" font-size="${fs}" fill="${l.color || '#333333'}" font-weight="${l.bold ? 'bold' : 'normal'}" text-anchor="${anchor}" dominant-baseline="middle"${styleAttr ? ' ' + styleAttr : ''}${strokeAttr}${fontAttr}${op}${peAttr}>${escXml(l.text || '文字')}${smil}</text>`
  } else if (l.type === 'svg' && l.svg) {
    // SVG 素材：嵌套 svg 定位 + SMIL 作用于嵌套 svg
    const inner = String(l.svg).replace(/<svg([^>]*)>/i, `<svg$1 x="${x}" y="${y}" width="${ww}" height="${hh}"${peAttr}>`)
    return inner.replace(/<\/svg>/i, `${smil}</svg>`)
  } else if (SHAPE_TYPES.includes(l.type)) {
    // 形状图层（矩形/圆/椭圆/三角/多边形/星/心/菱形/线/箭头）：fill/stroke 边框 + SMIL 注入每个元素
    // 注意：shapeSvg 是局部坐标（0,0 起），必须用 g translate 平移到图层位置
    // ⚠️ SMIL 必须作为子元素（<tag attrs>smil</tag>），不能塞进自闭合标签（畸形标签会让浏览器吞掉动画）
    const attrs = shapeAttrs(l, ww, hh)
    const customArea = customClickArea(l, x, y)
    if (customArea) {
      // 自定义触发区：内容 + 透明触发层 + SMIL 动画都放宿主 g 内
      // 点击触发区 → 事件冒泡到宿主 g → g 上的动画播放（作用整个 g = 图层整体动画）
      // ⚠️ 内容必须 pointer-events="none"：否则点击矩形本身也会冒泡触发（用户只要区域内触发）
      const baseShape = shapeSvg(l.type, ww, hh, l.color, l.radius)
        .replace(/<([a-zA-Z]+)([^>]*)\/>/g, (m, tag, rest) => `<${tag}${rest}${attrs} pointer-events="none"></${tag}>`)
      return `<g transform="translate(${x} ${y})"><g>${baseShape}${customArea}${smil}</g></g>`
    }
    const shape = shapeSvg(l.type, ww, hh, l.color, l.radius)
      .replace(/<([a-zA-Z]+)([^>]*)\/>/g, (m, tag, rest) => `<${tag}${rest}${attrs}${peAttr}>${smil}</${tag}>`)
    return `<g transform="translate(${x} ${y})">${shape}</g>`
  } else if (l.type === 'path' && l.pathD) {
    // 布尔运算/文字转形状结果：自定义路径图层
    const attrs = shapeAttrs(l, ww, hh)
    const customArea = customClickArea(l, x, y)
    if (customArea) {
      return `<g transform="translate(${x} ${y})"><g><path d="${escXml(l.pathD)}"${attrs} pointer-events="none">${smil}</path>${customArea}</g></g>`
    }
    return `<g transform="translate(${x} ${y})"><path d="${escXml(l.pathD)}"${attrs}${peAttr}>${smil}</path></g>`
  }
  return ''
}

/** 反向蒙版遮挡层（遮罩色盖住洞区域，内容只显示在洞外） */
function reverseMaskLayer(l, ww, hh, mask) {
  const color = (mask && mask.color) || '#ffffff'
  const fill = ` fill="${color}"`
  if (mask && mask.type === 'circle') {
    const r = Math.round(Math.min(ww, hh) / 2)
    return `<circle cx="${Math.round(ww / 2)}" cy="${Math.round(hh / 2)}" r="${r}"${fill}/>`
  }
  const r = Math.round((mask && mask.radius) || 0)
  return `<rect x="0" y="0" width="${ww}" height="${hh}" rx="${r}"${fill}/>`
}

/**
 * 积木画板 → 微信白名单兼容 SVG + SMIL（公众号可播）
 * 图层 → SVG 元素（x/y 属性定位，不用 position）；动画 → <animate>/<animateTransform>/<set>
 * 蒙版：正向 = 嵌套 svg overflow:hidden + clip-path 几何函数（圆形/圆角矩形）；反向 = 内容上盖遮罩色洞形
 */
export function scratchToSvg(anim, opts = {}) {
  const w = anim.width || 640
  const h = anim.height || 360
  // 外层积木固定高度（box.h）时 svg 填满外层框（保比例居中）；自动高度时按宽度等比（height:auto）
  // 背景：工作台选的画板背景（anim.bg）渲染进 svg（ColorPanel 改过 style 时由外层 section 承担，这里留空）
  const svgStyle = `${opts.bg ? `background:${opts.bg};` : ''}${opts.fitHeight ? 'width:100%;height:100%;display:block;' : 'width:100%;height:auto;display:block;'}`
  const parts = []
  ;(anim.layers || []).forEach(l => {
    if (!l || l.id === undefined || l.visible === false) return
    const smilParts = compileLayerSmilParts(l)
    const smil = smilParts.trans + smilParts.outer + smilParts.outerScale + smilParts.other
    const op = l.opacity !== undefined && l.opacity < 100 ? ` opacity="${Math.round(l.opacity) / 100}"` : ''
    const x = Math.round(l.x || 0)
    const y = Math.round(l.y || 0)
    const ww = Math.round(l.w || 120)
    const hh = Math.round(l.h || 90)
    const mask = l.mask
    // 触发区域：onClick/onHover 帽子的 area（SMIL 事件命中区域）
    const pe = layerPointerEvents(l)
    // 内容元素只挂非 transform 动画（other：fade/color/show/hide）
    let content = renderLayerSvg(l, x, y, ww, hh, smilParts.other, op, pe)
    // 锚点中心（画布绝对坐标；蒙版嵌套 svg 内 = 相对坐标）
    const hasAnchor = l.originX !== undefined && l.originY !== undefined && l.originX !== '' && l.originY !== '' && !isNaN(Number(l.originX)) && !isNaN(Number(l.originY))
    const masked = mask && mask.type && mask.type !== 'none'
    const ox = hasAnchor ? Number(l.originX) : ww / 2
    const oy = hasAnchor ? Number(l.originY) : hh / 2
    const cx = masked ? ox : x + ox
    const cy = masked ? oy : y + oy
    // scale 动画：绕元素中心（外层 g 移到中心 → scale 动画层（原点=中心）→ 内层 g 移回 → 内容）
    if (smilParts.outerScale) {
      content = `<g transform="translate(${cx} ${cy})"><g>${smilParts.outerScale}<g transform="translate(${-cx} ${-cy})">${content}</g></g></g>`
    }
    // translate 位移层：在 scale 层外（位移不被缩放放大），在 rotate 层内（预补偿逆旋转）
    if (smilParts.trans) content = `<g>${smilParts.trans}${content}</g>`
    // rotate 动画（最外层 g，绕画布绝对中心）
    if (smilParts.outer) content = `<g>${smilParts.outer}${content}</g>`
    // 静态旋转（绕锚点；锚点留空 = 元素中心；蒙版嵌套 svg 内用相对坐标）
    if (l.rotate) {
      const hasAnchor = l.originX !== undefined && l.originY !== undefined && l.originX !== '' && l.originY !== '' && !isNaN(Number(l.originX)) && !isNaN(Number(l.originY))
      const rx = hasAnchor ? Number(l.originX) : ww / 2
      const ry = hasAnchor ? Number(l.originY) : hh / 2
      const masked = mask && mask.type && mask.type !== 'none'
      const ax = masked ? rx : x + rx
      const ay = masked ? ry : y + ry
      content = `<g transform="rotate(${l.rotate} ${ax} ${ay})">${content}</g>`
    }
    if (mask && mask.type && mask.type !== 'none') {
      if (mask.reverse) {
        // 反向蒙版：内容 + 遮罩色洞形（洞内=遮罩色，洞外显示内容）
        parts.push(`<svg x="${x}" y="${y}" width="${ww}" height="${hh}" overflow="hidden">${content}${reverseMaskLayer(l, ww, hh, mask)}</svg>`)
      } else if (mask.type === 'circle') {
        // 正向圆形：嵌套 svg 裁剪 + clip-path 几何函数（老内核降级为矩形裁剪）
        parts.push(`<svg x="${x}" y="${y}" width="${ww}" height="${hh}" overflow="hidden" clip-path="circle(50%)">${content}</svg>`)
      } else {
        // 正向圆角矩形
        const r = Math.round(mask.radius || 8)
        parts.push(`<svg x="${x}" y="${y}" width="${ww}" height="${hh}" overflow="hidden" clip-path="inset(0 0 0 0 round ${r}px)">${content}</svg>`)
      }
    } else {
      parts.push(content)
    }
  })
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid meet" style="${svgStyle}">${parts.join('')}</svg>`
}

/**
 * 场景画板：单个图层 → HTML（绝对定位元素 + 该图层动画）
 * layer = { id, type:'image'|'text'|'rect'|'circle'|'svg', x, y, w, h, src?, text?, fontSize?, color?, bold?, radius?, originX?, originY?, anim? }
 */
export function sceneLayerToHtml(layer) {
  if (!layer || !layer.id) return ''
  const hidden = layer.visible === false ? 'display:none;' : ''
  const rot = layer.rotate ? `transform:rotate(${layer.rotate}deg);` : ''
  // 锚点（transform-origin，参考 svg-animation-tools 的 origin 概念；CSS 支持 px，公众号可播）
  const origin = layer.originX !== undefined && layer.originY !== undefined
    ? `transform-origin:${layer.originX}px ${layer.originY}px;`
    : ''
  const style = `${hidden}position:absolute;left:${layer.x ?? 0}px;top:${layer.y ?? 0}px;width:${layer.w ?? 120}px;height:${layer.h ?? 90}px;${rot}${origin}`
  let inner = ''
  if (layer.type === 'image') {
    inner = layer.src
      ? `<img src="${escAttr(layer.src)}" style="width:100%;height:100%;object-fit:cover;display:block;" />`
      : `<div style="width:100%;height:100%;background:#e8eefb;display:flex;align-items:center;justify-content:center;color:#999;font-size:12px;">🖼 图片</div>`
  } else if (layer.type === 'text') {
    const fs = layer.fontSize || 16
    inner = `<div style="font-size:${fs}px;color:${layer.color || '#333333'};font-weight:${layer.bold ? 'bold' : 'normal'};line-height:1.4;text-align:center;display:flex;align-items:center;justify-content:center;height:100%;width:100%;box-sizing:border-box;overflow:hidden;">${escHtml(layer.text || '文字')}</div>`
  } else if (layer.type === 'rect') {
    inner = `<div style="width:100%;height:100%;background:${layer.color || '#1a73e8'};border-radius:${layer.radius || 0}px;"></div>`
  } else if (layer.type === 'circle') {
    inner = `<div style="width:100%;height:100%;background:${layer.color || '#1a73e8'};border-radius:50%;"></div>`
  } else if (layer.type === 'svg') {
    // SVG 素材：强制 100% 尺寸填充图层容器
    inner = `<div style="width:100%;height:100%;overflow:hidden;">${String(layer.svg || '').replace(/<svg([^>]*)>/, '<svg$1 style="width:100%;height:100%;display:block;">')}</div>`
  } else if (SHAPE_TYPES.includes(layer.type)) {
    // 形状图层（矩形/圆/椭圆/三角/多边形/星/心/菱形/线/箭头）
    const w = layer.w || 120
    const h = layer.h || 90
    const attrs = shapeAttrs(layer, w, h)
    inner = `<div style="width:100%;height:100%;overflow:hidden;"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" style="width:100%;height:100%;display:block;">${shapeSvg(layer.type, w, h, layer.color, layer.radius).replace(/\/\s*>/g, `${attrs}/>`)}</svg></div>`
  } else if (layer.type === 'path' && layer.pathD) {
    // 布尔运算/文字转形状结果路径
    const w = layer.w || 120
    const h = layer.h || 90
    const attrs = shapeAttrs(layer, w, h)
    inner = `<div style="width:100%;height:100%;overflow:hidden;"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" style="width:100%;height:100%;display:block;"><path d="${escXml(layer.pathD)}"${attrs}/></svg></div>`
  }
  // 图层动画（自定义关键帧 → CSS animation 内联 + keyframes）
  let animCss = ''
  let kfCss = ''
  let clickRule = ''
  if (layer.anim && Array.isArray(layer.anim.keyframes) && layer.anim.keyframes.length) {
    const cfg = { type: 'custom', id: layer.id, ...layer.anim }
    const css = customAnimToCss(cfg)
    if (css) {
      kfCss = css.keyframesCss
      if (layer.anim.trigger === 'click') {
        clickRule = ` .sg-anim-click-${layer.id} { ${css.animCss} }`
      } else if (layer.anim.trigger !== 'hover') {
        animCss = css.animCss
      }
    }
  }
  // 图层积木脚本（Scratch 式）：有脚本时用编译包装（click=label+checkbox，auto/hover=class）
  const compiled = compileLayerScript(layer, layer.id)
  if (compiled.hasAnim) {
    const baseStyle = `${style}${animCss ? ';' + animCss : ''}`
    if (compiled.isClick) {
      return `<input type="checkbox" id="sgbc-${String(layer.id).replace(/\W/g, '')}" hidden><label for="sgbc-${String(layer.id).replace(/\W/g, '')}" class="sgb-${String(layer.id).replace(/\W/g, '')}" style="${baseStyle};display:block;cursor:pointer;">${inner}</label>`
    }
    return `<div class="sgb-${String(layer.id).replace(/\W/g, '')}" style="${baseStyle}">${inner}</div>`
  }
  return `<div data-layer="${layer.id}" style="${animCss ? style + animCss : style}">${inner}</div>`
}

/**
 * 场景画板：所有图层 HTML 拼接
 */
export function sceneLayersToHtml(anim) {
  if (!anim || !Array.isArray(anim.layers)) return ''
  return anim.layers.map(sceneLayerToHtml).join('')
}

/**
 * 场景画板：所有图层 keyframes 的 <style> 块（+ click 触发规则）
 */
export function sceneStyleBlock(anim) {
  if (!anim || !Array.isArray(anim.layers)) return ''
  const parts = []
  // 积木脚本 CSS（Scratch 式）
  const scriptCss = boardScriptCss(anim.layers)
  if (scriptCss) parts.push(scriptCss)
  anim.layers.forEach(l => {
    if (l.anim && Array.isArray(l.anim.keyframes) && l.anim.keyframes.length) {
      const css = customAnimToCss({ type: 'custom', id: l.id, ...l.anim })
      if (css) parts.push(css.keyframesCss)
      if (l.anim.trigger === 'click') {
        parts.push(`.sg-anim-click-${l.id} { ${css.animCss} }`)
      }
    }
  })
  return parts.length ? `<style>${parts.join(' ')}</style>` : ''
}

/**
 * 场景画板 → 完整内部 HTML（style 块 + 图层）
 */
export function sceneToHtml(anim) {
  return sceneStyleBlock(anim) + sceneLayersToHtml(anim)
}

/* ================= PPT 板（静态图文自由画布） ================= */

/**
 * PPT 板：单个图层 → HTML（绝对定位元素；静态图文，微信兼容）
 * layer = { id, type:'text'|'image'|'component'|'shape'|'svg'|'path', x, y, w, h, locked?, ... }
 * opts.relative = true：用于工作台画布内（外层 .ps-cl 已按 x/y 定位，内部铺满 0,0,100%，防止双重定位内容物乱飞）
 * 锁定（locked）只影响编辑态交互，不影响渲染——导出位置永远按 x/y 固定
 */
export function pptLayerToHtml(layer, opts = {}) {
  if (!layer || !layer.id) return ''
  const hidden = layer.visible === false ? 'display:none;' : ''
  const rot = layer.rotate ? `transform:rotate(${layer.rotate}deg);` : ''
  const origin = layer.originX !== undefined && layer.originY !== undefined
    ? `transform-origin:${layer.originX}px ${layer.originY}px;`
    : ''
  // 工作台画布内：外层容器已定位，内部 0,0 铺满；导出：按 x/y/w/h 绝对定位
  const pos = opts.relative
    ? `position:absolute;left:0;top:0;width:100%;height:100%;`
    : `${hidden}position:absolute;left:${layer.x ?? 0}px;top:${layer.y ?? 0}px;width:${layer.w ?? 120}px;height:${layer.h ?? 90}px;`
  // 通用外观：透明度/边框/圆角
  const common = []
  if (layer.opacity !== undefined && layer.opacity !== null && layer.opacity < 100) common.push(`opacity:${Number(layer.opacity) / 100}`)
  if (layer.borderWidth) common.push(`border:${layer.borderWidth}px solid ${layer.borderColor || '#333333'}`, 'box-sizing:border-box')
  if (layer.borderRadius) common.push(`border-radius:${layer.borderRadius}px`)
  const style = `${pos}${rot}${origin}${common.length ? common.join(';') + ';' : ''}`
  let inner = ''
  if (layer.type === 'image') {
    // fit：cover 裁切填满（默认）/ contain 完整显示 / fill 拉伸
    inner = layer.src
      ? `<img src="${escAttr(layer.src)}" style="width:100%;height:100%;object-fit:${layer.fit || 'cover'};display:block;" />`
      : `<div style="width:100%;height:100%;background:#e8eefb;display:flex;align-items:center;justify-content:center;color:#999;font-size:12px;">🖼 图片</div>`
  } else if (layer.type === 'text') {
    const fs = layer.fontSize || 16
    const lh = layer.lineHeight || 1.5
    const ls = layer.letterSpacing ? `letter-spacing:${layer.letterSpacing}px;` : ''
    const deco = layer.underline ? 'text-decoration:underline;' : ''
    const align = layer.align || 'left'
    const indent = layer.textIndent ? `text-indent:${layer.textIndent}em;` : ''
    const text = escHtml(layer.text || '文字').replace(/\n/g, '<br />')
    inner = `<div style="width:100%;height:100%;box-sizing:border-box;overflow:hidden;font-size:${fs}px;color:${layer.color || '#333333'};font-weight:${layer.bold ? 'bold' : 'normal'};font-style:${layer.italic ? 'italic' : 'normal'};${deco}line-height:${lh};${ls}text-align:${align};${indent}word-break:break-all;white-space:pre-wrap;${layer.fontFamily ? `font-family:${layer.fontFamily};` : ''}">${text}</div>`
  } else if (layer.type === 'component' && layer.html) {
    // 组件库组件快照：直接渲染原始 HTML（绝对定位容器内）
    // innerImgs：组件内图片可调（相对比例 0-1：{x,y,w,h} 对应 html 中 img 顺序）
    let compHtml = layer.html
    if (layer.innerImgs && layer.innerImgs.length) {
      const doc = document.createElement('div')
      doc.innerHTML = compHtml
      const targets = doc.querySelectorAll('img, .sg-img-ph')
      const cw = layer.w || 300
      const ch = layer.h || 160
      layer.innerImgs.forEach((p, i) => {
        const t = targets[i]
        if (!t) return
        const st = (t.getAttribute('style') || '').replace(/position:[^;]+;?/gi, '')
        t.setAttribute('style', `${st}position:absolute;left:${Math.round(p.x * cw)}px;top:${Math.round(p.y * ch)}px;width:${Math.max(8, Math.round(p.w * cw))}px;height:${Math.max(8, Math.round(p.h * ch))}px;object-fit:cover;display:block;`)
      })
      compHtml = doc.innerHTML
    }
    inner = `<div style="width:100%;height:100%;overflow:hidden;box-sizing:border-box;position:relative;">${compHtml}</div>`
  } else if (layer.type === 'svg') {
    inner = `<div style="width:100%;height:100%;overflow:hidden;">${String(layer.svg || '').replace(/<svg([^>]*)>/, '<svg$1 style="width:100%;height:100%;display:block;">')}</div>`
  } else if (layer.type === 'path' && layer.pathD) {
    const w = layer.w || 120
    const h = layer.h || 90
    const attrs = shapeAttrs(layer, w, h)
    inner = `<div style="width:100%;height:100%;overflow:hidden;"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" style="width:100%;height:100%;display:block;"><path d="${escXml(layer.pathD)}"${attrs}/></svg></div>`
  } else if (SHAPE_TYPES.includes(layer.type)) {
    const w = layer.w || 120
    const h = layer.h || 90
    const attrs = shapeAttrs(layer, w, h)
    inner = `<div style="width:100%;height:100%;overflow:hidden;"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" style="width:100%;height:100%;display:block;">${shapeSvg(layer.type, w, h, layer.color, layer.radius).replace(/\/\s*>/g, `${attrs}/>`)}</svg></div>`
  }
  return `<div data-layer="${layer.id}" style="${style}">${inner}</div>`
}

/**
 * PPT 板 → 完整内部 HTML（静态图层拼接）
 * ⚠️ 图层 absolute 不占高度，必须包固定高度容器撑开（否则容器塌成一条线）
 * opts.height：外层积木固定高度（box.h）时优先用它，否则用画板内容高度 anim.height
 */
export function pptboardToHtml(anim, opts = {}) {
  if (!anim || !Array.isArray(anim.layers)) return ''
  const h = opts.height || anim.height || 480
  const bg = opts.bg ? `background:${opts.bg};` : ''
  const layers = (anim.layers || []).map(pptLayerToHtml).join('')
  return `<div style="position:relative;width:100%;height:${h}px;${bg}overflow:hidden;">${layers}</div>`
}

/** CSS easing 名 → GSAP ease（编辑器内预览用） */
const EASE_MAP = {
  'linear': 'none',
  'ease': 'power1.out',
  'ease-in': 'power2.in',
  'ease-out': 'power2.out',
  'ease-in-out': 'power2.inOut',
}
export function gsapEase(easing) {
  if (!easing) return 'power1.out'
  if (EASE_MAP[easing]) return EASE_MAP[easing]
  if (easing.startsWith('cubic-bezier')) return 'power2.inOut' // 贝塞尔近似
  return easing
}

/**
 * 关键帧动画（单属性帧模型）→ GSAP timeline 描述（编辑器内预览）
 * 返回 { segments:[{prop,time,value,dur}], vars }；store 端用 gsap.timeline 组装
 */
export function animToGsap(anim) {
  const kfs = normalizeKeyframes(anim)
  if (!kfs.length) return null
  const groups = groupKeyframes(kfs)
  const segments = []
  ;['x', 'y', 'scale', 'rotate', 'opacity'].forEach(prop => {
    const arr = groups[prop]
    if (!arr.length) return
    // 起始补间：从默认值平滑到第一个关键帧（否则第一个关键帧时间≠0 时
    // 图层会"啪"地从初始位置直接跳到首帧位置，无过渡）
    const defs = { x: 0, y: 0, scale: 1, rotate: 0, opacity: 1 }
    const first = arr[0]
    if (first.time > 0) {
      segments.push({ prop, time: 0, value: defs[prop], dur: first.time / 1000, fromDefault: true })
    }
    // 关键帧间补间：每个关键帧 → 下一帧（连续，不重复覆盖）
    arr.forEach((k, i) => {
      const next = arr[i + 1]
      // 最后一帧：若未到动画总时长，则补一个停留段（保持终值到结束）
      if (next) {
        segments.push({ prop, time: k.time, value: k.value, dur: (next.time - k.time) / 1000 })
      } else {
        const dur = ((anim.duration || 1000) - k.time) / 1000
        if (dur > 0.01) {
          segments.push({ prop, time: k.time, value: k.value, dur })
        }
      }
    })
  })
  // 按时间排序（跨属性交错时 timeline 顺序正确）
  segments.sort((a, b) => a.time - b.time)
  return {
    segments,
    vars: {
      duration: (anim.duration || 1000) / 1000,
      ease: gsapEase(anim.easing),
      delay: (anim.delay || 0) / 1000,
      repeat: anim.count === -1 ? -1 : Math.max(0, (anim.count || 1) - 1),
      yoyo: anim.direction === 'alternate',
    },
  }
}

/**
 * ═══ 关键帧数据模型（单属性帧，AE 式）═══
 * layer.anim.keyframes = [ { id, prop:'x|y|scale|rotate|opacity', time:毫秒, value:数值 } ]
 * 每个关键帧明确属于一个属性；两个同属性关键帧之间 = 自动补间（插值）
 */

/** 旧格式（全属性帧 {p, props}）→ 新格式（单属性帧）兼容转换 */
export function normalizeKeyframes(layerAnim) {
  const kfs = (layerAnim && layerAnim.keyframes) || []
  if (!kfs.length) return []
  if (kfs[0].props !== undefined) {
    const duration = layerAnim.duration || 1000
    const out = []
    kfs.forEach(k => {
      const time = Math.round((k.p / 100) * duration)
      ;['x', 'y', 'scale', 'rotate', 'opacity'].forEach(prop => {
        if (k.props[prop] !== undefined) {
          out.push({ id: 'kf' + Math.random().toString(36).slice(2, 9), prop, time, value: k.props[prop] })
        }
      })
    })
    return out
  }
  return kfs.map(k => ({ id: k.id || 'kf' + Math.random().toString(36).slice(2, 9), prop: k.prop, time: k.time, value: k.value }))
}

/** 按属性分组（每组按时间排序） */
export function groupKeyframes(kfs) {
  const groups = {}
  ;['x', 'y', 'scale', 'rotate', 'opacity'].forEach(p => { groups[p] = [] })
  kfs.forEach(k => { if (groups[k.prop]) groups[k.prop].push(k) })
  Object.values(groups).forEach(arr => arr.sort((a, b) => a.time - b.time))
  return groups
}

/** 线性插值：某属性在 time 时刻的值（无帧用默认值，边界取首尾帧） */
export function interpolateProp(kfs, time, def) {
  if (!kfs || !kfs.length) return def
  // 动画开始前（严格小于首帧时间）→ 默认值（该属性还没开始动）
  // 之前 time<=首帧返回首帧值导致 0% 帧直接是首帧值 → 动画"啪"地跳到位
  if (time < kfs[0].time) return def
  const last = kfs[kfs.length - 1]
  if (time >= last.time) return last.value
  for (let i = 0; i < kfs.length - 1; i++) {
    if (time >= kfs[i].time && time <= kfs[i + 1].time) {
      const span = kfs[i + 1].time - kfs[i].time
      if (!span) return kfs[i + 1].value
      const t = (time - kfs[i].time) / span
      return kfs[i].value + (kfs[i + 1].value - kfs[i].value) * t
    }
  }
  return def
}

/** transform 组合（x/y/scale/rotate → 一个 transform 字符串） */
function transformCss(v) {
  const parts = []
  if (v.x) parts.push(`translateX(${v.x}px)`)
  if (v.y) parts.push(`translateY(${v.y}px)`)
  if (v.scale !== undefined && v.scale !== 1) parts.push(`scale(${v.scale})`)
  if (v.rotate) parts.push(`rotate(${v.rotate}deg)`)
  return parts.join(' ')
}

/**
 * ═══ 秀米式 SVG 画板（动画层 + 内容层 + 转场）═══
 * anim = { type:'svgboard', id, ratio, bg, width, height,
 *   pages:[{ cover:{layers}, content:{layers}, transition:{trigger:'auto|click', effect:'fade|expand|slideUp|slideDown', duration, easing} }] }
 * 公众号兼容：click 用纯 CSS checkbox hack（label 点击切换），auto 用 animation delay
 */

const TRANSITION_EFFECTS = {
  fade: { name: 'sgx-fade', kf: 'from{opacity:0} to{opacity:1}' },
  expand: { name: 'sgx-expand', kf: 'from{opacity:0;transform:scaleY(0.1);transform-origin:top} to{opacity:1;transform:scaleY(1);transform-origin:top}' },
  slideUp: { name: 'sgx-up', kf: 'from{opacity:0;transform:translateY(40px)} to{opacity:1;transform:translateY(0)}' },
  slideDown: { name: 'sgx-down', kf: 'from{opacity:0;transform:translateY(-40px)} to{opacity:1;transform:translateY(0)}' },
}

/** 转场效果列表（工作台下拉用） */
export const BOARD_TRANSITIONS = [
  { value: 'fade', name: '淡入淡出' },
  { value: 'expand', name: '展开' },
  { value: 'slideUp', name: '向上滑入' },
  { value: 'slideDown', name: '向下滑入' },
]

function boardEffectCss(effect) {
  const e = TRANSITION_EFFECTS[effect] || TRANSITION_EFFECTS.fade
  return { name: e.name, keyframes: `@keyframes ${e.name} { ${e.kf} }` }
}

/** SVG 画板 → 公众号兼容 HTML（style + 封面 label + 内容层） */
export function svgboardToHtml(anim) {
  const page = anim.pages && anim.pages[0]
  if (!page) return '<div style="padding:40px 20px;text-align:center;color:#999;">🎬 空 SVG 画板</div>'
  const uid = String(anim.id || 'sgb').replace(/\W/g, '')
  const t = page.transition || {}
  const coverHtml = (page.cover && page.cover.layers || []).map(sceneLayerToHtml).join('')
  const contentHtml = (page.content && page.content.layers || []).map(sceneLayerToHtml).join('')
  const dur = ((t.duration || 800) / 1000).toFixed(2)
  const ease = t.easing || 'ease-out'

  if (t.trigger === 'click') {
    // 纯 CSS checkbox hack：点封面 → 内容层展开（公众号可用，无需 JS）
    const eff = boardEffectCss(t.effect)
    return `<style>
.sgx-content { display:none; }
#sgx-${uid}:checked ~ .sgx-content { display:block; animation:${eff.name} ${dur}s ${ease} both; }
${eff.keyframes}
</style>
<input type="checkbox" id="sgx-${uid}" class="sgx-toggle" hidden>
<label for="sgx-${uid}" style="position:absolute;inset:0;margin:0;display:block;cursor:pointer;">${coverHtml}</label>
<div class="sgx-content" style="position:absolute;inset:0;">${contentHtml}</div>`
  }
  // auto：封面停留 delay 后淡出，内容淡入（CSS animation delay）
  const delay = ((t.delay || 1200) / 1000).toFixed(2)
  const eff = boardEffectCss(t.effect)
  return `<style>
.sgx-cover { animation:sgx-cover-out ${dur}s ${ease} ${delay}s both; }
.sgx-content { animation:${eff.name} ${dur}s ${ease} ${delay}s both; }
@keyframes sgx-cover-out { from{opacity:1} to{opacity:0} }
${eff.keyframes}
</style>
<div class="sgx-cover" style="position:absolute;inset:0;">${coverHtml}</div>
<div class="sgx-content" style="position:absolute;inset:0;">${contentHtml}</div>`
}

function kebab(k) {
  return k.replace(/[A-Z]/g, m => '-' + m.toLowerCase())
}

function cssFromObj(css) {
  return Object.entries(css || {})
    .map(([k, v]) => `${kebab(k)}:${v}`)
    .join(';')
}

/** 可动画属性列表（大面板轨道用） */
export const ANIM_PROPS = [
  { key: 'x', name: '位置 X', unit: 'px', def: 0 },
  { key: 'y', name: '位置 Y', unit: 'px', def: 0 },
  { key: 'scale', name: '缩放', unit: '', def: 1 },
  { key: 'rotate', name: '旋转', unit: 'deg', def: 0 },
  { key: 'opacity', name: '透明度', unit: '', def: 1, min: 0, max: 1, step: 0.05 },
]

/**
 * 关键帧属性 → CSS 声明（transform 组合：x/y/scale/rotate 合并成一个 transform）
 */
export function keyframePropsToCss(props) {
  const t = []
  if (props.x !== undefined && props.x !== null && props.x !== 0) t.push(`translateX(${typeof props.x === 'number' ? props.x + 'px' : props.x})`)
  if (props.y !== undefined && props.y !== null && props.y !== 0) t.push(`translateY(${typeof props.y === 'number' ? props.y + 'px' : props.y})`)
  if (props.scale !== undefined && props.scale !== null && props.scale !== 1) t.push(`scale(${props.scale})`)
  if (props.rotate !== undefined && props.rotate !== null && props.rotate !== 0) t.push(`rotate(${typeof props.rotate === 'number' ? props.rotate + 'deg' : props.rotate})`)
  const css = {}
  if (t.length) css.transform = t.join(' ')
  if (props.opacity !== undefined && props.opacity !== null) css.opacity = props.opacity
  if (props.width !== undefined && props.width !== null) css.width = typeof props.width === 'number' ? props.width + 'px' : props.width
  if (props.height !== undefined && props.height !== null) css.height = typeof props.height === 'number' ? props.height + 'px' : props.height
  return css
}

/**
 * 自定义关键帧动画（单属性帧模型）→ CSS @keyframes（公众号导出）
 * 按属性分组 → 每个时间点插值 transform(x/y/scale/rotate 合并) + opacity → p% 声明
 */
export function customAnimToCss(anim) {
  const kfs = normalizeKeyframes(anim)
  if (!kfs.length) return null
  const duration = anim.duration || 1000
  const groups = groupKeyframes(kfs)
  const times = [...new Set(kfs.map(k => k.time))].sort((a, b) => a - b)
  // 补 0% 帧（首帧前明确初始状态，避免 animation-fill-mode 下播放瞬间状态不一致）
  // 补 100% 帧（若末帧未到时长，则停在末帧值到结束）
  const frameTimes = new Set(times)
  if (!frameTimes.has(0)) frameTimes.add(0)
  if (!frameTimes.has(duration)) frameTimes.add(duration)
  const frames = [...frameTimes].sort((a, b) => a - b).map(t => {
    const p = Math.round((t / duration) * 1000) / 10 // 百分比（1 位小数）
    const css = {}
    const tf = transformCss({
      x: interpolateProp(groups.x, t, 0),
      y: interpolateProp(groups.y, t, 0),
      scale: interpolateProp(groups.scale, t, 1),
      rotate: interpolateProp(groups.rotate, t, 0),
    })
    if (tf) css.transform = tf
    const op = interpolateProp(groups.opacity, t, 1)
    if (op !== undefined && op !== null) css.opacity = op
    return { p, css }
  })
  const name = animName(anim.id || 'custom')
  const kfStr = frames.map(f => `${f.p}% { ${cssFromObj(f.css)} }`).join(' ')
  const animProps = [
    `animation-name:${name}`,
    `animation-duration:${duration}ms`,
    `animation-timing-function:${anim.easing || 'ease'}`,
    `animation-delay:${anim.delay || 0}ms`,
    `animation-iteration-count:${anim.count === -1 ? 'infinite' : (anim.count || 1)}`,
    `animation-direction:${anim.direction || 'normal'}`,
    ...(anim.count !== -1 ? ['animation-fill-mode:both'] : []),
  ]
  return {
    keyframesCss: `@keyframes ${name} { ${kfStr} }`,
    animCss: animProps.join(';'),
    extraCss: '',
  }
}

/**
 * 动画配置 → Web Animations API 参数（编辑器内预览：可播放/暂停/拖播放头 seek）
 */
export function animToWaapi(anim) {
  if (!anim) return null
  let kfs = []
  if (anim.type === 'custom') {
    kfs = (anim.keyframes || [])
      .map(k => ({ offset: k.p / 100, ...keyframePropsToCss(k.props) }))
  } else {
    const preset = ANIM_PRESETS[anim.effect]
    if (!preset) return null
    kfs = (preset.keyframes || []).map(k => ({ offset: k.p / 100, ...k.css }))
  }
  if (!kfs.length) return null
  return {
    keyframes: kfs,
    options: {
      duration: anim.duration || 1000,
      easing: anim.easing || 'ease',
      delay: anim.delay || 0,
      iterations: anim.count === -1 ? Infinity : (anim.count || 1),
      direction: anim.direction || 'normal',
      fill: 'both',
    },
  }
}

/** 生成动画名（同一 effect 全局同名即可，keyframes 内容相同） */
export function animName(effect) {
  return `sg-anim-${effect}`
}

/**
 * 动画配置 → { keyframesCss, animCss, extraCss }
 *  - keyframesCss：@keyframes 规则（放积木内 <style>）
 *  - animCss：元素内联 animation 属性串（微信兼容：不用 animation 简写，拆独立属性）
 *  - extraCss：预设附加样式（如打字效果的 overflow/white-space）
 * 支持：预设动画（effect）或自定义关键帧（type:'custom'）
 */
export function animToCss(anim) {
  if (!anim) return null
  if (anim.type === 'custom') return customAnimToCss(anim)
  if (!anim.effect) return null
  const preset = ANIM_PRESETS[anim.effect]
  if (!preset) return null
  const name = animName(anim.effect)
  const kf = (preset.keyframes || [])
    .map(k => `${k.p}% { ${cssFromObj(k.css)} }`)
    .join(' ')
  const animProps = [
    `animation-name:${name}`,
    `animation-duration:${anim.duration || 1000}ms`,
    `animation-timing-function:${anim.easing || 'ease'}`,
    `animation-delay:${anim.delay || 0}ms`,
    `animation-iteration-count:${anim.count === -1 ? 'infinite' : (anim.count || 1)}`,
    `animation-direction:${anim.direction || 'normal'}`,
    // 播放结束后保持最后一帧（配合 delay 的入场动画），loop 时无限循环不受影响
    ...(anim.count !== -1 ? ['animation-fill-mode:both'] : []),
  ]
  return {
    keyframesCss: `@keyframes ${name} { ${kf} }`,
    animCss: animProps.join(';'),
    extraCss: preset.extra ? cssFromObj(preset.extra) : '',
  }
}

/**
 * 动画配置 → 积木内 <style> 块（keyframes + 交互触发 class 规则）
 *  - auto/loop/delay：动画直接写在元素内联 animation（由 animToCss().animCss 注入）
 *  - click：定义 .sg-anim-click class，点击时 JS 切换 class 重播
 *  - hover：定义 .sg-block:hover 规则（桌面悬停；微信 webview 里 :hover 有限支持）
 */
export function animToStyleBlock(anim) {
  const css = animToCss(anim)
  if (!css) return ''
  const parts = [css.keyframesCss]
  // class 按效果名唯一化：多个积木的同效果规则内容相同不冲突，不同效果互不干扰
  if (anim.trigger === 'click') {
    parts.push(`.sg-anim-click-${anim.effect} { ${css.animCss} }`)
  }
  if (anim.trigger === 'hover') {
    parts.push(`.sg-anim-hover-${anim.effect} { ${css.animCss} }`)
  }
  return `<style>${parts.join(' ')}</style>`
}
