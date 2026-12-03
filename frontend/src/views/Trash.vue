<template>
  <div style="max-width: 720px; margin: 0 auto; padding: 24px 20px;">
    <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 16px; flex-wrap: wrap;">
      <span style="font-size: 20px; font-weight: 700; color: #333;">🗑 废稿区（回收站）</span>
      <span style="font-size: 12px; color: #999;">删除的文章在这里，可恢复或彻底删除（彻底删除会连同操作日志一起清除）</span>
    </div>

    <!-- 批量管理工具条 -->
    <div v-if="trashArticles.length" style="display: flex; align-items: center; gap: 8px; margin-bottom: 12px; padding: 8px 12px; background: #f5f7fa; border-radius: 8px; flex-wrap: wrap;">
      <button class="trash-batch-btn" @click="batchMode = !batchMode">{{ batchMode ? '✕ 退出批量' : '☑ 批量管理' }}</button>
      <template v-if="batchMode">
        <span style="font-size: 12px; color: #666;">已选 {{ selected.size }} 项</span>
        <button class="trash-batch-mini" @click="selectAll">全选</button>
        <button class="trash-batch-mini" @click="clearSelection">清空</button>
        <button class="trash-batch-mini" style="color: #1a73e8; border-color: #cfe0ff;" :disabled="!selected.size" @click="batchRestore">↩️ 恢复选中（{{ selected.size }}）</button>
        <n-popconfirm @positive-click="batchPurge" :positive-button-props="{ type: 'error' }"
          :positive-text="'彻底删除'" :negative-text="'取消'" :disabled="!selected.size">
          <template #trigger>
            <button class="trash-batch-mini trash-batch-danger" :disabled="!selected.size">🗑️ 彻底删除选中（{{ selected.size }}）</button>
          </template>
          彻底删除后不可恢复，且这些文章的日志也会一并清除，确定？
        </n-popconfirm>
      </template>
    </div>

    <n-alert v-if="!loading && !trashArticles.length" type="info" style="margin-bottom: 12px;">
      废稿区是空的 —— 删除的文章会出现在这里
    </n-alert>

    <div v-if="loading" style="padding: 40px; text-align: center; color: #999;">加载中...</div>

    <div v-for="a in trashArticles" :key="a.id"
      :style="{
        display: 'flex', alignItems: 'center', gap: '12px', padding: '12px 14px', marginBottom: '8px',
        background: selected.has(a.id) ? '#e8f0fe' : '#fafafa',
        border: selected.has(a.id) ? '1px solid #1a73e8' : '1px solid #eee',
        borderRadius: '10px', cursor: batchMode ? 'pointer' : 'default',
      }"
      @click="batchMode ? toggleSelect(a.id) : null">
      <span v-if="batchMode" style="font-size: 15px; flex-shrink: 0;">{{ selected.has(a.id) ? '✅' : '⬜' }}</span>
      <div style="flex: 1; min-width: 0;">
        <div style="font-weight: 500; color: #444; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">{{ a.title }}</div>
        <div style="font-size: 12px; color: #999; margin-top: 2px;">
          删除于 {{ fmtDateTime(a.updated_at) }}
          <span v-if="a.summary" style="margin-left: 8px;">{{ a.summary }}</span>
        </div>
      </div>
      <template v-if="!batchMode">
        <n-button size="small" type="primary" ghost @click="restoreArticle(a.id)">↩️ 恢复</n-button>
        <n-popconfirm @positive-click="purgeArticle(a.id)" :positive-button-props="{ type: 'error' }"
          :positive-text="'彻底删除'" :negative-text="'取消'">
          <template #trigger>
            <n-button size="small" type="error" ghost>🗑️ 彻底删除</n-button>
          </template>
          彻底删除后不可恢复，且该文章的日志也会一并清除，确定？
        </n-popconfirm>
      </template>
    </div>
  </div>
</template>

<script setup>
import { fmtDateTime } from '../utils/datetime.js'
import { ref, onMounted } from 'vue'
import axios from 'axios'
import { useMessage } from 'naive-ui'
import { removeArticleLog } from '../utils/opLog.js'

const message = useMessage()
const trashArticles = ref([])
const loading = ref(false)
const batchMode = ref(false)
const selected = ref(new Set())

async function loadTrash() {
  loading.value = true
  try {
    const r = await axios.get('/api/articles')
    trashArticles.value = (r.data || []).filter(a => a.status === 'trash')
  } catch {
    message.error('无法连接后端')
  } finally {
    loading.value = false
  }
}

async function restoreArticle(id) {
  try {
    await axios.post(`/api/articles/${id}/restore`)
    message.success('已恢复，可在「写文章」里找到')
    await loadTrash()
  } catch {
    message.error('恢复失败')
  }
}

async function purgeArticle(id) {
  try {
    await axios.delete(`/api/articles/${id}/purge`)
    removeArticleLog(id) // 彻底删除：文章日志一并清除
    message.success('已彻底删除（日志已清除）')
    await loadTrash()
  } catch {
    message.error('删除失败')
  }
}

// ===== 批量管理 =====
// 注：`@click="selected.clear()"` 是**可以**的 —— Vue 3 的集合 handler（ref(new Set())）
// 对 `clear` 会触发该集合的全部依赖（实测 @vue/reactivity 3.5：size / has 都重算），
// 别被"改内部不换引用"的直觉骗去改代码。真正的旧 bug 是下面的"报成功数"。
function clearSelection() {
  selected.value = new Set()
}
function toggleSelect(id) {
  const s = new Set(selected.value)
  s.has(id) ? s.delete(id) : s.add(id)
  selected.value = s
}
function selectAll() {
  selected.value = new Set(trashArticles.value.map(a => a.id))
}
async function batchRestore() {
  const ids = [...selected.value]
  if (!ids.length) return
  let ok = 0
  for (const id of ids) {
    try { await axios.post(`/api/articles/${id}/restore`); ok++ } catch { /* 单个失败继续 */ }
  }
  // 以前不管成败都报「已恢复 N 篇」（N=选中的个数），用户以为全好了，其实可能一篇都没恢复
  if (ok === ids.length) message.success(`已恢复 ${ok} 篇文章`)
  else message.warning(`已恢复 ${ok} / ${ids.length} 篇（其余失败，可重试）`)
  selected.value = new Set()
  await loadTrash()
}
async function batchPurge() {
  const ids = [...selected.value]
  if (!ids.length) return
  let ok = 0
  for (const id of ids) {
    try {
      await axios.delete(`/api/articles/${id}/purge`)
      removeArticleLog(id)
      ok++
    } catch { /* 单个失败继续 */ }
  }
  if (ok === ids.length) message.success(`已彻底删除 ${ok} 篇文章（日志已清除）`)
  else message.warning(`已彻底删除 ${ok} / ${ids.length} 篇（其余失败，可重试）`)
  selected.value = new Set()
  await loadTrash()
}

onMounted(loadTrash)
</script>

<style scoped>
.trash-batch-btn {
  font-size: 12px; color: #1a73e8; background: #f0f6ff; border: 1px solid #cfe0ff;
  border-radius: 6px; padding: 3px 10px; cursor: pointer;
}
.trash-batch-mini {
  font-size: 12px; color: #1a73e8; background: #fff; border: 1px solid #d0d7de;
  border-radius: 5px; padding: 2px 9px; cursor: pointer;
}
.trash-batch-mini:disabled { opacity: 0.4; cursor: not-allowed; }
.trash-batch-danger { color: #d93025; border-color: #f0c0c0; }
</style>
