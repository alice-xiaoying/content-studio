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
  return norm !== 0 || !!t.flipX || !!t.flipY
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
  if (!el && target && target.path && target.path.length && store.resolveSectionDomByPath) {
    const e2 = store.resolveSectionDomByPath(target.path)
    if (e2 && document.body.contains(e2)) el = e2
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

/** 单向外走一趟：从目标层一路向外，规则 10 → 1 → 3，返回改动次数 */
function fitPass(ed, store, log, ctx) {
  let changed = 0
  const root = ed.view.dom
  let el = ctx.el
  let level = 0
  while (el && el !== root && level++ < MAX_LEVELS) {
    const outer = outerSectionOf(el, root)
    if (!outer) break
    const outerPath = pathOf(ed, outer)
    const ob = outerPath && store.getBoxByPath ? store.getBoxByPath(outerPath) : null
    // 【第 19 批 · 变换豁免】外层带 rotate/flip 时，contentBox(outer) 量到的是外接矩形，
    // 比真实内容盒大/小都不一定 → 继续算只会把子积木乱缩。跳过这一层往上走。
    // 【第 21 批 · 非流式豁免】外层是 free 积木时同理（它的"内容盒"概念不成立）。
    if (hasTransform(ob) || isNonFlow(ob)) { el = outer; continue }
    const co = contentBox(outer)
    // free 子积木不占流式空间、rect 是视觉位置 → 不能算进溢出/等比（第 21 批）
    const kids = directChildSections(outer).filter((k) => !isNonFlow(boxOfEl(ed, store, k)))
    if (!kids.length) { el = outer; continue }

    // 规则 7：同级取最大溢出（宽/高分别）
    let maxOverW = 0, maxOverH = 0, sumKidW = 0, sumMarginsX = 0
    const kidInfo = kids.map((k) => {
      const r = k.getBoundingClientRect()
      const mg = marginsOf(k)
      sumKidW += r.width
      sumMarginsX += mg.ml + mg.mr
      maxOverW = Math.max(maxOverW, r.width - co.w)
      maxOverH = Math.max(maxOverH, r.height - co.h)
      return { el: k, rect: r, mg }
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
    let grewOuter = false
    if (ob && ob.w != null && maxOverW > EPS) {
      const dw = Math.ceil(maxOverW)
      store.setBoxByPath(outerPath, {
        w: Math.round(Number(ob.w) + dw),
        ml: Math.round((Number(ob.ml) || 0) - dw / 2),
        mr: Math.round((Number(ob.mr) || 0) - dw / 2),
      }, { noUndo: true })
      changed++
      grewOuter = true
      if (log) log('NESTED_FIT_GROW_OUTER', { path: outerPath.join('.'), dw })
    } else if (ob && ob.h != null && maxOverH > EPS) {
      const dh = Math.ceil(maxOverH)
      store.setBoxByPath(outerPath, {
        h: Math.round(Number(ob.h) + dh),
        mt: Math.round((Number(ob.mt) || 0) - dh / 2),
        mb: Math.round((Number(ob.mb) || 0) - dh / 2),
      }, { noUndo: true })
      changed++
      grewOuter = true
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
      if (ib && isNonFlow(ib)) { el = outer; continue }
      const rEl = el.getBoundingClientRect()
      const clampsW = !!(ob && ob.w != null)
      const clampsH = !!(ob && ob.h != null)
      if (log && !clampsW && !clampsH && (rEl.width > co.w + EPS || rEl.height > co.h + EPS)) {
        log('NESTED_FIT_SKIP_AUTO_OUTER', { outer: (outerPath || []).join('.'), inner: (bp || []).join('.') })
      }
      if (pn(bp) && ib && ib.w != null && clampsW && rEl.width > co.w + EPS) {
        const nw = Math.max(MIN_W, Math.round(co.w))
        store.setBoxByPath(bp, { w: nw }, { noUndo: true })
        changed++
        if (log) log('NESTED_FIT_SHRINK_INNER', { path: bp.join('.'), w: nw })
      } else if (pn(bp) && ib && ib.h != null && clampsH && rEl.height > co.h + EPS) {
        const nh = Math.max(MIN_H, Math.round(co.h))
        store.setBoxByPath(bp, { h: nh }, { noUndo: true })
        changed++
        if (log) log('NESTED_FIT_SHRINK_INNER', { path: bp.join('.'), h: nh })
      }
    }

    el = outer
  }
  return changed
}

function pn(p) { return Array.isArray(p) && p.length > 0 }
