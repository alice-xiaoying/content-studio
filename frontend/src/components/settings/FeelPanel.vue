<template>
  <div class="feel-panel">
    <n-card title="拖拽与微调手感" size="small">
      <n-alert type="info" :show-icon="false" style="margin-bottom: 12px; font-size: 12px; line-height: 1.7;">
        这些参数决定编辑器里「拖积木」和「方向键微调」的手感，改完立即生效，并随
        <code>user_settings.json</code> 一起备份/迁移（换电脑不丢）。
        调乱了就点下面的「恢复默认手感」。
      </n-alert>

      <div class="fp-row">
        <span class="fp-label">拖拽激活方式</span>
        <n-radio-group v-model:value="feel.dragMode" size="small">
          <n-radio-button value="threshold">移动即拖（默认）</n-radio-button>
          <n-radio-button value="longpress">长按后拖</n-radio-button>
        </n-radio-group>
      </div>
      <n-text depth="3" class="fp-hint">
        「移动即拖」按下后移动超过阈值就开始拖；「长按后拖」要按住一小会儿才进入拖拽，
        适合经常误碰到积木的场景（比如触控板）。
      </n-text>

      <div class="fp-row">
        <span class="fp-label">起拖阈值</span>
        <n-input-number v-model:value="feel.dragThresholdPx" size="small" :min="0" :max="40" :step="1" class="fp-num" />
        <span class="fp-unit">px</span>
        <n-text depth="3" class="fp-hint fp-hint-inline">移动多少像素才算"开始拖"（也用于长按模式的防误拖）</n-text>
      </div>

      <div class="fp-row">
        <span class="fp-label">长按激活时长</span>
        <n-input-number v-model:value="feel.longPressMs" size="small" :min="100" :max="1500" :step="50" class="fp-num"
                        :disabled="feel.dragMode !== 'longpress'" />
        <span class="fp-unit">ms</span>
        <n-text depth="3" class="fp-hint fp-hint-inline">
          仅「长按后拖」模式有效{{ feel.dragMode !== 'longpress' ? '（当前模式用不到）' : '' }}
        </n-text>
      </div>

      <div class="fp-row">
        <span class="fp-label">方向键步长</span>
        <n-input-number v-model:value="feel.nudgeStep" size="small" :min="1" :max="50" :step="1" class="fp-num" />
        <span class="fp-unit">px</span>
        <n-text depth="3" class="fp-hint fp-hint-inline">选中积木后按方向键每次移动多少</n-text>
      </div>

      <div class="fp-row">
        <span class="fp-label">方向键步长（Shift）</span>
        <n-input-number v-model:value="feel.nudgeStepShift" size="small" :min="1" :max="200" :step="1" class="fp-num" />
        <span class="fp-unit">px</span>
        <n-text depth="3" class="fp-hint fp-hint-inline">按住 Shift + 方向键的粗调步长</n-text>
      </div>

      <div class="fp-row">
        <span class="fp-label">撤销合并时间窗</span>
        <n-input-number v-model:value="feel.undoCoalesceMs" size="small" :min="0" :max="3000" :step="50" class="fp-num" />
        <span class="fp-unit">ms</span>
        <n-text depth="3" class="fp-hint fp-hint-inline">
          连续改动在这个时间内合并成一步撤销；调小 = 撤销更细，调大 = 撤销更粗
        </n-text>
      </div>

      <div class="fp-actions">
        <n-popconfirm @positive-click="doReset">
          <template #trigger>
            <n-button size="small" :disabled="!changed">恢复默认手感</n-button>
          </template>
          把这 6 项全部恢复成默认值？
        </n-popconfirm>
        <n-tag v-if="changed" size="small" type="warning" :bordered="false">已偏离默认值</n-tag>
        <n-tag v-else size="small" type="success" :bordered="false">当前即默认</n-tag>
      </div>
    </n-card>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useMessage } from 'naive-ui'
import { feel, FEEL_DEFAULTS, resetFeel } from '../../utils/feel.js'

const message = useMessage()

// feel 是 reactive 的，v-model 直接双向绑定 → watch(feel, deep) 自动落盘，无需再手动保存
const changed = computed(() =>
  Object.keys(FEEL_DEFAULTS).some((k) => feel[k] !== FEEL_DEFAULTS[k]))

function doReset() {
  resetFeel()
  message.success('已恢复默认手感')
}
</script>

<style scoped>
.feel-panel :deep(.n-card__content) { padding-top: 14px; }
.fp-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 6px;
}
.fp-label {
  width: 150px;
  flex: 0 0 auto;
  font-size: 13px;
  color: #333;
}
.fp-num { width: 96px; }
.fp-unit {
  font-size: 12px;
  color: #999;
  flex: 0 0 auto;
  margin-left: -4px;
}
.fp-hint {
  font-size: 12px;
  line-height: 1.6;
  display: block;
  margin: 0 0 14px 0;
}
.fp-hint-inline {
  display: inline;
  margin: 0;
  flex: 1 1 auto;
  min-width: 180px;
}
.fp-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 6px;
  padding-top: 12px;
  border-top: 1px dashed #eee;
}
</style>