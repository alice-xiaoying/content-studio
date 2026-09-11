/**
 * 拖拽取消助手（B4 / v3.0）
 *
 * 用法：拖拽开始时 const off = onEscKey(cancelFn)；拖拽结束时 off() 调一次。
 * 注册在 window 捕获阶段：先于编辑器/工作台的其它键盘处理拿到 Esc，
 * 并在命中时 stopPropagation，避免顺手触发别的 Esc 行为（如退出编辑态）。
 */
export function onEscKey(handler) {
  const onKey = (e) => {
    if (e.key !== 'Escape' && e.key !== 'Esc') return
    e.preventDefault()
    e.stopPropagation()
    handler()
  }
  window.addEventListener('keydown', onKey, true)
  return () => window.removeEventListener('keydown', onKey, true)
}
