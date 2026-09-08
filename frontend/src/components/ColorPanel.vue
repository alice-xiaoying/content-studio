<template>
  <div class="color-panel" @click.stop v-if="hasSelection">
    <!-- ====== 快捷配色 ====== -->
    <div class="cp-section">
      <div class="cp-label">🎯 快捷配色</div>
      <div class="cp-row">
        <button v-for="p in presets" :key="p.name"
          class="cp-preset"
          :style="'background:' + p.bg + ';border:2px solid ' + p.border"
          @click="applyPreset(p)"
          :title="p.name">
        </button>
      </div>
    </div>

    <!-- ====== 背景色 ====== -->
    <div class="cp-section">
      <div class="cp-label">🎨 背景色</div>
      <div class="cp-row">
        <div class="cp-swatches">
          <button v-for="c in colors.bg" :key="c"
            class="cp-swatch"
            :class="{ active: styleVars.bg === c }"
            :style="swatchStyle(c)"
            @click="setBg(c)" />
        </div>
        <input type="color" :value="colorInputValue(styleVars.bg)" @input="setBg($event.target.value)" class="cp-picker" title="自定义" />
        <button class="cp-clear" @click="clearBg" title="清除背景">✕</button>
      </div>
    </div>

    <!-- ====== 边框 ====== -->
    <div class="cp-section">
      <div class="cp-label">🔲 边框</div>
      <div class="cp-row">
        <select v-model="styleVars.borderStyle" @change="applyStyle" class="cp-select" style="flex:1;">
          <option value="none">无边框</option>
          <option value="solid">实线</option>
          <option value="dashed">虚线</option>
          <option value="dotted">点线</option>
          <option value="double">双线</option>
        </select>
        <input type="number" v-model.number="styleVars.borderWidth" @input="applyStyle" class="cp-input" min="0" max="20" style="width:40px;" placeholder="宽" />
        <span style="font-size:10px;color:#999;">px</span>
      </div>
      <div class="cp-row" v-if="styleVars.borderStyle !== 'none'">
        <div class="cp-swatches">
          <button v-for="c in colors.border" :key="c"
            class="cp-swatch"
            :class="{ active: styleVars.borderColor === c }"
            :style="swatchStyle(c)"
            @click="styleVars.borderColor = c; applyStyle()" />
        </div>
        <input type="color" :value="colorInputValue(styleVars.borderColor)" @input="styleVars.borderColor = $event.target.value; applyStyle()" class="cp-picker" />
      </div>
    </div>

    <!-- ====== 圆角 ====== -->
    <div class="cp-section">
      <div class="cp-label">⭕ 圆角</div>
      <div class="cp-row">
        <input type="range" v-model.number="styleVars.borderRadius" @input="applyStyle" min="0" max="30" step="1" class="cp-slider" />
        <span class="cp-value">{{ styleVars.borderRadius }}px</span>
      </div>
    </div>

    <!-- ====== 阴影 ====== -->
    <div class="cp-section">
      <div class="cp-label">☁️ 阴影</div>
      <div class="cp-row">
        <select v-model="styleVars.shadowPreset" @change="applyShadowPreset" class="cp-select" style="flex:1;">
          <option value="none">无阴影</option>
          <option value="soft">柔和阴影</option>
          <option value="medium">中度阴影</option>
          <option value="hard">强阴影</option>
          <option value="left">左阴影</option>
          <option value="right">右阴影</option>
          <option value="glow">发光效果</option>
          <option value="custom">自定义</option>
        </select>
      </div>
      <div class="cp-row" v-if="styleVars.shadowPreset === 'custom'">
        <input type="number" v-model.number="styleVars.shadowH" @input="applyStyle" class="cp-input" style="width:36px;" placeholder="X" />
        <input type="number" v-model.number="styleVars.shadowV" @input="applyStyle" class="cp-input" style="width:36px;" placeholder="Y" />
        <input type="number" v-model.number="styleVars.shadowBlur" @input="applyStyle" class="cp-input" style="width:36px;" placeholder="模糊" />
        <input type="number" v-model.number="styleVars.shadowSpread" @input="applyStyle" class="cp-input" style="width:36px;" placeholder="扩" />
        <input type="color" :value="styleVars.shadowColor" @input="styleVars.shadowColor = $event.target.value; applyStyle()" class="cp-picker" />
      </div>
    </div>

    <!-- ====== 内边距 ====== -->
    <div class="cp-section">
      <div class="cp-label">📦 内边距</div>
      <div class="cp-row">
        <label style="font-size:10px;color:#999;">上</label>
        <input type="number" v-model.number="styleVars.paddingT" @input="applyStyle" class="cp-input" style="width:36px;" min="0" />
        <label style="font-size:10px;color:#999;">右</label>
        <input type="number" v-model.number="styleVars.paddingR" @input="applyStyle" class="cp-input" style="width:36px;" min="0" />
        <label style="font-size:10px;color:#999;">下</label>
        <input type="number" v-model.number="styleVars.paddingB" @input="applyStyle" class="cp-input" style="width:36px;" min="0" />
        <label style="font-size:10px;color:#999;">左</label>
        <input type="number" v-model.number="styleVars.paddingL" @input="applyStyle" class="cp-input" style="width:36px;" min="0" />
      </div>
    </div>
  </div>

  <!-- 无选中积木时 -->
  <div class="color-panel" v-else style="text-align:center;padding:20px;color:#ccc;font-size:13px;">
    点击积木块进行样式编辑
  </div>
