import { Node } from '@tiptap/core'
import { VueNodeViewRenderer } from '@tiptap/vue-3'
import { parseSectionElement, serializeSectionDataWithPath, parseBox, mergeBoxStyle, parseAnimAttr } from './sectionTree.js'
import { animToCss, animToStyleBlock, sceneToHtml, svgboardToHtml, scratchToSvg, pptboardToHtml } from '../animPresets.js'
import { sceneToSvg, hasSmilAnim } from '../sceneSmil.js'
import SectionNodeView from './SectionNodeView.vue'

/**
 * 空动画画板的提示文案（插入时 data.html 为空，渲染时会走到这里）。
 * ⚠️ 别复用 pptboard 的那句「📑 空 PPT 板」—— 两种画板不是一回事，
 *    用户看到动画画板上写着"PPT 板"会以为插错了东西（2026-11-02）。
 */
const SCRATCH_EMPTY_HINT = '<div style="padding:56px 20px;text-align:center;color:#9aa4b2;font-size:13px;line-height:1.9;">🎬 空动画画板<br>双击这块画板打开工作台，添加角色并搭动画积木</div>'

/**
 * 积木节点（Tiptap v3 兼容版）
 *
 * 组件以「原子积木」存在：
 *  - atom: true → ProseMirror 完全不解析内部内容（黑盒），复杂 HTML 永不损坏
 *  - attrs.style    — section 标签 style（颜色面板可改）
 *  - attrs.html     — 内部 HTML 原文（含文字、svg、style 动画等，原样保存）
 *  - attrs.children — 嵌套子积木的 JSON 数组（嵌套关系存在这里，不在 PM 树里）
 *  - attrs.box      — 尺寸锁定 JSON（宽/高/最小高/边距/溢出裁剪，渲染时合并进 style）
 *  - attrs.anim     — 动画 JSON（预设/关键帧/场景/积木脚本）
 *
 * 序列化（保存/加载/复制/拖拽）走自定义 round-trip：
 *  renderHTML 返回 DOM 元素（避免字符串被 createTextNode 转义）
 */
