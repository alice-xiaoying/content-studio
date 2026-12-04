<template>
  <!--
    属性面板「内容」组（v3.2 第 32 批）
    ────────────────────────────────────────────────────────────
    用户 2026-11-02：「我在输入过程中想改这个文字的大小，发现属性那块并没有文字的大小，
    文字相关属性都没了，只有右键才能把它调出来，那个太费劲了。你需要把属性做全了，
    不只要包括文本框那些属性，文字的属性、图片的属性也都要做全。」

    为什么之前没有：右侧「属性」只在 propsContext==='text'（=有文本选区）时渲染字符面板，
    而**选中积木 / 正在积木里打字**时 propsContext 是 'block'（走容器面板），
    文字属性整组消失 → 只能右键「格式编辑」弹窗。这是分组优先级写反了。

    现在：文字属性**常驻**在最上面（选中任何积木都有，作用于整块内容），
    有文本选区时额外给「选区」快捷条（只改选中的字）。

    两个模式（见 utils/blockStyleEdit.js 头注释）：
      · 编辑态（.sg-edit contenteditable）→ 改活 DOM 的 style（不重建节点，光标不丢）
      · 非编辑态 → 改 data.html（纯字符串 style 改写，结构一个字节不动）
  -->
  <div class="cpx" @mousedown.stop>
    <!-- ===== 选区模式提示（有文本选区时） ===== -->
    <div v-if="selMode" class="cpx-sel-tip">
      已选中文字 —— 这里的设置只改<b>选中的字</b>。
      <button class="cpx-link" @click="clearSel">改为整块</button>
    </div>

    <!-- ===== 字号 ===== -->
    <div class="cpx-row">
      <span class="cpx-k">字号</span>
      <div class="cpx-step">
        <button class="cpx-btn" title="缩小（-1px）" @click="bumpSize(-1)">−</button>
        <input
          class="cpx-num"
          type="number"
          :value="fontSize"
          min="8"
          max="120"
          step="1"
          @change="setFontSize($event.target.value)"
          title="整块字号（px）；也可以在画布上 Ctrl+滚轮"
        />
        <button class="cpx-btn" title="放大（+1px）" @click="bumpSize(1)">＋</button>
      </div>
      <div class="cpx-quick">
        <button v-for="s in SIZE_PRESETS" :key="s" class="cpx-chip" :class="{ on: fontSize === s }" @click="setFontSize(s)">{{ s }}</button>
      </div>
    </div>

    <!-- ===== 字体 / 颜色 ===== -->
    <div class="cpx-row">
      <span class="cpx-k">字体</span>
      <select class="cpx-sel" :value="fontFamily" @change="setFamily($event.target.value)" title="字体">
        <option value="">默认</option>
        <option v-for="f in FONTS" :key="f.value" :value="f.value">{{ f.name }}</option>
      </select>
      <span class="cpx-k cpx-k--tight">颜色</span>
      <input type="color" class="cpx-color" :value="textColor || '#333333'" @input="setColor($event.target.value)" title="文字颜色" />
      <button class="cpx-btn cpx-btn--sm" @click="setColor('')" title="清除字色（回到默认）">✕</button>
    </div>

    <!-- ===== 粗斜下删 ===== -->
    <div class="cpx-row">
      <span class="cpx-k">样式</span>
      <div class="cpx-faces">
        <button class="cpx-face" :class="{ on: face.bold }" @click="toggleFace('bold')" title="整块加粗"><b>B</b></button>
        <button class="cpx-face" :class="{ on: face.italic }" @click="toggleFace('italic')" title="整块斜体"><i>I</i></button>
        <button class="cpx-face" :class="{ on: face.underline }" @click="toggleFace('underline')" title="整块下划线"><u>U</u></button>
        <button class="cpx-face" :class="{ on: face.strike }" @click="toggleFace('strike')" title="整块删除线"><s>S</s></button>
      </div>
      <div class="cpx-aligns">
        <button v-for="a in ALIGNS" :key="a.v" class="cpx-face" :class="{ on: align === a.v }" @click="setAlign(a.v)" :title="a.t">{{ a.label }}</button>
      </div>
    </div>

    <!-- ===== 行距 / 字距 ===== -->
    <div class="cpx-row">
      <span class="cpx-k">行距</span>
      <select class="cpx-sel cpx-sel--sm" :value="lineHeight" @change="setLineHeight($event.target.value)" title="行距（倍数）">
        <option value="">默认</option>
        <option value="1.2">1.2</option>
        <option value="1.4">1.4</option>
        <option value="1.5">1.5</option>
        <option value="1.6">1.6</option>
        <option value="1.8">1.8</option>
        <option value="2">2.0</option>
        <option value="2.2">2.2</option>
        <option value="2.5">2.5</option>
      </select>
      <span class="cpx-k cpx-k--tight">字距</span>
      <select class="cpx-sel cpx-sel--sm" :value="letterSpacing" @change="setLetterSpacing($event.target.value)" title="字间距">
        <option value="">默认</option>
        <option value="0px">0</option>
        <option value="1px">1</option>
        <option value="2px">2</option>
        <option value="3px">3</option>
        <option value="4px">4</option>
        <option value="-1px">-1</option>
      </select>
      <button class="cpx-face" :class="{ on: !!(textIndent && textIndent !== '0px') }" @click="toggleIndent" title="首行缩进 2 字">首行缩进</button>
    </div>

    <!-- ===== 图片（块里有图才出现） ===== -->
    <template v-if="hasImg">
      <div class="cpx-div"><span>图片</span></div>
      <div class="cpx-row">
        <span class="cpx-k">适应</span>
        <select class="cpx-sel" :value="img.fit" @change="patchImg({ fit: $event.target.value })" title="图片在框里的填充方式">
          <option value="fill">拉伸（默认）</option>
          <option value="cover">裁切填满</option>
          <option value="contain">完整显示</option>
        </select>
        <span class="cpx-k cpx-k--tight">焦点</span>
        <select class="cpx-sel cpx-sel--sm" :value="img.position" @change="patchImg({ position: $event.target.value })" title="裁切时的对齐焦点">
          <option value="50% 50%">居中</option>
          <option value="50% 0%">上</option>
          <option value="50% 100%">下</option>
          <option value="0% 50%">左</option>
          <option value="100% 50%">右</option>
        </select>
      </div>
      <div class="cpx-row">
        <span class="cpx-k">圆角</span>
        <input class="cpx-num cpx-num--sm" type="number" min="0" max="200" :value="img.radius" @change="patchImg({ radius: $event.target.value })" />
        <span class="cpx-unit">px</span>
        <span class="cpx-k cpx-k--tight">对齐</span>
        <div class="cpx-aligns">
          <button v-for="a in ['left','center','right']" :key="a" class="cpx-face" :class="{ on: imgAlign === a }" @click="patchImg({ align: a })">{{ a === 'left' ? '≡ 左' : a === 'center' ? '≡ 中' : '≡ 右' }}</button>
        </div>
      </div>
      <div class="cpx-row">
        <span class="cpx-k">说明</span>
        <input class="cpx-txt" type="text" :value="img.alt" placeholder="图片说明（无障碍 / 导出 alt）" @change="patchImg({ alt: $event.target.value })" />
        <button class="cpx-btn cpx-btn--sm" @click="openImgEditor" title="打开图片编辑器（裁剪/涂抹）">✎ 编辑</button>
      </div>
    </template>

    <!-- ===== 底部：更多文字属性 / 清除 ===== -->
    <div class="cpx-foot">
      <button class="cpx-link" @click="openFormat">更多文字属性…</button>
      <button class="cpx-link cpx-link--danger" @click="clearTextStyle">清除文字样式</button>
    </div>
  </div>
