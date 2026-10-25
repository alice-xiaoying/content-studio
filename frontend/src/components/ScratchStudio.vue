<template>
  <div class="ss" v-if="visible" @mousedown.stop @contextmenu.prevent>
    <!-- 顶部工具栏 -->
    <div class="ss-top">
      <span class="ss-title">🧱 积木动画工作台</span>
      <div class="ss-tools">
        <button class="ss-btn" :class="{ active: anchorTool }" @click="anchorTool = !anchorTool" title="锚点工具：激活后才能在画布上拖动锚点（旋转/缩放支点）">⚓ 锚点</button>
        <button class="ss-btn" :class="{ active: booleanMode }" @click="startBooleanPick" title="布尔运算：点击后进入选择模式（直接点图层加入，第一个=主物体）">🔀 布尔</button>
        <span v-if="booleanMode" class="ss-tools-tip">点选图层…({{ multiSel.length }})</span>
        <span v-else-if="multiSel.length >= 2" class="ss-tools-tip">{{ multiSel.length }} 个已选，点🔀弹窗</span>
        <button class="ss-btn" @click="previewNow">▶ 预览</button>
        <button class="ss-btn ss-btn-primary" @click="applyToArticle">💾 应用到文章</button>
        <button class="ss-btn" @click="exportCode">📋 导出代码</button>
        <button class="ss-btn ss-btn-close" @click="close">✕ 返回</button>
      </div>
    </div>
    <!-- 画板设置条 -->
    <div class="ss-bar">
      <span>宽高比</span>
      <select class="ss-input" v-model="board.ratio" @change="onRatio">
        <option value="16:9">16:9</option>
        <option value="1:1">1:1</option>
        <option value="9:16">9:16</option>
        <option value="custom">自定义</option>
      </select>
      <span>背景</span>
      <input type="color" class="ss-color" v-model="board.bg" @change="apply" />
      <span>宽</span>
      <input type="number" min="200" max="800" class="ss-input ss-num" v-model.number="board.width" @change="apply" />
      <span>高</span>
      <input type="number" min="100" max="800" class="ss-input ss-num" v-model.number="board.height" @change="apply" />
      <span class="ss-hint">每个图层 = 一个"角色"，在下方拼装区给角色搭积木</span>
    </div>

    <!-- 工作台内预览层（渲染编译后的动画，可点击测试） -->
    <div v-if="previewing" class="ss-preview">
      <div class="ss-preview-board" :style="{ width: board.width + 'px', height: board.height + 'px', background: board.bg }" v-html="previewHtml"></div>
      <button class="ss-preview-close" @click="previewing = false">✕ 关闭预览</button>
      <div class="ss-preview-tip">点击封面可测试「当点击时」触发 · 自动播放直接动</div>
    </div>

    <div class="ss-body">
      <!-- 最左：图层栏（新建图形 + 图层列表，宽度可拖拽调整） -->
      <div class="ss-layers" :style="{ width: layersWidth + 'px' }">
        <span class="ss-label">图层（角色）:</span>
        <div class="ss-layers-actions">
          <div class="ss-shape-wrap">
            <button class="ss-add-layer" @click="shapeMenu = !shapeMenu">＋ 形状 ▾</button>
            <div v-if="shapeMenu" class="ss-shape-drop">
              <button v-for="s in SHAPES" :key="s.type" class="ss-shape-item" @click="addLayer(s.type); shapeMenu = false">
                <span class="ss-shape-ic">{{ s.icon }}</span>{{ s.name }}
              </button>
            </div>
          </div>
          <button class="ss-add-layer" @click="addLayer('text')">🔤 文字</button>
          <button class="ss-add-layer" @click="galleryVisible = true">🖼 图片</button>
          <button class="ss-add-layer" @click="pickSvg">🧩 SVG</button>
        </div>
        <div class="ss-li" :class="{ active: selectedLayerId === l.id, 'ss-li-multi': multiSel.includes(l) }" v-for="l in board.layers" :key="l.id" @click="onLayerListClick(l, $event)">
          <button class="ss-li-eye" :class="{ off: l.visible === false }" @click.stop="toggleVisible(l)">{{ l.visible === false ? '◌' : '●' }}</button>
          <span class="ss-li-type">{{ layerIcon(l) }}</span>
          <span class="ss-li-name">{{ layerName(l) }}</span>
          <span class="ss-li-ops">
            <button class="ss-li-btn" @click.stop="moveLayer(l.id, -1)" title="上移（更上层）">↑</button>
            <button class="ss-li-btn" @click.stop="moveLayer(l.id, 1)" title="下移（更底层）">↓</button>
          </span>
          <button class="ss-li-del" @click.stop="removeLayer(l.id)">✕</button>
        </div>
        <span v-if="!board.layers.length" class="ss-li-empty">还没有角色，点上方按钮添加</span>
      </div>
      <div class="ss-resizer-v" @mousedown="startResizeLayers" title="拖拽调整图层栏宽度"></div>
      <!-- 左：积木库（宽度可拖拽调整） -->
      <div class="ss-lib" :style="{ width: libWidth + 'px' }">
        <BlockLibrary @add="addBlockToScript" @applyPreset="applyPreset" />
      </div>
      <div class="ss-resizer-v" @mousedown="startResizeV" title="拖拽调整积木库宽度"></div>
      <!-- 中：画布 + 图层 -->
      <div class="ss-mid">
        <div class="ss-canvas-wrap">
          <div ref="canvasEl" class="ss-canvas" :class="{ 'ss-canvas-draw': triggerDrawing }" :style="{ width: board.width + 'px', height: board.height + 'px', background: board.bg }" @mousedown="onBgDown">
            <div
              v-for="l in board.layers"
              :key="l.id"
              class="ss-cl"
              :class="{ selected: selectedLayerId === l.id, hidden: l.visible === false, 'ss-boolean-sel': multiSel.includes(l), 'ss-anchor-mode': anchorTool }"
              :style="{ left: l.x + 'px', top: l.y + 'px', width: l.w + 'px', height: l.h + 'px', zIndex: board.layers.indexOf(l), opacity: l.opacity !== undefined ? l.opacity / 100 : 1, ...maskStyle(l), ...layerTransformStyle(l) }"
              @mousedown.stop="startDragLayer(l, $event)"
              @click.stop="onLayerClick(l, $event)"
            >
              <img v-if="l.type === 'image' && l.src" :src="l.src" style="width:100%;height:100%;object-fit:cover;display:block;pointer-events:none;" />
              <div v-else-if="l.type === 'image'" class="ss-ph">🖼</div>
              <div v-else-if="l.type === 'text'" class="ss-tx" :style="{ fontFamily: l.fontFamily || '', fontSize: l.fontSize + 'px', color: l.color, fontWeight: l.bold ? 'bold' : 'normal', fontStyle: l.italic ? 'italic' : 'normal', textDecoration: l.underline ? 'underline' : 'none', justifyContent: (l.align || 'center') === 'left' ? 'flex-start' : (l.align || 'center') === 'right' ? 'flex-end' : 'center', textAlign: l.align || 'center', WebkitTextStroke: l.strokeWidth > 0 ? l.strokeWidth + 'px ' + (l.color || '#333') : '0' }">{{ l.text || '文字' }}</div>
              <div v-else-if="l.type === 'svg'" class="ss-svg" v-html="l.svg"></div>
              <div v-else-if="l.type === 'path'" class="ss-svg" v-html="shapeHtml(l)"></div>
              <div v-else-if="isShapeType(l.type)" class="ss-svg" v-html="shapeHtml(l)"></div>
              <span v-if="hasScript(l)" class="ss-script-tag">🧱</span>
              <!-- 8 向缩放手柄：普通拖拽自由拉伸（边=单向/角=双向），Shift 或锁定比例 = 等比；预览时隐藏 -->
              <template v-if="selectedLayerId === l.id && !previewing && !anchorTool">
                <span
                  v-for="hk in resizeHandles"
                  :key="hk"
                  class="ss-resize-handle"
                  :class="'ss-rh-' + hk"
                  @mousedown.stop="startResizeLayer(l, hk, $event)"
                  :title="'拖拽缩放：边=拉一边，角=自由；按住 Shift 等比'"
                ></span>
              </template>
            </div>
            <!-- 自定义触发区域可视化（编辑模式可拖动/拉伸，绘制中显示草稿） -->
            <template v-for="l in board.layers" :key="'trg-' + l.id">
              <div
                v-if="selectedLayerId === l.id && !previewing && triggerArea(l)"
                class="ss-trigger-area"
                :class="{ 'ss-trigger-edit': triggerDrawing }"
                :style="{ left: triggerArea(l).x + 'px', top: triggerArea(l).y + 'px', width: triggerArea(l).w + 'px', height: triggerArea(l).h + 'px' }"
                @mousedown.stop="onTriggerAreaDown(l, $event)"
                :title="triggerDrawing ? '拖拽移动区域 · 四边/四角手柄拉伸 · 空白处拖拽重绘' : '自定义触发区域'"
              >
                <span v-if="triggerDrawing" v-for="hk in ['nw','n','ne','e','se','s','sw','w']" :key="hk" class="ss-trigger-h" :class="'ss-th-' + hk" @mousedown.stop="onTriggerResize(l, hk, $event)"></span>
              </div>
            </template>
            <div v-if="triggerDrawing && draftRect" class="ss-trigger-area ss-trigger-draft"
              :style="{ left: draftRect.x + 'px', top: draftRect.y + 'px', width: draftRect.w + 'px', height: draftRect.h + 'px' }"></div>
            <!-- 锚点标记（准星）：选中图层时显示；锚点工具激活时才可拖动 -->
            <template v-for="l in board.layers" :key="'anc-' + l.id">
              <div
                v-if="selectedLayerId === l.id && !previewing"
                class="ss-anchor"
                :class="{ locked: !anchorTool }"
                :style="{ left: anchorPos(l).x + 'px', top: anchorPos(l).y + 'px' }"
                @mousedown.stop="onAnchorDown(l, $event)"
                :title="anchorTool ? '拖动锚点（旋转/缩放支点）' : '⚓ 锚点位置 · 先点工具栏「⚓ 锚点」激活才能拖动'"
              >
                <div class="ss-anchor-dot"></div>
                <div class="ss-anchor-h"></div>
                <div class="ss-anchor-v"></div>
              </div>
            </template>
          </div>
        </div>
        <input ref="imgInput" type="file" accept="image/*" style="display:none" @change="onLocalImage" />
        <input ref="svgInput" type="file" accept=".svg" style="display:none" @change="onSvgFile" />
      </div>

      <!-- 右：元素属性栏（宽度可拖拽调整） -->
      <div class="ss-resizer-v" @mousedown="startResizeProps" title="拖拽调整属性栏宽度"></div>
      <div class="ss-props" :style="{ width: propsWidth + 'px' }">
        <div class="ss-props-title">🎨 元素属性</div>
        <template v-if="curLayer">
          <div class="ss-props-grid">
            <label class="ss-f"><span>X</span><input type="number" v-model.number="curLayer.x" @change="apply" /></label>
            <label class="ss-f"><span>Y</span><input type="number" v-model.number="curLayer.y" @change="apply" /></label>
            <label class="ss-f"><span>宽</span><input type="number" min="10" v-model.number="curLayer.w" @change="apply" /></label>
            <label class="ss-f"><span>高</span><input type="number" min="10" v-model.number="curLayer.h" @change="apply" /></label>
          </div>
          <button class="ss-lock-btn" @click="curLayer.lockRatio = !curLayer.lockRatio" :class="{ on: curLayer.lockRatio }" :title="curLayer.lockRatio ? '已锁定比例：缩放始终等比' : '自由缩放：边拉一边、角随意；可锁定等比'" @click.stop>
            {{ curLayer.lockRatio ? '🔒 已锁定比例' : '🔓 自由缩放（锁=等比）' }}
          </button>
          <label class="ss-f"><span>旋转</span><input type="number" v-model.number="curLayer.rotate" @change="apply" /><span class="ss-unit">°</span></label>
          <label class="ss-f"><span>锚点X</span><input type="number" v-model.number="curLayer.originX" @change="apply" placeholder="留空=中心" /><span class="ss-unit">px</span></label>
          <label class="ss-f"><span>锚点Y</span><input type="number" v-model.number="curLayer.originY" @change="apply" placeholder="留空=中心" /><span class="ss-unit">px</span></label>
          <div class="ss-props-tip">锚点 = 旋转/缩放的支点（如钟摆转轴）；留空 = 元素中心</div>
          <label class="ss-f"><span>透明</span><input type="number" min="0" max="100" v-model.number="curLayer.opacity" @change="normalizeOpacity" /><span class="ss-unit">%</span></label>
          <template v-if="curLayer.type === 'text'">
            <label class="ss-f"><span>字体</span>
              <select v-model="curLayer.fontFamily" @change="apply">
                <option v-for="f in FONTS" :key="f.value" :value="f.value">{{ f.name }}</option>
              </select>
            </label>
            <label class="ss-f"><span>对齐</span>
              <select v-model="curLayer.align" @change="apply">
                <option value="left">左对齐</option>
                <option value="center">居中</option>
                <option value="right">右对齐</option>
              </select>
            </label>
            <label class="ss-f"><span>文字</span><input type="text" v-model="curLayer.text" @change="apply" /></label>
            <label class="ss-f"><span>字号</span><input type="number" min="8" v-model.number="curLayer.fontSize" @change="apply" /></label>
            <label class="ss-f"><span>颜色</span><input type="color" v-model="curLayer.color" @change="apply" /></label>
            <label class="ss-f"><span>粗细</span><input type="number" min="0" max="20" v-model.number="curLayer.strokeWidth" @change="apply" /><span class="ss-unit">px(0=正常)</span></label>
            <label class="ss-chk"><input type="checkbox" v-model="curLayer.bold" @change="onBoldChange" /> 加粗</label>
            <label class="ss-chk"><input type="checkbox" v-model="curLayer.italic" @change="apply" /> 斜体</label>
            <label class="ss-chk"><input type="checkbox" v-model="curLayer.underline" @change="apply" /> 下划线</label>
            <button class="ss-lock-btn" @click="textToShapeNow">✒️ 转为形状（可参与布尔运算）</button>
          </template>
          <template v-else-if="curLayer.type !== 'text' && curLayer.type !== 'image' && curLayer.type !== 'svg'">
            <!-- 线条类：线色 + 线宽 + 线型 -->
            <template v-if="curLayer.type === 'line' || curLayer.type === 'arrow'">
              <label class="ss-f"><span>线色</span><input type="color" v-model="curLayer.color" @change="apply" /></label>
              <label class="ss-f"><span>线宽</span><input type="number" min="1" v-model.number="curLayer.strokeWidth" @change="apply" /><span class="ss-unit">px</span></label>
              <label class="ss-f"><span>线型</span>
                <select v-model="curLayer.strokeDash" @change="apply">
                  <option value="">实线</option>
                  <option value="6,4">虚线</option>
                  <option value="2,4">点线</option>
                  <option value="10,5">粗虚线</option>
                </select>
              </label>
            </template>
            <!-- 填充类：填充（可无）+ 边框（可无）+ 线型 + 圆角 -->
            <template v-else>
              <div class="ss-f">
                <span>填充</span>
                <input type="color" v-model="curLayer.color" @change="apply" />
                <label class="ss-chk-inline" title="无填充：只显示边框"><input type="checkbox" v-model="curLayer.noFill" @change="apply" /> 无</label>
              </div>
              <label class="ss-f"><span>边框宽</span><input type="number" min="0" v-model.number="curLayer.strokeWidth" @change="apply" /><span class="ss-unit">px(0=无)</span></label>
              <label class="ss-f"><span>边框色</span><input type="color" v-model="curLayer.strokeColor" @change="apply" /></label>
              <label class="ss-f"><span>线型</span>
                <select v-model="curLayer.strokeDash" @change="apply">
                  <option value="">实线</option>
                  <option value="6,4">虚线</option>
                  <option value="2,4">点线</option>
                  <option value="10,5">粗虚线</option>
                </select>
              </label>
              <label v-if="curLayer.type === 'rect'" class="ss-f"><span>圆角</span><input type="number" min="0" v-model.number="curLayer.radius" @change="apply" /><span class="ss-unit">px</span></label>
            </template>
          </template>
          <!-- 自定义触发区域：绘制/重绘/清除（有触发帽子即显示，点击自动设为自定义） -->
          <template v-if="curLayer && anyTriggerHat(curLayer)">
            <div class="ss-props-tip" style="margin-top:4px;">
              🎯 触发区域：{{ triggerArea(curLayer) ? '已绘制 (' + Math.round(triggerArea(curLayer).x) + ',' + Math.round(triggerArea(curLayer).y) + ') ' + Math.round(triggerArea(curLayer).w) + '×' + Math.round(triggerArea(curLayer).h) : '未绘制（点下方按钮自动设为「自定义矩形」并在画布上拖拽）' }}
            </div>
            <div style="display:flex;gap:4px;margin-bottom:5px;">
              <button v-if="triggerDrawing" class="ss-lock-btn" style="flex:1;border-color:#4caf50;color:#8fd98f;" @click="triggerDrawing = false">✅ 完成（退出调整）</button>
              <template v-else>
                <button class="ss-lock-btn" style="flex:1;" @click="startTriggerDraw">{{ triggerArea(curLayer) ? '🎯 重绘/调整触发区' : '🎯 绘制触发区' }}</button>
                <button v-if="triggerArea(curLayer)" class="ss-lock-btn" style="flex:0 0 56px;" @click="clearTriggerArea">清除</button>
              </template>
            </div>
          </template>
          <!-- 蒙版：正向=形状内显示；反向=形状外显示（洞内=遮罩色） -->
          <label class="ss-f"><span>蒙版</span>
            <select v-model="maskType" @change="apply">
              <option value="none">无</option>
              <option value="circle">圆形</option>
              <option value="rect">圆角矩形</option>
            </select>
          </label>
          <template v-if="curLayer.mask && curLayer.mask.type !== 'none'">
            <label class="ss-chk"><input type="checkbox" v-model="curLayer.mask.reverse" @change="apply" /> 反向（只显示形状外）</label>
            <label v-if="curLayer.mask.type === 'rect'" class="ss-f"><span>圆角</span><input type="number" min="0" v-model.number="curLayer.mask.radius" @change="apply" /><span class="ss-unit">px</span></label>
            <label class="ss-f"><span>遮罩色</span><input type="color" v-model="curLayer.mask.color" @change="apply" /></label>
            <div class="ss-props-tip">反向 = 内容只显示在形状外；洞内填遮罩色（默认画板背景色，透明背景请手动选色）</div>
          </template>
        </template>
        <div v-else class="ss-props-empty">👆 点击舞台上的元素<br />在这里调整位置/尺寸/颜色等</div>
        <div class="ss-props-tip">画布背景色仅工作台显示；应用到文章后背景透明，只显示元素。</div>
      </div>
    </div>

    <!-- 布尔运算类型选择弹窗（自定义 mask：n-modal 的 z-index 会被工作台面板盖住，改用面板内弹窗） -->
    <div v-if="showBooleanModal" class="ss-gal-mask" @click.self="cancelBoolean">
      <div class="ss-gal" style="width:320px;">
        <div class="ss-gal-head">
          <span class="ss-gal-title">🔀 选择运算类型</span>
          <button class="ss-gal-close" @click="cancelBoolean">✕</button>
        </div>
        <div style="padding:10px 14px;font-size:12px;color:#888;">
          参与图层：{{ booleanSel.length }} 个（第一个 = 主物体）
          <span v-if="booleanSel.length < 2" style="color:#e65100;"> · 至少需要 2 个：Ctrl 点选或选择模式多选</span>
        </div>
        <div style="padding:0 14px 14px;display:flex;flex-direction:column;gap:8px;">
          <button v-for="o in BOOLEAN_OPS" :key="o.key" class="ss-boolean-op" @click="runBoolean(o.key)">{{ o.name }}</button>
          <button class="ss-boolean-op ss-boolean-cancel" @click="cancelBoolean">取消</button>
        </div>
      </div>
    </div>

    <!-- 图库选图弹窗 -->
    <div v-if="galleryVisible" class="ss-gal-mask" @click.self="galleryVisible = false">
      <div class="ss-gal">
        <div class="ss-gal-head">
          <span class="ss-gal-title">🖼 从图库选图</span>
          <button class="ss-gal-upload" @click="pickLocalImage">＋ 上传新图</button>
          <button class="ss-gal-close" @click="galleryVisible = false">✕</button>
        </div>
        <div v-if="galleryLoading" class="ss-gal-empty">加载中...</div>
        <div v-else-if="!galleryImgs.length" class="ss-gal-empty">图库暂无图片，点「上传新图」添加</div>
        <div v-else class="ss-gal-grid">
          <div v-for="g in galleryImgs" :key="g.id" class="ss-gal-item" @click="pickFromGallery(g)" title="点击插入">
            <img :src="g.filepath" loading="lazy" />
            <span>{{ g.original_name || g.filename }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 水平分割条（拖拽调整拼装区高度） -->
    <div class="ss-resizer-h" @mousedown="startResizeH" title="拖拽调整拼装区高度"></div>

    <!-- 底：拼装区（高度可拖拽调整） -->
    <div class="ss-scripts" :style="{ height: scriptsHeight + 'px' }">
      <div class="ss-stabs">
        <button
          v-for="l in board.layers"
          :key="l.id"
          class="ss-stab"
          :class="{ active: scriptLayerId === l.id }"
          @click="scriptLayerId = l.id"
        >{{ layerIcon(l) }} {{ layerName(l) }}</button>
        <span v-if="!board.layers.length" class="ss-stabs-empty">先添加角色，再给它搭积木</span>
      </div>
      <div class="ss-stab-body">
        <ScriptArea v-if="curScript" :script="curScript" @apply="apply" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, nextTick, onBeforeUnmount, onErrorCaptured } from 'vue'
