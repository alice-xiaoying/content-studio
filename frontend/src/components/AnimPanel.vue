<template>
  <div class="anim-panel" @click.stop>
    <div class="ap-head">🎬 动画</div>

    <!-- 未选中积木：引导 -->
    <div v-if="!hasSelection" class="ap-empty">
      <div class="ap-empty-icon">👆</div>
      <div>请先点击选中一个积木<br />（蓝框框住的即操作对象）</div>
    </div>

    <template v-else>
      <!-- 已有效果：编辑模式 -->
      <template v-if="hasAnim">
        <div class="ap-current">
          当前：<b>{{ currentName }}</b> · {{ triggerName }}
        </div>

        <!-- 动画效果（分类） -->
        <div v-for="cat in ANIM_CATEGORIES" :key="cat.key" class="ap-section">
          <div class="ap-label">{{ cat.label }}</div>
          <div class="ap-grid">
            <button
              v-for="(p, key) in presetsByCat(cat.key)"
              :key="key"
              class="ap-effect"
              :class="{ active: anim.effect === key }"
              @click="setEffect(key)"
              :title="p.name"
            >{{ p.name }}</button>
          </div>
        </div>

        <!-- 触发方式 -->
        <div class="ap-section">
          <div class="ap-label">触发方式</div>
          <div class="ap-triggers">
            <button
              v-for="t in ANIM_TRIGGERS"
              :key="t.value"
              class="ap-trigger"
              :class="{ active: anim.trigger === t.value }"
              @click="setTrigger(t.value)"
            >{{ t.name }}</button>
          </div>
          <div class="ap-tip">{{ triggerTip }}</div>
        </div>

        <!-- 参数 -->
        <div class="ap-section">
          <div class="ap-label">参数</div>
          <div class="ap-params">
            <label class="ap-field">
              <span>时长</span>
              <input type="number" min="100" step="100" class="ap-input" v-model.number="anim.duration" @change="apply" />
              <span class="ap-unit">ms</span>
            </label>
            <label class="ap-field">
              <span>延迟</span>
              <input type="number" min="0" step="100" class="ap-input" v-model.number="anim.delay" @change="apply" />
              <span class="ap-unit">ms</span>
            </label>
            <label class="ap-field">
              <span>缓动</span>
              <select class="ap-input" v-model="anim.easing" @change="apply">
                <option v-for="e in ANIM_EASINGS" :key="e.value" :value="e.value">{{ e.name }}</option>
              </select>
            </label>
            <label v-if="anim.trigger === 'loop'" class="ap-field">
              <span>循环次数</span>
              <input type="number" min="-1" class="ap-input" v-model.number="anim.count" @change="apply" title="-1 = 无限循环" />
              <span class="ap-unit">-1=无限</span>
            </label>
          </div>
        </div>

        <div class="ap-actions">
          <button class="ap-btn ap-btn-preview" @click="preview">▶ 预览</button>
          <button class="ap-btn ap-btn-remove" @click="removeAnim">✕ 移除动画</button>
        </div>
      </template>

      <!-- 未有效果：选择 -->
      <template v-else>
        <div class="ap-label">选择动画效果（作用于蓝框选中的积木）</div>
        <div v-for="cat in ANIM_CATEGORIES" :key="cat.key" class="ap-section">
          <div class="ap-label">{{ cat.label }}</div>
          <div class="ap-grid">
            <button
              v-for="(p, key) in presetsByCat(cat.key)"
              :key="key"
              class="ap-effect"
              @click="setEffect(key)"
              :title="p.name"
            >{{ p.name }}</button>
          </div>
        </div>
        <div class="ap-tip">动画输出为微信兼容 CSS：公众号里自动/循环/延时可直接播放；点击/悬停在公众号内降级为自动播放。</div>
      </template>
    </template>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, nextTick } from 'vue'
import { useEditorStore } from '../stores/editor'
import { ANIM_PRESETS, ANIM_TRIGGERS, ANIM_EASINGS, ANIM_CATEGORIES, defaultAnim } from './animPresets.js'
import { useMessage } from 'naive-ui'

const store = useEditorStore()
const message = useMessage()

const hasSelection = computed(() => {
  if (store.activeSectionPath && store.activeSectionPath.length) return true
  return store.activeSectionPos !== null && store.activeSectionPos !== undefined
})

const hasAnim = ref(false)
const anim = reactive(defaultAnim())

const currentName = computed(() => (ANIM_PRESETS[anim.effect] ? ANIM_PRESETS[anim.effect].name : anim.effect))
const triggerName = computed(() => {
  const t = ANIM_TRIGGERS.find(x => x.value === anim.trigger)
  return t ? t.name : anim.trigger
})
const triggerTip = computed(() => {
  const tips = {
    auto: '页面加载后播放一次，适合欢迎动画/入场。',
    loop: '一直循环播放，适合轮播、呼吸灯、漂浮装饰。',
    click: '点击积木播放一次（编辑器内）；公众号内降级为自动播放。',
    hover: '鼠标悬停时播放（仅桌面端）；公众号内降级为自动播放。',
    delay: '延迟指定时间后自动播放一次，适合顺序出场。',
  }
  return tips[anim.trigger] || ''
})

