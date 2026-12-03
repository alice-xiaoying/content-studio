<template>
  <!-- 内嵌模式（右侧属性栏）：直接显示内容；弹窗模式：overlay + 标题栏 -->
  <div v-if="inline || visible" :class="inline ? 'fp-inline' : 'format-panel-overlay'" @mousedown.self="!inline && close()">
    <div :class="inline ? 'fp-inline-body' : 'format-panel'" @mousedown.stop>
      <div v-if="!inline" class="fp-header">
        <span class="fp-title">📝 格式编辑</span>
        <button class="fp-close" @click="close">✕</button>
      </div>
      <div v-else class="fp-inline-head">📝 文字格式</div>

      <!-- ====== 字体 ====== -->
      <div class="fp-section">
        <div class="fp-section-title">字体</div>
        <div class="fp-row">
          <div class="fp-field" style="flex:1;">
            <label>字体</label>
            <select v-model="fontFamily" @change="setFontFamily" class="fp-select">
              <option v-for="o in FONT_OPTIONS" :key="o[0]" :value="o[0]">{{ o[1] }}</option>
            </select>
          </div>
          <div class="fp-field" style="width:60px;">
            <label>字号</label>
            <select v-model="fontSize" @change="setFontSize" class="fp-select fp-size">
              <option value="">默认</option>
              <option value="12px">12</option>
              <option value="13px">13</option>
              <option value="14px">14</option>
              <option value="15px">15</option>
              <option value="16px">16</option>
              <option value="18px">18</option>
              <option value="20px">20</option>
              <option value="22px">22</option>
              <option value="24px">24</option>
              <option value="28px">28</option>
              <option value="32px">32</option>
              <option value="36px">36</option>
            </select>
          </div>
        </div>

        <div class="fp-row">
          <div class="fp-field" style="flex:1;">
            <label>文字颜色</label>
            <div class="fp-color-row">
              <input type="color" v-model="textColor" @input="setTextColor" class="fp-color-picker" />
              <button class="fp-clear-btn" @click="clearTextColor" title="清除颜色">✕</button>
            </div>
          </div>
          <div class="fp-field" style="flex:1;">
            <label>文字底色</label>
            <div class="fp-color-row">
              <input type="color" v-model="textBgColor" @input="setTextBgColor" class="fp-color-picker" />
              <button class="fp-clear-btn" @click="clearTextBgColor" title="无底色（彻底移除）">✕</button>
            </div>
            <!-- 第 46 批：补 Alpha 通道。0% = 完全透明、100% = 不透明；
                 旧文档存的是 #rrggbb，读进来自动当 100%，无需迁移。 -->
            <div class="fp-color-row" style="margin-top:4px;align-items:center;gap:4px;">
              <span style="font-size:10px;color:#999;white-space:nowrap;">透明</span>
              <input type="range" min="0" max="100" step="1" v-model.number="textBgAlpha"
                     @input="setTextBgColor" style="flex:1;min-width:0;height:16px;"
                     title="底色不透明度（0% = 全透明）" />
              <span style="font-size:10px;color:#888;min-width:30px;text-align:right;">{{ textBgAlpha }}%</span>
            </div>
          </div>
        </div>
      </div>

      <!-- ====== 样式按钮 ====== -->
      <div class="fp-section">
        <div class="fp-section-title">样式</div>
        <div class="fp-btn-row">
          <button class="fp-style-btn" :class="{active: isBold}" @click="toggleBold" title="加粗 Ctrl+B"><b>B</b></button>
          <button class="fp-style-btn" :class="{active: isItalic}" @click="toggleItalic" title="斜体 Ctrl+I"><i>I</i></button>
          <button class="fp-style-btn" :class="{active: isUnderline}" @click="toggleUnderline" title="下划线 Ctrl+U"><u>U</u></button>
          <button class="fp-style-btn" :class="{active: isStrike}" @click="toggleStrike" title="删除线"><s>S</s></button>
          <button class="fp-style-btn" :class="{active: isSub}" @click="toggleSubscript" title="下标">x₂</button>
          <button class="fp-style-btn" :class="{active: isSuper}" @click="toggleSuperscript" title="上标">x²</button>
          <button class="fp-style-btn" :class="{active: isCode}" @click="toggleCode" title="行内代码">&lt;/&gt;</button>
        </div>
      </div>

      <!-- ====== 对齐 ====== -->
      <div class="fp-section">
        <div class="fp-section-title">对齐</div>
        <div class="fp-btn-row">
          <button class="fp-style-btn" :class="{active: align === 'left'}" @click="setAlign('left')" title="左对齐">≡ 左</button>
          <button class="fp-style-btn" :class="{active: align === 'center'}" @click="setAlign('center')" title="居中">≡ 中</button>
          <button class="fp-style-btn" :class="{active: align === 'right'}" @click="setAlign('right')" title="右对齐">≡ 右</button>
          <button class="fp-style-btn" :class="{active: align === 'justify'}" @click="setAlign('justify')" title="两端对齐">≡ 两</button>
        </div>
      </div>

      <!-- ====== 间距 ====== -->
      <div class="fp-section">
        <div class="fp-section-title">间距</div>
        <div style="font-size:11px;color:#8a8a8a;line-height:1.5;margin:-2px 0 6px;">作用于<b>积木内部的内容</b>（行距 / 段距 / 缩进）；要调<b>框本身</b>的位置与四边距，请用「尺寸」面板</div>
        <div class="fp-row">
          <div class="fp-field" style="flex:1;">
            <label>行距</label>
            <select v-model="lineHeight" @change="setLineHeight" class="fp-select">
              <option value="">默认</option>
              <option value="1">1.0</option>
              <option value="1.2">1.2</option>
              <option value="1.5">1.5</option>
              <option value="1.8">1.8</option>
              <option value="2">2.0</option>
              <option value="2.5">2.5</option>
              <option value="3">3.0</option>
            </select>
          </div>
          <div class="fp-field" style="flex:1;">
            <label>字间距</label>
            <select v-model="letterSpacing" @change="setLetterSpacing" class="fp-select">
              <option value="">默认</option>
              <option value="0px">0</option>
              <option value="1px">1px</option>
              <option value="2px">2px</option>
              <option value="3px">3px</option>
              <option value="4px">4px</option>
              <option value="5px">5px</option>
              <option value="-1px">-1px</option>
            </select>
          </div>
        </div>
        <div class="fp-row">
          <div class="fp-field" style="flex:1;">
            <label>段前距</label>
            <input type="number" v-model.number="paraBefore" @change="setParaSpacing" class="fp-input" min="0" placeholder="px" />
          </div>
          <div class="fp-field" style="flex:1;">
            <label>段后距</label>
            <input type="number" v-model.number="paraAfter" @change="setParaSpacing" class="fp-input" min="0" placeholder="px" />
          </div>
        </div>
      </div>

      <!-- ====== 缩进 ====== -->
      <div class="fp-section">
        <div class="fp-section-title">缩进</div>
        <div class="fp-btn-row">
          <button class="fp-style-btn" @click="indentLeft" title="减少缩进">← 减少</button>
          <button class="fp-style-btn" @click="indentRight" title="增加缩进">→ 增加</button>
          <button class="fp-style-btn" @click="toggleFirstLineIndent" :class="{active: hasFirstLineIndent}" title="首行缩进">首行缩进</button>
        </div>
      </div>

      <!-- ====== 文字特效 ====== -->
      <div class="fp-section">
        <div class="fp-section-title">文字特效</div>
        <div class="fp-row">
          <div class="fp-field" style="flex:1;">
            <label>文字阴影</label>
            <div class="fp-color-row">
              <input type="color" v-model="shadowColor" @input="setTextShadow" class="fp-color-picker" />
              <button class="fp-clear-btn" @click="clearTextShadow" title="清除阴影">✕</button>
            </div>
          </div>
          <div class="fp-field" style="width:60px;">
            <label>偏移</label>
            <input type="number" v-model.number="shadowOffset" @input="setTextShadow" class="fp-input" min="0" max="10" placeholder="px" />
          </div>
        </div>
      </div>

      <!-- ====== 清除 ====== -->
      <div class="fp-section fp-section-last">
        <div class="fp-btn-row" style="justify-content:center;">
          <button class="fp-clear-all" @click="clearAllFormatting">🧹 清除所有格式</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { applyInlineStyle, removeInlineStyle, getInlineStyle } from './StyleExtension.js'
