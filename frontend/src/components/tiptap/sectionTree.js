/**
 * 积木树工具
 *
 * 积木（组件）以原子节点存在 ProseMirror 文档中（atom，内部 HTML 永不被 PM 解析），
 * 嵌套关系不存 PM 树，而是存在节点 attrs.children（JSON 数组）里。
 *
 * 注意：本文件依赖 animPresets.js（动画生成器），animPresets.js 不依赖本文件（无循环依赖）
 */

import { animToCss, animToStyleBlock, sceneToHtml, svgboardToHtml, scratchToSvg } from '../animPresets.js'

/**
 * 树节点数据格式：{ style, html, children: [...] }
 *  - style:   section 标签的 style 属性（可被颜色面板修改）
 *  - html:    section 内部 HTML（非 section 子元素，原样保存、原样渲染）
 *  - children: 嵌套子积木数组（递归同构）
 */

let uidCounter = 0

function nextUid() {
  return ++uidCounter
}

/* ================= 解析 ================= */

/**
 * 解析单个 <section> 元素 → { style, html, children, box, anim }
 */
export function parseSectionElement(sec) {
  const box = parseBox(sec.getAttribute('data-box'))
  const anim = parseAnimAttr(sec.getAttribute('data-anim'))
  // 图层元数据（v3.1 D1/D2/D3）：data-sg-meta = JSON {hidden?,locked?,name?}，缺失即全部默认
  let meta = null
  try {
    const raw = sec.getAttribute('data-sg-meta')
    if (raw) {
      const m = JSON.parse(raw)
      if (m && typeof m === 'object') meta = m
    }
  } catch {}
  // ⚠️ 必须先解析 children 再 unbake：bake 时 mergeBoxStyle 会因为「自己有变换 / 有带变换的子积木」
  // 丢掉 box.h，剥离候选必须能对得上那种形态（否则整段 box CSS 沉淀进 base style → 旋转撤不掉）。
  let html = ''
  const children = []
  for (const child of Array.from(sec.childNodes)) {
    if (child.nodeType === 1 && child.tagName === 'SECTION') {
      children.push(parseSectionElement(child))
    } else {
      html += child.outerHTML !== undefined ? child.outerHTML : (child.textContent || '')
    }
  }
  const style = unbakeBoxStyle(sec.getAttribute('style'), box, children)
  return { style, html, children, box, anim, meta }
}

/**
 * 解析任意 HTML 片段 → { html, children }
 * （把片段里的顶层 section 拆成 children，其余原样保留为 html）
 */
export function parseSectionFragment(html) {
  const wrap = document.createElement('div')
  wrap.innerHTML = html || ''
  let textHtml = ''
  const children = []
  for (const child of Array.from(wrap.childNodes)) {
    if (child.nodeType === 1 && child.tagName === 'SECTION') {
      children.push(parseSectionElement(child))
    } else {
      textHtml += child.outerHTML !== undefined ? child.outerHTML : (child.textContent || '')
    }
  }
  return { html: textHtml, children }
}

/**
 * 解析组件模板 HTML（首层必须是 <section>）→ { style, html, children } | null
 */
export function parseSectionHtml(html) {
  const wrap = document.createElement('div')
  wrap.innerHTML = html || ''
  const sec = wrap.querySelector(':scope > section')
  if (!sec) return null
  return parseSectionElement(sec)
}

/**
 * 解析动画 attr（防御：可能不是合法 JSON 字符串）
 */
export function parseAnimAttr(raw) {
  if (typeof raw !== 'string' || !raw) return null
  try {
    const obj = JSON.parse(raw)
    return obj && typeof obj === 'object' ? obj : null
  } catch {
    return null
  }
}

// 图层元数据（v3.1 D1/D2/D3）：data-sg-meta = JSON {hidden?,locked?,name?}，缺失/非法即 null（=全部默认）
export function parseMetaAttr(raw) {
  if (typeof raw !== 'string' || !raw) return null
  try {
    const obj = JSON.parse(raw)
    return obj && typeof obj === 'object' ? obj : null
  } catch {
    return null
  }
}

/* ================= 序列化 ================= */

function escapeAttr(s) {
  return String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;')
}

/**
 * HTML → 纯文本（复制积木时写进剪贴板 text/plain：外部粘贴得到干净文字，不是代码）
 */
export function extractPlainText(html) {
  const wrap = document.createElement('div')
  wrap.innerHTML = html || ''
  return (wrap.textContent || '').replace(/\s+/g, ' ').trim()
}

/**
 * 从积木内部 HTML 删除指定 src 的 img 标签（图片级删除/剪切用）
 * 只删 img 标签本身，不动其他内容；src 精确匹配
 */
export function removeImgBySrc(html, src) {
  if (!html || !src) return html
  // 兼容 src 在 HTML 原文中被转义（data URL/svg 里的 & 会写成 &amp;），
  // 先试原样，再试转义版本
  const variants = [src, src.replace(/&/g, '&amp;')]
  let out = html
  for (const v of variants) {
    const esc = v.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    const re = new RegExp(`<img[^>]*src=["']${esc}["'][^>]*>`, 'gi')
    if (re.test(out)) {
      out = out.replace(re, '')
      break
    }
  }
  return out
}

/* ================= 清理 ================= */

/* ================= box（尺寸锁定） ================= */

/**
 * 固定高度/最小高度时是否自动垂直居中内容
 * 安全条件：无子积木（布局容器不居中）+ 基础样式没有 display:flex（横排模板不覆盖）
 */
function canVerticalCenter(style, children) {
  if (children && children.length) return false
  if (style && /display\s*:\s*flex/i.test(style)) return false
  return true
}

/**
 * 布局模式（第 21 批 · S2 自由定位）
 * - `flow` 流式：默认，**字段缺失也按它算**（老文章零变化，红线）
 * - `offset` 偏移：声明式标记"这是个视觉变换块"（渲染与 flow+tf 相同，留给 S3 面板分组/reserve）
 * - `free` 自由：整数坐标绝对定位 + z-index，参照系 = 最近定位祖先
 */
export function normBoxMode(box) {
  const m = box && box.mode
  return (m === 'free' || m === 'offset') ? m : 'flow'
}