</template>

<script setup>
/**
 * 属性面板「内容」组：整块文字属性 + 图片属性。
 *
 * 关键约束（改之前先读）：
 *  · **绝不重建 DOM**：编辑态下只改 `style` 属性 → 光标/选区/输入法状态全部保住。
 *  · **绝不动结构**：非编辑态走 `patchBlockText` 字符串变换，不 DOMParser round-trip。
 *  · 每次改动都 pushUndo（一步一撤），连续拖动用 coalesceKey 合并。
 */
import { computed, ref, watch, nextTick, onBeforeUnmount } from 'vue'
import { useMessage } from 'naive-ui'
import { useEditorStore } from '../stores/editor'
import { FONTS } from './fonts.js'
import { log } from '../utils/opLog.js'
import {
  patchBlockText, patchFirstImg, readImgState, readBaseFontSize, readTextColor, readAlign,
  mapLiveDomStyles, cssTextColor, cssFontSize, cssFontFamily, cssAlign,
  cssLineHeight, cssLetterSpacing, cssTextIndent, cssTextFace, readCss,
} from '../utils/blockStyleEdit.js'
import { isBlockEditing, restoreBlockSelection, inlineApplyStyle } from '../utils/inlineEdit.js'

defineProps({})
const emit = defineEmits(['open-format', 'edit-image'])

