<template>
  <teleport to="body">
    <div
      v-if="visible"
      class="ctx-menu-overlay"
      @mousedown="close"
      @contextmenu.prevent="close"
    >
      <div
        class="ctx-menu"
        :style="menuStyle"
        @mousedown.stop
        @contextmenu.prevent
      >
        <!-- ===== 统一右键菜单：图片/积木/文本 共用一个框 ===== -->

        <!-- 编辑图片：命中图片时亮，否则灰（用户设计：非图片置灰） -->
        <div class="ctx-item" :class="{ disabled: !canEditImage }" @click="canEditImage && editImage()">
          <span class="ctx-icon">✏️</span>
          <span>编辑图片</span>
          <span v-if="!canEditImage" class="ctx-disabled-tip">右键图片时可用</span>
        </div>

        <!-- 编辑文本/进入积木编辑：命中积木时亮（进入内部文字编辑），纯文本置灰 -->
        <div class="ctx-item" :class="{ disabled: !canEditText }" @click="canEditText && editText()">
          <span class="ctx-icon">✏️</span>
          <span>编辑文本</span>
          <span v-if="!canEditText" class="ctx-disabled-tip">右键积木时可用</span>
        </div>

        <div class="ctx-sep"></div>

        <!-- 剪贴板通用组（行为按上下文智能分发：图片→复制图片，积木→复制积木，文本→复制文本） -->
        <div class="ctx-item" @click="smartCut">
          <span class="ctx-icon">✂️</span>
          <span>剪切</span>
          <span class="ctx-shortcut">Ctrl+X</span>
        </div>
        <div class="ctx-item" @click="smartCopy">
          <span class="ctx-icon">📋</span>
          <span>复制</span>
          <span class="ctx-shortcut">Ctrl+C</span>
        </div>
        <div class="ctx-item" @click="paste">
          <span class="ctx-icon">📌</span>
          <span>粘贴</span>
          <span class="ctx-shortcut">Ctrl+V</span>
        </div>

        <!-- 删除：图片/积木命中时亮，纯文本置灰（文本删除用键盘） -->
        <div class="ctx-item danger" :class="{ disabled: !canDelete }" @click="canDelete && smartDelete()">
          <span class="ctx-icon">🗑️</span>
          <span>删除</span>
          <span v-if="!canDelete" class="ctx-disabled-tip">图片/积木时可用</span>
        </div>

        <div class="ctx-sep"></div>

        <!-- 格式组（文本场景） -->
        <div class="ctx-item" @click="openFormatPanel">
          <span class="ctx-icon">🔤</span>
          <span>字体...</span>
        </div>
        <div class="ctx-item" @click="openFormatPanel">
          <span class="ctx-icon">📐</span>
          <span>段落...</span>
        </div>

        <div class="ctx-sep"></div>

        <!-- 样式 -->
        <div class="ctx-item" @click="toggleBold">
          <span class="ctx-icon"><b>B</b></span>
          <span>加粗</span>
          <span class="ctx-shortcut">Ctrl+B</span>
        </div>
        <div class="ctx-item" @click="toggleItalic">
          <span class="ctx-icon"><i>I</i></span>
          <span>斜体</span>
          <span class="ctx-shortcut">Ctrl+I</span>
        </div>
        <div class="ctx-item" @click="toggleUnderline">
          <span class="ctx-icon"><u>U</u></span>
          <span>下划线</span>
          <span class="ctx-shortcut">Ctrl+U</span>
        </div>

        <div class="ctx-sep"></div>

        <!-- 列表 -->
        <div class="ctx-item" @click="toggleBulletList">
          <span class="ctx-icon">•</span>
          <span>项目符号</span>
        </div>
        <div class="ctx-item" @click="toggleOrderedList">
          <span class="ctx-icon">1.</span>
          <span>编号</span>
        </div>

        <div class="ctx-sep"></div>

        <!-- 链接 -->
        <div class="ctx-item" @click="isLink ? removeLink() : addLink()">
          <span class="ctx-icon">🔗</span>
          <span>{{ isLink ? '移除链接' : '插入链接' }}</span>
        </div>

        <!-- 表格操作 -->
        <template v-if="isInTable">
          <div class="ctx-sep"></div>
          <div class="ctx-item" @click="addTableRow">
            <span class="ctx-icon">➕</span>
            <span>插入行</span>
          </div>
          <div class="ctx-item" @click="addTableCol">
            <span class="ctx-icon">➕</span>
            <span>插入列</span>
          </div>
          <div class="ctx-item danger" @click="deleteTableRow">
            <span class="ctx-icon">✖️</span>
            <span>删除行</span>
          </div>
        </template>

        <div class="ctx-sep"></div>

        <!-- 存为自定义组件（P5）：右键任何积木都能把它连结构存进「我的组件」，
             以后插入的是**可再编辑的积木**，不再是死的 HTML 快照 -->
        <div class="ctx-item" :class="{ disabled: !canEditText }" @click="canEditText && saveAsComponent()">
          <span class="ctx-icon">📦</span>
          <span>存为自定义组件…</span>
          <span v-if="!canEditText" class="ctx-disabled-tip">右键积木时可用</span>
        </div>

        <div class="ctx-sep"></div>

        <!-- 清除格式 -->
        <div class="ctx-item" @click="clearFormat">
          <span class="ctx-icon">🧹</span>
          <span>清除格式</span>
        </div>
      </div>
    </div>
  </teleport>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onBeforeUnmount } from 'vue'