import { inlineExec, inlineApplyStyle, inlineStripStyle, applyToBlockEl, readBlockElStyle, inlineWrapTag, restoreBlockSelection, isBlockEditing } from '../../utils/inlineEdit.js'
import { FONTS } from '../fonts.js'

const props = defineProps({
  editor: { type: Object, required: true },
  inline: { type: Boolean, default: false }, // 内嵌到右侧属性栏（非弹窗）
})

const emit = defineEmits(['close'])
const visible = defineModel('visible', { type: Boolean, default: false })

// ===== 响应式状态 =====
const fontFamily = ref('')
const fontSize = ref('')
const textColor = ref('#000000')
const textBgColor = ref('#ffff00')
const textBgAlpha = ref(100)   // 底色不透明度（%）；0 = 全透明

/**
 * 颜色值 → (6 位 hex, alpha%)。兼容三种历史形态：
 *   · #rrggbb（旧文档，绝大多数）→ alpha 100
 *   · #rrggbbaa / rgba(r,g,b,a)（本批新增）→ 拆出 alpha
 *   · transparent → alpha 0
 */
function parseBgColor(v) {
  const s = String(v || '').trim()
  if (!s || s === 'transparent') return { hex: '#ffff00', alpha: s ? 0 : 100 }
  if (/^#[0-9a-fA-F]{8}$/.test(s)) {
    return { hex: '#' + s.slice(1, 7), alpha: Math.round(parseInt(s.slice(7, 9), 16) / 255 * 100) }
  }
  const m = s.match(/^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+)\s*)?\)/i)
  if (m) {
    const hex = '#' + [m[1], m[2], m[3]].map(x => Math.max(0, Math.min(255, Number(x))).toString(16).padStart(2, '0')).join('')
    return { hex, alpha: m[4] === undefined ? 100 : Math.round(parseFloat(m[4]) * 100) }
  }
  if (/^#[0-9a-fA-F]{6}$/.test(s)) return { hex: s, alpha: 100 }
  return { hex: '#ffff00', alpha: 100 }
}
/** hex + alpha% → CSS 颜色；alpha=100 时仍输出 6 位 hex，保证旧文档 diff 最小 */
function composedBgColor() {
  const hex = /^#[0-9a-fA-F]{6}$/.test(textBgColor.value) ? textBgColor.value : '#ffff00'
  const a = Math.max(0, Math.min(100, Number(textBgAlpha.value) || 0))
  if (a >= 100) return hex
  const r = parseInt(hex.slice(1, 3), 16)
  const g = parseInt(hex.slice(3, 5), 16)
  const b = parseInt(hex.slice(5, 7), 16)
  return `rgba(${r}, ${g}, ${b}, ${(a / 100).toFixed(2)})`
}
const isBold = ref(false)
const isItalic = ref(false)
const isUnderline = ref(false)
const isStrike = ref(false)
const isSub = ref(false)
const isSuper = ref(false)
const isCode = ref(false)
const align = ref('left')
const lineHeight = ref('')
const letterSpacing = ref('')
const paraBefore = ref(0)
const paraAfter = ref(0)
const hasFirstLineIndent = ref(false)
const shadowColor = ref('#000000')
const shadowOffset = ref(2)