import axios from 'axios'
import { useEditorStore } from '../stores/editor'
import { newBlock } from './blockDefs.js'
import { scratchToSvg } from './animPresets.js'
import { makePresetBlocks } from './presetBlocks.js'
import { SHAPES, SHAPE_TYPES, shapeSvg, shapeAttrs } from './shapes.js'
import { FONTS } from './fonts.js'
import { collectSectionTree } from './tiptap/sectionTree.js'
import { BOOLEAN_OPS, combineShapes, textToShape } from './booleanOps.js'
import BlockLibrary from './scratch/BlockLibrary.vue'
import ScriptArea from './scratch/ScriptArea.vue'
import { feelNum, FEEL_DEFAULTS } from '../utils/feel.js'
import { startDrag } from '../utils/dragEngine.js'
import { useMessage } from 'naive-ui'
import { log } from '../utils/opLog.js'

// 渲染/事件错误捕获：记录日志 + 自动关闭面板恢复现场（避免透明层挡住编辑器）
onErrorCaptured((err, instance, info) => {
  try {
    log('SCRATCH_RENDER_ERROR', { err: String(err && err.stack || err), info })
    console.error('[ScratchStudio]', err, info)
  } catch {}
  emit('update:visible', false)
  return false // 阻止向上传播，避免整页崩溃
})

