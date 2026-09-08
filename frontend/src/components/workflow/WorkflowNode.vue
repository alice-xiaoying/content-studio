<template>
  <div class="wf-node" :class="[`wf-${data.kind}`, { selected, [`wf-${data.status}`]: true }]" :style="nodeStyle" @dblclick="$emit('open', node)">
    <!-- 四边/四角缩放宽区（拖边缘调整节点大小） -->
    <div class="wf-rs wf-rs-n" title="上下拖动调高度" @mousedown.prevent.stop="startResize($event, 'n')"></div>
    <div class="wf-rs wf-rs-s" title="上下拖动调高度" @mousedown.prevent.stop="startResize($event, 's')"></div>
    <div class="wf-rs wf-rs-e" title="左右拖动调宽度" @mousedown.prevent.stop="startResize($event, 'e')"></div>
    <div class="wf-rs wf-rs-w" title="左右拖动调宽度" @mousedown.prevent.stop="startResize($event, 'w')"></div>
    <div class="wf-rs wf-rs-ne" @mousedown.prevent.stop="startResize($event, 'ne')"></div>
    <div class="wf-rs wf-rs-nw" @mousedown.prevent.stop="startResize($event, 'nw')"></div>
    <div class="wf-rs wf-rs-se" @mousedown.prevent.stop="startResize($event, 'se')"></div>
    <div class="wf-rs wf-rs-sw" @mousedown.prevent.stop="startResize($event, 'sw')"></div>
    <!-- 标题条 = 唯一可拖动移动节点的区域 -->
    <div class="wf-head" @mousedown.prevent.stop="startDragNode($event)">
      <span class="wf-label">{{ data.label }}</span>
      <span class="wf-status">{{ statusIcon }}</span>
    </div>
    <div class="wf-body">
      <!-- 输入端口 -->
      <div v-if="hasInput" class="wf-port wf-in">
        <Handle type="target" :position="Position.Left" />
        <span>in</span>
      </div>
      <div class="wf-main">
        <!-- 学习模板节点：粘贴公众号链接 → AI 提炼风格 → 存为模板 -->
        <template v-if="data.kind === 'learn'">
          <input class="wf-input" v-model="data.params.url" placeholder="公众号文章链接（学习它的风格）..." @click.stop @keydown.stop />
          <div class="wf-a-row"><b>分类</b> <input class="wf-input" v-model="data.params.category" placeholder="如：公文通知 / 活动-食堂 / 活动-运动会" @click.stop @keydown.stop /></div>
          <input class="wf-input" v-model="data.params.name" placeholder="模板名（可留空，AI 起名）" @click.stop @keydown.stop />
          <div v-if="data.result" class="wf-analysis">
            <div class="wf-a-row"><b>分类</b> <input class="wf-input" v-model="data.result.category" @click.stop @keydown.stop /></div>
            <div class="wf-a-row"><b>模板</b> <input class="wf-input" v-model="data.result.name" @click.stop @keydown.stop /></div>
            <div class="wf-a-row"><b>标题风</b> <span class="wf-chip">{{ (data.result.title_style || '').slice(0, 24) }}</span></div>
            <div class="wf-a-row"><b>结构</b> <span class="wf-chip">{{ (data.result.structure || '').slice(0, 24) }}</span></div>
            <div class="wf-a-row"><b>写作</b> <span class="wf-chip">{{ (data.result.writing_style || '').slice(0, 24) }}</span></div>
            <div class="wf-hint">✅ 已存入模板库，文章生成节点可选「参考模板」</div>
          </div>
        </template>
        <!-- 解析分段节点（学习工作流起点：链接+分类+名称） -->
        <template v-else-if="data.kind === 'learn-parse'">
          <input class="wf-input" v-model="data.params.url" placeholder="公众号文章链接（学习它的风格）..." @click.stop @keydown.stop />
          <div class="wf-a-row"><b>分类</b> <input class="wf-input" v-model="data.params.category" placeholder="如：公文通知 / 活动-食堂" @click.stop @keydown.stop /></div>
          <input class="wf-input" v-model="data.params.name" placeholder="模板名（可留空，AI 起名）" @click.stop @keydown.stop />
          <div class="wf-a-row"><b>📦扩充</b>
            <select v-model="data.params.mergeTemplateId" class="wf-input" @click.stop @keydown.stop>
              <option value="">新建模板（默认）</option>
              <option v-for="t in learnedTemplates" :key="t.id" :value="t.id">{{ t.category }} · {{ t.name }}（已学 {{ t.learn_count || 1 }} 篇）</option>
            </select>
          </div>
          <div v-if="data.params.mergeTemplateId" class="wf-hint">将学习结果合并进该模板（风格/组件持续累积）</div>
          <div v-if="data.blocks && data.blocks.length" class="wf-analysis">
            <div class="wf-a-row"><b>文章</b> <span class="wf-chip">{{ data.title || '' }}</span></div>
            <div class="wf-a-row"><b>分段</b> <span class="wf-hint">{{ data.blocks.length }} 文本块 + {{ (data.html_blocks || []).length }} HTML 块</span></div>
            <div v-for="(b, i) in data.blocks.slice(0, 3)" :key="i" class="wf-a-row"><b>{{ i + 1 }}</b> <span class="wf-hint">{{ (b.text || '').slice(0, 36) }}</span></div>
            <div v-if="data.blocks.length > 3" class="wf-hint">…共 {{ data.blocks.length }} 块</div>
          </div>
          <div v-else class="wf-hint">抓取文章并拆成文本块 + HTML 结构块</div>
        </template>
        <!-- 写作风格学习 -->
        <template v-else-if="data.kind === 'learn-style'">
          <div v-if="data.result" class="wf-analysis">
            <div class="wf-a-row"><b>✒️风格</b> <span class="wf-chip">{{ (data.result.writing_style || '').slice(0, 30) }}</span></div>
            <div class="wf-a-row"><b>标题风</b> <span class="wf-chip">{{ (data.result.title_style || '').slice(0, 30) }}</span></div>
            <div class="wf-a-row"><b>轮次</b> <span class="wf-hint">两轮循环（初析→深化）</span></div>
          </div>
          <div v-else class="wf-hint">AI 循环学习写作风格（2 轮）</div>
        </template>
        <!-- 版式学习 -->
        <template v-else-if="data.kind === 'learn-layout'">
          <div v-if="data.result" class="wf-analysis">
            <div class="wf-a-row"><b>📐模型</b> <span class="wf-hint">{{ (data.result.structure_model || '').slice(0, 70) }}</span></div>
            <div class="wf-a-row"><b>骨架</b> <span class="wf-hint">{{ (data.result.layout_skeleton || '').slice(0, 70) }}</span></div>
            <div v-if="data.result.recipe" class="wf-a-row"><b>配方</b> <span class="wf-chip">{{ data.result.recipe.article_type || '' }}</span> <span class="wf-hint">{{ (data.result.recipe.component_combo || []).slice(0, 4).join('/') }}</span></div>
            <div v-if="data.result.tokens && data.result.tokens.colors" class="wf-a-row"><b>配色</b> <span class="wf-swatch" v-for="(v, k) in data.result.tokens.colors" :key="k" :title="k + ': ' + v" :style="{ background: String(v).match(/#[0-9a-fA-F]{3,6}/) ? String(v).match(/#[0-9a-fA-F]{3,6}/)[0] : '#eee' }"></span></div>
          </div>
          <div v-else class="wf-hint">结构模型 + 版式骨架 + 组件配方 + 设计变量</div>
        </template>
        <!-- 组件学习 -->
        <template v-else-if="data.kind === 'learn-comp'">
          <div v-if="data.result" class="wf-analysis">
            <div class="wf-a-row"><b>🧩真实组件</b> <span class="wf-chip" v-for="(c, i) in (data.result.components_html || []).slice(0, 5)" :key="i">{{ c.name }}</span></div>
            <div v-if="data.result.components_html && data.result.components_html.length" class="wf-hint">已抽取 {{ data.result.components_html.length }} 个真实组件结构（保真，动图/小元素不放大）</div>
            <div v-if="(data.result.components || []).length" class="wf-a-row"><b>排除</b> <span class="wf-hint">{{ (data.result.components || []).length }} 个（碎片/空壳/上下文依赖）</span></div>
          </div>
          <div v-else class="wf-hint">从 HTML 结构块识别真实组件（保真抽取）</div>
        </template>
        <!-- 存入模板 -->
        <template v-else-if="data.kind === 'learn-save'">
          <div v-if="data.result" class="wf-analysis">
            <div class="wf-a-row"><b>{{ data.merged ? '📦已扩充' : '✅已存' }}</b> <span class="wf-chip">{{ data.result.category }} · {{ data.result.name }}</span></div>
            <div v-if="data.result.learn_count" class="wf-hint">累计学习 {{ data.result.learn_count }} 篇{{ data.merged ? '（合并成功）' : '' }}</div>
            <div class="wf-hint">模板库「🧠 学习库」可查看/改名</div>
          </div>
          <div v-else class="wf-hint">汇总风格+版式+组件 → 存入模板库（可选扩充已有模板）</div>
        </template>
        <!-- 主题输入节点：自带输入框 -->
        <template v-if="data.kind === 'topic'">
          <input class="wf-input" v-model="data.params.topic" placeholder="输入主题..." @click.stop @keydown.stop />
          <textarea class="wf-input wf-ta" v-model="data.params.content" placeholder="输入内容/补充说明（可选）..." @click.stop @keydown.stop></textarea>
        </template>
        <!-- 主题分析节点：输入框 + 分析结果（可编辑） -->
        <template v-else-if="data.kind === 'theme'">
          <input class="wf-input" v-model="data.params.topic" placeholder="输入主题（可留空用上游）..." @click.stop @keydown.stop />
          <textarea class="wf-input wf-ta" v-model="data.params.content" placeholder="输入内容（可留空用上游）..." @click.stop @keydown.stop></textarea>
          <div v-if="data.analysis" class="wf-analysis">
            <div class="wf-a-row"><b>分类</b> <input class="wf-input" v-model="data.analysis.category" @click.stop @keydown.stop /></div>
            <div class="wf-a-row"><b>主题</b> <input class="wf-input" v-model="data.analysis.theme_name" @click.stop @keydown.stop /></div>
            <div class="wf-a-row"><b>配色</b> <span class="wf-swatch" v-for="(v, k) in data.analysis.colors" :key="k" :style="{ background: v }" :title="k + ': ' + v"></span></div>
            <div class="wf-a-row"><b>排版</b> <input class="wf-input" v-model="data.analysis.layout" @click.stop @keydown.stop /></div>
            <div class="wf-a-row"><b>配图风</b> <input class="wf-input" v-model="data.analysis.image_style" @click.stop @keydown.stop /></div>
            <div class="wf-a-row"><b>组件</b> <span class="wf-chip" v-for="(c, i) in data.analysis.components" :key="i">{{ c }}</span></div>
            <div class="wf-a-row"><b>封面</b> <input class="wf-input" v-model="data.analysis.cover" @click.stop @keydown.stop /></div>
          </div>
        </template>
        <!-- 文章生成节点：双模式（AI 生成 / 我的文章）+ 图片清单 -->
        <template v-else-if="data.kind === 'write'">
          <div class="wf-mode">
            <label class="wf-mode-opt"><input type="radio" value="ai" v-model="data.params.mode" @click.stop @keydown.stop /> 🤖 AI 生成</label>
            <label class="wf-mode-opt"><input type="radio" value="mine" v-model="data.params.mode" @click.stop @keydown.stop /> 📋 我的文章</label>
          </div>
          <!-- AI 模式：图片清单（随行数实时增删） -->
          <div v-if="data.params.mode === 'ai'" class="wf-imglist">
            <div class="wf-a-row"><b>图片</b> <span class="wf-hint">写几行=用几张图</span></div>
            <div v-for="(im, i) in data.params.images" :key="i" class="wf-imgrow">
              <input class="wf-input" v-model="im.name" :placeholder="`图${i+1}用途（如：活动合照）`" @click.stop @keydown.stop />
              <button class="wf-mini" @click.stop="data.params.images.splice(i, 1)">✕</button>
            </div>
            <button class="wf-mini wf-add" @click.stop="data.params.images.push({ name: '', desc: '' })">＋ 加一张图</button>
          </div>
          <!-- 我的文章模式：粘贴/上传 -->
          <div v-else class="wf-mine">
            <textarea class="wf-input wf-ta" v-model="data.params.myArticle" placeholder="粘贴你的文章（新闻稿等）..." @click.stop @keydown.stop></textarea>
          </div>
          <!-- 参考模板（学过的公众号风格） -->
          <div class="wf-a-row"><b>参考</b>
            <select v-model="data.params.templateId" class="wf-input" @click.stop @keydown.stop>
              <option value="">无（自由发挥）</option>
              <option v-for="t in learnedTemplates" :key="t.id" :value="t.id">{{ t.category }} · {{ t.name }}</option>
            </select>
          </div>
          <!-- 文章输出区（可编辑，调整后用于下游） -->
          <div v-if="data.article" class="wf-artout">
            <div class="wf-a-row"><b>文章</b> <span class="wf-hint">{{ data.imageList?.length || 0 }} 图位，可直接修改</span></div>
            <textarea class="wf-input wf-ta wf-art" v-model="data.article" @click.stop @keydown.stop></textarea>
            <!-- AI 迭代修改：输入意见 → AI 继续调 -->
            <div class="wf-a-row"><b>✍️意见</b> <span class="wf-hint">让 AI 按你的意见继续调整</span></div>
            <textarea class="wf-input wf-ta" v-model="data.params.revision" placeholder="例：开头更吸引人、增加一个金句段落、语气更活泼、加一段互动提问..." @click.stop @keydown.stop></textarea>
            <button class="wf-mini wf-add" :disabled="!data.params.revision || data.status === 'running'" @click.stop="$emit('revise')">🔄 按意见修改</button>
            <div v-if="data.revising" class="wf-hint">⏳ AI 修改中...</div>
          </div>
        </template>
        <!-- 图片编排节点：动态图片框（按上游图片清单）+ 人工确认点 -->
        <template v-else-if="data.kind === 'image'">
          <div v-if="data.images.length" class="wf-imgframes">
            <div v-for="(im, i) in data.images" :key="i" class="wf-imframe">
              <input class="wf-input" v-model="im.name" @click.stop @keydown.stop />
              <div class="wf-imbody">
                <img v-if="im.url" :src="im.url" class="wf-thumb" />
                <template v-else>
                  <button class="wf-upload" @click.stop="pickImage(im)">📤 上传</button>
                  <button class="wf-upload wf-lib" @click.stop="openGallery(im)">🖼 图库</button>
                </template>
                <button v-if="im.url" class="wf-mini" @click.stop="pickImage(im)">换</button>
                <button v-if="im.url" class="wf-mini" @click.stop="openGallery(im)">库</button>
              </div>
            </div>
          </div>
          <div v-else class="wf-hint">运行上游后按图片清单生成框</div>
          <!-- 人工确认点：等用户填图后继续 -->
          <div v-if="data.status === 'waiting'" class="wf-wait">
            <span class="wf-wait-tip">⏸ 请在下方填入图片（可留空用占位），填好后点继续</span>
            <button class="wf-mini wf-add wf-go" @click.stop="$emit('continue')">✅ 填好了，继续</button>
          </div>
          <!-- 图库选择弹窗 -->
          <div v-if="galleryShow" class="wf-gal" @click.stop>
            <div class="wf-gal-head">
              <span>从图库选择</span>
              <button class="wf-mini" @click.stop="galleryShow = false">✕</button>
            </div>
            <div class="wf-gal-grid">
              <div v-for="img in galleryImgs" :key="img.id" class="wf-gal-item" @click.stop="chooseFromGallery(img)">
                <img :src="img.url || ('/api/images/' + img.id)" />
              </div>
            </div>
            <div v-if="!galleryImgs.length" class="wf-hint">图库为空</div>
          </div>
        </template>
        <!-- 模板输入节点 -->
        <template v-else-if="data.kind === 'apply-input'">
          <textarea class="wf-input wf-ta wf-art" v-model="data.params.templateHtml" placeholder="粘贴排好版的模板 HTML（必填）..." @click.stop @keydown.stop></textarea>
          <div class="wf-hint">⚠️ 请用意符创意插件复制代码获取（图片 src 才是真实网址，能正常显示）</div>
          <div class="wf-hint">只替换文字，模板图片原样保留（微信图自动去防盗链/转存本地）</div>
        </template>
        <!-- 文章输入节点 -->
        <template v-else-if="data.kind === 'apply-article'">
          <textarea class="wf-input wf-ta wf-art" v-model="data.params.article" placeholder="文章内容..." @click.stop @keydown.stop></textarea>
        </template>
        <!-- 模板套用执行节点 -->
        <template v-else-if="data.kind === 'apply-template'">
          <div v-if="data.html" class="wf-result">✅ 已套用（文字替换完成，图片原样保留）</div>
          <div v-else class="wf-hint">把文章文字套进模板（保留全部样式）</div>
        </template>
        <!-- 套用预览 -->
        <template v-else-if="data.kind === 'apply-preview'">
          <div v-if="data.html" class="wf-prev"><iframe :srcdoc="noRefImg(data.html)" class="wf-iframe" @click.stop></iframe></div>
          <div v-else class="wf-hint">运行「模板套用」后预览</div>
        </template>
        <!-- 套用导出 -->
        <template v-else-if="data.kind === 'apply-export'">
          <div v-if="data.exportedId" class="wf-result">✅ 已导出 #{{ data.exportedId }}（编辑器可查看）</div>
          <div v-else class="wf-hint">存为文章进编辑器</div>
        </template>
        <!-- 图文装配节点：审美参数 + 组件选择搭配 -->
        <template v-else-if="data.kind === 'assemble'">
          <div class="wf-a-row"><b>审美</b>
            <select v-model="data.params.aesthetic" class="wf-input" @click.stop @keydown.stop>
              <option value="简洁">简洁（组件少·留白多）</option>
              <option value="平衡">平衡（适中）</option>
              <option value="华丽">华丽（组件丰富·有装饰）</option>
            </select>
          </div>
          <div class="wf-a-row"><b>参考</b>
            <select v-model="data.params.templateId" class="wf-input" @click.stop @keydown.stop>
              <option value="">无（自由发挥）</option>
              <option v-for="t in learnedTemplates" :key="t.id" :value="t.id">{{ t.category }} · {{ t.name }}</option>
            </select>
          </div>
          <div v-if="data.themeLabel" class="wf-a-row"><b>主题</b> <span class="wf-chip">{{ data.themeLabel }}</span></div>
          <div v-if="data.usedComponents && data.usedComponents.length" class="wf-a-row"><b>组件</b> <span class="wf-chip" v-for="(c, i) in data.usedComponents" :key="i">{{ c }}</span></div>
          <div v-if="data.generatedComponents && data.generatedComponents.length" class="wf-a-row"><b>✨原创</b> <span class="wf-chip wf-chip-gen" v-for="(g, i) in data.generatedComponents" :key="i">AI 自创 × {{ data.generatedComponents.length }}</span></div>
          <div v-if="data.html" class="wf-result">✅ 已装配</div>
          <div v-else class="wf-hint">合并分析+文章+图片（审美 Agent 从组件库抽取）</div>
          <div v-if="data.wxIssues && data.wxIssues.length" class="wf-err">⚠️ 微信兼容：{{ data.wxIssues.join('；') }}</div>
          <div v-if="data.availableComponents && data.availableComponents.length" class="wf-comps">
            <div class="wf-a-row"><b>组件</b> <span class="wf-hint">勾选后重新装配</span></div>
            <div class="wf-comp-grid">
              <label v-for="(c, i) in data.availableComponents" :key="i" class="wf-comp-item" @click.stop>
                <input type="checkbox" v-model="data.selectedComponents" :value="c" @click.stop @keydown.stop />
                <span>{{ c }}</span>
              </label>
            </div>
            <button class="wf-mini wf-add" @click.stop="$emit('reassemble')">🔄 用所选组件重新装配</button>
          </div>
        </template>
        <template v-else-if="data.kind === 'preview'">
          <div v-if="data.html" class="wf-prev">
            <iframe :srcdoc="noRefImg(data.html)" class="wf-iframe" @click.stop></iframe>
          </div>
          <div v-else class="wf-hint">运行上游后预览</div>
        </template>
        <template v-else-if="data.kind === 'export'">
          <button class="wf-mini wf-add wf-resave" @click.stop="$emit('resave')">💾 导出/再次保存</button>
          <div v-if="data.exportedId" class="wf-exported">
            <span class="wf-result">✅ 已导出 #{{ data.exportedId }}</span>
          </div>
          <div v-else class="wf-hint">用当前预览内容保存文章</div>
        </template>
        <!-- 节点错误信息（所有节点通用，失败原因直接可见） -->
        <div v-if="data.errorMsg" class="wf-err">❌ {{ data.errorMsg }}</div>
      </div>
      <!-- 输出端口 -->
      <div v-if="hasOutput" class="wf-port wf-out">
        <Handle type="source" :position="Position.Right" />
        <span>out</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch, nextTick } from 'vue'
