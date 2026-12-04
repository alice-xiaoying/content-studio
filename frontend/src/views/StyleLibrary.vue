<template>
  <div class="sl" :class="{ embedded }">
    <header class="sl-head">
      <div v-if="!embedded">
        <h2>风格库</h2>
        <p class="sl-sub">
          学的是<b>分布</b>不是样本：勾选要学的维度，系统只在这些维度上采样，其余沿用文章本身。
          同一份风格每次生成的排布都不同。
        </p>
      </div>
      <button class="sl-btn ghost" @click="loadAll" :disabled="loading">刷新</button>
    </header>

    <div class="sl-grid">
      <!-- 学习 -->
      <section class="sl-card">
        <h3>新建风格</h3>
        <label class="sl-field">
          <span>名称</span>
          <input v-model="form.name" placeholder="如：辩论赛系列 / 秋天暖色" />
        </label>

        <div class="sl-field">
          <span>学习维度</span>
          <div class="sl-facets">
            <label v-for="f in facets" :key="f.key" class="sl-facet" :class="{ off: !f.ready }">
              <input type="checkbox" v-model="form.facets" :value="f.key" :disabled="!f.ready" />
              <b>{{ f.label }}</b>
              <em>{{ f.desc }}</em>
              <i v-if="!f.ready">暂不支持</i>
            </label>
          </div>
        </div>

        <label class="sl-field">
          <span>样本链接（每行一条）</span>
          <textarea v-model="form.urls" rows="5"
            placeholder="https://mp.weixin.qq.com/s/..."></textarea>
        </label>

        <div class="sl-actions">
          <button class="sl-btn" @click="learn" :disabled="learning || !form.urls.trim()">
            {{ learning ? '学习中…' : '开始学习' }}
          </button>
          <span class="sl-hint">建议 3 篇以上：少于 3 篇算不出「结构稳定度」</span>
        </div>
        <p v-if="err" class="sl-err">{{ err }}</p>
      </section>

      <!-- 列表 -->
      <section class="sl-card">
        <h3>已学风格 <span class="sl-count">{{ profiles.length }}</span></h3>
        <p v-if="!profiles.length" class="sl-empty">还没有风格。左边粘几条链接，勾上要学的维度。</p>
        <ul class="sl-list">
          <li v-for="p in profiles" :key="p.id" :class="{ active: cur && cur.id === p.id }"
              @click="select(p.id)">
            <div class="sl-name">{{ p.name }}</div>
            <div class="sl-meta">
              {{ p.docs }} 篇 · 结构稳定度 {{ p.stability ?? '—' }} ·
              {{ p.motion ? p.motion + ' 个动效' : '无动效' }}
            </div>
            <div class="sl-chips">
              <span v-for="(v, k) in p.facets" :key="k" class="sl-chip" :class="{ on: v }">
                {{ facetLabel(k) }}
              </span>
            </div>
            <button class="sl-del" @click.stop="remove(p.id)">删除</button>
          </li>
        </ul>
      </section>
    </div>

    <!-- 详情 / 生成 -->
    <section v-if="cur" class="sl-card wide">
      <div class="sl-detail-head">
        <h3>{{ cur.name }}</h3>
        <div class="sl-genbar">
          <!-- 「文章 ID」不是可选：后端 compose 只接受 article_id 或 html，前端从不传 html →
               不填文章 ID 必然 400「内容为空」。占位文案以前写「可选」，等于骗用户点一次失败一次。 -->
          <label>文章 ID <input v-model.number="gen.articleId" type="number" placeholder="必填" /></label>
          <label>随机种子 <input v-model.number="gen.seed" type="number" /></label>
          <label class="sl-check"><input type="checkbox" v-model="gen.retint" /> 装饰件跟随主色</label>
          <button class="sl-btn" @click="generate" :disabled="generating">
            {{ generating ? '生成中…' : '生成变体' }}
          </button>
        </div>
        <!-- err 是全页共用一个 ref，但模板里原来只在**顶部「新建风格」卡片**里渲染，
             所以在下方生成/追加样本出错时，提示写在屏幕外，用户完全看不到（点了没反应）。
             这里补一份就地显示；顶部那份保留给"学习"用。 -->
        <p v-if="err" class="sl-err sl-err-inline">{{ err }}</p>
      </div>

      <div class="sl-two">
        <div class="sl-profile">
          <h4>学到的画像</h4>
          <dl>
            <dt>样本</dt><dd>{{ detail.docs }} 篇 · {{ detail.units }} 个流单元</dd>
            <dt>组件分布</dt>
            <dd><span v-for="(n, k) in detail.kinds" :key="k" class="sl-tag">{{ k }} × {{ n }}</span></dd>
            <dt>字号档</dt><dd>{{ (detail.ranges?.font_size || []).join(' / ') || '—' }} px</dd>
            <dt>圆角档</dt><dd>{{ (detail.ranges?.radius || []).join(' / ') || '—' }} px</dd>
            <dt>内边距档</dt><dd>{{ (detail.ranges?.padding || []).join(' / ') || '—' }} px</dd>
            <dt>段间距档</dt><dd>{{ (detail.ranges?.gap || []).join(' / ') || '—' }} px</dd>
            <dt>骨架稳定度</dt><dd>{{ detail.stability ?? '—' }}（中位样本 {{ detail.medoid || '—' }}）</dd>
            <dt>动效</dt><dd>{{ detail.motion ? detail.motion + ' 个 @keyframes' : '这批样本没有动效' }}</dd>
            <dt>素材</dt>
            <dd><span v-for="(n, k) in detail.assets" :key="k" class="sl-tag">{{ k }} {{ n }}</span></dd>
          </dl>

          <h4>追加样本</h4>
          <p class="sl-hint2">
            画像是有损压缩。想让它更准（换季/改版后），粘几条新链接重学一次即可——
            会保留名称和已勾选的维度，样本合并去重。
          </p>
          <div class="sl-extend">
            <textarea v-model="extendUrls" rows="3" placeholder="每行一条新链接"></textarea>
            <button class="sl-btn" @click="extendProfile" :disabled="extending || !extendUrls.trim()">
              {{ extending ? '重学中…' : '追加并重学' }}
            </button>
          </div>

          <h4>生成用的维度</h4>
          <div class="sl-facets small">
            <label v-for="f in facets" :key="f.key" class="sl-facet" :class="{ off: !f.ready }">
              <input type="checkbox" v-model="gen.facets" :value="f.key" :disabled="!f.ready" />
              <b>{{ f.label }}</b>
            </label>
          </div>
          <p v-if="result" class="sl-metrics">
            本次：正文 {{ result.plan.body }}px · 段距 {{ result.plan.gap }}px ·
            圆角 {{ result.plan.radius }}px · 卡片化 {{ result.plan.card_mode }} ·
            分隔 {{ result.plan.divider }} · 主色 {{ result.color.accent }}
            （色相偏素材 {{ result.color.retint_deg }}°）<br />
            未解析占位符 {{ result.metrics.unresolved }} · 低对比节点 {{ result.metrics.low_contrast }} ·
            文本用色覆盖 {{ result.metrics.palette_coverage == null
              ? '—' : Math.round(result.metrics.palette_coverage * 100) + '%' }} ·
            协调 {{ result.color.coherence.ok ? '通过' : '不通过' }}
          </p>
        </div>

        <div class="sl-preview">
          <div class="sl-phone">
            <iframe v-if="result" :srcdoc="wrap(result.html)" sandbox="allow-same-origin"></iframe>
            <div v-else class="sl-empty">生成后在这里预览</div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'

