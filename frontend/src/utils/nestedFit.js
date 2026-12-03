/**
 * 嵌套自适应传导（v3.0）——规则见 docs/v3.0-nested-fit.md
 *
 * 已实现：
 *   规则 1  内层超外层内容区 + 外层显式尺寸 → 外层长大（宽/高分别；宽度变化时左右外边距各减差值/2，保持中心）
 *   规则 3  外层小于内层 + 内层显式尺寸 → 内层缩小到外层内容区（最小 40×24）
 *           ⚠️ 2026-10-22 用户拍板：**外层自适应（没手填 w/h）时豁免** → 内层随它去，不再缩回
 *              （否则通栏容器里"拖宽了又弹回来"）。手填过尺寸的外层照旧钳制。
 *   规则 5  外层变大 → 内层尺寸不变（只按保持中心重算位置）
 *   规则 6  多层嵌套：从选中层向外逐级传导，最多 4 级
 *   规则 7  多子层：同级取「最大溢出」当触发者，一次只调一次，不来回抖
 *   规则 10 多栏：外层显式宽 + 子层显式宽 且 子层宽和超内容宽 → 各子层按同一比例缩小（最小 40）
 *   规则 11 卡在最小值就停（宁可溢出，不死循环）
 *   规则 12 最多 2 趟，最大差值 <1px 视为收敛
 * 自适应层（未设 w/h）不参与钳制（规则 2/4：内容自然撑开）
 *
 * 测量式实现：以 DOM 实际渲染矩形为准（图片/文字都算得准）
 *
 * ⚠️⚠️ 2026-10-22（第 7 批）实测：这套传导之前**从来没真正生效过**，两个静默哑火点：
 *   ① domToSectionPath 返回 `{ path, topPos }` 对象，这里当路径数组直接喂给 getByPath
 *      → getByPath 一步都走不动，恒返回 null → 所有「外层/内层有没有显式宽」都读到 null
 *      → 规则 1/3/10 三个判断全部落空（其它调用方都是取 .path，只有这里没取）。
 *   ② 顶层积木的 DOM 是 `<section class="sg-block"><div class="sg-view">…</div></section>`，
 *      子积木藏在 .sg-view 里 → 直接看 children 一个 section 都没有 → kids=0 → 规则 7/10 拿不到数据。
 * 两个都是「不报错、不崩溃、就是不干活」，只能靠探针量 box 值发现。改这块务必先跑
 * `_e2e_hunt_nestedfit.mjs`（F1/F2/F3/F5 四条规则各有断言）。
 */
import { domToSectionPath } from '../components/tiptap/sectionTree.js'

const MIN_W = 40
const MIN_H = 24
const EPS = 1
const MAX_LEVELS = 4

function outerSectionOf(el, root) {
  let p = el.parentElement
  while (p && p !== root && p !== document.body) {
    if (p.tagName === 'SECTION') return p
    p = p.parentElement
  }
  return null
}

function contentBox(el) {
  const r = el.getBoundingClientRect()
  const cs = getComputedStyle(el)
  const padX = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0)
  const padY = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0)
  return { w: r.width - padX, h: r.height - padY, rect: r }
}

/**
 * 直接子积木。
 * ⚠️ 顶层积木的 DOM 是 `<section class="sg-block"><div class="sg-view">…</div></section>`
 * （NodeView 在外面套了一层 .sg-view 装 v-html），子积木全在 .sg-view 里。
 * 直接看 el.children 的话顶层容器一个 section 都找不到 → kids=0 → 规则 7/10 全哑火（第 7 批实测）。
 * 嵌套层是裸 section（没有 wrapper）→ 直接取 children。
 */
function directChildSections(el) {
  const wrap = el.querySelector ? el.querySelector(':scope > .sg-view') : null
  const src = wrap || el
  return [...src.children].filter((c) => c.tagName === 'SECTION')
}