/**
 * free 参数归一化：坐标/尺寸一律整数 px（用户拍板的防跑偏口径），
 * 非法值 → null。x/y 缺失 → null → 调用方按 flow 处理（**绝不**默认 0,0 把积木弹到角上）。
 */
function normFree(f) {
  if (!f || typeof f !== 'object') return null
  const n = (v) => {
    if (v === null || v === undefined || v === '') return null
    const x = Number(v)
    return Number.isFinite(x) ? Math.round(x) : null
  }
  const x = n(f.x), y = n(f.y)
  if (x === null || y === null) return null
  return { x, y, w: n(f.w), h: n(f.h), z: n(f.z) }
}

/**
 * box → CSS（合并进 style 尾部；flex 子项用 flex:0 0 覆盖 flex-basis，普通块用 width）
 * box 字段：w/h/minH/mt/mr/mb/ml/pt/pr/pb/pl（px 数字），overflow('hidden')，
 *           mode('flow'|'offset'|'free') + free{x,y,w,h,z}（第 21 批）
 * @param {boolean} vCenter  固定高度时内容垂直居中（仅安全场景调用方传 true）
 */
export function boxToCss(box, vCenter) {
  if (!box || typeof box !== 'object') return ''
  const px = (v) => (v === null || v === undefined || v === '') ? null : (typeof v === 'number' ? `${v}px` : String(v))
  const parts = []
  // ── 自由定位（第 21 批）────────────────────────────────────────
  // 只写声明、不算像素：left/top 是整数 px，浏览器负责落地（防跑偏六约束的 1/3 条）。
  // 流式专属声明（flex/width/margin/minH）一律不发 —— 绝对定位下 margin 会二次偏移。
  // 定位父级由渲染链保证：顶层 = 白板 div（模板恒 relative），嵌套 = 父 section
  // （mergeBoxStyle 见有 free 子积木就补 /*sg:rel*/position:relative）。
  const free = normBoxMode(box) === 'free' ? normFree(box.free) : null
  if (free) {
    parts.push('position:absolute')
    parts.push(`left:${free.x}px`)
    parts.push(`top:${free.y}px`)
    if (free.w != null) parts.push(`width:${free.w}px`)
    if (free.h != null) parts.push(`height:${free.h}px`)
    if (free.z != null) parts.push(`z-index:${free.z}`)
  } else {
    const w = px(box.w)
    if (w) {
      // 手填固定宽：flex 子项用 flex:0 0 钉死基准（不跟着伸缩），普通块直接 width。
      parts.push(`flex:0 0 ${w}`, `width:${w}`)
    } else {
      // ⚠️ 第 46+ 批（2026-11-07）：宽度「自动」必须**撑满可用空间**，而不是贴着内容走。
      // 用户诉求：两栏布局里把某栏设成"自动"时，应当回到"自适应（和布局自身的自适应一致）"
      // —— 即占满它所在的弹性/网格空间，而不是缩成内容宽。
      //   · 普通块（父级非 flex/grid）：flex 声明无效，width:auto 本就撑满整行（604），无副作用；
      //   · 弹性/网格子项：flex:1 1 0% 让它吃满剩余/均分空间，等价于两栏列的 flex:1 行为。
      // 与"手填宽"互斥：w 有值走上面钉死，w 为 null 走这里撑满。
      parts.push('flex:1 1 0%')
    }
    const h = px(box.h)
    if (h) {
      parts.push(`height:${h}`)
      if (vCenter) parts.push('display:flex;flex-direction:column;justify-content:center')
      // ⚠️ 固定高度**不再隐式裁内容**（用户 2026-11-03：「卡片缩小，里面的内容跟着没了，
      // 不会跟着卡片一起缩放」—— 内容被 overflow:hidden 整块切掉，看着像丢了数据）。
      // 现在只有显式勾选「超出裁剪」（box.overflow==='hidden'，见下面那条）才隐藏；
      // 否则内容溢出来看得见，用户至少知道自己把框改得太小了。
    }
    const minH = px(box.minH)
    if (minH) {
      parts.push(`min-height:${minH}`)
      if (vCenter) parts.push('display:flex;flex-direction:column;justify-content:center')
    }
    // 外边距一律**不写负值**（第 31 批）：负边距会把块拽出白纸（用户 2026-10-31 截图：
    // 容器左边缘跑到纸外）。历史文章里已经有 ml=-52 这种数据，渲染时兜住即可，不用改数据。
    const mg = (v) => { const n = Number(v); if (!Number.isFinite(n) || n <= 0) return null; return `${Math.round(n)}px` }
    const mt = mg(box.mt); if (mt) parts.push(`margin-top:${mt}`)
    const mr = mg(box.mr); if (mr) parts.push(`margin-right:${mr}`)
    const mb = mg(box.mb); if (mb) parts.push(`margin-bottom:${mb}`)
    const ml = mg(box.ml); if (ml) parts.push(`margin-left:${ml}`)
  }
  // 内边距（padding）：框内内容到边框的留白
  const pt = px(box.pt); if (pt) parts.push(`padding-top:${pt}`)
  const pr = px(box.pr); if (pr) parts.push(`padding-right:${pr}`)
  const pb = px(box.pb); if (pb) parts.push(`padding-bottom:${pb}`)
  const pl = px(box.pl); if (pl) parts.push(`padding-left:${pl}`)
  // 圆角（四角独立）
  const brCss = borderRadiusCss(box.br, box.corners)
  if (brCss) parts.push(brCss)
  // 阴影（外/内、大小、偏移、透明度、颜色）
  const sh = box.shadow
  if (sh && sh.type && sh.type !== 'none') {
    const inset = sh.type === 'inset' ? 'inset ' : ''
    const x = Number(sh.x) || 0
    const y = Number(sh.y) || 0
    const blur = Number(sh.blur) || 0
    // ⚠️ 不要写 `Number(v) ?? 0.2`：Number 永远不返回 null/undefined，缺值时是 NaN，
    // `Math.max(0, NaN)` 还是 NaN → 整条 box-shadow 变成非法声明被浏览器丢弃（阴影静默消失）。
    const opRaw = Number(sh.opacity)
    const op = Number.isFinite(opRaw) ? Math.min(1, Math.max(0, opRaw)) : 0.2
    parts.push(`box-shadow:${inset}${x}px ${y}px ${blur}px rgba(${hexToRgb(sh.color)},${op})`)
  }
  // overflow:hidden：流式看 box.h；自由定位看 free.h（有固定高才裁）
  if (box.overflow === 'hidden' && !(free ? free.h != null : px(box.h))) parts.push('overflow:hidden')

  // ── 变换（第 19 批）────────────────────────────────────────
  // rotate 精度 0.1°（用户拍板"算到小数点后一位，剩下的约掉"），其余一律取整。
  // ⚠️ transform 按 CSS 规范**不改变布局占位** → 旋转后视觉上会盖住邻居，
  //    这是语义而非 bug（Figma 同行为）。要"不重叠"请用位置/尺寸自行调开。
  // ⚠️ 带变换的积木**不参与嵌套传导**（nestedFit 里已豁免），因为 rect 会变成外接矩形。
  const tf = box.tf
  if (tf) {
    const deg = Math.round((Number(tf.rotate) || 0) * 10) / 10
    const norm = ((deg % 360) + 360) % 360
    // 整体缩放（§6.1 Option B，"缩放=调模板整体大小"）：tf.scale={x,y}，缺省 1（老文章一字不变）。
    // 与镜像相乘：sx = 镜像(±1) × 缩放(>0)。readTransform 读回的就是这个合成值。
    const sc = tf.scale || {}
    const scx = Number(sc.x)
    const scy = Number(sc.y)
    const sx = (tf.flipX ? -1 : 1) * (Number.isFinite(scx) && scx > 0 ? scx : 1)
    const sy = (tf.flipY ? -1 : 1) * (Number.isFinite(scy) && scy > 0 ? scy : 1)
    const tfs = []
    if (norm !== 0) tfs.push(`rotate(${deg}deg)`)
    if (sx !== 1 || sy !== 1) tfs.push(`scale(${sx},${sy})`)
    if (tfs.length) {
      parts.push(`transform:${tfs.join(' ')}`)
      // 缩放锚点（对边锚定）：默认中心；拖某手柄放大时锚到对侧手柄（Figma 同行为），
      // 否则绕中心缩放会让两侧同时外扩（用户 2026-11-02：「旋转后放大右边卡不住、往两侧跑」）。
      const _ox = (tf.ox || '50%')
      const _oy = (tf.oy || '50%')
      parts.push(`transform-origin:${_ox} ${_oy}`)
    }
    const op = Number(tf.opacity)
    if (!Number.isNaN(op) && op >= 0 && op < 1) {
      parts.push(`opacity:${Math.round(op * 100) / 100}`)
    }
  }

  return parts.join(';')
}

