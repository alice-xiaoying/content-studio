<template>
  <div style="display: flex; height: calc(100vh - 56px);">
    <!-- 左侧面板：文章列表 / 图层树（宽度可左右拉伸） -->
    <div :style="{ width: layersWidth + 'px', borderRadius: 0, overflowY: 'auto', borderRight: '1px solid #eee', display: 'flex', flexDirection: 'column' }">
      <!-- 文章模式 -->
      <template v-if="!currentId">
        <div style="padding: 10px;">
          <n-button block @click="newArticle" style="margin-bottom: 10px;">+ 新建文章</n-button>
          <div style="font-size: 12px; color: #999; margin-bottom: 6px;">文章列表</div>
          <div v-for="a in normalArticles" :key="a.id"
            @click="loadArticle(a.id)"
            @contextmenu.prevent="showArticleMenu($event, a)"
            :style="{
              padding: '6px 10px', margin: '3px 0', borderRadius: '6px', cursor: 'pointer', position: 'relative',
              background: currentId === a.id ? '#e8f0fe' : 'transparent', fontSize: '13px'
            }">
            <div style="font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">{{ a.title }}</div>
            <div style="font-size: 11px; color: #999;">{{ a.updated_at?.slice(0, 10) }}</div>
            <!-- 右键菜单 -->
            <div v-if="menuArticle && menuArticle.id === a.id"
              :style="{ position:'absolute', top:'100%', right:'4px', background:'#fff', border:'1px solid #e0e0e0', borderRadius:'8px', boxShadow:'0 4px 16px rgba(0,0,0,0.12)', zIndex:999, padding:'4px 0', minWidth:'120px' }"
              @click.stop
            >
              <div style="padding:'6px 14px';font-size:13px;cursor:pointer;" @click="deleteArticleById(a.id)"
                @mouseenter="$event.target.style.background='#fce4ec'"
                @mouseleave="$event.target.style.background=''">
                🗑️ 移到废稿
              </div>
            </div>
          </div>

          <!-- 废稿入口提示（独立页面在顶部导航「🗑️ 废稿区」） -->
          <div style="font-size: 11px; color: #bbb; margin-top: 14px; text-align: center;">删除的文章进废稿区，顶部「🗑️ 废稿区」可恢复</div>
        </div>
      </template>
      <!-- 图层模式 -->
      <template v-else>
        <div style="padding:6px 10px;border-bottom:1px solid #eee;display:flex;align-items:center;gap:6px;">
          <n-button size="tiny" text @click="backToArticleList" title="返回文章列表">← 返回</n-button>
          <span style="font-size:12px;font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">{{ articleTitle }}</span>
        </div>
        <LayersPanel :key="currentId" />
      </template>
    </div>
    <!-- 面板宽度拉伸手柄 -->
    <div class="layers-resizer" @mousedown.prevent="onResizerDown" title="拖动调整面板宽度"></div>

    <!-- 中间：编辑器 -->
    <div style="flex: 1; display: flex; flex-direction: column; padding: 12px; overflow: hidden;">
      <!-- 顶部工具栏 -->
      <!-- 文章元信息 -->
      <div style="display: flex; gap: 6px; margin-bottom: 8px; align-items: center; flex-wrap: wrap;">
        <n-input v-model:value="articleTitle" placeholder="文章标题" size="large" style="min-width: 180px; flex: 1;" />
        <n-input v-model:value="articleSubtitle" placeholder="副标题（选填）" size="small" style="width: 180px;" />
        <n-input v-model:value="articleAuthor" placeholder="作者" size="small" style="width: 120px;" />
        <n-select v-model:value="selectedTemplate" :options="templateOptions" style="width: 100px;" placeholder="模板" size="small" />
        <n-tag v-if="articleStatus === 'published'" type="success" size="small">已发布</n-tag>
        <n-tag v-else type="info" size="small">草稿</n-tag>
      </div>
      <!-- 封面图 -->
      <div style="display: flex; gap: 8px; margin-bottom: 10px; align-items: center; flex-wrap: wrap;">
        <div style="font-size: 12px; color: #999; white-space: nowrap;">封面图:</div>
        <div
          v-if="articleCoverUrl"
          style="width:100px;height:56px;border-radius:6px;overflow:hidden;border:1px solid #e0e0e0;flex-shrink:0;cursor:pointer;position:relative;"
          @click="selectCoverImage"
          title="点击更换封面"
        >
          <img :src="articleCoverUrl" style="width:100%;height:100%;object-fit:cover;display:block;" />
          <div style="position:absolute;top:0;right:0;background:rgba(0,0,0,0.4);color:#fff;font-size:10px;padding:1px 4px;border-radius:0 0 0 4px;">换</div>
        </div>
        <n-button v-else size="tiny" @click="selectCoverImage" secondary>选择封面图</n-button>
        <n-button size="tiny" :type="rightTab === 'gallery' ? 'primary' : 'default'" @click="openGalleryTab">📷 图库</n-button>
      </div>

      <!-- Tiptap 格式工具栏（与白板同宽居中） -->
      <div v-if="editor" style="display: flex; gap: 2px; padding: 6px 8px; margin: 0 auto 8px; width: 640px; max-width: 100%; border: 1px solid #e0e0e0; border-radius: 8px; background: #fafafa; flex-wrap: wrap;">
        <n-button-group size="tiny">
          <n-button @click="editor.chain().focus().toggleBold().run()" :type="editor.isActive('bold') ? 'primary' : 'default'"><b>B</b></n-button>
          <n-button @click="editor.chain().focus().toggleItalic().run()" :type="editor.isActive('italic') ? 'primary' : 'default'"><i>I</i></n-button>
          <n-button @click="editor.chain().focus().toggleUnderline().run()" :type="editor.isActive('underline') ? 'primary' : 'default'"><u>U</u></n-button>
          <n-button @click="editor.chain().focus().toggleStrike().run()" :type="editor.isActive('strike') ? 'primary' : 'default'"><s>S</s></n-button>
        </n-button-group>

        <n-divider vertical style="height: 24px;" />

        <n-button-group size="tiny">
          <n-button @click="editor.chain().focus().toggleHeading({ level: 1 }).run()" :type="editor.isActive('heading', { level: 1 }) ? 'primary' : 'default'">H1</n-button>
          <n-button @click="editor.chain().focus().toggleHeading({ level: 2 }).run()" :type="editor.isActive('heading', { level: 2 }) ? 'primary' : 'default'">H2</n-button>
          <n-button @click="editor.chain().focus().toggleHeading({ level: 3 }).run()" :type="editor.isActive('heading', { level: 3 }) ? 'primary' : 'default'">H3</n-button>
        </n-button-group>

        <n-divider vertical style="height: 24px;" />

        <n-button-group size="tiny">
          <n-button @click="editor.chain().focus().toggleBulletList().run()" :type="editor.isActive('bulletList') ? 'primary' : 'default'">列表</n-button>
          <n-button @click="editor.chain().focus().toggleOrderedList().run()" :type="editor.isActive('orderedList') ? 'primary' : 'default'">编号</n-button>
          <n-button @click="editor.chain().focus().toggleBlockquote().run()" :type="editor.isActive('blockquote') ? 'primary' : 'default'">引用</n-button>
        </n-button-group>

        <n-divider vertical style="height: 24px;" />

        <n-button-group size="tiny">
          <n-button @click="editor.chain().focus().setTextAlign('left').run()" :type="editor.isActive({ textAlign: 'left' }) ? 'primary' : 'default'">左</n-button>
          <n-button @click="editor.chain().focus().setTextAlign('center').run()" :type="editor.isActive({ textAlign: 'center' }) ? 'primary' : 'default'">中</n-button>
          <n-button @click="editor.chain().focus().setTextAlign('right').run()" :type="editor.isActive({ textAlign: 'right' }) ? 'primary' : 'default'">右</n-button>
        </n-button-group>
      </div>

      <!-- 公众号白板画布：固定宽度白板 + 外阴影（周围保持白色，靠阴影区分），长图文纵向滚动 -->
      <div :class="{'show-frames': showFrames}" style="flex: 1; overflow-y: auto; background: #fff; border-radius: 8px; padding: 8px 0 16px;">
        <div :style="articleBg ? { background: articleBg } : { background: '#fff' }" style="width: 640px; max-width: 100%; margin: 0 auto; box-shadow: 0 4px 20px rgba(0,0,0,0.12); border-radius: 2px; padding: 24px 18px 80px;">
          <editor-content :editor="editor" style="min-height: 70vh;" />
        </div>
      </div>

        <!-- 底部工具栏 -->
      <div style="display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap; align-items: center;">
        <n-button @click="saveArticle" type="primary" size="small">💾 保存</n-button>
        <span v-if="autosavedAt" style="font-size:11px;color:#999;white-space:nowrap;" title="每 30 秒自动保存一次">⏱ {{ autosavedAt }}</span>
        <n-button @click="showAiWrite = true" size="small">🤖 AI 写文章</n-button>
        <n-button @click="showLinkImport = true" size="small">📥 链接导入</n-button>
        <n-button @click="showBgPicker = true" size="small" :type="articleBg ? 'primary' : 'default'">🎨 背景</n-button>
        <n-button @click="showFormatPanel = true" type="primary" size="small">📝 编辑</n-button>
        <n-button @click="showFindReplace = true" size="small">🔍 查找</n-button>
        <n-button @click="showSpecialChars = true" size="small">🔣 符号</n-button>
        <n-button @click="insertTable" size="small">📊 表格</n-button>
        <n-button @click="insertTaskList" size="small">☑ 待办</n-button>
        <n-popover trigger="click" placement="top">
          <template #trigger><n-button size="small">Aa 大小写</n-button></template>
          <n-button size="tiny" @click="convertCase('upper')" style="display:block;margin:2px 0;">大写</n-button>
          <n-button size="tiny" @click="convertCase('lower')" style="display:block;margin:2px 0;">小写</n-button>
          <n-button size="tiny" @click="convertCase('title')" style="display:block;margin:2px 0;">首字母大写</n-button>
        </n-popover>
        <n-button
          size="small"
          :type="formatPainterActive ? 'warning' : 'default'"
          @click="formatPainterActive ? (pasteFormat(),0) : copyFormat()"
          :title="formatPainterActive ? '点击目标文字粘贴格式' : '复制选中文字的格式'">
          🖌️ {{ formatPainterActive ? '粘贴格式' : '格式刷' }}
        </n-button>
        <n-button @click="previewHtml" size="small">👁️ 预览</n-button>
        <n-button @click="copyHtml" size="small">📋 复制 HTML</n-button>
        <n-button @click="exportHtml" secondary size="small">⬇️ 导出</n-button>
        <n-popconfirm @positive-click="deleteArticle">
          <template #trigger><n-button type="error" secondary size="small">🗑️ 删除</n-button></template>
          确定删除这篇文章？
        </n-popconfirm>
        <div style="flex:1;"></div>
        <n-button size="tiny" @click="exportOpLog" :title="`操作日志（${opLogCount} 条），导出 txt 文件`">📋 日志</n-button>
        <n-button
          size="tiny"
          :type="showFrames ? 'primary' : 'default'"
          @click="showFrames = !showFrames"
          :title="showFrames ? '隐藏组件框架' : '显示组件框架'">
          {{ showFrames ? '🔲 隐藏框架' : '🔲 显示框架' }}
        </n-button>
        <n-button size="tiny" @click="showWechatModal = true" type="warning">
          📩 导入公众号
        </n-button>
        <span style="font-size:11px;color:#999;white-space:nowrap;">{{ charCount }} 字</span>
      </div>
    </div>

    <!-- 右键菜单（积木操作已统一并入，浮动工具栏已移除） -->
    <ContextMenu :editor="editor" @openFormat="onOpenFormatPanel" @edit-image="openImageEditor" @paste-html="onPasteHtml" />

    <!-- 格式编辑面板 -->
    <FormatPanel :editor="editor" v-model:visible="showFormatPanel" @close="showFormatPanel = false" />

    <!-- 查找替换 -->
    <FindReplace :editor="editor" v-model:visible="showFindReplace" />

    <!-- 特殊符号 -->
    <SpecialChars :editor="editor" v-model:visible="showSpecialChars" />

    <!-- 右侧面板宽度拉伸手柄 -->
    <div class="layers-resizer" @mousedown.prevent="onRightResizerDown" title="拖动调整面板宽度"></div>

    <!-- 右侧面板：内容区 + 竖排分类标签（标签贴最右） -->
    <div :style="{ width: rightWidth + 'px', display: 'flex', borderLeft: '1px solid #eee' }">
      <!-- 内容区 -->
      <div style="flex:1;min-width:0;display:flex;flex-direction:column;">
        <div v-if="rightTab === 'blocks'" style="flex:1;overflow-y:auto;padding:8px;">
          <BlockToolbar @insert="onInsertBlock" />
        </div>
        <div v-else-if="rightTab === 'components'" style="flex:1;overflow-y:auto;">
          <LayoutPanel
            :tags="articleTags"
            :status="articleStatus"
            :template-name="templateLabel"
            @insert="onInsertComponent"
            @update:tags="articleTags = $event"
          />
        </div>
        <div v-else-if="rightTab === 'gallery'" style="flex:1;overflow-y:auto;padding:8px;">
          <GalleryPicker @insert="onGalleryInsert" @select="onGallerySelect" :columns="2" />
        </div>
        <div v-else-if="rightTab === 'compLib'" style="flex:1;overflow-y:auto;">
          <ComponentLibraryPanel @insert="onInsertLibraryComp" />
        </div>
        <div v-else class="rp-right" style="flex:1;overflow-y:auto;">
          <ColorPanel />
          <SizePanel />
          <!-- 文字格式（内嵌）：选中文字即可调字体/字号/颜色/对齐等 -->
          <FormatPanel :editor="editor" inline />
        </div>
      </div>
      <!-- 竖排标签栏（最右） -->
      <div style="width:46px;flex-shrink:0;display:flex;flex-direction:column;border-left:1px solid #eee;background:#fafafa;">
        <button class="rp-vtab" :class="{ active: rightTab === 'blocks' }" @click="switchRightTab('blocks')" title="积木块">🧱<span>积木</span></button>
        <button class="rp-vtab" :class="{ active: rightTab === 'components' }" @click="switchRightTab('components')" title="组件">📦<span>组件</span></button>
        <button class="rp-vtab" :class="{ active: rightTab === 'gallery' }" @click="switchRightTab('gallery')" title="图库">🖼️<span>图库</span></button>
        <button class="rp-vtab" :class="{ active: rightTab === 'compLib' }" @click="switchRightTab('compLib')" title="主题组件库">🧩<span>组件库</span></button>
        <button class="rp-vtab" :class="{ active: animStudioVisible }" @click="openAnimStudio" title="SVG 动画制作">🎬<span>SVG动画</span></button>
        <button class="rp-vtab" :class="{ active: rightTab === 'props' }" @click="switchRightTab('props')" title="属性">🎨<span>属性</span></button>
      </div>
    </div>
  </div>

  <!-- 文章背景弹窗（文章级背景：纯色/渐变，不增加嵌套层级；导出时注入微信兼容结构） -->
  <n-modal v-model:show="showBgPicker" title="🎨 文章背景" style="width: 420px;" preset="card">
    <div style="display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px;">
      <div v-for="p in bgPresets" :key="p.value" @click="applyBg(p.value)"
        style="width: 84px; height: 56px; border-radius: 8px; cursor: pointer; border: 2px solid #e0e0e0; display: flex; align-items: center; justify-content: center; font-size: 11px; color: #666; background: #fff; overflow: hidden;"
        :style="p.value ? { background: p.value, borderColor: articleBg === p.value ? '#1a73e8' : '#e0e0e0' } : { borderColor: articleBg === '' ? '#1a73e8' : '#e0e0e0' }">
        <span v-if="!p.value">无</span>
      </div>
    </div>
    <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 10px;">
      <span style="font-size: 12px; color: #999;">自定义颜色/渐变：</span>
      <n-color-picker v-model:value="bgCustom" :show-alpha="false" style="width: 180px;" />
    </div>
    <div style="display: flex; gap: 10px;">
      <n-button size="small" @click="applyBg(bgCustom)" type="primary">应用</n-button>
      <n-button size="small" @click="applyBg('')" secondary>清除背景</n-button>
    </div>
    <div style="font-size: 12px; color: #999; margin-top: 12px; line-height: 1.7;">
      文章背景铺在编辑区（所见即所得），导出/导入微信时自动转成正文容器背景，与微信原文效果一致。
    </div>
  </n-modal>

  <!-- 链接导入弹窗（公众号文章链接 → 内容匠解析 → 转积木） -->
  <n-modal v-model:show="showLinkImport" title="📥 从公众号链接导入" style="width: 540px;" preset="card">
    <n-form label-placement="top">
      <n-form-item label="公众号文章链接">
        <n-input v-model:value="linkImportUrl" placeholder="https://mp.weixin.qq.com/s/..." @keyup.enter="importFromLink" />
      </n-form-item>
      <div style="font-size: 12px; color: #999; line-height: 1.8;">
        通过内容匠解析公开文章，正文/图片自动提取；图片会下载到本地图库（防防盗链）。
        整体导入保持微信原始排版（100% 保真），内部文字/图片可选中编辑。
      </div>
    </n-form>
    <template #footer>
      <n-button @click="importFromLink" type="primary" :loading="linkImporting" style="width: 100%;">📥 导入</n-button>
    </template>
  </n-modal>

  <!-- AI 写作弹窗 -->
  <n-modal v-model:show="showAiWrite" title="🤖 AI 写文章" style="width: 560px;" preset="card">
    <n-form>
      <n-form-item label="主题">
        <n-input v-model:value="aiTopic" placeholder="如：校园运动会精彩回顾" />
      </n-form-item>
      <div style="display: flex; gap: 12px;">
        <n-form-item label="风格" style="flex: 1;">
          <n-select v-model:value="aiStyle" :options="styleOptions" />
        </n-form-item>
        <n-form-item label="语气" style="flex: 1;">
          <n-select v-model:value="aiTone" :options="toneOptions" />
        </n-form-item>
      </div>
      <n-form-item label="字数">{{ aiWordCount }} 字</n-form-item>
      <n-slider v-model:value="aiWordCount" :min="300" :max="2000" :step="100" />
      <n-form-item label="补充要点">
        <n-input v-model:value="aiKeyPoints" type="textarea" :rows="3" placeholder="可选" />
      </n-form-item>
    </n-form>
    <template #footer>
      <n-button @click="aiWrite" :loading="aiLoading" type="primary" style="width: 100%;">
        {{ aiLoading ? '生成中...' : '✨ 生成文章' }}
      </n-button>
    </template>
  </n-modal>

  <!-- 预览弹窗 -->
  <n-modal v-model:show="showPreview" title="👁️ 预览" style="width: 420px;" preset="card">
    <div v-html="previewContent" style="max-height: 70vh; overflow-y: auto;"></div>
  </n-modal>

  <!-- 封面图选择弹窗 -->
  <n-modal v-model:show="showCoverPicker" title="🖼️ 选择封面图" style="width: 480px;" preset="card">
    <GalleryPicker @select="onCoverSelected" />
  </n-modal>

  <!-- 图片编辑弹窗（MiniPaint，原地编辑 + 实时预览 + 应用到文章） -->
  <ImageEditModal v-model:visible="imageEditVisible" :img-url="imageEditSrc" @applied="onImageEdited" />

  <!-- SVG 动画工作台大面板 -->
  <AnimStudio v-model:visible="animStudioVisible" @applied="saveArticle" />

  <!-- 秀米式 SVG 画板工作台（保留备份） -->
  <!-- 积木式动画工作台 -->
  <ScratchStudio v-model:visible="scratchStudioVisible" @applied="saveArticle" />

  <!-- PPT 板工作台 -->
  <PptStudio v-model:visible="pptStudioVisible" @applied="saveArticle" />

  <!-- 导入公众号弹窗 -->
  <n-modal v-model:show="showWechatModal" title="📩 导入公众号草稿箱" style="width: 480px;" preset="card">
    <n-form label-placement="top">
      <n-form-item label="AppID（应用ID）">
        <n-input v-model:value="wxAppid" placeholder="公众号的 AppID" />
      </n-form-item>
      <n-form-item label="AppSecret（应用密钥）">
        <n-input v-model:value="wxSecret" type="password" show-password-on="click" placeholder="公众号的 AppSecret" />
      </n-form-item>
      <n-divider />
      <n-form-item label="摘要">
        <n-input v-model:value="wxDigest" type="textarea" :rows="2" placeholder="选填，默认取文章前120字" />
      </n-form-item>
      <div style="display:flex;gap:8px;">
        <n-checkbox v-model:checked="wxOpenComment">打开评论</n-checkbox>
        <n-checkbox v-model:checked="wxFansOnly" :disabled="!wxOpenComment">仅粉丝可评论</n-checkbox>
      </div>
    </n-form>
    <template #footer>
      <n-button @click="importToWechat" :loading="wxLoading" type="warning" style="width:100%;" :disabled="!wxAppid || !wxSecret || !currentId">
        {{ wxLoading ? '导入中...' : '📩 导入到公众号草稿箱' }}
      </n-button>
    </template>
  </n-modal>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount, watch, onErrorCaptured } from 'vue'