/**
 * DOM → 树路径。
 * ⚠️ domToSectionPath 返回的是 `{ path, topPos }`（对象），不是路径数组。
 * 拿它直接当路径用 → getByPath 一步都走不动 → 恒返回 null
 * → 规则 1/3/10 的「外层/内层有没有显式宽」永远读到 null → 整套传导从不触发（第 7 批实测）。
 * 其它调用方（Editor.vue / KeyboardShortcuts）都是取 .path，这里也必须取 .path。
 */
function pathOf(ed, el) {
  const dp = domToSectionPath(ed, el)
  return dp && dp.path ? dp.path : null
}

/** 取某个 DOM 积木的 box（拿不到就 null）。 */
function boxOfEl(ed, store, el) {
  if (!el || !store.getBoxByPath) return null
  const p = pathOf(ed, el)
  return p && p.length ? store.getBoxByPath(p) : null
}

/**
 * 这个积木有没有"改变视觉外形"的变换。
 * ⚠️ 只认 rotate / flipX / flipY —— **透明度不算**（它不影响几何，rect 仍然可信）。
 * rotate 归一化到 0~360：0 和 360 都等于没转。
 */
function hasTransform(box) {
  const t = box && box.tf
  if (!t) return false
  const deg = Number(t.rotate) || 0
  const norm = ((deg % 360) + 360) % 360
  // 整体缩放（§6.1）：scale≠1 也会让 rect 变"视觉尺寸"而非占位，与旋转同等豁免
  const sc = t.scale || {}
  const scaled = (Math.abs((Number(sc.x) || 1) - 1) > 1e-6) || (Math.abs((Number(sc.y) || 1) - 1) > 1e-6)
  return norm !== 0 || !!t.flipX || !!t.flipY || scaled
}

/**
 * 非流式布局豁免（第 21 批 · S2 自由定位；C6 修正判据与渲染同口径）。
 * free 积木的 rect 量到的是**视觉位置**而不是布局占位（它本来就不占流式空间），
 * 拿它参与传导会误判溢出、把邻居乱缩 → 与 hasTransform 同等豁免。
 *
 * ⚠️ C6（休整批C）：豁免判据必须与 `sectionTree.boxToCss()` **同口径**，否则会出现
 * 「豁免了但实际仍流式」的错位：
 *   · boxToCss 只在 `normFree()` 通过时发 position:absolute（**x、y 两者都必须有值**）；
 *     mode='free' 但缺 x/y → 退回流式渲染，元素照样占位、rect 就是布局盒 → **不该豁免**。
 *   · mode='offset' 压根不发任何 CSS（渲染等同 flow，见 sectionTree 注释），
 *     它的 rect 就是布局盒 → 同样不该豁免（原来一并豁免 = 这类积木的溢出永不传导）。
 * · 透明度不影响几何，不参与判定。
 */
function isNonFlow(box) {
  if (!box || !box.mode || box.mode === 'flow') return false
  if (box.mode !== 'free') return false
  const f = box.free
  if (!f || typeof f !== 'object') return false
  const okNum = (v) => v !== null && v !== undefined && v !== '' && Number.isFinite(Number(v))
  return okNum(f.x) && okNum(f.y)
}

/**
 * 外层宽度是不是**由布局分配**的（flex/grid 的子项，且自己没手填宽）。
 *
 * 为什么单独判这一条（第 44 批）：
 * 用户 2026-11-03 报「卡片嵌进两栏布局就超出布局外面，没有按最大长度走」——
 * 两栏的列是 `flex:1 1 0%`，**没有** box.w，所以规则 3 的 `clampsW` 是 false → 不钳内层；
 * 规则 1 又要求外层有 box.w → 也不长。结果是内层 420 把列撑到 420，
 * 两列一起把布局顶出白纸。列的宽度是"布局分给它的"，它没有权力长大，
 * 所以这种情况必须**缩内层**，而不是像"手填宽的容器"那样让外层跟着长（规则 1 的老口径）。
 */