import { useEditorStore } from '../../stores/editor'
import { collectSectionTree, getByPath, removeImgBySrc, serializeSectionData } from './sectionTree.js'
import { isPointInsideVisual } from '../../utils/overlayPlace.js'
import { log } from '../../utils/opLog.js'
import { isEditingInsideBlock, inlineExec } from '../../utils/inlineEdit.js'
import userSettings from '../../utils/userSettings.js'
import { useMessage } from 'naive-ui'

/** 「我的组件」存储键（与 ComponentLibraryPanel / TemplateLibrary 共用同一份） */
const MY_COMPONENTS_KEY = 'my_components'
const message = useMessage()

const props = defineProps({
  editor: { type: Object, required: true },
})

const emit = defineEmits(['openFormat', 'edit-image', 'paste-html'])

const store = useEditorStore()

// 右键命中的积木：树路径 + DOM 元素（非空 = 右键在积木上，显示积木操作分组）
const blockPath = ref(null)
const blockEl = ref(null)
const blockHasImage = ref(false)

// 右键命中的图片（非空 = 右键直接点在图片上，显示图片操作分组）
const imgEl = ref(null)
const imgSrc = ref(null)
const imgBlockPath = ref(null)

const visible = ref(false)
const menuStyle = reactive({
  top: '0px',
  left: '0px',
})
const isLink = ref(false)
const isInTable = ref(false)

// ===== 统一菜单的可用状态（图片项：命中图片时亮，否则灰） =====
const canEditImage = computed(() => !!imgSrc.value || blockHasImage.value)
const canEditText = computed(() => !!blockPath.value)
const canDelete = computed(() => !!imgSrc.value || !!blockPath.value)

function show(event) {
  // 位置（菜单变高，预留更多纵向空间）
  const x = Math.min(event.clientX, window.innerWidth - 240)
  const y = Math.min(event.clientY, window.innerHeight - 600)
  menuStyle.top = `${Math.max(y, 4)}px`
  menuStyle.left = `${Math.max(x, 4)}px`
  visible.value = true

  // 检测状态
  const ed = props.editor
  if (ed && !ed.isDestroyed) {
    isLink.value = ed.isActive('link')
    isInTable.value = ed.isActive('table')
  }

  // 右键命中优先级：图片 > 积木 > 文本
  const imgHit = findImageFromEvent(event)
  if (imgHit) {
    imgEl.value = imgHit.el
    imgSrc.value = imgHit.src
    imgBlockPath.value = imgHit.path
    blockPath.value = null
    blockEl.value = null
    blockHasImage.value = false
    // 蓝框框住图片本身（选中图片）
    selectBlock(imgHit.el, imgHit.path)
  } else {
    imgEl.value = null
    imgSrc.value = null
    imgBlockPath.value = null
    // 右键落在积木上（非编辑模式）→ 选中该积木并显示积木操作分组
    const hit = findBlockFromEvent(event)
    if (hit) {
      blockPath.value = hit.path
      blockEl.value = hit.el
      blockHasImage.value = /<img/i.test(hit.el.innerHTML || '')
      selectBlock(hit.el, hit.path)
    } else {
      blockPath.value = null
      blockEl.value = null
      blockHasImage.value = false
    }
  }
}

