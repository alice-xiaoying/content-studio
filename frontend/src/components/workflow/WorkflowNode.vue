<template>
  <div class="wf-node" :class="[`wf-${data.kind}`, { selected, [`wf-${data.status}`]: true }]" :style="nodeStyle">
    <!-- 四边/四角缩放宽区（拖边缘调整节点大小） -->
    <div class="wf-rs wf-rs-n" title="上下拖动调高度" @mousedown.prevent.stop="startResize($event, 'n')"></div>
    <div class="wf-rs wf-rs-s" title="上下拖动调高度" @mousedown.prevent.stop="startResize($event, 's')"></div>
    <div class="wf-rs wf-rs-e" title="左右拖动调宽度" @mousedown.prevent.stop="startResize($event, 'e')"></div>
    <div class="wf-rs wf-rs-w" title="左右拖动调宽度" @mousedown.prevent.stop="startResize($event, 'w')"></div>
    <div class="wf-rs wf-rs-ne" @mousedown.prevent.stop="startResize($event, 'ne')"></div>
    <div class="wf-rs wf-rs-nw" @mousedown.prevent.stop="startResize($event, 'nw')"></div>
    <div class="wf-rs wf-rs-se" @mousedown.prevent.stop="startResize($event, 'se')"></div>
    <div class="wf-rs wf-rs-sw" @mousedown.prevent.stop="startResize($event, 'sw')"></div>
    <!-- 标题条 = 唯一可拖动移动节点的区域。
         双击只绑在标题条上：以前绑在根元素，双击正文里的输入框选词也会弹配置窗（第 50 批）。 -->
    <div class="wf-head" @mousedown.prevent.stop="startDragNode($event)" @dblclick.stop="$emit('open', id)">
      <!-- 单步执行：只跑这一个节点，不向下游扩散（第 50 批，E1）。
           图片编排在等填图时，这个按钮直接变成「继续」。 -->
      <button v-if="isWaitingImage" class="wf-run wf-run-go" title="图片已填好，继续跑下游"
              @mousedown.stop @click.stop="$emit('continue')">继续</button>
      <button v-else-if="canRun" class="wf-run" :disabled="data.status === 'running'"
              :title="data.status === 'running' ? '正在运行…' : '只运行这一步（不跑下游）'"
              @mousedown.stop @click.stop="$emit('exec', id)">
        <SgIcon name="play" :size="11" />
      </button>
      <!-- 步骤序号 + 类型图标 + 名称：一眼看出「这是第几步、是什么节点」。
           以前标题条是七彩渐变 + emoji，颜色没有语义、又像 AI 生成的原型（第 51 批，E2）。 -->
      <span class="wf-step" :title="`第 ${stepNo} 步`">{{ stepGlyph }}</span>
      <SgIcon :name="kindIcon" :size="15" class="wf-kind" />
      <span class="wf-label">{{ dispLabel }}</span>
      <span class="wf-status">{{ statusIcon }}</span>
    </div>
    <div class="wf-body">
      <!-- 输入端口 -->
      <!-- 输入端口：只留连接点，不再写「入/出」两个字母——
           文字会压在内容列上，而方向本来由「连线从左边进来」表达（E2） -->
      <div v-if="hasInput" class="wf-port wf-in" title="上游接入">
        <Handle type="target" :position="Position.Left" />
      </div>
      <div class="wf-main">
        <!-- 第一段：这一节点「要做什么」一句话。空态也告诉你从哪下手，不用猜（E2） -->
        <div class="wf-purpose">{{ purpose }}</div>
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
            <label class="wf-mode-opt"><input type="radio" value="ai" v-model="data.params.mode" @click.stop @keydown.stop /> AI 生成</label>
            <label class="wf-mode-opt"><input type="radio" value="mine" v-model="data.params.mode" @click.stop @keydown.stop /> 我的文章</label>
          </div>
          <!-- AI 模式：字数目标 + 图片清单（随行数实时增删） -->
          <div v-if="data.params.mode === 'ai'" class="wf-a-row">
            <b>字数</b>
            <input class="wf-input wf-num" type="number" min="600" max="4000" step="200"
                   v-model.number="data.params.wordCount" placeholder="1800"
                   title="正文目标字数（600-4000）。公众号一篇通常 1200-2500 字" @click.stop @keydown.stop />
            <span class="wf-hint">字 · 图越少字越足</span>
          </div>
          <div v-if="data.params.mode === 'ai'" class="wf-imglist">
            <div class="wf-a-row"><b>图片</b> <span class="wf-hint">写几行=用几张图</span></div>
            <div v-for="(im, i) in (data.params.images || [])" :key="i" class="wf-imgrow">
              <input class="wf-input" v-model="im.name" :placeholder="`图${i+1}用途（如：活动合照）`" @click.stop @keydown.stop />
              <button class="wf-mini" @click.stop="data.params.images.splice(i, 1)">✕</button>
            </div>
            <button class="wf-mini wf-add" @click.stop="addImageRow">＋ 加一张图</button>
          </div>
          <!-- 我的文章模式：粘贴/上传 -->
          <div v-else class="wf-mine">
            <textarea class="wf-input wf-ta" v-model="data.params.myArticle" placeholder="粘贴你的文章（新闻稿等）..." @click.stop @keydown.stop></textarea>
          </div>
          <!-- 风格画像（学习库）：不挂也能写，但偏向大；挂上后写法收敛 -->
          <div class="wf-a-row"><b>风格</b>
            <select v-model="data.params.styleProfileId" class="wf-input" @click.stop @keydown.stop>
              <option value="">无（AI 自由发挥，偏差较大）</option>
              <option v-for="sp in styleProfiles" :key="sp.id" :value="sp.id">
                {{ sp.name }}（{{ dimsText(sp) }}{{ sp.docs ? ' · ' + sp.docs + ' 篇' : '' }}）
              </option>
            </select>
          </div>
          <!-- 挂了不含文风的画像：说清楚"写作不会变"，并给一键合并（B1） -->
          <div v-if="selectedProfile && !selectedProfile.voice_ready" class="wf-warnline">
            这份画像不含文风，写作不会受它影响。
            <button v-if="voiceDonor" class="wf-mini wf-merge" :disabled="mergingProfile"
                    @mousedown.stop @click.stop="mergeForVoice">
              {{ mergingProfile ? '合并中…' : `合并「${voiceDonor.name}」的文风` }}
            </button>
            <span v-else>（没有可用的文风画像：去「模板与风格」学一份勾了文风的）</span>
          </div>
          <!-- 文章输出区（可编辑，调整后用于下游） -->
          <div v-if="data.article" class="wf-artout">
            <!-- 第 54 批：写作产出真标题（导出用它，不再是「AI 生成文章」） -->
            <div v-if="data.result && data.result.title" class="wf-titleout">{{ data.result.title }}</div>
            <div class="wf-a-row"><b>文章</b> <span class="wf-hint">{{ data.imageList?.length || 0 }} 图位，可直接修改</span></div>
            <textarea class="wf-input wf-ta wf-art" v-model="data.article" @click.stop @keydown.stop></textarea>
            <!-- AI 迭代修改：输入意见 → AI 继续调 -->
            <div class="wf-a-row"><b>意见</b> <span class="wf-hint">让 AI 按你的意见继续调整</span></div>
            <textarea class="wf-input wf-ta" v-model="data.params.revision" placeholder="例：开头更吸引人、增加一个金句段落、语气更活泼、加一段互动提问..." @click.stop @keydown.stop></textarea>
            <button class="wf-mini wf-add" :disabled="!data.params.revision || data.status === 'running'" @click.stop="$emit('revise')">按意见修改</button>
            <div v-if="data.revising" class="wf-hint">AI 修改中…</div>
          </div>
        </template>
        <!-- 图片编排节点：动态图片框（按上游图片清单）+ 人工确认点 -->
        <template v-else-if="data.kind === 'image'">
          <div v-if="data.images && data.images.length" class="wf-imgframes">
            <div v-for="(im, i) in data.images" :key="i" class="wf-imframe">
              <input class="wf-input" v-model="im.name" @click.stop @keydown.stop />
              <div class="wf-imbody">
                <img v-if="im.url" :src="im.url" class="wf-thumb" />
                <template v-else>
                  <button class="wf-upload" @click.stop="pickImage(im)">上传</button>
                  <button class="wf-upload wf-lib" @click.stop="openGallery(im)">图库</button>
                </template>
                <button v-if="im.url" class="wf-mini" @click.stop="pickImage(im)">换</button>
                <button v-if="im.url" class="wf-mini" @click.stop="openGallery(im)">库</button>
              </div>
            </div>
          </div>
          <div v-else class="wf-hint">运行上游后按图片清单生成框</div>
          <!-- 人工确认点：等用户填图后继续 -->
          <div v-if="data.status === 'waiting'" class="wf-wait">
            <span class="wf-wait-tip">在下面每个图位填图（也可以留空用占位），填好后点「继续」</span>
            <button class="wf-mini wf-add wf-go" @click.stop="$emit('continue')">填好了，继续</button>
          </div>
          <!-- 图库选择弹窗 -->
          <div v-if="galleryShow" class="wf-gal" @click.stop>
            <div class="wf-gal-head">
              <span>从图库选择</span>
              <button class="wf-mini" @click.stop="galleryShow = false">✕</button>
            </div>
            <div class="wf-gal-grid">
              <div v-for="img in galleryImgs" :key="img.id" class="wf-gal-item" @click.stop="chooseFromGallery(img)">
                <img :src="galleryUrl(img)" :alt="img.original_name || img.filename || ''" />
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
          <!-- 填充方式要让人看得见：确定性命中 vs 降级成 AI 重写，是两种可信度 -->
          <div v-if="data.html" class="wf-result">
            <template v-if="data.fillInfo && data.fillInfo.method === 'exact'">
              精确填充：命中 {{ data.fillInfo.slots_filled }}/{{ data.fillInfo.slots_fillable }} 个文字位
              <span v-if="data.fillInfo.coverage != null" class="wf-hint">
                （内容覆盖 {{ Math.round(data.fillInfo.coverage * 100) }}%）
              </span>
            </template>
            <template v-else>已降级为 AI 全量重写（结构可能变动）</template>
          </div>
          <div v-else class="wf-hint">把文章文字套进模板（结构与样式不动，只换文字）</div>
          <div v-if="data.fillInfo && data.fillInfo.appended" class="wf-hint">
            文章较长，多出的 {{ data.fillInfo.appended }} 段按同款样式追加在正文末尾
          </div>
          <div v-for="(w, i) in ((data.fillInfo && data.fillInfo.warnings) || [])" :key="i" class="wf-err">
            {{ w }}
          </div>
        </template>
        <!-- 套用预览 -->
        <template v-else-if="data.kind === 'apply-preview'">
          <div v-if="data.html" class="wf-prev"><iframe :srcdoc="noRefImg(data.html)" class="wf-iframe" @click.stop></iframe></div>
          <div v-else class="wf-hint">运行「模板套用」后预览</div>
        </template>
        <!-- 套用导出 -->
        <template v-else-if="data.kind === 'apply-export'">
          <div v-if="data.exportedId" class="wf-result">已导出 #{{ data.exportedId }}（编辑器可查看）</div>
          <div v-else class="wf-hint">存为文章进编辑器</div>
        </template>
        <!-- 图文装配节点：审美参数 + 组件选择搭配 -->
        <template v-else-if="data.kind === 'assemble'">
          <!-- 第 78 批 P3：驱动方式。骨架=老工作流（代码定路径）；Agent=内循环（模型自己调工具）。 -->
          <div class="wf-a-row"><b>驱动</b>
            <select v-model="data.params.mode" class="wf-input" @click.stop @keydown.stop>
              <option value="skeleton">骨架（稳定·快）</option>
              <option value="agent">Agent 内循环（会看图·自己搜）</option>
            </select>
          </div>
          <div v-if="data.params.mode === 'agent'" class="wf-a-row"><b>预算</b>
            <input class="wf-input wf-num" type="number" min="0.5" max="10" step="0.5"
                   v-model.number="data.params.agentBudget" @click.stop @keydown.stop />
            <span class="wf-hint">元 · Agent 自己控制，花完就停</span>
          </div>
          <!-- Agent 事件时间线：每一步的思考/工具/结果，可回放 -->
          <div v-if="agentTimeline.length" class="wf-agent-log">
            <div class="wf-a-row"><b>Agent</b> <span class="wf-hint">{{ agentStepCount }} 步 · {{ agentCost }} 元</span></div>
            <div v-for="t in agentTimeline" :key="t.seq" class="wf-agent-row">
              <span class="wf-agent-seq">{{ t.seq }}</span>
              <span class="wf-agent-kind">{{ t.kind }}</span>
              <span class="wf-agent-act">{{ t.action }}</span>
            </div>
          </div>
          <div class="wf-a-row"><b>审美</b>
            <select v-model="data.params.aesthetic" class="wf-input" @click.stop @keydown.stop>
              <option value="简洁">简洁（组件少·留白多）</option>
              <option value="平衡">平衡（适中）</option>
              <option value="华丽">华丽（组件丰富·有装饰）</option>
            </select>
          </div>
          <div class="wf-a-row"><b>风格</b>
            <select v-model="data.params.styleProfileId" class="wf-input" @click.stop @keydown.stop>
              <option value="">无（保留 AI 版式）</option>
              <option v-for="sp in styleProfiles" :key="sp.id" :value="sp.id">
                {{ sp.name }}（{{ dimsText(sp) }}）
              </option>
            </select>
          </div>
          <!-- 挂了纯文风画像：装配排版不会按它走，说清楚（B1） -->
          <div v-if="selectedProfile && !selectedProfile.layout_ready" class="wf-warnline">
            这份画像没有版式维度（只有文风），装配不会按它排版。
          </div>
          <!-- 第 55 批 C3：装饰动画（确定性 SMIL 模板，微信唯一认的动画形态） -->
          <div class="wf-a-row"><b>动画</b>
            <label class="wf-check" @click.stop>
              <input type="checkbox" v-model="data.params.animate" @click.stop @keydown.stop />
              <span>装饰动画</span>
            </label>
            <span class="wf-hint">横幅淡入 · 分隔呼吸 · 点击落款</span>
          </div>
          <div v-if="animInserted.length" class="wf-a-row">
            <b>已插</b>
            <span class="wf-chip" v-for="k in animInserted" :key="k">{{ animLabel(k) }}</span>
            <span v-if="animAlive" class="wf-chip wf-chip-gen">可播 {{ animAlive }} 个</span>
          </div>
          <div v-if="data.themeLabel" class="wf-a-row"><b>主题</b> <span class="wf-chip">{{ data.themeLabel }}</span></div>
          <div v-if="data.usedComponents && data.usedComponents.length" class="wf-a-row"><b>组件</b> <span class="wf-chip" v-for="(c, i) in data.usedComponents" :key="i">{{ c }}</span></div>
          <div v-if="data.generatedComponents && data.generatedComponents.length" class="wf-a-row"><b>原创</b> <span class="wf-chip wf-chip-gen" v-for="(g, i) in data.generatedComponents" :key="i">AI 自创 × {{ data.generatedComponents.length }}</span></div>
          <div v-if="data.html" class="wf-result">已装配</div>
          <div v-else class="wf-hint">合并分析+文章+图片（审美 Agent 从组件库抽取）</div>
          <!-- 装配告警（保留率/截断）与微信兼容分开说：同一条红字里混两种含义会看不懂 -->
          <div v-if="asmNotes.length" class="wf-err">⚠️ {{ asmNotes.join('；') }}</div>
          <div v-if="wxOnlyIssues.length" class="wf-err">微信兼容：{{ wxOnlyIssues.join('；') }}</div>
          <div v-if="data.availableComponents && data.availableComponents.length" class="wf-comps">
            <div class="wf-a-row"><b>组件</b> <span class="wf-hint">勾选后重新装配</span></div>
            <div class="wf-comp-grid">
              <label v-for="(c, i) in data.availableComponents" :key="i" class="wf-comp-item" @click.stop>
                <input type="checkbox" v-model="data.selectedComponents" :value="c" @click.stop @keydown.stop />
                <span>{{ c }}</span>
              </label>
            </div>
            <button class="wf-mini wf-add" @click.stop="$emit('reassemble')">用所选组件重新装配</button>
          </div>
        </template>
        <template v-else-if="data.kind === 'preview'">
          <div v-if="data.html" class="wf-prev">
            <iframe :srcdoc="noRefImg(data.html)" class="wf-iframe" @click.stop></iframe>
          </div>
          <div v-else class="wf-hint">运行上游后预览</div>
        </template>
        <template v-else-if="data.kind === 'export'">
          <button class="wf-mini wf-add wf-resave" @click.stop="$emit('resave')">导出 / 再次保存</button>
          <div v-if="data.exportedId" class="wf-exported">
            <span class="wf-result">已导出 #{{ data.exportedId }}</span>
          </div>
          <div v-else class="wf-hint">用当前预览内容保存文章</div>
        </template>
        <!-- 未知节点类型（旧版本/损坏缓存里的 kind）：不再留一张纯空白卡 -->
        <template v-else>
          <div class="wf-err">未知节点类型「{{ data.kind || '空' }}」——可能是旧版本或损坏的缓存残留。</div>
          <div class="wf-hint">建议删除此节点后重新连线；或点顶栏「清空」回到默认工作流。</div>
        </template>
        <!-- 第三段：产物摘要（面板即仪表盘）——字数/图数/组件数/兼容性，不用点开看代码 -->
        <div v-if="summaryItems.length" class="wf-summary">
          <span v-for="(m, i) in summaryItems" :key="i" class="wf-metric">{{ m }}</span>
        </div>
        <!-- 节点错误信息（所有节点通用，失败原因直接可见） -->
        <div v-if="data.errorMsg" class="wf-err">❌ {{ data.errorMsg }}</div>
      </div>
      <!-- 输出端口 -->
      <div v-if="hasOutput" class="wf-port wf-out" title="接下游">
        <Handle type="source" :position="Position.Right" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch, nextTick } from 'vue'