function isFlexItem(el) {
  let p = el && el.parentElement
  if (!p) return false
  try {
    // ⚠️ 必须穿过 `display:contents` 的包装层（第 44 批实测）：
    // 顶层/嵌套积木外面套的 `.sg-view` 在没有变换时是 `display:contents` ——
    // 它自己不参与布局，子积木**实际**是更上一层（section）的 flex 子项。
    // 只看 parentElement 会读到 "contents" → 判成非 flex → 这条规则永远不触发。
    let hops = 0
    while (p && hops++ < 4) {
      const d = getComputedStyle(p).display || ''
      if (d === 'contents') { p = p.parentElement; continue }
      return d.indexOf('flex') >= 0 || d.indexOf('grid') >= 0
    }
    return false
  } catch { return false }
}

/**
 * "把这个子块拿掉之后"外层能给出多少内容宽。
 * 直接量外层 contentBox 是不行的 —— 它此刻正被这个超宽子块撑着（量到 420 就只能得出 420）。
 * 做法：临时把子块的 flex/width 压成 0 量一次，再原样还原（同一个同步块内，不会闪一帧）。
 */
function availableWithoutChild(el, outer) {
  const prev = el.getAttribute('style')
  try {
    el.style.flex = '0 0 0px'
    el.style.width = '0px'
    el.style.minWidth = '0px'
    const cs = getComputedStyle(outer)
    const pad = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0)
    const w = Math.round(outer.clientWidth - pad)
    return w > 0 ? w : 0
  } catch { return 0 } finally {
    if (prev === null) el.removeAttribute('style')
    else el.setAttribute('style', prev)
  }
}

function marginsOf(el) {
  const cs = getComputedStyle(el)
  const m = (v) => parseFloat(v) || 0
  return { ml: m(cs.marginLeft), mr: m(cs.marginRight), mt: m(cs.marginTop), mb: m(cs.marginBottom) }
}

/**
 * 定位目标：优先用调用方给的 DOM（拖拽开始时捕获的，拖完 activeSectionDom 可能已失效），
 * 其次是按路径重新解析（第二趟用：DOM 已重渲染，旧元素不能再用），最后是 activeSectionDom / pos。
 */
function resolveTarget(ed, store, target) {
  let el = (target && target.el && document.body.contains(target.el)) ? target.el : null
  if (!el && target && target.path && target.path.length) {
    // ⚠️ 必须用 resolveDomByPathExact：resolveSectionDomByPath 的顶层分支**只认 activeSectionPos**，
    // 拿它按任意顶层路径取 DOM 会取到"当前选中的那一块"——量的和改的不是同一块（第 39 批实测：
    // 规则 1 因此恒不触发，看着像"传导没实现"，其实是量错了对象）。嵌套用 data-sg-path 相对路径，
    // 而那个属性在多块之间会重复，只能先按顶层 pos 定位再往里找。
    const exact = (store.resolveDomByPathExact && store.resolveDomByPathExact(target.path))
      || (store.resolveSectionDomByPath && store.resolveSectionDomByPath(target.path))
    if (exact && document.body.contains(exact)) el = exact
  }
  if (!el && store.activeSectionDom && document.body.contains(store.activeSectionDom)) el = store.activeSectionDom
  if (!el) {
    const pos = store.activeSectionPos
    if (pos === null || pos === undefined) return null
    try {
      const nd = ed.view.nodeDOM(pos)
      el = nd ? (nd.tagName === 'SECTION' ? nd : (nd.closest && nd.closest('section'))) : null
    } catch { return null }
  }
  if (!el) return null
  const path = (target && target.path && target.path.length) ? target.path : pathOf(ed, el)
  return { el, path }
}

/**
 * 嵌套传导入口。返回第一趟的改动次数（>0 = 这一趟真的动了尺寸）。
 * 第二趟自动安排到下一帧（见下面的注释），调用方不用管。
 */
