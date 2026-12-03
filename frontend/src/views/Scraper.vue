<template>
  <div style="padding: 20px; max-width: 900px; margin: 0 auto;">
    <h2>素材站联盟</h2>
    <p style="color:#666;margin-bottom:20px;">输入关键词，一键打开多个免费素材站的搜索结果</p>

    <n-card style="margin-bottom: 24px;">
      <n-form>
        <n-form-item label="搜索关键词">
          <n-input v-model:value="keyword" placeholder="如：校园、运动会、红色教育" size="large" @keyup.enter="searchAll" />
        </n-form-item>
      </n-form>
      <n-button @click="searchAll" :disabled="!keyword" type="primary" size="large" style="width:100%;">
        一键搜索全部素材站
      </n-button>
    </n-card>

    <!-- 素材站 -->
    <n-card title="选择素材站" size="small" style="margin-bottom:20px;">
      <div style="display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 8px;">
        <div v-for="site in sites" :key="site.id"
          @click="toggleSite(site.id)"
          :style="{
            padding:'10px 12px', borderRadius:'8px', cursor:'pointer', fontSize:'13px',
            border: site.active ? '2px solid #1a73e8' : '1px solid #e0e0e0',
            background: site.active ? '#e8f0fe' : '#fafafa'
          }">
          <div style="font-weight:600;">{{ site.name }}</div>
          <div style="font-size:12px;color:#888;margin-top:2px;">{{ site.desc }}</div>
        </div>
      </div>
    </n-card>

    <!-- 搜索链接结果 -->
    <n-card v-if="searchResults.length > 0" title="点击打开搜索">
      <div v-for="r in searchResults" :key="r.id" style="display:flex;align-items:center;padding:10px 0;border-bottom:1px solid #f0f0f0;">
        <div style="flex:1;">
          <div style="font-weight:500;">{{ r.name }}</div>
          <div style="font-size:12px;color:#999;word-break:break-all;">{{ r.url }}</div>
        </div>
        <n-button size="small" @click="openUrl(r.url)" type="primary" ghost>打开</n-button>
      </div>
    </n-card>

    <n-divider />
    <n-card title="从网页提取图片" size="small">
      <n-form>
        <n-form-item label="粘贴网址">
          <n-input v-model:value="targetUrl" placeholder="新闻、博客等包含图片的网页" />
        </n-form-item>
      </n-form>
      <n-button @click="discoverImages" :loading="loading" type="primary" style="width:100%;">提取图片</n-button>
      <div v-if="scrapedImages.length > 0" style="margin-top:16px;">
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:12px;">
          <div v-for="(img,i) in scrapedImages" :key="i" style="text-align:center;">
            <img :src="img.url" width="100%" height="120" style="object-fit:cover;border-radius:4px;" @error="img.broken=true" v-show="!img.broken" />
            <n-checkbox v-model:checked="img.selected" style="margin-top:4px;" />
          </div>
        </div>
        <n-button v-if="scrapedImages.some(i=>i.selected)" @click="downloadSelected" :loading="dlLoading" style="width:100%;margin-top:12px;">下载选中到图库</n-button>
      </div>
    </n-card>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useMessage } from 'naive-ui'
import { describeApiError } from '../utils/apiError.js'
import axios from 'axios'

const message = useMessage()
const keyword = ref('')

const sites = ref([
  { id: 'baidu', name: '百度图片', desc: '国内最大搜索引擎', url: 'https://image.baidu.com/search/index?tn=baiduimage&word=KEYWORD', active: true },
  { id: 'bing', name: 'Bing 图片', desc: '微软搜索，国内可访问', url: 'https://cn.bing.com/images/search?q=KEYWORD&form=HDRSC2', active: true },
  { id: 'sogou', name: '搜狗图片', desc: '国内搜索引擎', url: 'https://pic.sogou.com/pics?query=KEYWORD&mode=1', active: true },
  { id: 'pixabay', name: 'Pixabay', desc: '免费可商用，海外图库', url: 'https://pixabay.com/images/search/KEYWORD/', active: false },
  { id: 'pexels', name: 'Pexels', desc: '免费可商用，海外图库', url: 'https://www.pexels.com/search/KEYWORD/', active: false },
])

const searchResults = ref([])
const targetUrl = ref('')
const loading = ref(false)
const dlLoading = ref(false)
const scrapedImages = ref([])

function toggleSite(id) {
  const s = sites.value.find(x => x.id === id)
  if (s) s.active = !s.active
}

function searchAll() {
  if (!keyword.value) return
  searchResults.value = sites.value
    .filter(s => s.active)
    .map(s => ({ id: s.id, name: s.name, url: s.url.replace('KEYWORD', encodeURIComponent(keyword.value)) }))
  if (searchResults.value.length === 0) { message.warning('至少开启一个素材站'); return }
  message.success('已生成 ' + searchResults.value.length + ' 个搜索链接')
}

function openUrl(url) { window.open(url, '_blank') }

async function discoverImages() {
  if (!targetUrl.value) { message.warning('请输入网址'); return }
  loading.value = true; scrapedImages.value = []
  try {
    const r = await axios.post('/api/scraper/discover', { url: targetUrl.value, max_images: 20 })
    scrapedImages.value = (r.data.images || []).map(img => ({ ...img, selected: false, broken: false }))
    if (scrapedImages.value.length) message.success('发现 ' + r.data.total_found + ' 张')
    else message.warning('这个页面上没找到可用图片（logo/图标/按钮/banner/svg 会被过滤）')
  } catch (e) {
    // 别一律"采集失败"：后端对"内网/回环地址"是明确的 400 + 原因，遮掉它用户永远不知道为什么抓不到
    message.error(describeApiError(e, '采集'))
  } finally { loading.value = false }
}

async function downloadSelected() {
  const s = scrapedImages.value.filter(i => i.selected)
  if (!s.length) { message.warning('请先勾选'); return }
  dlLoading.value = true
  try {
    // ⚠️ 后端签名是 `async def download_images(urls: list[str], ...)` —— 请求体必须是**裸数组**。
    // 以前传 `{ urls: [...] }` → FastAPI 422 `list_type`（"Input should be a valid list"），
    // 前端只 catch 成"下载失败"，用户完全看不出是自己参数错了、而且这条链路一次都没成功过。
    const r = await axios.post('/api/scraper/download', s.map(i => i.url))
    const list = Array.isArray(r.data?.results) ? r.data.results : []
    const ok = list.filter(x => x.status === 'success').length
    const bad = list.length - ok
    if (ok && !bad) message.success(`已下载 ${ok} 张到图库`)
    else if (ok) message.warning(`下载完成 ${ok} 张，失败 ${bad} 张（外链可能已失效或不允许抓取）`)
    else message.error('下载失败：一张都没成功（外链可能已失效或不允许抓取）')
    // 下载成功的勾掉，失败的留着让用户重试
    const failedUrls = new Set(list.filter(x => x.status !== 'success').map(x => x.url))
    scrapedImages.value.forEach(i => { i.selected = failedUrls.has(i.url) })
  } catch (e) {
    message.error(describeApiError(e, '下载'))
  } finally { dlLoading.value = false }
}
</script>