const props = defineProps({ visible: { type: Boolean, default: false } })
const emit = defineEmits(['update:visible', 'applied'])
const editorStore = useEditorStore()
const message = useMessage()

let uidCounter = 0
const nextUid = () => ++uidCounter

// ===== 数据 =====
const board = reactive({
  type: 'scratchboard',
  id: 'scb' + Date.now().toString(36),
  ratio: '16:9',
  bg: '#ffffff',
  width: 640,
  height: 360,
  layers: [],
})
const selectedLayerId = ref(null)
const scriptLayerId = ref(null)
const previewing = ref(false)
const previewHtml = ref('')
// 锚点工具：激活后才能拖动锚点（防误操作）
const anchorTool = ref(false)
const canvasEl = ref(null)
// 形状下拉菜单
const shapeMenu = ref(false)
// 布尔运算：Ctrl 多选 / 选择模式多选 + 类型弹窗
const multiSel = ref([])
const booleanSel = ref([])
const showBooleanModal = ref(false)
const booleanMode = ref(false)
/** 多选切换（加入/移除） */
function toggleMulti(l) {
  const i = multiSel.value.indexOf(l)
  if (i >= 0) multiSel.value.splice(i, 1)
  else multiSel.value.push(l)
}
/** 达到 2 个：不自动弹窗（避免遮挡视野），提示手动点按钮 */
function tryOpenBooleanModal() {
  if (multiSel.value.length >= 2) {
    message.info(`已选 ${multiSel.value.length} 个（第一个=主物体），点「🔀 布尔」选择运算类型`)
  }
}
// 可调整区域尺寸：图层栏宽度 / 积木库宽度 / 拼装区高度 / 属性栏宽度
const layersWidth = ref(190)
const libWidth = ref(210)
const scriptsHeight = ref(340)
const propsWidth = ref(210)
function startResizeLayers(e) {
  const startX = e.clientX
  const startW = layersWidth.value
  const move = ev => {
    layersWidth.value = Math.min(280, Math.max(140, startW + (ev.clientX - startX)))
  }
  const up = () => {
    document.removeEventListener('mousemove', move)
    document.removeEventListener('mouseup', up)
  }
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}
function startResizeProps(e) {
  const startX = e.clientX
  const startW = propsWidth.value
  const move = ev => {
    propsWidth.value = Math.min(340, Math.max(150, startW - (ev.clientX - startX)))
  }
  const up = () => {
    document.removeEventListener('mousemove', move)
    document.removeEventListener('mouseup', up)
  }
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}
function startResizeV(e) {
  const startX = e.clientX
  const startW = libWidth.value
  const move = ev => {
    libWidth.value = Math.min(360, Math.max(150, startW + (ev.clientX - startX)))
  }
  const up = () => {
    document.removeEventListener('mousemove', move)
    document.removeEventListener('mouseup', up)
  }
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}
function startResizeH(e) {
  const startY = e.clientY
  const startH = scriptsHeight.value
  const move = ev => {
    scriptsHeight.value = Math.min(560, Math.max(120, startH - (ev.clientY - startY)))
  }
  const up = () => {
    document.removeEventListener('mousemove', move)
    document.removeEventListener('mouseup', up)
  }
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}

function newLayer(type) {
  const n = board.layers.length
  const base = {
    id: 'ly' + nextUid(),
    type,
    name: { image: '图片', text: '文字', rect: '矩形', circle: '圆形', svg: 'SVG', ellipse: '椭圆', triangle: '三角形', pentagon: '五边形', hexagon: '六边形', star: '五角星', heart: '心形', diamond: '菱形', line: '线条', arrow: '箭头', path: '路径' }[type] || type + (n + 1),
    visible: true,
    opacity: 100,
    x: 20 + (n % 3) * 50,
    y: 20 + (n % 2) * 50,
    w: type === 'text' ? 160 : 120,
    h: type === 'text' ? 40 : 90,
    script: { blocks: [] },
  }
  if (type === 'text') { base.text = '文字'; base.fontSize = 20; base.color = '#333333' }
  if (type !== 'text' && type !== 'image' && type !== 'svg') {
    base.color = '#0078d4'
    base.radius = 8
    base.noFill = false
    base.strokeWidth = 0
    base.strokeColor = '#333333'
    base.strokeDash = ''
  }
  return base
}

const curScript = computed(() => {
  const l = board.layers.find(x => x.id === scriptLayerId.value)
  return l ? l.script : null
})
// 当前选中的元素（属性面板用）
const curLayer = computed(() => board.layers.find(x => x.id === selectedLayerId.value) || null)
// 蒙版类型（select 双向绑定；切换时初始化 mask 对象）
const maskType = computed({
  get: () => (curLayer.value && curLayer.value.mask && curLayer.value.mask.type) || 'none',
  set: v => {
    if (!curLayer.value) return
    if (v === 'none') { curLayer.value.mask = null; return }
    if (!curLayer.value.mask) curLayer.value.mask = {}
    curLayer.value.mask.type = v
    if (v === 'rect' && curLayer.value.mask.radius === undefined) curLayer.value.mask.radius = 8
    if (curLayer.value.mask.color === undefined) curLayer.value.mask.color = board.bg || '#ffffff'
  },
})
// 舞台预览：正向蒙版用圆角/圆形裁剪显示（反向蒙版舞台不模拟，预览看效果）
function maskStyle(l) {
  if (!l.mask || l.mask.type === 'none' || l.mask.reverse) return {}
  if (l.mask.type === 'circle') return { borderRadius: '50%', overflow: 'hidden' }
  return { borderRadius: (l.mask.radius || 8) + 'px', overflow: 'hidden' }
}
// 舞台预览：静态旋转 + 锚点（transform-origin）
function layerTransformStyle(l) {
  const s = {}
  if (l.rotate) s.transform = `rotate(${l.rotate}deg)`
  if (l.originX !== undefined && l.originY !== undefined && l.originX !== '' && l.originY !== '') {
    s.transformOrigin = `${l.originX}px ${l.originY}px`
  }
  return s
}

