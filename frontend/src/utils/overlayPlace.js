/**
 * ============================================================
 *  选中框族的统一几何（第 19 批 / 第 20 批，2026-10-22-23）
 *
 *  这个文件负责回答一个问题：**「选中框到底框住什么」**。
 *
 *  两种框、各答一个问题
 *  ------------------------------------------------------------
 *  · 实线框（placeOverlay）= **变换框 / 内容框** —— 你要旋转、要对齐的是"看得见的那块"
 *  · 虚线框（placeAabb）  = **占位框** —— 排版上实际占了多少地方（邻居让位看的是它）
 *
 *  内容框取哪一种，取决于积木"长什么样"
 *  ------------------------------------------------------------
 *  | 积木状态                        | 取框依据                       |
 *  |---------------------------------|--------------------------------|
 *  | 自适应宽 + 纯文字/纯图片（无装饰） | **内容墨迹**（Range 并集 / img） |
 *  | 有底色 / 边框 / 阴影 / min-height | **块框**（它有真实"块感"）       |
 *  | 用户手填过 w（box.w != null）     | **块框**（他关心的是他设的那个宽） |
 *
 *  为什么纯文字要贴墨迹：块级元素自适应宽 = 撑满容器。实测一个 72px 宽的「标题文字」，
 *  块框是 604×27 —— 转起来就是一个 604px 的长框带着 72px 的字转（用户 2026-10-22 报）。
 *
 *  数学依据
 *  ------------------------------------------------------------
 *  · `transform` 不改变布局占位 → `offsetWidth/Height` = 变换**前**的边框盒，
 *    `getBoundingClientRect()` = 变换**后**的外接矩形。问"多宽多高"用前者，问"画在哪"用后者。
 *  · 我们写的是 `rotate(θ) scale(sx,sy)` 且 `origin:center` → **中心点不动**，
 *    所以可以"先按未变换尺寸把框摆好，再套同一份 transform"，像素级重合。
 *  · 墨迹矩形是**屏幕坐标**（已经带着旋转），要拿"局部墨迹框"必须逆变换：
 *    `p_local = S·R(-θ)·(p_screen - center) + (offsetW/2, offsetH/2)`
 * ============================================================ */

const RE_ROTATE = /rotate\(\s*(-?[\d.]+)deg\s*\)/
const RE_SCALE = /scale\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)/

/**
 * 读出积木上的旋转/镜像。
 * @returns {{deg:number, sx:number, sy:number}|null} 没有实质变换时返回 null
 */
export function readTransform(el) {
  if (!el || !el.style) return null
  const t = el.style.transform || ''
  if (!t) return null
  const mr = RE_ROTATE.exec(t)
  const ms = RE_SCALE.exec(t)
  const deg = mr ? Number(mr[1]) : 0
  const sx = ms ? Number(ms[1]) : 1
  const sy = ms ? Number(ms[2]) : 1
  // 恒等变换当没有 —— 免得白加一层 transform 影响子像素对齐
  if (!deg && sx === 1 && sy === 1) return null
  return { deg, sx, sy }
}

/**
 * 读出积木**实际生效**的旋转角度（度，逆时针为正）。
 *
 * 会审补（2026-10-25）：`readTransform()` 只认本仓 `boxToCss` 生成的 `rotate(Ndeg)`/`scale(a,b)`，
 * 而真实数据里存在 `rotateZ(90deg)`（article 2 的 `data-sg-path="0.3.0"`）与
 * `rotateY(180deg)`/`translate3d` 等形态 —— 那些积木 `readTransform()` 返回 null，
 * 于是命中判定/紧贴框都还按 AABB 算。这里用浏览器算好的 matrix（computed transform 一定是
 * 矩阵形式，任何写法都会被归一）反解角度，覆盖所有 rotate 写法。
 *
 * ⚠️ 只给"命中判定"用；**不要**拿去替换 `readTransform`（后者还决定蓝框朝向与镜像，
 * 改成矩阵解析会连带改变历史文章的框渲染，属另一批的范围）。
 * @returns {number} 角度（度）；无旋转 / 拿不到矩阵时返回 0
 */