const store = useEditorStore()
const message = useMessage()

const SIZE_PRESETS = [12, 14, 15, 16, 18, 20, 24, 28, 32]
const ALIGNS = [
  { v: 'left', label: '≡ 左', t: '左对齐' },
  { v: 'center', label: '≡ 中', t: '居中' },
  { v: 'right', label: '≡ 右', t: '右对齐' },
  { v: 'justify', label: '≡ 两', t: '两端对齐' },
]

// ===== 当前积木 =====
const blockData = computed(() => {
  // 依赖 boxRevision 让 box 变更后也重算
  void store.boxRevision
  return store.getActiveSectionData ? store.getActiveSectionData() : null
})
const hasBlock = computed(() => !!blockData.value)
const html = computed(() => (blockData.value && typeof blockData.value.html === 'string') ? blockData.value.html : '')

// ===== 文本选区模式（有选区时只改选中的字） =====
const selMode = ref(false)
const editing = computed(() => store.blockEditing || isBlockEditing())
function refreshSelMode() {
  if (!editing.value) { selMode.value = false; return }
  try {
    const sel = window.getSelection()
    selMode.value = !!(sel && sel.rangeCount && !sel.isCollapsed && sel.toString().trim())
  } catch { selMode.value = false }
}

// ===== 回填 =====
const fontSize = ref(15)
const fontFamily = ref('')
const textColor = ref('')
const align = ref('')
const lineHeight = ref('')
const letterSpacing = ref('')
const textIndent = ref('')
const face = ref({ bold: false, italic: false, underline: false, strike: false })
const img = ref({ has: false, fit: 'fill', position: '50% 50%', radius: 0, width: '100%', alt: '', src: '' })
const imgAlign = ref('center')
/** 块里有没有图（决定「图片」段是否出现） */
const hasImg = computed(() => !!img.value.has)

function loadState() {
  const h = html.value
  fontSize.value = readBaseFontSize(h, 15)
  textColor.value = readTextColor(h).slice(0, 7)
  align.value = readAlign(h)
  const st = readImgState(h)
  img.value = st
  // 图片对齐：从 margin 推断
  if (/margin-left\s*:\s*auto[^;]*;[^;]*margin-right\s*:\s*auto/i.test(h)) imgAlign.value = 'center'
  else if (/margin-right\s*:\s*auto/i.test(h)) imgAlign.value = 'left'
  else if (/margin-left\s*:\s*auto/i.test(h)) imgAlign.value = 'right'
  else imgAlign.value = ''
  // 字体 / 行距 / 字距 / 缩进：编辑态从 DOM 读（更准），否则从 html 读
  const el = editRoot()
  if (el) {
    const first = el.querySelector('p, div, h1, h2, h3, span') || el
    const cs = getComputedStyle(first)
    fontFamily.value = pickFont(cs.fontFamily)
    lineHeight.value = normLh(cs.lineHeight, cs.fontSize)
    letterSpacing.value = (cs.letterSpacing && cs.letterSpacing !== 'normal') ? cs.letterSpacing : ''
    textIndent.value = (cs.textIndent && cs.textIndent !== '0px') ? cs.textIndent : ''
    face.value = {
      bold: Number(cs.fontWeight) >= 600,
      italic: cs.fontStyle === 'italic',
      underline: /underline/.test(cs.textDecorationLine || cs.textDecoration || ''),
      strike: /line-through/.test(cs.textDecorationLine || cs.textDecoration || ''),
    }
  } else {
    fontFamily.value = pickFont(/font-family\s*:\s*([^;]+)/i.exec(h)?.[1] || '')
    lineHeight.value = /line-height\s*:\s*([\d.]+)/i.exec(h)?.[1] || ''
    letterSpacing.value = /letter-spacing\s*:\s*([-\d.]+px)/i.exec(h)?.[1] || ''
    textIndent.value = /text-indent\s*:\s*([^;]+)/i.exec(h)?.[1]?.trim() || ''
    face.value = {
      bold: /font-weight\s*:\s*(bold|[6-9]00)/i.test(h),
      italic: /font-style\s*:\s*italic/i.test(h),
      underline: /text-decoration[^;]*underline/i.test(h),
      strike: /text-decoration[^;]*line-through/i.test(h),
    }
  }
}