import { useMessage } from 'naive-ui'
import axios from 'axios'
import { useEditor, EditorContent } from '@tiptap/vue-3'
import StarterKit from '@tiptap/starter-kit'
import Underline from '@tiptap/extension-underline'
import TextAlign from '@tiptap/extension-text-align'
import Placeholder from '@tiptap/extension-placeholder'
import Link from '@tiptap/extension-link'
import ImageExtension from '@tiptap/extension-image'
import LayoutPanel from '../components/LayoutPanel.vue'
import ComponentLibraryPanel from '../components/ComponentLibraryPanel.vue'
import BlockToolbar from '../components/BlockToolbar.vue'
import ColorPanel from '../components/ColorPanel.vue'
import SizePanel from '../components/SizePanel.vue'
import AnimStudio from '../components/AnimStudio.vue'
import ScratchStudio from '../components/ScratchStudio.vue'
import PptStudio from '../components/PptStudio.vue'
import LayersPanel from '../components/LayersPanel.vue'
import GalleryPicker from '../components/GalleryPicker.vue'
import ImageEditModal from '../components/ImageEditModal.vue'
import FormatPanel from '../components/tiptap/FormatPanel.vue'
import ContextMenu from '../components/tiptap/ContextMenu.vue'
import FindReplace from '../components/tiptap/FindReplace.vue'
import SpecialChars from '../components/tiptap/SpecialChars.vue'
import { Section } from '../components/tiptap/Section.js'
import FontFamily from '@tiptap/extension-font-family'
import { TextStyle } from '@tiptap/extension-text-style'
import Subscript from '@tiptap/extension-subscript'
import Superscript from '@tiptap/extension-superscript'
import { Color } from '@tiptap/extension-color'
import Highlight from '@tiptap/extension-highlight'
import { Table } from '@tiptap/extension-table'
import { TableRow } from '@tiptap/extension-table-row'
import { TableCell } from '@tiptap/extension-table-cell'
import { TableHeader } from '@tiptap/extension-table-header'
import TaskList from '@tiptap/extension-task-list'
import TaskItem from '@tiptap/extension-task-item'
import Focus from '@tiptap/extension-focus'
import CharacterCount from '@tiptap/extension-character-count'
import { InlineStyle } from '../components/tiptap/StyleExtension.js'
import { registerShortcuts } from '../components/tiptap/KeyboardShortcuts.js'
import { parseSectionHtml, collectSectionTree, getByPath, rebuildSections, cleanupEmptyParagraphs, replaceImgSrcInHtml, serializeSectionData, domToSectionPath } from '../components/tiptap/sectionTree.js'
import { useEditorStore } from '../stores/editor'
import { log, load as loadLog, downloadLog, clearLog, setCurrentArticle, removeArticleLog } from '../utils/opLog.js'
import { isBlockEditing } from '../utils/inlineEdit.js'
import { getClipboardHtml, getExportHtml, formatArticleHtml } from '../utils/formatHtml.js'