/**
 * 从右键事件找命中的图片（积木内 <img>，非编辑模式）
 */
function findImageFromEvent(event) {
  const ed = props.editor
  if (!ed || ed.isDestroyed || !ed.view) return null
  // 注意：不再拦截 .sg-edit（编辑态）——图片在编辑态黑盒里时同样要命中图片编辑（用户报的「按图片出文字编辑」根因）
  const imgElHit = event.target.closest && event.target.closest('img')
  if (!imgElHit || !imgElHit.closest('.ProseMirror')) return null
  const src = imgElHit.getAttribute('src')
  if (!src) return null
  // 图片所属积木路径（图片可能在顶层积木或嵌套积木的 html 里；跳过 rect=0 的 SVG 内嵌 section）
  let el = imgElHit
  while (el && el !== document.body) {
    if (el.tagName === 'SECTION' && el.closest('.ProseMirror')) {
      const r = el.getBoundingClientRect()
      if (r.width > 0 && r.height > 0) {
        const path = blockPathFromEl(el)
        if (path) return { el: imgElHit, src, path }
      }
    }
    el = el.parentElement
  }
  return null
}

/**
 * 从右键事件找命中的积木（DOM 遍历 SECTION，兜底 posAtCoords）
 * 编辑模式（.sg-edit）内右键 = 文字编辑场景，不显示积木操作
 */
function findBlockFromEvent(event) {
  const ed = props.editor
  if (!ed || ed.isDestroyed || !ed.view) return null
  // 不再拦截 .sg-edit：编辑态黑盒内容带 data-sg-path，同样能解析出积木路径（统一菜单按命中亮/灰）

  let el = event.target
  while (el && el !== document.body) {
    if (el.tagName === 'SECTION' && el.closest('.ProseMirror')) {
      const r = el.getBoundingClientRect()
      if (r.width > 0 && r.height > 0) {
        const path = blockPathFromEl(el)
        if (path) return { el, path }
      }
    }
    el = el.parentElement
  }

  // 兜底：posAtCoords（边框/阴影区域点击）
  try {
    const coords = ed.view.posAtCoords({ left: event.clientX, top: event.clientY })
    if (coords && coords.pos !== null) {
      const resolved = ed.state.doc.resolve(coords.pos)
      for (let d = resolved.depth; d > 0; d--) {
        if (resolved.node(d).type.name === 'section') {
          const dom = ed.view.nodeDOM(resolved.before(d))
          if (dom) {
            const sec = dom.tagName === 'SECTION' ? dom : dom.closest?.('section')
            // C4（会审补 2026-10-25）：右键也要过逆变换 —— posAtCoords 认的是 AABB，
            // 旋转积木外接矩形的空白角不该弹出它的菜单（左键已修，右键原先漏了）。
            if (sec && isPointInsideVisual(sec, event.clientX, event.clientY)) {
              const path = blockPathFromEl(sec)
              return path ? { el: sec, path } : null
            }
          }
        }
      }
    }
  } catch {}
  return null
}

/**
 * section DOM → 积木树路径（嵌套按 data-sg-path + 顶层索引；顶层直接 posAtDOM）
 */
function blockPathFromEl(el) {
  const ed = props.editor
  try {
    const rel = el.getAttribute('data-sg-path')
    if (rel) {
      const topEl = el.closest('.sg-block')
      if (!topEl) return null
      const topPos = ed.view.posAtDOM(topEl, 0)
      const tree = collectSectionTree(ed)
      const idx = tree.findIndex(t => t.pos === topPos)
      if (idx >= 0) return [idx, ...rel.split('.').map(Number)]
      return null
    }
    const pos = ed.view.posAtDOM(el, 0)
    if (pos === null || pos === undefined) return null
    const tree = collectSectionTree(ed)
    const idx = tree.findIndex(t => t.pos === pos)
    return idx >= 0 ? [idx] : null
  } catch {
    return null
  }
}

/**
 * 右键选中积木：同步选中态（蓝框由 Editor.vue 的定时器自动显示）
 */