export function clampNested(store, log, target) {
  const ed = store && store.editor
  if (!ed || ed.isDestroyed || !store.setBoxByPath) return 0
  // 规则 14（第 39 批补齐）：只读 / 预览 / 导出时**不跑传导**——那是"改数据"的动作，
  // 在不可编辑状态下跑等于替用户偷偷改文章（导出后再进来会看到尺寸变了）。
  if (ed.isEditable === false) {
    if (log) log('NESTED_FIT_SKIP_READONLY', {})
    return 0
  }
  try {
    const ctx = resolveTarget(ed, store, target)
    if (!ctx) return 0
    // 【第 19 批 · 变换豁免】目标自己带 rotate/flip 时，它的 rect 是**外接矩形**，
    // 不代表布局占位 → 拿它参与传导会误判溢出，把好的积木缩掉。直接不传导。
    // 【第 21 批 · 非流式豁免】free 积木同理（rect = 视觉位置，不占流式空间）。
    const tb = boxOfEl(ed, store, ctx.el)
    if (hasTransform(tb) || isNonFlow(tb)) return 0
    const n1 = fitPass(ed, store, log, ctx)
    // 传导写的是结构，但它是"晚到的写入"（拖拽松手 / 面板提交的下一帧）：
    // 不补一次积木操作标记的话，它引发的 docChanged 会被当成文字步 → 接下来的 Ctrl+Z 撤不掉这次操作。
    if (n1 > 0 && store.markBlockOp) store.markBlockOp()
    // ⚠️ 第二趟必须等重渲染落地再量（第 7 批实测）：
    // 嵌套积木是 v-html 重刷的，DOM 更新在微任务里 → 同步连跑两趟，第二趟量到的还是改之前的
    // 旧矩形 → 会把同一个值再写一遍（外层来回抖、撤销栈里多一帧）。放到下一帧就量到新 DOM 了。
    if (n1 > 0 && typeof requestAnimationFrame === 'function') {
      requestAnimationFrame(() => {
        try {
          const ctx2 = (ctx.path && ctx.path.length && store.resolveSectionDomByPath)
            ? (resolveTarget(ed, store, { path: ctx.path }) || ctx)
            : ctx
          const n2 = fitPass(ed, store, log, ctx2)
          if (n2 > 0) {
            if (store.markBlockOp) store.markBlockOp()
            if (store.reanchorSelection) store.reanchorSelection()
          }
        } catch (e) {
          if (log) log('NESTED_FIT_ERROR', { msg: String((e && e.message) || e) })
        }
      })
    }
    return n1
  } catch (e) {
    if (log) log('NESTED_FIT_ERROR', { msg: String((e && e.message) || e) })
  }
  return 0
}

/** 白纸内容宽（顶层块的上限）。取不到就返回 0 = 不限制。 */
function paperContentWidth(root) {
  try {
    const cs = getComputedStyle(root)
    const pad = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0)
    const w = Math.round(root.clientWidth - pad)
    return w > 0 ? w : 0
  } catch { return 0 }
}