function presetsByCat(cat) {
  const list = {}
  Object.entries(ANIM_PRESETS).forEach(([k, v]) => {
    if (v.category === cat) list[k] = v
  })
  return list
}

function loadAnim() {
  const a = store.getActiveSectionAnim()
  hasAnim.value = !!a
  Object.assign(anim, defaultAnim(), a || {})
}

function reload() { nextTick(loadAnim) }
watch(() => store.activeSectionPath, reload)
watch(() => store.activeSectionPos, reload)

function setEffect(key) {
  if (!hasSelection.value) {
    message.warning('请先点击选中一个积木')
    return
  }
  if (!hasAnim.value) {
    Object.assign(anim, defaultAnim())
    hasAnim.value = true
  }
  anim.effect = key
  apply()
}

function setTrigger(v) {
  anim.trigger = v
  anim.count = v === 'loop' ? -1 : 1
  apply()
}

function apply() {
  if (!hasSelection.value) return
  const cfg = { ...anim }
  if (cfg.count === undefined || cfg.count === null || cfg.count === 0) {
    cfg.count = cfg.trigger === 'loop' ? -1 : 1
  }
  const ok = store.setActiveSectionAnim(cfg)
  if (!ok) { message.warning('设置失败：请重新选中积木'); return }
  // 应用后自动预览一次（v-html 重渲染会重置动画，重新触发播放，用户立刻看到效果）
  nextTick(() => preview())
}

/** 预览：让当前动画重播一次（不动配置） */
function preview() {
  const el = store.activeSectionDom
  if (!el) { message.warning('找不到选中积木，请重新点击选中'); return }
  if (anim.trigger === 'click') {
    const cls = `sg-anim-click-${anim.effect}`
    el.classList.remove(cls)
    void el.offsetWidth
    el.classList.add(cls)
    return
  }
  const old = el.style.animationName
  el.style.animationName = 'none'
  void el.offsetWidth
  el.style.animationName = old
}

function removeAnim() {
  store.clearActiveSectionAnim()
  Object.assign(anim, defaultAnim())
  hasAnim.value = false
  message.success('已移除动画')
}
</script>

<style scoped>
.anim-panel {
  padding: 12px;
  font-size: 12px;
}
.ap-head {
  font-weight: 600;
  color: #333;
  margin-bottom: 10px;
  font-size: 13px;
}
.ap-empty {
  padding: 30px 10px;
  text-align: center;
  color: #999;
  font-size: 13px;
  line-height: 1.8;
  background: #fafafa;
  border: 1px dashed #ddd;
  border-radius: 8px;
}
.ap-empty-icon {
  font-size: 28px;
  margin-bottom: 6px;
}
.ap-current {
  background: #e8f0fe;
  color: #1a73e8;
  border-radius: 6px;
  padding: 6px 10px;
  margin-bottom: 10px;
}
.ap-section {
  margin-bottom: 12px;
}
.ap-label {
  color: #888;
  margin-bottom: 6px;
  font-size: 11px;
  font-weight: 600;
}
.ap-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 5px;
}
.ap-effect {
  padding: 6px 4px;
  border: 1px solid #d0d5dd;
  border-radius: 6px;
  background: #fff;
  font-size: 12px;
  color: #555;
  cursor: pointer;
  transition: all 0.1s;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.ap-effect:hover {
  border-color: #1a73e8;
  color: #1a73e8;
}
.ap-effect.active {
  background: #1a73e8;
  border-color: #1a73e8;
  color: #fff;
}
.ap-triggers {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.ap-trigger {
  padding: 4px 8px;
  border: 1px solid #d0d5dd;
  border-radius: 12px;
  background: #fff;
  font-size: 11px;
  color: #666;
  cursor: pointer;
}
.ap-trigger:hover {
  border-color: #1a73e8;
  color: #1a73e8;
}
.ap-trigger.active {
  background: #e8f0fe;
  border-color: #1a73e8;
  color: #1a73e8;
}
.ap-params {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.ap-field {
  display: flex;
  align-items: center;
  gap: 4px;
  color: #666;
}
.ap-field > span {
  width: 60px;
  flex-shrink: 0;
}
.ap-input {
  flex: 1;
  min-width: 0;
  padding: 3px 6px;
  border: 1px solid #d0d5dd;
  border-radius: 5px;
  font-size: 12px;
  outline: none;
  background: #fff;
}
.ap-input:focus {
  border-color: #1a73e8;
}
.ap-unit {
  color: #999;
  flex-shrink: 0;
  font-size: 11px;
}
.ap-actions {
  display: flex;
  gap: 6px;
  margin-top: 10px;
}
.ap-btn {
  flex: 1;
  padding: 6px 0;
  border-radius: 6px;
  font-size: 12px;
  cursor: pointer;
  border: 1px solid transparent;
}
.ap-btn-preview {
  background: #1a73e8;
  color: #fff;
  border-color: #1a73e8;
}
.ap-btn-preview:hover {
  background: #1765cc;
}
.ap-btn-remove {
  background: #fff;
  color: #d32f2f;
  border-color: #f0c0c8;
}
.ap-btn-remove:hover {
  background: #fce4ec;
}
.ap-tip {
  margin-top: 6px;
  color: #999;
  font-size: 11px;
  line-height: 1.6;
}
</style>