function normalizeOpacity() {
  if (curLayer.value && curLayer.value.opacity !== undefined) {
    curLayer.value.opacity = Math.min(100, Math.max(0, curLayer.value.opacity))
    apply()
  }
}
/** 加粗快捷开关：勾选=粗细设为字号 10%，取消=0 */
function onBoldChange() {
  const l = curLayer.value
  if (!l) return
  l.strokeWidth = l.bold ? Math.max(1, Math.round((l.fontSize || 20) * 0.1)) : 0
  apply()
}
function hasScript(l) { return l.script && l.script.blocks && l.script.blocks.length }
function layerName(l) { return l.name || '图层' }
function layerIcon(l) { return { image: '🖼', text: '🔤', rect: '▭', circle: '◯', svg: '🧩', path: '✏️' }[l.type] || '❓' }

// ===== 图层操作 =====
/** 图层点击（画布）：选择模式/Ctrl 已在 mousedown 处理，这里只做普通单选 */
function onLayerClick(l, e) {
  if (booleanMode.value || (e && (e.ctrlKey || e.metaKey))) return
  multiSel.value = []
  selectedLayerId.value = l.id
}

/** 图层面板行点击：支持 Ctrl / 选择模式多选 */
function onLayerListClick(l, e) {
  if (booleanMode.value || (e && (e.ctrlKey || e.metaKey))) {
    toggleMulti(l)
    selectedLayerId.value = l.id
    tryOpenBooleanModal()
    return
  }
  multiSel.value = []
  selectedLayerId.value = l.id
}

function startBooleanPick() {
  // 总是弹窗：收集当前集合（多选 + 当前选中补足），弹窗内显示数量与提示
  let layers = [...multiSel.value]
  const cur = curLayer.value
  if (cur && !layers.includes(cur)) layers.push(cur)
  booleanMode.value = false
  booleanSel.value = layers
  showBooleanModal.value = true
}
function cancelBoolean() {
  booleanSel.value = []
  showBooleanModal.value = false
}
function runBoolean(op) {
  const layers = booleanSel.value
  showBooleanModal.value = false
  if (!layers || layers.length < 2) { message.warning('需要至少 2 个图层（弹窗内点「取消」，用 Ctrl 或选择模式多选）'); return }
  const results = combineShapes(layers, op)
  if (!results || !results.length) { message.warning('无法运算（需要形状图层；不重叠时差集/交集可能无结果）'); return }
  // 移除所有源图层，结果按连通区域拆分插入（并集/交集=1 个；异或/差集分离部分=多个）
  const idxs = layers.map(l => board.layers.indexOf(l)).filter(i => i >= 0)
  if (!idxs.length) return
  const insertIdx = Math.min(...idxs)
  idxs.sort((a, b) => b - a).forEach(i => board.layers.splice(i, 1))
  results.forEach((res, i) => {
    // 触发区域重置：结果图层无脚本（无自定义触发区），默认 = 可见区域（填充/描边可点，曲线图形天然贴合）
    const l = {
      ...newLayer('path'),
      ...res,
      name: results.length > 1 ? `运算结果${i + 1}` : '运算结果',
      color: layers[0].color || '#0078d4',
      script: { blocks: [] },
    }
    board.layers.splice(insertIdx + i, 0, l)
  })
  const first = board.layers[insertIdx]
  selectedLayerId.value = first ? first.id : null
  scriptLayerId.value = first ? first.id : null
  multiSel.value = []
  apply()
  message.success(results.length > 1 ? `✅ 已生成 ${results.length} 个独立图层（分离部分各自可移动/删除）` : '✅ 已合并为一个图层（可继续改填充/边框/动画，还能再参与运算）')
}

// ===== 文字转形状 =====
async function textToShapeNow() {
  const l = curLayer.value
  if (!l || l.type !== 'text') { message.warning('请先选中文字图层'); return }
  // 所选字体无 ttf（宋体/雅黑等系统 ttc）→ 转形状回退黑体，提前提示
  const fam = l.fontFamily || ''
  const noFile = FONTS.find(f => f.value === fam && !f.file)
  message.info(noFile ? `✒️ 正在转换（「${noFile.name}」无内嵌字形文件，将用黑体字形）...` : '✒️ 正在转换文字为形状...')
  const res = await textToShape(l)
  if (!res) { message.error('转换失败：字体加载失败或文字为空（F12 控制台看 [textToShape] 日志）'); return }
  const idx = board.layers.indexOf(l)
  const nl = { ...newLayer('path'), ...res, name: '文字形状', color: l.color || '#333333' }
  board.layers.splice(idx, 1, nl)
  selectedLayerId.value = nl.id
  apply()
  message.success('✅ 已转为形状路径（可参与布尔运算/动画）')
}

function addLayer(type) {
  const l = newLayer(type)
  board.layers.push(l)
  selectedLayerId.value = l.id
  scriptLayerId.value = l.id
  apply()
}
function removeLayer(id) {
  const idx = board.layers.findIndex(l => l.id === id)
  if (idx >= 0) board.layers.splice(idx, 1)
  if (selectedLayerId.value === id) selectedLayerId.value = null
  if (scriptLayerId.value === id) scriptLayerId.value = board.layers[0] ? board.layers[0].id : null
  apply()
}
function toggleVisible(l) { l.visible = l.visible === false ? true : false; apply() }
// 图层排序（遮挡关系：数组后面的在上层）
function moveLayer(id, dir) {
  const idx = board.layers.findIndex(l => l.id === id)
  const t = idx + dir
  if (idx < 0 || t < 0 || t >= board.layers.length) return
  const [it] = board.layers.splice(idx, 1)
  board.layers.splice(t, 0, it)
  apply()
}

// 画布拖拽
let dragLayer = null
function startDragLayer(l, e) {
  // 锚点模式：画布上只允许拖锚点，避免误抓到物体本体/选框把尺寸拖坏
  if (anchorTool.value) return
  // 绘制触发区域模式下：点图层也进入绘制（不拖拽图层）
  if (triggerDrawing.value) {
    startDrawTriggerArea(e)
    return
  }
  // 选择模式 / Ctrl：多选（mousedown 处理最稳，不依赖 click 是否触发）
  if (booleanMode.value || e.ctrlKey || e.metaKey) {
    toggleMulti(l)
    selectedLayerId.value = l.id
    tryOpenBooleanModal()
    return
  }
  selectedLayerId.value = l.id
  dragLayer = l
  const ox = l.x, oy = l.y
  // 统一拖拽内核：rAF 节流 + 移动阈值 + Esc 取消（回起点、不写回、不进撤销历史）
  startDrag(e, {
    onMove: (pt) => {
      l.x = Math.round(Math.min(board.width - 10, Math.max(0, ox + pt.x)))
      l.y = Math.round(Math.min(board.height - 10, Math.max(0, oy + pt.y)))
    },
    onCancel: () => {
      l.x = ox
      l.y = oy
      message.info('已取消拖拽（回到起点）')
    },
    onEnd: () => {
      dragLayer = null
      apply()
    },
  })
}
function onBgDown(e) {
  // 绘制自定义触发区域模式：拖拽画矩形
  if (triggerDrawing.value) { startDrawTriggerArea(e); return }
  selectedLayerId.value = null
}

// ===== 积木操作（加到当前脚本图层） =====
function addBlockToScript(type) {  const l = board.layers.find(x => x.id === scriptLayerId.value)
  if (!l) { message.warning('请先添加角色'); return }
  if (!l.script) l.script = { blocks: [] }
  if (type === 'onClick' || type === 'onAuto' || type === 'onHover') {
    l.script.blocks.push(newBlock(type))
  } else {
    let hat = l.script.blocks.find(b => ['onClick', 'onAuto', 'onHover'].includes(b.type))
    if (!hat) { hat = newBlock('onAuto'); l.script.blocks.push(hat) }
    if (!Array.isArray(hat.children)) hat.children = []
    hat.children.push(newBlock(type))
  }
  apply()
}

// ===== 预设：点击预设按钮 → 生成积木序列到拼装区（可二次修改） =====
function applyPreset(effect) {
  const l = board.layers.find(x => x.id === scriptLayerId.value)
  if (!l) { message.warning('请先添加角色'); return }
  const blocks = makePresetBlocks(effect)
  if (!blocks || !blocks.length) { message.warning('该效果是纯 CSS 特效，不能积木化，请到编辑器动画面板使用'); return }
  if (!l.script) l.script = { blocks: [] }
  let hat = l.script.blocks.find(b => ['onClick', 'onAuto', 'onHover'].includes(b.type))
  if (!hat) { hat = newBlock('onAuto'); l.script.blocks.push(hat) }
  if (!Array.isArray(hat.children)) hat.children = []
  hat.children.push(...blocks)
  apply()
  message.success('✅ 预设已生成积木，可改参数/顺序/循环')
}

