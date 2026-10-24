<template>
  <div style="display: flex; height: calc(100vh - 56px);">
    <!-- 左侧面板：文章列表 / 图层树（宽度可左右拉伸） -->
    <div :style="{ width: layersWidth + 'px', borderRadius: 0, overflowY: 'auto', borderRight: '1px solid #eee', display: 'flex', flexDirection: 'column' }">
      <!-- 文章模式 -->
      <template v-if="!currentId">
        <div style="padding: 10px;">
          <!-- 新建文章 + 新建文件夹（后者是图标按钮，不抢主操作） -->
          <div class="art-actions">
            <n-button block @click="newArticle" style="flex:1;"><SgIcon name="plus" :size="13"/> 新建文章</n-button>
            <button class="art-iconbtn" title="新建文件夹" @click="createFolder(null)">
              <SgIcon name="folderPlus" :size="15"/>
            </button>
          </div>
          <div class="art-list-head">文章列表<span class="art-count">{{ normalArticles.length }}</span></div>

          <!-- 树：文件夹（可展开）+ 文章（叶子），扁平渲染 -->
          <div v-for="row in articleRows" :key="row.type + '-' + row.id"
            class="art-row"
            :class="{
              'art-folder': row.type === 'folder',
              'art-item': row.type === 'article',
              active: row.type === 'article' && currentId === row.id,
              'drag-over': row.type === 'folder' && dragOverFolder === row.id,
            }"
            :style="{ paddingLeft: (6 + row.depth * 14) + 'px' }"
            :draggable="row.type === 'article'"
            @dragstart="row.type === 'article' && onArtDragStart($event, row)"
            @dragover="row.type === 'folder' && onFolderDragOver($event, row)"
            @dragleave="row.type === 'folder' && (dragOverFolder = null)"
            @drop="row.type === 'folder' && onFolderDrop($event, row)"
            @click="row.type === 'folder' ? toggleFolder(row.id) : loadArticle(row.id)"
            @contextmenu.prevent="row.type === 'folder' ? showFolderMenu($event, row) : showArticleMenu($event, row)">

            <!-- ── 文件夹行 ── -->
            <template v-if="row.type === 'folder'">
              <SgIcon class="art-caret" :name="row.open ? 'caretDown' : 'caretRight'" :size="11" />
              <SgIcon class="art-folder-ico" name="folder" :size="14" />
              <input
                v-if="renamingFolder === row.id"
                v-model="renameText"
                class="art-rename"
                :placeholder="renamingIsNew ? '新建文件夹' : ''"
                @click.stop
                @focus="$event.target.select()"
                @blur="commitRenameFolder"
                @keydown.enter.prevent="commitRenameFolder"
                @keydown.esc.prevent="cancelRenameFolder" />
              <span v-else class="art-folder-name" @dblclick.stop="startRenameFolder(row)">{{ row.name }}</span>
              <span v-if="row.count" class="art-folder-count">{{ row.count }}</span>

              <!-- 文件夹右键菜单 -->
              <div v-if="folderMenu && folderMenu.id === row.id" class="art-menu" @click.stop>
                <div class="art-menu-item" @click="createFolder(row.id)"><SgIcon name="folderPlus" :size="13"/> 新建子文件夹</div>
                <div class="art-menu-item" @click="startRenameFolder(row)"><SgIcon name="edit" :size="13"/> 重命名</div>
                <div class="art-menu-item art-menu-danger" @click="deleteFolder(row)"><SgIcon name="trash" :size="13"/> 删除文件夹</div>
              </div>
            </template>

            <!-- ── 文章行 ── -->
            <template v-else>
              <div style="flex:1;min-width:0;">
                <div class="art-item-title">{{ row.title }}</div>
                <div class="art-item-date">{{ row.updated_at?.slice(0, 10) }}</div>
              </div>

              <!-- 文章右键菜单 -->
              <div v-if="menuArticle && menuArticle.id === row.id" class="art-menu" @click.stop>
                <div class="art-menu-label">移到文件夹</div>
                <div class="art-menu-scroll">
                  <div v-if="row.folder_id != null" class="art-menu-item" @click="moveArticleToFolder(row, null)">
                    <SgIcon name="folder" :size="13"/> 未归类
                  </div>
                  <div v-for="f in folders" :key="'mv-' + f.id" class="art-menu-item"
                    :class="{ disabled: f.id === row.folder_id }"
                    :style="{ paddingLeft: (14 + (f.parent_id ? 12 : 0)) + 'px' }"
                    @click="f.id !== row.folder_id && moveArticleToFolder(row, f.id)">
                    <SgIcon name="folder" :size="13"/> {{ f.name }}
                  </div>
                  <div v-if="!folders.length" class="art-menu-empty">还没有文件夹</div>
                </div>
                <div class="art-menu-sep"></div>
                <div class="art-menu-item art-menu-danger" @click="menuArticle = null; deleteArticleById(row.id)">
                  <SgIcon name="trash" :size="13" /> 移到废稿
                </div>
              </div>
            </template>
          </div>

          <!-- 空状态引导（T6）：没有文章时给一句明确的操作指引 -->
          <div v-if="normalArticles.length === 0" class="art-empty">
            <SgIcon name="write" :size="28" />
            <div class="art-empty-t">还没有文章</div>
            <div class="art-empty-d">点上面「新建文章」开始，或用顶部「AI 生成」起草</div>
          </div>

          <!-- 废稿入口提示（独立页面在顶部导航「🗑️ 废稿区」） -->
          <div class="art-foot">删除的文章进废稿区，顶部「废稿区」可恢复</div>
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
      <!-- ① 标题行：标题（主） + 保存（最高频，必须在常驻可见处） + 状态 + 图库入口 -->
      <div class="cs-meta-main">
        <n-input v-model:value="articleTitle" placeholder="文章标题" size="large" class="cs-meta-title" />
        <n-tag v-if="articleStatus === 'published'" type="success" size="small">已发布</n-tag>
        <n-tag v-else type="info" size="small">草稿</n-tag>
        <n-button @click="saveArticle" type="primary" size="small"><SgIcon name="save"/> 保存</n-button>
        <n-button size="tiny" :type="rightTab === 'gallery' ? 'primary' : 'default'" @click="openGalleryTab" secondary><SgIcon name="gallery" :size="12"/> 图库</n-button>
      </div>
      <!-- ② 次要元信息：副标题/作者/模板/封面，默认折叠（T2 元信息收拢） -->
      <button type="button" class="cs-meta-toggle" @click="metaCollapsed = !metaCollapsed" :title="metaCollapsed ? '展开文章信息' : '收起文章信息'">
        <SgIcon :name="metaCollapsed ? 'caretRight' : 'caretDown'" :size="12" />
        <span>文章信息</span>
      </button>
      <div v-show="!metaCollapsed" class="cs-meta-sub">
        <n-input v-model:value="articleSubtitle" placeholder="副标题（选填）" size="small" style="width: 170px;" />
        <n-input v-model:value="articleAuthor" placeholder="作者" size="small" style="width: 100px;" />
        <n-select v-model:value="selectedTemplate" :options="templateOptions" style="width: 110px;" placeholder="模板" size="small" />
        <span class="cs-meta-divider"></span>
        <div
          v-if="articleCoverUrl"
          style="width:72px;height:40px;border-radius:5px;overflow:hidden;border:1px solid #e0e0e0;flex-shrink:0;cursor:pointer;position:relative;"
          @click="selectCoverImage"
          title="点击更换封面"
        >
          <img :src="articleCoverUrl" style="width:100%;height:100%;object-fit:cover;display:block;" />
          <div style="position:absolute;top:0;right:0;background:rgba(0,0,0,0.4);color:#fff;font-size:10px;padding:1px 3px;border-radius:0 0 0 4px;">换</div>
        </div>
        <n-button v-else size="tiny" @click="selectCoverImage" secondary><SgIcon name="gallery" :size="12"/> 封面</n-button>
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

        <n-divider vertical style="height: 24px;" />

        <!-- 图层增强 D4：撤销/重做（鼠标党也能用）；D5：复制/剪切/粘贴积木 -->
        <n-button-group size="tiny">
          <n-button @click="editorStore.undo()" title="撤销 (Ctrl+Z)"><SgIcon name="undo" :size="13" /></n-button>
          <n-button @click="editorStore.redo()" title="重做 (Ctrl+Y)"><SgIcon name="redo" :size="13" /></n-button>
        </n-button-group>
        <n-button-group size="tiny">
          <n-button @click="copyBlock" title="复制选中积木 (Ctrl+C)"><SgIcon name="copy" :size="13" /></n-button>
          <n-button @click="cutBlock" title="剪切选中积木 (Ctrl+X)"><SgIcon name="cut" :size="13" /></n-button>
          <n-button @click="pasteBlock" title="粘贴积木 (Ctrl+V)"><SgIcon name="paste" :size="13" /></n-button>
        </n-button-group>

        <ContextToolbar />
      </div>

      <!-- 公众号白板画布：固定宽度白板 + 外阴影（周围保持白色，靠阴影区分），长图文纵向滚动 -->
      <div :class="{'show-frames': showFrames}" style="flex: 1; overflow-y: auto; background: #fff; border-radius: 8px; padding: 8px 0 16px;">
        <!-- position:relative：自由定位积木（第 21 批）的定位父级 = 这块 640px 白板；
             坐标相对白板左上角，滚动/缩放文章都不跑偏 -->
        <div :style="articleBg ? { background: articleBg } : { background: '#fff' }" style="position: relative; width: 640px; max-width: 100%; margin: 0 auto; box-shadow: 0 4px 20px rgba(0,0,0,0.12); border-radius: 2px; padding: 24px 18px 80px;">
          <editor-content :editor="editor" style="min-height: 70vh;" />
        </div>
      </div>

      <!-- ══════════════════════════════════════════════════════════
           底部状态栏：只剩「字数 · 保存状态」两样（第 16 批）
           用户原话："把最底下那个工具，就是之前你把它收起来的那一堆，给它放到右边，
           右边新添一栏……然后给它取一个合适的名字，我觉得工具有点不太对劲。"
           → 功能全部搬到右栏新增的「文章」面板；这里只留状态，一句话不多。
           ══════════════════════════════════════════════════════════ -->
      <div class="cs-statusbar">
        <span class="cs-status-item">{{ charCount }} 字</span>
        <span class="cs-status-dot">·</span>
        <span class="cs-status-item" title="每 30 秒自动保存一次">
          <SgIcon name="logs" :size="12"/>
          {{ autosavedAt ? `已保存 ${autosavedAt}` : '未保存' }}
        </span>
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
          <LayoutPanel @insert="onInsertComponent" />
        </div>
        <div v-else-if="rightTab === 'gallery'" style="flex:1;overflow-y:auto;padding:8px;">
          <GalleryPicker @insert="onGalleryInsert" @select="onGallerySelect" :columns="2" />
        </div>
        <div v-else-if="rightTab === 'compLib'" style="flex:1;overflow-y:auto;">
          <ComponentLibraryPanel @insert="onInsertLibraryComp" />
        </div>
        <!-- ══════════════════════════════════════════════════════════
             「文章」面板（第 16 批）：原底部「工具」那一堆全搬到这里
             用户："工具有点不太对劲" → 这里装的确实不是"工具"，
             而是**对整篇文章做的事**：交付（复制/导出）、引入（AI/导入）、
             插入元素、以及预览排版。所以叫「文章」。
             放在「属性」之前，props 仍作 v-else 兜底。
             ══════════════════════════════════════════════════════════ -->
        <div v-else-if="rightTab === 'article'" class="ar-panel">
          <!-- 标签（原「信息」tab 里唯一不冗余的一项，第 18 批搬到这里） -->
          <div class="ar-group">
            <div class="ar-label">标签</div>
            <n-dynamic-tags :value="articleTags" @update:value="articleTags = $event" size="small" />
          </div>

          <!-- 交付 -->
          <div class="ar-group">
            <div class="ar-label">交付</div>
            <div class="ar-grid">
              <n-button @click="copyHtml" size="small"><SgIcon name="copy"/> 复制 HTML</n-button>
              <n-button @click="exportHtml" size="small"><SgIcon name="export"/> 导出</n-button>
              <n-button @click="previewHtml" size="small"><SgIcon name="preview"/> 预览</n-button>
              <n-button @click="exportOpLog" size="small" :title="`操作日志（${opLogCount} 条）`"><SgIcon name="logs"/> 日志</n-button>
            </div>
          </div>

          <!-- 引入 -->
          <div class="ar-group">
            <div class="ar-label">引入</div>
            <div class="ar-grid">
              <n-button @click="showAiWrite = true" size="small"><SgIcon name="ai"/> AI 写文章</n-button>
              <n-button @click="showLinkImport = true" size="small"><SgIcon name="import"/> 链接导入</n-button>
              <n-button @click="showWechatModal = true" size="small"><SgIcon name="importWechat"/> 导入公众号</n-button>
            </div>
          </div>

          <!-- 插入 -->
          <div class="ar-group">
            <div class="ar-label">插入</div>
            <div class="ar-grid">
              <n-button @click="insertTable" size="small"><SgIcon name="table"/> 表格</n-button>
              <n-button @click="insertTaskList" size="small"><SgIcon name="todo"/> 待办</n-button>
              <n-button @click="showSpecialChars = true" size="small"><SgIcon name="symbol"/> 符号</n-button>
            </div>
          </div>

          <!-- 排版 -->
          <div class="ar-group">
            <div class="ar-label">排版</div>
            <div class="ar-grid">
              <n-button @click="showFormatPanel = true" size="small"><SgIcon name="edit"/> 编辑</n-button>
              <n-button @click="showBgPicker = true" size="small" :type="articleBg ? 'primary' : 'default'"><SgIcon name="bg"/> 背景</n-button>
              <n-button @click="showFindReplace = true" size="small"><SgIcon name="find"/> 查找</n-button>
              <n-button
                size="small"
                :type="formatPainterActive ? 'warning' : 'default'"
                @click="formatPainterActive ? (pasteFormat(),0) : copyFormat()"
                :title="formatPainterActive ? '点击目标文字粘贴格式' : '复制选中文字的格式'">
                <SgIcon name="brush"/> {{ formatPainterActive ? '粘贴格式' : '格式刷' }}
              </n-button>
              <n-button
                size="small"
                :type="showFrames ? 'primary' : 'default'"
                @click="showFrames = !showFrames"
                :title="showFrames ? '隐藏组件框架' : '显示组件框架'">
                <SgIcon name="frames"/> {{ showFrames ? '隐藏框架' : '显示框架' }}
              </n-button>
              <n-popover trigger="click" placement="left">
                <template #trigger><n-button size="small">Aa 大小写</n-button></template>
                <n-button size="tiny" @click="convertCase('upper')" style="display:block;margin:2px 0;">大写</n-button>
                <n-button size="tiny" @click="convertCase('lower')" style="display:block;margin:2px 0;">小写</n-button>
                <n-button size="tiny" @click="convertCase('title')" style="display:block;margin:2px 0;">首字母大写</n-button>
              </n-popover>
            </div>
          </div>

          <!-- 危险区：单独放最后，和上面隔开 -->
          <div class="ar-group ar-danger-zone">
            <n-popconfirm @positive-click="deleteArticle">
              <template #trigger><n-button size="small" class="cs-danger ar-del"><SgIcon name="delete"/> 删除这篇文章</n-button></template>
              确定删除这篇文章？
            </n-popconfirm>
          </div>
        </div>

        <div v-else class="rp-right" style="flex:1;overflow-y:auto;">
          <!-- 属性面板按选中对象分组（v3.1 C1）：none=文章级 / text=字符段落 / image=图片 / block=容器 -->
          <!-- 文章级：未选中任何积木 -->
          <template v-if="propsContext === 'none'">
            <div class="rp-group">
              <div class="rp-group-h"><SgIcon name="doc" :size="13" /><span>文章</span></div>
              <div class="rp-art">
                <n-button size="small" @click="showBgPicker = true"><SgIcon name="bg" :size="12" /> 文章背景</n-button>
                <p class="rp-hint">未选中任何积木。在这里设置文章级样式；选中积木后这里会自动切换成对应属性。</p>
              </div>
            </div>
          </template>

          <!-- 文字：正在编辑/选中文本 -->
          <template v-else-if="propsContext === 'text'">
            <div class="rp-group">
              <div class="rp-group-h"><SgIcon name="writing" :size="13" /><span>字符 / 段落</span></div>
              <FormatPanel :editor="editor" inline />
            </div>
          </template>

          <!-- 图片积木 -->
          <template v-else-if="propsContext === 'image'">
            <div class="rp-group">
              <div class="rp-group-h"><SgIcon name="imageEdit" :size="13" /><span>图片</span></div>
              <div class="rp-art">
                <n-button size="small" @click="openImageEditor()"><SgIcon name="imageEdit" :size="12" /> 替换图片</n-button>
                <p class="rp-hint">圆角、阴影等外观在「外观」组；位置角度在「变换」组。</p>
              </div>
            </div>
            <div class="rp-group">
              <div class="rp-group-h"><SgIcon name="size" :size="13" /><span>尺寸与布局</span></div>
              <SizePanel />
            </div>
            <div class="rp-group">
              <div class="rp-group-h"><SgIcon name="rotate" :size="13" /><span>变换</span></div>
              <TransformPanel />
            </div>
          </template>

          <!-- 普通积木（容器）-->
          <template v-else>
            <div class="rp-group">
              <div class="rp-group-h"><SgIcon name="size" :size="13" /><span>尺寸与布局</span></div>
              <SizePanel />
            </div>
            <div class="rp-group">
              <div class="rp-group-h"><SgIcon name="fill" :size="13" /><span>外观</span></div>
              <ColorPanel />
            </div>
            <div class="rp-group">
              <div class="rp-group-h"><SgIcon name="rotate" :size="13" /><span>变换</span></div>
              <TransformPanel />
            </div>
          </template>
        </div>
      </div>
      <!-- 竖排标签栏（最右） -->
      <div style="width:46px;flex-shrink:0;display:flex;flex-direction:column;border-left:1px solid #eee;background:#fafafa;">
        <button class="rp-vtab" :class="{ active: rightTab === 'blocks' }" @click="switchRightTab('blocks')" title="积木块"><SgIcon name="blocks"/><span>积木</span></button>
        <button class="rp-vtab" :class="{ active: rightTab === 'components' }" @click="switchRightTab('components')" title="组件"><SgIcon name="components"/><span>组件</span></button>
        <button class="rp-vtab" :class="{ active: rightTab === 'gallery' }" @click="switchRightTab('gallery')" title="图库"><SgIcon name="gallery"/><span>图库</span></button>
        <button class="rp-vtab" :class="{ active: rightTab === 'compLib' }" @click="switchRightTab('compLib')" title="主题组件库"><SgIcon name="compLib"/><span>组件库</span></button>
        <button class="rp-vtab" :class="{ active: scratchStudioVisible }" @click="openAnimStudio" title="SVG 动画制作"><SgIcon name="anim"/><span>SVG动画</span></button>
        <button class="rp-vtab" :class="{ active: rightTab === 'props' }" @click="switchRightTab('props')" title="属性"><SgIcon name="props"/><span>属性</span></button>
        <button class="rp-vtab" :class="{ active: rightTab === 'article' }" @click="switchRightTab('article')" title="文章操作：交付 / 引入 / 插入 / 排版"><SgIcon name="doc"/><span>文章</span></button>
      </div>
    </div>
  </div>

  <!-- 文章背景弹窗（文章级背景：纯色/渐变，不增加嵌套层级；导出时注入微信兼容结构） -->
  <n-modal v-model:show="showBgPicker" title="文章背景" style="width: 420px;" preset="card">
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
  <n-modal v-model:show="showLinkImport" title="从公众号链接导入" style="width: 540px;" preset="card">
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
      <n-button @click="importFromLink" type="primary" :loading="linkImporting" style="width: 100%;"><SgIcon name="import" :size="14" /> 导入</n-button>
    </template>
  </n-modal>

  <!-- AI 写作弹窗 -->
  <n-modal v-model:show="showAiWrite" title="AI 写文章" style="width: 560px;" preset="card">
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
        <SgIcon name="ai" :size="14" /> 生成文章
      </n-button>
    </template>
  </n-modal>

  <!-- 预览弹窗 -->
  <n-modal v-model:show="showPreview" title="预览" style="width: 420px;" preset="card">
    <div v-html="previewContent" style="max-height: 70vh; overflow-y: auto;"></div>
  </n-modal>

  <!-- 封面图选择弹窗 -->
  <n-modal v-model:show="showCoverPicker" title="选择封面图" style="width: 480px;" preset="card">
    <GalleryPicker @select="onCoverSelected" />
  </n-modal>

  <!-- 图片编辑弹窗（MiniPaint，原地编辑 + 实时预览 + 应用到文章） -->
  <ImageEditModal v-model:visible="imageEditVisible" :img-url="imageEditSrc" @applied="onImageEdited" />

  <!-- SVG 动画工作台大面板 -->

  <!-- 秀米式 SVG 画板工作台（保留备份） -->
  <!-- 积木式动画工作台 -->
  <ScratchStudio v-model:visible="scratchStudioVisible" @applied="saveArticle" />

  <!-- PPT 板工作台 -->
  <PptStudio v-model:visible="pptStudioVisible" @applied="saveArticle" />

  <!-- 导入公众号弹窗 -->
  <n-modal v-model:show="showWechatModal" title="导入公众号草稿箱" style="width: 480px;" preset="card">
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
        <SgIcon name="importWechat" :size="14" /> 导入到公众号草稿箱
      </n-button>
    </template>
  </n-modal>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount, watch, onErrorCaptured } from 'vue'
