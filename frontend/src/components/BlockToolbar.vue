<template>
  <div class="block-toolbar">
    <div class="block-toolbar__title">积木工具栏</div>
    <div class="block-toolbar__buttons">
      <button
        v-for="btn in buttons" :key="btn.id"
        class="block-toolbar__btn"
        @click="insertBlock(btn)"
        :title="btn.tip"
      >
        <span class="block-toolbar__icon">{{ btn.icon }}</span>
        <span class="block-toolbar__label">{{ btn.label }}</span>
      </button>
    </div>
  </div>
</template>

<script setup>
import { BLOCK_BUTTONS } from './blockButtons.js'

const emit = defineEmits(['insert'])

const buttons = BLOCK_BUTTONS.concat([
  {
    id: 'pptboard', icon: '📑', label: 'PPT 板', tip: '插入 PPT 式自由画板：图层自由拖拽/缩放，可锁定固定导出',
    html: '<section data-anim="{&quot;type&quot;:&quot;pptboard&quot;,&quot;layers&quot;:[],&quot;width&quot;:640,&quot;height&quot;:480}" style="position:relative;width:100%;max-width:640px;overflow:hidden;border:1px dashed #1a73e8;border-radius:8px;background:#fff;"><div style="padding:60px 20px;text-align:center;color:#999;font-size:14px;">📑 空 PPT 板（双击打开工作台编辑）</div></section>',
  },
  {
    id: 'image', icon: '🖼', label: '图片', tip: '插入图片（从图库选择）',
    html: '<section style="margin:12px 0;"><div class="sg-img-ph" style="width:100%;aspect-ratio:16/9;border:1px dashed #c9d2de;border-radius:9px;background:#f7f8fa;display:flex;align-items:center;justify-content:center;font-size:13px;color:#999;cursor:pointer;">🖼️ 点击插入图片</div></section>',
  },
])

function insertBlock(btn) {
  emit('insert', btn)
}
</script>

<style scoped>
.block-toolbar {
  margin-bottom: 8px;
  padding: 8px 12px;
  background: #fafafa;
  border: 1px solid #e0e0e0;
  border-radius: 8px;
}
.block-toolbar__title {
  font-size: 11px;
  color: #999;
  margin-bottom: 6px;
}
.block-toolbar__buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.block-toolbar__btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  border: 1px solid #ddd;
  border-radius: 6px;
  background: white;
  cursor: pointer;
  font-size: 13px;
  color: #333;
  transition: all 0.12s;
}
.block-toolbar__btn:hover {
  border-color: #1a73e8;
  color: #1a73e8;
  background: #f0f6ff;
}
.block-toolbar__icon {
  font-size: 14px;
  font-weight: bold;
}
.block-toolbar__label {
  font-size: 12px;
}
</style>