// embedded：被「模板与风格」页当作 tab 嵌进来时，去掉自己的页面留白/最大宽度
const props = defineProps({ embedded: { type: Boolean, default: false } })

const facets = ref([])
const profiles = ref([])
const cur = ref(null)
const detail = ref(null)
const result = ref(null)
const loading = ref(false)
const learning = ref(false)
const generating = ref(false)
const err = ref('')

const form = reactive({ name: '', urls: '', facets: [] })
const gen = reactive({ articleId: null, seed: 0, retint: true, facets: [] })
const extendUrls = ref('')
const extending = ref(false)

function facetLabel(k) {
  const f = facets.value.find(x => x.key === k)
  return f ? f.label : k
}

async function loadAll() {
  loading.value = true
  try {
    const [f, p] = await Promise.all([
      fetch('/api/style/facets').then(r => r.json()),
      fetch('/api/style/profiles').then(r => r.json()),
    ])
    facets.value = f.facets || []
    profiles.value = p.profiles || []
    err.value = ''
    if (!form.facets.length) form.facets = facets.value.filter(x => x.ready).map(x => x.key)
  } catch (e) {
    // 以前只有 finally：接口挂了就是一片空白，用户以为"风格库是空的"
    err.value = '加载风格库失败：' + (e.message || e)
  } finally {
    loading.value = false
  }
}