/**
 * 基础 style + box 合并（box 片段在后，同属性后者生效；去掉基础样式尾部分号避免 ;;）
 * @param {object} [opts.children] 子积木数组（决定是否自动垂直居中；第 21 批起还决定
 *   是否补定位基准——有 free 子积木时父级必须 position:relative，否则绝对定位没有参照系）
 */
export function mergeBoxStyle(base, box, opts = {}) {
  // ── 第 31 批之五：容器里有"转过/缩放过"的子积木时，**不再吃固定高度** ──
  // 用户 2026-10-31：把两栏布局放大过（box.h 被钉死）之后再转其中一栏，
  // 旋转后的外接矩形必然超过那个固定高度 → 触发"内容超出固定高度 → 整块隐藏"的 PS 式规则
  // → 两条栏一起消失、元素塌成 0×0（旋转中心也跟着跑到角落）。
  // 规则：只要有子积木带变换，容器高度就交给内容（auto）→ 外部大积木自动长高。
  const kids0 = Array.isArray(opts.children) ? opts.children : []
  const hasTfKid = kids0.some((c) => !!tfValues(parseBox(c && c.box)))
  // 自己带变换也一样：**被旋转/缩放的块不吃固定高度**。
  // 用户 2026-10-31：容器放大过（高度被钉死）→ 把某一栏缩小 → 再转 → 固定高 + overflow:hidden
  // 会把转出来的内容裁掉（看着像"旋转出问题/内容没了"）。旋转本来就要外接框，高度必须交给内容。
  const selfTf = !!tfValues(box)
  const b2 = ((hasTfKid || selfTf) && box && box.h != null) ? { ...box, h: null } : box
  const css = boxToCss(b2, !!(b2 && (b2.h || b2.minH) && canVerticalCenter(base, opts.children)))
  let out = [ (base || '').replace(/;+\s*$/, ''), css ].filter(Boolean).join(';')
  // ── 自由定位的定位父级（第 21 批）──────────────────────────────
  // 用带注释的标记片段发出，好处：unbakeBoxStyle 能精确剥掉 → HTML 导入 round-trip
  // 不会把 position:relative 沉淀进 base style；注释在 style 属性里合法，导出无害。
  const kids = Array.isArray(opts.children) ? opts.children : []
  const hasFreeKid = kids.some((c) => normBoxMode(parseBox(c && c.box)) === 'free')
  if (hasFreeKid && !/position\s*:\s*relative/i.test(out)) {
    out = out ? `${out};/*sg:rel*/position:relative` : '/*sg:rel*/position:relative'
  }
  // ── 第 31 批之八（修订）：被旋转/缩放的「非 flex/grid 容器」外壳贴内容宽，
  //    不再强行占满白纸(604)（用户 2026-10-31：旋转后大框特别大、全是空的）。
  //  ⚠️ 仅对「有变换 + 非 flex/grid 布局 + 有子积木 + 无 box.w」生效：
  //    · 未变换的块保持通栏（段落/两栏本就该占满宽度，不该被收成内容宽）；
  //    · flex/grid 容器一旦吃 max-content，flex:1 子项会被压到内容宽、整栏塌缩
  //      （两栏布局会变成 200px 一条），所以这类容器永远不吃 max-content ——
  //      它们的「大框」由 overlayPlace.placeOverlay 改框在 .sg-view 的旋转外接矩形上解决，不动布局。
  //    （旧版「无条件给所有容器加 max-content」正是 shell_tf 探针里两栏塌成 [32,32] 的元凶，已回退）
  const cks = Array.isArray(opts.children) ? opts.children : []
  const baseHasFlex = /display\s*:\s*(flex|grid|inline-flex|inline-grid)/i.test(base || '')
  if (selfTf && cks.length > 0 && !(b2 && b2.w != null) && !/max-content/.test(out) && !baseHasFlex) {
    // ⚠️ 与 boxToCss 的「自动宽 = flex:1 1 0% 撑满」冲突：这里要的是收缩包住旋转内容，
    // 不能让 flex:1 把它撑成整条空带子。inline 同特异度下后者生效 → 补 flex:0 0 auto 中和。
    // 带 /*sg:mwc*/ 标记：unbakeBoxStyle 靠它精确剥掉，否则保存/重开后这段会变成永久基础样式
    // （旋转撤回了宽度还留着、永远贴着内容走）。
    const tail = '/*sg:mwc*/width:max-content;max-width:100%;flex:0 0 auto'
    out = out ? `${out};${tail}` : tail
  }
  return out || null
}

