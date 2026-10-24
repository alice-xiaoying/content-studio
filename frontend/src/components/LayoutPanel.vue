<template>
  <!--
    第 18 批：原「🧩 组件 / 📎 信息」两个 tab 合并成单一面板。
    原因（用户原话）："这个信息我觉得没什么太大意义"——
    里面三项里，「状态」和「模板」本来就已经常驻在标题行（草稿标签 + 模板下拉），纯冗余；
    只剩「标签」一项，已挪到右栏「文章」面板（文章级属性归那里）。
    少一层 tab，组件分类直接可见，少点一次。
  -->
  <div class="lp-wrap">
    <!-- 分类切换：3×3 网格，等宽 -->
    <div class="lp-cats">
      <button
        v-for="cat in categories" :key="cat.key"
        class="lp-cat"
        :class="{ active: activeCategory === cat.key }"
        @click="activeCategory = cat.key"
      >{{ cat.label }}</button>
    </div>

    <!-- 组件列表 -->
    <div class="lp-list">
      <div
        v-for="comp in filteredComponents" :key="comp.id"
        class="lp-comp"
        @click="insertComponent(comp)"
      >
        <div class="lp-comp-main">
          <div class="lp-comp-name">{{ comp.name }}</div>
          <div class="lp-comp-preview">{{ comp.preview }}</div>
        </div>
        <div class="lp-comp-plus">+</div>
      </div>
    </div>
    <div v-if="filteredComponents.length === 0" class="lp-empty">暂无组件</div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { layoutComponents, componentCategories } from './layoutComponents.js'
import { useMessage } from 'naive-ui'

const emit = defineEmits(['insert'])

const message = useMessage()
const activeCategory = ref('header')

const categories = componentCategories

const filteredComponents = computed(() => {
  return layoutComponents.filter(c => c.category === activeCategory.value)
})

function insertComponent(comp) {
  emit('insert', comp)
  message.success(`已插入「${comp.name}」`)
}
</script>

<style scoped>
.lp-wrap {
  padding: 10px;
}

/* 分类：3×3 网格。
   ⚠️ 原来是 9 个 size="tiny"(22px) 按钮 + flex-wrap + gap 4px，
   在 280px 宽里挤成 3 行且每行宽度参差 —— 这是"按钮都挤到一起"的主因之一。 */
.lp-cats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
  margin-bottom: 12px;
}
.lp-cat {
  height: 28px;
  padding: 0 4px;
  font-size: 12px;
  line-height: 1;
  color: #444;
  background: #fff;
  border: 1px solid #dcdcdc;
  border-radius: 4px;
  cursor: pointer;
  transition: background .12s, border-color .12s, color .12s;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-family: inherit;
}
.lp-cat:hover {
  border-color: #1a73e8;
  color: #1a73e8;
  background: #f5f9ff;
}
.lp-cat.active {
  background: #1a73e8;
  border-color: #1a73e8;
  color: #fff;
}

.lp-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.lp-comp {
  display: flex;
  align-items: center;
  gap: 8px;
  border: 1px solid #e8e8e8;
  border-radius: 8px;
  padding: 9px 11px;
  cursor: pointer;
  transition: border-color .15s, box-shadow .15s;
}
.lp-comp:hover {
  border-color: #1a73e8;
  box-shadow: 0 0 0 2px rgba(26, 115, 232, .08);
}
.lp-comp-main {
  flex: 1;
  min-width: 0;
}
.lp-comp-name {
  font-size: 13px;
  font-weight: 500;
  color: #333;
  margin-bottom: 2px;
}
.lp-comp-preview {
  font-size: 11px;
  color: #999;
}
.lp-comp-plus {
  font-size: 18px;
  color: #1a73e8;
  flex-shrink: 0;
}
.lp-empty {
  text-align: center;
  color: #999;
  font-size: 13px;
  padding: 24px 0;
}
</style>
