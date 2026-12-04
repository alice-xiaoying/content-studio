<template>
  <div class="gal-page">
    <!-- 两个页签：图库 / 编辑图片。
         以前「编辑」是藏在图片详情弹窗底部、跳去一个没有返回按钮的独立页
         （只能靠点左侧导航再回来才能退出），这里改成同一页面内切换。 -->
    <div class="gal-tabs">
      <button class="gal-tab" :class="{ on: tab === 'gallery' }" @click="tab = 'gallery'">
        图库
      </button>
      <button class="gal-tab" :class="{ on: tab === 'editor' }" @click="openEditor()">
        编辑图片
      </button>
      <span class="gal-tab-hint">
        {{ tab === 'editor'
          ? '画完可「覆盖原图」（路径不变，文章里的引用跟着更新）或「另存为新图」'
          : '在图片详情里点「编辑」会带着这张图直接进编辑页' }}
      </span>
    </div>

    <div v-show="tab === 'gallery'" class="gal-inner">
    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; flex-wrap: wrap; gap: 8px;">
      <h2 style="margin: 0;">图片库</h2>
      <div style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center;">
        <n-button v-if="selectedIds.size > 0" type="error" @click="batchDelete">
          删除选中 ({{ selectedIds.size }})
        </n-button>
        <n-button v-if="selectedIds.size > 0" @click="batchWatermark" :loading="batchWmLoading" secondary>
          {{ batchWmLoading ? '去水印中 (' + batchWmDone + '/' + selectedIds.size + ')' : '批量去水印' }}
        </n-button>
        <n-button v-if="selectedIds.size > 0" secondary @click="cancelSelection">
          取消选择
        </n-button>
        <n-input v-model:value="searchText" placeholder="搜索图片..." clearable style="width: 180px;" @keyup.enter="loadImages" />
        <n-button @click="loadImages">搜索</n-button>
        <n-button @click="showAiFilter = true">AI 筛选</n-button>
        <n-upload :default-upload="false" accept="image/*" multiple @change="handleUpload">
          <n-button type="primary">+ 上传</n-button>
        </n-upload>
      </div>
    </div>

    <n-tag v-for="t in tags" :key="t.name"
      :type="activeTag === t.name ? 'primary' : 'default'"
      style="margin: 0 4px 8px 0; cursor: pointer;"
      @click="activeTag = activeTag === t.name ? '' : t.name; loadImages()">
      {{ t.name }} ({{ t.total }})
    </n-tag>

    <n-spin :show="loading">
      <n-empty v-if="!loading && images.length === 0" description="暂无图片" style="margin-top: 60px;" />
      <div style="display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 16px;">
        <n-card v-for="img in images" :key="img.id" :title="img.original_name" size="small"
          hoverable
          :style="selectedIds.has(img.id) ? 'cursor: pointer; outline: 3px solid #1a73e8; outline-offset: -3px;' : 'cursor: pointer;'"
          @click="onImageClick($event, img)">
          <div v-if="selectedIds.has(img.id)" style="position: absolute; top: 8px; left: 8px; width: 24px; height: 24px; background: #1a73e8; border-radius: 4px; display: flex; align-items: center; justify-content: center; color: white; font-size: 14px; font-weight: bold; z-index: 1;">✓</div>
          <img :src="getImageUrl(img.filepath)" width="100%" height="160px" style="object-fit: cover; border-radius: 4px;" />
          <template #footer>
            <div style="font-size: 12px; color: #999; display: flex; justify-content: space-between;">
              <span>{{ img.width }}x{{ img.height }}</span>
              <span>{{ formatSize(img.file_size) }}</span>
              <n-tag size="tiny" :type="img.source === 'ai' ? 'warning' : 'default'">{{ img.source }}</n-tag>
            </div>
          </template>
        </n-card>
      </div>
    </n-spin>

    <n-modal v-model:show="showAiFilter" title="AI 筛选图片" style="width: 500px;" preset="card">
      <n-form>
        <n-form-item label="筛选条件">
          <n-input v-model:value="aiFilterCriteria" type="textarea" :rows="3"
            placeholder="例如：选出适合做封面的图片 / 选出有学生的照片 / 选出风景类图片" />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-button @click="aiFilterImages" :loading="aiFilterLoading" type="primary" style="width: 100%;">
          {{ aiFilterLoading ? '筛选中...' : '开始筛选' }}
        </n-button>
      </template>
    </n-modal>

    <n-modal v-model:show="showDetailModal" style="width: 700px;" preset="card" :title="selectedImage?.original_name || '图片详情'">
      <div v-if="selectedImage" style="text-align: center;">
        <img :src="getImageUrl(selectedImage.filepath)" width="100%" style="max-height: 400px; object-fit: contain;" />
        <n-descriptions :column="2" size="small" style="margin-top: 16px;">
          <n-descriptions-item label="尺寸">{{ selectedImage.width }} x {{ selectedImage.height }}</n-descriptions-item>
          <n-descriptions-item label="文件大小">{{ formatSize(selectedImage.file_size) }}</n-descriptions-item>
          <n-descriptions-item label="来源">{{ selectedImage.source }}</n-descriptions-item>
          <n-descriptions-item label="上传时间">{{ fmtDate(selectedImage.created_at) }}</n-descriptions-item>
          <n-descriptions-item label="标签">{{ selectedImage.tags?.join(', ') || '无' }}</n-descriptions-item>
        </n-descriptions>
        <div v-if="selectedImage.description" style="text-align: left; margin-top: 8px;">
          <div style="font-size: 13px; color: #666; margin-bottom: 4px;">AI 描述：</div>
          <div style="font-size: 13px; background: #f5f5f5; padding: 8px; border-radius: 4px;">{{ selectedImage.description }}</div>
        </div>
      </div>
      <template #footer>
        <div style="display: flex; gap: 8px;">
          <n-button @click="editImage">编辑</n-button>
          <!-- C1（休整批C，DSH P0-2）：图库送生图入口（img2img 链路原先只有消费端没发起端）。
               带 imageId + workflowId=img2img 跳 /ai-workflow?tab=workbench，WorkbenchPanel 收到 props 后自动选中
               图生图工作流并把本图填进入口图位（详见 WorkbenchPanel；AI 生成已并入「AI 工作流」页）。 -->
          <n-button tertiary @click="sendToGenerate" title="把这张图作为原图送进图生图工作流">去生图</n-button>
          <n-button @click="aiAnalyzeImage" :loading="analyzeLoading">AI 分析标签</n-button>
          <n-popconfirm @positive-click="deleteSelectedImage">
            <template #trigger><n-button type="error" secondary>删除</n-button></template>
            确定删除这张图片？
          </n-popconfirm>
        </div>
      </template>
    </n-modal>
    </div>

    <!-- 编辑页：图库页签不动（v-show 保状态），切回来还是原来的筛选/滚动 -->
    <ImageEditor
      v-if="tab === 'editor'"
      :image-id="editImageId"
      embedded
      @back="tab = 'gallery'"
      @saved="onEditedSaved"
    />
  </div>