function selectBlock(el, path) {
  if (!el || !path || !path.length) return
  store.activeSectionDom = el
  store.activeSectionPath = path.length > 1 ? [...path] : null
  try {
    const topEl = el.closest('.sg-block') || el
    const topPos = props.editor.view.posAtDOM(topEl, 0)
    if (topPos !== null && topPos !== undefined) store.activeSectionPos = topPos
  } catch {}
}

// ===== 积木操作（作用于右键命中的积木，不是整体栏目） =====

/** 编辑文本：模拟双击进入该积木的文本编辑模式 */
function editText() {
  const el = blockEl.value
  if (!el) { close(); return }
  el.dispatchEvent(new MouseEvent('dblclick', { bubbles: true, cancelable: true }))
  close()
}

/** 编辑图片：命中具体图片 → 编辑该图；积木含图 → 编辑积木内第一张 */
function editImage() {
  if (imgSrc.value) emit('edit-image', imgSrc.value)
  else emit('edit-image')
  close()
}

/** 剪切：先复制积木到剪贴板，成功后再删除原积木（真剪切） */
function cutBlock() {
  // 图层树原理：摘除节点存内部剪贴板（系统剪贴板尽力写，失败不影响摘除）
  store.cutActiveBlock()
  close()
}

/** 复制：把积木（含嵌套）存入内部剪贴板 + 双格式系统剪贴板 */
function copyBlock() {
  store.copyActiveBlock()
  close()
}

/** 删除积木 */
function deleteBlock() {
  exec(() => store.deleteActiveBlock())
}

// ===== 图片操作（作用于右键命中的那张图片） =====

