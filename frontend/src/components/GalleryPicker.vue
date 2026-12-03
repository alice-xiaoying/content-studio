<template>
  <div class="gallery-picker">
    <!-- 顶部搜索 -->
    <div style="display:flex;gap:8px;margin-bottom:12px;">
      <n-input v-model:value="searchText" placeholder="搜索图片..." size="small" clearable @clear="loadImages" />
      <n-button size="small" @click="uploadNew">上传</n-button>
    </div>

    <!-- 图片网格 -->
    <div :style="{ display: 'grid', gridTemplateColumns: 'repeat(' + columns + ',1fr)', gap: '8px' }">
      <div
        v-for="img in images" :key="img.id"
        class="gallery-picker__item"
        :class="{ selected: selectedId === img.id }"
        @click="selectImage(img)"
      >
        <img :src="imageSrc(img)" :alt="img.original_name" loading="lazy" />
        <div class="gallery-picker__overlay">
          <n-button size="tiny" @click.stop="insertImage(img)">插入</n-button>
        </div>
      </div>
    </div>

    <div v-if="images.length === 0 && !loading" style="text-align:center;color:#999;padding:24px;font-size:13px;">
      暂无图片，点击上方「上传」按钮
    </div>

    <div v-if="loading" style="text-align:center;color:#999;padding:24px;">
      加载中...
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import axios from 'axios'
import { useMessage } from 'naive-ui'

const emit = defineEmits(['select', 'insert'])
const props = defineProps({
  columns: { type: Number, default: 3 }, // 网格列数：选图模式传 2 让缩略图更大
})

const message = useMessage()
const images = ref([])
const loading = ref(false)
const searchText = ref('')
const selectedId = ref(null)

onMounted(() => { loadImages() })

/**
 * 第 46 批：GET /api/images 的 filepath 是相对路径 "uploads/xxx.png"，
 * 直接塞给 <img src> 会按当前 SPA 路由解析成 /editor/uploads/... → 404 → 裂图。
 * 而 <img> 用百分比高度 + aspect-ratio 父容器，裂图没有固有尺寸就塌成"一对白线"。
 * 统一补成根相对 URL（与 Gallery.vue getImageUrl / 上传返回的 /uploads/ 一致）。
 */
function imageSrc(img) {
  const raw = String(img?.filepath || img?.thumbnail_path || '').replace(/\\/g, '/')
  if (img?.filename) return '/uploads/' + String(img.filename).replace(/\\/g, '/')
  const i = raw.toLowerCase().indexOf('uploads/')
  const p = i >= 0 ? raw.slice(i) : raw.replace(/^\/+/, '')
  return p ? '/' + p : ''
}

async function loadImages() {
  loading.value = true
  try {
    const r = await axios.get('/api/images', { params: { search: searchText.value } })
    images.value = r.data
  } catch { message.warning('加载图库失败') }
  finally { loading.value = false }
}

function selectImage(img) {
  selectedId.value = img.id
  emit('select', img)
}

function insertImage(img) {
  emit('insert', img)
}

function uploadNew() {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = 'image/*'
  input.onchange = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    const form = new FormData()
    form.append('file', file)
    try {
      await axios.post('/api/images/upload', form)
      message.success('上传成功')
      loadImages()
    } catch { message.error('上传失败') }
  }
  input.click()
}
</script>

<style scoped>
.gallery-picker__item {
  position: relative;
  border-radius: 6px;
  overflow: hidden;
  cursor: pointer;
  aspect-ratio: 1;
  min-height: 96px;            /* 裂图/懒加载时也不塌成一条线 */
  background: #f2f2f2;
  border: 2px solid transparent;
  transition: border-color 0.15s;
}
.gallery-picker__item img {
  width: 100%;
  height: 100%;
  min-height: 96px;
  object-fit: cover;
  display: block;
}
.gallery-picker__item.selected {
  border-color: #1a73e8;
}
.gallery-picker__item:hover .gallery-picker__overlay {
  opacity: 1;
}
.gallery-picker__overlay {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  background: rgba(0,0,0,0.5);
  padding: 6px;
  text-align: center;
  opacity: 0;
  transition: opacity 0.15s;
}
</style>