import { Handle, Position, useVueFlow } from '@vue-flow/core'

const props = defineProps({
  data: { type: Object, required: true },
  id: { type: String, default: '' },
  selected: Boolean,
  runMode: String,
})
defineEmits(['exec', 'open', 'reassemble', 'continue', 'resave'])

const vf = useVueFlow()
// Vue Flow slot 不直接给 node 对象，通过 id 从 store 拿响应式节点
const nodeRef = computed(() => vf.findNode(props.id))

// 预览图片去 Referer（绕过微信防盗链「此图来自微信公众平台」占位图）
function noRefImg(html) {
  if (!html) return ''
  return String(html).replace(/<img\s/g, '<img referrerpolicy="no-referrer" ')
}

// 内容尺寸变化（分析结果/预览/图片等异步加载）→ 通知 VueFlow 重算连线端点（防抖，避免刷新后连线断开）
let _szTimer = null
watch(() => props.data, () => {
  clearTimeout(_szTimer)
  _szTimer = setTimeout(async () => {
    await nextTick()
    try { vf.updateNodeInternals(props.id) } catch (e) { console.warn('[wfnode] updateNodeInternals:', e) }
  }, 150)
}, { deep: true })

const hasInput = computed(() => ['theme', 'write', 'image', 'assemble', 'preview', 'export'].includes(props.data.kind))
const hasOutput = computed(() => props.data.kind !== 'export')
const statusIcon = computed(() => {
  const s = props.data.status
  return s === 'running' ? '⏳' : s === 'done' ? '✅' : s === 'error' ? '❌' : s === 'waiting' ? '⏸' : s === 'stopped' ? '⏹' : '○'
})

