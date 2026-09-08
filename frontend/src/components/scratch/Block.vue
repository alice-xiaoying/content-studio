<template>
  <div class="blk" :class="'cat-' + def.cat">
    <div class="blk-row" :class="{ hat: def.hat }">
      <span class="blk-grip" title="拖拽排序">≡</span>
      <span class="blk-name">{{ def.name }}</span>
      <!-- 内嵌参数（Scratch 式，直接改积木上的值） -->
      <template v-for="(pconf, key) in paramEntries" :key="key">
        <input
          v-if="pconf[1].type === 'number'"
          type="number"
          class="blk-param"
          :step="pconf[1].step || 0.1"
          :value="block.params[pconf[0]]"
          @change="onParam(pconf[0], $event)"
        />
        <span v-if="pconf[1].type === 'number' && pconf[1].label" class="blk-unit">{{ pconf[1].label }}</span>
        <input
          v-else-if="pconf[1].type === 'color'"
          type="color"
          class="blk-color"
          :value="block.params[pconf[0]]"
          @change="onParam(pconf[0], $event)"
        />
        <select
          v-else-if="pconf[1].type === 'easing'"
          class="blk-param blk-select"
          :value="block.params[pconf[0]]"
          @change="onParam(pconf[0], $event)"
        >
          <option v-for="e in EASINGS" :key="e" :value="e">{{ e }}</option>
        </select>
        <template v-else-if="pconf[1].type === 'select'">
          <span v-if="pconf[1].label" class="blk-unit">{{ pconf[1].label }}</span>
          <select
            class="blk-param blk-select blk-select-wide"
            :value="block.params[pconf[0]]"
            @change="onParam(pconf[0], $event)"
          >
            <option v-for="opt in pconf[1].options" :key="opt[0]" :value="opt[0]">{{ opt[1] }}</option>
          </select>
        </template>
      </template>
      <span class="blk-actions">
        <button class="blk-btn" @click="$emit('move', -1)" title="上移">↑</button>
        <button class="blk-btn" @click="$emit('move', 1)" title="下移">↓</button>
        <button class="blk-btn blk-del" @click="$emit('remove')" title="删除">✕</button>
      </span>
    </div>
    <!-- children 槽（帽子积木=脚本主体；wrap 积木=循环/同时/顺序嵌套） -->
    <div v-if="def.wrap || def.hat" class="blk-children" @dragover.stop.prevent @drop.stop.prevent="onDropChild">
      <ScratchBlock
        v-for="(child, i) in block.children"
        :key="child.id"
        :block="child"
        @move="(d) => childMove(i, d)"
        @remove="childRemove(i)"
      />
      <div class="blk-drop-hint">＋ 拖积木到这里嵌套</div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { BLOCK_DEFS, blockParamEntries, catColor, BLOCK_EASINGS, newBlock } from '../blockDefs.js'

defineOptions({ name: 'ScratchBlock' })

const props = defineProps({ block: { type: Object, required: true } })
const emit = defineEmits(['move', 'remove'])

const EASINGS = BLOCK_EASINGS
const def = computed(() => BLOCK_DEFS[props.block.type] || { cat: 'motion', name: props.block.type, params: {}, hat: false })
const paramEntries = computed(() => blockParamEntries(props.block.type))

/** 参数直接写回积木数据（响应式引用，父组件自动同步） */
function onParam(key, e) {
  const pconf = (BLOCK_DEFS[props.block.type]?.params || {})[key]
  const v = pconf && pconf.type === 'number' ? (parseFloat(e.target.value) || 0) : e.target.value
  props.block.params[key] = v
}

/** children 操作（直接改引用） */
function childMove(i, d) {
  const arr = props.block.children
  const t = i + d
  if (t >= 0 && t < arr.length) {
    const [it] = arr.splice(i, 1)
    arr.splice(t, 0, it)
  }
}
function childRemove(i) { props.block.children.splice(i, 1) }
function onDropChild(e) {
  const type = e.dataTransfer.getData('text/block')
  if (!type || type === props.block.type) return
  const dropDef = BLOCK_DEFS[type]
  if (dropDef && dropDef.hat) return // 帽子积木不能嵌套
  if (!Array.isArray(props.block.children)) props.block.children = []
  props.block.children.push(newBlock(type))
}
</script>

<style scoped>
.blk { margin: 2px 0; }
.blk-row {
  display: flex; align-items: center; gap: 4px;
  background: var(--blk, #4c97ff);
  color: #fff;
  border-radius: 4px 14px 14px 4px;
  padding: 4px 8px 4px 4px;
  font-size: 12px;
  min-height: 26px;
  box-shadow: inset -3px 0 0 rgba(0,0,0,0.15);
}
.blk-row.hat { border-radius: 14px 14px 4px 4px; }
.blk-grip { cursor: grab; opacity: 0.6; font-size: 10px; }
.blk-name { white-space: nowrap; font-weight: 600; }
.blk-param {
  width: 46px; padding: 1px 3px;
  border: none; border-radius: 3px;
  background: rgba(255,255,255,0.92);
  color: #333; font-size: 11px; text-align: center; outline: none;
}
.blk-select { width: 76px; }
.blk-select-wide { width: 118px; }
.blk-color { width: 26px; height: 20px; padding: 0; border: 1px solid rgba(255,255,255,0.5); border-radius: 3px; background: #fff; }
.blk-unit { font-size: 10px; opacity: 0.85; white-space: nowrap; }
.blk-actions { margin-left: auto; display: flex; gap: 2px; opacity: 0; transition: opacity 0.1s; }
.blk:hover .blk-actions { opacity: 1; }
.blk-btn {
  border: none; background: rgba(255,255,255,0.25); color: #fff;
  border-radius: 3px; font-size: 10px; width: 18px; height: 18px; cursor: pointer;
}
.blk-btn:hover { background: rgba(255,255,255,0.45); }
.blk-del:hover { background: #d32f2f; }
.blk-children {
  margin: 2px 0 2px 22px;
  padding: 2px 6px;
  border-left: 2px solid var(--blk, #4c97ff);
  border-radius: 0 6px 6px 0;
  background: rgba(0,0,0,0.08);
}
.blk-drop-hint {
  border: 1px dashed rgba(255,255,255,0.4);
  border-radius: 4px;
  color: rgba(255,255,255,0.6);
  font-size: 10px;
  text-align: center;
  padding: 3px;
  margin: 2px 0;
}
.cat-trigger { --blk: #9966ff; }
.cat-motion { --blk: #4c97ff; }
.cat-looks { --blk: #4caf50; }
.cat-control { --blk: #ffab19; }
</style>