import { useMessage } from 'naive-ui'
import axios from 'axios'
import { describeApiError } from '../utils/apiError.js'
import userSettings from '../utils/userSettings'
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
import TransformPanel from '../components/TransformPanel.vue'
import ScratchStudio from '../components/ScratchStudio.vue'
import ContextToolbar from '../components/tiptap/ContextToolbar.vue'
import { startDrag } from '../utils/dragEngine.js'
import { clampNested } from '../utils/nestedFit.js'
import { placeOverlay, placeAabb, readTransform, toLocalDelta, frameSize, isBareContent } from '../utils/overlayPlace.js'
import PptStudio from '../components/PptStudio.vue'
import LayersPanel from '../components/LayersPanel.vue'
import GalleryPicker from '../components/GalleryPicker.vue'
import ImageEditModal from '../components/ImageEditModal.vue'
import FormatPanel from '../components/tiptap/FormatPanel.vue'
import ContextMenu from '../components/tiptap/ContextMenu.vue'
import FindReplace from '../components/tiptap/FindReplace.vue'
import SpecialChars from '../components/tiptap/SpecialChars.vue'
import SgIcon from '../components/SgIcon.vue'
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
// 注：第 13 批曾在这里用 toolsOpen/toggleTools 管"底部工具面板"，
// 第 16 批按用户拍板把那一堆整体搬到右栏「文章」面板了 —— 开关逻辑随之删除。
// 右栏 tab 状态统一由 rightTab 管理（'article' = 文章面板）。