// 节点尺寸：四边拖拽写入 data.w/data.h（真实尺寸，内容随容器自适应）
const nodeStyle = computed(() => {
  const s = {}
  if (props.data.w) s.width = props.data.w + 'px'
  if (props.data.h) s.height = props.data.h + 'px'
  return s
})

// 拖动标题条 = 移动节点（Vue Flow 整节点拖拽已禁用）
function startDragNode(e) {
  const zoom = vf.viewport.value.zoom || 1
  const startX = e.clientX, startY = e.clientY
  const nd = nodeRef.value
  if (!nd) return
  const startPos = { ...(nd.position || { x: 0, y: 0 }) }
  const onMove = (ev) => {
    nd.position = {
      x: Math.round(startPos.x + (ev.clientX - startX) / zoom),
      y: Math.round(startPos.y + (ev.clientY - startY) / zoom),
    }
  }
  const onUp = () => {
    document.removeEventListener('mousemove', onMove)
    document.removeEventListener('mouseup', onUp)
    document.body.style.userSelect = ''
    document.body.style.cursor = ''
  }
  document.body.style.userSelect = 'none'
  document.body.style.cursor = 'grabbing'
  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseup', onUp)
}

// 四边/四角拖拽 = 调整节点宽高（左/上边拖动时节点位置跟随，右/下边界不动）
function startResize(e, dir) {
  const el = e.currentTarget.parentElement
  const zoom = vf.viewport.value.zoom || 1
  const startX = e.clientX, startY = e.clientY
  const startW = props.data.w || el.offsetWidth
  const startH = props.data.h || el.offsetHeight
  const nd = nodeRef.value
  const startPos = nd ? { ...(nd.position || { x: 0, y: 0 }) } : { x: 0, y: 0 }
  const onMove = (ev) => {
    const dx = (ev.clientX - startX) / zoom
    const dy = (ev.clientY - startY) / zoom
    let w = startW, h = startH, px = startPos.x, py = startPos.y
    if (dir.includes('e')) w = startW + dx
    if (dir.includes('w')) { const nw = Math.max(360, startW - dx); px = startPos.x + (startW - nw); w = nw }
    if (dir.includes('s')) h = startH + dy
    if (dir.includes('n')) { const nh = Math.max(240, startH - dy); py = startPos.y + (startH - nh); h = nh }
    props.data.w = Math.round(w)
    props.data.h = Math.round(h)
    if (nd) nd.position = { x: Math.round(px), y: Math.round(py) }
  }
  const onUp = () => {
    document.removeEventListener('mousemove', onMove)
    document.removeEventListener('mouseup', onUp)
    document.body.style.userSelect = ''
    document.body.style.cursor = ''
  }
  document.body.style.userSelect = 'none'
  document.body.style.cursor = getComputedStyle(e.currentTarget).cursor
  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseup', onUp)
}