// 本地图片上传（上传后加入画板 + 刷新图库）
const imgInput = ref(null)
function pickLocalImage() { imgInput.value && imgInput.value.click() }
async function onLocalImage(e) {
  const file = e.target.files && e.target.files[0]
  e.target.value = ''
  if (!file) return
  if (!/^image\//.test(file.type)) { message.warning('请选择图片文件'); return }
  const fd = new FormData()
  fd.append('file', file)
  try {
    const resp = await axios.post('/api/images/upload', fd)
    const url = resp.data.url || resp.data.filepath || ('/uploads/' + (resp.data.filename || ''))
    if (!url || url === '/uploads/') { message.error('上传失败：未返回图片地址'); return }
    const l = newLayer('image')
    l.src = url
    board.layers.push(l)
    selectedLayerId.value = l.id
    fitImageLayer(l, url)
    message.success('图片已加入画板')
    if (galleryVisible.value) loadGallery()
  } catch (err) {
    message.error('上传失败: ' + (err.response?.data?.detail || err.message))
  }
}

// 图片自适应：用 Image 加载获取真实宽高，保持比例缩放到画布内（≤80%），居中
function fitImageLayer(l, url) {
  const img = new Image()
  img.onload = () => {
    const bw = board.width, bh = board.height
    const maxW = bw * 0.8, maxH = bh * 0.8
    const ratio = Math.min(maxW / img.naturalWidth, maxH / img.naturalHeight, 1)
    l.w = Math.max(20, Math.round(img.naturalWidth * ratio))
    l.h = Math.max(20, Math.round(img.naturalHeight * ratio))
    l.x = Math.round((bw - l.w) / 2)
    l.y = Math.round((bh - l.h) / 2)
    apply()
  }
  img.src = url
}

// 图库选图
const galleryVisible = ref(false)
const galleryLoading = ref(false)
const galleryImgs = ref([])
async function loadGallery() {
  galleryLoading.value = true
  try {
    const r = await axios.get('/api/images')
    galleryImgs.value = r.data || []
  } catch { message.warning('加载图库失败') }
  finally { galleryLoading.value = false }
}
watch(galleryVisible, v => { if (v) loadGallery() })
function pickFromGallery(g) {
  const l = newLayer('image')
  l.src = g.filepath
  board.layers.push(l)
  selectedLayerId.value = l.id
  galleryVisible.value = false
  fitImageLayer(l, g.filepath)
  message.success('已从图库插入')
}

// 拖拽缩放：8 向手柄（边=单向拉伸，角=双向自由）；按住 Shift 或锁定比例 = 等比缩放
const resizeHandles = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w']
function startResizeLayer(l, hk, e) {
  e.stopPropagation()
  if (triggerDrawing.value || booleanMode.value) return // 绘制/选择模式：禁用缩放
  const o = { x: l.x, y: l.y, w: l.w, h: l.h }
  const ratio = o.h / o.w
  // 统一拖拽内核（rAF 节流）：缩放每帧最多算一次，治“迟钝 / 挂不上”
  startDrag(e, {
    threshold: 1,
    onMove: (pt, meta) => {
      const dx = pt.x, dy = pt.y
      const shift = !!(meta.ev && meta.ev.shiftKey)
      if (shift || l.lockRatio) {
        // 等比：以对角为锚，取主导轴
        let nw = o.w, nh = o.h
        if (hk.includes('e')) nw = o.w + dx
        if (hk.includes('s')) nh = o.h + dy
        if (hk.includes('w')) nw = o.w - dx
        if (hk.includes('n')) nh = o.h - dy
        const s = Math.max(nw / o.w, nh / o.h)
        nw = Math.max(16, o.w * s)
        nh = Math.max(16, o.h * s)
        if (hk.includes('w')) l.x = o.x + (o.w - nw)
        if (hk.includes('n')) l.y = o.y + (o.h - nh)
        l.w = Math.round(nw)
        l.h = Math.round(nh)
      } else {
        // 自由：边只拉一边，角双向独立
        if (hk.includes('e')) l.w = Math.max(10, o.w + dx)
        if (hk.includes('s')) l.h = Math.max(10, o.h + dy)
        if (hk.includes('w')) { l.w = Math.max(10, o.w - dx); l.x = o.x + (o.w - l.w) }
        if (hk.includes('n')) { l.h = Math.max(10, o.h - dy); l.y = o.y + (o.h - l.h) }
      }
    },
    onCancel: () => { l.x = o.x; l.y = o.y; l.w = o.w; l.h = o.h },
    onEnd: () => apply(),
  })
}

// 形状辅助：类型判断（全部形状含矩形/圆形，统一 SVG 渲染支持填充/边框）+ 舞台预览 HTML
const isShapeType = (t) => SHAPE_TYPES.includes(t)
function shapeHtml(l) {
  const w = l.w || 120, h = l.h || 90
  const attrs = shapeAttrs(l, w, h)
  const inner = l.type === 'path'
    ? `<path d="${l.pathD || ''}"${attrs}/>`
    : shapeSvg(l.type, w, h, l.color, l.radius).replace(/\/\s*>/g, `${attrs}/>`)
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" style="width:100%;height:100%;display:block;">${inner}</svg>`
}

// ===== 自定义触发区域：绘制模式 + 可视化 =====
const triggerDrawing = ref(false)
const draftRect = ref(null)

/** 找图层上 area='custom' 的触发帽子（onClick/onHover） */
function triggerHat(l) {
  const blocks = (l && l.script && l.script.blocks) || []
  return blocks.find(b => (b.type === 'onClick' || b.type === 'onHover') && b.params && b.params.area === 'custom') || null
}
/** 找图层上任意的触发帽子（onClick/onHover，不管 area） */
function anyTriggerHat(l) {
  const blocks = (l && l.script && l.script.blocks) || []
  return blocks.find(b => (b.type === 'onClick' || b.type === 'onHover')) || null
}
/** 自定义触发区域矩形（画板坐标），无则 null */
function triggerArea(l) {
  const hat = triggerHat(l)
  return hat && hat.params.areaRect && hat.params.areaRect.w > 0 ? hat.params.areaRect : null
}
/** 进入绘制模式：自动把帽子设为自定义（没有帽子自动加「当点击时」） */
function startTriggerDraw() {
  const l = curLayer.value
  if (!l) { message.warning('请先选中图层'); return }
  const blocks = (l.script && l.script.blocks) || []
  let hat = triggerHat(l)
  if (!hat) {
    hat = blocks.find(b => (b.type === 'onClick' || b.type === 'onHover'))
    if (!hat) {
      hat = newBlock('onClick')
      blocks.push(hat)
      if (!l.script) l.script = { blocks }
    }
    hat.params.area = 'custom'
    apply()
  }
  triggerDrawing.value = true
  message.info('🎯 在画布上拖拽绘制触发区域（松开保存）')
}
/** 清除自定义触发区域 */
function clearTriggerArea() {
  const l = curLayer.value
  const hat = triggerHat(l)
  if (hat) {
    hat.params.areaRect = null
    apply()
    message.success('已清除触发区域')
  }
}
/** 画布拖拽绘制（画板坐标） */
function startDrawTriggerArea(e) {
  const canvas = canvasEl.value
  if (!canvas) return
  const l = curLayer.value
  const hat = triggerHat(l)
  const rect = canvas.getBoundingClientRect()
  const sx = Math.min(Math.max(0, e.clientX - rect.left), board.width)
  const sy = Math.min(Math.max(0, e.clientY - rect.top), board.height)
  draftRect.value = { x: sx, y: sy, w: 0, h: 0 }
  const move = ev => {
    const cx = Math.min(Math.max(0, ev.clientX - rect.left), board.width)
    const cy = Math.min(Math.max(0, ev.clientY - rect.top), board.height)
    draftRect.value = { x: Math.min(sx, cx), y: Math.min(sy, cy), w: Math.abs(cx - sx), h: Math.abs(cy - sy) }
  }
  const up = () => {
    document.removeEventListener('mousemove', move)
    document.removeEventListener('mouseup', up)
    const d = draftRect.value
    draftRect.value = null
    if (hat && d && d.w > 5 && d.h > 5) {
      hat.params.areaRect = { x: Math.round(d.x), y: Math.round(d.y), w: Math.round(d.w), h: Math.round(d.h) }
      apply()
      message.success('✅ 已设置，保持编辑模式：可拖框移动、拉手柄调整、空白处重绘，点「完成」退出')
    } else {
      message.warning('区域太小，未保存（可继续拖拽）')
    }
    // 不退出编辑模式：持续可调整（triggerDrawing 保持 true）
  }
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}

/** 编辑模式：拖动区域框移动 */
function onTriggerAreaDown(l, e) {
  if (!triggerDrawing.value) return
  const area = triggerArea(l)
  if (!area) return
  const startX = e.clientX, startY = e.clientY
  const o = { x: area.x, y: area.y, w: area.w, h: area.h }
  const move = ev => {
    area.x = Math.max(0, Math.round(o.x + (ev.clientX - startX)))
    area.y = Math.max(0, Math.round(o.y + (ev.clientY - startY)))
  }
  const up = () => {
    document.removeEventListener('mousemove', move)
    document.removeEventListener('mouseup', up)
    apply()
  }
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}

/** 编辑模式：8 向手柄拉伸区域 */
function onTriggerResize(l, hk, e) {
  if (!triggerDrawing.value) return
  const area = triggerArea(l)
  if (!area) return
  const startX = e.clientX, startY = e.clientY
  const o = { x: area.x, y: area.y, w: area.w, h: area.h }
  const move = ev => {
    const dx = ev.clientX - startX, dy = ev.clientY - startY
    if (hk.includes('e')) area.w = Math.max(10, o.w + dx)
    if (hk.includes('s')) area.h = Math.max(10, o.h + dy)
    if (hk.includes('w')) { area.w = Math.max(10, o.w - dx); area.x = o.x + (o.w - area.w) }
    if (hk.includes('n')) { area.h = Math.max(10, o.h - dy); area.y = o.y + (o.h - area.h) }
  }
  const up = () => {
    document.removeEventListener('mousemove', move)
    document.removeEventListener('mouseup', up)
    apply()
  }
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}

// ===== 锚点：位置计算 + 画布拖拽（仅锚点工具激活时可拖） =====
function anchorPos(l) {
  const ox = l.originX !== undefined && l.originX !== '' ? Number(l.originX) : (l.w || 120) / 2
  const oy = l.originY !== undefined && l.originY !== '' ? Number(l.originY) : (l.h || 90) / 2
  return { x: Math.round(l.x + ox), y: Math.round(l.y + oy) }
}
function onAnchorDown(l, e) {
  if (triggerDrawing.value) { startDrawTriggerArea(e); return } // 绘制模式：锚点拖拽也让位
  if (booleanMode.value) return
  if (!anchorTool.value) return // 未激活工具：不响应拖拽（只显示位置）
  const canvas = canvasEl.value
  if (!canvas) return
  const rect = canvas.getBoundingClientRect()
  const move = ev => {
    l.originX = Math.round(ev.clientX - rect.left - l.x)
    l.originY = Math.round(ev.clientY - rect.top - l.y)
  }
  const up = () => {
    document.removeEventListener('mousemove', move)
    document.removeEventListener('mouseup', up)
    apply()
  }
  document.addEventListener('mousemove', move)
  document.addEventListener('mouseup', up)
}

// ===== 画板设置 =====
function onRatio() {
  const r = { '16:9': [640, 360], '1:1': [480, 480], '9:16': [360, 640], custom: [board.width, board.height] }
  const wh = r[board.ratio]
  if (wh) { board.width = wh[0]; board.height = wh[1] }
  apply()
}

// ===== 应用 / 预览 / 导出 =====
/** 兜底：选中路径丢失时，找文档里第一个动画画板积木 */
function fallbackBoardPos() {
  try {
    const ed = editorStore.editor
    if (!ed || !ed.view) return null
    const tree = collectSectionTree(ed)
    const item = tree.find(t => t.anim && t.anim.type === 'scratchboard')
    return item && typeof item.pos === 'number' ? item.pos : null
  } catch { return null }
}
// ===== 工作台内的多步撤销（Ctrl+Z / Ctrl+Shift+Z）=====
// 思路：apply() 每次改动都会被调用；这里保存“改动前的状态”，按手势合并
// （400ms 内的连续调用算一步 → 一次拖拽/一次调参 = 一步撤销）
const undoStack = ref([])
const redoStack = ref([])
const UNDO_LIMIT = 40
let lastApplyAt = 0
let lastPushed = null
function snapLayers() { return JSON.parse(JSON.stringify(board.layers)) }
function recordBeforeChange(force) {
  const now = Date.now()
  const windowMs = feelNum('undoCoalesceMs', FEEL_DEFAULTS.undoCoalesceMs)
  if (!force) {
    if (now - lastApplyAt < windowMs) { lastApplyAt = now; return }
  }
  lastApplyAt = now
  const cur = snapLayers()
  if (lastPushed === null) { lastPushed = cur; return }
  if (JSON.stringify(lastPushed) === JSON.stringify(cur)) return
  undoStack.value.push({ layers: lastPushed, sel: selectedLayerId.value })
  if (undoStack.value.length > UNDO_LIMIT) undoStack.value.shift()
  redoStack.value = []
  lastPushed = cur
}
function apply() {
  recordBeforeChange()
  applyNow()
}
function undoStudio() {
  recordBeforeChange(true)
  const snap = undoStack.value.pop()
  if (!snap) return false
  redoStack.value.push({ layers: snapLayers(), sel: selectedLayerId.value })
  board.layers.splice(0, board.layers.length, ...snap.layers)
  selectedLayerId.value = (snap.sel && snap.layers.some(l => l.id === snap.sel)) ? snap.sel : null
  multiSel.value = []
  lastPushed = snapLayers()
  applyNow()
  return true
}
function redoStudio() {
  const snap = redoStack.value.pop()
  if (!snap) return false
  undoStack.value.push({ layers: snapLayers(), sel: selectedLayerId.value })
  board.layers.splice(0, board.layers.length, ...snap.layers)
  selectedLayerId.value = (snap.sel && snap.layers.some(l => l.id === snap.sel)) ? snap.sel : null
  multiSel.value = []
  lastPushed = snapLayers()
  applyNow()
  return true
}
// 每次打开工作台重新开始一段历史
watch(() => props.visible, (v) => {
  if (v) { undoStack.value = []; redoStack.value = []; lastPushed = snapLayers(); lastApplyAt = 0 }
})
// allowUndo：true 时本次同步会往编辑器自定义撤销栈压一帧（仅"应用到文章"用）。
// B8（休整批B，DSH P1-11）：原来 apply() 的每次同步都经 updateBlockByPath → pushUndo
// 压编辑器栈，与工作台自己的 undoStack 双栈同增——关闭工作台后 Ctrl+Z 撤出一串
// 工作台中间态。现在拖动/微调/工作台内 undo/redo 一律 noUndo，整个会话只在
// 「应用到文章」压一帧 → 关闭后 Ctrl+Z 一步撤掉整个会话。
function applyNow(allowUndo = false) {
  // 一次更新（style + anim 合并，避免两次编辑器重建卡顿）
  let path = editorStore.getActivePath()
  if (!path) {
    const p = fallbackBoardPos()
    if (p !== null) { path = [p]; editorStore.activeSectionPos = p }
  }
  if (!path) { log('SCRATCH_APPLY_NO_PATH', {}); return false }
  const ok = editorStore.updateBlockByPath(path, {
    // 背景透明：应用到文章后只显示元素（背景色仅工作台预览用）
    style: `position:relative;width:100%;max-width:640px;aspect-ratio:${board.width}/${board.height};overflow:hidden;border-radius:8px;`,
    anim: JSON.parse(JSON.stringify(board)),
  }, allowUndo ? {} : { noUndo: true })
  if (!ok) log('SCRATCH_APPLY_FAIL', { path: Array.isArray(path) ? path.join('.') : String(path) })
  return ok
}
function applyToArticle() {
  try {
    // B8：先记工作台历史帧（force），再以 allowUndo 同步——整个工作台会话
    // 只在"应用到文章"这一刻往编辑器撤销栈压一帧。
    recordBeforeChange(true)
    // 会审补（2026-10-25）：applyNow 在"没有选中积木/SET 失败"时返回 false，
    // 原来忽略返回值照样弹「✅ 已应用到文章」→ 用户以为存上了、其实什么都没写。
    const ok = applyNow(true)
    if (!ok) {
      message.warning('没有找到可应用的目标积木 —— 请先在编辑器里选中一块，或从图层里选一层')
      log('SCRATCH_APPLY_NO_TARGET', {})
      return
    }
    emit('applied')
    message.success('✅ 已应用到文章')
  } catch (err) {
    message.error('❌ 应用失败: ' + (err && err.message ? err.message : err))
    log('SCRATCH_APPLY_ERROR', { err: String(err && err.stack || err) })
  } finally {
    close() // 无论成功失败都关闭面板，回编辑器看效果
  }
}
function previewNow() {
  // 预览只渲染本地数据（SMIL：所见即所得 = 公众号效果）；先卸载再挂载强制重建
  previewing.value = false
  previewHtml.value = scratchToSvg(board)
  nextTick(() => {
    previewing.value = true
    // 等预览层真正挂载 + v-html 渲染完再绑定
    nextTick(() => {
      const boardEl = document.querySelector('.ss-preview-board')
      const svg = boardEl && boardEl.querySelector('svg')
      const animCount = svg ? svg.querySelectorAll('animateTransform, animate').length : 0
      log('PREVIEW_SVG_CHECK', { hasSvg: !!svg, animCount })
      if (boardEl) attachPreviewClick(boardEl)
      // 调试：document 级捕获点击，看事件到底到哪（排查点击被拦截）
      if (!window._scratchDbg) {
        const dbg = (e) => {
          try {
            const t = e.target
            log('DBG_POINTER', { ev: e.type, tag: t && t.tagName, cls: t && t.className ? String(t.className).slice(0, 40) : '', inPreview: !!(t && t.closest && t.closest('.ss-preview')), hasAnim: !!(t && t.querySelector && t.querySelector('animateTransform,animate')) })
          } catch {}
        }
        document.addEventListener('mouseup', dbg, true)
        document.addEventListener('click', dbg, true)
        window._scratchDbg = dbg
      }
    })
  })
}

/**
 * 预览点击兜底：SMIL begin="click" 的事件基触发在编辑器环境不可靠（mousedown 被 preventDefault/stop 干扰，
 * click 可能不派发；公众号粘贴 SVG 同理有风险）。用一定派发的 mouseup + click 双监听，
 * 点击元素 → 找其 SMIL 动画 → beginElement() 手动重启。导出仍是纯 SMIL，不受影响。
 * ⚠️ 只用 :scope > 匹配"动画直接宿主"（点击空白处不会误触发；自定义触发区由宿主 g 承载）
 */
function attachPreviewClick(boardEl) {
  const restart = (e) => {
    let el = e.target
    let depth = 0
    while (el && el !== boardEl && depth++ < 8) {
      const anims = el.querySelectorAll ? el.querySelectorAll(':scope > animateTransform, :scope > animate') : []
      if (anims.length) {
        anims.forEach(a => { try { a.beginElement() } catch {} })
        log('PREVIEW_CLICK', { tag: el.tagName, hasAnim: anims.length })
        return
      }
      el = el.parentElement
    }
  }
  boardEl.addEventListener('mouseup', restart)
  boardEl.addEventListener('click', restart) // 双保险（click 若正常派发也会触发）
}
function closePreview() { previewing.value = false }
function exportCode() {
  apply()
  const inner = scratchToSvg(board)
  const style = `position:relative;width:100%;max-width:640px;aspect-ratio:${board.width}/${board.height};overflow:hidden;background:${board.bg};border-radius:8px;`
  const html = `<section style="${style}">${inner}</section>`
  navigator.clipboard.writeText(html).then(() => message.success('✅ 公众号代码已复制（SVG + SMIL 动画，微信白名单兼容）')).catch(() => message.warning('复制失败'))
  log('SCRATCH_EXPORT', { layers: board.layers.length })
}
function close() {
  previewing.value = false
  emit('update:visible', false)
}

// ===== 打开：载入 =====
function open() {
  const a = editorStore.getActiveSectionAnim()
  if (a && (a.type === 'scratchboard' || a.type === 'scene')) {
    board.id = a.id || board.id
    board.ratio = a.ratio || '16:9'
    board.bg = a.bg || '#ffffff'
    board.width = a.width || 640
    board.height = a.height || 360
    board.layers = (a.layers || []).map(l => ({
      ...l,
      script: l.script || { blocks: [] },
    }))
    syncUidCounter() // 载入后同步 id 计数器：避免新图层 id 与已有图层冲突（v-for key 冲突会渲染错乱/粘连）
  } else {
    board.layers = []
  }
  selectedLayerId.value = board.layers[0] ? board.layers[0].id : null
  scriptLayerId.value = board.layers[0] ? board.layers[0].id : null
}

/** 同步图层 id 计数器：取现有图层 id（lyN）的最大序号，新 id 从其后递增，保证唯一 */
function syncUidCounter() {
  let max = 0
  board.layers.forEach(l => {
    const m = /^ly(\d+)$/.exec(String(l.id || ''))
    if (m) max = Math.max(max, parseInt(m[1], 10))
  })
  uidCounter = max
}
watch(() => props.visible, v => { if (v) open() })
// ===== 键盘：Delete/Backspace 删选中元素；Ctrl+Z 还原刚删的（防误删） =====
// window 捕获阶段：先于编辑器全局的 document 捕获处理器，
// 免得在积木画板里按 Delete 把正文里选中的积木删掉
// ===== 键盘：Delete/Backspace 删选中元素；Ctrl+Z / Ctrl+Shift+Z 多步撤销重做 =====
function isTypingEl(el) {
  return !!el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT' || el.isContentEditable === true)
}
function onStudioKeydown(e) {
  if (!props.visible) return
  // B8（休整批B，DSH P1-11）：工作台可见但处于预览态时，Ctrl+Z 必须在这里吞掉。
  // 原写法 `!props.visible || previewing.value` 直接 return 且不做任何拦截 →
  // 事件继续流到编辑器挂在 document 的 capture 处理器 → 预览态按 Ctrl+Z
  // 把文章正文撤了（用户心智在预览里，不该动正文）。window capture 先于
  // document capture，这里拦得住。
  if (previewing.value) {
    if ((e.ctrlKey || e.metaKey) && (e.key === 'z' || e.key === 'Z')) {
      e.preventDefault()
      e.stopPropagation()
    }
    return
  }
  if (isTypingEl(document.activeElement)) return
  if ((e.ctrlKey || e.metaKey) && (e.key === 'z' || e.key === 'Z')) {
    e.preventDefault()
    e.stopPropagation()
    const ok = e.shiftKey ? redoStudio() : undoStudio()
    if (ok) message.success(e.shiftKey ? '已重做' : '已撤销')
    return
  }
  // 方向键微调选中元素（B3）：←→ 改 x、↑↓ 改 y；Shift = 10px
  if (!e.ctrlKey && !e.metaKey && !e.altKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight' || e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
    const l = curLayer.value
    if (!l) return
    e.preventDefault()
    e.stopPropagation()
    const step = e.shiftKey
      ? feelNum('nudgeStepShift', FEEL_DEFAULTS.nudgeStepShift)
      : feelNum('nudgeStep', FEEL_DEFAULTS.nudgeStep)
    if (e.key === 'ArrowLeft') l.x = Math.max(0, (Number(l.x) || 0) - step)
    else if (e.key === 'ArrowRight') l.x = (Number(l.x) || 0) + step
    else if (e.key === 'ArrowUp') l.y = Math.max(0, (Number(l.y) || 0) - step)
    else l.y = (Number(l.y) || 0) + step
    apply() // 走 apply → 自动进撤销历史（400ms 内连按合并成一步）
    return
  }
  if (e.key !== 'Delete' && e.key !== 'Backspace') return
  const l = curLayer.value
  if (!l) return
  e.preventDefault()
  e.stopPropagation()
  const nm = l.name || '元素'
  removeLayer(l.id)
  message.success('已删除：' + nm + '（Ctrl+Z 可撤销）')
}
window.addEventListener('keydown', onStudioKeydown, true)
onBeforeUnmount(() => { window.removeEventListener('keydown', onStudioKeydown, true) })
</script>

<style scoped>
.ss {
  position: fixed;
  top: 8px; left: 8px; right: 8px; bottom: 8px;
  background: #1e1e1e;
  border: 1px solid #3a3a3a;
  border-radius: 12px;
  box-shadow: 0 8px 40px rgba(0,0,0,0.5);
  z-index: 99990;
  display: flex;
  flex-direction: column;
  font-size: 12px;
  color: #ccc;
  overflow: hidden;
}
.ss-top { display: flex; align-items: center; justify-content: space-between; padding: 8px 14px; background: #252525; border-bottom: 1px solid #333; }
.ss-title { font-weight: 700; color: #fff; font-size: 13px; }
.ss-tools { display: flex; gap: 6px; }
.ss-tools-tip { color: #ffd9a8; font-size: 11px; align-self: center; }
.ss-btn { padding: 5px 12px; border: 1px solid #444; border-radius: 6px; background: #2d2d2d; font-size: 12px; cursor: pointer; color: #ccc; }
.ss-btn:hover { border-color: #0078d4; color: #fff; }
.ss-btn.active { background: #0f3554; border-color: #ff8a3c; color: #ffd9a8; }
.ss-btn-primary { background: #0078d4; border-color: #0078d4; color: #fff; }
.ss-btn-close { border-color: #5c2b2b; color: #ff8a8a; }
.ss-bar { display: flex; align-items: center; gap: 6px; padding: 6px 14px; background: #232323; border-bottom: 1px solid #333; color: #888; flex-wrap: wrap; }
.ss-input { padding: 3px 6px; border: 1px solid #444; border-radius: 5px; background: #1e1e1e; color: #eee; font-size: 12px; outline: none; }
.ss-num { width: 56px; }
.ss-color { width: 32px; height: 24px; padding: 0; border: 1px solid #444; border-radius: 4px; background: #1e1e1e; }
.ss-hint { color: #555; font-size: 10px; }

.ss-body { flex: 1; min-height: 0; display: flex; }
/* 右侧属性栏 */
.ss-props {
  flex-shrink: 0;
  padding: 8px 12px;
  background: #232323; border-left: 1px solid #333;
  overflow-y: auto;
}
.ss-props-title { color: #fff; font-weight: 700; font-size: 12px; margin-bottom: 8px; }
.ss-props-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; margin-bottom: 5px; }
.ss-f { display: flex; align-items: center; gap: 4px; margin-bottom: 5px; color: #aaa; }
.ss-f > span { width: 36px; flex-shrink: 0; color: #888; }
.ss-f input, .ss-f select {
  flex: 1; min-width: 0; padding: 3px 6px;
  border: 1px solid #444; border-radius: 5px;
  background: #1e1e1e; color: #eee; font-size: 12px; outline: none;
}
.ss-f input:focus { border-color: #0078d4; }
.ss-f input[type="color"] { padding: 0; height: 26px; flex: 0 0 40px; }
.ss-chk { display: flex; align-items: center; gap: 6px; color: #aaa; margin-bottom: 5px; }
.ss-chk-inline { display: inline-flex; align-items: center; gap: 3px; color: #aaa; font-size: 11px; margin-left: 4px; cursor: pointer; }
.ss-chk-inline input { width: auto; }
.ss-unit { color: #666; font-size: 11px; }
.ss-props-empty { color: #666; text-align: center; padding: 20px 4px; line-height: 1.8; font-size: 12px; }
.ss-props-tip { color: #555; font-size: 10px; margin-top: 10px; line-height: 1.6; }
.ss-lib { flex-shrink: 0; overflow-y: auto; background: #232323; border-right: 1px solid #333; }
/* 垂直分割条（积木库/画布之间） */
.ss-resizer-v {
  width: 4px; flex-shrink: 0; cursor: col-resize;
  background: #2a2a2a; border-left: 1px solid #333; border-right: 1px solid #333;
}
.ss-resizer-v:hover { background: #0078d4; }
.ss-mid { flex: 1; min-width: 0; display: flex; flex-direction: column; padding: 8px 12px; overflow-y: auto; }
.ss-canvas-wrap { display: flex; justify-content: center; padding: 10px 0; flex: 1; min-height: 0; overflow: auto; }
.ss-canvas { position: relative; border-radius: 6px; box-shadow: 0 4px 24px rgba(0,0,0,0.5); overflow: hidden; flex-shrink: 0; }
.ss-canvas.ss-canvas-draw { cursor: crosshair; outline: 2px solid #ff8a3c; outline-offset: 2px; }
.ss-cl { position: absolute; box-sizing: border-box; cursor: move; }
.ss-cl.selected { outline: 2px solid #0078d4; outline-offset: 1px; }
.ss-cl.hidden { outline: 1px dashed #999; opacity: 0.35; }
/* 锚点模式：选框变虚线、光标不再是移动，提示“这里只调锚点” */
.ss-cl.ss-anchor-mode { cursor: default; }
.ss-cl.ss-anchor-mode.selected { outline-style: dashed; }
.ss-resize-handle {
  position: absolute;
  width: 9px; height: 9px;
  background: #0078d4; border: 1px solid #fff;
  border-radius: 2px;
  z-index: 110;
}
/* 8 向手柄位置 */
.ss-rh-nw { left: -5px; top: -5px; cursor: nwse-resize; }
.ss-rh-n  { left: 50%; top: -5px; margin-left: -5px; cursor: ns-resize; }
.ss-rh-ne { right: -5px; top: -5px; cursor: nesw-resize; }
.ss-rh-e  { right: -5px; top: 50%; margin-top: -5px; cursor: ew-resize; }
.ss-rh-se { right: -5px; bottom: -5px; cursor: nwse-resize; }
.ss-rh-s  { left: 50%; bottom: -5px; margin-left: -5px; cursor: ns-resize; }
.ss-rh-sw { left: -5px; bottom: -5px; cursor: nesw-resize; }
.ss-rh-w  { left: -5px; top: 50%; margin-top: -5px; cursor: ew-resize; }
/* 图库弹窗 */
.ss-gal-mask { position: fixed; inset: 0; background: rgba(0,0,0,.55); z-index: 1000; display: flex; align-items: center; justify-content: center; }
.ss-gal { width: 560px; max-width: 92vw; max-height: 78vh; background: #1e1e1e; border: 1px solid #444; border-radius: 10px; display: flex; flex-direction: column; overflow: hidden; }
.ss-gal-head { display: flex; align-items: center; gap: 10px; padding: 10px 14px; border-bottom: 1px solid #333; }
.ss-gal-title { color: #eee; font-weight: 700; font-size: 14px; flex: 1; }
.ss-gal-upload { padding: 4px 12px; border: 1px solid #4caf50; border-radius: 5px; background: #2d2d2d; color: #8fd98f; cursor: pointer; }
.ss-gal-close { border: none; background: none; color: #999; font-size: 16px; cursor: pointer; }
.ss-gal-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; padding: 12px; overflow-y: auto; }
.ss-gal-item { border: 1px solid #333; border-radius: 6px; overflow: hidden; cursor: pointer; background: #232323; text-align: center; }
.ss-gal-item:hover { border-color: #0078d4; }
.ss-gal-item img { width: 100%; height: 96px; object-fit: cover; display: block; background: #111; }
.ss-gal-item span { display: block; font-size: 11px; color: #999; padding: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ss-gal-empty { color: #666; text-align: center; padding: 40px 10px; }
.ss-ph { width: 100%; height: 100%; background: #e8eefb; display: flex; align-items: center; justify-content: center; font-size: 22px; color: #999; }
.ss-tx { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; text-align: center; overflow: hidden; box-sizing: border-box; }
.ss-sh { width: 100%; height: 100%; }
.ss-svg { width: 100%; height: 100%; overflow: hidden; }
.ss-svg :deep(svg) { width: 100%; height: 100%; display: block; }
.ss-script-tag {
  position: absolute; top: -10px; right: -6px;
  background: #9966ff; color: #fff;
  font-size: 10px; border-radius: 4px; padding: 0 4px;
  pointer-events: none;
}
/* 锚点准星标记 */
.ss-anchor {
  position: absolute;
  width: 18px; height: 18px;
  transform: translate(-50%, -50%);
  z-index: 120;
  cursor: move;
  pointer-events: auto;
}
.ss-anchor.locked { cursor: default; }
.ss-anchor-dot {
  position: absolute; left: 50%; top: 50%;
  width: 10px; height: 10px; margin: -5px 0 0 -5px;
  border: 1.5px solid #ff8a3c; border-radius: 50%;
  background: rgba(255,138,60,0.28);
  box-sizing: border-box;
}
.ss-anchor-h, .ss-anchor-v {
  position: absolute; background: #ff8a3c; opacity: 0.85;
}
.ss-anchor-h { left: -9px; top: 50%; width: 36px; height: 1.5px; margin-top: -0.75px; }
.ss-anchor-v { top: -9px; left: 50%; width: 1.5px; height: 36px; margin-left: -0.75px; }
.ss-anchor.locked .ss-anchor-dot { border-color: #b98a5a; background: rgba(185,138,90,0.2); }
.ss-anchor.locked .ss-anchor-h, .ss-anchor.locked .ss-anchor-v { background: #b98a5a; }
/* 自定义触发区域可视化（半透明虚线框） */
.ss-trigger-area {
  position: absolute;
  border: 2px dashed #ff8a3c;
  background: rgba(255, 138, 60, 0.15);
  pointer-events: none;
  z-index: 115;
  box-sizing: border-box;
}
.ss-trigger-edit { pointer-events: auto; cursor: move; border-style: solid; background: rgba(255,138,60,0.22); }
.ss-trigger-draft { border-style: solid; background: rgba(255, 138, 60, 0.25); }
/* 布尔拾取高亮 + 弹窗按钮 */
.ss-boolean-sel { outline: 2px solid #ff8a3c !important; outline-offset: 1px; }
.ss-boolean-op {
  padding: 8px 12px; border: 1px solid #4c97ff; border-radius: 8px;
  background: #2d3a52; color: #cfe3ff; font-size: 13px; cursor: pointer;
}
.ss-boolean-op:hover { background: #3a5a8a; color: #fff; }
.ss-boolean-cancel { border-color: #555; background: #2d2d2d; color: #aaa; }
/* 区域拉伸手柄 */
.ss-trigger-h {
  position: absolute;
  width: 8px; height: 8px;
  background: #ff8a3c; border: 1px solid #fff;
  border-radius: 2px;
}
.ss-th-nw { left: -5px; top: -5px; cursor: nwse-resize; }
.ss-th-n  { left: 50%; top: -5px; margin-left: -4px; cursor: ns-resize; }
.ss-th-ne { right: -5px; top: -5px; cursor: nesw-resize; }
.ss-th-e  { right: -5px; top: 50%; margin-top: -4px; cursor: ew-resize; }
.ss-th-se { right: -5px; bottom: -5px; cursor: nwse-resize; }
.ss-th-s  { left: 50%; bottom: -5px; margin-left: -4px; cursor: ns-resize; }
.ss-th-sw { left: -5px; bottom: -5px; cursor: nesw-resize; }
.ss-th-w  { left: -5px; top: 50%; margin-top: -4px; cursor: ew-resize; }

.ss-layers { flex-shrink: 0; overflow-y: auto; background: #232323; border-right: 1px solid #333; padding: 8px; display: flex; flex-direction: column; gap: 6px; align-items: stretch; }
.ss-layers-actions { display: flex; flex-direction: column; gap: 6px; border-bottom: 1px solid #333; padding-bottom: 8px; margin-bottom: 4px; }
.ss-label { color: #999; font-size: 11px; }
.ss-add-layer { padding: 3px 10px; border: 1px solid #4caf50; border-radius: 5px; background: #2d2d2d; color: #8fd98f; font-size: 11px; cursor: pointer; text-align: left; }
/* 形状下拉菜单 */
.ss-shape-wrap { position: relative; }
.ss-shape-drop {
  position: absolute; top: 100%; left: 0; z-index: 200;
  background: #232323; border: 1px solid #444; border-radius: 8px;
  padding: 6px; width: 172px;
  display: grid; grid-template-columns: 1fr 1fr; gap: 4px;
  box-shadow: 0 6px 20px rgba(0,0,0,0.5);
}
.ss-shape-item {
  display: flex; align-items: center; gap: 6px;
  padding: 5px 8px; border: 1px solid #3a3a3a; border-radius: 5px;
  background: #2d2d2d; color: #ddd; font-size: 11px; cursor: pointer;
}
.ss-shape-item:hover { border-color: #0078d4; color: #fff; }
.ss-shape-ic { width: 16px; text-align: center; color: #ffd9a8; }
/* 宽高锁定按钮 */
.ss-lock-btn {
  width: 100%; margin-bottom: 5px;
  padding: 4px 0; border: 1px solid #444; border-radius: 5px;
  background: #2d2d2d; color: #aaa; font-size: 11px; cursor: pointer;
}
.ss-lock-btn:hover { border-color: #0078d4; }
.ss-lock-btn.on { background: #0f3554; border-color: #ff8a3c; color: #ffd9a8; }
.ss-li { display: flex; align-items: center; gap: 5px; padding: 3px 8px; border-radius: 5px; background: #2a2a2a; color: #bbb; cursor: pointer; }
.ss-li.active { background: #0f3554; color: #fff; }
.ss-li-multi { outline: 1px solid #ff8a3c; }
.ss-li-eye { border: none; background: none; color: #4caf50; cursor: pointer; font-size: 10px; }
.ss-li-eye.off { color: #666; }
.ss-li-type { opacity: 0.7; }
.ss-li-name { max-width: 110px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ss-li-del { border: none; background: none; color: #666; cursor: pointer; }
.ss-li-del:hover { color: #ff8a8a; }
.ss-li-ops { display: flex; gap: 2px; }
.ss-li-btn {
  border: none; background: #2d2d2d; color: #999;
  border-radius: 3px; font-size: 10px; width: 18px; height: 18px; cursor: pointer;
}
.ss-li-btn:hover { background: #0078d4; color: #fff; }
.ss-li-empty { color: #555; font-size: 11px; }

.ss-scripts { flex-shrink: 0; display: flex; flex-direction: column; background: #1a1a1a; border-top: 1px solid #333; }
/* 水平分割条（画布/拼装区之间） */
.ss-resizer-h {
  height: 5px; flex-shrink: 0; cursor: row-resize;
  background: #2a2a2a; border-top: 1px solid #333; border-bottom: 1px solid #333;
}
.ss-resizer-h:hover { background: #0078d4; }
.ss-stabs { display: flex; gap: 4px; padding: 5px 10px; background: #232323; border-bottom: 1px solid #333; overflow-x: auto; }
.ss-stab { padding: 3px 12px; border: 1px solid #444; border-radius: 5px 5px 0 0; background: #2d2d2d; color: #aaa; font-size: 11px; cursor: pointer; white-space: nowrap; }
.ss-stab.active { background: #0f3554; border-color: #0078d4; color: #fff; }
.ss-stabs-empty { color: #555; font-size: 11px; padding: 4px; }
.ss-stab-body { flex: 1; min-height: 0; }
.ss-preview {
  position: absolute; top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(0,0,0,0.75);
  z-index: 50;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 10px;
}
.ss-preview-board {
  position: relative;
  border-radius: 8px;
  box-shadow: 0 8px 40px rgba(0,0,0,0.6);
  overflow: hidden;
}
.ss-preview-close {
  padding: 5px 18px; border: 1px solid #444; border-radius: 6px;
  background: #2d2d2d; color: #fff; cursor: pointer;
}
.ss-preview-tip { color: #999; font-size: 11px; }
</style>