const message = useMessage()
const editorStore = useEditorStore()
const showFrames = ref(false)

// ===== 图层面板宽度（可左右拉伸，持久化） =====
const layersWidth = ref(parseInt(localStorage.getItem('layersWidth') || '220', 10) || 220)
let resizeState = null
function onResizerDown(e) {
  e.preventDefault()
  resizeState = { startX: e.clientX, startW: layersWidth.value }
  document.body.style.cursor = 'col-resize'
  document.addEventListener('mousemove', onResizerMove)
  document.addEventListener('mouseup', onResizerUp)
}
function onResizerMove(e) {
  if (!resizeState) return
  layersWidth.value = Math.min(420, Math.max(160, resizeState.startW + (e.clientX - resizeState.startX)))
}
function onResizerUp() {
  resizeState = null
  document.body.style.cursor = ''
  document.removeEventListener('mousemove', onResizerMove)
  document.removeEventListener('mouseup', onResizerUp)
  try { localStorage.setItem('layersWidth', String(layersWidth.value)) } catch {}
}
// ===== 右侧面板宽度（可左右拉伸，持久化） =====
const rightWidth = ref(parseInt(localStorage.getItem('rightWidth') || '300', 10) || 300)
let rightResizeState = null
function onRightResizerDown(e) {
  e.preventDefault()
  rightResizeState = { startX: e.clientX, startW: rightWidth.value }
  document.body.style.cursor = 'col-resize'
  document.addEventListener('mousemove', onRightResizerMove)
  document.addEventListener('mouseup', onRightResizerUp)
}
function onRightResizerMove(e) {
  if (!rightResizeState) return
  // 向左拖（靠近编辑器）= 变宽
  rightWidth.value = Math.min(460, Math.max(220, rightResizeState.startW - (e.clientX - rightResizeState.startX)))
}
function onRightResizerUp() {
  rightResizeState = null
  document.body.style.cursor = ''
  document.removeEventListener('mousemove', onRightResizerMove)
  document.removeEventListener('mouseup', onRightResizerUp)
  try { localStorage.setItem('rightWidth', String(rightWidth.value)) } catch {}
}

// 顶层错误捕获：Vue 渲染错误不走 window.onerror（会被 Vue 内部吞掉），这里兜底记录，定位面板打不开/闪退
onErrorCaptured((err, instance, info) => {
  try {
    log('VUE_RENDER_ERROR', { err: String(err && err.stack || err), info: String(info) })
    console.error('[Editor:errorCaptured]', err, info)
  } catch {}
  return false
})

// SVG 动画工作台大面板
const animStudioVisible = ref(false)
// 积木式动画工作台
const scratchStudioVisible = ref(false)
const pptStudioVisible = ref(false)

// 动画画板积木：点击"SVG 动画"时新建，动画在这块画板上制作（独立积木，与其他内容分开）
// 自带 data-anim scene 标记：创建即 scene 积木（工作台能识别、空白时显示提示）
const ANIM_BOARD_HTML = `<section data-anim="{&quot;type&quot;:&quot;scene&quot;,&quot;layers&quot;:[]}" style="margin:12px 0;padding:48px 20px;background:#f7f9fc;border:2px dashed #1a73e8;border-radius:12px;text-align:center;color:#1a73e8;font-size:15px;min-height:200px;">
  🎬 动画画板<br>
  <span style="font-size:11px;color:#999;line-height:1.8;">双击此处编辑内容（文字/图片）· 用右侧「SVG 动画」工作台制作动画</span>
</section>`

// 积木式 SVG 画板积木（Scratch：图层=角色，各自积木脚本；宽度自适应公众号正文，比例由 aspect-ratio 保持）
const SVG_BOARD_HTML = `<section data-anim="{&quot;type&quot;:&quot;scratchboard&quot;,&quot;layers&quot;:[]}" style="position:relative;width:100%;max-width:640px;aspect-ratio:640/360;overflow:hidden;background:#ffffff;border-radius:8px;border:1px dashed #1a73e8;">
  🧱 积木动画画板（打开工作台添加角色/搭积木）
</section>`

function openAnimStudio() {
  const ed = editor.value
  if (!ed) return
  // 当前选中的积木已是动画画板（scratchboard/scene/svgboard）→ 直接打开编辑它，不新建
  const dom = editorStore.activeSectionDom
  if (dom && document.body.contains(dom)) {
    try {
      const dp = domToSectionPath(ed, dom)
      if (dp) {
        const tree = collectSectionTree(ed)
        const node = getByPath(tree, dp.path)
        if (node && node.anim && ['scratchboard', 'scene', 'svgboard'].includes(node.anim.type)) {
          scratchStudioVisible.value = true
          log('SCRATCH_OPEN_EXISTING', { path: dp.path.join('.') })
          return
        }
      }
    } catch {}
  }
  // 未选中画板 → 新建画板积木并打开工作台
  const res = insertSectionNode(SVG_BOARD_HTML, '积木画板')
  let pos = null
  if (res && typeof res === 'object' && typeof res.pos === 'number') pos = res.pos
  if (pos !== null && ed.view) {
    editorStore.activeSectionPos = pos
    editorStore.activeSectionPath = null
    let el = null
    try {
      const dom = ed.view.nodeDOM(pos)
      el = dom && dom.tagName === 'SECTION' ? dom : (dom ? dom.closest?.('section') : null)
    } catch {}
    if (!el) {
      try {
        const tree = collectSectionTree(ed)
        const item = tree.find(t => t.pos === pos)
        if (item) {
          const d = ed.view.nodeDOM(item.pos)
          el = d && d.tagName === 'SECTION' ? d : (d ? d.closest?.('section') : null)
        }
      } catch {}
    }
    if (el) editorStore.activeSectionDom = el
    log('SCRATCH_CREATE', { pos, found: !!el })
  }
  scratchStudioVisible.value = true
  // 诊断：确认面板是否真的渲染出来（Vue 渲染错误不走 window.onerror，这里兜底记录）
  try {
    nextTick(() => {
      const panel = document.querySelector('.ss')
      log('SCRATCH_PANEL_CHECK', { visible: scratchStudioVisible.value, hasPanel: !!panel })
    })
  } catch {}
}

// 右侧面板标签页：组件 / 图库（图库并入右侧，点图换图时自动跳到图库页）
const rightTab = ref('components')
// 积木进入内部文字编辑 → 右侧面板自动切到「属性」（字体/对齐等直接可用）
watch(() => editorStore.blockEditing, (v) => {
  if (v) rightTab.value = 'props'
})
function switchRightTab(tab) {
  rightTab.value = tab
  if (tab !== 'gallery') {
    pendingImagePath = null
    pendingImageIndex = 0
  }
}
function openGalleryTab() {
  rightTab.value = 'gallery'
}
const showFormatPanel = ref(false)
const showFindReplace = ref(false)
const showSpecialChars = ref(false)
const charCount = ref(0)
const wordCount = ref(0)

// 格式刷
const formatPainterActive = ref(false)
let painterMarks = null

function onOpenFormatPanel() {
  showFormatPanel.value = true
}

/**
 * 编辑器内鼠标松开时检测是否点击了 section
 */
function onEditorMouseUp(event) {
  // 从 DOM 往上找 section 标签
  let el = event.target
  while (el && el !== document.body) {
    if (el.tagName === 'SECTION') {
      editorStore.activeSectionDom = el
      return
    }
    el = el.parentElement
  }
  
  // 调试：检查 ProseMirror 中是否有任何 section
  const pmDom = document.querySelector('.ProseMirror')
  if (pmDom) {
    const sections = pmDom.querySelectorAll('section')
    if (sections.length > 0) {
      // 有 section 但点击没命中，可能是点击到了 section 外部
      // 检查点击目标是否在 ProseMirror 内
      let checkEl = event.target
      while (checkEl && checkEl !== document.body) {
        if (checkEl.classList && checkEl.classList.contains('ProseMirror')) {
          // 在编辑器内但没点到 section
          editorStore.activeSectionDom = null
          editorStore.activeSectionPos = null
          return
        }
        checkEl = checkEl.parentElement
      }
    } else {
      // 没有 section - 通知用户
      console.warn('No section elements found in editor')
    }
  }
  
  editorStore.activeSectionDom = null
  editorStore.activeSectionPos = null
}

// 格式刷：复制当前选中文字的 marks
function copyFormat() {
  if (!editor.value) return
  const { from, to } = editor.value.state.selection
  if (from === to) { message.warning('请先选中文字'); return }
  const slice = editor.value.state.doc.slice(from, to)
  painterMarks = slice.content.firstChild?.marks || []
  formatPainterActive.value = true
  message.success('🖌️ 格式已复制，选中目标文字后点击文字即可粘贴格式')
}

function pasteFormat() {
  if (!editor.value || !painterMarks || !formatPainterActive.value) return
  const { from, to } = editor.value.state.selection
  if (from === to) return
  const tr = editor.value.state.tr
  painterMarks.forEach(mark => {
    tr.addMark(from, to, mark)
  })
  editor.value.view.dispatch(tr)
  formatPainterActive.value = false
  painterMarks = null
  message.success('✅ 格式已应用')
}

// 大小写转换
function convertCase(type) {
  if (!editor.value) return
  const { from, to } = editor.value.state.selection
  if (from === to) { message.warning('请先选中文字'); return }
  const text = editor.value.state.doc.textBetween(from, to)
  let result
  switch(type) {
    case 'upper': result = text.toUpperCase(); break
    case 'lower': result = text.toLowerCase(); break
    case 'title': result = text.replace(/\b\w/g, c => c.toUpperCase()); break
    default: return
  }
  editor.value.chain().focus().deleteRange({ from, to }).insertContent(result).run()
}

// 插入表格
function insertTable() {
  if (!editor.value) return
  editor.value.chain().focus().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run()
}

// 插入待办清单
function insertTaskList() {
  if (!editor.value) return
  editor.value.chain().focus().toggleTaskList().run()
}

// 字数统计
function updateCharCount(ed) {
  if (!ed || ed.isDestroyed) { charCount.value = 0; wordCount.value = 0; return }
  const text = ed.state.doc.textContent
  charCount.value = text.length
  wordCount.value = text.trim() ? text.trim().split(/\s+/).length : 0
}

// PS 式隐藏检测：固定高度积木内容超出框高 → 整体隐藏
// 同步 remove→测量→re-add（同一 JS tick 内，无闪烁）；onUpdate/定时器调用
function syncFitHide() {
  const ed = editor.value
  const root = ed && ed.view && ed.view.dom ? ed.view.dom : null
  if (!root) return
  const els = root.querySelectorAll('section[data-box]')
  if (!els.length) return
  els.forEach((el) => {
    let box = null
    try { box = JSON.parse(el.getAttribute('data-box') || 'null') } catch {}
    el.classList.remove('sg-fit-hide')
    if (box && box.h) {
      if (el.scrollHeight > el.clientHeight + 1) el.classList.add('sg-fit-hide')
    }
  })
}