async function learn() {
  err.value = ''
  const urls = form.urls.split('\n').map(s => s.trim()).filter(Boolean)
  if (!urls.length) return
  learning.value = true
  try {
    const r = await fetch('/api/style/learn', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: form.name || '未命名风格', urls, facets: form.facets }),
    })
    const d = await r.json()
    if (!r.ok) throw new Error(d.detail || '学习失败')
    form.urls = ''
    await loadAll()
    await select(d.id)
  } catch (e) {
    err.value = e.message
  } finally {
    learning.value = false
  }
}

let selSeq = 0
async function select(id) {
  const seq = ++selSeq
  let r, ok = true
  try {
    const res = await fetch(`/api/style/profiles/${id}`)
    ok = res.ok
    r = await res.json()
  } catch (e) {
    ok = false; r = {}
  }
  if (seq !== selSeq) return          // 已经有更新的点击，丢弃这次结果
  if (!ok) {
    err.value = (r && r.detail) || '读取画像失败（可能已被删除）'
    return
  }
  cur.value = { id, ...(r.profile || {}) }
  detail.value = r.profile || {}
  gen.facets = Object.entries(r.raw_facets || {}).filter(([, v]) => v).map(([k]) => k)
  result.value = null
}

async function extendProfile () {
  if (!cur.value) return
  const urls = extendUrls.value.split('\n').map(s => s.trim()).filter(Boolean)
  if (!urls.length) return
  extending.value = true
  try {
    const r = await fetch(`/api/style/profiles/${cur.value.id}/extend`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ urls }),
    })
    const d = await r.json()
    if (!r.ok) throw new Error(d.detail || '追加失败')
    extendUrls.value = ''
    await loadAll()
    await select(cur.value.id)
  } catch (e) {
    err.value = e.message
  } finally {
    extending.value = false
  }
}

async function generate() {
  if (!cur.value) return
  // 后端只接受 article_id 或 html（前端没有传 html 的入口）→ 空着必然 400「内容为空」。
  // 提前拦住，并在提示里说清去哪拿 ID，而不是让用户吃一个 400。
  if (!gen.articleId) {
    err.value = '请先填「文章 ID」（在编辑页地址栏 / 文章列表里能看到），再用这份风格生成变体'
    return
  }
  err.value = ''
  generating.value = true
  result.value = null
  try {
    const r = await fetch('/api/style/compose', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        profile_id: cur.value.id,
        article_id: gen.articleId || null,
        seed: gen.seed,
        facets: gen.facets,
        retint: gen.retint,
      }),
    })
    const d = await r.json()
    if (!r.ok) throw new Error(d.detail || '生成失败')
    result.value = d
  } catch (e) {
    err.value = e.message
  } finally {
    generating.value = false
  }
}

async function remove(id) {
  const p = profiles.value.find(x => x.id === id)
  // 学习库是用户数据（耗时攒的样本），误删代价高 → 必须二次确认
  if (!confirm(`删除风格「${p ? p.name : id}」？这份学习画像和它的样本关联会一起删掉。`)) return
  const r = await fetch(`/api/style/profiles/${id}`, { method: 'DELETE' })
  if (!r.ok) {
    // 以前不看响应：删失败照样清空详情并刷新，用户以为已经删掉了
    err.value = '删除失败（' + r.status + '）'
    return
  }
  if (cur.value && cur.value.id === id) { cur.value = null; detail.value = null; result.value = null }
  await loadAll()
}

function wrap(html) {
  return `<!doctype html><html><head><meta charset="utf-8">
<style>html,body{margin:0;background:#fff}
.wrap{width:375px;margin:0 auto;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
font-size:17px;line-height:1.6;color:#333;word-wrap:break-word}
.wrap img{max-width:100%}</style></head><body><div class="wrap">${html}</div></body></html>`
}

onMounted(loadAll)
</script>