</template>

<script setup>
import { fmtDate } from '../utils/datetime.js'
import { ref, nextTick, onMounted } from 'vue'
import { useMessage } from 'naive-ui'
import { useRoute, useRouter } from 'vue-router'
import ImageEditor from './ImageEditor.vue'
import { describeApiError } from '../utils/apiError.js'
import axios from 'axios'

const message = useMessage()
const route = useRoute()
const router = useRouter()

// 页签：gallery（图库）/ editor（编辑图片）
const tab = ref(route.query?.tab === 'editor' ? 'editor' : 'gallery')
const editImageId = ref(route.query?.imageId ? Number(route.query.imageId) : null)

function openEditor(img) {
  if (img && img.id) editImageId.value = img.id
  tab.value = 'editor'
}

function onEditedSaved() {
  // 覆盖原图后图库里的缩略图要重拉（文件名没变，但内容变了）
  loadImages()
}

const images = ref([])
const tags = ref([])
const loading = ref(false)
const searchText = ref('')
const activeTag = ref('')
const showAiFilter = ref(false)
const aiFilterCriteria = ref('')
const aiFilterLoading = ref(false)
const showDetailModal = ref(false)
const selectedImage = ref(null)
const analyzeLoading = ref(false)

// 批量选择
const selectedIds = ref(new Set())
const batchWmLoading = ref(false)
const batchWmDone = ref(0)
const batchWmFailed = ref(0)
const batchWmCancelled = ref(false)

// C10（休整批C）：批量去水印在跑的时候，「取消选择」不能只是清勾选——在途循环要真的停下来
// （原来按钮只清 selectedIds，循环仍按启动时抓的 ids 数组跑完全部，用户看着像"取消不掉"）。
function cancelSelection() {
  if (batchWmLoading.value) {
    batchWmCancelled.value = true
    message.info('正在停止批量去水印…')
  }
  // 换新 Set 与其它批量面板写法统一（clear() 在 Vue 3 集合 handler 下同样有效）
  selectedIds.value = new Set()
}