// ===== 图层面板宽度（可左右拉伸，持久化） =====
const layersWidth = ref(userSettings.getSync('layersWidth', 220) || 220)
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
  userSettings.set('layersWidth', layersWidth.value)
}
// ===== 右侧面板宽度（可左右拉伸，持久化） =====
const rightWidth = ref(userSettings.getSync('rightWidth', 300) || 300)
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
  userSettings.set('rightWidth', rightWidth.value)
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
// 积木式动画工作台
const scratchStudioVisible = ref(false)
const pptStudioVisible = ref(false)

// 动画画板积木：点击"SVG 动画"时新建，动画在这块画板上制作（独立积木，与其他内容分开）
// 自带 data-anim scene 标记：创建即 scene 积木（工作台能识别、空白时显示提示）
const ANIM_BOARD_HTML = `<section data-anim="{&quot;type&quot;:&quot;scene&quot;,&quot;layers&quot;:[]}" style="margin:12px 0;padding:48px 20px;background:#f7f9fc;border:2px dashed #1a73e8;border-radius:12px;text-align:center;color:#1a73e8;font-size:15px;min-height:200px;">
  <svg viewBox="0 0 24 24" width="30" height="30" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" style="display:block;margin:0 auto 6px;"><rect x="3" y="8" width="18" height="12" rx="2"/><path d="M3 12h18M8 8l2-4M16 8l-2-4M12 8L10 4"/></svg>
  动画画板<br>
  <span style="font-size:11px;color:#999;line-height:1.8;">双击此处编辑内容（文字/图片）· 用右侧「SVG 动画」工作台制作动画</span>
</section>`