export function readRotationDeg(el) {
  if (!el || typeof window === 'undefined') return 0
  try {
    const t = window.getComputedStyle(el).transform
    if (!t || t === 'none') return 0
    if (typeof DOMMatrixReadOnly === 'function') {
      const m = new DOMMatrixReadOnly(t)
      const deg = Math.atan2(m.b, m.a) * 180 / Math.PI
      return Number.isFinite(deg) ? deg : 0
    }
  } catch { /* 落到正则兜底 */ }
  const tf = readTransform(el)
  return tf && tf.deg ? tf.deg : 0
}

/**
 * 点是否落在积木的**视觉范围**内（而不是旋转后的外接矩形 AABB 里）。
 *
 * 背景：`posAtCoords` / `getBoundingClientRect` 都按轴对齐外接矩形算 —— 积木转 15° 后
 * AABB 四角是空的，点在那里视觉上什么都没碰到，却会被判成"点在积木里"而选中它。
 * 这里把点按 `transform-origin:center` 的逆变换旋回积木本地坐标，再判 `0..w / 0..h`。
 * 镜像（scale ±1）关于中心把矩形映到自身 → 不影响判定，无需额外处理。
 * 没旋转时直接放行（行为与原来完全一致）。
 */
export function isPointInsideVisual(el, cx, cy) {
  const deg = readRotationDeg(el)
  if (!deg) return true
  const r = el.getBoundingClientRect()
  const ox = r.left + r.width / 2
  const oy = r.top + r.height / 2
  const rad = (-deg * Math.PI) / 180
  const dx = cx - ox
  const dy = cy - oy
  const lx = dx * Math.cos(rad) - dy * Math.sin(rad)
  const ly = dx * Math.sin(rad) + dy * Math.cos(rad)
  const w = el.offsetWidth || r.width   // 逆变换后应与未变换的布局盒比较
  const h = el.offsetHeight || r.height
  return Math.abs(lx) <= w / 2 + 1 && Math.abs(ly) <= h / 2 + 1
}

/**
 * 这块积木"能不能贴墨迹"—— 只有纯文字 / 纯图片才贴。
 *  · 有底色 / 边框 / 阴影 / min-height → 它有视觉体积，墨迹会骗人（卡片只框住里面的字）
 *  · 内含子 section → 它是布局容器，墨迹是子块的并集，框它没意义
 *  · 既没文字也没图片 → 没有墨迹可言
 */
export function isBareContent(el) {
  if (!el || !el.getBoundingClientRect) return false
  // ⚠️ 嵌套块（两栏里的某一栏、容器里的子积木）**不算**"独立一段文字"：
  // 它的宽度是**布局格子**，框就该是格子。否则拖栏宽时基线会变成"栏里那几个字的宽度"，
  // 拖 -100 只会得到 110px（实测第 20 批 D1 回归就是这么炸的）。
  if (el.getAttribute && el.getAttribute('data-sg-path')) return false
  let cs
  try { cs = window.getComputedStyle(el) } catch { return false }
  const bg = cs.backgroundColor || ''
  const hasBg = bg && bg !== 'transparent' && !/rgba?\(\s*0\s*,\s*0\s*,\s*0\s*,\s*0\s*\)/.test(bg)
  const hasBorder = ['borderTopWidth', 'borderRightWidth', 'borderBottomWidth', 'borderLeftWidth']
    .some((k) => (parseFloat(cs[k]) || 0) > 0)
  const hasShadow = cs.boxShadow && cs.boxShadow !== 'none'
  if (hasBg || hasBorder || hasShadow) return false
  if ((parseFloat(cs.minHeight) || 0) > 0) return false
  if (el.querySelector('section')) return false
  const hasImg = !!el.querySelector('img, svg, video, canvas')
  const hasText = !!(el.textContent || '').trim()
  return hasImg || hasText
}