/**
 * 变换值（渲染口径，与 boxToCss 完全一致）：rotate 精度 0.1°，scale 与镜像相乘。
 * 没有变换 / 恒等变换 → null（调用方当作"没有 tf"处理，老文章零变化）。
 */
export function tfValues(box) {
  const tf = box && box.tf
  if (!tf) return null
  const deg = Math.round((Number(tf.rotate) || 0) * 10) / 10
  const sc = tf.scale || {}
  const scx = Number(sc.x)
  const scy = Number(sc.y)
  const sx = (tf.flipX ? -1 : 1) * (Number.isFinite(scx) && scx > 0 ? scx : 1)
  const sy = (tf.flipY ? -1 : 1) * (Number.isFinite(scy) && scy > 0 ? scy : 1)
  const norm = ((deg % 360) + 360) % 360
  if (norm === 0 && sx === 1 && sy === 1) return null
  return { deg, sx, sy }
}

/** 布局类声明（display/flex/gap/align/grid…）。内容层变成真实盒子后要接管这些。 */
const SG_LAYOUT_RE = /^(display|flex|flex-direction|flex-wrap|flex-flow|flex-grow|flex-shrink|flex-basis|gap|row-gap|column-gap|justify-content|align-items|align-content|align-self|grid|grid-template-columns|grid-template-rows|grid-auto-flow|grid-auto-rows|grid-auto-columns)$/i
function pickLayoutCss(s) {
  if (!s || typeof s !== 'string') return ''
  const out = []
  for (const raw of s.split(';')) {
    const decl = raw.trim()
    if (!decl) continue
    const k = (decl.split(':')[0] || '').trim()
    if (SG_LAYOUT_RE.test(k)) out.push(decl)
  }
  return out.join(';')
}

/**
 * **内容层**（.sg-view）的内联样式（第 31 批：外壳不转、内容转）。
 *
 * 用户拍板：选中容器/积木旋转时，转的是里面的内容；外壳永远是正的，只做高度自适应。
 * 所以 transform 从 section 挪到这一层，容器原来的布局声明（两栏的 display:flex/gap）
 * 也要跟着搬过来 —— 否则 .sg-view 变成真实盒子后，子积木会竖着堆起来。
 */
export function tfInnerStyle(data, box) {
  const t = tfValues(box)
  if (!t) return null
  const parts = []
  const kids = Array.isArray(data && data.children) ? data.children : []
  const isContainer = kids.length > 0
  if (isContainer) {
    // 布局容器（两栏/卡片）：原来的 display:flex/gap 要搬过来，否则子积木会竖着堆
    const layout = pickLayoutCss(data && data.style)
    if (layout) parts.push(layout)
    // 第 31 批回正（2026-11-02）：**flex:0 0 auto 而不是 1 1 auto**——
    // 外壳高度是 fitTfHeights 按"旋转后的 AABB 高"写的，内容层若吃 grow 会被撑到那个高
    // （实测 90° 两栏：内容自然高 282 被撑成 556）→ 视觉盒虚胖一大圈、斜框又框进空白。
    // 内容层只用自己的自然布局盒，撑不满的空隙归外壳（占位），框只认内容。
    parts.push('flex:0 0 auto', 'align-self:flex-start', 'min-width:0', 'width:100%')
  } else {
    // 叶块（纯文字/图片）的内容层宽度：
    //  · 没手填过宽度 → 一律收到**内容自己的宽**，绕着内容中心转（不框整条 604 空带子）。
    //  · 手填过宽度(box.w) → 内容层吃壳宽（Figma 文本框语义：框=你钉的那个盒，
    //    旋转后拖框边=改盒宽重排文字）。第 31 批回正（2026-11-02）：之前这里无视 box.w
    //    一律 fit-content，导致"旋转后拖手柄改 box.w、内容层纹丝不动"→ 拖了没反应。
    //    旧的"大框"顾虑（空带子一起转）不在了——外框已改为跟内容转的**斜框**，斜框包住
    //    的就是盒本身，盒里有没有字是编辑者的事（Figma 同行为）。
    parts.push('flex:0 1 auto', 'min-width:0', 'max-width:100%')
    parts.push(box && box.w != null ? 'width:100%' : 'width:fit-content')
    // 居中的块跟着居中；左/右对齐的块保持原对齐（别一转就跑到中间去）
    if (/text-align\s*:\s*center/i.test(String((data && data.style) || ''))) {
      parts.push('margin-left:auto', 'margin-right:auto')
    }
  }
  // 缩放时布局宽度按 1/s 收回来：布局结果 = 缩放前，再整体放大 → 图文比例/位置全保持
  // （只在"内容层撑满盒子"的容器上需要；叶块是 fit-content，视觉放大本来就跟着内容走）
  if (isContainer && Math.abs(t.sx - 1) > 1e-6) {
    parts.push(`width:calc(100% / ${t.sx})`)
  }
  // --sg-dy：旋转后内容相对盒子的**垂直补偿**（fit 那一遍按 (外接高-布局高)/2 写进来）。
  // 不加这个，外接框上半截会伸到盒子上方、出了画布就被裁掉（用户 2026-10-31：一加角度内容就没了）。
  // translateY 写在 transform 最左边 = 在父坐标系里整体下移，跟单独用 translate 属性等价，
  // 但能被 Vue 的 :style 统一管理（撤销旋转时自动归零，不会留脏值）。
  const tfs = ['translateY(var(--sg-dy,0px))']
  if (t.deg) tfs.push(`rotate(${t.deg}deg)`)
  if (t.sx !== 1 || t.sy !== 1) tfs.push(`scale(${t.sx},${t.sy})`)
  const _ox = ((box && box.tf && box.tf.ox) || '50%')
  const _oy = ((box && box.tf && box.tf.oy) || '50%')
  parts.push(`transform:${tfs.join(' ')}`, `transform-origin:${_ox} ${_oy}`, '--sg-dy:0px')
  return parts.join(';')
}