async function batchWatermark() {
  const ids = [...selectedIds.value]
  if (ids.length === 0) return
  batchWmLoading.value = true
  batchWmDone.value = 0
  batchWmFailed.value = 0
  for (const id of ids) {
    try {
      // C10（休整批C）：用户在跑的过程中点了「取消选择」→ 立刻停，不再处理剩余图片
      if (batchWmCancelled.value) break
      const info = (await axios.get('/api/images/' + id)).data
      const result = await axios.post('/api/ai/auto-watermark', { image_url: '/' + info.filepath.replace(/\\/g, '/') })
      // 后端失败时是 200 + {error}（ComfyUI 离线/没检出蒙版），
      // 旧代码直接 fetch(undefined) → 抛错 → 被裸 catch 吞掉 → 用户看到"批量完成"其实一张没成
      if (result.data?.error || !result.data?.image_url) throw new Error(result.data?.error || '未返回图片')
      // 保存去水印结果到图库
      // C1+（休整批C）：原写死 http://127.0.0.1:8000 —— 后端换端口就取回失败（同 F1 前端侧）
      const resp = await fetch(result.data.image_url)
      const blob = await resp.blob()
      const form = new FormData()
      form.append('file', blob, 'wm_' + Date.now() + '_' + id + '.png')
      form.append('tags', '去水印')
      await axios.post('/api/images/upload', form)
    } catch { batchWmFailed.value++ }
    batchWmDone.value++
  }
  const cancelled = batchWmCancelled.value
  batchWmCancelled.value = false
  selectedIds.value = new Set()
  batchWmLoading.value = false
  if (cancelled) message.info(`已取消批量去水印（完成 ${batchWmDone.value} 张）`)
  else if (batchWmFailed.value >= ids.length) message.error(`批量去水印全部失败（${batchWmFailed.value} 张）：检查 ComfyUI 是否已启动`)
  else if (batchWmFailed.value) message.warning(`批量去水印完成 ${batchWmDone.value - batchWmFailed.value} 张，失败 ${batchWmFailed.value} 张`)
  else message.success('批量去水印完成')
  await loadImages()
  await loadTags()
}

function onImageClick(e, img) {
  if (e.ctrlKey || e.metaKey) {
    // Ctrl+点击：切换选择
    if (selectedIds.value.has(img.id)) {
      selectedIds.value.delete(img.id)
    } else {
      selectedIds.value.add(img.id)
    }
  } else {
    // 普通点击：打开详情
    showDetail(img)
  }
}

async function batchDelete() {
  const count = selectedIds.value.size
  if (count === 0) return
  const confirmed = confirm('确定删除选中的 ' + count + ' 张图片？此操作不可撤销。')
  if (!confirmed) return
  const ids = [...selectedIds.value]
  let success = 0
  for (const id of ids) {
    try {
      await axios.delete('/api/images/' + id)
      success++
    } catch { /* 单个失败继续下一个 */ }
  }
  selectedIds.value = new Set()
  message.success('成功删除 ' + success + ' / ' + count + ' 张')
  await loadImages()
  await loadTags()
}

function getImageUrl(path) {
  if (!path) return ''
  // C1（休整批C，F1 前端版）：原来硬编码 http://localhost:8000/ —— 后端实际跑 8010 时
  // 整个图库页图片全裂。前后端同源，直接用根相对路径（与 GalleryPicker 的 img.filepath 一致）。
  return '/' + path.replace(/\\/g, '/').replace(/^\/+/, '')
}

function formatSize(bytes) {
  if (!bytes) return '0 B'
  const sizes = ['B', 'KB', 'MB']
  const i = Math.floor(Math.log(bytes) / Math.log(1024))
  return (bytes / Math.pow(1024, i)).toFixed(1) + ' ' + sizes[i]
}

async function loadImages() {
  loading.value = true
  try {
    const params = {}
    if (searchText.value) params.search = searchText.value
    if (activeTag.value) params.tag = activeTag.value
    const r = await axios.get('/api/images', { params })
    images.value = r.data
  } catch (e) {
    message.warning('无法连接后端，请确认后端已启动')
  } finally {
    loading.value = false
  }
}

async function loadTags() {
  try { const r = await axios.get('/api/tags/stats'); tags.value = r.data } catch (e) { /* */ }
}