/** 收集这块内容在**屏幕坐标**下的墨迹矩形（文字按行、图片按自身盒） */
function screenInkRects(el) {
  const out = []
  // 文字按**文本节点字形**取 client rects —— 不能用 selectNodeContents(el)：
  // 那会给块级 <p> 的**整行框**（短文字被撑成整列宽），框就又变成"大空框"了。
  // 用户 2026-10-31：内框要贴字/图的最小边界。
  try {
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
    let n
    while ((n = walker.nextNode())) {
      if (!n.nodeValue || !n.nodeValue.trim()) continue
      const rng = document.createRange()
      rng.selectNodeContents(n)
      for (const r of rng.getClientRects()) {
        if (r.width > 0.5 && r.height > 0.5) out.push(r)
      }
    }
  } catch { /* 失败就不加文字部分 */ }
  const media = el.querySelectorAll('img, svg, video, canvas')
  for (const m of media) {
    const r = m.getBoundingClientRect()
    if (r.width > 0.5 && r.height > 0.5) out.push(r)
  }
  return out
}

/**
 * 内容墨迹的**轴对齐外接矩形**（视口坐标）——"旋转后内容的最小正框"。
 *
 * 旋转过的文字行/图片，`getClientRects()` 给的是**变换后**的轴对齐小矩形，
 * 把它们并起来 = 紧贴旋转内容的最小**正**框；不含布局空格子，也**不随角度变斜**。
 * 用户 2026-10-31（截图）：框要正的、贴内容最小边界，不要那块含空白的大斜框。
 * 没墨迹（空块）→ 退回元素外接矩形。
 */
function contentAabb(el) {
  const fallback = () => { const r = el.getBoundingClientRect(); return { left: r.left, top: r.top, width: r.width, height: r.height } }
  // 文字用**文本节点字形**的 client rects（不是块级 <p> 的整行框）——
  // 否则短文字会被撑成整列宽，框又变"大打空框"。图片/媒体用自身盒。
  const rects = []
  try {
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
    let n
    while ((n = walker.nextNode())) {
      if (!n.nodeValue || !n.nodeValue.trim()) continue
      const rng = document.createRange(); rng.selectNodeContents(n)
      for (const q of rng.getClientRects()) if (q.width > 0.5 && q.height > 0.5) rects.push(q)
    }
  } catch {}
  for (const m of el.querySelectorAll('img, svg, video, canvas')) {
    const q = m.getBoundingClientRect(); if (q.width > 0.5 && q.height > 0.5) rects.push(q)
  }
  if (!rects.length) return fallback()
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
  for (const q of rects) {
    if (q.left < x0) x0 = q.left
    if (q.top < y0) y0 = q.top
    if (q.right > x1) x1 = q.right
    if (q.bottom > y1) y1 = q.bottom
  }
  if (!(x1 > x0 && y1 > y0)) return fallback()
  return { left: x0, top: y0, width: x1 - x0, height: y1 - y0 }
}

/**
 * 未旋转时的**局部墨迹框**（相对元素边框盒左上角）+ 缓存。
 *
 * ⚠️ 为什么必须缓存：`getClientRects()` 给的是**轴对齐**的 client rect。
 * 元素一转，每一行文字的 client rect 已经是"旋转后那行的外接框"，比字本身宽得多。
 * 把它的角点逆变换回来，得到的局部框会**偏大**（实测 30° 时 78 → 92）。
 *
 * 而局部墨迹其实**和旋转无关**（转不转，字在积木里的位置都一样）。
 * 所以策略是：**没旋转时量一次、存起来；旋转后直接用缓存**。
 * 冷启动（打开文章时这块就已经是转的）没有缓存 → 退化用逆变换近似值，仍然比块框紧得多。
 */
const inkCache = new WeakMap()

/**
 * 缓存 key。
 *
 * C5（休整批C）：原来只拼 `宽x高:文字长度:媒体数` —— **改 padding / 字号 / 字重 / 行高 / 对齐 /
 * 字间距都不会让 key 变**，于是墨迹框继续用旧值（用户：改了内边距，蓝框还停在老地方）。
 *
 * 会审补（2026-10-25）：第一版把**整串 style + 整串 className** 拼进去，结果 key 过度敏感——
 * 缓存**只在无 transform 时写入**，所以任何一次 key 不匹配都会永久退到"旋转后 client rect
 * 变大"的近似值（正是这个缓存要避免的）。两类噪声：
 *   ① `sg-dragging` / `sg-block-selected` / `sg-block-editing`（选中、开始拖动、进编辑就加）；
 *   ② `style` 里的 `left/top`（free 积木、拖手柄预览值会直接写进 style）。
 * 所以：style 只保留**几何相关**的白名单声明，className 过滤掉临时状态类。
 */