export const Section = Node.create({
  name: 'section',

  group: 'block',

  content: '',

  atom: true,

  defining: true,

  draggable: true,

  selectable: true,

  addAttributes() {
    return {
      style: {
        default: null,
        // 必须返回 undefined：attr 级 parseHTML 的结果会合并进 getAttrs 并**覆盖**节点级
        // getAttrs 的值（见 html 的注释）。而 getAttrs 里走的是 unbakeBoxStyle——会把
        // renderHTML 合并进来的 box 片段清掉；这里若直接读属性，那个原始合并样式
        // （base + flex/width，free 模式还有 position/left/top/z-index）就会原样沉淀进
        // attrs.style。后果：flow 下重复声明看不出来，free 下切回流式后 position:absolute
        // 阴魂不散（2026-10-23 第 21 批实测 F5.2：undo→setContent→解析→style 被污染）。
        // 反过来，加载被污染的老数据时 getAttrs 还能把片段 strip 掉 → 自愈。
        parseHTML: () => undefined,
        renderHTML: (attributes) => {
          if (!attributes.style) return {}
          return { style: attributes.style }
        },
      },
      html: {
        default: '',
        // 必须返回 undefined：Tiptap 会把 attr.parseHTML 结果合并进 getAttrs 并覆盖节点级 getAttrs 的值
        // 返回 {} 会让 attrs.html 变成对象 → 序列化时输出 [object Object]
        parseHTML: () => undefined,
        renderHTML: () => ({}),
      },
      children: {
        default: '[]',
        parseHTML: () => undefined,
        renderHTML: () => ({}),
      },
      box: {
        default: null,
        parseHTML: (el) => el.getAttribute('data-box') || undefined,
        renderHTML: (attributes) => {
          if (!attributes.box) return {}
          return { 'data-box': attributes.box }
        },
      },
      anim: {
        default: null,
        parseHTML: (el) => el.getAttribute('data-anim') || undefined,
        renderHTML: (attributes) => {
          if (!attributes.anim) return {}
          return { 'data-anim': attributes.anim }
        },
      },
      // 图层元数据（v3.1 图层增强 D1/D2/D3）：隐藏 / 锁定 / 自定义名。
      // 单独成 attr（不塞进 box，避免污染布局合并），JSON 字符串，缺失即默认（可见/未锁/自动名）。
      meta: {
        default: null,
        parseHTML: (el) => el.getAttribute('data-sg-meta') || undefined,
        renderHTML: (attributes) => {
          if (!attributes.meta) return {}
          return { 'data-sg-meta': attributes.meta }
        },
      },
    }
  },

  parseHTML() {
    return [
      {
        tag: 'section',
        getAttrs: (el) => {
          const data = parseSectionElement(el)
          return {
            style: data.style,
            html: data.html,
            children: JSON.stringify(data.children),
            box: data.box ? JSON.stringify(data.box) : null,
            anim: data.anim ? JSON.stringify(data.anim) : null,
            meta: data.meta ? JSON.stringify(data.meta) : null,
          }
        },
      },
    ]
  },

  renderHTML({ node, HTMLAttributes }) {
    const el = document.createElement('section')
    for (const [k, v] of Object.entries(HTMLAttributes || {})) {
      if (v !== null && v !== undefined && v !== false) el.setAttribute(k, String(v))
    }
    // 防御：历史坏数据里 attrs.html/children 可能是对象（老 bug），一律按字符串处理
    const html = typeof node.attrs.html === 'string' ? node.attrs.html : ''
    let children = []
    try {
      children = JSON.parse(typeof node.attrs.children === 'string' ? node.attrs.children : '[]')
      if (!Array.isArray(children)) children = []
    } catch {}
    // 尺寸锁定：合并进 style（box 片段在后，覆盖基础 flex/width），并带 data-box 保证 round-trip
    const box = parseBox(node.attrs.box)
    const merged = mergeBoxStyle(node.attrs.style, box, { children })
    if (merged) el.setAttribute('style', merged)
    if (box) el.setAttribute('data-box', JSON.stringify(box))
    el.innerHTML = html + children.map((c, i) => serializeSectionDataWithPath(c, [i])).join('')
    // 动画：<style> keyframes 注入积木内部 + 内联 animation（微信兼容：独立 animation-* 属性）
    const anim = parseAnimAttr(node.attrs.anim)
    // 场景画板 / 积木画板 / PPT 板（多图层）：有图层时内容 = 图层渲染；空场景保留原 html（画板提示）
    // 画板积木本身支持 box（固定宽高/自动宽高）：box.h 固定时内容填满外层框，否则内容自适应
    if (anim && (anim.type === 'scene' || anim.type === 'scratchboard' || anim.type === 'pptboard')) {
      // 背景：工作台选的 anim.bg 渲染进画板内容（style 已有非默认背景 = ColorPanel 改过 → 用户优先，传空）
      const bgFromStyle = /(?:^|;)\s*background(?:-color)?\s*:\s*([^;]+)/i.exec(node.attrs.style || '')
      const existingBg = bgFromStyle ? bgFromStyle[1].trim() : ''
      const isDefaultBg = !existingBg || /^(#fff{1,3}|white|transparent|rgb\(\s*255\s*,\s*255\s*,\s*255\s*\))$/i.test(existingBg)
      const animBg = anim.bg ? String(anim.bg).trim() : ''
      const bg = (isDefaultBg && animBg && !/^(#fff{1,3}|white|transparent)$/i.test(animBg)) ? animBg : ''
      const fitH = box && box.h ? 1 : 0
      // 第 56 批 C2：**有真动画的场景画板**在导出/序列化时改渲染成 SVG+SMIL。
      // 为什么只在这条链上换：renderHTML 是 getHTML→导出/复制的路径（微信只认 SMIL）；
      // 屏幕显示走 SectionNodeView（CSS 动画保真度高，不改）。纯静态画板继续用 HTML（字体排版更准）。
      const smilScene = anim.type === 'scene' && hasSmilAnim(anim)
      const rendered = anim.type === 'scratchboard' ? scratchToSvg(anim, { fitHeight: fitH, bg })
        : anim.type === 'pptboard' ? pptboardToHtml(anim, { height: box && box.h ? box.h : 0, bg })
        : smilScene ? sceneToSvg(anim, { fitHeight: fitH, bg }).svg
        : sceneToHtml(anim)
      el.innerHTML = (anim.layers && anim.layers.length) ? rendered
        // 空画板：**不能**退回 data.html —— 插入时的占位文案是「PPT 板」那句（复制粘贴 PPT 板按钮的残留），
        // 空动画画板上显示"📑 空 PPT 板（双击打开工作台编辑）"完全驴唇不对马嘴（用户 2026-11-02 看到的就是这个）。
        : (anim.type === 'pptboard' ? html : SCRATCH_EMPTY_HINT)
      return el
    }
    // 秀米式 SVG 画板（动画层 + 内容层 + 转场）
    if (anim && anim.type === 'svgboard') {
      el.innerHTML = svgboardToHtml(anim)
      return el
    }
    const styleBlock = animToStyleBlock(anim)
    if (styleBlock) el.insertAdjacentHTML('afterbegin', styleBlock)
    const animCss = anim ? animToCss(anim) : null
    if (animCss) {
      let inject = ''
      // 导出链上 click/hover **一律降级成自动播放**：公众号会剥掉脚本、webview 也没有
      // 可靠的 :hover，这两类触发在发布后根本不会发生 —— 以前这里直接跳过内联样式，
      // 结果"编辑器里会动、发出去是死的"，而且没有任何提示。开头的 style 块里那条
      // .sg-anim-click-*/:hover 规则照旧保留（编辑器预览用），这里再把动画内联一份。
      if (animCss.animCss) inject += animCss.animCss
      if (animCss.extraCss) inject += (inject ? ';' : '') + animCss.extraCss
      if (inject) {
        const cur = el.getAttribute('style') || ''
        el.setAttribute('style', cur ? `${cur};${inject}` : inject)
      }
    }
    return el
  },

  addNodeView() {
    return VueNodeViewRenderer(SectionNodeView)
  },
})