/** 单向外走一趟：从目标层一路向外，规则 10 → 1 → 3，返回改动次数 */
function fitPass(ed, store, log, ctx) {
  let changed = 0
  const root = ed.view.dom
  let el = ctx.el
  let level = 0
  /**
   * 规则 6 的**真正实现前提**（第 39 批根治）：`carried` = 本级刚被我们写进去的新尺寸。
   *
   * 为什么必须有它：写完 box 后 DOM 不是立刻重排的（嵌套是 v-html 重刷，Vue 在下一个 tick 才落 DOM），
   * 所以「外层长大了 → 再往上量一层」那一步，`getBoundingClientRect()` 读到的还是**改之前**的旧矩形
   * → 上一级看不到溢出 → 4 层链实测每次调用只往上走一级（要连调 3 次才传到顶，
   *   中间几帧用户看到的就是"里层撑出去了、外层框还卡在原地"）。
   * 把新尺寸带着往上走，一次调用就能一路上传；DOM 落地后的第二趟再真量一遍做校验，
   * 值没变 → 改动数 0 → 收敛（规则 12）。
   */
  let carried = null
  while (el && el !== root && level++ < MAX_LEVELS) {
    const outer = outerSectionOf(el, root)
    if (!outer) break
    const outerPath = pathOf(ed, outer)
    const ob = outerPath && store.getBoxByPath ? store.getBoxByPath(outerPath) : null
    // 【第 19 批 · 变换豁免】外层带 rotate/flip 时，contentBox(outer) 量到的是外接矩形，
    // 比真实内容盒大/小都不一定 → 继续算只会把子积木乱缩。跳过这一层往上走。
    // 【第 21 批 · 非流式豁免】外层是 free 积木时同理（它的"内容盒"概念不成立）。
    if (hasTransform(ob) || isNonFlow(ob)) { el = outer; carried = null; continue }
    const co = contentBox(outer)
    // free 子积木不占流式空间、rect 是视觉位置 → 不能算进溢出/等比（第 21 批）
    const kids = directChildSections(outer).filter((k) => !isNonFlow(boxOfEl(ed, store, k)))
    if (!kids.length) { el = outer; carried = null; continue }

    // 规则 7：同级取最大溢出（宽/高分别）
    // 规则 8（第 39 批补齐）：溢出按「内层渲染矩形 + 自身外边距」算。
    //   只看 rect.width 会漏掉 ml/mr —— 负边距的内层看着没超、其实压到外面去了；
    //   大边距的内层则相反（rect 没超、加边距就超）。两种都会让用户觉得"框明明够大却被缩 / 明明溢出却不动"。
    let maxOverW = 0, maxOverH = 0, sumKidW = 0, sumMarginsX = 0
    const kidInfo = kids.map((k) => {
      const r = k.getBoundingClientRect()
      const mg = marginsOf(k)
      // 自己刚被改过尺寸 → 用写进去的新值（r 是重排前的旧 DOM）
      const isSelf = carried && k === el
      const w = isSelf && carried.w != null ? carried.w : r.width
      const h = isSelf && carried.h != null ? carried.h : r.height
      const wWithMargins = w + mg.ml + mg.mr
      const hWithMargins = h + mg.mt + mg.mb
      sumKidW += w
      sumMarginsX += mg.ml + mg.mr
      maxOverW = Math.max(maxOverW, wWithMargins - co.w)
      maxOverH = Math.max(maxOverH, hWithMargins - co.h)
      return { el: k, rect: r, mg, wWithMargins, hWithMargins }
    })

    // 规则 10：多栏等比缩小（外层显式宽 + 子层显式宽 + 宽和超内容宽）
    let didCols = false
    if (ob && ob.w != null && kids.length >= 2 && sumKidW + sumMarginsX > co.w + EPS) {
      const avail = Math.max(MIN_W * kids.length, co.w - sumMarginsX)
      const scale = Math.max(0.1, avail / sumKidW)
      let applied = 0
      kidInfo.forEach(({ el: k }) => {
        const kp = pathOf(ed, k)
        const kb = kp && store.getBoxByPath ? store.getBoxByPath(kp) : null
        if (!pn(kp) || !kb || kb.w == null) return
        const nw = Math.max(MIN_W, Math.round(Number(kb.w) * scale))
        if (Math.abs(nw - Number(kb.w)) < EPS) return
        store.setBoxByPath(kp, { w: nw }, { noUndo: true })
        applied++
      })
      if (applied) {
        changed++
        didCols = true
        if (log) log('NESTED_FIT_COLUMNS', { path: outerPath.join('.'), applied, scale: Number(scale.toFixed(3)) })
      }
    }

    // 规则 1：外层显式尺寸 → 外层长大
    // ⚠️ 「左右外边距各减 差值/2 保持中心」只能减到 0 为止（第 39 批）：
    //    boxToCss 从第 31 批起**一律不发负外边距**（负边距会把块拽出白纸），
    //    所以 ml=-15 这种值存进 box 也永远不会渲染出来 —— 只剩数据脏，而且每跑一趟再减一次
    //    （-15 → -30 → …）越滚越离谱。写 0 与写 -15 的渲染结果完全相同，不如不留脏值。
    let grewOuter = false
    let newSize = null
    let cappedByPaper = false
    if (ob && ob.w != null && maxOverW > EPS) {
      const dw = Math.ceil(maxOverW)
      let nw = Math.round(Number(ob.w) + dw)
      // 【B17 用户拍板 2026-11-04】外层长大也要**按纸宽封顶**：
      // 以前不夹，是因为"内层多宽就多宽、外层负责跟着长"；现在用户明确要"
      // 超纸就自动缩回"，所以改成：外层长到纸宽为止，剩下装不下的由**内层**收（下面那段）。
      // 只夹宽度、不夹高度（高度没有"纸高"这个概念，文章是纵向滚动的）。
      const paperW = paperContentWidth(root)
      if (paperW && nw > paperW) { nw = paperW; cappedByPaper = true }
      store.setBoxByPath(outerPath, {
        w: nw,
        ml: Math.max(0, Math.round((Number(ob.ml) || 0) - dw / 2)),
        mr: Math.max(0, Math.round((Number(ob.mr) || 0) - dw / 2)),
      }, { noUndo: true })
      changed++
      grewOuter = true
      newSize = { w: nw }
      if (log) log('NESTED_FIT_GROW_OUTER', { path: outerPath.join('.'), dw, nw, cappedByPaper })
      // 外层被纸宽卡住 → 同一趟就把这一层收进来（否则下一趟规则 3 再缩一次，用户看到跳两下）
      if (cappedByPaper) {
        const bp0 = pathOf(ed, el)
        const ib0 = bp0 && store.getBoxByPath ? store.getBoxByPath(bp0) : null
        const room = nw - padXOf(outer) - (marginsOf(el).ml + marginsOf(el).mr)
        const curW = el.getBoundingClientRect().width
        if (ib0 && ib0.w != null && room > MIN_W && curW > room + EPS) {
          const nwIn = Math.round(room)
          store.setBoxByPath(bp0, { w: nwIn }, { noUndo: true })
          changed++
          notifyPaperClamp(store, bp0, Number(ib0.w), nwIn)
          if (log) log('NESTED_FIT_SHRINK_INNER', { path: bp0.join('.'), w: nwIn, reason: 'paper-cap' })
        }
      }
    } else if (ob && ob.h != null && maxOverH > EPS) {
      const dh = Math.ceil(maxOverH)
      const nh = Math.round(Number(ob.h) + dh)
      store.setBoxByPath(outerPath, {
        h: nh,
        mt: Math.max(0, Math.round((Number(ob.mt) || 0) - dh / 2)),
        mb: Math.max(0, Math.round((Number(ob.mb) || 0) - dh / 2)),
      }, { noUndo: true })
      changed++
      grewOuter = true
      newSize = { h: nh }
      if (log) log('NESTED_FIT_GROW_OUTER', { path: outerPath.join('.'), dh })
    }

    // 规则 3：缩超界的子层（只缩当前链上这一层，避免误伤同级）
    // ⚠️ 2026-10-22 用户拍板「外层自适应宽时豁免」：
    //    外层自己没手填 w/h → 内层随它去（规则 2/4：自适应层不参与钳制，内容自然撑开）。
    //    硬缩回去 = 「拖宽了又弹回来」，手上是"我明明拖宽了"的挫败感。
    //    外层手填过尺寸的照旧钳制 —— 那才是用户明确划下的容器边界。
    if (!grewOuter && !didCols) {
      const bp = pathOf(ed, el)
      const ib = bp && store.getBoxByPath ? store.getBoxByPath(bp) : null
      // 第 21 批：el 自己是 free 积木 → 它的位置由自己管，不钳制
      if (ib && isNonFlow(ib)) { el = outer; carried = null; continue }
      const rEl = el.getBoundingClientRect()
      const mgEl = marginsOf(el)
      const clampsW = !!(ob && ob.w != null)
      const clampsH = !!(ob && ob.h != null)
      // 外层是 flex/grid 子项（宽度由布局分配、自己没手填宽）→ 它也"钳"，
      // 但可给宽度要按"拿掉这个子块之后"量（现在量到的是被撑大的值）。
      const outerLayoutW = !clampsW && isFlexItem(outer)
      // 规则 8：钳制目标要把内层自己的左右/上下外边距留出来，
      // 否则缩完仍然超界（rect=co.w 但 +ml/mr 又溢出）→ 下一轮再缩，两轮打满还在超。
      const availWFlex = outerLayoutW ? availableWithoutChild(el, outer) : 0
      let availW = (outerLayoutW && availWFlex > 0 ? availWFlex : co.w) - (mgEl.ml + mgEl.mr)
      // B17：任何一层都不许比纸宽（外层自己已经超纸时，按纸宽收内层）
      const paperW3 = paperContentWidth(root)
      if (paperW3 && availW > paperW3) availW = paperW3 - (mgEl.ml + mgEl.mr)
      const availH = co.h - (mgEl.mt + mgEl.mb)
      if (log && !clampsW && !clampsH && (rEl.width > co.w + EPS || rEl.height > co.h + EPS)) {
        log('NESTED_FIT_SKIP_AUTO_OUTER', { outer: (outerPath || []).join('.'), inner: (bp || []).join('.') })
      }
      if (pn(bp) && ib && ib.w != null && (clampsW || outerLayoutW) && rEl.width > availW + EPS) {
        const nw = Math.max(MIN_W, Math.round(availW))
        const fromW = Number(ib.w)
        store.setBoxByPath(bp, { w: nw }, { noUndo: true })
        changed++
        if (paperW3 && fromW > paperW3 + EPS) notifyPaperClamp(store, bp, fromW, nw)
        if (log) log('NESTED_FIT_SHRINK_INNER', {
          path: bp.join('.'), w: nw, reason: clampsW ? 'outer-fixed' : (outerLayoutW ? 'outer-flex-item' : 'paper-cap'),
        })
      } else if (pn(bp) && ib && ib.h != null && clampsH && rEl.height > availH + EPS) {
        const nh = Math.max(MIN_H, Math.round(availH))
        store.setBoxByPath(bp, { h: nh }, { noUndo: true })
        changed++
        if (log) log('NESTED_FIT_SHRINK_INNER', { path: bp.join('.'), h: nh })
      }
    }

    el = outer
    // 只有"外层真的长大了"才需要把新尺寸带上去；没长的话上一级可以直接真量（DOM 是准的）
    carried = newSize
  }
  return changed
}