const INK_KEY_KEEP = /^(width|height|min-width|max-width|min-height|max-height|box-sizing|padding|font|line-height|letter-spacing|word-spacing|text-align|text-indent|white-space|direction|writing-mode|aspect-ratio)/i
const INK_CLASS_TRANSIENT = /(^|\s)(sg-dragging|sg-block-selected|sg-block-editing)(?=\s|$)/g

function inkCacheKey(el) {
  const style = (el.getAttribute('style') || '')
    .split(';')
    .map((d) => d.trim())
    .filter(Boolean)
    .filter((d) => INK_KEY_KEEP.test(d.split(':')[0].trim()))
    .join(';')
  const cls = String(el.className || '').replace(INK_CLASS_TRANSIENT, ' ').replace(/\s+/g, ' ').trim()
  return [
    el.offsetWidth + 'x' + el.offsetHeight,
    (el.textContent || '').length,
    el.querySelectorAll('img,svg,video,canvas').length,
    style,
    cls,
  ].join('|')
}

/** 无变换时的精确局部墨迹框；返回 {x0,y0,x1,y1} 或 null */
function localInkBox(el) {
  const rects = screenInkRects(el)
  if (!rects.length) return null
  const base = el.getBoundingClientRect()
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
  for (const q of rects) {
    if (q.left - base.left < x0) x0 = q.left - base.left
    if (q.top - base.top < y0) y0 = q.top - base.top
    if (q.right - base.left > x1) x1 = q.right - base.left
    if (q.bottom - base.top > y1) y1 = q.bottom - base.top
  }
  if (!(x1 > x0) || !(y1 > y0)) return null
  return { x0, y0, x1, y1 }
}

/**
 * 未旋转时把局部墨迹框量好存缓存（key 变了才重量，避免每帧 Range 测量）。
 * 关键：**块框调用也要调它**——否则"先选中（块框）→ 再改角度（内容框）"时
 * 缓存是冷的，旋转后只能退回逆变换近似值，框会明显偏大（实测 160 的图标框成 302）。
 */
function refreshInkCache(el) {
  const key = inkCacheKey(el)
  const hit = inkCache.get(el)
  if (hit && hit.key === key) return
  const box = localInkBox(el)
  if (box) inkCache.set(el, { key, box })
}

/**
 * 把墨迹缓存从旧 DOM 元素搬到重建后的新元素。
 * 嵌套积木写 box 会走 rebuildSections（整段 v-html 重渲染）→ 元素被换掉，
 * WeakMap 按元素存 → 新元素缓存是冷的 → 旋转后只能用逆变换近似（框偏大）。
 * 在重建前后做一次搬运，就能保住"转之前量好的"精确墨迹。
 */
export function transferInkCache(oldEl, newEl) {
  if (!oldEl || !newEl || oldEl === newEl) return
  const hit = inkCache.get(oldEl)
  if (hit) inkCache.set(newEl, hit)
}

/**
 * 算「内容框」：返回框的未变换尺寸 + **框中心在屏幕上的坐标**。
 *
 * @param {Element} el 积木 DOM
 * @param {boolean} tight 是否贴墨迹（调用方按 box.w 是否为空 + isBareContent 决定）
 * @returns {{w:number,h:number,cx:number,cy:number,tf:object|null}}
 *          cx/cy 是框中心（视口坐标）；把 w×h 的框以它为中心摆好、套上 tf 就是最终位置
 */