/**
 * 积木外层 style 的**权威算法**——NodeView 渲染与 store 的 DOM 兜底同步共用同一份，防两处漂移：
 *   mergeBoxStyle(style, box, {children}) + 动画内联片段（auto/loop/delay 的 animation + 预设附加样式）
 * 与 SectionNodeView.nodeStyle 的合成口径逐行一致；返回 '' = 不该有内联样式（调用方移除 style 属性）。
 * @param {object} data { style, box, children, anim }——box/anim 传 JSON 字符串或已解析对象都行
 */
export function blockStyleString(data) {
  if (!data || typeof data !== 'object') return ''
  const base = mergeBoxStyle(data.style, parseBox(data.box), {
    children: Array.isArray(data.children) ? data.children : [],
  }) || ''
  const anim = (data.anim && typeof data.anim === 'object') ? data.anim : parseAnimAttr(data.anim)
  const animCss = anim ? animToCss(anim) : null
  let out = base
  if (animCss) {
    // auto/loop/delay：内联 animation（独立属性，微信兼容）；click/hover 由 class 规则驱动
    if (anim.trigger !== 'click' && anim.trigger !== 'hover' && animCss.animCss) {
      out = out ? `${out};${animCss.animCss}` : animCss.animCss
    }
    // 预设附加样式（打字效果的 overflow/white-space）始终内联
    if (animCss.extraCss) {
      out = out ? `${out};${animCss.extraCss}` : animCss.extraCss
    }
  }
  return out
}

/**
 * data-box / attrs.box → box 对象（字符串或对象都接受）
 */
export function parseBox(raw) {
  if (!raw) return null
  if (typeof raw === 'object') return raw && typeof raw === 'object' ? raw : null
  try {
    const obj = JSON.parse(raw)
    return obj && typeof obj === 'object' ? obj : null
  } catch { return null }
}

/**
 * 从已合并 style 中还原基础样式（移除 boxToCss 生成的片段 → round-trip 无损）
 *
 * ⚠️ 不能只按「当前 box」算一份目标串：bake 走的是 mergeBoxStyle，它在两种情况下会**改写 box**
 *   —— 自己有变换、或有带变换的子积木时把 box.h 置空（见 mergeBoxStyle 第 31 批注释）；
 *   容器还有可能吃 vCenter。旧实现只试 (box, vCenter=true/false)，一旦 bake 时 h 被丢掉，
 *   目标串里多一段 `height:180px`、永远匹配不上 → **整段 box CSS 沉淀进 attrs.style**。
 *   后果（2026-11-28 F2 实测）：文章存一次再打开，把角度转回 0 → 导出里仍带着
 *   `transform:rotate(30deg)` 和当年的 `height:180px`，看着就是「旋转撤不掉」。
 *
 * 所以候选必须覆盖 (带 h / 不带 h) × (vCenter 有/无)，长串优先（短串是长串前缀，先试会切一半）。
 * 循环剥是为了自愈历史数据：旧版本剥失败的稿子里可能已经堆了多份。
 *
 * @param {Array} [children] 子积木数组（决定 bake 时是否丢 h，必须传才能剥干净）
 */
export function unbakeBoxStyle(style, box, children) {
  if (!style) return null
  const kids = Array.isArray(children) ? children : []
  const hasTfKid = kids.some((c) => !!tfValues(parseBox(c && c.box)))
  const selfTf = !!tfValues(box)
  const variants = []
  const boxes = [{ box, h: box ? box.h : null }]
  if (box && box.h != null && (hasTfKid || selfTf)) boxes.push({ box: { ...box, h: null } })
  for (const it of boxes) {
    for (const vc of [true, false]) {
      const css = boxToCss(it.box, vc)
      if (css) variants.push(css)
    }
  }
  variants.sort((a, b) => b.length - a.length)
  let out = style
  for (let round = 0; round < 3; round++) {
    const hit = variants.find((v) => out.includes(v))
    if (!hit) break
    out = out.replace(hit, '')
  }
  // 第 21 批：父级定位基准标记也要剥掉。不剥的话它会在"保存→重开"里沉淀进 base style，
  // 之后子积木改回流式，position:relative 也永远跟着父级（数据脏 + 语义失真）。
  out = out.replace(/;?\s*\/\*sg:rel\*\/position\s*:\s*relative/gi, '')
  // 第 57 批：「壳贴内容宽」后缀同样会沉淀（它是 mergeBoxStyle 追加的，不在 boxToCss 里）。
  // 带标记的新数据按标记精确剥；老数据按三连串兜底剥（这串只可能由本函数生成）。
  out = out.replace(/;?\s*\/\*sg:mwc\*\/width\s*:\s*max-content\s*;\s*max-width\s*:\s*100%\s*;\s*flex\s*:\s*0\s+0\s+auto/gi, '')
  out = out.replace(/;?\s*width\s*:\s*max-content\s*;\s*max-width\s*:\s*100%\s*;\s*flex\s*:\s*0\s+0\s+auto/gi, '')
  return out.replace(/^\s*;+/, '').replace(/;\s*;/g, ';').trim() || null
}

/**
 * 替换积木 html 中某张图片的 src（按旧 src 精确匹配，找不到则替换第一张）
 * 返回新 html；无 img 返回 null
 */