// 图片编排：选图（上传文件）
function pickImage(im) {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = 'image/*'
  input.onchange = async () => {
    const file = input.files && input.files[0]
    if (!file) return
    const fd = new FormData()
    fd.append('file', file)
    try {
      const res = await fetch('/api/images/upload', { method: 'POST', body: fd })
      const d = await res.json()
      im.url = d.url || (d.image_url || '')
      im.file = file.name
    } catch (e) {
      // 兜底：本地 dataURL（不上传，仅预览用）
      const reader = new FileReader()
      reader.onload = () => { im.url = reader.result }
      reader.readAsDataURL(file)
    }
  }
  input.click()
}

// 图片编排：从图库选择
const galleryShow = ref(false)
const galleryImgs = ref([])
const galleryTarget = ref(null)

// 已学习的模板（文章生成节点「参考模板」下拉用）
const learnedTemplates = ref([])
async function loadLearnedTemplates() {
  try {
    const r = await fetch('/api/templates')
    const d = await r.json()
    learnedTemplates.value = Array.isArray(d) ? d : []
  } catch {
    learnedTemplates.value = []
  }
}
loadLearnedTemplates()
async function openGallery(im) {
  galleryTarget.value = im
  galleryShow.value = true
  try {
    const r = await fetch('/api/images')
    const d = await r.json()
    galleryImgs.value = Array.isArray(d) ? d : []
  } catch {
    galleryImgs.value = []
  }
}
function chooseFromGallery(img) {
  if (galleryTarget.value) {
    galleryTarget.value.url = img.url || ('/api/images/' + img.id)
    galleryTarget.value.file = img.name || ''
  }
  galleryShow.value = false
}
</script>