/**
 * 「超出纸宽，已自动收窄」的提示（B17，用户 2026-11-04 拍板：超纸自动缩回 + 提示）。
 *
 * 为什么不直接在这里弹 toast：nestedFit 是纯几何工具，不该依赖 Naive UI。
 * 这里只发事件（`sg:paper-clamp`），由 Editor 决定怎么提示。
 * 一次传导会连续改好几层 → 1.2 秒内只提示一次，避免刷屏。
 */
let _lastPaperClampAt = 0
function notifyPaperClamp(store, path, from, to) {
  try {
    const now = Date.now()
    if (now - _lastPaperClampAt < 1200) return
    _lastPaperClampAt = now
    document.dispatchEvent(new CustomEvent('sg:paper-clamp', {
      detail: { path: Array.isArray(path) ? [...path] : null, from, to },
    }))
  } catch {}
}

/**
 * 把**这一块自己**的宽度收到纸宽内（B17）。
 *
 * 和上面 fitPass 的分工：fitPass 是"子块 ↔ 父块"之间传导；这里是"块 ↔ 白纸"的硬边界。
 * 两条路径都要有，否则手填/拖拽写进来的超宽值只会在"有父子关系"时才被收拾，
 * 顶层块没人管（用户看到的就是"右边字跑到纸外、看不见也点不到"）。
 */