// ===== 更新状态 =====
// 字体下拉与积木工作台 FONTS 统一（黑体/楷体/仿宋/宋体/微软雅黑/等线/苹方/Arial）
const FONT_OPTIONS = FONTS.map(f => [f.value, f.name])
/** 读取选区所在文本的字体名（去掉引号/后缀） */
function fontNameOf(v) { return v ? v.replace(/['"]/g, '').split(',')[0].trim() : '' }
function rgbToHex(rgb) {
  const m = /rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)/.exec(rgb || '')
  if (!m) return '#000000'
  const h = n => Math.round(Number(n)).toString(16).padStart(2, '0')
  return '#' + h(m[1]) + h(m[2]) + h(m[3])
}
/** 积木内部（黑盒）：从选区 DOM 读取字体/字号/颜色/对齐/块级样式回显 */
function readBlockInlineState() {
  const sel = window.getSelection()
  if (!sel || sel.rangeCount === 0) return
  let el = sel.anchorNode
  if (el && el.nodeType === 3) el = el.parentElement
  if (!el || !el.closest) return
  const cs = getComputedStyle(el)
  // 字体：匹配 FONTS 列表（忽略引号/大小写，兼容旧数据 "'微软雅黑',sans-serif"）
  const cur = fontNameOf(cs.fontFamily)
  const hit = FONT_OPTIONS.find(o => o[0] && (fontNameOf(o[0]) === cur || fontNameOf(o[0]).includes(cur) || cur.includes(fontNameOf(o[0]))))
  fontFamily.value = hit ? hit[0] : ''
  // 字号
  fontSize.value = cs.fontSize || ''
  // 颜色
  textColor.value = rgbToHex(cs.color)
  // 对齐：取最近块级元素
  const block = el.closest('p, div, h1, h2, h3, h4, section') || el
  const ta = getComputedStyle(block).textAlign
  align.value = ta === 'center' ? 'center' : ta === 'right' ? 'right' : ta === 'justify' ? 'justify' : 'left'
  // 块级样式：行距/字间距/段前段后/首行缩进
  const lh = readBlockElStyle('line-height')
  lineHeight.value = lh ? String(parseFloat(lh)) : ''
  letterSpacing.value = readBlockElStyle('letter-spacing')
  const mt = readBlockElStyle('margin-top')
  const mb = readBlockElStyle('margin-bottom')
  paraBefore.value = mt ? parseFloat(mt) : 0
  paraAfter.value = mb ? parseFloat(mb) : 0
  hasFirstLineIndent.value = !!readBlockElStyle('text-indent')
}

function refreshState() {
  const ed = props.editor
  if (!ed || ed.isDestroyed) return

  // 积木内部：PM 状态全空，从 DOM 读
  if (isInsideBlock()) { readBlockInlineState(); return }

  isBold.value = ed.isActive('bold')
  isItalic.value = ed.isActive('italic')
  isUnderline.value = ed.isActive('underline')
  isStrike.value = ed.isActive('strike')
  isSub.value = ed.isActive('subscript')
  isSuper.value = ed.isActive('superscript')
  isCode.value = ed.isActive('code')

  align.value = ed.isActive({ textAlign: 'left' }) ? 'left'
    : ed.isActive({ textAlign: 'center' }) ? 'center'
    : ed.isActive({ textAlign: 'right' }) ? 'right'
    : ed.isActive({ textAlign: 'justify' }) ? 'justify'
    : 'left'

  // 字体属性
  const fontFamilyAttrs = ed.getAttributes('textStyle')
  fontFamily.value = fontFamilyAttrs?.fontFamily || ''

  // 字号：两条来源都要认 —— textStyle（外部 HTML 里的 font-size）和 inlineStyle（本面板写的那条）。
  // 只认 textStyle 的话，用本面板设过 24px 的正文回来仍显示"默认"，用户会以为没生效。
  const fontSizeVal = ed.isActive('textStyle') ? ed.getAttributes('textStyle') : {}
  fontSize.value = fontSizeVal?.fontSize || getInlineStyle(ed, 'font-size') || ''

  // 颜色
  const colorAttrs = ed.getAttributes('textStyle')
  textColor.value = colorAttrs?.color || '#000000'

  // 文字高亮底色：外部文字走 highlight mark，积木内部就地编辑走 raw span 的 background-color
  const hlAttrs = ed.getAttributes('highlight')
  const rawBg = hlAttrs?.color || getInlineStyle(ed, 'background-color')
  const bg = parseBgColor(rawBg)
  textBgColor.value = bg.hex
  textBgAlpha.value = bg.alpha

  // 行内样式
  lineHeight.value = getInlineStyle(ed, 'line-height') || ''
  letterSpacing.value = getInlineStyle(ed, 'letter-spacing') || ''
  // 文字阴影回显（旧实现是 `cond ? '#000000' : '#000000'` —— 两个分支一样，等于永远不回显，
  // 面板重新打开时明明有红阴影也显示黑色 2px）
  const ts = getInlineStyle(ed, 'text-shadow')
  if (ts && ts !== 'none') {
    const off = /(-?[\d.]+)px/.exec(ts)
    shadowOffset.value = off ? Math.abs(parseFloat(off[1])) : 2
    const rgb = /rgba?\(([^)]+)\)/.exec(ts)
    if (rgb) {
      const nums = rgb[1].split(',').map((x) => Number(x.trim()))
      if (nums.length >= 3 && nums.slice(0, 3).every((n) => Number.isFinite(n))) {
        shadowColor.value = '#' + nums.slice(0, 3)
          .map((n) => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, '0')).join('')
      }
    }
  } else {
    shadowOffset.value = 0   // 0 = 没有阴影（面板里 0 就是"关"）
  }

  // 检测首行缩进
  const textIndent = getInlineStyle(ed, 'text-indent')
  hasFirstLineIndent.value = !!textIndent
}