export function replaceImgSrcInHtml(html, oldSrc, newSrc) {
  if (!html || typeof html !== 'string') return null
  const doc = new DOMParser().parseFromString(html, 'text/html')
  const imgs = doc.querySelectorAll('img')
  if (!imgs.length) return null
  let target = null
  if (oldSrc) {
    for (const img of imgs) {
      const s = img.getAttribute('src') || ''
      if (s === oldSrc || s.endsWith(oldSrc)) { target = img; break }
    }
  }
  if (!target) target = imgs[0]
  target.setAttribute('src', newSrc)
  return doc.body.innerHTML
}

/**
 * 给积木 html 内所有 <img> 设置/清除圆角（图片块的圆角实际作用在 img 上）
 * 返回新 html；无 img 或未变化返回 null
 */
export function setImgRadiusInHtml(html, br, corners) {
  if (!html || typeof html !== 'string') return null
  const doc = new DOMParser().parseFromString(html, 'text/html')
  const imgs = doc.querySelectorAll('img')
  if (!imgs.length) return null
  const radius = borderRadiusCss(br, corners)
  let changed = false
  imgs.forEach(img => {
    const st = (img.getAttribute('style') || '').split(';').filter(d => d.trim() && !/^\s*border-radius/i.test(d))
    if (radius) st.push(radius)
    img.setAttribute('style', st.join(';'))
    changed = true
  })
  return changed ? doc.body.innerHTML : null
}

/**
 * 圆角 CSS（四角独立）：corners = [左上, 右上, 右下, 左下]
 * 数值数组：每角自己的圆角 px（0=方角）；布尔数组（旧数据）：true→br, false→0；缺省：全角 br
 */
function borderRadiusCss(br, corners) {
  const base = (typeof br === 'number' ? br : parseInt(br, 10)) || 0
  let v = null
  if (Array.isArray(corners) && corners.length === 4) {
    v = corners.map(c => {
      if (typeof c === 'number') return Math.max(0, c || 0)
      return c ? base : 0 // 旧布尔数据兼容
    })
  } else if (base) {
    v = [base, base, base, base]
  }
  if (!v || v.every(x => x === 0)) return ''
  if (v.every(x => x === v[0])) return `border-radius:${v[0]}px`
  return `border-radius:${v[0]}px ${v[1]}px ${v[2]}px ${v[3]}px`
}

function hexToRgb(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || '').trim())
  if (!m) return '0,0,0'
  const n = parseInt(m[1], 16)
  return `${(n >> 16) & 255},${(n >> 8) & 255},${n & 255}`
}

/**
 * 清理文档里的空段落（保留 1 个兜底，防止文档无内容时报错）
 * 循环执行：PM 可能删除后自动补空段落，多轮清理直到干净（最多 5 轮）
 */
export function cleanupEmptyParagraphs(ed) {
  if (!ed || !ed.state || ed.isDestroyed) return 0
  let totalRemoved = 0
  for (let round = 0; round < 5; round++) {
    const doc = ed.state.doc
    const emptyParas = []
    let otherBlocks = false
    doc.descendants((node, pos) => {
      if (node.type.name === 'paragraph') {
        if (node.childCount === 0) emptyParas.push(pos)
        else otherBlocks = true
      } else if (!node.isText) {
        otherBlocks = true
      }
      return true
    })
    if (emptyParas.length === 0) break
    const tr = ed.state.tr
    emptyParas.sort((a, b) => b - a)
    let removed = 0
    emptyParas.forEach((pos, i) => {
      if (!otherBlocks && i === emptyParas.length - 1) return
      const node = doc.nodeAt(pos)
      if (node) {
        tr.delete(pos, pos + node.nodeSize)
        removed++
      }
    })
    if (removed === 0) break
    // 空段落清理是维护性删除、不是用户编辑：自带 addToHistory:false。
    // 不能指望调用方先 beginStructural() —— autoSave 每 30s 在定时器里调一次，
    // 那时 isStructural() 通常为 false，事务就进 Tiptap history 并被 onDocChanged
    // 记成 textSteps++ → 用户刚打的字按 Ctrl+Z 撤不掉，反而先撤掉一个空行
    // （2026-11-02 交叉审计发现；move/insert 两处本来就 pushUndo 过，加了也无害）。
    try { tr.setMeta('addToHistory', false) } catch {}
    ed.view.dispatch(tr)
    totalRemoved += removed
  }
  return totalRemoved
}

/**
 * 「等比约束（装进去）」：给 section 内部的 <img> 补上内联的等比缩放样式
 * （微信后台拿不到 <style>/class，所以必须内联到 img 上）
 */
function applyBoxFitImgs(html, box) {
  if (!html || !box || box.fit !== 'contain') return html
  return html.replace(/<img\b([^>]*)>/gi, (m, attrs) => {
    if (!/\bstyle\s*=/i.test(attrs)) return `<img${attrs} style="max-width:100%;height:auto;display:block;">`
    return m.replace(/\bstyle\s*=\s*"([^"]*)"/i, (mm, st) => {
      const merged = `${st.replace(/;+\s*$/, '')};max-width:100%;height:auto;display:block`
      return `style="${merged}"`
    })
  })
}

/**
 * 序列化 { style, html, children } → `<section style="...">html + children</section>`
 * 干净版（导出/保存/编辑模式用，无 data 标记）
 */
export function serializeSectionData(data) {
  if (!data || typeof data !== 'object') return '<section></section>'
  const childrenHtml = (Array.isArray(data.children) ? data.children : [])
    .map(serializeSectionData).join('')
  const box = parseBox(data.box)
  const style = mergeBoxStyle(data.style, box, { children: data.children })
  const styleAttr = style ? ` style="${escapeAttr(style)}"` : ''
  const boxAttr = box ? ` data-box="${escapeAttr(JSON.stringify(box))}"` : ''
  const animAttr = data.anim ? ` data-anim="${escapeAttr(JSON.stringify(data.anim))}"` : ''
  const html = applyBoxFitImgs(typeof data.html === 'string' ? data.html : '', box)
  const metaAttr = data.meta ? ` data-sg-meta="${escapeAttr(JSON.stringify(data.meta))}"` : ''
  return `<section${styleAttr}${boxAttr}${animAttr}${metaAttr}>${html}${childrenHtml}</section>`
}

