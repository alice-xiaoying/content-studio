/**
 * 撤销/重做时保持滚动位置。
 *
 * 背景（2026-10-30 用户：「Ctrl+Z 撤销是撤销了，但你又回到画布最初始的地方，
 * 然后你又要往下拉，非常不便捷」）：
 *   积木类撤销走自定义快照栈，恢复 = `setContent(整页HTML)` + `clearSelection()`→`focus()`。
 *   整页替换会把滚动容器内容瞬间清空 → scrollTop 被浏览器钳到 0；
 *   随后的 focus() 又把光标（文档开头）滚进视图 —— 双重原因叠加，视口必跳回顶部。
 *
 * 用法：操作前 `const snap = captureScroll(ed.view.dom)`，操作后 `restoreScroll(snap)`。
 * restoreScroll 会同步恢复一次 + 下一帧再恢复一次（focus()/scrollIntoView 的滚动
 * 可能发生在渲染提交之后，单次恢复会被它盖回去）。
 */

/** 找编辑器的滚动宿主（与 Editor.vue 挂蓝框的那段同源逻辑） */
function findScrollHost(viewDom) {
  let el = viewDom
  while (el && el !== document.body) {
    const cs = window.getComputedStyle(el)
    if (cs.overflowY === 'auto' || cs.overflowY === 'scroll') return el
    el = el.parentElement
  }
  return null
}

/** 记录当前滚动位置（快照） */
export function captureScroll(viewDom) {
  const host = findScrollHost(viewDom)
  if (host) return { host, top: host.scrollTop }
  return { host: null, top: window.scrollY || 0 }
}

/** 恢复滚动位置（同步一次 + rAF 一次，防 focus/scrollIntoView 后来居上） */
export function restoreScroll(snap) {
  if (!snap) return
  const apply = () => {
    try {
      if (snap.host && document.body.contains(snap.host)) {
        snap.host.scrollTop = snap.top
      } else {
        window.scrollTo(window.scrollX, snap.top)
      }
    } catch {}
  }
  apply()
  requestAnimationFrame(apply)
}