/** 当前是否在积木内部编辑（contenteditable 黑盒，PM 命令无效 → 直接 DOM 操作）
 * 用 SectionNodeView 维护的标志判断（不依赖 activeElement：点面板控件时焦点已被抢走）
 */
function isInsideBlock() {
  return isBlockEditing()
}
/** 给当前选区包裹内联样式 span（积木内部编辑用；先恢复选区再包，否则点面板后选区丢失） */
function applyInlineToSelection(styleCss) {
  inlineApplyStyle(styleCss)
}

function setFontFamily() {
  // 积木内部：直接给选区包裹 font-family span
  if (isInsideBlock()) {
    // ⚠️ 不能 `execCommand('removeFormat')`：那会把选区的粗体/斜体/颜色/底色**一起**清掉。
    // 用户只是把字体改回"默认"，结果整段格式全没了（第 57 批 F2）。
    if (!fontFamily.value) { inlineStripStyle('font-family'); return }
    applyInlineToSelection(`font-family: ${fontFamily.value}`)
    return
  }
  if (!fontFamily.value) {
    props.editor.chain().focus().unsetFontFamily().run()
  } else {
    props.editor.chain().focus().setFontFamily(fontFamily.value).run()
  }
}

function setFontSize() {
  // 积木内部：直接给选区包裹 font-size span
  if (isInsideBlock()) {
    // 同 setFontFamily：清字号只剥 font-size 这一条，别用 removeFormat 把整段格式连坐
    if (!fontSize.value) { inlineStripStyle('font-size'); return }
    applyInlineToSelection(`font-size: ${fontSize.value}`)
    return
  }
  if (!fontSize.value) {
    removeInlineStyle(props.editor, 'font-size')
    props.editor.chain().focus().unsetMark('textStyle').run()
  } else {
    // ⚠️ 不能 `setMark('textStyle', { fontSize })`：@tiptap/extension-text-style 的
    // addAttributes 里**没有 fontSize**，多传的属性会被静默丢掉 → 面板上选了 24，正文纹丝不动
    // （用户 2026-11-03「正文里的文字不能调字号」实测就卡在这）。
    // 走项目自己的 inlineStyle mark（行距/字距/缩进都是它），renderHTML 直接吐 style。
    applyInlineStyle(props.editor, `font-size:${fontSize.value}`)
  }
}