import { Handle, Position, useVueFlow } from '@vue-flow/core'
import SgIcon from '../SgIcon.vue'

const props = defineProps({
  data: { type: Object, required: true },
  id: { type: String, default: '' },
  selected: Boolean,
})
defineEmits(['exec', 'open', 'reassemble', 'continue', 'resave', 'revise'])

const vf = useVueFlow()
// Vue Flow slot 不直接给 node 对象，通过 id 从 store 拿响应式节点
const nodeRef = computed(() => vf.findNode(props.id))

// 预览图片去 Referer（绕过微信防盗链「此图来自微信公众平台」占位图）。
// ⚠️ 同时补绝对地址：iframe 的 srcdoc 里 `/uploads/x.png` 是解析不出来的
// （srcdoc 的 base URL 是父页面，理论上能解析，但微信防盗链场景下带 Referer 一样裂），
// 而**数据里存的是相对路径**（第 59 批 F4：绝不把 localhost 烘进库）——
// 绝对化属于渲染层的事，只影响这一份显示副本，不回写 node.data。
function noRefImg(html) {
  if (!html) return ''
  return String(html)
    // ① 先把老数据里烘死的本机绝对地址抹回相对路径
    .replace(/(src|href)="https?:\/\/(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?\/(uploads|api\/images|static)/g,
      (m, attr, p) => `${attr}="/${p}`)
    // ② 再统一补成当前页面的绝对地址（只影响这份显示副本）
    .replace(/(src|href)="\/(uploads|api\/images|static)/g,
      (m, attr, p) => `${attr}="${location.origin}/${p}`)
    .replace(/<img\s/g, '<img referrerpolicy="no-referrer" ')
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

// 端口：入/出端口按节点类型给，别让「模板套用」那 5 个节点全丢入端口（第 50 批，E1）
const INPUT_KINDS = ['theme', 'write', 'image', 'assemble', 'preview', 'export',
  'apply-template', 'apply-preview', 'apply-export']
const OUTPUT_EXCLUDED = ['export', 'apply-export']
const hasInput = computed(() => INPUT_KINDS.includes(props.data.kind))
const hasOutput = computed(() => !OUTPUT_EXCLUDED.includes(props.data.kind))

// 纯输入类节点（主题输入 / 模板输入 / 文章输入）没有可「运行」的东西：显式藏着，别给假按钮
const PURE_INPUT_KINDS = ['topic', 'apply-input', 'apply-article']
const canRun = computed(() => !PURE_INPUT_KINDS.includes(props.data.kind))
const isWaitingImage = computed(() => props.data.kind === 'image' && props.data.status === 'waiting')

/**
 * 节点身份表（E2）：步骤序号 / 类型图标 / 「这一节点要做什么」。
 * 步骤号跟画布上的真实顺序对齐——推文流程 ①主题 ②分析·写作 ③配图 ④装配 ⑤预览 ⑥导出；
 * 模板套用流程 ①模板 ②文章 ③套用 ④预览 ⑤导出。
 * 以前标题条靠七彩渐变区分类型、靠 emoji 当图标：颜色没有语义，七个色块摆一起就是「AI 生成风」。
 */
const KIND_META = {
  topic: { step: 1, icon: 'edit', purpose: '写下这次要写的主题；补充说明可选' },
  theme: { step: 2, icon: 'palette', purpose: '让 AI 定分类、配色、排版，装配时照着做' },
  write: { step: 2, icon: 'write', purpose: '按主题写正文，按你列的清单留出图位' },
  image: { step: 3, icon: 'gallery', purpose: '给每个图位填图（上传或图库），填完点继续' },
  assemble: { step: 4, icon: 'components', purpose: '把分析、正文、图片组装成公众号排版' },
  preview: { step: 5, icon: 'preview', purpose: '按公众号宽度检查排版，没问题再导出' },
  export: { step: 6, icon: 'export', purpose: '存成文章，进编辑器继续微调' },
  'apply-input': { step: 1, icon: 'templates', purpose: '粘贴模板 HTML；只换文字，样式结构不动' },
  'apply-article': { step: 2, icon: 'doc', purpose: '粘贴要套进模板的文章正文' },
  'apply-template': { step: 3, icon: 'workflow', purpose: '确定性命中每个文字位；命中不足才降级重写' },
  'apply-preview': { step: 4, icon: 'preview', purpose: '看套用结果，确认没有漏字串行' },
  'apply-export': { step: 5, icon: 'export', purpose: '存成文章，进编辑器继续微调' },
}
const meta = computed(() => KIND_META[props.data.kind] || { step: 0, icon: 'workflow', purpose: '未知节点类型' })
const stepNo = computed(() => meta.value.step)
const stepGlyph = computed(() => (stepNo.value ? '①②③④⑤⑥⑦⑧'[stepNo.value - 1] : '·'))
const kindIcon = computed(() => meta.value.icon)
const purpose = computed(() => meta.value.purpose)
// 标题里的 emoji 一律不显示（图标已交给 SgIcon）；.wf-label 仍保留中文名，探针按文字定位不受影响
const dispLabel = computed(() => String(props.data.label || '').replace(/^[^\u4e00-\u9fa5A-Za-z0-9]+/, '').trim())

// 产物摘要：面板即仪表盘。数字来自真实产物，不做"✅ 已装配"这类无信息量的宣告
const summaryItems = computed(() => {
  const d = props.data || {}
  const k = d.kind
  const out = []
  if (k === 'theme' && d.analysis) {
    if (d.analysis.category) out.push(d.analysis.category)
    if (d.analysis.layout) out.push(d.analysis.layout)
    if (Array.isArray(d.analysis.components) && d.analysis.components.length) out.push(`${d.analysis.components.length} 个组件`)
  }
  if (k === 'write' && d.article) {
    out.push(`${String(d.article).replace(/\s/g, '').length} 字`)
    const n = (d.imageList || []).length
    if (n) out.push(`${n} 个图位`)
    const sp = styleProfiles.value.find(x => x.id === d.params?.styleProfileId)
    if (sp) out.push(`风格：${sp.name}`)
  }
  if (k === 'image' && Array.isArray(d.images) && d.images.length) {
    const filled = d.images.filter(i => i && i.url).length
    out.push(`${filled}/${d.images.length} 张已填`)
  }
  if (k === 'assemble' && d.html) {
    if (d.htmlStats && d.htmlStats.after) out.push(`正文 ${d.htmlStats.after} 字`)
    // 第 53 批 A2：装配保留率（原文汉字有多少进了成品）。低于 95% 才算问题。
    if (d.retention && d.retention.before) {
      const pct = Math.round((d.retention.rate || 0) * 100)
      out.push(`保留 ${pct}%`)
      if (d.retention.backfilled) out.push(`补回 ${d.retention.backfilled} 段`)
    }
    if ((d.usedComponents || []).length) out.push(`${d.usedComponents.length} 个组件`)
    // 第 54 批 B2：画像排版后正文字号档位（>4 档说明装饰混进正文了）
    const steps = d.styleInfo && d.styleInfo.metrics && d.styleInfo.metrics.body_size_steps
    if (steps != null) out.push(`正文字号 ${steps} 档`)
    if ((d.generatedComponents || []).length) out.push(`AI 自创 ${d.generatedComponents.length}`)
    if ((d.anim && d.anim.inserted ? d.anim.inserted.length : 0)) out.push(`动画 ${d.anim.anim_alive || 0} 个`)
    out.push(wxOnlyIssues.value.length ? `微信兼容 ${wxOnlyIssues.value.length} 处待改` : '微信兼容通过')
  }
  if (k === 'apply-template' && d.fillInfo) {
    if (d.fillInfo.method === 'exact' && d.fillInfo.slots_fillable != null) {
      out.push(`命中 ${d.fillInfo.slots_filled}/${d.fillInfo.slots_fillable} 位`)
    } else if (d.fillInfo.method === 'rewrite') out.push('AI 重写')
  }
  if ((k === 'export' || k === 'apply-export') && d.exportedId) out.push(`#${d.exportedId}`)
  return out
})

// 装配告警（后端拼进 wx_issues 的保留率/截断文案）与真正的微信兼容问题分开展示
const ASM_NOTE_RE = /^(装配保留率|模型输出被截断|顶层收编|.*段与原文差异过大)/
const asmNotes = computed(() => (props.data.wxIssues || []).filter(t => ASM_NOTE_RE.test(String(t))))
const wxOnlyIssues = computed(() => (props.data.wxIssues || []).filter(t => !ASM_NOTE_RE.test(String(t))))

// 图片清单容错：老缓存里 write 节点可能没有 params.images（模板直接 v-for 会崩）
function addImageRow() {
  if (!Array.isArray(props.data.params.images)) props.data.params.images = []
  props.data.params.images.push({ name: '', desc: '' })
}

// 老缓存里的 write/assemble 没有 styleProfileId 字段 → 原生 select 匹配不到任何 option，
// 会显示成一个空框（看着像"坏了"）。补成空串，选中「无」这一项（E2 顺手修的观感问题）。
if (props.data.params && props.data.params.styleProfileId === undefined) {
  props.data.params.styleProfileId = ''
}
// 第 55 批 C3：老缓存的装配节点没有 animate 字段 → checkbox 会显示成"未勾选"但值是 undefined，
// 提交时 JSON.stringify 会把它变成缺省，后端按 False 处理（行为一致，这里只是让状态明确）
if (props.data.kind === 'assemble' && props.data.params && props.data.params.animate === undefined) {
  props.data.params.animate = false
}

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

// 风格库画像（文章生成 / 图文装配节点的「风格」下拉用）
// 旧「学习库」(/api/templates) 已并入风格库，这里不再读旧接口。
const styleProfiles = ref([])
// 模块级缓存：7 个节点各发一次 /api/style/profiles 是访问日志里那几行重复请求的来源之一
let _profilesCache = null
async function loadStyleProfiles() {
  if (_profilesCache) { styleProfiles.value = _profilesCache; return }
  try {
    const r = await fetch('/api/style/profiles')
    const d = await r.json()
    _profilesCache = d.profiles || []
    styleProfiles.value = _profilesCache
  } catch {
    styleProfiles.value = []
  }
}
loadStyleProfiles()

// ===== 第 54 批 B1：画像「可用维度」可视化 =====
// 以前下拉只写「名字（N 篇）」，用户挂了一份 voice=False 的画像，以为写作会像自己，
// 其实一点没生效。现在把维度写进选项，并在挂错时直接说清楚 + 给一键合并。
const DIM_LABEL = { color: '配色', typography: '字号', layout: '版式', skeleton: '结构', motion: '动效', voice: '文风' }
function dimsText(sp) {
  const ds = (sp && sp.dims) || []
  return ds.length ? ds.map(k => DIM_LABEL[k] || k).join('·') : '无维度'
}
const selectedProfile = computed(() => {
  const id = props.data.params && props.data.params.styleProfileId
  return id ? (styleProfiles.value.find(p => p.id === id) || null) : null
})
// 第 55 批 C3：装配插了哪些动画 / 有几个真能播（微信只认 SMIL）
const ANIM_LABEL = { banner: '开头横幅', divider: '分隔呼吸', signature: '点击落款' }
function animLabel(k) { return ANIM_LABEL[k] || k }
const animInserted = computed(() => (props.data.anim && props.data.anim.inserted) || [])

// 第 78 批 P3：Agent 内循环事件时间线（后端 append-only 日志）
const agentTimeline = computed(() => {
  const sk = props.data.skeletonInfo || {}
  const evs = sk.session || []
  return evs.filter(e => ['tool/call', 'tool/result', 'agent/decide', 'agent/done'].includes(e.kind))
            .map(e => ({ seq: e.seq, kind: e.kind, action: e.tool || e.choice || '', ok: e.ok }))
            .slice(-14)
})
const agentStepCount = computed(() => (props.data.skeletonInfo || {}).steps || 0)
const agentCost = computed(() => {
  const g = (props.data.skeletonInfo || {}).guard || {}
  return Number(g.spent || 0).toFixed(2)
})
const animAlive = computed(() => (props.data.anim && props.data.anim.anim_alive) || 0)
// 缺文风时，找一份「含文风」的来合并（优先样本多的）
const voiceDonor = computed(() => styleProfiles.value
  .filter(p => p.voice_ready && p.id !== (selectedProfile.value && selectedProfile.value.id))
  .sort((a, b) => (b.docs || 0) - (a.docs || 0))[0] || null)
const mergingProfile = ref(false)
async function mergeForVoice() {
  if (!selectedProfile.value || !voiceDonor.value || mergingProfile.value) return
  mergingProfile.value = true
  try {
    const r = await fetch('/api/style/profiles/merge', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ids: [selectedProfile.value.id, voiceDonor.value.id],
        name: `${selectedProfile.value.name} + 文风`,
      }),
    })
    const d = await r.json()
    if (!r.ok || !d.profile) throw new Error(d.detail || '合并失败')
    _profilesCache = null
    await loadStyleProfiles()
    props.data.params.styleProfileId = d.profile.id
  } catch (e) {
    window.console && console.warn('[awf] 画像合并失败:', e)
  } finally {
    mergingProfile.value = false
  }
}

