<template>
  <div class="blib">
    <!-- 切换：积木 / 预设 -->
    <div class="blib-tabs">
      <button class="blib-tab" :class="{ active: tab === 'blocks' }" @click="tab = 'blocks'">🧱 积木</button>
      <button class="blib-tab" :class="{ active: tab === 'presets' }" @click="tab = 'presets'">🎬 预设</button>
    </div>

    <!-- 积木分类（触发/运动/外观/控制） -->
    <template v-if="tab === 'blocks'">
      <div v-for="cat in BLOCK_CATS" :key="cat.key" class="blib-cat">
        <div class="blib-cat-name" :style="{ color: cat.color }">{{ cat.name }}</div>
        <div
          v-for="(def, type) in defsByCat(cat.key)"
          :key="type"
          class="blib-block"
          :style="{ '--blk': cat.color }"
          draggable="true"
          @dragstart="onDragStart($event, type)"
          @click="$emit('add', type)"
          :title="`点击添加或拖到拼装区`"
        >
          <span class="blib-name">{{ def.name }}</span>
          <span v-if="def.hat" class="blib-hat">帽子</span>
        </div>
      </div>
      <div class="blib-tip">💡 点击或拖拽积木到下方拼装区</div>
    </template>

    <!-- 预设分类（入场/强调/退出/循环，点击生成积木序列到拼装区） -->
    <template v-else>
      <template v-for="cat in ANIM_CATEGORIES" :key="cat.key">
        <div v-if="presetsByCat(cat.key).length" class="blib-cat">
          <div class="blib-cat-name" style="color:#ff8a3c;">{{ cat.label }}</div>
          <div
            v-for="effect in presetsByCat(cat.key)"
            :key="effect"
            class="blib-preset"
            @click="$emit('applyPreset', effect)"
            :title="'点击将「' + ANIM_PRESETS[effect].name + '」以积木形式加到拼装区（可改参数）'"
          >
            <span class="blib-preset-name">{{ ANIM_PRESETS[effect].name }}</span>
            <span class="blib-preset-arrow">⇩ 积木</span>
          </div>
        </div>
      </template>
      <div class="blib-tip">🎬 点预设 = 在拼装区生成对应积木堆，可随意改参数/顺序/循环</div>
      <div class="blib-tip2">⚠ 打字/流光/渐变字等特殊效果是纯 CSS，不能积木化，请在编辑器动画面板里用</div>
    </template>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { BLOCK_CATS, BLOCK_DEFS } from '../blockDefs.js'
import { ANIM_PRESETS, ANIM_CATEGORIES } from '../animPresets.js'
import { PRESET_TO_BLOCKS } from '../presetBlocks.js'

defineEmits(['add', 'applyPreset'])

const tab = ref('blocks')

function defsByCat(cat) {
  const out = {}
  Object.entries(BLOCK_DEFS).forEach(([t, d]) => { if (d.cat === cat) out[t] = d })
  return out
}

/** 该分类下能积木化的预设（按 ANIM_PRESETS 定义顺序） */
function presetsByCat(cat) {
  return Object.keys(ANIM_PRESETS).filter(k => ANIM_PRESETS[k].category === cat && PRESET_TO_BLOCKS[k])
}

function onDragStart(e, type) {
  e.dataTransfer.setData('text/block', type)
  e.dataTransfer.effectAllowed = 'copy'
}
</script>

<style scoped>
.blib { padding: 8px; }
.blib-tabs { display: flex; gap: 4px; margin-bottom: 8px; }
.blib-tab {
  flex: 1; padding: 4px 0;
  border: 1px solid #444; border-radius: 6px;
  background: #2d2d2d; color: #aaa; font-size: 12px; cursor: pointer;
}
.blib-tab.active { background: #0f3554; border-color: #0078d4; color: #fff; }
.blib-cat { margin-bottom: 10px; }
.blib-cat-name { font-weight: 700; font-size: 12px; margin-bottom: 4px; }
.blib-block {
  display: flex; align-items: center; gap: 6px;
  background: var(--blk);
  color: #fff;
  border-radius: 4px 12px 12px 4px;
  padding: 5px 8px 5px 10px;
  font-size: 12px;
  margin-bottom: 4px;
  cursor: grab;
  user-select: none;
}
.blib-block:hover { filter: brightness(1.1); }
.blib-name { font-weight: 600; }
.blib-hat {
  font-size: 9px; background: rgba(255,255,255,0.3);
  padding: 1px 5px; border-radius: 8px;
}
.blib-preset {
  display: flex; align-items: center; justify-content: space-between; gap: 6px;
  background: #3a2a1e;
  border: 1px solid #6b4a2a;
  color: #ffd9a8;
  border-radius: 6px;
  padding: 5px 10px;
  font-size: 12px;
  margin-bottom: 4px;
  cursor: pointer;
  user-select: none;
}
.blib-preset:hover { border-color: #ff8a3c; background: #4a3525; }
.blib-preset-name { font-weight: 600; }
.blib-preset-arrow { font-size: 10px; color: #b98a5a; }
.blib-tip { color: #666; font-size: 10px; margin-top: 8px; line-height: 1.6; }
.blib-tip2 { color: #775544; font-size: 10px; margin-top: 4px; line-height: 1.6; }
</style>