function setTextColor() {
  // 积木内部：execCommand foreColor
  if (isInsideBlock()) { inlineExec('foreColor', textColor.value); return }
  props.editor.chain().focus().setColor(textColor.value).run()
}

function clearTextColor() {
  // 积木内部：移除格式
  if (isInsideBlock()) { inlineExec('removeFormat'); return }
  props.editor.chain().focus().unsetColor().run()
  textColor.value = '#000000'
}

function setTextBgColor() {
  const color = composedBgColor()
  // 积木内部：span 包背景色（走 raw HTML，rgba 能原样存进 section.html）
  if (isInsideBlock()) { inlineApplyStyle(`background-color:${color}`); return }
  // 外部文字：highlight mark 的 color 属性会写进 data-color，rgba 可无损 round-trip
  props.editor.chain().focus().toggleHighlight({ color }).run()
}

function clearTextBgColor() {
  // 积木内部：旧实现又调 hiliteColor 又包一层 transparent span，
  // 老的颜色在更外层/更内层照样生效 → "一旦有颜色就没法变透明"。
  // 现在直接从选区里相交的元素上把 background-color 属性摘掉，并拆掉空 span。
  if (isInsideBlock()) {
    inlineStripStyle('background-color')
  } else {
    props.editor.chain().focus().unsetHighlight().run()
  }
  textBgAlpha.value = 100
}