function frameOf(el, tight = false) {
  const tf = readTransform(el)
  const r = el.getBoundingClientRect()
  // 元素中心 = 框的旋转/缩放中心（origin:center），这个点不随 transform 移动
  const ecx = r.left + r.width / 2
  const ecy = r.top + r.height / 2

  // 未旋转时顺手预热墨迹缓存（块框调用也要，见 refreshInkCache 注释）
  if (!tf) refreshInkCache(el)

  if (!tight) {
    // 没变换时用 rect 的浮点值（offsetWidth 是整数，白板里会差半像素）
    const w = tf ? el.offsetWidth : r.width
    const h = tf ? el.offsetHeight : r.height
    return { w, h, cx: ecx, cy: ecy, tf }
  }

  const lcx = el.offsetWidth / 2
  const lcy = el.offsetHeight / 2
  const key = inkCacheKey(el)

  // 先用缓存（未旋转时量好的精确局部框）；命中不了才退回逆变换近似
  let box = null
  const hit = inkCache.get(el)
  if (hit && hit.key === key) box = hit.box

  if (!box) {
    // 冷启动 / 没有缓存：把屏幕矩形逆变换回局部，取并集。
    // 这是**近似值**（旋转过之后每行 client rect 已被撑成外接框），所以不入缓存。
    const rects = screenInkRects(el)
    const deg0 = tf ? tf.deg : 0
    const sx0 = tf ? tf.sx : 1
    const sy0 = tf ? tf.sy : 1
    const rad = (-deg0 * Math.PI) / 180
    const cos = Math.cos(rad)
    const sin = Math.sin(rad)
    let ax0 = Infinity, ay0 = Infinity, ax1 = -Infinity, ay1 = -Infinity
    for (const q of rects) {
      for (const [px, py] of [[q.left, q.top], [q.right, q.top], [q.right, q.bottom], [q.left, q.bottom]]) {
        const dx = px - ecx
        const dy = py - ecy
        const lx = (dx * cos - dy * sin) * sx0 + lcx
        const ly = (dx * sin + dy * cos) * sy0 + lcy
        if (lx < ax0) ax0 = lx
        if (lx > ax1) ax1 = lx
        if (ly < ay0) ay0 = ly
        if (ly > ay1) ay1 = ly
      }
    }
    if (ax1 > ax0 && ay1 > ay0) box = { x0: ax0, y0: ay0, x1: ax1, y1: ay1 }
  }

  if (!box) {
    // 没有墨迹（空块）→ 退回块框，别画一个 0×0 的框
    return { w: el.offsetWidth, h: el.offsetHeight, cx: ecx, cy: ecy, tf }
  }

  const { x0, y0, x1, y1 } = box
  const w = x1 - x0
  const h = y1 - y0
  const deg = tf ? tf.deg : 0
  const sx = tf ? tf.sx : 1
  const sy = tf ? tf.sy : 1

  // 局部框中心 → 屏幕：先 S，再 R(θ)（= 屏幕变换 R·S）
  const mLx = (x0 + x1) / 2
  const mLy = (y0 + y1) / 2
  const sdx = (mLx - lcx) * sx
  const sdy = (mLy - lcy) * sy
  const rad2 = (deg * Math.PI) / 180
  const c2 = Math.cos(rad2)
  const s2 = Math.sin(rad2)
  const cx = sdx * c2 - sdy * s2 + ecx
  const cy = sdx * s2 + sdy * c2 + ecy

  return { w, h, cx, cy, tf }
}

/**
 * 读出积木**实际生效**的变换（第 31 批回正，2026-11-02）。
 * 变换的真实载体是内容层 `.sg-view`（外壳上的 transform 是被 CSS `!important` 中和的死值），
 * 而拖拽预览只改 .sg-view 的行内 transform → 框必须**先读内容层**才能跟手。
 * 老文章（transform 直接写在 section 上、无 .sg-view 或不带值）回退读外壳，行为不变。
 */
export function tfOf(el) {
  if (!el || !el.querySelector) return readTransform(el)
  const wrap = el.querySelector(':scope > .sg-view')
  return (wrap && readTransform(wrap)) || readTransform(el)
}

/**
 * 旋转/缩放块的**视觉本地盒**（Figma 式操作框的几何，2026-11-02 重做）。
 *
 * 业界口径（Figma/Fabric.js/PS 自由变换一致）：操作框 = 内容自己的盒子
 * **乘上缩放、但不旋转前**的那个矩形，绕自己的中心转 θ 摆回屏幕。
 *  · 尺寸：`.sg-view` 的 offsetWidth/Height（= 变换前布局盒，见 MEMORY 铁律）× |sx|,|sy|（= 肉眼看到的宽×高）
 *  · 中心：AABB 中心。旋转/scale 都以 origin:center 进行 → AABB 中心 ≡ 视觉盒中心（translateY 也被 rect 吸收）
 * 不带变换时 = rect 本身（cx/cy 为视口坐标，调用方自行换算宿主坐标）。
 */
