/**
 * 统一拖拽内核（v3.0）
 *
 * 目标：把项目里六七套各写一遍的"mousedown + mousemove + mouseup"收敛到一处，
 * 统一带上：rAF 节流（每帧最多一次，消掉粘滞/迟钝）、移动阈值、Esc 取消、
 * 可选吸附（网格/参考线）。
 *
 * 用法：
 *   const d = startDrag(e, {
 *     onStart: () => {},                  // 可选：过阈值、真正开始拖时
 *     onMove: (pt, meta) => {},           // pt = { dx, dy, x, y }；meta = { ev, moved }
 *     onEnd: (meta) => {},                // 松开或取消都会调（meta.cancelled 区分）
 *     onCancel: () => {},                 // 可选：Esc 取消时先调
 *     threshold: 4,                       // 移动多少 px 才算"开始拖"（默认读手感参数）
 *     snap: null,                          // 可选：数字 → 吸附到该网格；或 (v, axis) => 吸附后的值
 *   })
 *   // 需要在外部取消：d.cancel()
 */
import { feelNum, FEEL_DEFAULTS } from './feel.js'

export function startDrag(startEvent, opts = {}) {
  const e0 = startEvent
  const threshold = Number.isFinite(opts.threshold) ? opts.threshold : feelNum('dragThresholdPx', FEEL_DEFAULTS.dragThresholdPx)
  const snap = opts.snap || null
  const now = () => (typeof performance !== 'undefined' && performance.now ? performance.now() : Date.now())

  const startedAt = now()
  let moved = false
  let raf = null
  let lastEv = null
  let cancelled = false
  let offEsc = null

  const sx = e0.clientX
  const sy = e0.clientY

  function applySnap(v, axis) {
    if (!snap) return v
    if (typeof snap === 'function') return snap(v, axis)
    const g = Number(snap)
    if (!Number.isFinite(g) || g <= 0) return v
    return Math.round(v / g) * g
  }

  function pointFrom(ev) {
    const x = ev.clientX - sx
    const y = ev.clientY - sy
    return { x: applySnap(x, 'x'), y: applySnap(y, 'y'), dx: x, dy: y }
  }

  function flush() {
    raf = null
    const ev = lastEv
    lastEv = null
    if (!ev || cancelled) return
    const pt = pointFrom(ev)
    if (!moved) {
      if (Math.abs(pt.dx) < threshold && Math.abs(pt.dy) < threshold) return
      moved = true
      if (opts.onStart) opts.onStart({ ev, pt, elapsed: now() - startedAt })
    }
    if (opts.onMove) opts.onMove(pt, { ev, moved, elapsed: now() - startedAt })
  }

  function onMove(ev) {
    ev.preventDefault && ev.preventDefault()
    lastEv = ev
    if (raf) return
    raf = requestAnimationFrame(flush)
  }

  function cleanup() {
    document.removeEventListener('mousemove', onMove, true)
    document.removeEventListener('mouseup', onUp, true)
    window.removeEventListener('keydown', onKey, true)
    window.removeEventListener('blur', onBlur)
    if (raf) { cancelAnimationFrame(raf); raf = null }
  }

  function finish(isCancelled, ev) {
    if (cancelled) return
    cancelled = !!isCancelled
    cleanup()
    // 标记：刚结束一次拖拽。用来抑制随后那一下 mouseup/click 被当成“点选”，
    // 否则松手瞬间会选中光标下的那一层（拖得越远光标越不在手柄上 → 用户 2026-09-13 报“一跳”）
    try { window.__sgDragJustEndedAt = Date.now() } catch {}
    if (cancelled && opts.onCancel) opts.onCancel({ ev, moved })
    if (opts.onEnd) opts.onEnd({ ev, moved, cancelled, elapsed: now() - startedAt })
  }

  function onUp(ev) {
    // 收起未处理的最后一帧（避免"松手瞬间差一点"）
    if (lastEv && !cancelled) flush()
    finish(false, ev)
  }

  function onKey(ev) {
    if (ev.key !== 'Escape' && ev.key !== 'Esc') return
    ev.preventDefault()
    ev.stopPropagation()
    if (moved) finish(true, ev) // 还没开始拖：按 Esc 只当取消，onEnd 也照发
    else finish(true, ev)
  }

  function onBlur() { finish(true, null) }

  document.addEventListener('mousemove', onMove, true)
  document.addEventListener('mouseup', onUp, true)
  window.addEventListener('keydown', onKey, true)
  window.addEventListener('blur', onBlur)

  return {
    cancel: () => finish(true, null),
    get moved() { return moved },
  }
}