/** 字体名归一：把 computed 的 `"微软雅黑", sans-serif` 收成 FONTS 里的 value */
function pickFont(raw) {
  const name = String(raw || '').replace(/['"]/g, '').split(',')[0].trim()
  if (!name) return ''
  const hit = FONTS.find((f) => f.value.replace(/['"]/g, '').split(',')[0].trim() === name)
  return hit ? hit.value : ''
}
function normLh(lh, fs) {
  if (!lh || lh === 'normal') return ''
  if (/px$/.test(lh)) {
    const n = parseFloat(lh) / (parseFloat(fs) || 15)
    return String(Math.round(n * 10) / 10)
  }
  return String(parseFloat(lh) || '')
}

/** 编辑态根节点（.sg-edit）；不在编辑态返回 null */
function editRoot() {
  const dom = store.activeSectionDom
  if (!dom || !document.body.contains(dom)) return null
  return dom.querySelector('.sg-edit') || null
}

watch([() => store.boxRevision, () => store.activeSectionPath, () => store.activeSectionPos, () => store.blockEditing], () => {
  nextTick(loadState)
}, { immediate: true })
watch(() => html.value, () => nextTick(loadState))

// 编辑态里打字 → 选区变化 → 刷新"选区模式"。
// 具名 handler + 卸载移除：这个组件随"选中/取消选中积木"反复挂载，
// 以前每次挂载都加一个匿名监听、永不移除 —— 监听器越积越多，
// 而且闭包锁着旧实例，选中态会莫名其妙地串。
const onSelChange = () => { if (editing.value) refreshSelMode() }
if (typeof document !== 'undefined') {
  document.addEventListener('selectionchange', onSelChange)
  onBeforeUnmount(() => document.removeEventListener('selectionchange', onSelChange))
}

// ===== 写入（两条路径） =====
/**
 * 应用一次文字改动。
 * @param {object} patch  交给 patchBlockText 的补丁
 * @param {object} [opts] { live: (css)=>css } 活 DOM 用的变换器（缺省时按 patch 反推）
 */
function applyText(patch, opts = {}) {
  const path = store.getActivePath ? store.getActivePath() : null
  if (!path) { message.warning('请先选中一个积木'); return }

  // ① 有文本选区 → 只改选中的字（编辑态专用）
  if (selMode.value && editing.value) {
    const css = opts.live ? opts.live('') : ''
    if (css) { inlineApplyStyle(css); loadState(); return }
  }

  // ② 编辑态：直接改活 DOM 的 style 属性（不重建节点 → 光标不丢）
  const root = editRoot()
  if (root && opts.live) {
    const n = mapLiveDomStyles(root, opts.live)
    syncLiveToDoc(root)
    log('PROP_TEXT_LIVE', { n, keys: Object.keys(patch).join(',') })
    loadState()
    return
  }

  // ③ 非编辑态：改 data.html（字符串变换，结构不动）
  const next = patchBlockText(html.value, patch)
  if (next === html.value) return
  store.updateBlockByPath(path, { html: next }, { coalesceKey: 'text-style' })
  if (store.reanchorSelection) store.reanchorSelection()
  log('PROP_TEXT_PATCH', { keys: Object.keys(patch).join(',') })
}

/**
 * 把编辑态活 DOM 的结果同步回 data.html。
 * ⚠️ 只在这一处做，且**只在点了面板控件时**触发（不是 oninput 路径）——
 *    这条链路不会 dispatch 到 PM 的选择变化（ContentView 是黑盒），光标不受影响。
 */
function syncLiveToDoc(root) {
  const path = store.getActivePath ? store.getActivePath() : null
  if (!path || !root) return
  store.updateBlockByPath(path, { html: root.innerHTML }, { coalesceKey: 'text-style' })
}

function setFontSize(v) {
  const n = Math.round(Number(v))
  if (!isFinite(n) || n <= 0) return
  const prev = Number(fontSize.value) || 15
  fontSize.value = n
  if (selMode.value && editing.value) {
    restoreBlockSelection()
    inlineApplyStyle(`font-size:${n}px`)
    return
  }
  // 整块：**按比例**缩放，保住标题与正文的层级差（用户期望"整体变大"，不是"全部一样大"）。
  // ⚠️ 编辑态（.sg-edit 挂着）必须走 DOM 版等比：直接在活 DOM 上写绝对 px 会把
  //    标题/正文一起拍平成同一个字号（22px 标题和 15px 正文都变 20px，实测踩过）。
  const root = editRoot()
  if (root) {
    const k = n / prev
    const cnt = scaleFontInDom(root, k)
    syncLiveToDoc(root)
    log('PROP_FONT_SCALE_DOM', { from: prev, to: n, k: Math.round(k * 1000) / 1000, cnt })
    loadState()
    return
  }
  const base = readBaseFontSize(html.value, 0) || prev || 15
  applyText({ scale: n / base }, { live: cssFontSize(n) })
}

/**
 * 活 DOM 里按比例缩放字号（等比，保住层级）。
 * ⚠️ 必须先**全部读出**再统一写：边读边写会让子元素读到父元素已经放大的继承值 → 乘两次。
 */
function scaleFontInDom(root, factor) {
  if (!root || !isFinite(factor) || factor <= 0 || factor === 1) return 0
  const SEL = 'p,div,h1,h2,h3,h4,h5,h6,li,blockquote,section,span,td,th,a,strong,em,b,i'
  const nodes = [...root.querySelectorAll(SEL)].filter((el) => {
    if (el.closest('svg')) return false
    return (el.textContent || '').trim().length > 0
  })
  const plan = nodes.map((el) => ({ el, px: parseFloat(getComputedStyle(el).fontSize) || 0 }))
  let n = 0
  plan.forEach(({ el, px }) => {
    if (!px) return
    el.style.fontSize = `${Math.round(px * factor * 10) / 10}px`
    n++
  })
  return n
}
function bumpSize(d) { setFontSize((Number(fontSize.value) || 15) + d) }

function setFamily(v) {
  fontFamily.value = v
  applyText({ family: v }, { live: cssFontFamily(v) })
}
function setColor(v) {
  textColor.value = v
  if (!v) {
    applyText({ color: '' }, { live: cssTextColor('inherit', false) })
    return
  }
  applyText({ color: v }, { live: cssTextColor(v, true) })
}
function setAlign(v) {
  align.value = v
  applyText({ align: v }, { live: cssAlign(v) })
}
function setLineHeight(v) {
  lineHeight.value = v
  applyText({ lineHeight: v }, { live: cssLineHeight(v) })
}
function setLetterSpacing(v) {
  letterSpacing.value = v
  applyText({ letterSpacing: v }, { live: cssLetterSpacing(v) })
}
function toggleIndent() {
  const on = !!(textIndent.value && textIndent.value !== '0px')
  textIndent.value = on ? '' : '2em'
  applyText({ textIndent: on ? '' : '2em' }, { live: cssTextIndent(on ? '' : '2em') })
}
function toggleFace(key) {
  const next = { ...face.value, [key]: !face.value[key] }
  face.value = next
  applyText({ [key]: next[key] }, { live: cssTextFace({ [key]: next[key] }) })
}

/** 清除文字样式：只清"文字相关"的，不动尺寸/边距/背景 */
function clearTextStyle() {
  const path = store.getActivePath()
  if (!path) return
  const next = patchBlockText(html.value, {
    family: '', color: '', align: '', lineHeight: '', letterSpacing: '', textIndent: '',
    bold: false, italic: false, underline: false, strike: false,
  })
  const cleaned = next.replace(/font-size\s*:\s*[\d.]+px;?/gi, '')
  store.updateBlockByPath(path, { html: cleaned })
  if (store.reanchorSelection) store.reanchorSelection()
  nextTick(loadState)
  message.success('已清除文字样式')
  log('PROP_TEXT_CLEAR', {})
}

// ===== 图片 =====
function patchImg(patch) {
  const path = store.getActivePath()
  if (!path) return
  const next = patchFirstImg(html.value, patch)
  if (next === html.value) return
  store.updateBlockByPath(path, { html: next })
  if (store.reanchorSelection) store.reanchorSelection()
  nextTick(loadState)
  log('PROP_IMG_PATCH', { keys: Object.keys(patch).join(',') })
}

function openImgEditor() {
  emit('edit-image', img.value.src)
}
function openFormat() {
  emit('open-format')
}
function clearSel() {
  try { window.getSelection().removeAllRanges() } catch {}
  selMode.value = false
}
</script>

<style scoped>
.cpx { display: flex; flex-direction: column; gap: 6px; padding: 2px 10px 10px; font-size: 12px; color: #333; }
.cpx-row { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.cpx-k { color: #888; font-size: 11px; flex: none; width: 30px; }
.cpx-k--tight { width: auto; margin-left: 2px; }
.cpx-unit { color: #aaa; font-size: 11px; }
.cpx-num {
  width: 54px; height: 24px; padding: 0 4px; font-size: 12px; text-align: center;
  border: 1px solid #dfe4ea; border-radius: 5px; background: #fff; color: #333; outline: none;
}
.cpx-num:focus { border-color: #1a73e8; }
.cpx-num--sm { width: 46px; }
.cpx-step { display: flex; align-items: center; gap: 2px; }
.cpx-btn {
  height: 24px; min-width: 22px; padding: 0 5px; font-size: 12px; line-height: 1;
  border: 1px solid #dfe4ea; border-radius: 5px; background: #fff; color: #555; cursor: pointer;
}
.cpx-btn:hover { background: #e8f0fe; border-color: #bcd4fb; color: #1a73e8; }
.cpx-btn--sm { min-width: 20px; padding: 0 4px; }
.cpx-quick { display: flex; gap: 2px; flex-wrap: wrap; }
.cpx-chip {
  height: 22px; min-width: 24px; padding: 0 5px; font-size: 11px; line-height: 1;
  border: 1px solid #e6e9ee; border-radius: 11px; background: #fafbfc; color: #666; cursor: pointer;
}
.cpx-chip:hover { border-color: #bcd4fb; color: #1a73e8; }
.cpx-chip.on { background: #1a73e8; border-color: #1a73e8; color: #fff; }
.cpx-sel {
  flex: 1; min-width: 0; height: 24px; padding: 0 4px; font-size: 12px;
  border: 1px solid #dfe4ea; border-radius: 5px; background: #fff; color: #333; outline: none;
}
.cpx-sel--sm { flex: none; width: 62px; }
.cpx-color {
  width: 30px; height: 24px; padding: 0; border: 1px solid #dfe4ea; border-radius: 5px;
  background: #fff; cursor: pointer;
}
.cpx-faces, .cpx-aligns { display: flex; gap: 2px; }
.cpx-face {
  height: 24px; min-width: 26px; padding: 0 6px; font-size: 12px; line-height: 1;
  border: 1px solid #e6e9ee; border-radius: 5px; background: #fff; color: #555; cursor: pointer;
}
.cpx-face:hover { background: #f0f5ff; border-color: #bcd4fb; color: #1a73e8; }
.cpx-face.on { background: #1a73e8; border-color: #1a73e8; color: #fff; }
.cpx-txt {
  flex: 1; min-width: 0; height: 24px; padding: 0 6px; font-size: 12px;
  border: 1px solid #dfe4ea; border-radius: 5px; background: #fff; color: #333; outline: none;
}
.cpx-txt:focus { border-color: #1a73e8; }
.cpx-div {
  display: flex; align-items: center; gap: 6px; margin: 4px 0 0;
  font-size: 11px; color: #999; font-weight: 600;
}
.cpx-div::after { content: ''; flex: 1; height: 1px; background: #eef1f5; }
.cpx-sel-tip {
  padding: 5px 8px; margin-bottom: 2px; font-size: 11px; line-height: 1.6;
  background: #eef4ff; border: 1px solid #d6e4ff; border-radius: 6px; color: #2456a6;
}
.cpx-foot { display: flex; gap: 10px; align-items: center; margin-top: 2px; }
.cpx-link {
  background: none; border: none; padding: 0; font-size: 11px; color: #1a73e8;
  cursor: pointer; text-decoration: underline; text-underline-offset: 2px;
}
.cpx-link--danger { color: #d93025; }
</style>