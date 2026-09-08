<template>
  <div class="fr-bar" v-if="visible">
    <div class="fr-row">
      <input v-model="searchText" placeholder="查找..." class="fr-input" @keydown.enter="findNext" />
      <button class="fr-btn" @click="findPrev" title="上一个">▲</button>
      <button class="fr-btn" @click="findNext" title="下一个">▼</button>
      <span class="fr-count">{{ matches.length ? `${currentIdx+1}/${matches.length}` : '0/0' }}</span>
      <button class="fr-close" @click="close">✕</button>
    </div>
    <div class="fr-row" v-if="showReplace">
      <input v-model="replaceText" placeholder="替换为..." class="fr-input" @keydown.enter="replaceOne" />
      <button class="fr-btn fr-replace" @click="replaceOne">替换</button>
      <button class="fr-btn fr-replace-all" @click="replaceAll">全部替换</button>
    </div>
    <div class="fr-row fr-extra">
      <label><input type="checkbox" v-model="caseSensitive" /> 区分大小写</label>
      <label @click="showReplace = !showReplace" style="cursor:pointer;color:#1a73e8;">{{ showReplace ? '隐藏替换' : '替换 ▼' }}</label>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'

const props = defineProps({
  editor: { type: Object, required: true },
})

const visible = defineModel('visible', { type: Boolean, default: false })
const searchText = ref('')
const replaceText = ref('')
const caseSensitive = ref(false)
const showReplace = ref(false)
const matches = ref([])
const currentIdx = ref(0)

function findAll() {
  matches.value = []
  currentIdx.value = 0
  if (!searchText.value || !props.editor || props.editor.isDestroyed) return

  const doc = props.editor.state.doc
  const text = doc.textContent
  const search = searchText.value
  const flags = caseSensitive.value ? 'g' : 'gi'
  const regex = new RegExp(search.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), flags)

  const positions = []
  let match
  while ((match = regex.exec(text)) !== null) {
    positions.push({ from: match.index, to: match.index + match[0].length })
  }
  matches.value = positions
}

function findNext() {
  findAll()
  if (matches.value.length === 0) return
  currentIdx.value = (currentIdx.value + 1) % matches.value.length
  highlight(currentIdx.value)
}

function findPrev() {
  findAll()
  if (matches.value.length === 0) return
  currentIdx.value = (currentIdx.value - 1 + matches.value.length) % matches.value.length
  highlight(currentIdx.value)
}

function highlight(idx) {
  const m = matches.value[idx]
  if (!m) return
  props.editor.commands.setTextSelection({ from: m.from, to: m.to })
  props.editor.commands.scrollIntoView()
}

function replaceOne() {
  if (!matches.value[currentIdx.value]) return
  const m = matches.value[currentIdx.value]
  props.editor.chain().focus().deleteRange({ from: m.from, to: m.to }).insertContent(replaceText.value).run()
  findAll()
}

function replaceAll() {
  if (matches.value.length === 0) return
  const ed = props.editor
  // 从后往前替换以免偏移
  const all = [...matches.value].reverse()
  all.forEach(m => {
    ed.chain().focus().deleteRange({ from: m.from, to: m.to }).insertContent(replaceText.value).run()
  })
  findAll()
}

watch(searchText, () => { findAll(); currentIdx.value = 0 })
watch(caseSensitive, () => { findAll(); currentIdx.value = 0 })

function close() {
  visible.value = false
}
</script>

<style scoped>
.fr-bar {
  background: #fff;
  border: 1px solid #e0e0e0;
  border-radius: 8px;
  padding: 8px 10px;
  margin-bottom: 6px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.06);
}
.fr-row {
  display: flex;
  gap: 4px;
  align-items: center;
  margin-bottom: 4px;
}
.fr-row:last-child { margin-bottom: 0; }
.fr-input {
  flex: 1;
  padding: 5px 8px;
  border: 1px solid #ddd;
  border-radius: 5px;
  font-size: 13px;
  outline: none;
  min-width: 120px;
}
.fr-input:focus { border-color: #1a73e8; }
.fr-btn {
  padding: 5px 8px;
  border: 1px solid #ddd;
  border-radius: 5px;
  background: #fff;
  cursor: pointer;
  font-size: 12px;
  color: #555;
  transition: all 0.1s;
}
.fr-btn:hover { background: #e8f0fe; border-color: #1a73e8; }
.fr-replace { color: #1a73e8; min-width: 48px; }
.fr-replace-all { color: #e53935; min-width: 72px; }
.fr-close { background: none; border: none; font-size: 16px; cursor: pointer; color: #999; padding: 4px; }
.fr-close:hover { color: #333; }
.fr-count { font-size: 11px; color: #999; min-width: 40px; text-align: center; }
.fr-extra { font-size: 12px; color: #666; justify-content: space-between; }
.fr-extra label { display: flex; align-items: center; gap: 4px; }
</style>