function visualBox(el) {
  const tf = tfOf(el)
  const wrap = (el.querySelector && el.querySelector(':scope > .sg-view')) || el
  const r = wrap.getBoundingClientRect()
  const cx = r.left + r.width / 2
  const cy = r.top + r.height / 2
  if (!tf) return { w: r.width, h: r.height, cx, cy, tf: null }
  return {
    w: wrap.offsetWidth * Math.abs(tf.sx),
    h: wrap.offsetHeight * Math.abs(tf.sy),
    cx, cy, tf,
  }
}

/**
 * 框的未变换尺寸（给拖拽基线用）。
 * ⚠️ 手柄基线必须和"你看到的框"一致：贴墨迹的框是 72 宽，拖 +40 就该是 112，
 *    不能拿块框 604 当基线（那是第 19 批"一拖就跳"的同款错误）。
 */
export function frameSize(el, tight = false) {
  // 旋转过 = 手柄画在"跟着内容转的操作框"上（Figma 式）→ 基线 = 它的**视觉尺寸**，
  // 拖多少跟多少手；未变换 = 块框/墨迹框口径不变。
  if (tfOf(el)) {
    const v = visualBox(el)
    return { w: Math.round(v.w), h: Math.round(v.h) }
  }
  const f = frameOf(el, tight)
  return { w: f.w, h: f.h }
}

/**
 * 算框该摆在哪（不做 DOM 写入，方便单测/探针直接取数）。
 *
 * @param {Element} el 积木 DOM
 * @param {Element|null} host 框宿主（编辑器滚动容器）；不传 = 视口坐标
 * @param {boolean} tight 是否贴内容墨迹
 */
function overlayGeometry(el, host, tight = false) {
  const f = frameOf(el, tight)
  // 各向外扩 2px（2px 边框要画在框外面）
  let left = f.cx - f.w / 2 - 2
  let top = f.cy - f.h / 2 - 2

  if (host && host !== document.body) {
    const c = host.getBoundingClientRect()
    left = left - c.left + host.scrollLeft
    top = top - c.top + host.scrollTop
  }

  return { left, top, width: f.w + 4, height: f.h + 4, tf: f.tf }
}

/** 外框相对"内容紧贴框"的外扩量（px）：两圈框必须分得开，别糊成一条双线。 */
export const FRAME_PAD = 12

/**
 * 把框摆到积木上（含旋转跟随）。
 *
 * @param {HTMLElement} overlay 框元素
 * @param {Element} el 积木 DOM
 * @param {Element|null} host 滚动容器；`mode='fixed'` 时必须传 null
 * @param {'absolute'|'fixed'} mode
 * @param {boolean} tight 是否贴内容墨迹
 */
/**
 * 手柄光标随积木旋转（用户 2026-11-03：「上下伸缩手柄，最上面那条边给我的箭头是跟边平行的」）。
 *
 * 背景：手柄画在**跟着内容转**的框上，但 cursor 是浏览器按"哪个光标好看"预置的字符串，
 * 它不会跟着 transform 转 —— 块转 90° 后，"上边"那条边在屏幕上已经竖起来了，
 * 光标却还是 `ns-resize`（竖直双箭头）→ 跟边平行，看着就是错的。
 * 浏览器没法旋转系统光标，只能**按角度就近取四向之一**（Figma 同做法：转过 45° 才换向）。
 *
 * 角度约定：屏幕坐标 y 向下、角度从「东」起顺时针（与 CSS rotate(+deg) 同向），
 * 直线无向（mod 180）：`ew`=0°、↖↘ `nwse`=45°、`ns`=90°、↗↙ `nesw`=135°。
 *
 * ⚠️ 2026-11-07 回正：原来两张表把 45/135 对调了（nw/se 写成 135、ne/sw 写成 45，
 * 且 ring 里 45→nesw、135→nwse）。两处反了在 0°/90° 恰好抵消，所以一直没被发现，
 * 但 45° 时等价于按 `base - deg` 取光标 → 上边手柄给出「跟边平行」的箭头，
 * 正是用户反复复报的"鼠标箭头方向有误"。以 Editor.vue 建框时那张 0° 静态表为准：
 *   nw/se → nwse-resize（45°）；ne/sw → nesw-resize（135°）。
 */
