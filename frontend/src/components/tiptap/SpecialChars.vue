<template>
  <div class="sc-overlay" v-if="visible" @mousedown.self="close">
    <div class="sc-panel" @mousedown.stop>
      <div class="sc-header">
        <span>特殊符号</span>
        <button class="sc-close" @click="close">✕</button>
      </div>
      <div class="sc-tabs">
        <button v-for="tab in tabs" :key="tab.key" class="sc-tab" :class="{active: activeTab===tab.key}" @click="activeTab=tab.key">{{ tab.label }}</button>
      </div>
      <div class="sc-grid">
        <button v-for="ch in currentChars" :key="ch" class="sc-char" @click="insert(ch)" :title="ch">{{ ch }}</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onBeforeUnmount } from 'vue'

const props = defineProps({
  editor: { type: Object, required: true },
})

const visible = defineModel('visible', { type: Boolean, default: false })

// Esc 关闭：自造浮层没有 naive-ui 那套键盘处理，得自己挂
function onEsc(e) { if (e.key === 'Escape') { visible.value = false; e.stopPropagation() } }
watch(visible, (v) => {
  if (v) window.addEventListener('keydown', onEsc, true)
  else window.removeEventListener('keydown', onEsc, true)
}, { immediate: true })
onBeforeUnmount(() => window.removeEventListener('keydown', onEsc, true))
const activeTab = ref('common')

const tabs = [
  { key: 'common', label: '常用' },
  { key: 'arrow', label: '箭头' },
  { key: 'math', label: '数学' },
  { key: 'currency', label: '货币' },
  { key: 'roman', label: '罗马' },
  { key: 'dingbat', label: '装饰' },
]

const chars = {
  common: ['★','☆','♥','♦','♣','♠','◆','◇','○','●','◎','◉','△','▲','▽','▼','□','■','☑','☐','✓','✗','✘','✕','☀','☁','★','☆','♪','♫','☎','☏','❀','✿','❁','❤','❥','✔','✖'],
  arrow: ['←','→','↑','↓','↔','↕','↖','↗','↘','↙','↩','↪','➡','⬅','⬆','⬇','➤','➢','➜','➟','⟵','⟶','⟷','⇐','⇒','⇑','⇓','⇔','⇕','⇧','⇩','⇦','⇨','⇪'],
  math: ['≈','≠','≡','≤','≥','≦','≧','≪','≫','∞','∑','∏','√','∫','∮','∂','∆','∅','∈','∉','∋','⊂','⊃','⊆','⊇','∪','∩','∧','∨','¬','⊕','⊗','⊥','∠','∵','∴','‰','‱','°','′','″'],
  currency: ['¥','€','£','$','¢','₩','₽','₪','₫','฿','₴','₸','₨','₵','₡','₲','₦','₱','₹','﷼'],
  roman: ['Ⅰ','Ⅱ','Ⅲ','Ⅳ','Ⅴ','Ⅵ','Ⅶ','Ⅷ','Ⅸ','Ⅹ','Ⅺ','Ⅻ','ⅰ','ⅱ','ⅲ','ⅳ','ⅴ','ⅵ','ⅶ','ⅷ','ⅸ','ⅹ','ⅺ','ⅻ','№','℠','™','©','®','℗','‰','¶','§','†','‡'],
  dingbat: ['➀','➁','➂','➃','➄','➅','➆','➇','➈','➉','❶','❷','❸','❹','❺','❻','❼','❽','❾','❿','⓫','⓬','⓵','⓶','⓷','⓸','⓹','⓺','⓻','⓼','⓽','⓾','🅐','🅑','🅒','🅓','🅔','🅕','🅖','🅗','🅘','🅙','🅚','🅛','🅜','🅝','🅞','🅟','🅠','🅡','🅢','🅣','🅤','🅥','🅦','🅧','🅨','🅩','㊎','㊍','㊌','㊋','㊏','㊐','㊑'],
}

const currentChars = computed(() => chars[activeTab.value] || [])

function insert(ch) {
  if (!props.editor || props.editor.isDestroyed) return
  props.editor.chain().focus().insertContent(ch).run()
}
function close() { visible.value = false }
</script>

<style scoped>
.sc-overlay {
  position: fixed; top:0; left:0; right:0; bottom:0;
  background: rgba(0,0,0,0.2); z-index: 99998;
  display:flex; align-items:center; justify-content:center;
}
.sc-panel {
  background: #fff; border-radius: 12px;
  box-shadow: 0 4px 24px rgba(0,0,0,0.15);
  width: 440px; max-height: 70vh; overflow: hidden;
  display: flex; flex-direction: column;
}
.sc-header {
  display:flex; justify-content:space-between; align-items:center;
  padding: 12px 16px; border-bottom:1px solid #eee;
  font-weight: 600; font-size: 14px;
}
.sc-close { background:none; border:none; font-size:16px; cursor:pointer; padding:4px; }
.sc-tabs {
  display:flex; gap:2px; padding:8px 12px; border-bottom:1px solid #eee;
  overflow-x: auto;
}
.sc-tab {
  padding:4px 10px; border:1px solid #e0e0e0; border-radius:6px;
  background:#fff; cursor:pointer; font-size:12px; color:#555;
  white-space:nowrap; transition:all 0.1s;
}
.sc-tab:hover { border-color:#1a73e8; color:#1a73e8; }
.sc-tab.active { background:#1a73e8; color:#fff; border-color:#1a73e8; }
.sc-grid {
  display: flex; flex-wrap: wrap; gap: 2px;
  padding: 12px; overflow-y: auto; max-height: 320px;
}
.sc-char {
  width: 36px; height: 36px; border: 1px solid #eee;
  border-radius: 5px; background: #fff; cursor: pointer;
  font-size: 16px; display: flex; align-items: center; justify-content: center;
  transition: all 0.1s;
}
.sc-char:hover { background: #e8f0fe; border-color: #1a73e8; transform: scale(1.1); }
</style>