// 文章数据
const articles = ref([])
// 列表分流：正常文章 / 废稿（回收站）
const normalArticles = computed(() => articles.value.filter(a => a.status !== 'trash'))
const trashArticles = computed(() => articles.value.filter(a => a.status === 'trash'))
const currentId = ref(null)
const articleTitle = ref('')
const articleSubtitle = ref('')
const articleAuthor = ref('')
const articleCoverId = ref(null)
const articleCoverUrl = ref('')
// 文章整体背景（CSS background：纯色/渐变）——文章级设置，不增加嵌套层级
const articleBg = ref('')

const articleStatus = ref('draft')
const selectedTemplate = ref(1)
const articleTags = ref([])

// 选中蓝框 overlay 生命周期引用（onCreate 创建，onBeforeUnmount 清理，防幽灵选中）
let overlayEl = null
let overlayHost = null // 蓝框宿主（编辑器滚动容器）
let overlayTimer = null
let onWinScroll = null
let onWinResize = null

// Tiptap 编辑器
const editor = useEditor({
  content: '',
  extensions: [
    StarterKit.configure({
      heading: { levels: [1, 2, 3] },
      link: false,
      underline: false,
    }),
    Underline,
    TextAlign.configure({ types: ['heading', 'paragraph'] }),
    Placeholder.configure({ placeholder: '开始写文章...' }),
    Link,
    ImageExtension,
    Section,
    TextStyle.configure(),
    Color,
    FontFamily,
    Subscript,
    Superscript,
    Highlight.configure({ multicolor: true }),
    InlineStyle,
    Table.configure({ resizable: true }),
    TableRow,
    TableCell,
    TableHeader,
    TaskList,
    TaskItem.configure({ nested: true }),
    Focus.configure({ className: 'has-focus', mode: 'all' }),
    CharacterCount,
  ],

  editorProps: {
    // 粘贴内容顶层是 <section>（从本编辑器复制的积木）→ 拦截并走积木插入，重建完整积木；
    // 否则 PM 默认把剪贴板 text/plain 当纯文本处理，会出现一堆 <section> 代码
    handlePaste(view, event) {
      const html = event.clipboardData && event.clipboardData.getData('text/html')
      if (html) {
        const wrap = document.createElement('div')
        wrap.innerHTML = html
        if (wrap.querySelector(':scope > section')) {
          event.preventDefault()
          insertSectionNode(html, 'Paste')
          saveArticle()
          log('PASTE_SECTION', { len: html.length })
          return true
        }
      }
      // 内部剪贴板兜底：本编辑器剪切/复制的积木（系统剪贴板不可用/被覆盖时仍能粘贴）
      const cb = editorStore.getClipboardBlock()
      if (cb) {
        event.preventDefault()
        insertSectionNode(serializeSectionData(cb), 'Paste')
        saveArticle()
        log('PASTE_INTERNAL_CLIPBOARD', {})
        return true
      }
      return false
    },
  },

  onCreate: ({ editor }) => {
    editorStore.setEditor(editor)
    updateCharCount(editor)
    // 用户文本输入事务 → 标记最近操作=文本（Ctrl+Z 走 Tiptap history；积木操作由 pushUndo 标记 block）
    editor.on('transaction', () => editorStore.markTextOp())
    
    // 创建一个覆盖层，用于显示选中的 section
    // 先清理历史残留的幽灵覆盖层（旧版本切页未清理，避免叠加）
    document.querySelectorAll('#section-overlay').forEach(el => el.remove())
    const overlay = document.createElement('div')
    overlayEl = overlay
    overlay.id = 'section-overlay'
    overlay.style.cssText = 'position:absolute;pointer-events:none;z-index:9996;border:2px solid #1a73e8;border-radius:6px;display:none;'
    // 加左侧蓝色竖条 + 右上角标签
    overlay.innerHTML = '<div style="position:absolute;left:-1px;top:-1px;bottom:-1px;width:3px;background:#1a73e8;border-radius:3px 0 0 3px;"></div><div style="position:absolute;top:-18px;right:4px;font-size:10px;color:#fff;background:#1a73e8;padding:1px 6px;border-radius:4px;line-height:16px;white-space:nowrap;">已选中</div>'
    // 蓝框放进编辑器滚动容器内（absolute 相对容器 → 不穿透工具栏/面板，随内容滚动；长图也不浮在界面上）
    let scrollHost = null
    let hostEl = editor.view.dom
    while (hostEl && hostEl !== document.body) {
      const cs = window.getComputedStyle(hostEl)
      if (cs.overflowY === 'auto' || cs.overflowY === 'scroll') { scrollHost = hostEl; break }
      hostEl = hostEl.parentElement
    }
    if (!scrollHost) scrollHost = document.body
    if (scrollHost !== document.body) scrollHost.style.position = 'relative'
    overlayHost = scrollHost
    scrollHost.appendChild(overlay)
    
    // 找到 section 并选中（使用 fixed 定位，相对于视口）
    function selectSection(sectionEl) {
      if (!sectionEl || !sectionEl.getBoundingClientRect) return
      const rect = sectionEl.getBoundingClientRect()
      if (rect.width === 0 || rect.height === 0) return
      
      // 一次设置所有样式，避免被其他 CSS 覆盖
      // z-index 9996：低于右键菜单(9997/9998)，菜单打开时蓝框保持可见但被菜单盖住（不穿透）
      overlay.setAttribute('style',
        'position:fixed;pointer-events:none;z-index:9996;' +
        'border:2px solid #1a73e8;border-radius:6px;' +
        'display:block;' +
        'top:' + (rect.top - 2) + 'px;' +
        'left:' + (rect.left - 2) + 'px;' +
        'width:' + (rect.width + 4) + 'px;' +
        'height:' + (rect.height + 4) + 'px;'
      )
      
      // 同步选中态：以蓝框元素为准反推路径（嵌套 data-sg-path + 顶层 pos，双兑底），
      // 蓝框=路径=删除对象三者一致（否则嵌套积木（如左栏）会被解析成顶层 pos → 快捷键删整个布局）
      const domPath = domToSectionPath(editor, sectionEl)
      if (domPath) {
        editorStore.activeSectionPath = domPath.path.length > 1 ? domPath.path : null
        editorStore.activeSectionPos = domPath.topPos
        editorStore.activeSectionDom = sectionEl
        return
      }
      // 兜底失败：保留现有选中路径（不清空），只更新蓝框
      editorStore.activeSectionDom = sectionEl
    }
    
    // 注册快捷键
    registerShortcuts(editor, editorStore)
    
    // 从坐标找 section（DOM + posAtCoords 双保险）
    function findSectionFromEvent(e) {
      // 方法1：DOM 遍历 — 最内层第一个（所见即所得：点到哪层选哪层）
      // 跳过 rect=0 的 section（SVG foreignObject 内嵌 HTML 无法定位蓝框；向上找真实积木）
      let el = e.target
      while (el && el !== document.body) {
        if (el.tagName === 'SECTION') {
          const r = el.getBoundingClientRect()
          if (r.width > 0 && r.height > 0) return el
        }
        el = el.parentElement
      }
      // 方法2：posAtCoords — 阴影/边框区域
      try {
        const coords = editor.view.posAtCoords({ left: e.clientX, top: e.clientY })
        if (coords && coords.pos !== null) {
          const resolved = editor.state.doc.resolve(coords.pos)
          let bestPos = null, bestDepth = -1
          for (let d = resolved.depth; d > 0; d--) {
            if (resolved.node(d).type.name === 'section' && d > bestDepth) {
              bestDepth = d
              bestPos = resolved.before(d)
            }
          }
          if (bestPos !== null) {
            const dom = editor.view.nodeDOM(bestPos)
            if (dom) return dom.tagName === 'SECTION' ? dom : dom.closest?.('section')
          }
        }
      } catch {}
      return null
    }
    
    // 滚动时更新覆盖层位置（容器内 absolute：坐标随内容滚动重算；弹窗打开时保持隐藏）
    let overlayRAF = null
    function updateOverlayOnScroll() {
      // 弹窗打开时保持隐藏（滚动事件可能由弹窗内的滚动冒泡触发，会把蓝框重新画出来）
      if (anyModalOpen.value) { overlay.style.display = 'none'; return }
      const domEl = editorStore.activeSectionDom
      if (!domEl || !document.body.contains(domEl)) { overlay.style.display = 'none'; return }
      if (overlayRAF) cancelAnimationFrame(overlayRAF)
      overlayRAF = requestAnimationFrame(() => {
        overlayRAF = null
        const rect = domEl.getBoundingClientRect()
        const host = overlayHost && overlayHost !== document.body ? overlayHost : null
        let left = rect.left - 2
        let top = rect.top - 2
        if (host) {
          const crect = host.getBoundingClientRect()
          left = rect.left - crect.left + host.scrollLeft - 2
          top = rect.top - crect.top + host.scrollTop - 2
        }
        overlay.setAttribute('style',
          'position:absolute;pointer-events:none;z-index:9996;' +
          'border:2px solid #1a73e8;border-radius:6px;' +
          'display:block;' +
          'top:' + top + 'px;' +
          'left:' + left + 'px;' +
          'width:' + (rect.width + 4) + 'px;' +
          'height:' + (rect.height + 4) + 'px;'
        )
      })
    }
    
    onWinScroll = updateOverlayOnScroll
    onWinResize = updateOverlayOnScroll
    window.addEventListener('scroll', onWinScroll, true)
    window.addEventListener('resize', onWinResize)
    // mouseup + click 双响应
    let lastClickTime = 0
    function onSectionPointer(e) {
      const now = Date.now()
      if (now - lastClickTime < 50) return  // 防重复
      lastClickTime = now

      // 积木内部编辑态（黑盒 .sg-edit）：点击可以切换选中对象，但必须精确命中嵌套层
      // （编辑框内容带 data-sg-path，domToSectionPath 可解析）；命中顶层 wrapper/空白时不重选
      // （防止编辑态点空白把选中兑底成顶层 → 之后调尺寸作用顶层 → 整个布局缩小）
      const section = findSectionFromEvent(e)
      if (section) {
        if (isBlockEditing()) {
          const rel = section.getAttribute && section.getAttribute('data-sg-path')
          if (!rel) return
        }
        selectSection(section)
      } else {
        overlay.style.display = 'none'
        editorStore.activeSectionDom = null
        editorStore.activeSectionPos = null
        editorStore.activeSectionPath = null  // 点击空白也清除嵌套选中
      }
    }
    
    editor.view.dom.addEventListener('mouseup', onSectionPointer, true)
    editor.view.dom.addEventListener('click', onSectionPointer, true)
    // 图片占位图/图片：双击 → 跳图库选图替换（capture 先于 NodeView 的 dblclick 编辑模式）
    editor.view.dom.addEventListener('dblclick', onImageSlotDblClick, true)
    // 双击动画画板积木（scratchboard/scene/svgboard）→ 直接打开工作台（不进编辑模式）
    editor.view.dom.addEventListener('dblclick', onBoardDblClick, true)

    // 定时刷新覆盖层位置（200ms）
    overlayTimer = setInterval(() => {
      syncFitHide()
      // 弹窗打开时保持蓝框隐藏（否则定时器会把它重新显示出来盖住弹窗）
      if (anyModalOpen.value) { overlay.style.display = 'none'; return }
      // 编辑态：编辑框内容带 data-sg-path（enterEdit 用 serializeSectionDataWithPath），
      // 蓝框按嵌套路径直接定位（框左栏就一直是左栏，不跳变）；onSectionPointer 已跳过编辑态点击重选
      const domEl = editorStore.activeSectionDom
      if (!domEl) { overlay.style.display = 'none'; return }
      
      if (!document.body.contains(domEl)) {
        const pos = editorStore.activeSectionPos
        if (pos !== null && pos !== undefined && editor.view) {
          // 优先按嵌套路径找回：调整尺寸时 v-html 重渲染会替换嵌套元素，
          // 必须回到原来的嵌套块，不能退化成整个顶层布局
          const path = editorStore.activeSectionPath
          if (path && path.length > 1) {
            try {
              const topDom = editor.view.nodeDOM(pos)
              const base = topDom && topDom.tagName === 'SECTION' ? topDom : (topDom ? topDom.closest?.('section') : null)
              const rel = path.slice(1).join('.')
              const nestedEl = base && base.querySelector ? base.querySelector(`[data-sg-path="${rel}"]`) : null
              if (nestedEl) {
                editorStore.activeSectionDom = nestedEl
                updateOverlay(nestedEl)
                return
              }
            } catch {}
          }
          // 兜底：按顶层 pos 找回
          try {
            const dom = editor.view.nodeDOM(pos)
            if (dom) {
              let newEl = dom.tagName === 'SECTION' ? dom : dom.closest?.('section')
              if (newEl) { editorStore.activeSectionDom = newEl; updateOverlay(newEl); return }
            }
          } catch {}
        }
        editorStore.activeSectionDom = null
        editorStore.activeSectionPos = null
        overlay.style.display = 'none'
        return
      }
      updateOverlay(domEl)
    }, 200)
    
    function updateOverlay(sectionEl) {
      if (!sectionEl) { overlay.style.display = 'none'; return }
      const rect = sectionEl.getBoundingClientRect()
      if (rect.width === 0 || rect.height === 0) return
      // 蓝框在滚动容器内（absolute）：坐标 = 元素视口位置 - 容器视口位置 + 滚动偏移
      const host = overlayHost && overlayHost !== document.body ? overlayHost : null
      let left = rect.left - 2
      let top = rect.top - 2
      if (host) {
        const crect = host.getBoundingClientRect()
        left = rect.left - crect.left + host.scrollLeft - 2
        top = rect.top - crect.top + host.scrollTop - 2
      }
      overlay.setAttribute('style',
        'position:absolute;pointer-events:none;z-index:9996;' +
        'border:2px solid #1a73e8;border-radius:6px;' +
        'display:block;' +
        'top:' + top + 'px;' +
        'left:' + left + 'px;' +
        'width:' + (rect.width + 4) + 'px;' +
        'height:' + (rect.height + 4) + 'px;'
      )
    }
    
    // 监听 scroll/resize（由 onWinScroll/onWinResize 统一处理并清理；这里不再重复注册匿名监听）
  },
  onUpdate: ({ editor }) => {
    updateCharCount(editor)
    syncFitHide()
  },
})

