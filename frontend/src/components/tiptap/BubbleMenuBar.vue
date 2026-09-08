<template>
  <bubble-menu
    v-if="editor"
    :editor="editor"
    :tippy-options="{ duration: 150, placement: 'top' }"
    class="bubble-bar"
  >
    <div class="bubble-bar-inner" @mousedown.stop>
      <button class="bb-btn" :class="{active:editor.isActive('bold')}" @click="cmdBold" title="加粗"><b>B</b></button>
      <button class="bb-btn" :class="{active:editor.isActive('italic')}" @click="cmdItalic" title="斜体"><i>I</i></button>
      <button class="bb-btn" :class="{active:editor.isActive('underline')}" @click="cmdUnderline" title="下划线"><u>U</u></button>
      <button class="bb-btn" :class="{active:editor.isActive('strike')}" @click="cmdStrike" title="删除线"><s>S</s></button>
      <span class="bb-sep"></span>
      <button class="bb-btn" :class="{active:editor.isActive({textAlign:'left'})}" @click="cmdAlign('left')" title="左对齐">≡</button>
      <button class="bb-btn" :class="{active:editor.isActive({textAlign:'center'})}" @click="cmdAlign('center')" title="居中">≡</button>
      <button class="bb-btn" :class="{active:editor.isActive({textAlign:'right'})}" @click="cmdAlign('right')" title="右对齐">≡</button>
      <span class="bb-sep"></span>
      <button class="bb-btn" :class="{active:editor.isActive('link')}" @click="toggleLink" title="链接">🔗</button>
      <button class="bb-btn" :class="{active:editor.isActive('code')}" @click="cmdCode" title="行内代码">&lt;/&gt;</button>
      <button class="bb-btn" :class="{active:editor.isActive('highlight')}" @click="toggleHighlight" title="高亮">🖍️</button>
      <span class="bb-sep"></span>
      <select class="bb-select" @change="cmdFontSize" :value="fontSizeVal">
        <option value="">字号</option>
        <option v-for="s in [12,13,14,15,16,18,20,22,24,28,32]" :key="s" :value="s">{{ s }}</option>
      </select>
      <input type="color" class="bb-color" :value="textColorVal" @input="cmdColor" title="文字颜色" />
      <span class="bb-sep"></span>
      <button class="bb-btn" :class="{active:editor.isActive('bulletList')}" @click="editor.chain().focus().toggleBulletList().run()" title="列表">•</button>
      <button class="bb-btn" :class="{active:editor.isActive('orderedList')}" @click="editor.chain().focus().toggleOrderedList().run()" title="编号">1.</button>
      <button class="bb-btn" @click="editor.chain().focus().toggleBlockquote().run()" :class="{active:editor.isActive('blockquote')}" title="引用">💬</button>
    </div>
  </bubble-menu>
</template>

<script setup>
import { ref } from 'vue'
import { BubbleMenu } from '@tiptap/vue-3'
import { isEditingInsideBlock, inlineExec, inlineApplyStyle } from '../../utils/inlineEdit.js'

const props = defineProps({
  editor: { type: Object, required: true },
})

const textColorVal = ref('#000000')
const fontSizeVal = ref('')

function toggleLink() {
  const ed = props.editor
  if (ed.isActive('link')) {
    ed.chain().focus().unsetLink().run()
  } else {
    const url = prompt('链接地址:', 'https://')
    if (url) ed.chain().focus().setLink({ href: url }).run()
  }
}

function toggleHighlight() {
  props.editor.chain().focus().toggleHighlight({ color: '#ffff00' }).run()
}

// ===== 积木内部（黑盒）也能用的格式命令 =====
function inside() { return isEditingInsideBlock() }
function cmdBold() { if (inside()) inlineExec('bold'); else props.editor.chain().focus().toggleBold().run() }
function cmdItalic() { if (inside()) inlineExec('italic'); else props.editor.chain().focus().toggleItalic().run() }
function cmdUnderline() { if (inside()) inlineExec('underline'); else props.editor.chain().focus().toggleUnderline().run() }
function cmdStrike() { if (inside()) inlineExec('strikeThrough'); else props.editor.chain().focus().toggleStrike().run() }
function cmdCode() { if (inside()) inlineExec('formatBlock', 'code'); else props.editor.chain().focus().toggleCode().run() }
function cmdFontSize(e) {
  const v = e.target.value
  if (inside()) {
    if (!v) inlineExec('removeFormat')
    else inlineApplyStyle(`font-size: ${v}px`)
    return
  }
  if (!v) props.editor.chain().focus().unsetMark('textStyle').run()
  else props.editor.chain().focus().setMark('textStyle', { fontSize: v + 'px' }).run()
}
function cmdColor(e) {
  if (inside()) inlineExec('foreColor', e.target.value)
  else props.editor.chain().focus().setColor(e.target.value).run()
}
function cmdAlign(val) {
  if (inside()) {
    const cmd = { left: 'justifyLeft', center: 'justifyCenter', right: 'justifyRight' }[val]
    if (cmd) inlineExec(cmd)
  } else {
    props.editor.chain().focus().setTextAlign(val).run()
  }
}
</script>

<style scoped>
.bubble-bar {
  display: flex;
  background: #fff;
  border: 1px solid #d0d5dd;
  border-radius: 10px;
  padding: 4px 6px;
  box-shadow: 0 3px 14px rgba(0,0,0,0.13);
  z-index: 99999;
}
.bubble-bar-inner {
  display: flex;
  align-items: center;
  gap: 1px;
}
.bb-btn {
  width: 30px; height: 28px;
  border: none; border-radius: 5px;
  background: transparent;
  cursor: pointer;
  font-size: 12px;
  color: #555;
  display: flex; align-items: center; justify-content: center;
  transition: background 0.08s;
}
.bb-btn:hover { background: #e8f0fe; color: #1a73e8; }
.bb-btn.active { background: #1a73e8; color: #fff; }
.bb-sep { width:1px; height:18px; background:#e0e0e0; margin:0 3px; flex-shrink:0; }
.bb-select {
  height:28px; border:1px solid #ddd; border-radius:5px;
  font-size:11px; padding:0 4px; background:#fff; cursor:pointer;
  max-width:60px;
}
.bb-color {
  width:26px; height:26px; padding:0; border:1px solid #ddd;
  border-radius:5px; cursor:pointer; background:none;
}
</style>