export function clampToPaper(store, log, target) {
  const ed = store && store.editor
  if (!ed || ed.isDestroyed || !store.setBoxByPath) return 0
  if (ed.isEditable === false) return 0
  const ctx = resolveTarget(ed, store, target)
  if (!ctx || !ctx.el) return 0
  const box = boxOfEl(ed, store, ctx.el)
  // free 布局的宽度是自由位置的一部分，不参与纸宽收口（它本来就可以压边）
  if (!box || box.w == null || isNonFlow(box)) return 0
  if (hasTransform(box)) {
    // 旋转/缩放块：box.w 仍是布局宽，超纸的只是外接框 → 不动作（视觉事实，不是数据错）
    return 0
  }
  const paperW = paperContentWidth(ed.view.dom)
  if (!paperW) return 0
  const mg = marginsOf(ctx.el)
  const limit = paperW - mg.ml - mg.mr
  if (Number(box.w) <= limit + EPS) return 0
  const nw = Math.max(MIN_W, Math.round(limit))
  store.setBoxByPath(ctx.path, { w: nw }, { noUndo: true })
  notifyPaperClamp(store, ctx.path, Number(box.w), nw)
  if (log) log('PAPER_CLAMP_SELF', { path: (ctx.path || []).join('.'), from: Number(box.w), to: nw })
  return 1
}