<style scoped>
.wf-node {
  min-width: 400px;
  border-radius: 10px;
  border: 1px solid #444;
  background: #2b2b2b;
  color: #eee;
  font-size: 14px;
  overflow: hidden;
  box-shadow: 0 2px 8px rgba(0,0,0,0.25);
  position: relative;
  display: flex;
  flex-direction: column;
}
.wf-body { flex: 1; min-height: 0; overflow-y: auto; }
/* 四边/四角缩放宽区 */
.wf-rs { position: absolute; z-index: 6; }
.wf-rs-n { top: -3px; left: 10px; right: 10px; height: 8px; cursor: ns-resize; }
.wf-rs-s { bottom: -3px; left: 10px; right: 10px; height: 8px; cursor: ns-resize; }
.wf-rs-e { right: -3px; top: 10px; bottom: 10px; width: 8px; cursor: ew-resize; }
.wf-rs-w { left: -3px; top: 10px; bottom: 10px; width: 8px; cursor: ew-resize; }
.wf-rs-ne { top: -4px; right: -4px; width: 16px; height: 16px; cursor: nesw-resize; }
.wf-rs-nw { top: -4px; left: -4px; width: 16px; height: 16px; cursor: nwse-resize; }
.wf-rs-se { bottom: -4px; right: -4px; width: 16px; height: 16px; cursor: nwse-resize; }
.wf-rs-sw { bottom: -4px; left: -4px; width: 16px; height: 16px; cursor: nesw-resize; }
.wf-node.selected { border-color: #66b3ff; box-shadow: 0 0 0 2px rgba(102,179,255,0.4); }
.wf-node.wf-running { border-color: #ffa726; }
.wf-node.wf-done { border-color: #66bb6a; }
.wf-node.wf-error { border-color: #ef5350; }
.wf-node.wf-waiting { border-color: #ffa726; box-shadow: 0 0 0 2px rgba(255,167,38,0.35); }
.wf-node.wf-stopped { border-color: #90a4ae; }
.wf-wait { border-top: 1px dashed #ffa726; margin-top: 6px; padding-top: 6px; }
.wf-wait-tip { display: block; color: #ffb74d; font-size: 11px; margin-bottom: 5px; }
.wf-go { background: #ffa726; border-color: #ffb74d; color: #1f1f1f; font-weight: 700; padding: 6px; }
.wf-resave { background: #66bb6a; border-color: #81c784; color: #1f1f1f; font-weight: 700; padding: 6px; }
.wf-err { color: #ef5350; font-size: 12px; margin-top: 6px; padding: 4px 6px; background: rgba(239,83,80,0.12); border-radius: 4px; word-break: break-all; }
.wf-head {
  display: flex; justify-content: space-between; align-items: center;
  padding: 8px 12px;
  background: linear-gradient(135deg, #3a3a3a, #2a2a2a);
  border-bottom: 1px solid #444;
  font-weight: 600;
  cursor: grab;
}
.wf-head:active { cursor: grabbing; }
.wf-body { display: flex; align-items: stretch; padding: 10px 12px; gap: 8px; }
.wf-main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.wf-input {
  width: 100%; box-sizing: border-box;
  background: #1f1f1f; border: 1px solid #444; border-radius: 4px;
  color: #eee; font-size: 14px; padding: 8px 10px; margin-bottom: 6px;
}
.wf-ta { min-height: 80px; resize: vertical; }
.wf-art { flex: 1; min-height: 220px; font-family: inherit; line-height: 1.7; resize: vertical; }
.wf-artout { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.wf-a-row { display: flex; align-items: center; gap: 6px; margin-bottom: 5px; font-size: 13px; }
.wf-a-row b { color: #aaa; white-space: nowrap; min-width: 40px; }
.wf-hint { color: #999; font-size: 12px; }
.wf-imgframes { max-height: none; }
.wf-imframe { margin-bottom: 8px; }
.wf-imbody { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.wf-thumb { width: 100%; height: auto; max-height: 260px; object-fit: contain; border-radius: 6px; border: 1px solid #444; }
.wf-prev { flex: 1; min-height: 0; display: flex; }
.wf-iframe { flex: 1; width: 100%; min-height: 320px; border: 1px solid #444; border-radius: 8px; background: #fff; }
.wf-analysis { border-top: 1px dashed #444; padding-top: 8px; margin-top: 6px; }
.wf-a-row { display: flex; align-items: center; gap: 6px; margin-bottom: 4px; font-size: 12px; }
.wf-a-row b { color: #aaa; white-space: nowrap; min-width: 40px; }
.wf-swatch { width: 18px; height: 18px; border-radius: 4px; border: 1px solid #555; }
.wf-chip { background: #3a3a3a; border-radius: 3px; padding: 2px 7px; font-size: 12px; color: #bbb; }
.wf-port { display: flex; align-items: center; gap: 2px; color: #888; font-size: 11px; }
/* 图库选择弹窗 */
.wf-gal {
  position: absolute; left: 0; right: 0; top: 0; bottom: 0;
  z-index: 50;
  background: rgba(20,20,20,0.92);
  border-radius: 8px;
  padding: 10px;
  display: flex; flex-direction: column;
}
.wf-gal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; font-weight: 600; }
.wf-gal-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 8px;
  overflow-y: auto;
  max-height: 320px;
}
.wf-gal-item {
  border: 1px solid #444; border-radius: 6px; overflow: hidden;
  cursor: pointer;
  background: #1f1f1f;
  display: flex; align-items: center; justify-content: center;
}
.wf-gal-item img { width: 100%; height: 90px; object-fit: cover; display: block; }
.wf-gal-item:hover { border-color: #66b3ff; }
/* 节点类型标题色 */
.wf-topic .wf-head { background: linear-gradient(135deg, #4a3f7a, #3a2f6a); }
.wf-theme .wf-head { background: linear-gradient(135deg, #6a5a3f, #5a4a2f); }
.wf-write .wf-head { background: linear-gradient(135deg, #3f6a4a, #2f5a3a); }
.wf-image .wf-head { background: linear-gradient(135deg, #3f5a6a, #2f4a5a); }
.wf-assemble .wf-head { background: linear-gradient(135deg, #5a3f6a, #4a2f5a); }
.wf-preview .wf-head { background: linear-gradient(135deg, #4a5a3f, #3a4a2f); }
.wf-export .wf-head { background: linear-gradient(135deg, #6a3f3f, #5a2f2f); }
</style>