// ===== 样式按钮（积木内部：execCommand；PM：chain 命令） =====
function toggleBold() {
  if (isInsideBlock()) { inlineExec('bold'); return }
  props.editor.chain().focus().toggleBold().run()
}
function toggleItalic() {
  if (isInsideBlock()) { inlineExec('italic'); return }
  props.editor.chain().focus().toggleItalic().run()
}
function toggleUnderline() {
  if (isInsideBlock()) { inlineExec('underline'); return }
  props.editor.chain().focus().toggleUnderline().run()
}
function toggleStrike() {
  if (isInsideBlock()) { inlineExec('strikeThrough'); return }
  props.editor.chain().focus().toggleStrike().run()
}
function toggleSubscript() {
  if (isInsideBlock()) { inlineExec('subscript'); return }
  props.editor.chain().focus().toggleSubscript().run()
}
function toggleSuperscript() {
  if (isInsideBlock()) { inlineExec('superscript'); return }
  props.editor.chain().focus().toggleSuperscript().run()
}
function toggleCode() {
  if (isInsideBlock()) { inlineWrapTag('code'); return }
  props.editor.chain().focus().toggleCode().run()
}

// ===== 对齐 =====
function setAlign(val) {
  // 积木内部：原生 justify 命令
  if (isInsideBlock()) {
    const cmd = { left: 'justifyLeft', center: 'justifyCenter', right: 'justifyRight', justify: 'justifyFull' }[val]
    if (cmd) inlineExec(cmd)
    align.value = val
    return
  }
  if (align.value === val && val !== 'left') {
    props.editor.chain().focus().setTextAlign('left').run()
    align.value = 'left'
  } else {
    props.editor.chain().focus().setTextAlign(val).run()
    align.value = val
  }
}

// ===== 间距（积木内部：行距/段距必须作用在块级元素上，span 无效） =====
function setLineHeight() {
  if (isInsideBlock()) {
    if (!lineHeight.value) { removeBlockProp('line-height'); return }
    applyToBlockEl(`line-height:${lineHeight.value}`)
    return
  }
  if (!lineHeight.value) {
    removeInlineStyle(props.editor, 'line-height')
  } else {
    applyInlineStyle(props.editor, `line-height:${lineHeight.value}`)
  }
}

function setLetterSpacing() {
  if (isInsideBlock()) {
    if (!letterSpacing.value) { inlineApplyStyle('letter-spacing:normal'); return }
    inlineApplyStyle(`letter-spacing:${letterSpacing.value}`)
    return
  }
  if (!letterSpacing.value) {
    removeInlineStyle(props.editor, 'letter-spacing')
  } else {
    applyInlineStyle(props.editor, `letter-spacing:${letterSpacing.value}`)
  }
}

function setParaSpacing() {
  const before = paraBefore.value ? `${paraBefore.value}px` : '0'
  const after = paraAfter.value ? `${paraAfter.value}px` : '0'
  if (isInsideBlock()) {
    if (!paraBefore.value && !paraAfter.value) {
      applyToBlockEl('margin-top:0;margin-bottom:0')
    } else {
      applyToBlockEl(`margin-top:${before};margin-bottom:${after}`)
    }
    return
  }
  if (!paraBefore.value && !paraAfter.value) {
    removeInlineStyle(props.editor, 'margin-top')
    removeInlineStyle(props.editor, 'margin-bottom')
  } else {
    applyInlineStyle(props.editor, `margin-top:${before};margin-bottom:${after}`)
  }
}

/** 积木内部：移除块级元素的某个 CSS 属性 */
function removeBlockProp(prop) {
  restoreBlockSelection()
  const sel = window.getSelection()
  if (!sel || sel.rangeCount === 0) return
  let el = sel.anchorNode
  if (el && el.nodeType === 3) el = el.parentElement
  if (!el || !el.closest) return
  const block = el.closest('p, div, h1, h2, h3, h4, li, blockquote, section')
  if (!block) return
  const st = (block.getAttribute('style') || '').split(';').map(s => s.trim()).filter(Boolean)
  const kept = st.filter(p => p.split(':')[0].trim() !== prop)
  if (kept.length) block.setAttribute('style', kept.join(';'))
  else block.removeAttribute('style')
}