// 积木式 SVG 画板积木（Scratch：图层=角色，各自积木脚本；宽度自适应公众号正文，比例由 aspect-ratio 保持）
const SVG_BOARD_HTML = `<section data-anim="{&quot;type&quot;:&quot;scratchboard&quot;,&quot;layers&quot;:[]}" style="position:relative;width:100%;max-width:640px;aspect-ratio:640/360;overflow:hidden;background:#ffffff;border-radius:8px;border:1px dashed #1a73e8;">
  <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" style="display:block;margin:0 auto 6px;"><path d="M4 9h16v11H4z"/><path d="M4 13h16M9 9v4M15 9v4M9 20v-3M15 20v-3"/></svg>
  积木动画画板（打开工作台添加角色/搭积木）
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

// 属性面板按选中对象分组（v3.1 C1）：根据当前选择上下文决定显示哪些属性组
//   none  → 文章级（无选中对象）
//   text  → 字符 / 段落（正在编辑/选中文本）
//   image → 图片（选中的积木里含 <img>）
//   block → 容器（选中普通积木：尺寸/外观/变换）
// 优先级：文本选区优先于"积木被选中"，这样在积木里打字时会切到字符面板；
// 点到积木边框（无文本选区）则落到容器/图片面板。
const textSelected = ref(false)
const propsContext = computed(() => {
  if (textSelected.value) return 'text'
  const dom = editorStore.activeSectionDom
  if (dom) {
    const isImg = dom.querySelector && dom.querySelector('img')
    return isImg ? 'image' : 'block'
  }
  return 'none'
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
// T2 元信息收拢：副标题/作者/模板/封面默认折叠，标题与保存常驻
const metaCollapsed = ref(true)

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
  message.success('格式已复制，选中目标文字后点击文字即可粘贴格式')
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
  message.success('格式已应用')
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

// ============================================================================
// 文章文件夹树（第 18 批）
// 用户拍板："文件夹只有一个功能就是分类，然后可以对这个文件夹进行命名……
//            跟嵌套树差不多，竖着打开，展开之后底下有几篇文章，还可以嵌套文件夹。"
// 数据层见 backend/routes/folder.py；左栏用「摊平成有序行」渲染（和 LayersPanel 同一套思路）。
// ============================================================================
const folders = ref([])
const expandedFolders = ref(new Set(userSettings.getSync('csFolderOpen', []) || []))
const renamingFolder = ref(null)       // 正在内联改名的文件夹 id
const renamingIsNew = ref(false)       // 这次改名是"刚新建"还是"重命名已有"（空名时的处理不同）
const renameText = ref('')
const folderMenu = ref(null)           // 右键打开菜单的文件夹
const dragArticle = ref(null)          // 正在拖的文章
const dragOverFolder = ref(null)       // 拖到哪个文件夹上（高亮用）

function saveExpanded() {
  userSettings.set('csFolderOpen', [...expandedFolders.value])
}
function toggleFolder(id) {
  const s = new Set(expandedFolders.value)
  if (s.has(id)) s.delete(id); else s.add(id)
  expandedFolders.value = s
  saveExpanded()
}
function expandFolder(id) {
  if (id == null) return
  const s = new Set(expandedFolders.value)
  s.add(id)
  expandedFolders.value = s
  saveExpanded()
}

async function loadFolders() {
  try {
    const r = await axios.get('/api/folders')
    folders.value = r.data
    // 第一次打开（宿主没记录过）：默认全展开，否则文章会"消失"在折叠的文件夹里，用户会以为丢了
    if (userSettings.getSync('csFolderOpen', null) === null) {
      expandedFolders.value = new Set(r.data.map(f => f.id))
      saveExpanded()
    }
  } catch (e) {
    // 文件夹接口异常不该挡住文章列表 —— 静默降级成"全部文章平铺"
    folders.value = []
  }
}

/**
 * 树 → 有序行数组。
 * 每行 { type:'folder'|'article', depth, ... }，模板 v-for 一遍即可。
 * 文件夹行排在文章行之前（同級）；未归类文章（folder_id=null）挂在根级。
 */
const articleRows = computed(() => {
  const rows = []
  const kidsOf = {}
  const artsOf = {}
  for (const f of folders.value) {
    const k = f.parent_id == null ? 0 : f.parent_id
    ;(kidsOf[k] || (kidsOf[k] = [])).push(f)
  }
  for (const a of normalArticles.value) {
    const k = a.folder_id == null ? 0 : a.folder_id
    ;(artsOf[k] || (artsOf[k] = [])).push(a)
  }
  const walk = (key, depth) => {
    for (const f of kidsOf[key] || []) {
      const open = expandedFolders.value.has(f.id)
      rows.push({ type: 'folder', id: f.id, name: f.name, count: f.total_count, depth, open })
      if (open) walk(f.id, depth + 1)
    }
    for (const a of artsOf[key] || []) {
      rows.push({ type: 'article', ...a, depth })
    }
  }
  walk(0, 0)
  return rows
})

async function createFolder(parentId = null) {
  try {
    const r = await axios.post('/api/folders', { name: '新建文件夹', parent_id: parentId })
    await loadFolders()
    expandFolder(parentId)
    // 建完直接进改名态。
    // ⚠️ 输入框**必须留空**（不是预填"新建文件夹"）：
    // 预填的话，用户点一下输入框就把全选取消了，打字变成**追加** →
    // 名字变「新建文件夹T8」→ 再改一次「新建文件夹T8T9」。用户看到开头还是默认名，
    // 会以为"改了又变回去"，而数字还在涨 —— 就是 2026-10-22 报的那个 bug 的真身。
    renamingFolder.value = r.data.id
    renamingIsNew.value = true
    renameText.value = ''
    nextTick(() => {
      const el = document.querySelector('.art-rename')
      if (el) el.focus()   // 全选交给模板的 @focus，这里只负责自动聚焦
    })
  } catch (e) {
    message.error('新建文件夹失败')
  }
}

function startRenameFolder(f) {
  folderMenu.value = null
  renamingFolder.value = f.id
  renamingIsNew.value = false
  renameText.value = f.name
  nextTick(() => {
    const el = document.querySelector('.art-rename')
    if (el) el.focus()   // 全选交给模板的 @focus，这里只负责自动聚焦
  })
}

async function commitRenameFolder() {
  const id = renamingFolder.value
  if (!id) return
  const raw = (renameText.value || '').trim()
  const isNew = renamingIsNew.value
  renamingFolder.value = null
  // 空名字：新建时回落默认名；重命名时视为取消（不能把已有文件夹改成空/默认名）
  const name = raw || (isNew ? '新建文件夹' : '')
  if (!name) {
    await loadFolders()
    return
  }
  try {
    await axios.patch(`/api/folders/${id}`, { name })
    await loadFolders()
  } catch (e) {
    // ⚠️ 失败必须重新拉取：否则 UI 已退出编辑态却显示着没存进去的新名字，看起来像"改了又变回去"
    message.error('改名失败，已恢复原名')
    await loadFolders()
  }
}

function cancelRenameFolder() {
  renamingFolder.value = null
  loadFolders()          // 丢掉输入框里的改动，回到库里的名字
}

async function deleteFolder(f) {
  folderMenu.value = null
  try {
    const r = await axios.delete(`/api/folders/${f.id}`)
    const moved = r.data.moved_articles || 0
    message.success(moved ? `已删除文件夹，${moved} 篇文章移回未归类` : '已删除文件夹')
    await Promise.all([loadFolders(), loadArticles()])
  } catch (e) {
    message.error('删除文件夹失败')
  }
}

async function moveArticleToFolder(article, folderId) {
  try {
    // 走 move-articles 而不是 PATCH /articles/{id}：
    // PATCH 会触发 updated_at 的 onupdate，让文章无故跳到"最近编辑"最前面。
    // 分类不是编辑动作。
    await axios.post('/api/folders/move-articles', { article_ids: [article.id], folder_id: folderId })
    await Promise.all([loadFolders(), loadArticles()])
    expandFolder(folderId)
    menuArticle.value = null
  } catch (e) {
    message.error('移动失败')
  }
}

// 拖拽：文章 → 文件夹
function onArtDragStart(e, row) {
  dragArticle.value = row
  try {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(row.id))   // Firefox 需要 setData 才会启动拖拽
  } catch {}
}
function onFolderDragOver(e, row) {
  if (!dragArticle.value) return
  e.preventDefault()
  try { e.dataTransfer.dropEffect = 'move' } catch {}
  dragOverFolder.value = row.id
}
async function onFolderDrop(e, row) {
  e.preventDefault()
  const a = dragArticle.value
  dragOverFolder.value = null
  dragArticle.value = null
  if (a && a.id !== undefined) await moveArticleToFolder(a, row.id)
}

// 右键文件夹 → 菜单（复用文章菜单那套：挂在行内 absolute + 点外部关闭）
function showFolderMenu(e, row) {
  folderMenu.value = { id: row.id, name: row.name, count: row.count }
  menuArticle.value = null
  setTimeout(() => {
    document.addEventListener('click', closeMenu, { once: true })
  }, 0)
}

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
let overlayAabbEl = null // 第二套框：占位框（虚线、轴对齐），只在有旋转/镜像时显示
let overlayHost = null // 蓝框宿主（编辑器滚动容器）
let overlayTimer = null
let onWinScroll = null
let onWinResize = null

// ===== 选中框收起的唯一出口（C2/C3，休整批 C）=====
// 必须**组件级**而不是锁在 onMounted 闭包里：弹窗 watch、onBeforeUnmount 都要能调。
// 两套框一块收（原来只收实线框，虚线占位框留在原地叠在弹窗上）；顺手取消在途 rAF
// （updateOverlayOnScroll 会排一帧 rAF 才 placeOverlay/placeAabb，只把 display 改 none
//  的那一瞬还在队列里，下一帧它就会把框重新画出来 —— "藏了又自己冒出来"）。
let overlayRAF = null
function hideOverlays() {
  if (overlayRAF) { cancelAnimationFrame(overlayRAF); overlayRAF = null }
  if (overlayEl) overlayEl.style.display = 'none'
  if (overlayAabbEl) overlayAabbEl.style.display = 'none'
}

/**
 * L2 撤销体系收尾：结构（积木）操作 dispatch 的事务打 `addToHistory:false`，不进 Tiptap history。
 *
 * 背景（2026-10-21 实测）：一次拖拽在 Tiptap history 里是 7 条事件（删源 / insertContentAt /
 * setNodeMarkup×3 / rebuildSections / cleanupEmptyParagraphs），混在文字编辑之间时，
 * Ctrl+Z 会撤到这些半步上 —— 表现就是"连按几次都看不出变化"。
 *
 * ⚠️ 只打 addToHistory:false 是不够的（文档在 history 之外被改 → 再撤旧文字 step 会抛 TransformError），
 *    必须配合 store 的 textSteps：结构操作清零，KeyboardShortcuts 只在 textSteps>0 时才用 Tiptap 撤销。
 * 文字编辑（用户输入）不受影响，照常进 history 逐次撤销。
 */
function installHistoryGuard(editor, editorStore) {
  const view = editor && editor.view
  if (!view || typeof view.dispatch !== 'function') return
  const orig = view.dispatch.bind(view)
  view.dispatch = (tr) => {
    try {
      if (editorStore.isStructural() && tr && typeof tr.setMeta === 'function' && tr.getMeta('addToHistory') !== true) {
        tr.setMeta('addToHistory', false)
      }
    } catch {}
    return orig(tr)
  }
}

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
    if (typeof window !== 'undefined' && location.search.includes('sgdebug')) {
      window.__sgEditor = editor
      window.__sgStore = editorStore
    }
    editorStore.setEditor(editor)
    updateCharCount(editor)
    // 用户文本输入事务 → 标记最近操作=文本（Ctrl+Z 走 Tiptap history；积木操作由 pushUndo 标记 block）
    // 只在文档真的变了时才标记为“文本操作”（否则单击/选区变化会把积木撤销路由到 Tiptap，导致 Ctrl+Z 像是无效）
    // L2：onDocChanged 内部会自己判断"结构操作 / 撤销自身"并维护 textSteps（详见 store 注释）
    editor.on('transaction', ({ transaction }) => { if (transaction && transaction.docChanged) editorStore.onDocChanged() })
    installHistoryGuard(editor, editorStore)
    
    // 创建一个覆盖层，用于显示选中的 section
    // 先清理历史残留的幽灵覆盖层（旧版本切页未清理，避免叠加）
    document.querySelectorAll('#section-overlay, #section-overlay-aabb').forEach(el => el.remove())
    const overlay = document.createElement('div')
    overlayEl = overlay
    overlay.id = 'section-overlay'
    overlay.style.cssText = 'position:absolute;pointer-events:none;z-index:9996;border:2px solid #1a73e8;border-radius:6px;display:none;'
    // 第二套框：**占位框（外接矩形 / AABB）**，轴对齐、虚线，只在积木被旋转/镜像时出现。
    // 为什么要两套（对齐 PS 的做法，见 docs/v3.1-block-layout-model.md §8.7）：
    //   · 实线框 = 变换框，跟着积木转 —— 它是**操作坐标系**，必须和积木同向，否则手柄方向感就废了
    //   · 虚线框 = 占位框，永远方正 —— 它回答"这块实际吃了多少地方、会不会压到邻居"
    // 两者各答一个问题，不共用一套几何，也不随"你在干什么"变形。
    const overlayAabb = document.createElement('div')
    overlayAabbEl = overlayAabb
    overlayAabb.id = 'section-overlay-aabb'
    overlayAabb.style.cssText = 'position:absolute;pointer-events:none;z-index:9995;border:1px dashed rgba(26,115,232,.45);border-radius:2px;display:none;'
    // 两套框的收起统一走组件级 hideOverlays()（C2/C3：含虚线框 + 取消在途 rAF）

    /**
     * 这次选中的框，该不该"贴内容墨迹"（第 20 批，用户：不要一个大长框去转）。
     *
     * 三个条件同时满足才贴：
     *  ① 用户**没手填过宽度** —— 填过就说明他在意那个宽，框就该是那个宽
     *  ② 这块是**纯文字/纯图片**（无底色/边框/阴影/min-height，且不含子积木）
     *  ③ 有墨迹可贴（空块退回块框，别画 0×0）
     *
     * 为什么必须绑 ①：否则给卡片设了宽之后框会缩到里面的字上，看着像"我把卡片弄小了"。
     */
    function isTightFrame(el) {
      if (!el) return false
      const b = (editorStore.getActiveSectionBox && editorStore.getActiveSectionBox()) || {}
      if (b.w != null) return false
      return isBareContent(el)
    }
    // 加左侧蓝色竖条 + 右上角标签
    overlay.innerHTML = '<div style="position:absolute;left:-1px;top:-1px;bottom:-1px;width:3px;background:#1a73e8;border-radius:3px 0 0 3px;"></div>' +
      // ⚠️ 「已选中」标签要**反向抵消**蓝框的变换，否则旋转后文字跟着歪/镜像
      // （placeOverlay 会往 overlay 上写 --sg-rot / --sg-fx / --sg-fy 三个变量）
      '<div style="position:absolute;top:-18px;right:4px;font-size:10px;color:#fff;background:#1a73e8;padding:1px 6px;border-radius:4px;line-height:16px;white-space:nowrap;' +
        'transform-origin:center;transform:scale(var(--sg-fx,1),var(--sg-fy,1)) rotate(calc(-1 * var(--sg-rot,0deg)));">已选中</div>' +
      // 8 向缩放手柄（PPT 式：拖边/角改大小）。宿主 overlay 是 pointer-events:none，所以手柄要 auto
      ['nw','n','ne','e','se','s','sw','w'].map((d) => {
        const cur = ({ nw: 'nwse-resize', n: 'ns-resize', ne: 'nesw-resize', e: 'ew-resize', se: 'nwse-resize', s: 'ns-resize', sw: 'nesw-resize', w: 'ew-resize' })[d]
        const pos = {
          nw: 'left:-6px;top:-6px;', n: 'left:50%;top:-6px;margin-left:-5px;', ne: 'right:-6px;top:-6px;',
          e: 'right:-6px;top:50%;margin-top:-5px;', se: 'right:-6px;bottom:-6px;', s: 'left:50%;bottom:-6px;margin-left:-5px;',
          sw: 'left:-6px;bottom:-6px;', w: 'left:-6px;top:50%;margin-top:-5px;',
        }[d]
        return `<div data-h="${d}" style="position:absolute;${pos}width:10px;height:10px;background:#fff;border:1.5px solid #1a73e8;border-radius:2px;pointer-events:auto;cursor:${cur};"></div>`
      }).join('')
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
    // 虚线占位框必须排在实线框**下面**（z-index 已经更小），且同样挂在滚动容器里跟着滚
    scrollHost.appendChild(overlayAabb)

    // ===== PPT 式拖拽缩放（8 向手柄）=====
    // 关键：一次拖拽内用"按下时的基线"（尺寸 + margins）算绝对补丁，绝不用"当前矩形"递推 → 不会滚雪球
    // 保持中心不动（宽变大 delta → 左右外边距各减 delta/2，高同理）；一次拖拽 = 一步撤销
    if (!window._sgResizeHandled) {
      window._sgResizeHandled = true
      document.addEventListener('mousedown', (ev) => {
        const h = ev.target && ev.target.closest && ev.target.closest('#section-overlay [data-h]')
        if (!h) return
        const dir = h.getAttribute('data-h') || ''
        if (!dir) return
        ev.preventDefault()
        ev.stopPropagation()
        const dom = editorStore.activeSectionDom
        if (!dom || !document.body.contains(dom)) return
        const targetEl = dom
        const targetPath = editorStore.getActivePath ? editorStore.getActivePath() : null
        const r0 = dom.getBoundingClientRect()
        // ⚠️ 带旋转/镜像时 rect 是**外接矩形**，不是积木真实宽高（90° 时宽高互换、30° 时四周鼓出）。
        // 基线一旦错，后面所有补丁都错 —— 必须用不受 transform 影响的 offsetWidth/Height。
        const tf0 = readTransform(dom)
        // 基线必须 = **你看到的那个框**的尺寸（第 20 批）：
        // 贴墨迹的框可能只有 72 宽，若拿块框 604 当基线，拖 +40 会变成 644（一拖就飞）。
        const base = frameSize(dom, isTightFrame(dom))
        const bb = { ...(editorStore.getActiveSectionBox && editorStore.getActiveSectionBox() || {}) }
        // 自由定位积木（第 21 批）：手柄改写 free.w/h，中心不动用 left/top 补
        // （绝对定位下 margin 不参与定位，流式那套"减外边距保中心"在这不成立）
        const isFree = bb.mode === 'free'
        const f0 = { ...(bb.free || {}) }
        const MINW = 40, MINH = 24
        let last = null
        let lastPatch = null
        // 拖动中只改 DOM（预览）+ 同步蓝框；松手才写文档 → 不再每帧触发 PM 重渲染（治“卡 + 边框抖”）
        const preview = (patch) => {
          try {
            if (patch.w != null) { targetEl.style.width = patch.w + 'px'; if (!isFree) targetEl.style.flex = '0 0 ' + patch.w + 'px' }
            if (patch.h != null) { targetEl.style.height = patch.h + 'px' }
            if (isFree) {
              // 绝对定位：保中心 = 挪 left/top，不是 margin
              if (patch.x != null) targetEl.style.left = patch.x + 'px'
              if (patch.y != null) targetEl.style.top = patch.y + 'px'
            } else {
              if (patch.ml != null) targetEl.style.marginLeft = patch.ml + 'px'
              if (patch.mr != null) targetEl.style.marginRight = patch.mr + 'px'
              if (patch.mt != null) targetEl.style.marginTop = patch.mt + 'px'
              if (patch.mb != null) targetEl.style.marginBottom = patch.mb + 'px'
            }
          } catch {}
          updateOverlayOnScroll()
        }
        const clearPreview = () => {
          try {
            targetEl.style.width = ''
            targetEl.style.height = ''
            targetEl.style.flex = ''
            targetEl.style.left = ''
            targetEl.style.top = ''
            targetEl.style.marginLeft = ''
            targetEl.style.marginRight = ''
            targetEl.style.marginTop = ''
            targetEl.style.marginBottom = ''
          } catch {}
        }
        overlay.style.display = 'block' // 拖拽期间蓝框（手柄宿主）保持可见（虚线框由 placeAabb 自己管）
        // 关键：拖动中我们直接改 DOM 做预览，要暂停 ProseMirror 的 DOM 观察器，
        // 否则 PM 发现“DOM 和它的状态不一致”会把预览改回去（拖久一点就“跳回来”/闪外层）
        let observerStopped = false
        try { if (editor.view && editor.view.domObserver) { editor.view.domObserver.stop(); observerStopped = true } } catch {}
        editorStore.pushUndo()
        startDrag(ev, {
          threshold: 1,
          onMove: (pt) => {
            // 屏幕位移 → 积木本地位移（第 19 批）。
            // 积木被旋转后，手柄也跟着转过去了：此时"往右拖"在手柄眼里是沿积木本地 y 轴走。
            // 不投影的话，在旋转过的积木上拖手柄会"斜着走"或者干脆不动。
            const d = tf0 ? toLocalDelta(tf0, pt.x, pt.y) : { x: pt.x, y: pt.y }
            let w = base.w, hh = base.h
            if (dir.includes('e')) w = base.w + d.x
            if (dir.includes('w')) w = base.w - d.x
            if (dir.includes('s')) hh = base.h + d.y
            if (dir.includes('n')) hh = base.h - d.y
            w = Math.max(MINW, Math.round(w))
            hh = Math.max(MINH, Math.round(hh))
            const patch = {}
            if (isFree) {
              // 自由定位（第 21 批）：宽高进 free.w/h；保中心 = 挪 free.x/y
              // （绝对定位下 margin 不参与定位，流式那套"左右外边距各减半"在这不成立）
              const f = { ...f0 }
              if (dir.includes('e') || dir.includes('w')) {
                const dw = w - Math.round(base.w)
                f.w = w
                f.x = Math.round((Number(f0.x) || 0) - dw / 2)
              }
              if (dir.includes('s') || dir.includes('n')) {
                const dh = hh - Math.round(base.h)
                f.h = hh
                f.y = Math.round((Number(f0.y) || 0) - dh / 2)
              }
              patch.free = f
              patch.w = w; patch.h = hh; patch.x = f.x; patch.y = f.y
            } else {
              if (dir.includes('e') || dir.includes('w')) {
                const dw = w - Math.round(base.w)
                patch.w = w
                patch.ml = Math.round((Number(bb.ml) || 0) - dw / 2)
                patch.mr = Math.round((Number(bb.mr) || 0) - dw / 2)
              }
              if (dir.includes('s') || dir.includes('n')) {
                const dh = hh - Math.round(base.h)
                patch.h = hh
                patch.mt = Math.round((Number(bb.mt) || 0) - dh / 2)
                patch.mb = Math.round((Number(bb.mb) || 0) - dh / 2)
              }
            }
            const key = JSON.stringify(patch)
            if (key === last) return
            last = key
            lastPatch = patch
            preview(patch)
          },
          onEnd: () => {
            clearPreview()
            try { if (observerStopped && editor.view && editor.view.domObserver) editor.view.domObserver.start() } catch {}
            // 松手才写文档（一次）；自由定位只写 free 字段（第 21 批）
            if (lastPatch) editorStore.setActiveSectionBox(isFree ? { free: lastPatch.free } : lastPatch, { noUndo: true })
            // ⚠️ 这次写入离"拖拽开始时压的快照"已经几百毫秒了，早出了 pushUndo 的抑制窗口
            // → 它引发的 docChanged 会被记成文字步 → Ctrl+Z 被路由到 Tiptap → 撤了个寂寞（第 7 批实测）。
            if (editorStore.markBlockOp) editorStore.markBlockOp()
            // 1) 重渲染（rebuildSections）后把选中重新锚到新 DOM：否则蓝框/手柄/“已选中”全消失
            if (editorStore.reanchorSelection) editorStore.reanchorSelection()
            // 2) 嵌套自适应：内层超界 → 外层长大 / 外层变小 → 内层缩小（用拖拽开始时捕获的目标）
            // ⚠️ 必须等下一帧再量（第 7 批实测）：这里刚 clearPreview() 把预览的内联样式抹了，
            // 而新尺寸要等 Vue 重渲染才落到 DOM → 同步量到的还是"改之前"的矩形 → 溢出恒为 0 → 传导从不触发。
            requestAnimationFrame(() => {
              const n = clampNested(editorStore, log, { path: targetPath, el: targetEl })
              if (n > 0 && editorStore.reanchorSelection) editorStore.reanchorSelection()
            })
            if (editorStore.reanchorSelection) editorStore.reanchorSelection()
            const b = editorStore.getActiveSectionBox && editorStore.getActiveSectionBox()
            log('BLOCK_RESIZE_DRAG', { dir, w: b && b.w, h: b && b.h })
            updateOverlayOnScroll()
          },
        })
      }, true)
    }
    
    // 找到 section 并选中（使用 fixed 定位，相对于视口）
    function selectSection(sectionEl) {
      if (!sectionEl || !sectionEl.getBoundingClientRect) return
      const rect = sectionEl.getBoundingClientRect()
      if (rect.width === 0 || rect.height === 0) return
      
      // 一次设置所有样式，避免被其他 CSS 覆盖
      // z-index 9996：低于右键菜单(9997/9998)，菜单打开时蓝框保持可见但被菜单盖住（不穿透）
      // fixed 定位 → 用视口坐标（host 传 null）；旋转/镜像由 placeOverlay 跟随
      placeOverlay(overlay, sectionEl, null, 'fixed', isTightFrame(sectionEl))
      placeAabb(overlayAabb, sectionEl, null, 'fixed')
      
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
    
    /**
     * C4（休整批C）：点是否真的落在积木的**视觉范围**内（而不是旋转后的外接矩形里）。
     *
     * posAtCoords / getBoundingClientRect 用的都是**轴对齐外接矩形（AABB）**——积木转 30° 后
     * AABB 的四角是"空"的，点在那里视觉上什么都没碰到，却会被算成"点在积木里"而选中它。
     * 这里把点击点按 transform-origin:center 的逆变换旋回积木本地坐标，再判 0..w / 0..h。
     * 没旋转（或只有镜像：镜像不改变矩形范围）时直接放行，行为与原来完全一致。
     */
    function hitInsideVisual(el, cx, cy) {
      const tf = readTransform(el)
      if (!tf || !tf.deg) return true
      const r = el.getBoundingClientRect()
      const ox = r.left + r.width / 2
      const oy = r.top + r.height / 2
      const rad = (-tf.deg * Math.PI) / 180
      const dx = cx - ox, dy = cy - oy
      const lx = dx * Math.cos(rad) - dy * Math.sin(rad)
      const ly = dx * Math.sin(rad) + dy * Math.cos(rad)
      const w = el.offsetWidth || r.width   // 逆变换后应与未变换的布局盒比较
      const h = el.offsetHeight || r.height
      return Math.abs(lx) <= w / 2 + 1 && Math.abs(ly) <= h / 2 + 1
    }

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
            if (dom) {
              const sec = dom.tagName === 'SECTION' ? dom : dom.closest?.('section')
              // C4：posAtCoords 认的是 AABB —— 点旋转积木外接矩形的空白角也会命中，
              // 必须再用逆变换确认"点真的在积木身上"，否则当点空白处理（清选中）。
              if (sec && hitInsideVisual(sec, e.clientX, e.clientY)) return sec
            }
          }
        }
      } catch {}
      return null
    }
    
    // 滚动时更新覆盖层位置（容器内 absolute：坐标随内容滚动重算；弹窗打开时保持隐藏）
    // overlayRAF 在组件级声明（hideOverlays 要能取消它，否则隐藏后下一帧被重新画出）
    function updateOverlayOnScroll() {
      // 弹窗打开时保持隐藏（滚动事件可能由弹窗内的滚动冒泡触发，会把蓝框重新画出来）
      if (anyModalOpen.value) { hideOverlays(); return }
      // 锚点三级兜底：activeSectionDom → 按 data-sg-path 反查 → 按 pos 取 nodeDOM
      // （activeSectionDom 为空/已脱离时，蓝框和手柄会整块消失）
      let domEl = editorStore.activeSectionDom
      if (!domEl || !document.body.contains(domEl)) {
        const p = editorStore.activeSectionPath
        if (p && p.length) {
          const d = document.querySelector('.ProseMirror [data-sg-path="' + p.join('.') + '"]')
          if (d) domEl = d.closest('section') || d
        }
      }
      if ((!domEl || !document.body.contains(domEl)) && editorStore.activeSectionPos !== null && editorStore.activeSectionPos !== undefined) {
        try {
          const d = editor.view.nodeDOM(editorStore.activeSectionPos)
          domEl = d ? (d.tagName === 'SECTION' ? d : (d.closest && d.closest('section'))) : null
        } catch {}
      }
      if (!domEl || !document.body.contains(domEl)) { hideOverlays(); return }
      // 尺寸工具打开时显示 8 个缩放手柄（手柄显隐由 CSS class 控制）
      overlay.classList.toggle('sg-resize-on', !!editorStore.resizeMode)
      const host = overlayHost && overlayHost !== document.body ? overlayHost : null
      if (overlayRAF) cancelAnimationFrame(overlayRAF)
      overlayRAF = requestAnimationFrame(() => {
        overlayRAF = null
        // 蓝框跟随手柄一起转（第 19 批）：placeOverlay 会读积木的 transform，
        // 按"未变换尺寸 + 同一份 transform + origin:center"摆框 → 框与积木像素级重合。
        // 原来直接拿 getBoundingClientRect() 当 left/top/w/h：旋转后那是外接矩形 → 框比积木大且永远是正的。
        placeOverlay(overlay, domEl, host, 'absolute', isTightFrame(domEl))
        placeAabb(overlayAabb, domEl, host, 'absolute')
      })
    }
    
    onWinScroll = updateOverlayOnScroll
    onWinResize = updateOverlayOnScroll
    window.addEventListener('scroll', onWinScroll, true)
    window.addEventListener('resize', onWinResize)
    // mouseup + click 双响应
    let lastClickTime = 0
    // 选中锚点：记录"按下时"命中的积木。首次点击聚焦编辑器会带出上方上下文工具条 →
    // 画布整体下移 32px → mouseup/click 的坐标落到相邻积木上，若不锚定就会被选成邻块
    // （实测 2026-10-21：打开文章点第 2 个积木，蓝框/面板/Ctrl+X 全作用在第 1 个上）
    let downSectionEl = null
    let downSectionAt = 0
    function onSectionPointer(e) {
      const now = Date.now()
      if (now - lastClickTime < 50) return  // 防重复
      lastClickTime = now
      // 刚结束一次拖拽（缩放手柄/拖动层）后的这一下 mouseup/click 不算“点选”
      // 否则拖得远时光标不在手柄上 → 松手那一瞬会改选中到光标下的层，再自己跳回来（用户 2026-09-13 报）
      if (window.__sgDragJustEndedAt && Date.now() - window.__sgDragJustEndedAt < 300) return
      // 点在蓝框 / 缩放手柄 / 工具条 / 浮动尺寸面板上 → 都不算“点空白”，不要清选中
      const t = e.target
      if (t && t.closest && (t.closest('#section-overlay') || t.closest('.size-float') || t.closest('.ctx-bar'))) return

      // 积木内部编辑态（黑盒 .sg-edit）：点击可以切换选中对象，但必须精确命中嵌套层
      // （编辑框内容带 data-sg-path，domToSectionPath 可解析）；命中顶层 wrapper/空白时不重选
      // （防止编辑态点空白把选中兑底成顶层 → 之后调尺寸作用顶层 → 整个布局缩小）
      const section = (downSectionEl && Date.now() - downSectionAt < 800 && document.body.contains(downSectionEl))
        ? downSectionEl
        : findSectionFromEvent(e)
      if (section) {
        if (isBlockEditing()) {
          const rel = section.getAttribute && section.getAttribute('data-sg-path')
          if (!rel) return
        }
        selectSection(section)
      } else {
        // 尺寸工具开着的时候不因“点空白”丢选中（用户 2026-09-13：只有关闭尺寸面板才结束调整）
        if (editorStore.resizeMode) { updateOverlayOnScroll(); return }
        hideOverlays()
        editorStore.activeSectionDom = null
        editorStore.activeSectionPos = null
        editorStore.activeSectionPath = null  // 点击空白也清除嵌套选中
      }
    }
    
    editor.view.dom.addEventListener('mousedown', (e) => {
      downSectionEl = findSectionFromEvent(e)
      downSectionAt = Date.now()
    }, true)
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
      if (anyModalOpen.value) { hideOverlays(); return }
      // 编辑态：编辑框内容带 data-sg-path（enterEdit 用 serializeSectionDataWithPath），
      // 蓝框按嵌套路径直接定位（框左栏就一直是左栏，不跳变）；onSectionPointer 已跳过编辑态点击重选
      const domEl = editorStore.activeSectionDom
      // 尺寸工具开着：嵌套块重渲染期间不因“找不到元素”把选中清掉（用户要求：只有关闭面板才结束调整）
      if (!domEl && editorStore.resizeMode) return
      if (!domEl) { hideOverlays(); return }
      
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
            // 嵌套块重渲染的那一两帧：找不到就“本 tick 不处理”，
            // 绝不能退化成整个顶层（否则蓝框会闪到最外层再跳回 —— 用户 2026-09-13 报“一跳一跳”）
            return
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
        hideOverlays()
        return
      }
      updateOverlay(domEl)
    }, 200)
    
    function updateOverlay(sectionEl) {
      if (!sectionEl) { hideOverlays(); return }
      const rect = sectionEl.getBoundingClientRect()
      if (rect.width === 0 || rect.height === 0) return
      // 蓝框在滚动容器内（absolute）：坐标 = 元素视口位置 - 容器视口位置 + 滚动偏移
      // 旋转/镜像由 placeOverlay 统一处理（读积木的 transform，框跟着一起转）
      const host = overlayHost && overlayHost !== document.body ? overlayHost : null
      placeOverlay(overlay, sectionEl, host, 'absolute', isTightFrame(sectionEl))
      placeAabb(overlayAabb, sectionEl, host, 'absolute')
    }
    
    // 监听 scroll/resize（由 onWinScroll/onWinResize 统一处理并清理；这里不再重复注册匿名监听）
  },
  onUpdate: ({ editor }) => {
    updateCharCount(editor)
    syncFitHide()
  },
  onSelectionUpdate: ({ editor }) => {
    // 文本上下文 = 存在文本选区（拖选/光标落在文字里）；
    // 但若整块被选中的 NodeSelection（选中整个 section 节点）不当作"文字编辑"，仍算积木选中
    const sel = editor.state.selection
    const nodeSelOnSection = !!(sel.node && sel.node.type && sel.node.type.name === 'section')
    textSelected.value = !sel.empty && !nodeSelOnSection
  },
})

// 组件插入
// 积木工具栏插入（组件统一作为原子积木节点插入，内部 HTML 不经过 PM 解析）
// 图层增强 D5：复制 / 剪切 / 粘贴积木（按钮版，等价于 Ctrl+C/X/V，走内部剪贴板兜底）
async function copyBlock() {
  const ok = await editorStore.copyActiveBlock()
  if (!ok) message.warning('请先选中一个积木')
}
function cutBlock() {
  const ok = editorStore.cutActiveBlock()
  if (!ok) message.warning('请先选中一个积木')
}
function pasteBlock() {
  const cb = editorStore.getClipboardBlock()
  if (!cb) { message.warning('剪贴板里没有可粘贴的积木'); return }
  insertSectionNode(serializeSectionData(cb), 'Paste')
}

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
    // B5（休整批B，DSH P1-3）：切换/新建/清空文章后清合并窗口——
    // 否则跨文章的首写可能并入上一篇的合并帧（key 拼 path 后 root 兜底仍会碰撞），
    // 表现为在新文章里 Ctrl+Z 撤出上一篇的内容。
    editorStore.resetCoalesce()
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

// 任一弹窗打开时隐藏选中框（C2，休整批C）：原来只隐实线框 → 旋转/镜像过的积木
// 那圈虚线占位框会留在弹窗上面（z-index 9995 一样盖住弹窗）。统一走 hideOverlays（两套框 + 取消在途 rAF）。
// 注意：必须声明在所有弹窗 ref 之后（watch 创建时立即求值，前置引用会 TDZ 崩溃 → 整页空白）
const anyModalOpen = computed(() =>
  showAiWrite.value || showPreview.value || showCoverPicker.value || showWechatModal.value || imageEditVisible.value)
watch(anyModalOpen, (open) => {
  if (open) hideOverlays()
})
// P4：公众号凭证走 userSettings 镜像（data/user_settings.json，secret 后端混淆落盘；换电脑不丢）
const wxAppid = ref(userSettings.getSync('wx_appid', '') || '')
const wxSecret = ref(userSettings.getSync('wx_secret', '') || '')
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
  message.success('日志已导出（txt 文件）')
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
  // 清理选中框 overlay 生命周期：定时器/两套框/窗口监听/选中态，防幽灵选中残留
  if (overlayTimer !== null) { clearInterval(overlayTimer); overlayTimer = null }
  hideOverlays() // 先取消在途 rAF，避免清理后下一帧又被画出来
  if (overlayEl) { overlayEl.remove(); overlayEl = null }
  if (overlayAabbEl) { overlayAabbEl.remove(); overlayAabbEl = null }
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
    loadFolders()          // 文件夹和文章一起刷（不 await：文件夹接口挂了也不该卡住文章列表）
    // 支持 ?open=<id>：模板库新建文章后跳回编辑器直接打开
    const q = new URLSearchParams(location.search).get('open')
    if (q && /^\d+$/.test(q)) {
      const target = articles.value.find(a => a.id === Number(q))
      if (target) await loadArticle(target.id)
      history.replaceState(null, '', '/')
    }
  } catch (e) {
    message.warning('无法连接后端，请确认后端已启动（uvicorn main:app --reload --port 8000）')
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
    // 自动聚焦标题框并全选 —— 新建出来的都叫「未命名」，不马上改名就会堆一堆分不清的。
    // （和文件夹改名同一个道理：全选后直接打字是替换，不是追加）
    nextTick(() => {
      const el = document.querySelector('.cs-meta-title input')
      if (el) { el.focus(); el.select() }
    })
  } catch (e) {
    message.error(describeApiError(e, '新建'))
  }
}

const menuArticle = ref(null)

function showArticleMenu(e, a) {
  menuArticle.value = a
  folderMenu.value = null
  // 点击其他地方关闭菜单
  setTimeout(() => {
    document.addEventListener('click', closeMenu, { once: true })
  }, 0)
}

function closeMenu() {
  menuArticle.value = null
  folderMenu.value = null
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
    // 标题兜底：清空标题保存会让列表里出现一行空白，认不出是哪篇
    const titleToSave = (articleTitle.value || '').trim() || '未命名'
    if (titleToSave !== articleTitle.value) articleTitle.value = titleToSave
    await axios.put(`/api/articles/${currentId.value}`, {
      title: titleToSave,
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
    message.error(describeApiError(e, '保存'))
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
    message.error(describeApiError(e, 'AI 生成'))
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
    message.success('已复制格式化 HTML 到剪贴板')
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

    // 保存凭证到本地（userSettings 镜像到 data/user_settings.json）
    userSettings.set('wx_appid', wxAppid.value)
    userSettings.set('wx_secret', wxSecret.value)

    log('IMPORT_WECHAT', { title: articleTitle.value, media_id: resp.data.media_id })
    message.success(`导入成功！media_id: ${resp.data.media_id}`)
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
/* ============================================================
   左栏文章列表（T4：从 inline style 统一到 class）
   原来每项都是 inline style，和 LayersPanel 是两套视觉语言：
   无 hover 反馈、选中态只有一个淡蓝底、标题与日期挤在一起。
   ============================================================ */
.art-list-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 11px;
  color: #999;
  letter-spacing: .3px;
  padding: 0 2px 6px;
}
.art-count {
  font-size: 10px;
  color: #bbb;
  background: #f0f1f2;
  border-radius: 8px;
  padding: 1px 6px;
  min-width: 16px;
  text-align: center;
}
/* 新建文章 + 新建文件夹：主操作占满，次操作收成图标按钮 */
.art-actions {
  display: flex;
  gap: 6px;
  align-items: center;
  margin-bottom: 10px;
}
.art-iconbtn {
  width: 30px;
  height: 30px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #fff;
  border: 1px solid #dcdcdc;
  border-radius: 6px;
  cursor: pointer;
  color: #666;
  padding: 0;
  transition: border-color .12s, color .12s, background .12s;
}
.art-iconbtn:hover {
  border-color: #1a73e8;
  color: #1a73e8;
  background: #f5f9ff;
}

/* 树行通用（文件夹行 / 文章行共用；左内边距由 :style 按 depth 注入） */
.art-row {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 6px 8px;
  margin: 1px 0;
  border-radius: 5px;
  cursor: pointer;
  position: relative;
  transition: background .12s;
}
.art-row:hover {
  background: #f5f6f7;
}
/* 拖文章悬在文件夹上时的落点高亮 */
.art-row.drag-over {
  background: #e8f0fe;
  box-shadow: inset 0 0 0 1.5px #1a73e8;
}

/* 文件夹行 */
.art-caret {
  color: #b8b8b8;
  flex-shrink: 0;
}
.art-folder-ico {
  color: #8fa8c8;
  flex-shrink: 0;
}
.art-folder-name {
  flex: 1;
  min-width: 0;
  font-size: 12.5px;
  color: #444;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.art-folder-count {
  font-size: 10px;
  color: #b0b0b0;
  background: #f0f1f2;
  border-radius: 8px;
  padding: 0 5px;
  flex-shrink: 0;
}
/* 内联改名 */
.art-rename {
  flex: 1;
  min-width: 0;
  font-size: 12.5px;
  font-family: inherit;
  padding: 2px 5px;
  border: 1px solid #1a73e8;
  border-radius: 4px;
  outline: none;
  color: #333;
}

/* 右键菜单（文件夹 / 文章共用） */
.art-menu {
  position: absolute;
  top: 100%;
  right: 4px;
  background: #fff;
  border: 1px solid #e0e0e0;
  border-radius: 8px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, .12);
  z-index: 999;
  padding: 4px 0;
  min-width: 140px;
  max-width: 220px;
}
.art-menu-label {
  font-size: 11px;
  color: #aaa;
  padding: 4px 14px 2px;
}
.art-menu-scroll {
  max-height: 200px;
  overflow-y: auto;
}
.art-menu-item {
  padding: 6px 14px;
  font-size: 13px;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 6px;
  color: #333;
}
.art-menu-item:hover {
  background: #f5f6f7;
}
.art-menu-item.disabled {
  color: #c8c8c8;
  cursor: default;
}
.art-menu-item.disabled:hover {
  background: transparent;
}
.art-menu-danger:hover {
  background: #fce4ec;
  color: #d32f2f;
}
.art-menu-sep {
  height: 1px;
  background: #f0f0f0;
  margin: 4px 0;
}
.art-menu-empty {
  font-size: 12px;
  color: #bbb;
  padding: 6px 14px;
}

.art-item {
  cursor: pointer;
}
.art-item.active {
  background: #e8f0fe;
}
/* 选中态左侧竖条：比"只有淡蓝底"更明确 */
.art-item.active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 6px;
  bottom: 6px;
  width: 3px;
  border-radius: 0 2px 2px 0;
  background: #1a73e8;
}
.art-item-title {
  font-size: 13px;
  font-weight: 500;
  color: #333;
  line-height: 1.45;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.art-item.active .art-item-title {
  color: #1558c0;
}
.art-item-date {
  font-size: 11px;
  color: #a0a0a0;
  margin-top: 1px;
}
/* 空状态（T6）：图标 + 一句操作指引，不留白板 */
.art-empty {
  text-align: center;
  padding: 28px 12px 20px;
  color: #c0c0c0;
}
.art-empty-t {
  font-size: 13px;
  color: #888;
  margin-top: 8px;
}
.art-empty-d {
  font-size: 11px;
  color: #aaa;
  margin-top: 4px;
  line-height: 1.6;
}
.art-foot {
  font-size: 11px;
  color: #c0c0c0;
  margin-top: 16px;
  padding-top: 10px;
  border-top: 1px solid #f0f0f0;
  text-align: center;
  line-height: 1.6;
}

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
  content: "section";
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

