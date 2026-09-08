/**
 * 预设动画 → 积木序列映射（Scratch 工作台"预设"分类用）
 *
 * 设计：每个预设 = 一组积木的堆叠。用户点预设按钮 → 拼装区生成对应积木序列，
 * 可以像普通积木一样修改参数/顺序/嵌套，实现"预设可二次编辑"。
 *
 * 只收录能用现有积木表达的预设（纯 CSS 特殊效果如打字/流光/渐变字不进积木区，
 * 它们仍保留在编辑器动画面板 AnimPanel 里）。
 */
import { newBlock } from './blockDefs.js'

/** 建积木（覆盖默认参数） */
const blk = (type, params = {}, children = []) => {
  const b = newBlock(type, children)
  Object.assign(b.params, params)
  return b
}
/** 同时执行（parallel 包裹两个动作） */
const P = (a, b) => blk('parallel', {}, [a, b])
/** 无限循环（forever 包裹） */
const F = (...children) => blk('forever', {}, children)

export const PRESET_TO_BLOCKS = {
  // ===== 入场 =====
  fadeIn: { blocks: [blk('fadeIn', { duration: 0.8, easing: 'ease-out' })] },
  fadeInUp: { blocks: [P(blk('fadeIn', { duration: 0.8, easing: 'ease-out' }), blk('moveY', { distance: -40, duration: 0.8, easing: 'ease-out' }))] },
  fadeInDown: { blocks: [P(blk('fadeIn', { duration: 0.8, easing: 'ease-out' }), blk('moveY', { distance: 40, duration: 0.8, easing: 'ease-out' }))] },
  fadeInLeft: { blocks: [P(blk('fadeIn', { duration: 0.8, easing: 'ease-out' }), blk('moveX', { distance: -40, duration: 0.8, easing: 'ease-out' }))] },
  fadeInRight: { blocks: [P(blk('fadeIn', { duration: 0.8, easing: 'ease-out' }), blk('moveX', { distance: 40, duration: 0.8, easing: 'ease-out' }))] },
  slideInUp: { blocks: [blk('moveY', { distance: -40, duration: 0.8, easing: 'ease-out' })] },
  slideInDown: { blocks: [blk('moveY', { distance: 40, duration: 0.8, easing: 'ease-out' })] },
  bounceIn: { blocks: [P(blk('fadeIn', { duration: 0.6, easing: 'ease-out' }), blk('bounce', { height: 30, times: 3, duration: 0.4 }))] },

  // ===== 强调 =====
  bounce: { blocks: [blk('bounce', { height: 30, times: 3, duration: 1 })] },
  swing: { blocks: [blk('swing', { angle: 12, duration: 1, easing: 'ease-out' })] },
  shake: { blocks: [blk('shake', { amplitude: 8, times: 3, duration: 0.5 })] },
  headShake: { blocks: [blk('shake', { amplitude: 6, times: 3, duration: 0.5 })] },
  pulse: { blocks: [blk('pulse', { to: 1.06, duration: 1, easing: 'ease-out' })] },
  heartBeat: { blocks: [blk('heartbeat', { to: 1.2, duration: 1, easing: 'ease-out' })] },
  breathing: { blocks: [blk('breathing', { min: 0.3, duration: 1 })] },
  flash: { blocks: [blk('flash', { times: 3, duration: 0.4 })] },
  flipX: { blocks: [blk('flipX', { duration: 0.6, easing: 'ease-out' })] },
  fadeOut: { blocks: [blk('fadeOut', { duration: 0.8, easing: 'ease-out' })] },
  zoomOut: { blocks: [P(blk('fadeOut', { duration: 0.8, easing: 'ease-out' }), blk('scale', { to: 0.5, duration: 0.8, easing: 'ease-out' }))] },

  // ===== 退出 =====
  fadeOutUp: { blocks: [P(blk('fadeOut', { duration: 0.8, easing: 'ease-out' }), blk('moveY', { distance: -40, duration: 0.8, easing: 'ease-out' }))] },
  fadeOutDown: { blocks: [P(blk('fadeOut', { duration: 0.8, easing: 'ease-out' }), blk('moveY', { distance: 40, duration: 0.8, easing: 'ease-out' }))] },
  slideOutUp: { blocks: [blk('moveY', { distance: -100, duration: 0.8, easing: 'ease-out' })] },
  slideOutDown: { blocks: [blk('moveY', { distance: 100, duration: 0.8, easing: 'ease-out' })] },

  // ===== 循环 =====
  float: { blocks: [F(blk('float', { distance: 20, duration: 2, easing: 'ease-out' }))] },
  spin: { blocks: [F(blk('rotate', { angle: 360, duration: 2, easing: 'linear' }))] },
  blink: { blocks: [F(blk('flash', { times: 1, duration: 0.4 }))] },
}

/** 生成预设的积木序列（全新 id，可重复添加） */
export function makePresetBlocks(effect) {
  const p = PRESET_TO_BLOCKS[effect]
  if (!p) return null
  const rebuild = node => {
    const b = newBlock(node.type, (node.children || []).map(rebuild))
    Object.assign(b.params, node.params || {})
    return b
  }
  return p.blocks.map(rebuild)
}
