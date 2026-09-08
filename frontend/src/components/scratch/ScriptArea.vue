<template>
  <div class="sa">
    <div class="sa-head">
      <span class="sa-title">🧱 积木拼装区</span>
      <span class="sa-tip">帽子积木 = 触发 · 下面的积木按顺序执行（可拖入循环/同时/顺序内嵌套）</span>
      <button class="sa-add-hat" @click="addHat">＋ 添加触发帽子</button>
    </div>
    <div class="sa-body" @dragover.prevent @drop="onDropToScript">
      <!-- 每个帽子积木一组 -->
      <div v-for="(hat, i) in hats" :key="hat.id" class="sa-script">
        <ScratchBlock
          :block="hat"
          @move="(d) => hatMove(i, d)"
          @remove="hatRemove(i)"
        />
      </div>
      <div v-if="!hats.length" class="sa-empty">
        从左侧积木库 <b>点击或拖拽</b> 到这里<br />
        <span>（自动创建「当自动时」帽子；或点「＋ 添加触发帽子」选触发方式）</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { BLOCK_DEFS, newBlock } from '../blockDefs.js'
import ScratchBlock from './Block.vue'

const props = defineProps({ script: { type: Object, default: null } })
const emit = defineEmits(['apply'])

const hats = computed(() => {
  if (!props.script || !Array.isArray(props.script.blocks)) return []
  return props.script.blocks.filter(b => BLOCK_DEFS[b.type] && BLOCK_DEFS[b.type].hat)
})

function apply() { emit('apply') }

function addHat() {
  if (!props.script) return
  if (!Array.isArray(props.script.blocks)) props.script.blocks = []
  // 未选帽子时默认「当自动时」
  props.script.blocks.push(newBlock('onAuto'))
  apply()
}

function hatMove(i, d) {
  const arr = props.script.blocks
  const t = i + d
  if (t >= 0 && t < arr.length) {
    const [it] = arr.splice(i, 1)
    arr.splice(t, 0, it)
  }
  apply()
}

function hatRemove(i) {
  props.script.blocks.splice(i, 1)
  apply()
}

/** 从积木库拖入 / 点击添加 */
function onDropToScript(e) {
  const type = e.dataTransfer.getData('text/block')
  if (type) addBlock(type)
}
function addBlock(type) {
  if (!props.script) return
  if (!Array.isArray(props.script.blocks)) props.script.blocks = []
  if (BLOCK_DEFS[type] && BLOCK_DEFS[type].hat) {
    props.script.blocks.push(newBlock(type))
  } else {
    let hat = props.script.blocks.find(b => BLOCK_DEFS[b.type] && BLOCK_DEFS[b.type].hat)
    if (!hat) { hat = newBlock('onAuto'); props.script.blocks.push(hat) }
    if (!Array.isArray(hat.children)) hat.children = []
    hat.children.push(newBlock(type))
  }
  apply()
}
</script>

<style scoped>
.sa { display: flex; flex-direction: column; height: 100%; background: #1a1a1a; border-top: 1px solid #333; }
.sa-head { display: flex; align-items: center; gap: 10px; padding: 5px 10px; background: #232323; border-bottom: 1px solid #333; }
.sa-title { font-weight: 700; color: #fff; font-size: 12px; }
.sa-tip { color: #666; font-size: 10px; flex: 1; }
.sa-add-hat {
  padding: 3px 10px; border: 1px solid #9966ff; border-radius: 5px;
  background: #2d2d2d; color: #c9a6ff; font-size: 11px; cursor: pointer;
}
.sa-add-hat:hover { background: #3d2d5c; }
.sa-body { flex: 1; min-height: 0; overflow-y: auto; padding: 8px 12px; }
.sa-script { margin-bottom: 10px; }
.sa-empty {
  color: #888; text-align: center; padding: 24px 0; font-size: 12px; line-height: 2;
  border: 1px dashed #444; border-radius: 8px;
}
.sa-empty span { color: #555; font-size: 11px; }
</style>