// ⚠️ 只处理**这一次新增的那个文件**（file），不要遍历 fileList。
// naive-ui 的 onChange 回传的是「累积后的完整列表」，且这里没绑 v-model:file-list，
// 列表只增不减 → 选第 2 张时会把第 1 张再传一遍，第 3 张时前两张各再传一遍
// （图库里凭空多出一堆重复图，用户只看到"上传了 1 张却出来 3 张"）。
async function handleUpload({ file }) {
  const raw = file && file.file
  if (!raw) return
  const form = new FormData()
  form.append('file', raw)
  try {
    await axios.post('/api/images/upload', form)
    message.success('上传成功: ' + (file.name || raw.name || ''))
  } catch (e) {
    message.error('上传失败: ' + (file.name || raw.name || '') + describeApiError(e, '上传').replace(/^上传失败/, ''))
  }
  await loadImages(); await loadTags()
}

async function aiAnalyzeImage() {
  if (!selectedImage.value) return
  analyzeLoading.value = true
  try {
    const r = await axios.post('/api/images/ai-analyze/' + selectedImage.value.id)
    selectedImage.value.description = r.data.description
    message.success('分析完成'); await loadImages()
  } catch { message.error('分析失败') } finally { analyzeLoading.value = false }
}

async function aiFilterImages() {
  if (!aiFilterCriteria.value) { message.warning('请输入筛选条件'); return }
  aiFilterLoading.value = true
  try {
    const r = await axios.post('/api/images/ai-filter', {
      criteria: aiFilterCriteria.value,
      image_ids: images.value.map(i => i.id),
    })
    // ⚠️ 后端 ai-filter 只回 {id, filename, description, tags}（精简结构），
    // 直接 `images.value = r.data.images` 会让卡片丢掉 filepath / original_name /
    // width / height / file_size / source —— 整面图片墙变成碎图 + 空标题。
    // 按 id 合并回原对象，只覆盖 AI 给的字段。
    const brief = r.data.images || []
    const byId = new Map(brief.map(x => [x.id, x]))
    images.value = images.value
      .filter(i => byId.has(i.id))
      .map(i => ({ ...i, ...byId.get(i.id) }))
    showAiFilter.value = false
    message.success('筛选完成，找到 ' + images.value.length + ' 张')
  } catch { message.error('筛选失败') } finally { aiFilterLoading.value = false }
}

async function deleteSelectedImage() {
  if (!selectedImage.value) return
  try {
    await axios.delete('/api/images/' + selectedImage.value.id)
    message.success('删除成功')
    showDetailModal.value = false
    await loadImages(); await loadTags()
  } catch { message.error('删除失败') }
}

function showDetail(img) {
  selectedImage.value = img
  showDetailModal.value = true
}

function editImage() {
  if (!selectedImage.value) return
  const id = selectedImage.value.id
  const name = selectedImage.value.original_name
  showDetailModal.value = false
  editImageId.value = null       // 先清掉，保证同一个 id 也能触发子组件重新载入
  nextTick(() => openEditor({ id }))
  console.log('[gallery] 打开编辑:', id, name)
}

// C1（休整批C）：图库 → 生图。默认送「图生图 · 重绘」（img2img）工作流，
// 由 WorkbenchPanel 的 initialWorkflowId/initialImageId props 承接预选与预填。
function sendToGenerate() {
  if (!selectedImage.value) return
  showDetailModal.value = false
  router.push({ path: '/ai-workflow', query: { tab: 'workbench', workflowId: 'img2img', imageId: selectedImage.value.id } })
}

onMounted(() => { loadImages(); loadTags() })
</script>

<style scoped>
.gal-page { padding: 16px 20px 24px; max-width: 1240px; margin: 0 auto; }
.gal-tabs {
  display: flex; align-items: center; gap: 6px;
  border-bottom: 1px solid #eef0f3; margin-bottom: 14px; padding-bottom: 8px;
  flex-wrap: wrap;
}
.gal-tab {
  height: 32px; padding: 0 14px; border-radius: 7px; cursor: pointer;
  border: 1px solid #e3e6eb; background: #fff; color: #444; font-size: 13px;
}
.gal-tab:hover { border-color: #cfe0fb; color: #1a73e8; }
.gal-tab.on { background: #1a73e8; border-color: #1a73e8; color: #fff; font-weight: 600; }
.gal-tab-hint { font-size: 11.5px; color: #9aa0a6; margin-left: 6px; }
.gal-inner { }
</style>