/** 把命中的图片做成图片积木（与直插图片同款），进内部剪贴板 + 双格式系统剪贴板 */
function buildImageBlock(src) {
  const esc = String(src).replace(/&/g, '&amp;').replace(/"/g, '&quot;')
  const html = `<img src="${esc}" style="width:100%;display:block;" />`
  return {
    data: { style: 'margin:12px 0;', html, children: [], box: null },
    sectionHtml: `<section style="margin:12px 0;">${html}</section>`,
  }
}

async function writeImgToClipboard() {
  const src = imgSrc.value
  if (!src) return false
  const { data, sectionHtml } = buildImageBlock(src)
  // 内部剪贴板：粘贴时重建为积木（不是裸图）
  store.setClipboardBlock(data)
  try {
    if (typeof ClipboardItem !== 'undefined' && navigator.clipboard && navigator.clipboard.write) {
      const item = new ClipboardItem({
        'text/html': new Blob([sectionHtml], { type: 'text/html' }),
        'text/plain': new Blob([src], { type: 'text/plain' }),
      })
      await navigator.clipboard.write([item])
    } else {
      await navigator.clipboard.writeText(src)
    }
    return true
  } catch {
    try { await navigator.clipboard.writeText(src); return true } catch { return false }
  }
}

/** 从所属积木内部 HTML 删除该图片（按 src 精确匹配，只删这一张） */
function removeImageFromBlock() {
  const path = imgBlockPath.value
  const src = imgSrc.value
  const ed = props.editor
  if (!path || !src || !ed || ed.isDestroyed) return
  const tree = collectSectionTree(ed)
  const node = getByPath(tree, path)
  if (!node || typeof node.html !== 'string') return
  const newHtml = removeImgBySrc(node.html, src)
  if (newHtml === node.html) return
  store.updateBlockByPath(path, { html: newHtml })
  log('IMG_DELETE', { path: path.join('.'), src })
}

// ===== 剪贴板通用组：按右键上下文智能分发（图片→图片，积木→积木，文本→文本） =====
function smartCopy() {
  if (imgSrc.value) copyImage()
  else if (blockPath.value) copyBlock()
  else copy()
}
function smartCut() {
  if (imgSrc.value) cutImage()
  else if (blockPath.value) cutBlock()
  else cut()
}
function smartDelete() {
  if (imgSrc.value) deleteImage()
  else if (blockPath.value) deleteBlock()
}
function copyImage() {
  writeImgToClipboard()
  close()
}
async function cutImage() {
  const ok = await writeImgToClipboard()
  if (ok) removeImageFromBlock()
  close()
}
function deleteImage() {
  removeImageFromBlock()
  close()
}

function close() {
  visible.value = false
}

function onContextMenu(event) {
  // 检查右击目标是否在 ProseMirror 编辑器中
  const target = event.target
  const isInEditor = target.closest('.ProseMirror')
  if (isInEditor) {
    event.preventDefault()
    show(event)
  }
}

// ===== 文本操作 =====
function exec(fn) {
  try { fn() } catch {}
  close()
}

function cut() { exec(() => document.execCommand('cut')) }
function copy() { exec(() => document.execCommand('copy')) }
async function paste() {
  // ⚠️ 三级兜底必须各自 try：原来整段共用一个 try/catch，
  // 而 `navigator.clipboard.read()` 在真实浏览器里常被拒绝
  // （Chrome 要 clipboard-read 权限、Firefox 干脆没有 read()；2026-10-21 本环境实测抛
  //  `NotAllowedError: Read permission denied`）→ 一抛就跳到收尾 close()，
  // **内部剪贴板的兜底永远走不到** → 表现就是"右键复制了，右键粘贴完全没反应"。
  //
  // ① 系统剪贴板（外部复制的内容）：是积木（顶层 section）→ 走积木插入；否则当 HTML 插入
  try {
    if (navigator.clipboard && navigator.clipboard.read) {
      const items = await navigator.clipboard.read()
      for (const item of items) {
        let html = null
        try {
          const blob = await item.getType('text/html')
          html = await blob.text()
        } catch {}
        if (html) {
          const wrap = document.createElement('div')
          wrap.innerHTML = html
          if (wrap.querySelector(':scope > section')) {
            // 积木：交给 Editor 走积木插入（重建完整积木，不变成代码）
            emit('paste-html', html)
            close()
            return
          }
          props.editor.chain().focus().insertContent(html).run()
          close()
          return
        }
      }
    }
  } catch {}
  // ② 内部剪贴板：本编辑器自己剪切/复制的积木只写这里（`copyBlock` → `store.copyActiveBlock`），
  //    系统剪贴板读不到时必须能落到这里
  try {
    const cb = store.getClipboardBlock()
    if (cb) {
      emit('paste-html', serializeSectionData(cb))
      close()
      return
    }
  } catch {}
  // ③ 纯文本兜底
  try {
    const text = await navigator.clipboard.readText()
    if (text) props.editor.chain().focus().insertContent(text).run()
  } catch {}
  close()
}

function openFormatPanel() {
  close()
  emit('openFormat')
}

function toggleBold() { exec(() => { if (isEditingInsideBlock()) inlineExec('bold'); else props.editor.chain().focus().toggleBold().run() }) }
function toggleItalic() { exec(() => { if (isEditingInsideBlock()) inlineExec('italic'); else props.editor.chain().focus().toggleItalic().run() }) }
function toggleUnderline() { exec(() => { if (isEditingInsideBlock()) inlineExec('underline'); else props.editor.chain().focus().toggleUnderline().run() }) }
function toggleBulletList() { exec(() => props.editor.chain().focus().toggleBulletList().run()) }
function toggleOrderedList() { exec(() => props.editor.chain().focus().toggleOrderedList().run()) }

function addLink() {
  const url = prompt('输入链接地址:', 'https://')
  if (url) {
    props.editor.chain().focus().setLink({ href: url }).run()
  }
  close()
}

function removeLink() {
  props.editor.chain().focus().unsetLink().run()
  close()
}

function clearFormat() {
  props.editor.chain().focus().clearNodes().unsetAllMarks().run()
  close()
}

/**
 * 存为「自定义组件」（P5，2026-11-02）。
 *
 * 用户 2026-10-30 拍板的「思想转变」：画布产物不该是死图，而是**能反复复用的积木**。
 * 生死线是「存结构、不存快照」：
 *   · 这里存 `{ style, box, html, children, anim, meta }`（= 积木树），不是渲染后的 HTML；
 *   · 插回文章时走 insertBlockByPath，插出来的是一个**真积木**（可选中/排序/嵌套/撤销）；
 *   · 每个副本都是独立实例，改其中一个不影响别的副本，也都还能再改。
 *
 * 为什么放右键：用户的心智是"这块积木我做好了，留着以后用"，
 * 右键点在哪块就存哪块，比先开一个面板再挑对象省事。
 */
function saveAsComponent() {
  const path = blockPath.value
  if (!path) { close(); return }
  try {
    const tree = collectSectionTree(props.editor)
    const node = getByPath(tree, path)
    if (!node) { close(); return }
    // 打包成**结构**（递归带 children），而不是 serializeSectionData 出来的 HTML 串
    const pack = (n) => ({
      style: n.style || null,
      html: n.html || '',
      box: n.box || null,
      anim: n.anim || null,
      meta: n.meta || null,
      children: (Array.isArray(n.children) ? n.children : []).map(pack),
    })
    // 名字：取积木里（含子积木）的第一段文字当默认名（用户能一眼认出是哪块）；
    // ⚠️ 组合件的外层 html 通常是空的（文字都在 children 里），只看 node.html 会永远取到空
    //    → 组件库里堆一排「组件 11/02 21:02」。所以要递归收集。
    const plain = (() => {
      const d = document.createElement('div')
      const collect = (n) => {
        if (!n) return ''
        d.innerHTML = n.html || ''
        const t = (d.textContent || '').replace(/\s+/g, ' ').trim()
        if (t) return t
        for (const c of (Array.isArray(n.children) ? n.children : [])) {
          const ct = collect(c)
          if (ct) return ct
        }
        return ''
      }
      return collect(node).slice(0, 14)
    })()
    const name = plain || ('组件 ' + new Date().toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }))
    // 存进「我的组件」，用 **tree** 字段标记它是"结构型"（可再编辑）；
    // 老的链接导入项只有 html 字段 → 组件库里自动标成「导入（仅快照）」。
    const list = userSettings.getSync(MY_COMPONENTS_KEY, []) || []
    list.unshift({
      id: 'cmp' + Date.now().toString(36),
      name,
      kind: 'tree',
      tree: pack(node),
      html: serializeSectionData(node),   // 仅供卡片缩略预览（不参与插入）
      createdAt: Date.now(),
    })
    userSettings.set(MY_COMPONENTS_KEY, list)
    log('SAVE_AS_COMPONENT', { path: path.join('.'), name })
    message.success(`已存为自定义组件「${name}」，在右栏「组件」里能找到`)
  } catch (err) {
    log('SAVE_AS_COMPONENT_ERR', { err: String(err && err.message) })
    message.error('存为组件失败：' + (err && err.message ? err.message : err))
  }
  close()
}