/**
 * 显示模式序列化：嵌套 section 带 data-sg-path（编辑器点击识别嵌套积木）
 * 只在 NodeView 显示时用；导出/保存走 serializeSectionData（干净版）
 */
export function serializeSectionDataWithPath(data, path = []) {
  if (!data || typeof data !== 'object') return '<section></section>'
  const childrenHtml = (Array.isArray(data.children) ? data.children : [])
    .map((c, i) => serializeSectionDataWithPath(c, [...path, i])).join('')
  const box = parseBox(data.box)
  const style = mergeBoxStyle(data.style, box, { children: data.children })
  const styleAttr = style ? ` style="${escapeAttr(style)}"` : ''
  const boxAttr = box ? ` data-box="${escapeAttr(JSON.stringify(box))}"` : ''
  const animAttr = data.anim ? ` data-anim="${escapeAttr(JSON.stringify(data.anim))}"` : ''
  const metaAttr = data.meta ? ` data-sg-meta="${escapeAttr(JSON.stringify(data.meta))}"` : ''
  const html = applyBoxFitImgs(typeof data.html === 'string' ? data.html : '', box)
  const pathAttr = path.length ? ` data-sg-path="${path.join('.')}"` : ''
  // 动画注入（嵌套积木没有 NodeView，显示时必须把 keyframes/style/animation 写进 HTML）：
  // styleBlock（@keyframes + click/hover 规则）+ animation 内联到 section style
  const animCss = data.anim && data.anim.trigger !== 'click' && data.anim.trigger !== 'hover' ? animToCss(data.anim) : null
  let styleStr = style ? escapeAttr(style) : ''
  if (animCss && animCss.animCss) styleStr = styleStr ? `${styleStr};${animCss.animCss}` : animCss.animCss
  if (animCss && animCss.extraCss) styleStr = styleStr ? `${styleStr};${animCss.extraCss}` : animCss.extraCss
  const styleBlock = animToStyleBlock(data.anim)
  const finalStyleAttr = styleStr ? ` style="${styleStr}"` : ''
  // 场景画板（多图层）：有图层时内容 = 图层渲染；空场景保留原 html（画板提示）
  let body = data.anim && (data.anim.type === 'scene' || data.anim.type === 'scratchboard')
    ? ((data.anim.layers && data.anim.layers.length) ? (data.anim.type === 'scratchboard' ? scratchToSvg(data.anim) : sceneToHtml(data.anim)) : html)
    : (data.anim && data.anim.type === 'svgboard' ? svgboardToHtml(data.anim) : (styleBlock || '') + html + childrenHtml)
  // ── 第 31 批：外壳不转、内容转 ──────────────────────────────────
  // 有变换时把内容包进 .sg-view（真实盒子）来承载 rotate/scale；section 只留布局盒，
  // 它的 transform 由 CSS 压掉（style 里那份仍保留，导出走另一条链路不受影响）。
  const innerStyle = tfInnerStyle(data, box)
  if (innerStyle) body = `<div class="sg-view sg-tfview" style="${escapeAttr(innerStyle)}">${body}</div>`
  const tfCls = innerStyle ? ' class="sg-tf"' : ''
  return `<section${tfCls}${finalStyleAttr}${boxAttr}${animAttr}${metaAttr}${pathAttr}>${body}</section>`
}


/**
 * 解析 children attr（防御：可能不是合法 JSON 字符串）
 */
export function parseChildrenAttr(raw) {
  if (typeof raw !== 'string') return []
  try {
    const arr = JSON.parse(raw)
    return Array.isArray(arr) ? arr : []
  } catch {
    return []
  }
}

/* ================= 收集 ================= */

/**
 * 从编辑器收集顶层积木树（每个顶层 section 一个节点，带 uid/pos）
 */
export function collectSectionTree(ed) {
  const tree = []
  if (!ed || !ed.state) return tree
  ed.state.doc.descendants((node, pos) => {
    if (node.type.name === 'section') {
      tree.push({
        uid: nextUid(),
        pos,
        style: node.attrs.style,
        html: typeof node.attrs.html === 'string' ? node.attrs.html : '',
        children: parseChildrenAttr(node.attrs.children),
        box: parseBox(node.attrs.box),
        anim: parseAnimAttr(node.attrs.anim),
        meta: parseMetaAttr(node.attrs.meta),
      })
      return false
    }
    return true
  })
  return tree
}

/**
 * 读取 PM 节点 → 树数据
 */
export function getSectionData(node) {
  if (!node) return null
  return {
    style: node.attrs.style,
    html: typeof node.attrs.html === 'string' ? node.attrs.html : '',
    children: parseChildrenAttr(node.attrs.children),
    box: parseBox(node.attrs.box),
    anim: parseAnimAttr(node.attrs.anim),
    meta: parseMetaAttr(node.attrs.meta),
  }
}

/**
 * 从 section DOM 元素 → 完整树路径 + 顶层 pos（蓝框框什么就操作什么，消除选中态不一致）
 * 嵌套按 data-sg-path + 顶层索引；顶层 posAtDOM 失败时兑底 posAtCoords 中心点
 */
export function domToSectionPath(ed, el) {
  if (!ed || !ed.view || !el) return null
  let sec = el.tagName === 'SECTION' ? el : (el.closest ? el.closest('section') : null)
  if (!sec || !sec.closest('.ProseMirror')) return null
  const rel = sec.getAttribute('data-sg-path')
  const topEl = rel ? sec.closest('.sg-block') : sec
  let topPos = null
  try {
    const p = ed.view.posAtDOM(topEl, 0)
    if (p !== null && p !== undefined) topPos = p
  } catch {}
  if (topPos === null) {
    // 兑底：posAtCoords 中心点 → innermost section（嵌套不在 PM doc，解析到顶层）
    try {
      const r = sec.getBoundingClientRect()
      if (r && r.width > 0) {
        const coords = ed.view.posAtCoords({ left: r.left + r.width / 2, top: r.top + r.height / 2 })
        if (coords && coords.pos !== null) {
          const resolved = ed.state.doc.resolve(coords.pos)
          for (let d = resolved.depth; d > 0; d--) {
            if (resolved.node(d).type.name === 'section') { topPos = resolved.before(d); break }
          }
        }
      }
    } catch {}
  }
  if (topPos === null) return null
  const tree = collectSectionTree(ed)
  const idx = tree.findIndex(t => t.pos === topPos)
  if (idx < 0) return null
  return { path: rel ? [idx, ...rel.split('.').map(Number)] : [idx], topPos }
}