function padXOf(el) {
  try {
    const cs = getComputedStyle(el)
    return (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0)
  } catch { return 0 }
}

/**
 * 「向下收口」：容器自己变窄之后，把里面**手填过宽**的子块一起收进来（第 44 批）。
 *
 * 为什么需要（用户 2026-11-03：「我把卡片缩小…而且我没有办法把它拉回来」）：
 * 向上那条传导（fitPass）只处理"子块比父宽 → 缩子块/长父块"这一次；
 * 用户**拖窄容器**或把容器改小之后，子块自己的 box.w 不变 → 立刻又溢出，
 * 而且它现在已经比容器宽、手柄在容器外面，看起来就是"拉不回来"。
 *
 * 只收"声明了宽度"的子块：自适应宽的子块本来就会跟着父容器缩，不用写数据。
 * 往下走时把"刚写进去的宽度"带给下一层（DOM 还没重排，量不到新值）。
 */
export function clampChildrenWidths(store, log, target) {
  const ed = store && store.editor
  if (!ed || ed.isDestroyed || !store.setBoxByPath) return 0
  if (ed.isEditable === false) return 0
  const ctx = resolveTarget(ed, store, target)
  if (!ctx || !ctx.el) return 0
  let changed = 0
  const walk = (el, avail, depth) => {
    if (!el || depth > MAX_LEVELS || !(avail > 0)) return
    for (const k of directChildSections(el)) {
      const kp = pathOf(ed, k)
      const kb = kp && store.getBoxByPath ? store.getBoxByPath(kp) : null
      if (hasTransform(kb) || isNonFlow(kb)) continue   // 视觉变换 / 自由定位：几何口径不同，别动
      let kAvail = avail
      if (kb && kb.w != null) {
        if (Number(kb.w) > avail + EPS) {
          const nw = Math.max(MIN_W, Math.round(avail))
          store.setBoxByPath(kp, { w: nw }, { noUndo: true })
          changed++
          if (log) log('NESTED_FIT_CLAMP_CHILD', { path: (kp || []).join('.'), from: Number(kb.w), to: nw })
          kAvail = nw
        } else {
          kAvail = Number(kb.w)
        }
        walk(k, kAvail - padXOf(k), depth + 1)
      } else {
        // 自适应宽：它自己会跟着缩，量一下实际宽度继续往下
        const r = k.getBoundingClientRect()
        walk(k, r.width - padXOf(k), depth + 1)
      }
    }
  }
  try {
    walk(ctx.el, contentBox(ctx.el).w, 0)
    if (changed > 0 && store.markBlockOp) store.markBlockOp()
  } catch (e) {
    if (log) log('NESTED_FIT_ERROR', { msg: String((e && e.message) || e) })
  }
  return changed
}

function pn(p) { return Array.isArray(p) && p.length > 0 }