function addTableRow() {
  exec(() => props.editor.chain().focus().addRowAfter().run())
}
function addTableCol() {
  exec(() => props.editor.chain().focus().addColumnAfter().run())
}
function deleteTableRow() {
  exec(() => props.editor.chain().focus().deleteRow().run())
}

onMounted(() => {
  document.addEventListener('contextmenu', onContextMenu)
})

onBeforeUnmount(() => {
  document.removeEventListener('contextmenu', onContextMenu)
})
</script>

<style scoped>
.ctx-menu-overlay {
  position: fixed;
  top: 0; left: 0; right: 0; bottom: 0;
  z-index: 99997;
}

.ctx-menu {
  position: fixed;
  min-width: 200px;
  background: #fff;
  border: 1px solid #e0e0e0;
  border-radius: 10px;
  box-shadow: 0 4px 20px rgba(0,0,0,0.13);
  padding: 5px 0;
  font-size: 13px;
  color: #333;
  z-index: 99998;
}

.ctx-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 14px;
  cursor: pointer;
  transition: background 0.08s;
}
.ctx-item:hover {
  background: #e8f0fe;
}
.ctx-item.danger:hover {
  background: #fce4ec;
}
.ctx-item.disabled {
  opacity: 0.45;
  cursor: default;
}
.ctx-item.disabled:hover {
  background: transparent;
}

.ctx-disabled-tip {
  margin-left: auto;
  font-size: 11px;
  color: #ccc;
}

.ctx-icon {
  width: 20px;
  text-align: center;
  font-size: 13px;
  flex-shrink: 0;
}

.ctx-shortcut {
  margin-left: auto;
  font-size: 11px;
  color: #bbb;
}

.ctx-sep {
  height: 1px;
  background: #eee;
  margin: 4px 8px;
}
</style>