/* ================= 树操作 ================= */

/* ================= 路径判断 ================= */

/**
 * source 是否是 target 的后代（source 在 target 内部）
 */
function isInside(sourcePath, targetPath) {
  if (!sourcePath || !targetPath) return false
  if (targetPath.length >= sourcePath.length) return false
  for (let i = 0; i < targetPath.length; i++) {
    if (sourcePath[i] !== targetPath[i]) return false
  }
  return true
}

/**
 * 按路径取节点：path = [顶层索引, 子索引, ...]
 */
export function getByPath(tree, path) {
  let node = null
  let arr = tree
  for (let k = 0; k < (path || []).length; k++) {
    const i = path[k]
    if (!arr || i >= arr.length) return null
    node = arr[i]
    arr = node.children
  }
  return node
}

/**
 * 按对象引用找路径（=== 比较，用于移除节点后重新定位目标）
 */
export function findPathByRef(tree, node, prefix = []) {
  for (let i = 0; i < tree.length; i++) {
    const item = tree[i]
    if (item === node) return [...prefix, i]
    if (item.children && item.children.length) {
      const found = findPathByRef(item.children, node, [...prefix, i])
      if (found) return found
    }
  }
  return null
}

/**
 * 按 uid 找路径（递归）
 */
function findPathByUid(tree, uid, prefix = []) {
  for (let i = 0; i < tree.length; i++) {
    const item = tree[i]
    if (item.uid === uid) return [...prefix, i]
    if (item.children && item.children.length) {
      const found = findPathByUid(item.children, uid, [...prefix, i])
      if (found) return found
    }
  }
  return null
}

/**
 * 按 uid 移除节点 → { tree, item, parentPath }
 */
function removeByUid(tree, uid, parentPath = []) {
  for (let i = 0; i < tree.length; i++) {
    const item = tree[i]
    if (item.uid === uid) {
      const removed = tree.splice(i, 1)[0]
      return { tree, item: removed, parentPath }
    }
    if (item.children && item.children.length) {
      const res = removeByUid(item.children, uid, [...parentPath, i])
      if (res) return res
    }
  }
  return null
}

/**
 * 在目标路径处插入节点，返回插入后的路径
 * @param opts.asChild  true=作为目标的子积木（追加到末尾）；false=与目标同级
 * @param opts.before   true=插到目标前面；false=插到目标后面（asChild 时忽略）
 */
export function insertAtPath(tree, targetPath, opts, item) {
  const { asChild = false, before = true } = opts || {}
  if (!targetPath || !targetPath.length) {
    tree.push(item)
    return [tree.length - 1]
  }
  const parentPath = targetPath.slice(0, -1)
  const idx = targetPath[targetPath.length - 1]
  const parent = parentPath.length ? getByPath(tree, parentPath) : null
  const arr = parent ? parent.children : tree
  if (!arr) {
    tree.push(item)
    return [tree.length - 1]
  }
  if (asChild) {
    const target = arr[idx]
    if (target && target.children) {
      // before=true（拖到行上方）→ 嵌套到目标 children 开头（内容上面）；否则末尾（内容下面）
      if (before) {
        target.children.unshift(item)
        return [...targetPath, 0]
      }
      target.children.push(item)
      return [...targetPath, target.children.length - 1]
    }
    arr.splice(idx + 1, 0, item)
    return [...parentPath, idx + 1]
  }
  const insertIdx = before ? idx : idx + 1
  arr.splice(insertIdx, 0, item)
  return [...parentPath, insertIdx]
}

/* ================= 重建 ================= */

/**
 * 把积木树写回编辑器（顶层顺序 = 树的顺序，只改 attrs，不动文档结构）
 */
export function rebuildSections(ed, tree) {
  if (!ed || !ed.state) return
  const tr = ed.state.tr
  const positions = []
  ed.state.doc.descendants((node, pos) => {
    if (node.type.name === 'section') { positions.push(pos); return false }
    return true
  })
  positions.forEach((pos, i) => {
    const item = tree[i]
    if (!item) return
    // ⚠️ 第 57 批（F2 实测）：必须 `...(prev.attrs)` 兜底。
    // setNodeMarkup 传的 attrs 是**整份替换**，不 spread 的话没列出的属性全部回默认值。
    // 旧实现漏了 meta → 任何一次嵌套树重建（拖嵌套块、写嵌套 box/anim/meta）都会把
    // **全文所有顶层块**的隐藏/锁定/自定义名清成 null（实测：隐藏块 2 秒后自己冒出来）。
    const prev = ed.state.doc.nodeAt(pos)
    const attrs = { ...((prev && prev.attrs) || {}) }
    attrs.style = item.style
    attrs.html = item.html
    attrs.children = JSON.stringify(item.children || [])
    attrs.box = item.box ? JSON.stringify(item.box) : null
    attrs.anim = item.anim ? JSON.stringify(item.anim) : null
    // 树项显式带 meta 才写（collectSectionTree 会带；手工拼的树项不带 → 保留原值，绝不误清）
    if (item && Object.prototype.hasOwnProperty.call(item, 'meta')) {
      attrs.meta = item.meta ? JSON.stringify(item.meta) : null
    }
    tr.setNodeMarkup(pos, null, attrs)
  })
  ed.view.dispatch(tr)
}

/**
 * 顶层删除（结构变化）：直接删除 PM 节点
 */
export function deleteTopLevel(ed, pos) {
  if (!ed || !ed.state) return
  const node = ed.state.doc.nodeAt(pos)
  if (!node) return
  ed.commands.deleteRange({ from: pos, to: pos + node.nodeSize })
}