// ===== 缩进（积木内部：作用在块级元素） =====
function indentLeft() {
  if (isInsideBlock()) {
    const current = readBlockElStyle('margin-left')
    const val = current ? parseInt(current) - 20 : 0
    if (val <= 0) removeBlockProp('margin-left')
    else applyToBlockEl(`margin-left:${val}px`)
    return
  }
  props.editor.chain().focus().liftListItem('listItem').run()
  // 减少缩进：取当前 margin-left 减 20px
  const current = getInlineStyle(props.editor, 'margin-left')
  const val = current ? parseInt(current) - 20 : 0
  if (val <= 0) {
    removeInlineStyle(props.editor, 'margin-left')
  } else {
    applyInlineStyle(props.editor, `margin-left:${val}px`)
  }
}

function indentRight() {
  if (isInsideBlock()) {
    const current = readBlockElStyle('margin-left')
    const val = current ? parseInt(current) + 20 : 20
    applyToBlockEl(`margin-left:${val}px`)
    return
  }
  const current = getInlineStyle(props.editor, 'margin-left')
  const val = current ? parseInt(current) + 20 : 20
  applyInlineStyle(props.editor, `margin-left:${val}px`)
}

function toggleFirstLineIndent() {
  if (isInsideBlock()) {
    if (hasFirstLineIndent.value) {
      removeBlockProp('text-indent')
      hasFirstLineIndent.value = false
    } else {
      applyToBlockEl('text-indent:2em')
      hasFirstLineIndent.value = true
    }
    return
  }
  if (hasFirstLineIndent.value) {
    removeInlineStyle(props.editor, 'text-indent')
    hasFirstLineIndent.value = false
  } else {
    applyInlineStyle(props.editor, 'text-indent:2em')
    hasFirstLineIndent.value = true
  }
}

// ===== 阴影（积木内部：span 包 text-shadow / text-shadow:none 中和） =====
function setTextShadow() {
  if (isInsideBlock()) {
    if (shadowOffset.value <= 0) { clearTextShadow(); return }
    const r = parseInt(shadowColor.value.slice(1, 3), 16)
    const g = parseInt(shadowColor.value.slice(3, 5), 16)
    const b = parseInt(shadowColor.value.slice(5, 7), 16)
    inlineApplyStyle(`text-shadow:${shadowOffset.value}px ${shadowOffset.value}px ${shadowOffset.value * 0.5}px rgba(${r},${g},${b},0.5)`)
    return
  }
  if (shadowOffset.value <= 0) {
    clearTextShadow()
    return
  }
  const r = parseInt(shadowColor.value.slice(1, 3), 16)
  const g = parseInt(shadowColor.value.slice(3, 5), 16)
  const b = parseInt(shadowColor.value.slice(5, 7), 16)
  applyInlineStyle(props.editor, `text-shadow:${shadowOffset.value}px ${shadowOffset.value}px ${shadowOffset.value * 0.5}px rgba(${r},${g},${b},0.5)`)
}

function clearTextShadow() {
  if (isInsideBlock()) { inlineApplyStyle('text-shadow:none'); return }
  removeInlineStyle(props.editor, 'text-shadow')
}

// ===== 清除所有格式 =====
function clearAllFormatting() {
  if (isInsideBlock()) {
    inlineExec('removeFormat')
    removeBlockProp('margin-top')
    removeBlockProp('margin-bottom')
    removeBlockProp('text-indent')
    removeBlockProp('margin-left')
    fontFamily.value = ''
    fontSize.value = ''
    lineHeight.value = ''
    letterSpacing.value = ''
    hasFirstLineIndent.value = false
    return
  }
  props.editor.chain().focus().clearNodes().unsetAllMarks().run()
  removeInlineStyle(props.editor, 'line-height')
  removeInlineStyle(props.editor, 'letter-spacing')
  removeInlineStyle(props.editor, 'text-shadow')
  removeInlineStyle(props.editor, 'text-indent')
  removeInlineStyle(props.editor, 'margin-left')
  removeInlineStyle(props.editor, 'margin-top')
  removeInlineStyle(props.editor, 'margin-bottom')
  fontFamily.value = ''
  fontSize.value = ''
  lineHeight.value = ''
  letterSpacing.value = ''
  hasFirstLineIndent.value = false
}

// ===== 事件 =====
let updateHandler = null
let selChangeHandler = null