// 组件插入
// 积木工具栏插入（组件统一作为原子积木节点插入，内部 HTML 不经过 PM 解析）
function insertSectionNode(html, srcLabel = '') {
  const ed = editor.value
  if (!ed) return null
  // 积木插入前记录撤销快照（编辑态内文本插入除外）
  const ae0 = document.activeElement
  if (!(ae0 && ae0.closest && ae0.closest('.sg-edit'))) {
    editorStore.pushUndo()
  }
  const data = parseSectionHtml(html)

  // Word 式：正在编辑积木内容（双击进入的 .sg-edit）→ HTML 直接插到光标处，进积木内容
  // （积木内部是 atom 黑盒，PM 管不到，只能在 contenteditable 里 DOM 插入，失焦保存时自动解析）
  const ae = document.activeElement
  if (ae && ae.closest && ae.closest('.sg-edit')) {
    if (insertHtmlAtCaret(html)) {
      log('INSERT_INTO_EDIT', { comp: srcLabel, len: html.length })
      return data || null
    }
  }

  if (!data) {
    // 模板不是 section 包裹：退化为普通 HTML 插入
    ed.chain().focus().insertContent(html).run()
    return null
  }

  // 选中了嵌套积木（如两栏布局的左栏/右栏）→ 组件直接插入该积木内部
  // 满足“往左栏/右栏里插内容”的需求（PM 光标进不了 atom 积木内部，只能走树插入）
  const path = editorStore.getActivePath()
  if (path && path.length > 1) {
    const tree = collectSectionTree(ed)
    const target = getByPath(tree, path)
    if (target) {
      if (!Array.isArray(target.children)) target.children = []
      target.children.push({ style: data.style, html: data.html, children: data.children })
      rebuildSections(ed, tree)
      log('INSERT_INTO_BLOCK', { comp: srcLabel, into: path.join('.') })
      return data
    }
  }

  const node = ed.state.schema.nodes.section.create({
    style: data.style,
    html: data.html,
    children: JSON.stringify(data.children),
    anim: data.anim ? JSON.stringify(data.anim) : null,
  })
  // 顶层插入：若当前选中了某个积木（NodeSelection），插入到它后面，而不是替换它
  const sel = ed.state.selection
  if (sel && sel.node && sel.node.type && typeof sel.from === 'number') {
    const after = sel.from + sel.node.nodeSize
    ed.chain().focus().insertContentAt(after, node).run()
    cleanupEmptyParagraphs(ed)
    return { node, pos: after }
  } else {
    const from = ed.state.selection.from
    ed.chain().focus().insertContent(node).run()
    cleanupEmptyParagraphs(ed)
    return { node, pos: from }
  }
}

// 积木工具栏插入
function onInsertBlock(btn) {
  if (!editor.value) return
  insertSectionNode(btn.html, btn.label)
  saveArticle()
  log('INSERT_BLOCK', btn.label)
  message.success(`已插入「${btn.label}」`)
}

function onInsertComponent(comp) {
  if (!editor.value) return
  insertSectionNode(comp.html, comp.name)
  saveArticle()
  log('INSERT_COMPONENT', comp.name)
  message.success(`已插入「${comp.name}」`)
}

// 主题组件库插入（资源库主题组件，点一下直接插到当前文章）
function onInsertLibraryComp(comp) {
  if (!editor.value) return
  insertSectionNode(comp.html, comp.name)
  saveArticle()
  log('INSERT_LIBRARY_COMP', { name: comp.name, len: comp.html.length })
  message.success(`已插入「${comp.name}」`)
}

// 获取当前 HTML 内容
function getHtml() {
  return editor.value ? editor.value.getHTML() : ''
}

function setHtml(html) {
  if (editor.value) {
    editor.value.commands.setContent(html || '')
  }
}

// ====== 模板 ======
const templateLabel = computed(() => {
  const t = templateOptions.find(o => o.value === selectedTemplate.value)
  return t ? t.label : '简洁通知'
})

const templateOptions = [
  { label: '简洁通知', value: 1 },
  { label: '活动宣传', value: 2 },
  { label: '节日问候', value: 3 },
]
const styleOptions = [
  { label: '通知公告', value: '通知公告' },
  { label: '活动宣传', value: '活动宣传' },
  { label: '节日问候', value: '节日问候' },
  { label: '新闻报道', value: '新闻报道' },
  { label: '教育科普', value: '教育科普' },
]
const toneOptions = [
  { label: '正式', value: '正式' },
  { label: '亲切', value: '亲切' },
  { label: '活泼', value: '活泼' },
  { label: '感人', value: '感人' },
]