const HANDLE_BASE_ANGLE = { e: 0, w: 0, s: 90, n: 90, nw: 45, se: 45, ne: 135, sw: 135 }
const CURSOR_RING = [
  { a: 0, c: 'ew-resize' },
  { a: 45, c: 'nwse-resize' },
  { a: 90, c: 'ns-resize' },
  { a: 135, c: 'nesw-resize' },
]
function cursorForHandle(dir, deg) {
  const base = HANDLE_BASE_ANGLE[dir]
  if (base == null) return ''
  let a = (base + (Number(deg) || 0)) % 180
  if (a < 0) a += 180
  let best = CURSOR_RING[0]
  let bestD = 999
  for (const k of CURSOR_RING) {
    let d = Math.abs(k.a - a)
    if (d > 90) d = 180 - d
    if (d < bestD) { bestD = d; best = k }
  }
  return best.c
}

export function placeOverlay(overlay, el, host, mode = 'absolute', tight = false, fixHandleCursors = true) {
  // ── 第 31 批回正（2026-11-02，Figma 式）：外框 = **变换框**（跟内容一起转、带手柄）──
  // 业界（Figma/Fabric.js/PS 自由变换）铁律：缩放手柄必须画在"跟内容同向"的框上——
  // 它是操作坐标系，拖任何手柄 = 沿内容本地轴缩放，永远跟手、不拉扁。
  // 上一轮修"框大而空"时误把带手柄的框改成了轴对齐正框：45° 时正框四角全是空白（大而空复发）、
  // 90° 时侧手柄屏幕位移投影到本地轴为 0（拖了没反应）——"旋转后缩放一点不好用"的直接根源。
  // 现在：框 = 内容视觉盒（本地尺寸 × |scale|），绕视觉中心转 deg → **既贴内容（问题①修复保留）、
  // 又跟内容同向（手柄方向感恢复）**。占位问题交给虚线 AABB 框（placeAabb）。
  const tf = tfOf(el)
  let g
  if (tf) {
    const v = visualBox(el)   // 内容自己的盒×|scale|（贴内容、不含外壳空白带子）
    let left = v.cx - v.w / 2 - 2
    let top = v.cy - v.h / 2 - 2
    if (host && host !== document.body) {
      const c = host.getBoundingClientRect()
      left = left - c.left + host.scrollLeft
      top = top - c.top + host.scrollTop
    }
    g = { left, top, width: v.w + 4, height: v.h + 4, tf }
  } else {
    g = overlayGeometry(el, host, tight)
  }
  let css =
    'position:' + mode + ';pointer-events:none;z-index:500;' +
    'border:2px solid #1a73e8;border-radius:6px;display:block;' +
    'top:' + g.top + 'px;' +
    'left:' + g.left + 'px;' +
    'width:' + g.width + 'px;' +
    'height:' + g.height + 'px'

  if (g.tf) {
    const parts = []
    if (g.tf.deg) parts.push('rotate(' + g.tf.deg + 'deg)')
    // 框上**不再套 scale**（第 31 批回正）：视觉尺寸已按 |sx|,|sy| 算进 width/height，
    // 框再转 θ 就是屏幕上的真身。scale 只留给 --sg-isx/isy 给手柄反向抵消用（手柄恒 10px）。
    css += ';transform:' + parts.join(' ') + ';transform-origin:center;'
    // 给「已选中」标签/手柄反向抵消用。⚠️ 不能用 inline 覆盖——placeOverlay 每次整段重写 style，只能靠变量带下去。
    // 框只转不缩（scale 已算进 w/h）→ 手柄天然恒 10px，isx/isy 保留通道但恒为 1。
    css += ';--sg-rot:' + (g.tf.deg || 0) + 'deg;--sg-fx:' + g.tf.sx + ';--sg-fy:' + g.tf.sy + ';'
    css += ';--sg-isx:1;--sg-isy:1;'
  } else {
    css += ';transform:none;--sg-rot:0deg;--sg-fx:1;--sg-fy:1;--sg-isx:1;--sg-isy:1;'
  }

  overlay.setAttribute('style', css)
  // 手柄恒显示（用户 2026-11-03 反复报"拉不回来/拽不开"）：
  // 以前这个 class 只在 updateOverlayOnScroll 里加，而**点选积木走的是 selectSection**，
  // 它直接调 placeOverlay 不加 class → 点完一块积木根本看不到 8 个手柄，
  // 要等滚一下/改个值才冒出来。放在这里 = 任何绘制路径都带手柄。
  try { overlay.classList.add('sg-resize-on') } catch {}
  // 手柄光标跟着框的角度走（否则转 90° 后上下手柄显示成"跟边平行"的箭头）
  if (fixHandleCursors) {
    const deg = g.tf ? (g.tf.deg || 0) : 0
    const hs = overlay.querySelectorAll('[data-h]')
    for (const h of hs) {
      const c = cursorForHandle(h.getAttribute('data-h') || '', deg)
      if (c && h.style.cursor !== c) h.style.cursor = c
    }
  }
  return g
}