</template>

<script setup>
import { reactive, ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { useEditorStore } from '../stores/editor'

const store = useEditorStore()

const colors = {
  bg: ['transparent', '#ffffff', '#f8f9fa', '#f0f9ed', '#e8f4fd', '#fdf8e0', '#fff8f0', '#fff3e0', '#fce4ec', '#f3e5f5', '#e8eaf6', '#e0f2f1', '#3e3e3e', '#1a73e8'],
  border: ['#e0e0e0', '#cccccc', '#1a73e8', '#f9dc3d', '#acdd59', '#77c9f6', '#ffcf50', '#e84343', '#4CAF50', '#FF9800', '#9C27B0'],
}

const presets = [
  { name: '纯净白', bg: '#ffffff', border: '#e0e0e0', shadow: 'none', radius: 0 },
  { name: '极简灰', bg: '#f8f9fa', border: '#e0e0e0', shadow: 'none', radius: 4 },
  { name: '柔和蓝', bg: '#e8f4fd', border: '#77c9f6', shadow: 'none', radius: 6 },
  { name: '清新绿', bg: '#f0f9ed', border: '#acdd59', shadow: 'none', radius: 6 },
  { name: '温暖黄', bg: '#fdf8e0', border: '#f9dc3d', shadow: 'none', radius: 6 },
  { name: '卡片阴影', bg: '#ffffff', border: '#e0e0e0', shadow: 'soft', radius: 8 },
  { name: '温和投影', bg: '#f8f9fa', border: '#e0e0e0', shadow: 'medium', radius: 8 },
  { name: '强调红', bg: '#fce4ec', border: '#e57373', shadow: 'none', radius: 6 },
]

const shadowPresets = {
  none: '',
  soft: '0 2px 8px rgba(0,0,0,0.08)',
  medium: '0 4px 16px rgba(0,0,0,0.12)',
  hard: '0 6px 24px rgba(0,0,0,0.16)',
  left: '-4px 0 12px rgba(0,0,0,0.1)',
  right: '4px 0 12px rgba(0,0,0,0.1)',
  glow: '0 0 16px rgba(26,115,232,0.2)',
}

// 当前样式状态
const styleVars = reactive({
  bg: 'transparent',
  borderStyle: 'none',
  borderWidth: 1,
  borderColor: '#e0e0e0',
  borderRadius: 0,
  shadowPreset: 'none',
  shadowH: 0, shadowV: 0, shadowBlur: 8, shadowSpread: 0, shadowColor: '#000000',
  paddingT: 0, paddingR: 0, paddingB: 0, paddingL: 0,
})

const hasSelection = ref(false)
let originalStyle = ''  // 保留原始样式（布局属性）

// 从 store 读取选中积木的样式
function loadFromSection() {
  const styleStr = store.getActiveSectionStyle()
  if (styleStr === null) {
    hasSelection.value = false
    return
  }
  hasSelection.value = true
  originalStyle = styleStr  // 保存完整原始样式
  parseStyles(styleStr)
}

function parseStyles(s) {
  // 背景
  styleVars.bg = extractVal(s, 'background') || extractVal(s, 'background-color') || 'transparent'
  // 边框
  styleVars.borderStyle = extractKeywords(s, 'border-style') === 'dashed' ? 'dashed' : 
    extractKeywords(s, 'border-style') === 'dotted' ? 'dotted' :
    extractKeywords(s, 'border-style') === 'double' ? 'double' :
    extractKeywords(s, 'border-style') || (s.includes('border:') ? 'solid' : 'none')
  
  const bw = parseInt(extractVal(s, 'border-width'))
  styleVars.borderWidth = isNaN(bw) ? 1 : bw
  
  const bc = extractVal(s, 'border-color')
  styleVars.borderColor = bc || '#e0e0e0'
  
  // 圆角
  const br = parseInt(extractVal(s, 'border-radius'))
  styleVars.borderRadius = isNaN(br) ? 0 : br
  
  // 阴影
  const sh = extractVal(s, 'box-shadow')
  if (sh) {
    // 尝试匹配预设
    let found = 'custom'
    for (const [key, val] of Object.entries(shadowPresets)) {
      if (key !== 'custom' && val === sh) { found = key; break }
    }
    styleVars.shadowPreset = found
    // 解析自定义值
    const parts = sh.replace(/^inset\s*/, '').split(/\s+/)
    styleVars.shadowH = parseFloat(parts[0]) || 0
    styleVars.shadowV = parseFloat(parts[1]) || 0
    styleVars.shadowBlur = parseFloat(parts[2]) || 8
    styleVars.shadowSpread = parseFloat(parts[3]) || 0
    // 提取颜色
    styleVars.shadowColor = '#000000'
  } else {
    styleVars.shadowPreset = 'none'
  }
  
  // 内边距
  styleVars.paddingT = parseInt(extractVal(s, 'padding-top')) || parseInt(extractVal(s, 'padding')) || 0
  styleVars.paddingR = parseInt(extractVal(s, 'padding-right')) || parseInt(extractVal(s, 'padding')) || 0
  styleVars.paddingB = parseInt(extractVal(s, 'padding-bottom')) || parseInt(extractVal(s, 'padding')) || 0
  styleVars.paddingL = parseInt(extractVal(s, 'padding-left')) || parseInt(extractVal(s, 'padding')) || 0
}

function extractVal(style, prop) {
  const regex = new RegExp(`${prop.replace(/-/g, '\\-')}\\s*:\\s*([^;]+)`, 'i')
  const m = style.match(regex)
  return m ? m[1].trim() : null
}

function extractKeywords(style, prop) {
  const val = extractVal(style, prop)
  return val || null
}

// 生成 CSS 样式字符串
function buildStyleString() {
  // 颜色面板管理的属性（这些会被替换）
  const managedProps = ['background', 'background-color', 'border', 'border-color', 'border-width', 
    'border-style', 'border-radius', 'box-shadow', 'padding', 'padding-top', 'padding-right', 
    'padding-bottom', 'padding-left']
  
  // 从原始样式中保留所有非管理属性
  const result = {}
  if (originalStyle) {
    originalStyle.split(';').forEach(part => {
      const colonIdx = part.indexOf(':')
      if (colonIdx === -1) return
      const key = part.slice(0, colonIdx).trim().toLowerCase()
      const val = part.slice(colonIdx + 1).trim()
      if (key && val && !managedProps.includes(key)) {
        result[key] = val
      }
    })
  }
  
  // 颜色面板的新值
  if (styleVars.bg && styleVars.bg !== 'transparent') {
    result['background'] = styleVars.bg
  }
  
  if (styleVars.borderStyle !== 'none' && styleVars.borderWidth > 0) {
    result['border'] = `${styleVars.borderWidth}px ${styleVars.borderStyle} ${styleVars.borderColor}`
  } else if (styleVars.borderStyle === 'none' || styleVars.borderWidth === 0) {
    delete result['border']
  }
  
  if (styleVars.borderRadius > 0) {
    result['border-radius'] = `${styleVars.borderRadius}px`
  } else {
    delete result['border-radius']
  }
  
  if (styleVars.shadowPreset !== 'none') {
    if (styleVars.shadowPreset === 'custom') {
      result['box-shadow'] = `${styleVars.shadowH}px ${styleVars.shadowV}px ${styleVars.shadowBlur}px ${styleVars.shadowSpread}px ${styleVars.shadowColor}`
    } else {
      result['box-shadow'] = shadowPresets[styleVars.shadowPreset]
    }
  } else {
    delete result['box-shadow']
  }
  
  if (styleVars.paddingT > 0 || styleVars.paddingR > 0 || styleVars.paddingB > 0 || styleVars.paddingL > 0) {
    result['padding'] = `${styleVars.paddingT}px ${styleVars.paddingR}px ${styleVars.paddingB}px ${styleVars.paddingL}px`
  }
  
  return Object.entries(result).map(([k, v]) => `${k}:${v}`).join(';')
}

function applyPreset(p) {
  styleVars.bg = p.bg
  styleVars.borderStyle = 'solid'
  styleVars.borderWidth = 1
  styleVars.borderColor = p.border
  styleVars.borderRadius = p.radius
  styleVars.shadowPreset = p.shadow
  applyStyle()
}

function applyStyle() {
  const css = buildStyleString()
  store.updateActiveSectionStyle(css)
}

function setBg(c) { styleVars.bg = c; applyStyle() }
function clearBg() { styleVars.bg = 'transparent'; applyStyle() }

function applyShadowPreset() {
  if (styleVars.shadowPreset === 'none') {
    styleVars.shadowH = 0; styleVars.shadowV = 0; styleVars.shadowBlur = 8; styleVars.shadowSpread = 0
  }
  applyStyle()
}

function swatchStyle(c) {
  if (c === 'transparent' || c === '#ffffff') {
    return { background: `linear-gradient(135deg,#fff 45%,#ccc 55%)`, border: '1px solid #ddd' }
  }
  return { background: c }
}

// input[type=color] 只接受 #rrggbb，transparent 等非法值需转成合法色
function colorInputValue(c) {
  return c && /^#[0-9a-fA-F]{6}$/.test(c) ? c : '#ffffff'
}

// 监听选中变化
onMounted(() => {
  loadFromSection()
})

watch(() => [store.activeSectionPos, store.activeSectionPath], () => {
  loadFromSection()
})
</script>

<style scoped>
.color-panel {
  padding: 8px 12px;
  font-size: 12px;
}
.cp-section {
  margin-bottom: 12px;
  padding-bottom: 10px;
  border-bottom: 1px solid #f0f0f0;
}
.cp-section:last-child { border-bottom: none; margin-bottom: 0; }

.cp-preset {
  width: 28px;
  height: 28px;
  border-radius: 6px;
  cursor: pointer;
  padding: 0;
  flex-shrink: 0;
  transition: transform 0.12s;
}
.cp-preset:hover {
  transform: scale(1.15);
  z-index: 2;
}

.cp-label {
  font-size: 11px;
  color: #999;
  margin-bottom: 5px;
}
.cp-row {
  display: flex;
  gap: 4px;
  align-items: center;
  flex-wrap: wrap;
}
.cp-swatches {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
  flex: 1;
}
.cp-swatch {
  width: 20px;
  height: 20px;
  border-radius: 4px;
  cursor: pointer;
  padding: 0;
  transition: transform 0.1s;
  border: none;
  flex-shrink: 0;
}
.cp-swatch:hover { transform: scale(1.25); z-index: 2; }
.cp-swatch.active { outline: 2px solid #1a73e8; outline-offset: 1px; }
.cp-picker {
  width: 20px;
  height: 20px;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  padding: 0;
  flex-shrink: 0;
}
.cp-clear {
  background: none;
  border: 1px solid #ddd;
  border-radius: 4px;
  width: 20px;
  height: 20px;
  font-size: 10px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #999;
  flex-shrink: 0;
}
.cp-clear:hover { color: #e53935; border-color: #e53935; }
.cp-select {
  padding: 4px 5px;
  border: 1px solid #ddd;
  border-radius: 5px;
  font-size: 11px;
  background: #fff;
  outline: none;
}
.cp-input {
  padding: 3px 4px;
  border: 1px solid #ddd;
  border-radius: 4px;
  font-size: 11px;
  outline: none;
  text-align: center;
}
.cp-input:focus { border-color: #1a73e8; }
.cp-slider {
  flex: 1;
  height: 4px;
  cursor: pointer;
  accent-color: #1a73e8;
}
.cp-value {
  font-size: 11px;
  color: #999;
  min-width: 30px;
  text-align: right;
}
</style>