// AI 写作
const showLinkImport = ref(false)
// 文章背景设置
const showBgPicker = ref(false)
const bgCustom = ref('#faf0e6')
const bgPresets = [
  { name: '无', value: '' },
  { name: '浅黄', value: '#faf0e6' },
  { name: '米白', value: '#fdf6e3' },
  { name: '浅蓝', value: '#e8f0fe' },
  { name: '浅粉', value: '#fce4ec' },
  { name: '浅绿', value: '#e8f5e9' },
  { name: '渐变-晨曦', value: 'linear-gradient(180deg, #fff7e6 0%, #ffe0b2 100%)' },
  { name: '渐变-雾蓝', value: 'linear-gradient(180deg, #e3f2fd 0%, #bbdefb 100%)' },
  { name: '渐变-粉黛', value: 'linear-gradient(180deg, #fce4ec 0%, #f8bbd0 100%)' },
]
function applyBg(v) {
  articleBg.value = v || ''
  saveArticle()
  message.success('背景已应用')
}
const linkImportUrl = ref('')
const linkImporting = ref(false)
// 链接导入：内容匠解析公众号文章 → 递归转嵌套积木插入
// 微信文章是“巨型 div + 数百层 section 嵌套”排版，必须递归转换：
//  1) 顶层容器一律剥壳（文章根 div#js_content 不保留）
//  2) 无布局样式的纯包装 div/section 剥壳（装饰壳不产生积木）
//  3) 有布局样式（背景/边框/宽高/flex）的容器 → 积木容器，子元素递归成嵌套积木
//  4) 叶子（段落/标题/图片/列表/表格等）→ 独立积木（内部结构整块保留）
const IMPORT_DEPTH_LIMIT = 5
function importHasLayoutStyle(el) {
  const s = (el.getAttribute('style') || '').toLowerCase()
  return /background|border|padding|margin|width|height|display|flex|grid|position|box-shadow|border-radius|overflow|columns|column-count/.test(s)
}
function importShouldPeel(node) {
  const kids = [...node.children]
  const style = (node.getAttribute('style') || '').toLowerCase()
  // 巨型内容容器（≥15 直接子元素 = 正文容器，装整篇内容）→ 剥壳（内容散开，内部定位容器仍保留）
  if (kids.length >= 15) return true
  // 无布局样式 → 纯文字样式壳，剥壳（text-align/font-size 等样式跟随内容）
  if (!importHasLayoutStyle(node)) return true
  // 强定位（grid/flex 结构、absolute、比例、百分比间距、grid 布局）→ 保留（拆了错位）
  if (/display:\s*(grid|flex)|position\s*:|aspect-ratio|grid-|margin[^:]*%|padding[^:]*%/.test(style)) return false
  // 非全宽百分比 width（图片宽度体系，如 50%/30%）→ 保留
  if (/width\s*:\s*\d{1,3}(\.\d+)?%/.test(style) && !/width\s*:\s*100%/.test(style)) return false
  // 弱定位（width:100%/max-width/inline-block/px 间距）→ 继续判定：独立积木上仍有效（100% 相对父容器）
  // 纯骨架容器（子元素全是 div/section）→ 剥壳（正文骨架等）
  if (kids.length && kids.every(c => c.tagName === 'SECTION' || c.tagName === 'DIV')) return true
  // 单内容壳（1 个块级内容/图片，弱定位）→ 剥壳，样式合并进内容积木
  if (kids.length === 1 && /^(P|H[1-6]|UL|OL|TABLE|BLOCKQUOTE|FIGURE|PRE|IMG)$/.test(kids[0].tagName)) return true
  // 其他（背景卡片/多内容容器/图文组合）→ 保留嵌套（保真优先）
  return false
}
// 剥壳链样式净化：过滤容器背景/边框/翻转（剥壳=丢弃容器视觉，防正文背景/翻转泄漏到内容积木）
// + 过滤百分比 margin/padding（微信容器内精确占位技巧，独立积木上会错位/巨大空隙）
// 用 split/join 逐段过滤（正则 (^|;) 全局匹配对连续 margin 声明会漏，改用分段最可靠）
function importCleanShellStyle(s) {
  return (s || '').split(';').map(seg => {
    const t = seg.trim()
    if (/^(background|border|transform|-webkit-transform|-moz-transform|-o-transform)\b/.test(t)) return ''
    if (/^(margin|padding)\b/.test(t) && /%/.test(t)) return ''
    return seg
  }).join(';')
}
// 内容标签（img/p 等）style 净化：只清百分比 margin/padding（微信精确占位技巧，独立积木上错位）
function importCleanContentStyle(s) {
  return (s || '').split(';').map(seg => {
    const t = seg.trim()
    return (/^(margin|padding)\b/.test(t) && /%/.test(t)) ? '' : seg
  }).join(';')
}
function importEscAttr(s) { return (s || '').replace(/"/g, '&quot;') }
// 返回【数组】——每个元素 = 一个独立积木的 section HTML（剥壳时子内容展开成多个）
function importNodeToHtml(node, depth, isRoot, inheritStyle, inContainer) {
  if (!node || node.nodeType !== 1) return []
  const tag = node.tagName.toLowerCase()
  // 1) 剥壳：根容器（isRoot）或无布局样式/纯骨架容器 → 子内容展开，深度不变；剥壳链样式向下继承
  if ((tag === 'div' || tag === 'section') && (isRoot || importShouldPeel(node))) {
    let out = []
    const merged = inheritStyle
      ? inheritStyle + ';' + importCleanShellStyle(node.getAttribute('style'))
      : importCleanShellStyle(node.getAttribute('style'))
    for (const c of Array.from(node.childNodes)) {
      if (c.nodeType === 1) out = out.concat(importNodeToHtml(c, depth, false, merged, false))
      else if (c.nodeType === 3 && c.textContent.trim()) out.push(c.textContent.trim())
    }
    return out
  }
  // 2) 内容积木：非 div/section 一律整块（p/h/ul/li/table/img/svg…内部结构保留）
  //    剥壳链叶子（inContainer=false）：加默认间距 + 继承壳样式
  //    容器内叶子（inContainer=true）：保留原样式（不加 margin——容器内是微信定位上下文，加 margin 会跑偏）
  if (tag !== 'div' && tag !== 'section') {
    let t = node.outerHTML.trim()
    if (!t) return []
    // 清掉内容标签里的百分比 margin/padding（微信精确占位技巧，独立积木无上下文会错位）
    t = t.replace(/style="([^"]*)"/g, (m, s) => 'style="' + importCleanContentStyle(s) + '"')
    const style = inContainer
      ? (node.getAttribute('style') || '')
      : (inheritStyle ? `margin:6px 0;${inheritStyle}` : 'margin:6px 0;')
    return [`<section style="${importEscAttr(style)}">${t}</section>`]
  }
  // 3) 深度保护：太深的结构剩余原样并入（样式净化，防 % margin 错位），避免嵌套过深难操作
  if (depth >= IMPORT_DEPTH_LIMIT) {
    return [`<section style="${importEscAttr(importCleanShellStyle(node.getAttribute('style')))}">${node.innerHTML}</section>`]
  }
  // 4) 强定位容器 → 保留为【容器积木】：内部递归子积木（不加默认 margin，保原布局）
  //    容器 style 原样保留（% margin 在正文流相对宽度一致）；容器内是微信定位上下文，子元素原样
  let inner = ''
  for (const c of Array.from(node.childNodes)) {
    if (c.nodeType === 1) inner += importNodeToHtml(c, depth + 1, false, '', true).join('')
    else if (c.nodeType === 3 && c.textContent.trim()) inner += c.textContent
  }
  const selfStyle = node.getAttribute('style') || ''
  return [`<section style="${importEscAttr(selfStyle)}">${inner}</section>`]
}
async function importFromLink() {
  const url = linkImportUrl.value.trim()
  if (!url) { message.warning('请输入公众号文章链接'); return }
  linkImporting.value = true
  try {
    const r = await axios.post('/api/contentcraft/import', { url })
    const { title, html, images, background } = r.data
    if (!currentId.value) await newArticle()
    if (title) articleTitle.value = title
    // 导入文章背景（微信整体底色/渐变），编辑器铺底 + 导出注入
    if (background) articleBg.value = background
    let count = 0
    // 整体导入：整篇一个积木（100% 保真，微信定位上下文完整；内部文字/图片可选中编辑）
    insertSectionNode(`<section>${html || ''}</section>`, '链接导入')
    count = 1
    message.success(`已导入「${title || '文章'}」${count} 个积木（图片 ${images?.downloaded || 0}/${images?.total || 0} 张已本地化${images?.proxied ? '，' + images.proxied + ' 张走代理' : ''}）`)
    showLinkImport.value = false
    linkImportUrl.value = ''
    // 导入后立即落库（防止返回列表后内容丢失）
    saveArticle().catch(() => {})
    log('LINK_IMPORT', { url: url.slice(0, 60), blocks: count, imgs: images })
  } catch (e) {
    message.error('导入失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    linkImporting.value = false
  }
}

const showAiWrite = ref(false)
const aiTopic = ref('')
const aiStyle = ref('通知公告')
const aiTone = ref('正式')
const aiWordCount = ref(800)
const aiKeyPoints = ref('')
const aiLoading = ref(false)

// 预览
const showPreview = ref(false)
const previewContent = ref('')

const showCoverPicker = ref(false)

// ===== 图片占位图（秀米式）：点占位图 → 图库标签页 → 点选替换（可反复换图） =====
let pendingImagePath = null
let pendingImageIndex = 0

function selectCoverImage() {
  showCoverPicker.value = true
}

function onCoverSelected(img) {
  articleCoverId.value = img.id
  articleCoverUrl.value = img.filepath
  showCoverPicker.value = false
  saveArticle()
  message.success('封面图已设置')
}

// 在 contenteditable（.sg-edit 编辑模式）光标处插入 HTML，光标移到插入内容之后
function insertHtmlAtCaret(html) {
  const sel = window.getSelection()
  if (!sel || !sel.rangeCount) return false
  const range = sel.getRangeAt(0)
  range.deleteContents()
  const frag = range.createContextualFragment(html)
  const last = frag.lastChild
  range.insertNode(frag)
  if (last) {
    try {
      range.setStartAfter(last)
      range.collapse(true)
      sel.removeAllRanges()
      sel.addRange(range)
    } catch {}
  }
  return true
}

// ===== 图片占位图（秀米式）：点击 → 弹图库 → 选图替换 =====

// ===== 图片编辑（MiniPaint 弹窗，原地编辑 + 应用到文章） =====

function openImageEditor(src) {
  const path = editorStore.getActivePath()
  if (!path) return
  const data = editorStore.getActiveSectionData()
  if (!data || !data.html) return
  const m = /<img[^>]+src=["']([^"']+)["']/i.exec(data.html)
  if (!m) { message.warning('该积木里没有图片'); return }
  // 图片级右键：编辑指定 src 的图片；否则编辑积木内第一张
  const targetSrc = src && data.html.includes(src) ? src : m[1]
  imageEditPath.value = path
  imageEditOldSrc.value = targetSrc
  imageEditSrc.value = targetSrc
  imageEditVisible.value = true
  log('IMAGE_EDIT_OPEN', { path: path.join('.'), src: targetSrc })
}

// MiniPaint 应用结果：替换文章里对应图片的 src（按旧 src 精确匹配，多图块也能找到正确那张）
function onImageEdited(newUrl) {
  const path = imageEditPath.value
  if (!path) return
  const tree = collectSectionTree(editor.value)
  const node = getByPath(tree, path)
  if (!node) return
  const newHtml = replaceImgSrcInHtml(node.html, imageEditOldSrc.value, newUrl)
  if (!newHtml) { message.warning('替换失败'); return }
  const ok = editorStore.updateBlockByPath(path, { html: newHtml })
  log('IMAGE_EDIT_APPLIED', { path: path.join('.'), ok, url: newUrl })
  saveArticle()
}

// 右键菜单粘贴积木（text/html 顶层 section）→ 走积木插入，重建完整积木
async function onPasteHtml(html) {
  if (!editor.value || !html) return
  // 粘贴 HTML 时：外链图片自动下载本地化（防盗链图片也能显示），本地相对路径保持
  const temp = document.createElement('div')
  temp.innerHTML = html
  const imgs = [...temp.querySelectorAll('img')]
  for (const img of imgs) {
    const src = img.getAttribute('src') || ''
    if (src.startsWith('http://') || src.startsWith('https://')) {
      try {
        const r = await axios.post('/api/images/fetch-url', { url: src })
        if (r.data && r.data.url) img.setAttribute('src', r.data.url)
      } catch { /* 下载失败保留原样 */ }
    }
  }
  html = temp.innerHTML
  insertSectionNode(html, 'Paste')
  saveArticle()
  log('PASTE_SECTION', { len: html.length })
}

// 从占位图 DOM 元素向上找所属积木的树路径（嵌套按 data-sg-path，顶层按 posAtDOM）
function findBlockPathFromEl(el) {
  const ed = editor.value
  if (!ed || !ed.view) return null
  let node = el
  while (node && node !== document.body) {
    if (node.tagName === 'SECTION' && node.closest('.ProseMirror')) {
      const rel = node.getAttribute('data-sg-path')
      if (rel) {
        const topEl = node.closest('.sg-block')
        try {
          const topPos = ed.view.posAtDOM(topEl, 0)
          const tree = collectSectionTree(ed)
          const idx = tree.findIndex(t => t.pos === topPos)
          if (idx >= 0) return [idx, ...rel.split('.').map(Number)]
        } catch {}
      } else {
        try {
          const pos = ed.view.posAtDOM(node, 0)
          const tree = collectSectionTree(ed)
          const idx = tree.findIndex(t => t.pos === pos)
          if (idx >= 0) return [idx]
        } catch {}
      }
    }
    node = node.parentElement
  }
  return null
}

// 约定：单击图片=选中积木改属性（尺寸/圆角/阴影）；双击图片=跳图库换图（不进入编辑模式）
// 同时识别 .sg-img-ph 占位 div 和普通 <img>（原图组件：组件带原图，双击换图）
function onImageSlotDblClick(e) {
  const t = e.target
  let ph = null
  if (t && t.closest) {
    ph = t.closest('.sg-img-ph') || (t.tagName === 'IMG' ? t : null)
  }
  if (!ph) return
  e.preventDefault()
  e.stopPropagation()
  // 记录点击的是块内第几个图片（多图并排等同一块多个图时只替换被点的那一个）
  let sec = ph
  while (sec && sec !== document.body && sec.tagName !== 'SECTION') sec = sec.parentElement
  let idx = 0
  if (sec) {
    const list = sec.querySelectorAll('.sg-img-ph, img')
    idx = Array.from(list).indexOf(ph)
  }
  const path = findBlockPathFromEl(ph)
  if (!path) return
  // 自动跳到右侧图库标签页（不弹窗），点图即替换；可反复换图
  pendingImagePath = path
  pendingImageIndex = idx >= 0 ? idx : 0
  rightTab.value = 'gallery'
  log('IMAGE_SLOT_DBLCLICK', { path: path.join('.'), idx })
}

// 双击动画画板积木 → 打开工作台（不进编辑模式；画板可嵌套在任意布局里）
function onBoardDblClick(e) {
  let el = e.target
  while (el && el !== document.body) {
    if (el.tagName === 'SECTION' && el.closest('.ProseMirror')) {
      try {
        const dp = domToSectionPath(editor.value, el)
        if (dp) {
          const tree = collectSectionTree(editor.value)
          const node = getByPath(tree, dp.path)
          if (node && node.anim && ['scratchboard', 'scene', 'svgboard', 'pptboard'].includes(node.anim.type)) {
            e.preventDefault()
            e.stopPropagation()
            editorStore.activeSectionPos = dp.topPos
            editorStore.activeSectionPath = dp.path.length > 1 ? dp.path : null
            editorStore.activeSectionDom = el
            log('BOARD_DBLCLICK', { path: dp.path.join('.') })
            if (node.anim.type === 'pptboard') {
              pptStudioVisible.value = true
            } else {
              openAnimStudio()
            }
            return
          }
        }
      } catch {}
    }
    el = el.parentElement
  }
}

// 占位图替换：把积木 html 里的第 idx 个 .sg-img-ph 元素换成真实 <img>（保留槽位尺寸，object-fit 填充）
// 兼容：找不到占位 div 时，支持替换普通 <img>（原图组件：组件带原图，双击换图 = 换 src）
function replaceImageSlotInHtml(html, imgUrl, idx = 0) {
  const doc = new DOMParser().parseFromString(html || '', 'text/html')
  const phs = doc.querySelectorAll('.sg-img-ph')
  const ph = phs[idx]
  if (ph) {
    // data-fill="1" 槽位（轮播/全幅图）：图片填满容器不裁剪留白（object-fit:cover + 100% 尺寸）
    const fill = ph.getAttribute('data-fill') === '1'
    const img = doc.createElement('img')
    img.src = imgUrl
    // 继承槽位的定位/尺寸类样式（width/flex/边距/定位/animation 等），不继承固定高度/比例（普通槽位图片自适应完整显示）
    const keep = []
    ;(ph.getAttribute('style') || '').split(';').forEach(decl => {
      const k = (decl.split(':')[0] || '').trim().toLowerCase()
      if (k.startsWith('margin') || ['width', 'flex', 'flex-shrink', 'flex-grow', 'flex-basis', 'position', 'inset', 'top', 'left', 'right', 'bottom', 'object-fit', 'transform'].includes(k) || k.startsWith('animation')) {
        keep.push(decl.trim())
      }
    })
    img.setAttribute('class', 'sg-img-ph') // 保留可点击标记：替换后仍可点图再换图
    // 默认方角（不继承槽位圆角），用户需要圆角时用 📐 尺寸面板的"圆角"设置
    const fillCss = fill
      ? ';height:100%;width:100%;object-fit:cover;display:block;'
      : ';height:auto;display:block;align-self:flex-start;'
    img.setAttribute('style', keep.join(';') + fillCss + 'cursor:pointer;')
    ph.replaceWith(img)
    return doc.body.innerHTML
  }
  // 无占位 div → 替换第 idx 个普通 <img> 的 src（原图组件换图）
  const imgs = doc.querySelectorAll('img')
  const target = imgs[idx]
  if (!target) return null
  target.setAttribute('src', imgUrl)
  target.setAttribute('class', 'sg-img-ph')
  if (!target.getAttribute('style')) target.setAttribute('style', 'cursor:pointer;')
  return doc.body.innerHTML
}

// 选图替换：把占位图换成真实图片（保留槽位尺寸，object-fit 填充）
function applyImageToSlot(img, path, idx = 0) {
  const ed = editor.value
  if (!ed) return
  const tree = collectSectionTree(ed)
  const node = getByPath(tree, path)
  if (!node) return
  const imgUrl = img.filepath.startsWith('/') ? img.filepath : '/uploads/' + img.filename
  const newHtml = replaceImageSlotInHtml(node.html, imgUrl, idx)
  if (!newHtml) {
    message.warning('未找到图片占位')
    return
  }
  const ok = editorStore.updateBlockByPath(path, { html: newHtml })
  log('IMAGE_SLOT_REPLACE', { path: path.join('.'), idx, ok, url: imgUrl })
  saveArticle()
}

// 图库点选：替换当前占位（pending 保留 → 可反复点其他图再替换，直到满意）
// 点其他占位图会更新 pending；切换离开图库标签页会清除 pending
function onGallerySelect(img) {
  if (!pendingImagePath) return
  applyImageToSlot(img, pendingImagePath, pendingImageIndex)
}

function onGalleryInsert(img) {
  // 有待替换占位图时（点占位图后进入选图模式），插入按钮 = 替换，和点图片行为一致
  if (pendingImagePath) {
    applyImageToSlot(img, pendingImagePath, pendingImageIndex)
    return
  }
  // 从图库插入图片到编辑器
  insertImageBlock(img)
}

function insertImageBlock(img) {
  if (!editor.value) return
  const imgUrl = img.filepath.startsWith('/') ? img.filepath : '/uploads/' + img.filename
  // 默认方角（不内置圆角），需要圆角用 📐 尺寸面板的"圆角"设置
  const imgHtml = `<img src="${imgUrl}" style="width:100%;display:block;" />`
  // Word 式：编辑模式（.sg-edit）下直接以裸 <img> 插到光标处，进积木内容
  const ae = document.activeElement
  if (ae && ae.closest && ae.closest('.sg-edit')) {
    if (insertHtmlAtCaret(imgHtml)) {
      saveArticle()
      log('INSERT_IMAGE_INTO_EDIT', { filename: img.filename })
      return
    }
  }
  const html = `<section style="margin:12px 0;">${imgHtml}</section>`
  insertSectionNode(html, '图片')
  saveArticle()
  log('INSERT_IMAGE', { filename: img.filename })
}

// 公众号导入
const showWechatModal = ref(false)

// ===== 图片编辑弹窗状态（需在 anyModalOpen 之前声明，避免 TDZ） =====
const imageEditVisible = ref(false)
const imageEditSrc = ref('')
const imageEditOldSrc = ref('')
const imageEditPath = ref(null)

// 任一弹窗打开时隐藏选中蓝框（蓝框 z-index 极高，会盖住弹窗）
// 注意：必须声明在所有弹窗 ref 之后（watch 创建时立即求值，前置引用会 TDZ 崩溃 → 整页空白）
const anyModalOpen = computed(() =>
  showAiWrite.value || showPreview.value || showCoverPicker.value || showWechatModal.value || imageEditVisible.value)
watch(anyModalOpen, (open) => {
  if (open && overlayEl) overlayEl.style.display = 'none'
})
const wxAppid = ref(localStorage.getItem('wx_appid') || '')
const wxSecret = ref(localStorage.getItem('wx_secret') || '')
const wxDigest = ref('')
const wxOpenComment = ref(false)
const wxFansOnly = ref(false)
const wxLoading = ref(false)

// ====== 文章操作 ======
const opLogCount = ref(0)

function refreshOpLogCount() {
  opLogCount.value = loadLog().length
}

function exportOpLog() {
  downloadLog()
  message.success('📋 日志已导出（txt 文件）')
}

onMounted(() => {
  // 自动保存定时器（每 30 秒，后台静默；有当前文章且内容非空时保存）
  autosaveTimer = setInterval(autoSave, 30000)
  loadArticles()
  refreshOpLogCount()
  // 全局错误捕获 → 写入操作日志（排查利器）
  const onErr = e => log('JS_ERROR', `${e.message} @ ${e.filename || ''}:${e.lineno || ''}:${e.colno || ''}`)
  const onRej = e => log('PROMISE_REJECT', (e.reason && (e.reason.message || e.reason)) || 'unknown')
  window.addEventListener('error', onErr)
  window.addEventListener('unhandledrejection', onRej)
  log('APP_LOAD', { url: location.href, t: new Date().toString() })
  // 用户在编辑器外/编辑器内用 Ctrl+C/Ctrl+X 复制了别的内容 → 清空内部积木剪贴板，
  // 避免粘贴时把旧积木兜底出来（本编辑器的右键复制/剪切走 Clipboard API，不触发 copy/cut 事件）
  const clearClipboard = () => editorStore.setClipboardBlock(null)
  document.addEventListener('copy', clearClipboard)
  document.addEventListener('cut', clearClipboard)
  window._clearClipboardListener = clearClipboard
})

onBeforeUnmount(() => {
  if (autosaveTimer) { clearInterval(autosaveTimer); autosaveTimer = null }
  // 清理面板拉伸监听（防泄漏）
  if (resizeState) {
    resizeState = null
    document.body.style.cursor = ''
    document.removeEventListener('mousemove', onResizerMove)
    document.removeEventListener('mouseup', onResizerUp)
  }
  if (rightResizeState) {
    rightResizeState = null
    document.body.style.cursor = ''
    document.removeEventListener('mousemove', onRightResizerMove)
    document.removeEventListener('mouseup', onRightResizerUp)
  }
  // 清理选中蓝框 overlay 生命周期：定时器/覆盖层/窗口监听/选中态，防幽灵选中残留
  if (overlayTimer !== null) { clearInterval(overlayTimer); overlayTimer = null }
  if (overlayEl) { overlayEl.remove(); overlayEl = null }
  if (onWinScroll) { window.removeEventListener('scroll', onWinScroll, true); onWinScroll = null }
  if (onWinResize) { window.removeEventListener('resize', onWinResize); onWinResize = null }
  editorStore.activeSectionDom = null
  editorStore.activeSectionPos = null
  editorStore.activeSectionPath = null
  editorStore.setEditor(null)
  pendingImagePath = null
  pendingImageIndex = 0
  // 清理 copy/cut 清空剪贴板监听
  if (window._clearClipboardListener) {
    document.removeEventListener('copy', window._clearClipboardListener)
    document.removeEventListener('cut', window._clearClipboardListener)
    window._clearClipboardListener = null
  }
  if (editor.value && !editor.value.isDestroyed) editor.value.destroy()
})

async function loadArticles() {
  try {
    const r = await axios.get('/api/articles')
    articles.value = r.data
    // 支持 ?open=<id>：模板库新建文章后跳回编辑器直接打开
    const q = new URLSearchParams(location.search).get('open')
    if (q && /^\d+$/.test(q)) {
      const target = articles.value.find(a => a.id === Number(q))
      if (target) await loadArticle(target.id)
      history.replaceState(null, '', '/')
    }
  } catch (e) {
    message.warning('⚠️ 无法连接后端，请确认后端已启动（uvicorn main:app --reload --port 8000）')
  }
}

async function newArticle() {
  try {
    const r = await axios.post('/api/articles', { title: '未命名' })
    currentId.value = r.data.id
    articleTitle.value = '未命名'
    articleSubtitle.value = ''
    articleAuthor.value = ''
    articleCoverId.value = null
    articleCoverUrl.value = ''
    articleStatus.value = 'draft'
    articleTags.value = []
    selectedTemplate.value = 1
    articleBg.value = '' // 新建文章背景必须重置（否则上一篇的背景会带到新文章）
    setHtml('')
    await loadArticles()
    setCurrentArticle(r.data.id)
    refreshOpLogCount()
    log('ARTICLE_NEW', { id: r.data.id })
    message.success('新建成功')
  } catch (e) {
    message.error('新建失败：后端未运行')
  }
}

const menuArticle = ref(null)

function showArticleMenu(e, a) {
  menuArticle.value = a
  // 点击其他地方关闭菜单
  setTimeout(() => {
    document.addEventListener('click', closeMenu, { once: true })
  }, 0)
}

function closeMenu() {
  menuArticle.value = null
}

async function deleteArticleById(id) {
  menuArticle.value = null
  try {
    await axios.delete(`/api/articles/${id}`)
    message.success('已移入废稿（回收站可恢复）')
    if (currentId.value === id) backToArticleList()
    await loadArticles()
  } catch {
    message.error('删除失败')
  }
}

/** 从废稿恢复文章 */
async function restoreArticle(id) {
  try {
    await axios.post(`/api/articles/${id}/restore`)
    message.success('已恢复')
    await loadArticles()
  } catch {
    message.error('恢复失败')
  }
}

/** 彻底删除（不可恢复）——连带删除这篇文章的日志 */
async function purgeArticle(id) {
  try {
    await axios.delete(`/api/articles/${id}/purge`)
    removeArticleLog(id)
    message.success('已彻底删除（日志已清除）')
    if (currentId.value === id) backToArticleList()
    await loadArticles()
  } catch {
    message.error('删除失败')
  }
}

function backToArticleList() {
  // 返回列表前自动保存（防止链接导入/编辑后内容丢失）
  if (currentId.value && editor.value && !editor.value.isDestroyed) {
    saveArticle().catch(() => {})
  }
  currentId.value = null
  setCurrentArticle(null)
  refreshOpLogCount()
  articleBg.value = '' // 返回列表清空背景（防残留带到下一篇/新建）
  articleTitle.value = ''
  articleSubtitle.value = ''
  articleAuthor.value = ''
  articleCoverId.value = null
  articleCoverUrl.value = ''
  articleStatus.value = 'draft'
  articleTags.value = []
  selectedTemplate.value = 1
  if (editor.value) {
    editor.value.commands.setContent('')
  }
}

async function loadArticle(id) {
  try {
    const r = await axios.get(`/api/articles/${id}`)
    const a = r.data
    articleTitle.value = a.title
    articleSubtitle.value = a.subtitle || ''
    articleAuthor.value = a.author || ''
    articleCoverId.value = a.cover_image_id || null
    articleCoverUrl.value = a.cover_url || ''
    articleBg.value = a.background || ''
    articleStatus.value = a.status
    selectedTemplate.value = a.template_id || 1
    articleTags.value = a.tags || []
    setHtml(a.content || '')
    // 最后设置 currentId（让 LayersPanel 在内容准备好后再渲染）
    currentId.value = a.id
    // 日志按文章分组：打开文章时切换日志文件（之前漏了，导致多篇文章日志串在一起）
    setCurrentArticle(a.id)
    refreshOpLogCount()
    log('ARTICLE_LOAD', { id, title: a.title, contentLen: (a.content || '').length })
    message.success('加载完成')
  } catch (e) {
    message.error('加载失败')
  }
}

async function saveArticle() {
  if (!currentId.value) { message.warning('请先创建一篇文章'); return }
  try {
    cleanupTrailingEmptyParagraphs()
    // 兜底：清理所有空段落（<p></p>），无论来自 PM 节点还是积木内部 html
    const html = getHtml().replace(/<p>\s*<\/p>/g, '')
    await axios.put(`/api/articles/${currentId.value}`, {
      title: articleTitle.value,
      subtitle: articleSubtitle.value,
      content: html,
      author: articleAuthor.value,
      template_id: selectedTemplate.value,
      cover_image_id: articleCoverId.value,
      background: articleBg.value,

      tags: articleTags.value,
    })
    await loadArticles()
    autosavedAt.value = new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    log('ARTICLE_SAVE', { id: currentId.value, len: html.length })
  } catch (e) {
    message.error('保存失败：后端未运行')
  }
}

// ===== 自动保存（后台定时 + 页面状态提示；后期可移入设置） =====
const autosavedAt = ref('')
let autosaveTimer = null
let saveBusy = false
async function autoSave() {
  if (!currentId.value || saveBusy) return
  if (!editor.value || editor.value.isDestroyed) return
  if (!getHtml()) return
  saveBusy = true
  try {
    await saveArticle()
  } catch {}
  saveBusy = false
}

/**
 * 清理文档里的空段落（保留 1 个兜底）——统一走 sectionTree 的循环清理
 */
function cleanupTrailingEmptyParagraphs() {
  const ed = editor.value
  if (!ed || ed.isDestroyed) return
  const removed = cleanupEmptyParagraphs(ed)
  if (removed > 0) {
    let after = 0
    ed.state.doc.descendants(n => {
      if (n.type.name === 'paragraph' && n.childCount === 0) after++
    })
    log('CLEANUP_EMPTY_PARAS', { removed, after })
  }
}

async function deleteArticle() {
  if (!currentId.value) return
  try {
    await axios.delete(`/api/articles/${currentId.value}`)
    setCurrentArticle(null)
    refreshOpLogCount()
    currentId.value = null
    articleTitle.value = ''
    articleStatus.value = 'draft'
    articleTags.value = []
    setHtml('')
    await loadArticles()
    log('ARTICLE_DELETE', { id: currentId.value })
    message.success('已移入废稿（回收站可恢复）')
  } catch (e) {
    message.error('删除失败')
  }
}

async function aiWrite() {
  if (!aiTopic.value) { message.warning('请输入文章主题'); return }
  aiLoading.value = true
  try {
    const r = await axios.post('/api/ai/write', {
      topic: aiTopic.value,
      style: aiStyle.value,
      tone: aiTone.value,
      word_count: aiWordCount.value,
      key_points: aiKeyPoints.value,
      template_id: selectedTemplate.value,
    })
    articleTitle.value = r.data.title
    setHtml(r.data.content)
    await saveArticle()
    showAiWrite.value = false
    message.success('文章生成完成')
  } catch (e) {
    message.error('AI 生成失败：请检查后端是否运行')
  } finally {
    aiLoading.value = false
  }
}

function previewHtml() {
  previewContent.value = (getHtml() || '<p style="color:#999;">暂无内容</p>').replace(/<img\s/g, '<img referrerpolicy="no-referrer" ')
  showPreview.value = true
}

async function copyHtml() {
  try {
    const formatted = await getClipboardHtml(getHtml(), articleTitle.value)
    await navigator.clipboard.writeText(formatted)
    log('COPY_HTML', { len: formatted.length })
    message.success('✅ 已复制格式化 HTML 到剪贴板')
  } catch {
    // 回退：直接复制原始 HTML
    try {
      await navigator.clipboard.writeText(getHtml())
      log('COPY_HTML', { len: getHtml().length, raw: true })
      message.success('已复制到剪贴板（原始格式）')
    } catch {
      message.warning('复制失败，请手动复制')
    }
  }
}

async function exportHtml() {
  const html = await getExportHtml(getHtml(), articleTitle.value, articleBg.value)
  const blob = new Blob([html], { type: 'text/html' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = `${articleTitle.value || '文章'}.html`
  a.click()
  URL.revokeObjectURL(url)
  log('EXPORT_HTML', { len: html.length })
}

async function importToWechat() {
  if (!currentId.value) { message.warning('请先保存文章'); return }
  if (!wxAppid.value || !wxSecret.value) { message.warning('请填写 AppID 和 AppSecret'); return }

  // 先保存
  await saveArticle()

  wxLoading.value = true
  try {
    // 用编辑器实时渲染的 HTML（画板积木会渲染成 SVG+SMIL；数据库保存的是数据形态，不含 SVG）
    let content = ''
    if (editor.value && !editor.value.isDestroyed) {
      content = editor.value.getHTML()
    } else {
      const r = await axios.get(`/api/articles/${currentId.value}`)
      content = r.data.content
    }
    // 调试日志：确认 content 是否真的包含 SVG（定位"SVG 没出现"是前端问题还是微信过滤）
    const svgCount = (content.match(/<svg/g) || []).length
    const animateCount = (content.match(/<animate/g) || []).length
    log('IMPORT_WECHAT_CONTENT', { len: content.length, svgCount, animateCount, head: content.slice(0, 200) })
    message.info(`准备导入：内容 ${content.length} 字符，SVG ${svgCount} 个，动画 ${animateCount} 个`)

    const finalContent = formatArticleHtml(content, { title: articleTitle.value, mode: 'wechat' })
    const finalSvg = (finalContent.match(/<svg/g) || []).length
    log('IMPORT_WECHAT_FORMATTED', { len: finalContent.length, svgCount: finalSvg })

    const resp = await axios.post('/api/wechat/import-draft', {
      appid: wxAppid.value,
      appsecret: wxSecret.value,
      title: articleTitle.value,
      content: finalContent,
      author: articleAuthor.value || '编辑',
      digest: wxDigest.value || '',
      cover_image_url: articleCoverUrl.value,
      need_open_comment: wxOpenComment.value ? 1 : 0,
      only_fans_can_comment: (wxOpenComment.value && wxFansOnly.value) ? 1 : 0,
    })

    // 保存凭证到本地
    localStorage.setItem('wx_appid', wxAppid.value)
    localStorage.setItem('wx_secret', wxSecret.value)

    log('IMPORT_WECHAT', { title: articleTitle.value, media_id: resp.data.media_id })
    message.success(`✅ 导入成功！media_id: ${resp.data.media_id}`)
    showWechatModal.value = false
  } catch (e) {
    const detail = e.response?.data?.detail || e.message
    message.error(`导入失败: ${detail}`)
  } finally {
    wxLoading.value = false
  }
}
</script>

<style>
/* 右侧面板竖排分类标签 */
.rp-vtab {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 10px 0;
  border: none;
  border-left: 3px solid transparent;
  background: transparent;
  font-size: 15px;
  cursor: pointer;
  color: #888;
  transition: all 0.12s;
}
.rp-vtab span {
  font-size: 10px;
  color: #999;
}
.rp-vtab:hover {
  background: #f0f4ff;
  color: #1a73e8;
}
.rp-vtab.active {
  background: #e3edff;
  color: #1a73e8;
  border-left-color: #1a73e8;
}
.rp-vtab.active span {
  color: #1a73e8;
}
/* 图层面板宽度拉伸手柄 */
.layers-resizer {
  width: 5px;
  flex-shrink: 0;
  cursor: col-resize;
  background: transparent;
  transition: background 0.15s;
  z-index: 5;
}
.layers-resizer:hover,
.layers-resizer.dragging {
  background: #1a73e8;
}
/* Tiptap 基本样式 */
.ProseMirror {
  outline: none !important;
  min-height: 200px;
  font-size: 15px;
  line-height: 1.8;
  color: #333;
}
.ProseMirror p { margin: 0 0 8px; }
.ProseMirror h1 { font-size: 22px; margin: 20px 0 10px; }
.ProseMirror h2 { font-size: 18px; margin: 18px 0 8px; }
.ProseMirror h3 { font-size: 16px; margin: 16px 0 6px; }
.ProseMirror ul, .ProseMirror ol { padding-left: 24px; margin: 8px 0; }
.ProseMirror blockquote {
  border-left: 3px solid #1a73e8;
  padding-left: 12px;
  color: #666;
  margin: 12px 0;
  background: #f8f9fa;
  padding: 8px 12px;
  border-radius: 0 6px 6px 0;
}
.ProseMirror pre {
  background: #f5f5f5;
  padding: 12px;
  border-radius: 6px;
  font-size: 13px;
  overflow-x: auto;
}
.ProseMirror img {
  max-width: 100%;
  height: auto;
  /* 圆角完全交给内联样式控制（📐 尺寸面板"圆角"），默认方角 */
}
.ProseMirror p.is-editor-empty:first-child::before {
  content: attr(data-placeholder);
  float: left;
  color: #adb5bd;
  pointer-events: none;
  height: 0;
}

/* 显示组件框架模式 */
.show-frames .ProseMirror section {
  outline: 1.5px dashed #90caf9 !important;
  outline-offset: 3px;
  position: relative;
  cursor: pointer;
  border-radius: 4px;
  transition: outline-color 0.12s;
}
.show-frames .ProseMirror section:hover {
  outline-color: #42a5f5 !important;
  outline-width: 2px !important;
}
.show-frames .ProseMirror section > section {
  outline-offset: 1px;
}
.show-frames .ProseMirror section::before {
  content: "📐 section";
  position: absolute;
  top: -16px;
  left: 4px;
  font-size: 10px;
  color: #64b5f6;
  background: #fff;
  padding: 0 4px;
  line-height: 16px;
  white-space: nowrap;
  z-index: 10;
  border: 1px solid #90caf9;
  border-radius: 3px;
  opacity: 0.8;
}
.show-frames .ProseMirror section > div {
  outline: 1px dashed #e0e0e0;
}
.show-frames .ProseMirror table {
  outline: 2px solid #ffcc02 !important;
}
.show-frames .ProseMirror table td,
.show-frames .ProseMirror table th {
  outline: 1px dashed #ffcc02 !important;
}
.show-frames .ProseMirror svg {
  outline: 1px dashed #ce93d8 !important;
}

/* === 积木块全局默认样式 === */
.ProseMirror section {
  border-radius: 4px;
  transition: box-shadow 0.15s;
}
.ProseMirror section:hover {
  box-shadow: 0 1px 4px rgba(0,0,0,0.04);
}

/* 空装饰积木（如两栏布局中间的分隔线）渲染时透明化，不显示竖线/底色 */
.ProseMirror section:empty {
  background: transparent !important;
  border-color: transparent !important;
  box-shadow: none !important;
}

/* 积木块卡片样式 */
.block-card {
  position: relative;
  background: #f8f9fa !important;
  border: 1.5px solid #e0e0e0 !important;
  border-radius: 10px !important;
  padding: 14px 16px !important;
  margin: 10px 0 !important;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.block-card::before {
  content: attr(data-label);
  position: absolute;
  top: -8px;
  left: 12px;
  font-size: 10px;
  color: #999;
  background: #f8f9fa;
  padding: 0 6px;
  line-height: 1;
}
</style>