/**
 * 第 46 批：图库预览图"挤成一对白线"的根因。
 * GET /api/images 返回的是 {id, filename, filepath, ...} —— **没有 url 字段**；
 * 而 /api/images/{id} 返回的是 JSON 元数据，不是图片字节。旧代码把 src 指过去 → 全裂图，
 * .wf-thumb 是 height:auto，裂图没有固有尺寸就塌成 1~2px 白线。
 * 从电脑上传反而是好的，因为 /api/images/upload 明确返回 /uploads/<filename>。
 * 统一走上传那条路径的 URL 约定即可。
 */
function galleryUrl(img) {
  if (!img) return ''
  if (img.url) return img.url
  if (img.filename) return '/uploads/' + String(img.filename).replace(/\\/g, '/')
  const raw = String(img.filepath || img.thumbnail_path || '').replace(/\\/g, '/')
  const i = raw.toLowerCase().indexOf('uploads/')
  const p = i >= 0 ? raw.slice(i) : raw.replace(/^\/+/, '')
  return p ? '/' + p : ''
}
async function openGallery(im) {
  galleryTarget.value = im
  galleryShow.value = true
  try {
    const r = await fetch('/api/images')
    const d = await r.json()
    galleryImgs.value = (Array.isArray(d) ? d : []).map(x => ({ ...x, url: galleryUrl(x) }))
  } catch {
    galleryImgs.value = []
  }
}
function chooseFromGallery(img) {
  if (galleryTarget.value) {
    galleryTarget.value.url = galleryUrl(img)
    galleryTarget.value.file = img.original_name || img.filename || ''
  }
  galleryShow.value = false
}
</script>