onMounted(() => {
  if (props.editor) {
    updateHandler = () => refreshState()
    props.editor.on('selectionUpdate', updateHandler)
    props.editor.on('transaction', updateHandler)
  }
  // 积木内部（黑盒）选区变化：PM 不触发，监听 document selectionchange
  selChangeHandler = () => { if (isInsideBlock()) refreshState() }
  document.addEventListener('selectionchange', selChangeHandler)
})

onBeforeUnmount(() => {
  if (props.editor && updateHandler) {
    props.editor.off('selectionUpdate', updateHandler)
    props.editor.off('transaction', updateHandler)
  }
  if (selChangeHandler) document.removeEventListener('selectionchange', selChangeHandler)
})

function close() {
  visible.value = false
  emit('close')
}
</script>

<style scoped>
/* 遮罩 */
.format-panel-overlay {
  position: fixed;
  top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(0,0,0,0.2);
  z-index: 99998;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding-top: 40px;
}

/* 面板 */
.format-panel {
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 4px 24px rgba(0,0,0,0.15);
  width: 400px;
  max-height: 80vh;
  overflow-y: auto;
  font-size: 13px;
  color: #333;
}

.fp-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  border-bottom: 1px solid #eee;
}
/* 内嵌模式（右侧属性栏） */
.fp-inline { width: 100%; }
.fp-inline-body { padding: 0 12px 12px; }
.fp-inline-head {
  font-weight: 600; color: #333; font-size: 13px;
  padding: 10px 0 6px; border-bottom: 1px solid #f0f0f0; margin-bottom: 8px;
}
.fp-title { font-weight: 600; font-size: 14px; }
.fp-close { background:none; border:none; font-size:16px; cursor:pointer; padding:4px 8px; border-radius:4px; }
.fp-close:hover { background:#f5f5f5; }

.fp-section {
  padding: 12px 18px;
  border-bottom: 1px solid #f0f0f0;
}
.fp-section-last { border-bottom: none; }
.fp-section-title {
  font-size: 11px;
  color: #999;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-bottom: 8px;
}

.fp-row {
  display: flex;
  gap: 8px;
  margin-bottom: 6px;
}
.fp-row:last-child { margin-bottom: 0; }

.fp-field label {
  display: block;
  font-size: 11px;
  color: #999;
  margin-bottom: 3px;
}

.fp-select {
  width: 100%;
  padding: 5px 6px;
  border: 1px solid #ddd;
  border-radius: 6px;
  background: #fff;
  font-size: 13px;
  outline: none;
}
.fp-select:focus { border-color: #1a73e8; }
.fp-size { width: 60px; }

.fp-input {
  width: 100%;
  padding: 5px 6px;
  border: 1px solid #ddd;
  border-radius: 6px;
  font-size: 13px;
  outline: none;
}
.fp-input:focus { border-color: #1a73e8; }

.fp-color-row {
  display: flex;
  align-items: center;
  gap: 4px;
}
.fp-color-picker {
  width: 32px;
  height: 28px;
  padding: 0;
  border: 1px solid #ddd;
  border-radius: 6px;
  cursor: pointer;
  background: none;
}
.fp-clear-btn {
  background: none;
  border: 1px solid #ddd;
  border-radius: 4px;
  font-size: 10px;
  width: 20px;
  height: 20px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #999;
}
.fp-clear-btn:hover { background: #f5f5f5; color: #e53935; }

.fp-btn-row {
  display: flex;
  gap: 3px;
  flex-wrap: wrap;
}
.fp-style-btn {
  padding: 5px 8px;
  border: 1px solid #e0e0e0;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
  font-size: 12px;
  color: #555;
  transition: all 0.1s;
  min-width: 32px;
  text-align: center;
}
.fp-style-btn:hover { background: #e8f0fe; border-color: #1a73e8; }
.fp-style-btn.active {
  background: #1a73e8;
  color: #fff;
  border-color: #1a73e8;
}

.fp-clear-all {
  padding: 8px 24px;
  border: 1px solid #e0e0e0;
  border-radius: 8px;
  background: #fff;
  cursor: pointer;
  font-size: 13px;
  color: #666;
  transition: all 0.1s;
}
.fp-clear-all:hover {
  background: #fce4ec;
  border-color: #e53935;
  color: #e53935;
}
</style>