/**
 * 第二套框：**占位框（外接矩形 / AABB）**，轴对齐、虚线、不带手柄。
 *
 * 第 31 批回正（2026-11-02，对齐 PS/Figma 双框分工）：
 *  · 实线框 = 变换框（placeOverlay，跟内容转、带手柄）—— 回答"内容长什么样、往哪缩"
 *  · 虚线框 = 占位框（本函数，永远方正）—— 回答"这块排版上占了多少地方、会不会压邻居"
 * 占位框框的是**外壳**（section 的布局盒，fitTfHeights 自适应后正好包住旋转内容的 AABB）。
 * 没有旋转/缩放时两框重合没意义 → 不画。
 */
export function placeAabb(box, el, host, mode = 'absolute', tight = false) {
  if (!box) return false
  const tf = tfOf(el)
  if (!tf) { box.style.display = 'none'; return false }
  const r = el.getBoundingClientRect()
  let left = r.left
  let top = r.top
  if (host && host !== document.body) {
    const c = host.getBoundingClientRect()
    left = left - c.left + host.scrollLeft
    top = top - c.top + host.scrollTop
  }
  box.setAttribute('style',
    'position:' + mode + ';pointer-events:none;z-index:490;' +
    'border:1px dashed rgba(26,115,232,.45);border-radius:2px;display:block;' +
    'top:' + top + 'px;left:' + left + 'px;' +
    'width:' + r.width + 'px;height:' + r.height + 'px'
  )
  return true
}

/** 兼容旧调用名（第 31 批曾短暂把虚线框改成"贴内容视觉辅助框"，已回正为占位框）。 */
function placeInnerFrame(box, el, host, mode = 'absolute') {
  return placeAabb(box, el, host, mode)
}

/**
 * 屏幕位移 → 积木本地位移（给缩放手柄用）。
 *
 * 积木的屏幕变换是 `R(θ)·S`（boxToCss 里 rotate 在前、scale 在后，矩阵左乘），
 * 所以逆变换是 `S·R(-θ)`。S 是 ±1 的对角阵（镜像），它自己是自己的逆。
 *
 * @param {{deg:number,sx:number,sy:number}|null} tf
 * @param {number} dx 屏幕 x 位移
 * @param {number} dy 屏幕 y 位移
 * @returns {{x:number, y:number}}
 */
export function toLocalDelta(tf, dx, dy) {
  if (!tf) return { x: dx, y: dy }
  const rad = (-tf.deg * Math.PI) / 180
  const c = Math.cos(rad)
  const s = Math.sin(rad)
  // R(-θ)·v
  const lx = dx * c - dy * s
  const ly = dx * s + dy * c
  // 再 S·（镜像轴翻转）
  return { x: lx * tf.sx, y: ly * tf.sy }
}