<style scoped>
.wf-node {
  /* 固定宽度，不用 min-width：flex 列的宽度会按"最宽子元素的 max-content"撑开，
     9 个长组件标签就能把卡片顶到 1300px，压住右侧预览节点（截图实测）。
     data.w 走 inline style 覆盖，四边拖拽仍可改宽。 */
  width: 400px;
  box-sizing: border-box;
  border-radius: 10px;
  border: 1px solid #3a3a3a;
  background: #262626;
  color: #eee;
  font-size: 14px;
  overflow: hidden;
  box-shadow: 0 2px 8px rgba(0,0,0,0.25);
  position: relative;
  display: flex;
  flex-direction: column;
}
/* 状态色条（E2）：颜色从此只表示状态，不再表示"节点类型"。
   灰=未跑 蓝=运行中 橙=等你操作 绿=完成 红=失败 青灰=已停止 */
.wf-node::before {
  content: '';
  position: absolute; left: 0; top: 0; bottom: 0; width: 3px;
  background: #454545; z-index: 4;
}
.wf-node.wf-running::before { background: #42a5f5; }
.wf-node.wf-waiting::before { background: #ffa726; }
.wf-node.wf-done::before { background: #66bb6a; }
.wf-node.wf-error::before { background: #ef5350; }
.wf-node.wf-stopped::before { background: #90a4ae; }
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
/* 状态只落在色条与状态角标上；边框保持中性，失败/等待不再整圈变色（E2） */
.wf-node.selected { border-color: #66b3ff; box-shadow: 0 0 0 2px rgba(102,179,255,0.4); }
.wf-node.wf-running .wf-status { color: #42a5f5; }
.wf-node.wf-done .wf-status { color: #66bb6a; }
.wf-node.wf-error .wf-status { color: #ef5350; }
.wf-node.wf-waiting .wf-status { color: #ffa726; }
.wf-node.wf-stopped .wf-status { color: #90a4ae; }
.wf-wait { border-top: 1px dashed #ffa726; margin-top: 6px; padding-top: 6px; }
.wf-wait-tip { display: block; color: #ffb74d; font-size: 11px; margin-bottom: 5px; }
.wf-mini.wf-go { background: #d98b1f; border: 1px solid #f0a63a; color: #1f1f1f; font-weight: 700; padding: 6px; }
.wf-mini.wf-go:hover { background: #e89a2a; border-color: #ffb74d; color: #1f1f1f; }
.wf-mini.wf-resave { background: #4c9a54; border: 1px solid #6cbf74; color: #10240f; font-weight: 700; padding: 6px; }
.wf-mini.wf-resave:hover { background: #57a95f; border-color: #81c784; color: #10240f; }
.wf-err { color: #ef5350; font-size: 12px; margin-top: 6px; padding: 4px 6px; background: rgba(239,83,80,0.12); border-radius: 4px; word-break: break-all; }
/* 第 78 批 P3：Agent 内循环事件时间线 */
.wf-agent-log { margin-top: 6px; padding: 5px 6px; background: rgba(66,133,244,0.06); border-radius: 4px; max-height: 132px; overflow-y: auto; }
.wf-agent-row { display: flex; gap: 6px; align-items: baseline; font-size: 11px; line-height: 1.6; color: #555; }
.wf-agent-seq { color: #999; min-width: 16px; font-variant-numeric: tabular-nums; }
.wf-agent-kind { color: #2d7ff9; min-width: 76px; }
.wf-agent-act { color: #333; word-break: break-all; }
.wf-head {
  display: flex; align-items: center; gap: 7px;
  padding: 7px 12px;
  background: #2f2f2f;
  border-bottom: 1px solid #3c3c3c;
  font-weight: 600;
  cursor: grab;
}
.wf-head:active { cursor: grabbing; }
/* 单步执行按钮（标题条最左）：小、扁平，别抢标题的视觉重量 */
.wf-run {
  flex: 0 0 auto; height: 20px; min-width: 22px; padding: 0 6px;
  display: inline-flex; align-items: center; justify-content: center;
  border: 1px solid rgba(255,255,255,.28); border-radius: 4px;
  background: rgba(255,255,255,.10); color: #fff;
  font-size: 11px; line-height: 1; cursor: pointer;
  transition: background .15s, border-color .15s;
}
.wf-run:hover { background: rgba(255,255,255,.22); border-color: rgba(255,255,255,.5); }
.wf-run:disabled { opacity: .45; cursor: default; }
.wf-run-go { background: #2f7d4f; border-color: #3a9660; padding: 0 8px; color: #fff; }
.wf-run-go:hover { background: #37905c; border-color: #46a86f; }
/* 步骤序号：小号、等宽数字、中性底。别做成大色块——它只是"第几步" */
.wf-step {
  flex: 0 0 auto; min-width: 16px; text-align: center;
  font-size: 11px; line-height: 15px; color: #9a9a9a;
  border: 1px solid #474747; border-radius: 9px; padding: 0 4px;
  font-variant-numeric: tabular-nums;
}
.wf-kind { flex: 0 0 auto; color: #93a3b5; }
.wf-label { flex: 1 1 auto; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; }
.wf-status { flex: 0 0 auto; color: #7f7f7f; font-size: 12px; }
/* 三段式的第一段：一句话说清这一节点要做什么 */
.wf-purpose { color: #8d8d8d; font-size: 11px; line-height: 1.5; margin-bottom: 8px; }
/* 第三段：产物摘要（仪表盘） */
.wf-summary {
  display: flex; flex-wrap: wrap; gap: 5px;
  margin-top: 8px; padding-top: 8px; border-top: 1px dashed #3a3a3a;
}
.wf-metric {
  font-size: 11px; color: #b9c6d6; background: #323232;
  border: 1px solid #3d3d3d; border-radius: 3px; padding: 1px 6px;
  font-variant-numeric: tabular-nums;
}
.wf-body { display: flex; align-items: stretch; padding: 10px 12px; gap: 8px; }
.wf-main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.wf-input {
  width: 100%; box-sizing: border-box;
  background: #1f1f1f; border: 1px solid #444; border-radius: 4px;
  color: #eee; font-size: 14px; padding: 8px 10px; margin-bottom: 6px;
}
.wf-ta { min-height: 80px; resize: vertical; }
/* 字数输入：窄一点，和右边的提示共处一行 */
.wf-num { width: 84px; flex: 0 0 84px; margin-bottom: 0; padding: 5px 8px; }
.wf-art { flex: 1; min-height: 220px; font-family: inherit; line-height: 1.7; resize: vertical; }
.wf-artout { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.wf-titleout {
  font-weight: 600; font-size: 13px; color: #e8e8e8; line-height: 1.5;
  padding: 4px 6px; margin-bottom: 6px; border-left: 3px solid #66b3ff;
  background: rgba(102,179,255,0.10); border-radius: 3px;
}
.wf-a-row { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-bottom: 5px; font-size: 13px; }
.wf-a-row b { color: #aaa; white-space: nowrap; min-width: 40px; }
.wf-hint { color: #999; font-size: 12px; }
/* 复选框行（第 55 批 C3 装饰动画开关）：原生 checkbox 在深色卡上要指定 accent 才看得清 */
.wf-check { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: #cfcfcf; cursor: pointer; }
.wf-check input { accent-color: #66b3ff; margin: 0; cursor: pointer; }
/* 软告警（画像维度不匹配之类）：不是错误，但必须让人看见 */
.wf-warnline {
  margin-top: 4px; padding: 5px 7px; border-radius: 4px;
  background: rgba(255,167,38,0.12); border: 1px solid rgba(255,167,38,0.35);
  color: #ffb74d; font-size: 11px; line-height: 1.6;
}
.wf-merge {
  margin-left: 6px; padding: 2px 7px; font-size: 11px;
  background: rgba(255,167,38,0.18); border: 1px solid rgba(255,167,38,0.5);
  color: #ffcc80; border-radius: 4px; cursor: pointer;
}
.wf-merge:hover { background: rgba(255,167,38,0.3); }
/* ── 卡片上的按钮/小控件（E2）：以前这些类名一个都没有样式，
     浏览器默认的白底按钮直接摆在深色卡上——这就是"一眼 AI 生成"的来源之一 ── */
.wf-mini {
  appearance: none; flex: 0 0 auto;
  background: #333; color: #cfcfcf;
  border: 1px solid #4a4a4a; border-radius: 4px;
  font-size: 11.5px; line-height: 1.6; padding: 3px 8px;
  cursor: pointer; transition: background .15s, border-color .15s, color .15s;
}
.wf-mini:hover { background: #3d3d3d; border-color: #5a5a5a; color: #fff; }
.wf-mini:disabled { opacity: .45; cursor: default; }
.wf-add { border-style: dashed; color: #a9b6c6; }
.wf-add:hover { border-style: solid; }
.wf-upload {
  appearance: none;
  background: #303845; color: #cfe0f2;
  border: 1px dashed #4a5a6d; border-radius: 4px;
  font-size: 11.5px; padding: 3px 8px; cursor: pointer;
}
.wf-upload:hover { background: #38414f; border-color: #5b6f86; }
.wf-lib { border-style: solid; background: #2f3a35; color: #cfe8d8; border-color: #44564c; }
.wf-mode { display: flex; align-items: center; gap: 14px; margin-bottom: 6px; }
.wf-mode-opt { display: flex; align-items: center; gap: 5px; font-size: 12.5px; color: #c9c9c9; cursor: pointer; }
.wf-mode-opt input { accent-color: #66b3ff; margin: 0; }
/* 图片清单：一行 = 一个图位，输入框吃掉剩余宽度，按钮不换行 */
.wf-imglist { margin-bottom: 2px; }
.wf-imgrow { display: flex; align-items: center; gap: 6px; margin-bottom: 5px; }
.wf-imgrow .wf-input { flex: 1 1 auto; min-width: 0; margin-bottom: 0; }
.wf-result { color: #a5d6a7; font-size: 12.5px; line-height: 1.6; }
.wf-exported { margin-top: 6px; }
.wf-chip-gen { background: rgba(102,179,255,.14); color: #9ecbff; }
.wf-comps { border-top: 1px dashed #3a3a3a; margin-top: 8px; padding-top: 8px; }
.wf-comp-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px; margin-bottom: 6px; }
.wf-comp-item { display: flex; align-items: center; gap: 5px; font-size: 11.5px; color: #bdbdbd; cursor: pointer; min-width: 0; }
.wf-comp-item span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.wf-comp-item input { accent-color: #66b3ff; margin: 0; flex: 0 0 auto; }
.wf-imgframes { max-height: none; }
.wf-imframe { margin-bottom: 8px; }
.wf-imbody { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.wf-thumb { width: 100%; height: auto; min-height: 72px; max-height: 260px; object-fit: contain; border-radius: 6px; border: 1px solid #444; background: #1f1f1f; }
.wf-prev { flex: 1; min-height: 0; display: flex; }
.wf-iframe { flex: 1; width: 100%; min-height: 320px; border: 1px solid #444; border-radius: 8px; background: #fff; }
.wf-analysis { border-top: 1px dashed #444; padding-top: 8px; margin-top: 6px; }
.wf-a-row { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-bottom: 4px; font-size: 12px; }
.wf-a-row b { color: #aaa; white-space: nowrap; min-width: 40px; }
.wf-swatch { width: 18px; height: 18px; border-radius: 4px; border: 1px solid #555; }
.wf-chip { background: #3a3a3a; border-radius: 3px; padding: 2px 7px; font-size: 12px; color: #bbb; }
.wf-port { display: flex; align-items: center; width: 0; flex: 0 0 0; }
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
/* 节点类型标题色：已下线（第 51 批，E2）。七彩渐变不承载任何语义，
   只会让七张卡片像七个 App；现在类型靠 SgIcon + 名称表达，颜色只表示状态。 */
</style>