<style scoped>
.sl { padding: 22px 26px 60px; max-width: 1240px; }
.sl.embedded { padding: 0; max-width: none; }
.sl.embedded .sl-head { margin-bottom: 12px; }
.sl-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 16px; }
h2 { margin: 0 0 4px; font-size: 20px; }
h3 { margin: 0 0 10px; font-size: 15px; }
h4 { margin: 14px 0 8px; font-size: 13px; color: #555; }
.sl-sub { margin: 0; font-size: 12.5px; color: #777; max-width: 780px; line-height: 1.7; }
.sl-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
@media (max-width: 980px) { .sl-grid { grid-template-columns: 1fr; } }
.sl-card { background: #fff; border: 1px solid #e6e4de; border-radius: 12px; padding: 16px; }
.sl-card.wide { margin-top: 16px; }
.sl-field { display: block; margin-bottom: 12px; }
.sl-field > span { display: block; font-size: 12px; color: #666; margin-bottom: 5px; }
.sl-field input[type=text], .sl-field input:not([type]), .sl-field textarea, .sl-field input[type=number] {
  width: 100%; border: 1px solid #ddd; border-radius: 8px; padding: 7px 9px; font-size: 13px; box-sizing: border-box;
  font-family: inherit;
}
.sl-facets { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.sl-facets.small { grid-template-columns: repeat(auto-fill, minmax(96px, 1fr)); }
.sl-facet { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; border: 1px solid #eee;
  border-radius: 8px; padding: 7px 9px; cursor: pointer; background: #fcfcfa; }
.sl-facet b { font-size: 12.5px; font-weight: 600; }
.sl-facet em { flex: 1 0 100%; font-style: normal; font-size: 11px; color: #8a8a84; line-height: 1.45; }
.sl-facet i { font-style: normal; font-size: 10.5px; color: #b45309; }
.sl-facet.off { opacity: .55; cursor: not-allowed; }
.sl-actions { display: flex; align-items: center; gap: 10px; }
.sl-btn { background: #1a73e8; color: #fff; border: 0; border-radius: 8px; padding: 8px 16px;
  font-size: 13px; cursor: pointer; }
.sl-btn:disabled { opacity: .5; cursor: not-allowed; }
.sl-btn.ghost { background: #f3f2ee; color: #444; }
.sl-hint { font-size: 11.5px; color: #999; }
.sl-err { color: #b42318; font-size: 12.5px; margin: 8px 0 0; }
/* 详情区内的就地错误条：占满一行（在 flex 的 genbar 里会被挤成一列，所以自己 flex-basis） */
.sl-err-inline { flex: 1 0 100%; margin: 4px 0 0; }
.sl-count { font-size: 12px; color: #888; font-weight: 400; }
.sl-empty { color: #999; font-size: 12.5px; }
.sl-list { list-style: none; margin: 0; padding: 0; }
.sl-list li { position: relative; border: 1px solid #eee; border-radius: 10px; padding: 10px 12px;
  margin-bottom: 8px; cursor: pointer; }
.sl-list li:hover { border-color: #cfe0fb; }
.sl-list li.active { border-color: #1a73e8; background: #f5f9ff; }
.sl-name { font-size: 13.5px; font-weight: 600; }
.sl-meta { font-size: 11.5px; color: #888; margin: 3px 0 6px; }
.sl-chips { display: flex; flex-wrap: wrap; gap: 4px; }
.sl-chip { font-size: 11px; color: #aaa; background: #f5f5f2; border-radius: 99px; padding: 1px 8px; }
.sl-chip.on { color: #1a73e8; background: #e8f1fe; }
.sl-del { position: absolute; right: 8px; top: 8px; border: 0; background: none; color: #bbb;
  font-size: 11.5px; cursor: pointer; }
.sl-del:hover { color: #b42318; }
.sl-detail-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.sl-genbar { display: flex; align-items: center; gap: 10px; font-size: 12px; color: #666; }
.sl-genbar input[type=number] { width: 74px; border: 1px solid #ddd; border-radius: 6px; padding: 4px 6px; }
.sl-check { display: flex; align-items: center; gap: 4px; }
.sl-two { display: grid; grid-template-columns: 1fr 400px; gap: 18px; margin-top: 8px; }
@media (max-width: 980px) { .sl-two { grid-template-columns: 1fr; } }
dl { display: grid; grid-template-columns: 86px 1fr; gap: 6px 10px; margin: 0; font-size: 12.5px; }
dt { color: #888; }
dd { margin: 0; color: #333; }
.sl-tag { display: inline-block; background: #f5f5f2; border-radius: 6px; padding: 1px 7px;
  margin: 0 4px 4px 0; font-size: 11.5px; color: #555; }
.sl-metrics { font-size: 12px; color: #555; line-height: 1.8; background: #fbfbf8;
  border: 1px solid #eee; border-radius: 8px; padding: 8px 10px; margin-top: 10px; }
.sl-hint2 { font-size: 11.5px; color: #8a8a84; line-height: 1.7; margin: 0 0 8px; }
.sl-extend { display: flex; gap: 8px; align-items: flex-start; margin-bottom: 4px; }
.sl-extend textarea { flex: 1; border: 1px solid #ddd; border-radius: 8px; padding: 7px 9px;
  font-size: 12.5px; font-family: inherit; }
.sl-phone { width: 378px; height: 720px; border: 1px solid #e6e4de; border-radius: 12px;
  overflow: hidden; background: #fff; }
.sl-phone iframe { width: 378px; height: 720px; border: 0; display: block; }
</style>
