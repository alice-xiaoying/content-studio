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
            <button class="art-iconbtn" title="导入 HTML（从公众号后台/秀米扒出的代码）" @click="openImport">
              <SgIcon name="import" :size="15"/>
            </button>
          </div>
          <div class="art-list-head">
            文章列表
            <span class="art-count">{{ articleQuery.trim() ? filteredNormalArticles.length + ' / ' + normalArticles.length : normalArticles.length }}</span>
          </div>

          <!-- 第 46 批：查询 + 批量管理（参考资源管理器：先筛出结果，再对结果批量操作） -->
          <div class="art-search">
            <n-input v-model:value="articleQuery" size="small" clearable placeholder="查询文章标题 / 编号…">
              <template #prefix>🔍</template>
            </n-input>
            <button class="art-mini-btn" :class="{ on: batchMode }" :title="batchMode ? '退出批量管理' : '批量管理'"
                    @click="toggleBatchMode">{{ batchMode ? '✕' : '☑' }}</button>
          </div>
          <div v-if="batchMode" class="art-batch-bar">
            <div class="art-batch-line">
              <span>已选 {{ selectedArticles.size }}</span>
              <button class="art-mini-btn" @click="selectAllArticles">全选</button>
              <button class="art-mini-btn" @click="selectedArticles = new Set()">清空</button>
            </div>
            <div class="art-batch-line">
              <select v-model="batchTargetFolder" class="art-batch-select" aria-label="目标文件夹">
                <option value="">移到…</option>
                <option value="root">未归类</option>
                <option v-for="f in folders" :key="'bm-' + f.id" :value="String(f.id)">{{ f.name }}</option>
              </select>
              <button class="art-mini-btn" :disabled="!selectedArticles.size || batchTargetFolder === ''" @click="batchMoveArticles">移动</button>
              <n-popconfirm @positive-click="batchDeleteArticles" positive-text="移到废稿" negative-text="取消">
                <template #trigger>
                  <button class="art-mini-btn danger" :disabled="!selectedArticles.size">废稿</button>
                </template>
                将选中的 {{ selectedArticles.size }} 篇移到废稿区（可在废稿区恢复），确定？
              </n-popconfirm>
            </div>
          </div>

          <!-- 树：文件夹（可展开）+ 文章（叶子），扁平渲染；查询时退化为平铺结果列表 -->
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
            @click="row.type === 'folder' ? toggleFolder(row.id) : (batchMode ? toggleSelectArticle(row.id) : openArticleFromList(row.id))"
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
              <span v-if="batchMode" class="art-check" :class="{ checked: selectedArticles.has(row.id) }"
                    @click.stop="toggleSelectArticle(row.id)">{{ selectedArticles.has(row.id) ? '☑' : '☐' }}</span>
              <div style="flex:1;min-width:0;">
                <div class="art-item-title">{{ row.title }}</div>
                <div class="art-item-date">{{ fmtDate(row.updated_at) }}</div>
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
          <div v-else-if="articleQuery.trim() && filteredNormalArticles.length === 0" class="art-empty">
            <div class="art-empty-t">没有匹配「{{ articleQuery }}」的文章</div>
            <div class="art-empty-d">换个关键词，或清空查询框</div>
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
        <n-button @click="onSave" type="primary" size="small"><SgIcon name="save"/> 保存</n-button>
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


      <!-- Tiptap 格式工具栏：单行不折（2026-10-30 用户反馈"上下太短"→
           原来这里 24 个按钮 + flex-wrap 折成 2 行、70px 高；现在收进「⋯」、压到 32px） -->
      <div v-if="editor" class="tf-bar">
        <n-button-group size="tiny">
          <n-button @click="editor.chain().focus().toggleBold().run()" :type="editor.isActive('bold') ? 'primary' : 'default'" title="加粗"><b>B</b></n-button>
          <n-button @click="editor.chain().focus().toggleItalic().run()" :type="editor.isActive('italic') ? 'primary' : 'default'" title="斜体"><i>I</i></n-button>
          <n-button @click="editor.chain().focus().toggleUnderline().run()" :type="editor.isActive('underline') ? 'primary' : 'default'" title="下划线"><u>U</u></n-button>
        </n-button-group>

        <n-divider vertical style="height: 22px;" />

        <n-button-group size="tiny">
          <n-button @click="editor.chain().focus().toggleHeading({ level: 1 }).run()" :type="editor.isActive('heading', { level: 1 }) ? 'primary' : 'default'" title="一级标题">H1</n-button>
          <n-button @click="editor.chain().focus().toggleHeading({ level: 2 }).run()" :type="editor.isActive('heading', { level: 2 }) ? 'primary' : 'default'" title="二级标题">H2</n-button>
        </n-button-group>

        <n-divider vertical style="height: 22px;" />

        <n-button-group size="tiny">
          <n-button @click="editor.chain().focus().toggleBulletList().run()" :type="editor.isActive('bulletList') ? 'primary' : 'default'" title="无序列表">列表</n-button>
          <n-button @click="editor.chain().focus().toggleBlockquote().run()" :type="editor.isActive('blockquote') ? 'primary' : 'default'" title="引用块">引用</n-button>
        </n-button-group>

        <n-divider vertical style="height: 22px;" />

        <n-button-group size="tiny">
          <n-button @click="editorStore.undo()" title="撤销 (Ctrl+Z)"><SgIcon name="undo" :size="13" /></n-button>
          <n-button @click="editorStore.redo()" title="重做 (Ctrl+Y)"><SgIcon name="redo" :size="13" /></n-button>
        </n-button-group>

        <ContextToolbar />

        <!-- 收起来的：不常用，避免工具栏折行（单行是硬要求，见 .tf-bar 样式注释） -->
        <div class="tf-more-wrap">
          <n-button size="tiny" class="tf-more-btn" @click.stop="tfMoreOpen = !tfMoreOpen"
            :type="tfMoreOpen ? 'primary' : 'default'" title="更多格式">⋯</n-button>
          <div v-if="tfMoreOpen" class="tf-more" @click.stop>
            <div class="tf-more-group">
              <span class="tf-more-label">文字</span>
              <n-button size="tiny" @click="editor.chain().focus().toggleStrike().run()" :type="editor.isActive('strike') ? 'primary' : 'default'">删除线</n-button>
            </div>
            <div class="tf-more-group">
              <span class="tf-more-label">标题</span>
              <n-button size="tiny" @click="editor.chain().focus().toggleHeading({ level: 3 }).run()" :type="editor.isActive('heading', { level: 3 }) ? 'primary' : 'default'">H3</n-button>
            </div>
            <div class="tf-more-group">
              <span class="tf-more-label">列表</span>
              <n-button size="tiny" @click="editor.chain().focus().toggleOrderedList().run()" :type="editor.isActive('orderedList') ? 'primary' : 'default'">编号</n-button>
            </div>
            <div class="tf-more-group">
              <span class="tf-more-label">对齐</span>
              <n-button size="tiny" @click="editor.chain().focus().setTextAlign('left').run()" :type="editor.isActive({ textAlign: 'left' }) ? 'primary' : 'default'">左</n-button>
              <n-button size="tiny" @click="editor.chain().focus().setTextAlign('center').run()" :type="editor.isActive({ textAlign: 'center' }) ? 'primary' : 'default'">中</n-button>
              <n-button size="tiny" @click="editor.chain().focus().setTextAlign('right').run()" :type="editor.isActive({ textAlign: 'right' }) ? 'primary' : 'default'">右</n-button>
            </div>
            <div class="tf-more-group">
              <span class="tf-more-label">剪贴</span>
              <n-button size="tiny" @click="cutBlock"><SgIcon name="cut" :size="12" /> 剪切</n-button>
              <n-button size="tiny" @click="pasteBlock"><SgIcon name="paste" :size="12" /> 粘贴</n-button>
            </div>
          </div>
        </div>
      </div>

      <!-- 公众号白板画布：固定宽度白板 + 外阴影（周围保持白色，靠阴影区分），长图文纵向滚动 -->
      <div :class="{'show-frames': showFrames}" style="flex: 1; overflow-y: auto; background: #fff; border-radius: 8px; padding: 8px 0 16px;">
        <!-- 进入容器（P2-3b drill-in）面包屑：只在进入时出现，sticky 吸顶 -->
        <div v-if="drillCrumbs.length" class="drill-bar">
          <template v-for="(c, i) in drillCrumbs" :key="i">
            <span v-if="i" class="drill-sep">›</span>
            <button
              class="drill-crumb"
              :class="{ on: i === drillCrumbs.length - 1 }"
              @click="gotoDrill(c.path)">{{ c.label }}</button>
          </template>
          <button class="drill-exit" @click="exitDrill" title="退出（Esc）">退出</button>
        </div>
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

    <!-- 快捷键速查（P4 遗留项 D7：快捷键散落各处，用户不知道有什么） -->
    <n-modal v-model:show="showShortcuts" preset="card" title="快捷键速查" style="width: 560px;">
      <div class="sc-grid">
        <div v-for="g in SHORTCUT_GROUPS" :key="g.title" class="sc-group">
          <div class="sc-title">{{ g.title }}</div>
          <div v-for="row in g.rows" :key="row[0]" class="sc-row">
            <span class="sc-key">{{ row[0] }}</span>
            <span class="sc-desc">{{ row[1] }}</span>
          </div>
        </div>
      </div>
      <p class="rp-hint" style="margin-top:10px;">Mac 上 Ctrl 一律换成 ⌘。</p>
    </n-modal>
    <!-- 导入 HTML（第 63 批）：从公众号后台/秀米扒出的代码直接变成文章 -->
    <n-modal v-model:show="showImport" preset="card" title="导入 HTML" style="width: 720px;">
      <div class="imp-wrap">
        <p class="imp-hint">
          把从<strong>公众号后台</strong>或<strong>秀米</strong>扒出的 HTML 代码粘进来。
          会做安全清洗（剥外壳、拆 svg 容器、删占位空壳），
          <strong>不改图片地址、不重排结构、不改字号颜色</strong>。
        </p>

        <div class="imp-row">
          <n-input v-model:value="impTitle" size="small" placeholder="文章标题（留空则自动取）"
                   style="flex:1;" />
          <label class="imp-chk">
            <input type="checkbox" v-model="impSplit" /> 同时切出组件块
          </label>
        </div>

        <textarea v-model="impHtml" class="imp-area"
                  placeholder="在这里粘贴 HTML（支持直接 Ctrl+V，或以 &lt;section 开头的内容）"></textarea>

        <div class="imp-actions">
          <span class="imp-stat" v-if="impReport">
            原始 {{ fmtKB(impReport.orig_bytes) }} → 清洗后 {{ fmtKB(impReport.final_bytes) }}
            （-{{ impReport.shrink_pct }}%）· {{ impReport.sections }} 个块
            <template v-if="impReport.dropped_placeholder_svg">· 删占位 {{ impReport.dropped_placeholder_svg }}</template>
            <template v-if="impReport.issues?.length">
              <br><span class="imp-warn">⚠ {{ impReport.issues.join('；') }}</span>
            </template>
          </span>
          <span style="flex:1;"></span>
          <n-button size="small" @click="showImport = false">取消</n-button>
          <n-button size="small" @click="doImport(true)" :loading="impBusy">先看看</n-button>
          <n-button size="small" type="primary" @click="doImport(false)" :loading="impBusy"
                    :disabled="!impHtml.trim()">导入</n-button>
        </div>

        <div v-if="impBlocks.length" class="imp-blocks">
          <div class="imp-blocks-h">切出 {{ impBlocks.length }} 个组件块（前 12 个）</div>
          <div class="imp-blocks-l">
            <span v-for="(b, i) in impBlocks.slice(0, 12)" :key="i" class="imp-block-chip">
              #{{ i + 1 }} · {{ b.length }}字
            </span>
          </div>
        </div>
        <p v-else-if="impReport && !impSplit" class="imp-tip">
          想看切成多少个组件块？勾上上方「同时切出组件块」再点「先看看」。
        </p>
      </div>
    </n-modal>

    <!-- 画布插入点（P1-6）已按用户 2026-10-30 要求下线：缝隙「+」浮动易误点、蓝框还会穿过浮层。
         组件 CanvasInsertPoint.vue 保留（未删），如需恢复取消下面这行注释即可。
    <CanvasInsertPoint /> -->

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
              <!-- 日志清空入口：clearLog/listLogKeys 早就写好了但一直没入口（日志按文章分组存 localStorage，会累积） -->
              <n-popconfirm @positive-click="clearAllOpLog">
                <template #trigger>
                  <n-button size="small" :disabled="!opLogKeyCount" :title="`清空全部操作日志（${opLogKeyCount} 组）`"><SgIcon name="delete"/> 清日志</n-button>
                </template>
                清空全部 {{ opLogKeyCount }} 组操作日志？导出过的文件不受影响，此操作不可恢复。
              </n-popconfirm>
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
              <n-button @click="openStyleApply" size="small"><SgIcon name="templates"/> 套用风格</n-button>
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

          <!-- 风格库：把「风格库」里学到的排布套到当前文章（整篇替换，可一步撤销） -->
          <n-modal v-model:show="showStyleApply" preset="card" title="套用风格"
                   style="width: 560px; max-height: 78vh;">
            <p class="st-hint">
              用风格库里学到的<b>排布</b>重排当前文章。<b>内容不动</b>，只改字号/行距/段距/圆角/是否卡片化/配色。
              执行后可 Ctrl+Z 一步撤回。
            </p>
            <div class="st-row">
              <span>随机种子</span>
              <n-input-number v-model:value="styleSeed" :min="0" :max="999" size="small" style="width:110px" />
              <n-button size="tiny" @click="styleSeed = Math.floor(Math.random() * 1000)">换一个</n-button>
            </div>
            <n-spin :show="loadingStyles">
              <div v-if="!styleProfiles.length" class="st-empty">
                还没有风格。去左侧「风格库」粘几条推文链接建一份。
              </div>
              <div v-for="p in styleProfiles" :key="p.id" class="st-card">
                <div class="st-card-main">
                  <div class="st-name">{{ p.name }}</div>
                  <div class="st-meta">
                    {{ p.docs }} 篇 · 结构稳定度 {{ p.stability ?? '—' }} ·
                    <span v-for="(v, k) in p.facets" :key="k" class="st-f" :class="{ on: v }">{{ facetLabel(k) }}</span>
                  </div>
                </div>
                <n-button size="small" type="primary" :loading="applyingStyle === p.id"
                          @click="applyStyleProfile(p)">套用</n-button>
              </div>
            </n-spin>
          </n-modal>

          <!-- 危险区：单独放最后，和上面隔开 -->
          <div class="ar-group ar-danger-zone">
            <n-popconfirm @positive-click="deleteArticle">
              <template #trigger><n-button size="small" class="cs-danger ar-del"><SgIcon name="delete"/> 删除这篇文章</n-button></template>
              确定删除这篇文章？
            </n-popconfirm>
          </div>
        </div>

        <div v-else class="rp-right" style="flex:1;overflow-y:auto;">
          <!--
            属性面板（v3.2 第 32 批重构）
            ────────────────────────────────────────────────────────────
            用户 2026-11-02：「我在输入过程中想改文字大小，属性那块并没有文字大小，
            文字相关属性都没了，只有右键才能调出来，那个太费劲了。把属性做全了——
            不只要包括文本框那些属性，文字的属性、图片的属性也都要做全。」

            **改之前的老毛病（别再犯）**：老代码用 `propsContext` 三选一
            （text / image / block / none）**整块替换**面板内容 —— 于是"选中积木"时
            propsContext='block'，文字组**整组消失**；只有在积木里选中一段字时才变成
            'text' 显示 FormatPanel。用户"选中块 → 想改字号"就永远看不到字号。

            **现在的结构**：选中任何积木 → 固定显示五组（内容 / 尺寸 / 外观 / 变换 / 动画），
            「内容」组里同时含**文字属性 + 图片属性**（有图才出图片段），不再靠上下文二选一。
            未选中 → 只显示文章级设置。有文本选区 → 「内容」组顶部多一条"只改选中字"的提示。
          -->
          <template v-if="!hasBlockSelection">
            <!-- 正文文字：不套积木也能改字号/字体/颜色/对齐（用户 2026-11-03：
                 「我在正常的文章里去写文字，这个文字是不可以被放大或者缩小调字号的，这个是一个很大的问题」）。
                 以前这个分支只有「文章背景 + 快捷键」两块，普通段落选中后右栏一片空白，
                 用户只能去右键找格式面板。现在直接把 FormatPanel 内嵌进来（它本来就是面板形态）。 -->
            <div class="rp-group">
              <div class="rp-group-h"><SgIcon name="writing" :size="13" /><span>正文文字</span>
                <span class="rp-fold-hint">{{ textSelected ? '作用于选中的文字' : '选中文字后可改' }}</span>
              </div>
              <div class="rp-art">
                <p v-if="!textSelected" class="rp-hint">
                  在正文里**框选一段字**（不用套积木），这里就能改字号、字体、颜色、对齐、行距、字距。
                </p>
                <FormatPanel :editor="editor" inline />
              </div>
            </div>
            <div class="rp-group">
              <div class="rp-group-h"><SgIcon name="doc" :size="13" /><span>文章</span></div>
              <div class="rp-art">
                <n-button size="small" @click="showBgPicker = true"><SgIcon name="bg" :size="12" /> 文章背景</n-button>
                <p class="rp-hint">点画布上的一块积木，这里就换成它的全部属性（文字 / 图片 / 尺寸 / 外观 / 变换 / 动画）。</p>
              </div>
            </div>
            <div class="rp-group">
              <div class="rp-group-h"><SgIcon name="props" :size="13" /><span>快捷键</span></div>
              <div class="rp-art">
                <n-button size="small" @click="showShortcuts = true">查看快捷键速查</n-button>
              </div>
            </div>
          </template>

          <template v-else>
            <!-- ① 内容：文字属性 + 图片属性（常驻，永远第一组） -->
            <div class="rp-group">
              <div class="rp-group-h rp-group-h--fold" @click="toggleRpFold('content')">
                <SgIcon name="writing" :size="13" /><span>内容 · 文字 / 图片</span>
                <span class="rp-fold-hint">{{ contentHint }}</span>
                <span class="rp-caret" :class="{ open: rpFold.content }">▸</span>
              </div>
              <div v-show="rpFold.content">
                <ContentProps @open-format="showFormatPanel = true" @edit-image="openImageEditor" />
              </div>
            </div>

            <!-- ② 尺寸与布局 -->
            <div class="rp-group">
              <div class="rp-group-h rp-group-h--fold" @click="toggleRpFold('size')">
                <SgIcon name="size" :size="13" /><span>尺寸与布局</span>
                <span class="rp-caret" :class="{ open: rpFold.size }">▸</span>
              </div>
              <div v-show="rpFold.size"><SizePanel /></div>
            </div>

            <!-- ③ 外观（背景/边框/圆角/阴影） -->
            <div class="rp-group">
              <div class="rp-group-h rp-group-h--fold" @click="toggleRpFold('fill')">
                <SgIcon name="fill" :size="13" /><span>外观</span>
                <span class="rp-caret" :class="{ open: rpFold.fill }">▸</span>
              </div>
              <div v-show="rpFold.fill"><ColorPanel /></div>
            </div>

            <!-- ④ 变换 -->
            <div class="rp-group">
              <div class="rp-group-h rp-group-h--fold" @click="toggleRpFold('transform')">
                <SgIcon name="rotate" :size="13" /><span>变换</span>
                <span class="rp-caret" :class="{ open: rpFold.transform }">▸</span>
              </div>
              <div v-show="rpFold.transform"><TransformPanel /></div>
            </div>

            <!-- ⑤ 动画 -->
            <div class="rp-group">
              <div class="rp-group-h rp-group-h--fold" @click="toggleRpFold('anim')">
                <SgIcon name="anim" :size="13" /><span>动画</span>
                <span class="rp-fold-hint">入场 / 循环 / 悬停</span>
                <span class="rp-caret" :class="{ open: rpFold.anim }">▸</span>
              </div>
              <div v-show="rpFold.anim"><AnimPanel /></div>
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
  <ScratchStudio ref="scratchStudioRef" v-model:visible="scratchStudioVisible"
                 :needs-board="scratchNeedsBoard" @create-board="onCreateScratchBoard"
                 @applied="saveArticle" />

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
import AnimPanel from '../components/AnimPanel.vue'
// 画布插入点已下线（用户 2026-10-30）：组件文件保留，恢复时取消下行注释并启用模板里的 <CanvasInsertPoint />
// import CanvasInsertPoint from '../components/CanvasInsertPoint.vue'
import ScratchStudio from '../components/ScratchStudio.vue'
import ContextToolbar from '../components/tiptap/ContextToolbar.vue'
import { startDrag } from '../utils/dragEngine.js'
import { clampNested } from '../utils/nestedFit.js'
import { placeOverlay, placeAabb, readTransform, tfOf, toLocalDelta, frameSize, isBareContent, isPointInsideVisual, FRAME_PAD } from '../utils/overlayPlace.js'
import PptStudio from '../components/PptStudio.vue'
import LayersPanel from '../components/LayersPanel.vue'
import GalleryPicker from '../components/GalleryPicker.vue'
import ImageEditModal from '../components/ImageEditModal.vue'
import FormatPanel from '../components/tiptap/FormatPanel.vue'
import ContentProps from '../components/ContentProps.vue'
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
import { fmtDate } from '../utils/datetime.js'
import { parseSectionHtml, collectSectionTree, getByPath, rebuildSections, cleanupEmptyParagraphs, replaceImgSrcInHtml, serializeSectionData, domToSectionPath } from '../components/tiptap/sectionTree.js'
import { useEditorStore } from '../stores/editor'
import { log, load as loadLog, downloadLog, clearLog, listLogKeys, setCurrentArticle, removeArticleLog } from '../utils/opLog.js'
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
// 文章里还没有画板时：工作台提示用户「要不要新建」，而不是悄悄插一块
const scratchNeedsBoard = ref(false)
// 格式工具栏「⋯」展开状态（单行收纳：不常用功能收在这里，避免 flex-wrap 折行把画布顶高）
const tfMoreOpen = ref(false)
function closeTfMore(e) {
  if (!e.target || !e.target.closest || !e.target.closest('.tf-more-wrap')) tfMoreOpen.value = false
}
onMounted(() => document.addEventListener('click', closeTfMore))
onBeforeUnmount(() => document.removeEventListener('click', closeTfMore))
// 属性面板里的「动画」组默认收起（尺寸/变换更常用，动画按需展开）
// 属性面板分组展开记忆（P3-2）：尺寸/外观/变换/动画/图片各自记，刷新后保持。
// 默认：动画收起（内容长、平时不看），其余展开（原来的观感不变）。
// 键名与 user_settings 镜像一致 → 清偏好时两端一起清（pitfalls 69⑧）。
const RP_FOLD_DEFAULT = { content: true, image: true, size: true, fill: true, transform: true, anim: false }
function loadRpFold() {
  try {
    const raw = localStorage.getItem('cs_rp_fold')
    if (raw) return { ...RP_FOLD_DEFAULT, ...JSON.parse(raw) }
  } catch {}
  return { ...RP_FOLD_DEFAULT }
}
const rpFold = ref(loadRpFold())
function toggleRpFold(key) {
  rpFold.value = { ...rpFold.value, [key]: !rpFold.value[key] }
  try { localStorage.setItem('cs_rp_fold', JSON.stringify(rpFold.value)) } catch {}
}
const scratchStudioRef = ref(null)

// 动画画板积木：点击"SVG 动画"时新建，动画在这块画板上制作（独立积木，与其他内容分开）
// 自带 data-anim scene 标记：创建即 scene 积木（工作台能识别、空白时显示提示）
const ANIM_BOARD_HTML = `<section data-anim="{&quot;type&quot;:&quot;scene&quot;,&quot;layers&quot;:[]}" style="margin:12px 0;padding:48px 20px;background:#f7f9fc;border:2px dashed #1a73e8;border-radius:12px;text-align:center;color:#1a73e8;font-size:15px;min-height:200px;">
  <svg viewBox="0 0 24 24" width="30" height="30" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" style="display:block;margin:0 auto 6px;"><rect x="3" y="8" width="18" height="12" rx="2"/><path d="M3 12h18M8 8l2-4M16 8l-2-4M12 8L10 4"/></svg>
  动画画板<br>
  <span style="font-size:11px;color:#999;line-height:1.8;">双击此处编辑内容（文字/图片）· 用右侧「SVG 动画」工作台制作动画</span>
</section>`

// 积木式 SVG 画板积木（Scratch：图层=角色，各自积木脚本）
// 尺寸：宽 = 画布宽（工作台里可调，直接进文章），不加 aspect-ratio —— 高度由内部 svg 的
// viewBox 自然撑出（两个高度来源会互相打架：一加 padding/边框 svg 就超出壳被裁，看着像"偏出去"）。
// max-width:100% 只做手机窄屏兜底。
const SVG_BOARD_HTML = `<section data-anim="{&quot;type&quot;:&quot;scratchboard&quot;,&quot;layers&quot;:[]}" style="position:relative;box-sizing:border-box;width:640px;max-width:100%;overflow:hidden;background:#ffffff;border-radius:8px;border:1px dashed #1a73e8;">
  <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" style="display:block;margin:0 auto 6px;"><path d="M4 9h16v11H4z"/><path d="M4 13h16M9 9v4M15 9v4M9 20v-3M15 20v-3"/></svg>
  积木动画画板（打开工作台添加角色/搭积木）
</section>`

/** 「动画画板」积木类型（工作台能编辑的） */
const BOARD_ANIM_TYPES = ['scratchboard', 'scene', 'svgboard']

/** 打开工作台前先确定「编辑哪块画板」——只做定位，不动文章内容 */
function locateBoard(ed) {
  const dom = editorStore.activeSectionDom
  if (dom && document.body.contains(dom)) {
    try {
      const dp = domToSectionPath(ed, dom)
      if (dp) {
        const node = getByPath(collectSectionTree(ed), dp.path)
        if (node && node.anim && BOARD_ANIM_TYPES.includes(node.anim.type)) {
          return { dom, pos: dp.topPos, path: dp.path, node }
        }
      }
    } catch {}
  }
  // 没选中画板 → 在文章里找一个现成的（顶层积木，文档顺序第一个）
  try {
    const tree = collectSectionTree(ed)
    const hit = tree.find((t) => t.anim && BOARD_ANIM_TYPES.includes(t.anim.type))
    if (hit) {
      let el = null
      try {
        const d = ed.view.nodeDOM(hit.pos)
        el = d && d.tagName === 'SECTION' ? d : (d ? d.closest?.('section') : null)
      } catch {}
      return { dom: el, pos: hit.pos, path: null, node: hit }
    }
  } catch {}
  return null
}

function selectBoard(ed, hit) {
  if (!hit) return
  editorStore.activeSectionPos = hit.pos
  editorStore.activeSectionPath = hit.path && hit.path.length > 1 ? hit.path : null
  if (hit.dom) {
    editorStore.activeSectionDom = hit.dom
    // 画板在视口外时（长文章很常见）滚进来，否则用户打开工作台后
    // 关掉浮窗还是看不到自己刚编辑的那块。nearest = 已在视野内就不动。
    try { hit.dom.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) } catch {}
  }
}

/**
 * 打开积木动画工作台。
 *
 * ⚠️ 这里原来有个「点开工具就偷偷改文章」的副作用：没选中画板就
 * insertSectionNode(SVG_BOARD_HTML, '积木画板') —— 用户只是想打开工具看一眼，
 * 文章里就多出一块蓝虚线画板。改成三步：
 *   ① 选中的是画板 → 编辑它；
 *   ② 没选中但文章里有 → 定位到那一块（不改内容）；
 *   ③ 一个都没有 → 只开工作台，要不要新建由用户在工作台里点。
 */
function openAnimStudio() {
  const ed = editor.value
  if (!ed) return
  const hit = locateBoard(ed)
  if (hit) {
    selectBoard(ed, hit)
    scratchNeedsBoard.value = false
    scratchStudioVisible.value = true
    log('SCRATCH_OPEN_BOARD', { pos: hit.pos })
    return
  }
  scratchNeedsBoard.value = true
  scratchStudioVisible.value = true
  log('SCRATCH_OPEN_NO_BOARD', {})
}

/** 工作台里点「在文章里插入画板」→ 现在才动文章；插完把新画板载入工作台 */
async function onCreateScratchBoard() {
  const ed = editor.value
  if (!ed) return
  const res = insertSectionNode(SVG_BOARD_HTML, '积木画板')
  const pos = typeof res === 'number' ? res
    : (res && typeof res === 'object' && typeof res.pos === 'number' ? res.pos : null)
  if (pos === null) { message.warning('插入画板失败，请重试'); return }
  editorStore.activeSectionDom = null
  editorStore.activeSectionPos = pos
  editorStore.activeSectionPath = null
  scratchNeedsBoard.value = false
  await nextTick()
  const hit = locateBoard(ed)
  if (hit) selectBoard(ed, hit)
  try { scratchStudioRef.value?.reloadBoard?.() } catch {}
  log('SCRATCH_CREATE_BOARD', { pos })
}

// 右侧面板标签页：组件 / 图库（图库并入右侧，点图换图时自动跳到图库页）
const rightTab = ref('components')
/**
 * 属性面板入口（2026-11-02 第二次修复）
 *
 * 用户原话：「我布局里面会写文字，文字我在输入过程中想改一下大小，
 * 我发现在属性那块并没有文字的大小，文字相关属性都没了，只有右键才能调出来」。
 * 属性本身第 32 批就做全了（字号/字体/颜色/样式/对齐/行距/字距/缩进 + 图片段），
 * 真因是**入口**：右栏默认停在「组件」，选中积木不切过去 → 用户看到组件库 → 以为属性没了。
 *
 * 两条入口：
 *   ① 双击进积木内部编辑（blockEditing）→ 本 watch 切「属性」；
 *   ② 点画布 / 点青框选中积木 → selectSection() 里直接切（点同一块时 dom 引用不变，
 *      watch 不触发，必须写在动作里）。
 *
 * ⚠️ 千万别再加 watch(activeSectionDom) 兜底 —— 试过，它会把**插入组件**也当成"选中"：
 *    组件库里连点两次插入，第一次插完 tab 跳去属性页、卡片从 DOM 消失、第二次点空
 *    （_e2e_custom_component C7/C8/C9 就是这么红的）。插入是"往文章里加东西"，
 *    不该抢走组件库。
 */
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
// 有没有"选中一块积木"（顶层 pos 或嵌套 path 任一有值）。
// 注意 pos=0 是合法值，只能用 null/undefined 判空。
const hasBlockSelection = computed(() => {
  if (editorStore.activeSectionPath && editorStore.activeSectionPath.length) return true
  const p = editorStore.activeSectionPos
  return p !== null && p !== undefined
})
const propsContext = computed(() => {
  if (textSelected.value) return 'text'
  const dom = editorStore.activeSectionDom
  if (dom) {
    const isImg = dom.querySelector && dom.querySelector('img')
    return isImg ? 'image' : 'block'
  }
  // 属性面板现在不按 context 分叉（内容组常驻），但保留这个信号给别处用
  if (editorStore.activeSectionPos !== null && editorStore.activeSectionPos !== undefined) return 'block'
  return 'none'
})

/** 「内容」组表头右侧的一句话提示（有图 / 纯文字 / 容器） */
const contentHint = computed(() => {
  const data = editorStore.getActiveSectionData ? editorStore.getActiveSectionData() : null
  if (!data) return ''
  const html = typeof data.html === 'string' ? data.html : ''
  const hasImg = /<img\b|sg-img-ph/i.test(html)
  const hasKid = Array.isArray(data.children) && data.children.length > 0
  if (hasImg && hasKid) return '文字 + 图片 + 子积木'
  if (hasImg) return '文字 + 图片'
  if (hasKid) return '作用于框内全部文字'
  return '文字'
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

// ===== 进入容器（P2-3b drill-in）：只看一层，治"嵌套眼花" =====
// 纯视觉：drillPath 有值 → .ProseMirror 加 drill-active，把"祖先链 + 目标 + 目标子孙"保留、
// 其余 section 打 data-drill-dim（变暗 + 不可点）。不碰数据模型/撤销栈/Tiptap 状态。
const drillCrumbs = computed(() => {
  const p = editorStore.drillPath
  if (!p || !p.length || !editor.value) return []
  const tree = collectSectionTree(editor.value)
  const out = [{ path: null, label: '正文' }]
  for (let i = 1; i <= p.length; i++) {
    const sub = p.slice(0, i)
    const node = getByPath(tree, sub)
    const txt = node && node.html ? String(node.html).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim() : ''
    out.push({ path: sub, label: txt ? txt.slice(0, 8) : '容器' })
  }
  return out
})
let drillRAF = 0
function scheduleDrill() {
  if (drillRAF) return
  drillRAF = requestAnimationFrame(() => { drillRAF = 0; applyDrill() })
}
function applyDrill() {
  const wrap = document.querySelector('.ProseMirror')
  if (!wrap) return
  // 先清旧标记（进入→退出→再进入不残留）
  wrap.classList.remove('drill-active')
  wrap.querySelectorAll('[data-drill-keep]').forEach((el) => el.removeAttribute('data-drill-keep'))
  wrap.querySelectorAll('[data-drill-dim]').forEach((el) => el.removeAttribute('data-drill-dim'))
  const p = editorStore.drillPath
  if (!p || !p.length) return
  const target = editorStore.resolveDomByPathExact ? editorStore.resolveDomByPathExact(p) : null
  if (!target || !document.body.contains(target)) return // DOM 还没落定 → 观察器/下次事件再试
  wrap.classList.add('drill-active')
  wrap.querySelectorAll('section').forEach((s) => s.setAttribute('data-drill-dim', ''))
  const keep = new Set()
  keep.add(target)
  target.querySelectorAll('section').forEach((s) => keep.add(s))
  let a = target.parentElement
  while (a && a !== wrap) { if (a.tagName === 'SECTION') keep.add(a); a = a.parentElement }
  keep.forEach((s) => { s.removeAttribute('data-drill-dim'); s.setAttribute('data-drill-keep', '') })
}
function gotoDrill(path) {
  editorStore.drillPath = path && path.length ? [...path] : null
  if (path && path.length) {
    const dom = editorStore.resolveDomByPathExact ? editorStore.resolveDomByPathExact(path) : null
    if (dom) {
      editorStore.activeSectionPath = path.length > 1 ? [...path] : null
      if (editorStore.activeSectionPos == null) editorStore.activeSectionPos = null
      editorStore.activeSectionDom = dom
    }
  }
  scheduleDrill()
}
function exitDrill() { editorStore.drillPath = null; scheduleDrill() }
function onDrillKeydown(e) {
  if (e.key !== 'Escape' || !editorStore.drillPath) return
  if (isBlockEditing && isBlockEditing()) return // 编辑态先让文本编辑退出，再退 drill
  e.preventDefault(); e.stopPropagation()
  exitDrill()
}
watch(() => editorStore.drillPath, () => scheduleDrill())

/**
 * 布局模式（P2-3）：开 → 给画布所有**容器**描一圈淡线，让你一眼看出"这里能装东西"。
 *
 * 用 `.ProseMirror.sg-layout-mode` 一个 class 承载，样式走 `:has()`：
 * 只有"里面还有 section 的 section"才是容器（叶块描线只会更吵）。
 * 纯视觉，`outline` 不参与布局 → 绝不动文档几何。
 */
function applyLayoutMode(on) {
  const wrap = document.querySelector('.ProseMirror')
  if (!wrap) return
  wrap.classList.toggle('sg-layout-mode', !!on)
}
watch(() => editorStore.layoutMode, (v) => {
  applyLayoutMode(v)
  // 重画选中框：updateOverlayOnScroll 在 onMounted 闭包里，这里走它已经在监听的事件
  try { window.dispatchEvent(new Event('scroll')) } catch {}
})
let drillObserver = null
onMounted(() => {
  const tryObserve = () => {
    const wrap = document.querySelector('.ProseMirror')
    if (!wrap) { setTimeout(tryObserve, 300); return }
    if (drillObserver) return
    // 结构重渲染会换掉 DOM 标记 → 观察 childList 重打（改属性不触发，无回环）
    drillObserver = new MutationObserver(() => { if (editorStore.drillPath) scheduleDrill() })
    drillObserver.observe(wrap, { childList: true, subtree: true })
  }
  tryObserve()
  window.addEventListener('keydown', onDrillKeydown, true)
})
onBeforeUnmount(() => {
  if (drillObserver) { drillObserver.disconnect(); drillObserver = null }
  if (drillRAF) { cancelAnimationFrame(drillRAF); drillRAF = 0 }
  window.removeEventListener('keydown', onDrillKeydown, true)
})

const showFormatPanel = ref(false)
const showShortcuts = ref(false)

// ── 导入 HTML（第 63 批）────────────────────────────
const showImport = ref(false)
const impHtml = ref('')
const impTitle = ref('')
const impSplit = ref(false)
const impBusy = ref(false)
const impReport = ref(null)
const impBlocks = ref([])

function fmtKB(n) {
  if (!n) return '0'
  return n > 1024 * 1024 ? (n / 1024 / 1024).toFixed(1) + 'MB' : Math.round(n / 1024) + 'KB'
}

function openImport() {
  impHtml.value = ''
  impTitle.value = ''
  impSplit.value = false
  impReport.value = null
  impBlocks.value = []
  showImport.value = true
}

async function doImport(dryRun) {
  const html = impHtml.value.trim()
  if (!html) { message.warning('先把 HTML 粘进来'); return }
  if (html.length > 3_000_000) { message.warning('内容超过 3MB，先精简一下'); return }
  impBusy.value = true
  try {
    const r = await axios.post('/api/articles/import-html', {
      html,
      title: impTitle.value.trim(),
      dry_run: dryRun,
      split: impSplit.value,
    })
    impReport.value = r.data.report
    impBlocks.value = r.data.blocks || []
    if (dryRun) {
      message.success(`体检完成：${r.data.report.sections} 个块，体积 -${r.data.report.shrink_pct}%`)
    } else {
      message.success(`已导入「${r.data.title}」`)
      showImport.value = false
      await loadArticles()            // 刷新左侧列表
      if (r.data.id) await loadArticle(r.data.id)
    }
  } catch (e) {
    message.error(e?.response?.data?.detail || '导入失败')
  } finally {
    impBusy.value = false
  }
}
// 快捷键速查表（D7 遗留项）：全部来自 KeyboardShortcuts.js + 各处 addEventListener 的实际绑定
const SHORTCUT_GROUPS = [
  { title: '通用', rows: [['Ctrl+S', '保存文章'], ['Ctrl+Z / Ctrl+Shift+Z', '撤销 / 重做（自动分辨文字还是积木）'], ['Ctrl+F', '查找替换'], ['Esc', '关闭当前面板 / 退出编辑']] },
  { title: '积木', rows: [['单击', '选中积木'], ['双击', '进入框内编辑文字'], ['Ctrl+C / X / V', '复制 / 剪切 / 粘贴积木'], ['Delete', '删除选中积木'], ['Ctrl+↑', '选中上一层（外层容器）'], ['Ctrl+Shift+↑', '选中外层并显示青色父框'], ['Alt+↑ / ↓', '上移 / 下移一位']] },
  { title: '画布', rows: [['Ctrl+滚轮', '缩放字号'], ['拖手柄', '改宽高（旋转块的角/上下 = 等比缩放）'], ['Shift+拖', '步长 ×10'], ['空格+拖', '平移画布']] },
  { title: 'SVG 动画工作台', rows: [['Delete', '删除选中图层'], ['Ctrl+Z / Ctrl+Shift+Z', '工作台内撤销 / 重做'], ['Esc', '全屏 → 浮窗 → 关闭']] },
]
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
      // 含"转过/缩放过"的子积木 → 绝不能整块隐藏（旋转后的外接框必然超出固定高度）。
      // ⚠️ 也要看**自己**：被旋转的可能就是这一块（`el` 上有 `.sg-tf`），
      //    `querySelector` 只查后代，漏掉自己会导致"自己一转就被判超界 → 整块 display:none"
      //    （用户 2026-10-31 实测：缩小后再转，内容直接没了，cls = "sg-tf sg-fit-hide"）。
      if (el.classList.contains('sg-tf') || el.querySelector('.sg-tf')) return
      if (el.scrollHeight > el.clientHeight + 1) el.classList.add('sg-fit-hide')
    }
  })
}

// 文章数据
const articles = ref([])
// 列表分流：正常文章 / 废稿（回收站）
const normalArticles = computed(() => articles.value.filter(a => a.status !== 'trash'))
const trashArticles = computed(() => articles.value.filter(a => a.status === 'trash'))

// ===== 第 46 批：文章查询 + 批量管理（参考资源管理器：先筛结果，再对结果批量操作）=====
// 221 篇全量拉到前端，本地过滤最省事也最跟手，还能保持文件夹树/拖拽/右键菜单不动。
const articleQuery = ref('')
const filteredNormalArticles = computed(() => {
  const q = articleQuery.value.trim().toLowerCase()
  if (!q) return normalArticles.value
  return normalArticles.value.filter(a => {
    if (String(a.title || '').toLowerCase().includes(q)) return true
    // 纯数字按编号前缀匹配（按名字或编号找文件的习惯）
    if (/^\d+$/.test(q) && String(a.id).startsWith(q)) return true
    return false
  })
})
const batchMode = ref(false)
const selectedArticles = ref(new Set())
const batchTargetFolder = ref('')
function toggleBatchMode() {
  batchMode.value = !batchMode.value
  if (!batchMode.value) selectedArticles.value = new Set()
}
function toggleSelectArticle(id) {
  const s = new Set(selectedArticles.value)
  s.has(id) ? s.delete(id) : s.add(id)
  selectedArticles.value = s
}
function selectAllArticles() {
  // 全选的是**当前查询结果**，所以查到的文章天然可批量管理
  selectedArticles.value = new Set(filteredNormalArticles.value.map(a => a.id))
}
async function batchMoveArticles() {
  const ids = [...selectedArticles.value]
  if (!ids.length || batchTargetFolder.value === '') return
  const folderId = batchTargetFolder.value === 'root' ? null : Number(batchTargetFolder.value)
  try {
    await axios.post('/api/folders/move-articles', { article_ids: ids, folder_id: folderId })
    await Promise.all([loadFolders(), loadArticles()])
    if (folderId != null) expandFolder(folderId)
    selectedArticles.value = new Set()
    message.success(`已移动 ${ids.length} 篇文章`)
  } catch { message.error('批量移动失败') }
}
async function batchDeleteArticles() {
  const ids = [...selectedArticles.value]
  if (!ids.length) return
  // 软删除：绝不带 hard 参数（backend/routes/article.py 明确「UI 永远不暴露硬删」）
  for (const id of ids) {
    try { await axios.delete(`/api/articles/${id}`) } catch { /* 单篇失败继续 */ }
  }
  if (currentId.value && ids.includes(currentId.value)) backToArticleList()
  await loadArticles()
  selectedArticles.value = new Set()
  message.success(`已将 ${ids.length} 篇移到废稿（废稿区可恢复）`)
}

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
  // 查询时退化成"搜索结果平铺"（和 Windows 资源管理器搜索结果一样，不再按文件夹分组）
  if (articleQuery.value.trim()) {
    return filteredNormalArticles.value.map(a => ({ type: 'article', ...a, depth: 0 }))
  }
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
// 文档代次（防竞态）：新建 / 打开 / 回列表都 +1，异步加载回来发现代次变了就丢弃。
let docSeq = 0
// 用户是否已经主动切过文章（点列表 / 新建 / 回列表 / 导入）。
// 首屏的 loadArticles 会按 ?open 自动恢复上一篇；一旦用户自己动了，
// 后续的列表刷新就绝不能再把"上一次打开的那篇"拉回来盖掉用户的选择。
let userActed = false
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

// 「写完 box」钩子的注销函数（onCreate 注册，onBeforeUnmount 注销，防重复注册）
let offAfterBoxWrite = null
// 「超出纸宽被收窄」提示的监听句柄（onCreate 注册，onBeforeUnmount 注销）
let onPaperClamp = null
// 选中蓝框 overlay 生命周期引用（onCreate 创建，onBeforeUnmount 清理，防幽灵选中）
let overlayEl = null
let overlayAabbEl = null // 第二套框：占位框（虚线、轴对齐），只在有旋转/镜像时显示
let overlayParentEl = null // 第三套框（P2-1）：所在容器（青色虚线），只在选中嵌套积木时显示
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
// 第 46 批：拖拽期间的「轻量覆盖层」开关。
// 以前有两条互相打架的几何管线：① preview() 每帧调 updateOverlayOnScroll（rAF），
// ② 200ms 定时器同步跑 syncFitHide + fitTfHeights + placeOverlay + isTightFrame。
// isTightFrame 会 TreeWalk 全篇文本节点、对每个 img/svg 取 getBoundingClientRect，
// fitTfHeights 又强制同步布局 —— SVG 画板一多就每帧几十毫秒，拖起来明显滞后。
let dragging = false
let dragTight = null            // 拖拽开始算一次的 isTightFrame 结果，别每帧重算
let dragStartedAt = 0           // 看门狗：onEnd 万一没触发，别让轻量模式卡死覆盖层刷新
function hideOverlays() {
  if (overlayRAF) { cancelAnimationFrame(overlayRAF); overlayRAF = null }
  if (overlayEl) overlayEl.style.display = 'none'
  if (overlayAabbEl) overlayAabbEl.style.display = 'none'
  if (overlayParentEl) overlayParentEl.style.display = 'none'
}

/**
 * 选中积木的**所在容器**（P2-1 双色框）。
 *
 * 结构是 `section.parent > .sg-view > section.child`，所以从子块往上找最近的一个
 * `section` 就是父容器（`.sg-view` 自己不是 section）。顶层积木没有父容器 → null。
 * 必须再加一道「在 .ProseMirror 里」的护栏：编辑器外面还有若干 section 包裹层。
 */
function parentSectionOf(el) {
  if (!el || !el.parentElement) return null
  const sec = el.parentElement.closest ? el.parentElement.closest('section') : null
  if (!sec) return null
  const root = document.querySelector('.ProseMirror')
  if (!root || !root.contains(sec)) return null
  return sec
}

/**
 * 画「所在容器」青框（P2-1）。
 *
 * 只在"选中的是嵌套积木 + 没关掉这个视图开关"时出现；顶层积木没有容器，直接隐藏。
 * 用外壳 rect（不是内容层）作框：这一圈回答的是"它占的那块地方在哪"，
 * 容器转过/缩放过时外壳本身就是自适应后的占位矩形，语义正好。
 */
function placeParentFrame(childEl) {
  const box = overlayParentEl
  if (!box) return
  if (!editorStore.showParentFrame) { box.style.display = 'none'; return }
  const parent = parentSectionOf(childEl)
  if (!parent) { box.style.display = 'none'; return }
  const host = overlayHost && overlayHost !== document.body ? overlayHost : null
  const r = parent.getBoundingClientRect()
  if (!r.width || !r.height) { box.style.display = 'none'; return }
  let left = r.left
  let top = r.top
  if (host) {
    const c = host.getBoundingClientRect()
    left = left - c.left + host.scrollLeft
    top = top - c.top + host.scrollTop
  }
  box.style.display = 'block'
  box.style.left = Math.round(left) + 'px'
  box.style.top = Math.round(top) + 'px'
  box.style.width = Math.round(r.width) + 'px'
  box.style.height = Math.round(r.height) + 'px'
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
      // 导出管线（含 scale→字号折算）挂出来给探针直接调，省得靠点 UI 下载文件
      window.__sgFormatHtml = formatArticleHtml
      // 嵌套传导（nestedFit）也挂出来：规则 8/14 这类"只在特定输入下才触发"的条文
      // 靠点 UI 很难稳定复现，探针直接调函数才能逐条断言（第 39 批）
      window.__sgClampNested = (target) => clampNested(editorStore, (k, v) => console.log('[NF]', k, v), target)
      // 组件库插入的落点（探针用）：走的就是组件库那条 `insertDataNearSelection`
      window.__sgInsertData = (data) => {
        const topCount = collectSectionTree(editor).length
        return insertDataNearSelection(data, topCount)
      }
    }
    editorStore.setEditor(editor)
    updateCharCount(editor)
    // 布局模式是持久化偏好：上次开着 → 进来就得是开着的（class 只加在 .ProseMirror 上，纯视觉）
    applyLayoutMode(editorStore.layoutMode)
    // 用户文本输入事务 → 标记最近操作=文本（Ctrl+Z 走 Tiptap history；积木操作由 pushUndo 标记 block）
    // 只在文档真的变了时才标记为“文本操作”（否则单击/选区变化会把积木撤销路由到 Tiptap，导致 Ctrl+Z 像是无效）
    // L2：onDocChanged 内部会自己判断"结构操作 / 撤销自身"并维护 textSteps（详见 store 注释）
    editor.on('transaction', ({ transaction }) => { if (transaction && transaction.docChanged) editorStore.onDocChanged() })
    installHistoryGuard(editor, editorStore)
    
    // 创建一个覆盖层，用于显示选中的 section
    // 先清理历史残留的幽灵覆盖层（旧版本切页未清理，避免叠加）
    document.querySelectorAll('#section-overlay, #section-overlay-aabb, #section-overlay-parent').forEach(el => el.remove())
    const overlay = document.createElement('div')
    overlayEl = overlay
    overlay.id = 'section-overlay'
    // ⚠️ 层级阶梯（用户 2026-10-31 拍板，别再往上抬）：
    //   画布内容（含自由定位积木的 box.free.z，一般 ≤100）
    //   < 选中框（实线 500 / 虚线内框 490）
    //   < 画布内浮动层（drill 面包屑 600…）
    //   < 顶部工具条 / 尺寸浮层 / 右键菜单 / 各种弹窗（9997+ / 99990+）
    // 蓝框只允许在白纸内容之上；**任何浮层、面板、边框都必须比它高**，
    // 否则选中框会从面板里穿出来（既难看又挡点击）。
    overlay.style.cssText = 'position:absolute;pointer-events:none;z-index:500;border:2px solid #1a73e8;border-radius:6px;display:none;'
    // 第二套框：**占位框（外接矩形 / AABB）**，轴对齐、虚线，只在积木被旋转/镜像时出现。
    // 为什么要两套（对齐 PS 的做法，见 docs/v3.1-block-layout-model.md §8.7）：
    //   · 实线框 = 变换框，跟着积木转 —— 它是**操作坐标系**，必须和积木同向，否则手柄方向感就废了
    //   · 虚线框 = 占位框，永远方正 —— 它回答"这块实际吃了多少地方、会不会压到邻居"
    // 两者各答一个问题，不共用一套几何，也不随"你在干什么"变形。
    const overlayAabb = document.createElement('div')
    overlayAabbEl = overlayAabb
    overlayAabb.id = 'section-overlay-aabb'
    overlayAabb.style.cssText = 'position:absolute;pointer-events:none;z-index:490;border:1px dashed rgba(26,115,232,.45);border-radius:2px;display:none;'
    // ── 第三套框（P2-1 双色框）：**所在容器**，青色虚线、轴对齐，只在选中嵌套积木时出现 ──
    // 三套框各答一个问题，互不抢语义：
    //   · 蓝色实线 + 8 手柄 = **操作对象**（上移/删除/复制作用于它，跟着内容转）
    //   · 蓝色虚线         = **占位框**（这块实际吃了多少地方，永远方正）
    //   · 青色虚线         = **所在容器**（它属于谁；点框边即可切到容器）
    // 层级 480（低于另外两套）：它只是"背景关系"，任何时候都不许盖住操作对象和手柄。
    const overlayParent = document.createElement('div')
    overlayParentEl = overlayParent
    overlayParent.id = 'section-overlay-parent'
    overlayParent.style.cssText = 'position:absolute;pointer-events:none;z-index:480;border:1.5px dashed rgba(13,148,136,.8);border-radius:4px;display:none;box-sizing:border-box;'
    // 只有贴着容器边框的 6px 窄条可点（中间整体 pointer-events:none）：
    // 既能"点一下切到容器"，又绝不吃掉被选中积木自身的点击/拖拽。
    overlayParent.innerHTML =
      ['t', 'b', 'l', 'r'].map((k) => {
        const pos = {
          t: 'left:0;right:0;top:-3px;height:6px;cursor:pointer;',
          b: 'left:0;right:0;bottom:-3px;height:6px;cursor:pointer;',
          l: 'top:0;bottom:0;left:-3px;width:6px;cursor:pointer;',
          r: 'top:0;bottom:0;right:-3px;width:6px;cursor:pointer;',
        }[k]
        return `<div data-ph="${k}" title="点击选中所在容器" style="position:absolute;${pos}pointer-events:auto;background:transparent;"></div>`
      }).join('') +
      '<div data-ph-tag="1" style="position:absolute;left:-2px;top:-16px;font-size:10px;line-height:15px;padding:0 5px;border-radius:3px;background:#0d9488;color:#fff;white-space:nowrap;pointer-events:none;">所在容器</div>'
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
      // 有旋转/镜像时：内容型积木（纯文字/图片，含**嵌套**的）一律贴内容 →
      // 用户拍板"取最小旋转"：转的是字/图这些**有墨迹的主体**，不是外面那个空布局格子；
      // 嵌套块平时框是格子（拖栏宽基线靠它），但一旦在转，就该框住看得见的本体，否则"外框不跟内容走"。
      if (readTransform(el)) {
        if (el.querySelector('section')) return false          // 布局容器仍框整块
        return !!el.querySelector('img, svg, video, canvas') || !!(el.textContent || '').trim()
      }
      return isBareContent(el)
    }
    /**
     * 我亲手写过内联高度的外壳（第 39 批 · B13 收尾）。
     * 为什么要记：角度归零后 `tfValues()` 返回 null → section 上的 `.sg-tf` 类消失 →
     * 下面 `querySelectorAll('section.sg-tf')` 根本不会遍历到它 → 上一轮写进去的
     * `style.height` **永远留着**（实测 90° 转回 0° 后外壳还卡在 204px，正文底下凭空多出一大块空白，
     * 用户看到的就是"转回来以后这块变高了、把下面全推下去了"）。
     * 留着这个集合，每趟先把"不再带变换"的那些恢复成 auto。
     */
    const tfFittedSecs = new Set()
    /**
     * 外壳高度自适应（第 31 批，用户拍板）：
     * 内容层（.sg-view）在内部旋转/缩放后，外壳 section 要长到**刚好包住它** ——
     * 高度 = 内容层的外接矩形高。这样旋转不再把整块画成一个巨大的斜框，
     * 也不会顶出上/下边界；相邻积木照常被推开（布局真的变了，不是纯视觉）。
     * 手填过高度（box.h）的块不接管（那是用户自己钉死的裁切框）。
     */
    function fitTfHeights() {
      const root = document.querySelector('.ProseMirror')
      if (!root) return
      // 先清理：上一轮接管过、这次已经不带变换（角度归零 / 被删除）的外壳，把内联高度撤掉
      // ⚠️ 第 46 批补：还要撤掉内容层上的 --sg-dy。以前只清 sec.style.height，
      // 归零后 translateY 仍残留 → 视觉位置偏移（用户："调回去位置有所偏移"）。
      // 另：嵌套写入会走 rebuildSections 直接换掉 DOM，旧元素已 isConnected=false，
      // 集合里的引用清不到新元素 → 再对全场做一遍「不带 .sg-tf 就清 --sg-dy」兜底。
      for (const sec of [...tfFittedSecs]) {
        if (!sec.isConnected) { tfFittedSecs.delete(sec); continue }
        if (sec.classList.contains('sg-tf')) continue
        sec.style.height = ''
        const w0 = sec.querySelector(':scope > .sg-view')
        if (w0) w0.style.removeProperty('--sg-dy')
        tfFittedSecs.delete(sec)
      }
      root.querySelectorAll('section[data-box]').forEach(sec => {
        if (sec.classList.contains('sg-tf')) return
        const w0 = sec.querySelector(':scope > .sg-view')
        if (w0 && w0.style.getPropertyValue('--sg-dy')) w0.style.removeProperty('--sg-dy')
      })
      const secs = root.querySelectorAll('section.sg-tf')
      for (const sec of secs) {
        const wrap = sec.querySelector(':scope > .sg-view')
        if (!wrap) continue
        let b = null
        try { const a = sec.getAttribute('data-box'); b = a ? JSON.parse(a) : null } catch {}
        // 自己带变换（section 上有 .sg-tf）→ 数据里的 box.h 不算数（渲染时已被 mergeBoxStyle 丢掉），
        // 这里也必须照做，否则固定高会把旋转出来的内容裁掉。
        const selfTf = sec.classList.contains('sg-tf')
        if (b && b.h != null && b.h !== '' && !selfTf) {
          if (sec.style.height) sec.style.height = ''
          tfFittedSecs.delete(sec)
          continue
        }
        // ⚠️ 必须先回到 auto 再量：外壳是 flex 容器、内容层是它的子项（默认 stretch），
        // 拿"现在的高度"去量会量到我们上次写进去的值 → 自锁在第一次的 4px（实测踩过）。
        const prevH = sec.style.height
        sec.style.height = 'auto'
        // 叶块（图/字）：外框比内容外扩 FRAME_PAD，盒子也要跟着让出这一圈，
        // 否则外框会跑到盒子外面、看着像"框浮在块上"（用户 2026-10-31：两圈框要分得开）
        const isLeaf = !sec.querySelector('section')
        const rectH = Math.round(wrap.getBoundingClientRect().height)
        const layH = Math.round(wrap.offsetHeight) || rectH
        const h = rectH + (isLeaf ? FRAME_PAD * 2 : 0)
        if (!h) { sec.style.height = prevH; continue }
        // ── 垂直补偿（关键，2026-10-31 初版 / 2026-11-02 修订）──
        //    旋转/缩放绕 transform-origin 进行，外接框（AABB）中心不一定落在盒子正中，
        //    必须平移到盒子中间，否则上半截被顶到盒子上方、出画布被裁掉（"一加角度内容就没了"）。
        //    做法兼容任意 origin（含本批「对边锚定」缩放）：先把 --sg-dy 归零量一次 AABB，
        //    算出它相对盒子中心的偏移，再平移回去。用独立 translateY 属性 → 不影响布局、不引起自激。
        // ── 2026-11-02 补：对边锚定缩放（tf.ox/oy 非 50%）时，变换不动点 = transform-origin 那点，
        //    必须钉在屏幕原处（用户："旋转后放大右边卡不住、往两侧跑"）。原"重新居中"逻辑会把整块平移
        //    → 不动点漂移（实测 se 漂 39px、n 漂 309px）。故非居中锚定时**不再居中**，而是把不动点留在
        //    它的自然位（dy=0 时 = 内容层本地 origin 点），仅在"外接框顶出盒子上方会被裁掉"时才下推防裁。
        const secR = sec.getBoundingClientRect()
        const anchored = !!(b && b.tf && ((b.tf.ox && b.tf.ox !== '50%') || (b.tf.oy && b.tf.oy !== '50%')))
        let dy
        if (!anchored) {
          wrap.style.setProperty('--sg-dy', '0px')
          const r0 = wrap.getBoundingClientRect()
          const aabbCenterY = (r0.top - secR.top) + r0.height / 2
          const boxH = rectH + (isLeaf ? FRAME_PAD * 2 : 0)
          dy = Math.round(boxH / 2 - aabbCenterY)
          if (dy < 0) dy = 0
        } else {
          // 锚定：不动点留在自然位（dy=0），只在顶出盒子上方（aabbTopRel<0）时下推防裁
          wrap.style.setProperty('--sg-dy', '0px')
          const r0 = wrap.getBoundingClientRect()
          const aabbTopRel = r0.top - secR.top
          dy = aabbTopRel < 0 ? Math.round(-aabbTopRel) : 0
          if (dy < 0) dy = 0
        }
        const want = dy + 'px'
        if ((wrap.style.getPropertyValue('--sg-dy') || '') !== want) wrap.style.setProperty('--sg-dy', want)
        if (Math.abs((parseFloat(prevH) || 0) - h) > 1) sec.style.height = h + 'px'
        else sec.style.height = prevH
        tfFittedSecs.add(sec)   // 记下来，等它不带变换了才好撤回
      }
    }

    // ── 写完 box → 下一帧重算外壳高度/垂直补偿（第 39 批 · B13 收尾）──
    // 属性面板改角度/尺寸是**直写 store** 的，以前这条路径不会触发 fitTfHeights：
    // 外壳高度还停在没转时的值、`--sg-dy` 是 0，要等用户下次点画布（selectSection）
    // 或滚一下才突然长高/下移 —— 观感就是"转完没反应，点一下才动"。
    if (offAfterBoxWrite) { offAfterBoxWrite(); offAfterBoxWrite = null }
    offAfterBoxWrite = editorStore.onAfterBoxWrite
      ? editorStore.onAfterBoxWrite(() => {
          // 双 rAF：属性面板直写 store → PM 事务 → Vue/NodeView 重渲染是异步的，
          // 单帧时 DOM 可能还是旧节点，量到的又是改之前的几何（第 39 批踩过）。
          // 第二帧专门兜"嵌套路径 rebuildSections 整块换 DOM"的情况。
          requestAnimationFrame(() => {
            fitTfHeights()
            updateOverlayOnScroll()
            requestAnimationFrame(() => { fitTfHeights() })
          })
        })
      : null

    // 撤销/重做清了选中 → 立刻收框（store 无从调用这里的 hideOverlays，只能发事件）
    document.addEventListener('sg:hide-overlays', hideOverlays)

    // B17：内容超出白纸被自动收窄 → 明确告诉用户（不然"我填了 900 怎么变 583"更懵）
    onPaperClamp = (e) => {
      const d = (e && e.detail) || {}
      if (!d.to) return
      message.info(`超出白纸宽度，已自动收窄到 ${d.to}px（原 ${d.from}px）`, { duration: 2600 })
    }
    document.addEventListener('sg:paper-clamp', onPaperClamp)

    // 加左侧蓝色竖条 + 右上角标签
    overlay.innerHTML = '<div style="position:absolute;left:-1px;top:-1px;bottom:-1px;width:3px;background:#1a73e8;border-radius:3px 0 0 3px;"></div>' +
      // ⚠️ 「已选中」标签要**反向抵消**蓝框的变换，否则旋转后文字跟着歪/镜像
      // （placeOverlay 会往 overlay 上写 --sg-rot / --sg-fx / --sg-fy 三个变量）
      '<div style="position:absolute;top:-18px;right:4px;font-size:10px;color:#fff;background:#1a73e8;padding:1px 6px;border-radius:4px;line-height:16px;white-space:nowrap;' +
        'transform-origin:center;transform:scale(var(--sg-isx,1),var(--sg-isy,1)) rotate(calc(-1 * var(--sg-rot,0deg)));">已选中</div>' +
      // 8 向缩放手柄（PPT 式：拖边/角改大小）。宿主 overlay 是 pointer-events:none，所以手柄要 auto
      ['nw','n','ne','e','se','s','sw','w'].map((d) => {
        const cur = ({ nw: 'nwse-resize', n: 'ns-resize', ne: 'nesw-resize', e: 'ew-resize', se: 'nwse-resize', s: 'ns-resize', sw: 'nesw-resize', w: 'ew-resize' })[d]
        const pos = {
          nw: 'left:-6px;top:-6px;', n: 'left:50%;top:-6px;margin-left:-5px;', ne: 'right:-6px;top:-6px;',
          e: 'right:-6px;top:50%;margin-top:-5px;', se: 'right:-6px;bottom:-6px;', s: 'left:50%;bottom:-6px;margin-left:-5px;',
          sw: 'left:-6px;bottom:-6px;', w: 'left:-6px;top:50%;margin-top:-5px;',
        }[d]
        // 手柄反向抵消整体缩放 → 无论内容放多大，手柄始终 10px（否则 1.7 倍时手柄变成小块、难看）
        return `<div data-h="${d}" style="position:absolute;${pos}width:10px;height:10px;background:#fff;border:1.5px solid #1a73e8;border-radius:2px;pointer-events:auto;cursor:${cur};transform:scale(var(--sg-isx,1),var(--sg-isy,1));transform-origin:center;"></div>`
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
    // 所在容器框（青）同样挂进来（z-index 480，三套里最低）
    scrollHost.appendChild(overlayParent)

    // 点「所在容器」的边框 = 把操作对象换成那个容器（P2-1）。
    // 与手柄监听同一套写法：全局只装一次（Editor 可能重建，用 window 标记防重复）。
    if (!window._sgParentFrameHandled) {
      window._sgParentFrameHandled = true
      document.addEventListener('mousedown', (ev) => {
        const hit = ev.target && ev.target.closest && ev.target.closest('#section-overlay-parent [data-ph]')
        if (!hit) return
        ev.preventDefault()
        ev.stopPropagation()
        const parent = parentSectionOf(editorStore.activeSectionDom)
        if (!parent) return
        selectSection(parent)
        updateOverlayOnScroll()
      }, true)
    }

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
        const origTransform = targetEl.style.transform || ''
        // ⚠️ 带旋转/镜像时 rect 是**外接矩形**，不是积木真实宽高（90° 时宽高互换、30° 时四周鼓出）。
        // 基线一旦错，后面所有补丁都错 —— 必须用不受 transform 影响的视觉本地盒。
        // 第 31 批回正（2026-11-02）：变换载体是内容层 .sg-view（外壳上是死值）→ 用 tfOf 先读内容层。
        const tf0 = tfOf(dom)
        // 基线必须 = **你看到的那个框**的尺寸（第 20 批）：
        // 贴墨迹的框可能只有 72 宽，若拿块框 604 当基线，拖 +40 会变成 644（一拖就飞）。
        // 旋转过 = 斜操作框的视觉宽高（placeOverlay/frameSize 同一口径）。
        const base = frameSize(dom, isTightFrame(dom))
        // RESIZE（变换块 e/w）落库的是**壳宽** box.w，而框/拖拽量的是内容视觉宽 ——
        // 两者差着壳的**水平 padding+border**。
        // padH0 只读 computed padding/border（不能拿"壳宽−内容层宽"顶替：未定宽的叶块壳被拉伸到 604，
        // 那个差值会把整条空带子当成 padding，box.w 直接飞出去）。
        let padH0 = 0
        if (tf0) {
          try {
            const cs0 = getComputedStyle(dom)
            padH0 = Math.max(0, Math.round(
              (parseFloat(cs0.paddingLeft) || 0) + (parseFloat(cs0.paddingRight) || 0) +
              (parseFloat(cs0.borderLeftWidth) || 0) + (parseFloat(cs0.borderRightWidth) || 0)))
          } catch {}
        }
        // ⚠️ 壳宽基线**只在按下时取一次**（第 19 批铁律："一次拖拽内用按下时的基线算绝对补丁，
        // 绝不用当前矩形递推"——onMove 的 pt 是**累计**位移，若每次事件都读实时 offsetWidth
        // （preview 已把它改大）会复利滚雪球，20° 拖 40px 实测一路顶到 cap）。
        const shell0 = Math.round(dom.offsetWidth) || base.w
        const bb = { ...(editorStore.getActiveSectionBox && editorStore.getActiveSectionBox() || {}) }
        // 自由定位积木（第 21 批）：手柄改写 free.w/h，中心不动用 left/top 补
        // （绝对定位下 margin 不参与定位，流式那套"减外边距保中心"在这不成立）
        const isFree = bb.mode === 'free'
        const f0 = { ...(bb.free || {}) }
        const MINW = 40, MINH = 24
        // 父级内容宽（顶层 = 白板内容区 604）：拖宽时用它兜底，绝不让块比页还宽
        const parentContentWidth = () => {
          const p = targetEl.parentElement
          if (!p) return 0
          try {
            const cs = getComputedStyle(p)
            return Math.max(0, Math.round(p.clientWidth - (parseFloat(cs.paddingLeft) || 0) - (parseFloat(cs.paddingRight) || 0)))
          } catch { return 0 }
        }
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
        // 由"目标宽高"算出要写回的 box 补丁（自由定位=free.w/h；流式=box.w/h + 夹边距）
        // bW/bH = 基线（未变换块=看到的框 base；变换块=未缩放布局盒 baseL）——dw 必须由它算，
        // 否则边距补偿/落库宽会把"视觉宽"和"布局宽"混在一起，已缩放的块会越拖越飞。
        const buildResizePatch = (w, hh, bW, bH) => {
          const patch = {}
          if (isFree) {
            // 自由定位（第 21 批）：宽高进 free.w/h
            // 单边锚定同流式：拖 e → x 不动（左缘钉住）；拖 w → 右缘钉住（x 跟着左移 dw）。
            // 旧写法 x -= dw/2 = 保中心 → 拖哪边都两侧外扩（用户 2026-11-02「往外粘」的同一根因）。
            const f = { ...f0 }
            if (dir.includes('e') || dir.includes('w')) {
              const dw = w - Math.round(bW)
              f.w = w
              f.x = dir.includes('e')
                ? Math.round(Number(f0.x) || 0)
                : Math.round((Number(f0.x) || 0) - dw)
            }
            if (dir.includes('s') || dir.includes('n')) {
              const dh = hh - Math.round(bH)
              f.h = hh
              f.y = dir.includes('s')
                ? Math.round(Number(f0.y) || 0)
                : Math.round((Number(f0.y) || 0) - dh)
            }
            patch.free = f
            patch.w = w; patch.h = hh; patch.x = f.x; patch.y = f.y
          } else {
            // 宽度按"你看到的那个框"写；外边距夹 ≥0、宽夹父级内容宽（用户 2026-10-31）
            // ⚠️ w 传入时**已是最终壳宽**（变换块的"视觉宽→壳宽"换算在调用方做，只许做一次；
            //    这里再补 padH 就是双重加 padding——20° 容器拖 40 实测 338→362 的来源）。
            const cap = parentContentWidth()
            if (dir.includes('e') || dir.includes('w')) {
              const dw = w - Math.round(bW)
              let nw = Math.max(MINW, Math.round(w))
              if (cap > 0) nw = Math.min(nw, cap)
              // B17（用户 2026-11-04 拍板）：拖拽也不许拖出白纸。
              // 拖的时候先夹住比"松手后再收回来"体感好得多（不会出现拖到纸外又弹回的抽搐）。
              const paperW = (() => {
                const pm = document.querySelector('.ProseMirror')
                if (!pm) return 0
                const cs0 = getComputedStyle(pm)
                return Math.max(0, Math.round(pm.clientWidth - (parseFloat(cs0.paddingLeft) || 0) - (parseFloat(cs0.paddingRight) || 0)))
              })()
              if (paperW > 0) nw = Math.min(nw, paperW)
              patch.w = nw
              // ── 单边锚定：拖哪边，哪边的手不动，**对侧内缩/外扩** ──
              // 用户 2026-11-02：「这个文字在右栏，我放大的时候它应该右边不变、一直卡死，
              // 然后往左边放…但是它却还是往外粘」（他猜"应该是负号"，说对了）。
              // 旧代码 ml/mr 同时减 dw/2 = 保中心 → 两侧各外扩一半，正是"往外粘"。
              // 正确：拖 e（右手柄）→ 左边不许动 → 只减 ml；拖 w → 右边钉死 → 只减 mr。
              // 未变换块也是同样的期望（Figma 一致），没有理由两条路径不一样。
              // ⚠️ 只有**变大**才补偿外边距（第 42 批）：变小（dw<0）时 `ml - dw` 是正数，
              // 把整块往右推 —— 实测拖右边缩小 3 次，左缘 429 → 449 → 489 → 549（右边被钉死、
              // 左边一路跑掉），用户看到的就是"缩小的时候整块移位了"。
              // 变小本来就从右边收进去（左缘不动），不该动 ml。
              if (dir.includes('e')) {
                patch.ml = dw > 0 ? Math.max(0, Math.round((Number(bb.ml) || 0) - dw)) : (bb.ml != null ? Number(bb.ml) : null)
                patch.mr = bb.mr != null ? Number(bb.mr) : null
              } else {
                patch.mr = dw > 0 ? Math.max(0, Math.round((Number(bb.mr) || 0) - dw)) : (bb.mr != null ? Number(bb.mr) : null)
                patch.ml = bb.ml != null ? Number(bb.ml) : null
              }
            }
            if (dir.includes('s') || dir.includes('n')) {
              const dh = hh - Math.round(bH)
              patch.h = Math.max(MINH, Math.round(hh))
              // 同理（单边锚定）：拖 s → 顶边钉死，只减 mt；拖 n → 底边钉死，只减 mb。
              // 同理：竖向只有变大才补偿，变小时别写（否则整块往下跳）
              if (dir.includes('s')) {
                patch.mt = dh > 0 ? Math.max(0, Math.round((Number(bb.mt) || 0) - dh)) : (bb.mt != null ? Number(bb.mt) : null)
                patch.mb = bb.mb != null ? Number(bb.mb) : null
              } else {
                patch.mb = dh > 0 ? Math.max(0, Math.round((Number(bb.mb) || 0) - dh)) : (bb.mb != null ? Number(bb.mb) : null)
                patch.mt = bb.mt != null ? Number(bb.mt) : null
              }
            }
          }
          return patch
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
            targetEl.style.transform = origTransform   // 旋转块的"整体缩放"预览走 transform，收尾要还原
            const wrap = targetEl.querySelector(':scope > .sg-view')
            if (wrap) { wrap.style.transform = ''; wrap.style.width = '' }
          } catch {}
        }
        overlay.style.display = 'block' // 拖拽期间蓝框（手柄宿主）保持可见（虚线框由 placeAabb 自己管）
        // 关键：拖动中我们直接改 DOM 做预览，要暂停 ProseMirror 的 DOM 观察器，
        // 否则 PM 发现“DOM 和它的状态不一致”会把预览改回去（拖久一点就“跳回来”/闪外层）
        let observerStopped = false
        try { if (editor.view && editor.view.domObserver) { editor.view.domObserver.stop(); observerStopped = true } } catch {}
        // 进轻量覆盖层模式：只留 rAF 预览，停掉 200ms 全量几何管线与紧贴墨迹重算
        dragging = true
        dragStartedAt = Date.now()
        try { dragTight = isTightFrame(targetEl) } catch { dragTight = null }
        editorStore.pushUndo()
        startDrag(ev, {
          threshold: 1,
          onMove: (pt) => {
            // 屏幕位移 → 积木本地位移（第 19 批）。
            // 第 31 批回正（2026-11-02，Figma 式）：手柄画在**跟着内容转的斜框**上，
            // "往哪拖"必须投影到内容本地轴（toLocalDelta），否则 90° 时拖左右边毫无反应（老 bug 根源）。
            const raw = tf0 ? toLocalDelta(tf0, pt.x, pt.y) : { x: pt.x, y: pt.y }
            // resize 用"除回 scale"后的未变换本地位移；scale 用原始本地位移（按视觉盒比例算缩放系数）。
            const _sx = tf0 ? (tf0.sx || 1) : 1, _sy = tf0 ? (tf0.sy || 1) : 1
            const d = tf0 ? { x: raw.x / _sx, y: raw.y / _sy } : raw
            // ── 拖手柄分流（第 31 批回正版，业界 Figma/秀米 口径）──
            //  · 叶子媒体（img/svg/video/canvas 且无子积木）→ **单轴 SCALE**（拖哪边哪边放大，图无"重排"可言）。
            //  · 旋转块（tf0）的**角手柄 / n、s 边手柄** → **整体等比 SCALE**：
            //    旋转后高度/对角方向没有可重排的语义（外壳高度是自适应的，写 box.h 会被丢弃 → "拖了没反应"），
            //    等比缩放 = 用户说的"缩放"，绕中心跟手、**绝不拉扁**（sx=sy 保比例，问题②免疫）。
            //  · 旋转块的 **e、w 边手柄**（非媒体）→ **RESIZE box.w**：本地 x = 内容的"行宽"方向，
            //    改宽让文字/子栏按新宽**重排**（= 拉长，问题②的正解；框贴内容重算，问题①免疫）。
            //  · 未变换块：行为与第 19~21 批完全一致（8 向全部 RESIZE 写 box.w/h，媒体叶子例外走 scale）。
            // ⚠️ 判媒体先用「有没有子积木」排掉容器：容器里嵌一张图时 querySelector('img') 也命中，
            //    若不排掉，整块容器会被当媒体走 scale → 字一起拉变形（2026-10-31 踩过的坑）。
            // ⚠️ 动画画板（含 SVG）**绝不能当媒体**（2026-11-02 用户报"一调边框整个就偏离"）：
            //    画板里天然有个 <svg>，按旧规则就是"媒体叶子" → 拖手柄写 tf.scale 而不是 box.w，
            //    scale 是绕中心缩放：框一变，内容跟着从中心往外撑/收 → 视觉上"偏到别的框里/看不见"，
            //    而且画布尺寸永远改不到文章里（宽度那条链根本没被写）。
            //    画板是**有内容的盒子**，拖哪边改哪边的盒尺寸（svg 自己按 viewBox 重排）。
            const hasChildBlock = !!(targetEl.querySelector && targetEl.querySelector('section'))
            const boardAnim = editorStore.getActiveSectionAnim ? editorStore.getActiveSectionAnim() : null
            const isBoardTarget = !!(boardAnim && BOARD_ANIM_TYPES.includes(boardAnim.type))
            /**
             * 媒体叶块 = 里面"只有图/视频"，**没有字**。
             * ⚠️ 第 42 批补的 `!hasOwnText` 是关键：老式卡片（图 + 标题 + 正文 + 底色）
             * 也被 querySelector('img') 命中，以前走的是"单轴 SCALE"→ 拖右边整块被横向压扁
             * （实测 scale.x 被压到 0.51，字和图片一起变形），而用户要的是"改盒宽、内容重排"。
             * 判据用 textContent 有没有实字，而不是"有没有图"。
             */
            const hasOwnText = !!(targetEl.textContent || '').trim().length
            const isMedia = !hasChildBlock && !isBoardTarget && !hasOwnText &&
              !!(targetEl.querySelector && targetEl.querySelector('img,svg,video,canvas'))
            const isCorner = dir.length === 2
            const isNS = (dir === 'n' || dir === 's')
            const uniformScale = !!tf0 && !isMedia && (isCorner || isNS)
            /**
             * 旋转的**叶块**拖 e/w 也走 SCALE（对侧锚定），不走"改盒宽重排"。
             *
             * 用户 2026-11-02 报：「右栏的文字，我放大的时候它应该右边不变、一直卡死，
             * 然后往左边放…但是它却还是往外粘」。实测复现：拖 w 往左，右边界 923→973（右移 50px），
             * 左边界纹丝不动 —— 方向完全反了。
             * 根因：e/w 走 RESIZE 写 box.w，而积木是 flex 子项（flex:0 0 W 从左侧起排），
             * 宽度一变，**左缘钉死、右缘外推**，跟"拖哪边哪边动"的直觉正好相反；
             * 靠 margin 补偿也不行（flex 剩余空间分配优先，margin 被吃）。
             * 正解：让 e/w 走 SCALE —— transform-origin 钉对侧，数学天然成立（拖 w → 锚右 → 右缘不动）。
             * 重排语义仍保留给：未变换块（8 向 RESIZE）、旋转**容器**（容器内有子积木，缩放会拉变形）。
             */
            const isRotLeaf = !!tf0 && !hasChildBlock && !isMedia && (dir === 'e' || dir === 'w')
            const key0 = JSON.stringify(pt)
            if (key0 === last) return
            last = key0
            if (isMedia || uniformScale || isRotLeaf) {
              // ── SCALE：写 tf.scale（媒体=单轴；旋转块角/上下=等比）──
              // 比例基数 base.w/h 已是**视觉**尺寸（=layout×|sx|），位移用 d（视觉本地位移，不再乘 sx），
              // 否则在已放大过的块上拖，框边会跑得比手快 sx 倍（第 31 批回正：跟手要精确）。
              const eTf = bb.tf || {}
              const eScale = eTf.scale || { x: 1, y: 1 }
              const ex = Math.abs(Number(eScale.x) || 1), ey = Math.abs(Number(eScale.y) || 1)
              let rx = 1, ry = 1
              if (dir.includes('e')) rx = (base.w + d.x) / base.w
              if (dir.includes('w')) rx = (base.w - d.x) / base.w
              if (dir.includes('s')) ry = (base.h + d.y) / base.h
              if (dir.includes('n')) ry = (base.h - d.y) / base.h
              rx = Math.max(0.05, rx); ry = Math.max(0.05, ry)
              let nsx, nsy
              if (isMedia) { nsx = rx * ex; nsy = ry * ey }
              else {
                // 等比比例源：角=r两个方向的均值；e/w=rx；n/s=ry。
                // 旧写法只认 isCorner / ry —— 旋转叶块拖 e/w 时 ry 恒为 1 → 比例永远 1 → 拖了不动
                // （isRotLeaf 加进来后必须在这里补上，否则"加进 SCALE 分支"等于白加）。
                const horiz = dir.includes('e') || dir.includes('w')
                const s = isCorner ? (rx + ry) / 2 : (horiz ? rx : ry)
                nsx = s * ex; nsy = s * ey
              }
              // ── 对边锚定（2026-11-02 修复「旋转后放大两侧外扩」）──
              // 拖某手柄缩放时把 transform-origin 钉到**对侧手柄**（拖右→锚左、拖上→锚下…），
              // 被拖侧跟着手走、对侧纹丝不动（Figma 同行为）。
              // 注意：rx/ry 数学本来就按「对侧锚定」算（1917-1920 行），之前 CSS 写死 center，
              // 导致「算的是锚定、画的是中心」→ 拖哪侧哪侧滞后一半 + 对侧也跑。现在 origin 与数学对齐。
              const _ox = dir.includes('e') ? '0%' : dir.includes('w') ? '100%' : '50%'
              const _oy = dir.includes('n') ? '100%' : dir.includes('s') ? '0%' : '50%'
              const newTf = { ...eTf, scale: { x: nsx, y: nsy }, ox: _ox, oy: _oy }
              lastPatch = { tf: newTf }
              // 预览：把 scale 叠到内容层 transform（与 tfInnerStyle 同形态）；clearPreview 会还原
              const wrap = targetEl.querySelector(':scope > .sg-view')
              if (wrap) {
                const deg = (eTf.rotate != null) ? Number(eTf.rotate) : 0
                wrap.style.transform = `translateY(var(--sg-dy,0px)) rotate(${deg}deg) scale(${nsx},${nsy})`
                wrap.style.transformOrigin = `${_ox} ${_oy}`
              }
              updateOverlayOnScroll()
            } else {
              // ── RESIZE：写真实 box.w，内容重排（未变换 8 向 / 旋转块只剩 e、w —— n/s/角已走等比缩放）──
              // 变换块（第 31 批回正）：拖拽量按**视觉单位**（base.w = 斜框宽 = 肉眼所见），
              // 落库的是**壳宽** box.w（外壳不转，offsetWidth 就是壳宽）。
              //  · 容器：内容层 calc(100%/sx) → 视觉宽恒 = 壳宽−pad（scale 被布局抵消），壳宽直接加 grow；
              //  · 叶块：内容层 width 随壳 → 视觉宽 = (壳−pad)×sx，先除回 sx 再补 pad。
              // grow 用 d.x（R(−θ) 后再除镜像符号的"视觉本地位移"，与第 19 批 resize 同口径）。
              // 未变换块：base=框尺寸、行为与第 19~21 批完全一致。
              if (tf0) {
                const grow = dir.includes('e') ? d.x : -d.x
                const nw = hasChildBlock
                  ? Math.max(MINW, Math.round(shell0 + grow))
                  : Math.max(MINW, Math.round((base.w + grow) / _sx + padH0))
                // 边距补偿基线：容器用按下时壳宽（有真实 box.w，保中心成立）；
                // 叶块原本没钉宽（壳被拉伸到父宽），突然钉上时 margin 不动 = 墨迹原地最稳
                // （拿拉伸壳宽当基线会算出巨大的负 dw → 猛加 margin、块整体跳右边去）。
                const patch = buildResizePatch(nw, 0, hasChildBlock ? shell0 : nw, 0)
                // 旋转的**叶块**改壳宽时，内容层要当场跟着盒宽走（fit-content→100%）才看得到重排；
                // 落库后 tfInnerStyle 见 box.w 会算出同样的 width:100%，口径一致。
                if (patch.w != null && !hasChildBlock) {
                  const wl = targetEl.querySelector(':scope > .sg-view')
                  if (wl) wl.style.width = '100%'
                }
                lastPatch = patch
                preview(patch)
                return
              }
              let w = base.w, hh = base.h
              if (dir.includes('e')) w = base.w + d.x
              if (dir.includes('w')) w = base.w - d.x
              if (dir.includes('s')) hh = base.h + d.y
              if (dir.includes('n')) hh = base.h - d.y
              w = Math.max(MINW, Math.round(w))
              hh = Math.max(MINH, Math.round(hh))
              const patch = buildResizePatch(w, hh, base.w, base.h)
              lastPatch = patch
              preview(patch)
            }
          },
          onEnd: () => {
            clearPreview()
            try { if (observerStopped && editor.view && editor.view.domObserver) editor.view.domObserver.start() } catch {}
            // 松手才写文档（一次）；自由定位只写 free 字段（第 21 批）
            if (lastPatch) {
              // 旋转块"整体缩放"写的是 {tf}；自由/流式尺寸写的是 free / 宽高边距
              const writePatch = lastPatch.tf ? lastPatch : (isFree ? { free: lastPatch.free } : lastPatch)
              editorStore.setActiveSectionBox(writePatch, { noUndo: true })
            }
            // ⚠️ 这次写入离"拖拽开始时压的快照"已经几百毫秒了，早出了 pushUndo 的抑制窗口
            // → 它引发的 docChanged 会被记成文字步 → Ctrl+Z 被路由到 Tiptap → 撤了个寂寞（第 7 批实测）。
            if (editorStore.markBlockOp) editorStore.markBlockOp()
            // 1) 重渲染（rebuildSections）后把选中重新锚到新 DOM：否则蓝框/手柄/“已选中”全消失
            if (editorStore.reanchorSelection) editorStore.reanchorSelection()
            // 2) 嵌套自适应：内层超界 → 外层长大 / 外层变小 → 内层缩小（用拖拽开始时捕获的目标）
            // ⚠️ 必须等下一帧再量（第 7 批实测）：这里刚 clearPreview() 把预览的内联样式抹了，
            // 而新尺寸要等 Vue 重渲染才落到 DOM → 同步量到的还是"改之前"的矩形 → 溢出恒为 0 → 传导从不触发。
            requestAnimationFrame(() => {
              // ⚠️ 用 path 重新找 DOM：嵌套写入走 rebuildSections 会把 targetEl 换掉，
              // 拿已脱离文档的旧元素去量 → 尺寸恒 0 → 传导算出离谱的夹取值写回去
              // → 就是用户说的「拖完点一下边框又回去了」。
              const fresh = editorStore.resolveSectionDomByPath
                ? editorStore.resolveSectionDomByPath(targetPath) : null
              const el = (fresh && document.body.contains(fresh)) ? fresh : targetEl
              if (el && document.body.contains(el)) {
                const n = clampNested(editorStore, log, { path: targetPath, el })
                if (n > 0 && editorStore.reanchorSelection) editorStore.reanchorSelection()
              }
              // 再等一帧让重渲染彻底落地，才退出轻量模式、恢复正常几何刷新
              requestAnimationFrame(() => {
                dragging = false
                dragTight = null
                updateOverlayOnScroll()
              })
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
      
      // ⚠️ 必须和 updateOverlayOnScroll 同一套定位（absolute + 滚动宿主），
      // 不能用 'fixed'（视口坐标）—— fixed 不受滚动容器 overflow 裁剪，
      // 点选瞬间蓝框会以高 z-index 盖在顶部工具栏上「穿透」一下，
      // 等 200ms 定时器把它改回 absolute 才被裁回去（用户 2026-10-30：
      // 「有一瞬间会穿透上面的工具栏，然后消失，被那个工具栏遮挡」）。
      // 这里与 updateOverlayOnScroll 保持一致：absolute + overlayHost → 随内容滚动、被容器裁剪、永不越界。
      const host = overlayHost && overlayHost !== document.body ? overlayHost : null
      // 刚松手的那一小段窗口里别重算外壳高度：DOM 可能还在重渲染，
      // 用旧几何算出的 height/--sg-dy 会把内容推回原位（"点边框就又回去了"）。
      if (!dragging) fitTfHeights()
      const tight = (dragging && dragTight !== null) ? dragTight : isTightFrame(sectionEl)
      placeOverlay(overlay, sectionEl, host, 'absolute', tight)
      placeAabb(overlayAabb, sectionEl, host, 'absolute', tight)
      placeParentFrame(sectionEl)

      // 选中积木 = 用户要编辑它 → 右栏直接切到「属性」。
      // 用户 2026-11-02（第二次报）：「我布局里写文字，想改字号，属性那块并没有文字大小，
      // 文字相关属性都没了，只有右键才能调出来」。真因是入口：右栏默认停在「组件」，
      // 选中积木不切过去，用户看到的是组件库 → 以为属性没了。
      // ⚠️ 必须写在 selectSection 里而不是 watch(activeSectionDom)：连续点同一块时引用不变，
      //    watch 不会触发（探针 A1 实测红过），用户稍后再点一次就"又没了"。
      rightTab.value = 'props'
      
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
    registerShortcuts(editor, editorStore, {
      toast: (type, text) => {
        const fn = message[type] || message.info
        fn(text)
      },
    })
    
    // C4（休整批C）：命中判定用公共实现 isPointInsideVisual（overlayPlace.js）——
    // 左键（这里）与右键菜单（ContextMenu.vue）共用同一份逆变换，避免"左边修了右边漏"。
    // 会审补（2026-10-25）：改成矩阵反解角度（readRotationDeg），覆盖 rotateZ/rotateY 等真实数据形态。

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
              if (sec && isPointInsideVisual(sec, e.clientX, e.clientY)) return sec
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
      // 手柄恒显示（用户 2026-11-03 反复报"拉不回来/拽不开"）：
      // 以前只有打开顶栏「📐 尺寸」才有 8 个手柄，普通用户选完积木发现**根本没有把手**，
      // 于是"挤成一条缝就再也拉不回来了"。手柄 10px、贴着边框，和拖本体不冲突
      // （手柄自己的 mousedown 在捕获阶段先接住）。
      overlay.classList.add('sg-resize-on')
      overlay.classList.toggle('sg-size-tool', !!editorStore.resizeMode)
      const host = overlayHost && overlayHost !== document.body ? overlayHost : null
      if (overlayRAF) cancelAnimationFrame(overlayRAF)
      overlayRAF = requestAnimationFrame(() => {
        overlayRAF = null
        // 拖拽中跳过外壳高度重算（强制同步布局，且会跟 preview() 的内联 height 打架）；
        // isTightFrame 用拖拽开始时缓存的结果。
        if (!dragging) fitTfHeights()
        const tight = (dragging && dragTight !== null) ? dragTight : isTightFrame(domEl)
        // 外框（实线、带手柄）= **变换框**（跟内容同向转，Figma 式操作坐标系，第 31 批回正）；
        // 虚线框 = 占位框（外壳 AABB，永远方正，回答"占了多大地方"）。
        placeOverlay(overlay, domEl, host, 'absolute', tight)
        placeAabb(overlayAabb, domEl, host, 'absolute', tight)
        // 第三套框：所在容器（P2-1）—— 纯层级提示，永远画在下面
        placeParentFrame(domEl)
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
      // 拖拽期间整条同步几何管线让位给 rAF 预览，避免每 200ms 再来一次全篇强制布局
      // （SVG 画板拖动卡顿的主因）。松手后 dragging=false，下一 tick 自动恢复正常刷新。
      if (dragging) {
        // 看门狗：onEnd 若因异常没跑到，30s 后强制恢复，别让覆盖层永远不刷新
        if (dragStartedAt && Date.now() - dragStartedAt > 30000) { dragging = false; dragTight = null }
        return
      }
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
      // 会审补（2026-10-25）：这条是**绕过 rAF 的同步显示路径**（定时器与选中时直接调），
      // 只在 rAF 侧守门不够 —— 弹窗打开期间它会照旧 placeOverlay（内部整段写 display:block）。
      if (anyModalOpen.value) { hideOverlays(); return }
      if (!sectionEl) { hideOverlays(); return }
      const rect = sectionEl.getBoundingClientRect()
      if (rect.width === 0 || rect.height === 0) return
      // 蓝框在滚动容器内（absolute）：坐标 = 元素视口位置 - 容器视口位置 + 滚动偏移
      // 旋转/镜像由 placeOverlay 统一处理（读积木的 transform，框跟着一起转）
      const host = overlayHost && overlayHost !== document.body ? overlayHost : null
      if (!dragging) fitTfHeights()   // 外壳自适应高度（第 31 批）；拖拽中让位给 rAF 预览
      const tight = (dragging && dragTight !== null) ? dragTight : isTightFrame(sectionEl)
      placeOverlay(overlay, sectionEl, host, 'absolute', tight)
      placeAabb(overlayAabb, sectionEl, host, 'absolute', tight)
      placeParentFrame(sectionEl)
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
    // 框选正文文字 → 自动切到「属性」（正文文字格式在这里）。只在右栏停在「组件」时切，
    // 不抢用户正在浏览的图库/组件库；纯光标不触发（打字不该被打断）。
    if (textSelected.value && rightTab.value === 'components') rightTab.value = 'props'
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

/**
 * 插入一块积木数据（自定义组件的树）——**按当前选中的位置**决定插到哪。
 *
 * 为什么需要（用户 2026-11-03：「咱们之前做的一些卡片之类的，是没有办法嵌套的」）：
 * 组件库以前一律 `insertBlockByPath(data, [topCount-1], {before:false})` ——
 * 永远插到**文章最外层最后一块之后**，所以"选中左栏 → 点卡片"会插到布局外面，
 * 用户以为"卡片不能嵌套"，只能插完再拖进去。
 *
 * 现在的落点语义（与 canvas 拖拽 / insertSectionNode 保持一致）：
 *   · 选中的是**容器**（有子积木）→ 放进它内部末尾（`[..path, childCount]`，before=true 即追加）
 *   · 选中的是**叶子**           → 插到它后面（同层，`[..path]` + before=false）
 *   · 什么都没选                 → 文章最外层末尾（老行为）
 */
function insertDataNearSelection(data, topCount) {
  const path = editorStore.getActivePath ? editorStore.getActivePath() : null
  if (path && path.length) {
    try {
      const tree = collectSectionTree(editor.value)
      const node = getByPath(tree, path)
      const kids = (node && Array.isArray(node.children)) ? node.children.length : 0
      // 「看起来像容器」也要往里面插（第 44 批）：
      // 两栏布局的**空**左栏 kids=0，但它是个"槽位"——用户点左栏再点卡片，
      // 期望是进左栏。判据：有子积木，或者它自己是 flex/grid 的子项（布局的一栏）。
      const el = editorStore.resolveDomByPathExact ? editorStore.resolveDomByPathExact(path) : null
      let isSlot = false
      try {
        let p2 = el && el.parentElement
        let hops = 0
        while (p2 && hops++ < 4) {
          const d = getComputedStyle(p2).display || ''
          if (d === 'contents') { p2 = p2.parentElement; continue }
          isSlot = d.indexOf('flex') >= 0 || d.indexOf('grid') >= 0
          break
        }
      } catch {}
      // ⚠️ 只有**布局的槽位**（flex/grid 的子项，即两栏的某一栏）才"往里面插"。
      // 普通容器（比如刚插进去的卡片组）走"插到它后面" —— 否则连点两次组件，
      // 第二个会钻进第一个肚子里（`_e2e_custom_component` C7/C8 当场红：3 组变 2 组）。
      if (node && Array.isArray(node.children) && isSlot) {
        return editorStore.insertBlockByPath(data, [...path, kids], { before: true })
      }
      return editorStore.insertBlockByPath(data, path, { before: false })
    } catch {}
  }
  return editorStore.insertBlockByPath(data, topCount > 0 ? [topCount - 1] : [0], { before: false })
}

// 主题组件库插入（资源库主题组件，点一下直接插到当前文章）
function onInsertLibraryComp(comp) {
  if (!editor.value) return
  // ① 自定义组件（P5）：comp.tree 是完整积木树 → 走 insertBlockByPath 插成**真积木**。
  //    插出来的是一个可再编辑的积木（能选中/排序/嵌套/撤销），不是一段静态 HTML。
  //    每次插入都深拷贝 → 多个副本互不影响（用户 2026-10-30 的验收标准）。
  if (comp && comp.tree) {
    const tree = JSON.parse(JSON.stringify(comp.tree))
    const doc = editorStore.editor
    const topCount = collectSectionTree(doc).length
    const data = {
      style: tree.style || null,
      html: tree.html || '',
      children: tree.children || [],
    }
    if (tree.box) data.box = tree.box
    if (tree.anim) data.anim = tree.anim
    if (tree.meta) data.meta = tree.meta
    const inserted = insertDataNearSelection(data, topCount)
    if (!inserted) { message.warning('插入自定义组件失败'); return }
    saveArticle()
    log('INSERT_CUSTOM_COMPONENT', { name: comp.name, path: inserted.join('.'), len: JSON.stringify(tree).length })
    message.success(`已插入自定义组件「${comp.name}」（可双击再改）`)
    return
  }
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
    // 否则跨文章的首写可能并入上一篇的合并帧（key 拼 path 后 root 兜底仍会碰撞）。
    // 会审补（2026-10-25）：只清合并窗口**不够** —— 自定义撤销栈跨文章存活，
    // "打开 A 改两下 → 打开 B → Ctrl+Z" 会把 A 的整页 HTML 灌回 B（再保存即覆盖）。
    // clearHistory 一并清双栈 + 文字步计数，并把最近操作打成积木操作。
    editorStore.clearHistory()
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
// 那圈虚线内框同样会留在弹窗上面。统一走 hideOverlays（两套框 + 取消在途 rAF）。
// 注意：必须声明在所有弹窗 ref 之后（watch 创建时立即求值，前置引用会 TDZ 崩溃 → 整页空白）
const anyModalOpen = computed(() =>
  showAiWrite.value || showPreview.value || showCoverPicker.value || showWechatModal.value ||
  imageEditVisible.value || showBgPicker.value || showLinkImport.value)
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
// 日志"组"数（按文章分组存储，清空时要在提示里说清到底删几组）
const opLogKeyCount = ref(0)

function refreshOpLogCount() {
  opLogCount.value = loadLog().length
  try { opLogKeyCount.value = listLogKeys().length } catch { opLogKeyCount.value = 0 }
}

function exportOpLog() {
  downloadLog()
  message.success('日志已导出（txt 文件）')
}

// ⚠️ 本工程**没有 n-dialog-provider**（App.vue 只挂了 n-message-provider），
//    所以不能用 `useDialog()`（会直接抛 injection 缺失）。确认框统一用 n-popconfirm。
function clearAllOpLog() {
  // listLogKeys() 给的是**全部**日志 key（含 non-article 的全局日志）——
  // 只调 clearLog() 清不掉别篇，会留下"清了还在"的错觉。
  const keys = listLogKeys()
  keys.forEach(k => { try { localStorage.removeItem(k) } catch {} })
  clearLog()
  refreshOpLogCount()
  message.success(`已清空 ${keys.length} 组操作日志`)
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

  // Ctrl/⌘+S 保存（2026-12-04 验收发现：快捷键速查里写着，但代码里从来没绑过 →
  // 按下去只会弹浏览器的"网页另存为"）。捕获阶段拦，避免被其它 keydown 处理器抢走；
  // 只在有当前文章时保存，空编辑器按了不该报错。
  window.addEventListener('keydown', onSaveShortcut, true)
})

function onSaveShortcut(e) {
  if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey) return
  if ((e.key || '').toLowerCase() !== 's') return
  e.preventDefault()
  e.stopPropagation()
  if (currentId.value) onSave()
}

onBeforeUnmount(() => {
  if (offAfterBoxWrite) { offAfterBoxWrite(); offAfterBoxWrite = null }
  if (onPaperClamp) document.removeEventListener('sg:paper-clamp', onPaperClamp)
  document.removeEventListener('sg:hide-overlays', () => {})
  window.removeEventListener('keydown', onSaveShortcut, true)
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
    // 刷新后要停在哪篇文章（用户 2026-11-02 报「刷新会回到文章列表」）。
    // 优先级：① 地址栏 ?open=<id>（模板库新建后跳回、以及打开文章时我们自己写上去的那份）
    //        ② localStorage 里记的"最后打开的文章"（地址栏被清了也能原地继续）
    // 地址栏保持带 ?open=<id>：刷新/收藏/分享都能直接回到这篇，路由只按 path 匹配，带 query 无副作用。
    const openId = (() => {
      const q = new URLSearchParams(location.search).get('open')
      if (q && /^\d+$/.test(q)) return Number(q)
      try {
        const last = Number(localStorage.getItem(LAST_ARTICLE_KEY) || '')
        if (Number.isInteger(last) && last > 0) return last
      } catch {}
      return null
    })()
    if (openId) {
      const target = articles.value.find(a => a.id === openId)
      // 文章被删了 / 换了数据库 → 清掉指针，老老实实回列表（不要卡在空白页）
      if (target) {
        // 已经在这篇上（自动保存会反复调 loadArticles）→ 不动，否则每次保存都把内容重载一遍；
        // 用户已经主动切过文章（新建/点别的）→ 也不再按旧 ?open 拉回来
        if (!userActed && currentId.value !== target.id) await loadArticle(target.id)
      } else {
        try { localStorage.removeItem(LAST_ARTICLE_KEY) } catch {}
      }
      if (currentId.value) syncUrlArticle(currentId.value)
    }
  } catch (e) {
    message.warning('无法连接后端，请确认后端已启动（uvicorn main:app --reload --port 8000）')
  }
}

/** localStorage 里记「最后打开的文章」的键（刷新后原地恢复用） */
const LAST_ARTICLE_KEY = 'cs_last_article'
/**
 * 让地址栏 + localStorage 跟当前文章保持一致。
 * id=null → 回列表（两处都清空）。用 replaceState 不压历史：用户点浏览器后退
 * 不会被"切换文章"刷一堆历史条目。
 */
function syncUrlArticle(id) {
  try {
    if (!id) {
      localStorage.removeItem(LAST_ARTICLE_KEY)
      if (location.search) history.replaceState(null, '', location.pathname || '/')
      return
    }
    localStorage.setItem(LAST_ARTICLE_KEY, String(id))
    const want = `${location.pathname || '/'}?open=${id}`
    if (location.pathname + location.search !== want) history.replaceState(null, '', want)
  } catch {}
}

async function newArticle() {
  userActed = true       // 首屏的自动恢复从此让路
  const seq = ++docSeq   // 作废还在路上的旧文章加载（见 loadArticle 上方注释）
  try {
    const r = await axios.post('/api/articles', { title: '未命名' })
    if (seq !== docSeq) return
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
    // ⚠️ 顺序很关键：先把 currentId + 地址栏切到新文章，再刷新列表。
    // 反过来的话 loadArticles 会读**旧的** ?open=<上一篇>，发现 currentId 不匹配 →
    // 反过来 loadArticle(上一篇) 把标题/正文盖回去（2026-12-04 验收实测：
    // 地址栏是新文章、标题却是上一篇的，接着打字就写进了上一篇）。
    setCurrentArticle(r.data.id)
    syncUrlArticle(r.data.id)   // 新建即记进地址栏/本地，刷新不会丢回列表
    await loadArticles()
    if (seq !== docSeq) return
    currentId.value = r.data.id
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
  userActed = true
  // 返回列表前自动保存（防止链接导入/编辑后内容丢失）
  if (currentId.value && editor.value && !editor.value.isDestroyed) {
    saveArticle().catch(() => {})
  }
  docSeq++   // 让还在路上的 loadArticle 结果作废，别再把人拽回旧文章
  currentId.value = null
  setCurrentArticle(null)
  syncUrlArticle(null)   // 回列表 = 地址栏也回列表（否则刷新又跳回那篇文章）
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

/** 点左侧列表打开文章：先标记"用户主动切换"，避免列表刷新的自动恢复抢回去 */
function openArticleFromList(id) {
  userActed = true
  return loadArticle(id)
}

async function loadArticle(id) {
  // ⚠️ 2026-12-04 验收抓到的真 bug：长文章（黎曼那篇 140 个积木）加载要 2–3 秒，
  // 这期间点「新建文章」→ 新建的 POST 先回来、旧文章的 GET 后回来，旧结果把
  // currentId/标题/正文全部盖掉 → 用户以为在新文章里打字，其实写进了上一篇。
  // 用代次号：每次新建/打开/回列表都 +1，异步回来发现代次变了就直接丢弃。
  const seq = ++docSeq
  try {
    const r = await axios.get(`/api/articles/${id}`)
    if (seq !== docSeq) return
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
    syncUrlArticle(a.id)        // 刷新/重开浏览器都停在这篇（用户 2026-11-02）
    refreshOpLogCount()
    log('ARTICLE_LOAD', { id, title: a.title, contentLen: (a.content || '').length })
    message.success('加载完成')
  } catch (e) {
    if (seq === docSeq) message.error('加载失败')
  }
}

async function saveArticle() {
  if (!currentId.value) { message.warning('请先创建一篇文章'); return false }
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
    return true
  } catch (e) {
    message.error(describeApiError(e, '保存'))
    return false
  }
}

// 手动点「保存」按钮：给一条明确的成功提示（自动保存/内部调用走 saveArticle 本身，不弹 toast）
async function onSave() {
  const ok = await saveArticle()
  if (ok) message.success('文章已保存')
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
  const deletedId = currentId.value   // 先留一份：下面会把 currentId 清空，日志不能记成 null
  try {
    await axios.delete(`/api/articles/${currentId.value}`)
    setCurrentArticle(null)
    refreshOpLogCount()
    currentId.value = null
    syncUrlArticle(null)   // 删掉的文章不能再被"刷新恢复"捡回来
    articleTitle.value = ''
    articleStatus.value = 'draft'
    articleTags.value = []
    setHtml('')
    await loadArticles()
    log('ARTICLE_DELETE', { id: deletedId })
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
    // 未配置模型/欠费/限流时后端返回 200 + {error}（不是 4xx），
    // 旧代码直接读 title/content → 标题变空、HTML 被清空、还弹「文章生成完成」，等于静默丢内容。
    if (r.data?.error) { message.error(r.data.error); return }
    if (!r.data?.content) { message.error('AI 返回了空内容，请重试或换模型'); return }
    articleTitle.value = r.data.title || articleTitle.value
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

// ── 套用风格（风格库 → 当前文章） ───────────────────────────────
const showStyleApply = ref(false)
const styleProfiles = ref([])
const loadingStyles = ref(false)
const applyingStyle = ref('')
const styleSeed = ref(0)

const FACET_LABEL = { color: '配色', typography: '字体', layout: '排布', skeleton: '骨架', motion: '动效', voice: '文风' }
const facetLabel = (k) => FACET_LABEL[k] || k

async function openStyleApply () {
  showStyleApply.value = true
  if (styleProfiles.value.length) return
  loadingStyles.value = true
  try {
    const r = await fetch('/api/style/profiles')
    const d = await r.json()
    styleProfiles.value = d.profiles || []
  } catch (e) {
    message.error('读取风格库失败：' + e.message)
  } finally {
    loadingStyles.value = false
  }
}

async function applyStyleProfile (p) {
  applyingStyle.value = p.id
  try {
    const html = getHtml()
    const r = await fetch('/api/style/compose', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ profile_id: p.id, html, seed: styleSeed.value }),
    })
    const d = await r.json()
    if (!r.ok) throw new Error(d.detail || '生成失败')
    // 动效关键帧是 <style>，粘进编辑器会被当成正文；这里只取内容主体
    const clean = String(d.html || '').replace(/^<style[\s\S]*?<\/style>/i, '')
    editorStore.pushUndo()          // 整页快照，Ctrl+Z 一步回退
    editorStore.beginStructural()   // 结构事务不进 Tiptap history
    try {
      editor.value.commands.setContent(clean, false)
    } finally {
      editorStore.endStructural()
    }
    log('STYLE_APPLY', { profile: p.id, seed: styleSeed.value, len: clean.length })
    const unavailable = (d.unavailable || []).map(facetLabel)
    message.success('已套用「' + (d.profile ? d.profile.name : p.name) + '」'
      + (unavailable.length ? '（' + unavailable.join('、') + ' 该画像暂无数据，已跳过）' : ''))
    showStyleApply.value = false
  } catch (e) {
    message.error('套用失败：' + e.message)
  } finally {
    applyingStyle.value = ''
  }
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

    log('IMPORT_WECHAT', { title: articleTitle.value, media_id: resp.data.media_id, report: resp.data.report })
    // 第 55 批 C1：把「发出去掉了什么」直接告诉用户，而不是让他到手机上看白屏
    const rep = resp.data.report || {}
    const alive = rep.anim_alive || 0
    message.success(`导入成功！media_id: ${resp.data.media_id}` + (alive ? `（${alive} 个动画可播）` : ''))
    if (rep.downgraded && rep.downgraded.length) {
      const total = rep.downgraded.reduce((s, d) => s + (d.count || 0), 0)
      message.warning(`已自动降级 ${total} 处微信不支持的动效（内容不会消失，但不会再动）`, { duration: 6000 })
    }
    if ((rep.notes || []).length) log('IMPORT_WECHAT_NOTES', rep.notes)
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
/* 套用风格弹窗 */
.st-hint { font-size: 12px; color: #7a7d85; line-height: 1.7; margin: 0 0 10px; }
.st-row { display: flex; align-items: center; gap: 8px; font-size: 12px; color: #5f6368; margin-bottom: 10px; }
.st-empty { color: #9aa0a6; font-size: 12.5px; padding: 14px 0; }
.st-card { display: flex; align-items: center; justify-content: space-between; gap: 12px;
  border: 1px solid #eef0f3; border-radius: 10px; padding: 9px 12px; margin-bottom: 8px; }
.st-card-main { min-width: 0; }
.st-name { font-size: 13px; font-weight: 600; }
.st-meta { font-size: 11.5px; color: #80868b; margin-top: 2px; }
.st-f { display: inline-block; font-size: 10.5px; color: #b0b3b8; margin-right: 4px; }
.st-f.on { color: #1a73e8; }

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
/* 第 46 批：查询 + 批量管理 */
.art-search { display: flex; align-items: center; gap: 5px; margin: 0 0 8px; }
.art-search .n-input { flex: 1; min-width: 0; }
.art-mini-btn {
  flex-shrink: 0; border: 1px solid #dcdfe6; background: #fff; color: #555;
  border-radius: 5px; padding: 3px 7px; font-size: 11px; line-height: 1.4;
  cursor: pointer; white-space: nowrap;
}
.art-mini-btn:hover { border-color: #1a73e8; color: #1a73e8; }
.art-mini-btn.on { background: #e8f0fe; border-color: #1a73e8; color: #1a73e8; }
.art-mini-btn.danger { color: #c0392b; border-color: #f0c9c4; }
.art-mini-btn:disabled { opacity: .45; cursor: not-allowed; }
.art-batch-bar {
  background: #f5f7fa; border: 1px solid #e8ebf0; border-radius: 7px;
  padding: 6px 7px; margin: 0 0 8px; font-size: 11px; color: #666;
}
.art-batch-line { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.art-batch-line + .art-batch-line { margin-top: 5px; }
.art-batch-select {
  flex: 1; min-width: 0; border: 1px solid #dcdfe6; border-radius: 5px;
  background: #fff; color: #444; padding: 3px 4px; font-size: 11px;
}
.art-check { flex-shrink: 0; font-size: 14px; line-height: 1; margin-right: 6px; color: #bbb; }
.art-check.checked { color: #1a73e8; }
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
/* ── 格式工具栏：最多两行，绝不裁切（2026-10-31 用户拍板改口径）───────────
   历史：2026-10-30 曾要求"单行 32px + 溢出丢进「⋯」"，结果 640px 宽塞不下
   （B/I/U + H1/H2 + 列表/引用 + 撤销/重做 + 作用于/进入/复制/↑↓/＋上下…），
   溢出部分被 `overflow:hidden` 直接切掉、又没滚动条，用户根本点不到。
   现在：**允许折成两行**（高度自适应），宁可多占一行（≈28px）也不能裁内容；
   窄屏时由「⋯」下拉兜底（`.tf-more` 仍在）。 */
.tf-bar {
  display: flex; align-items: center; gap: 2px; row-gap: 4px;
  padding: 4px 6px; margin: 0 auto 8px; width: 640px; max-width: 100%;
  border: 1px solid #e0e0e0; border-radius: 8px; background: #fafafa;
  /* 固定按"两行"给高度：选中积木时第二行会放浮条（作用于/进入/复制…），
     不选中时那一行空着 —— 高度恒定，画布才不会因为选中/取消选中上下跳。
     `align-content:center` 让"只有一行"的状态看起来是居中的，不像漏了一行。 */
  min-height: 64px; box-sizing: border-box;
  align-content: center;
  flex-wrap: wrap;                  /* 两行：不折 = 裁掉，裁掉 = 用不了 */
  overflow: visible;
}
/* 浮条本身是一整块，折行时整体下移；它自己太宽时横向滚动，别再被裁 */
.tf-bar .ctx-bar { max-width: 100%; overflow-x: auto; overflow-y: hidden; }
.tf-more-wrap { position: relative; margin-left: auto; }
.tf-more-btn { height: 24px; padding: 0 8px; }
.tf-more {
  position: absolute; right: 0; top: 28px; z-index: 900;
  background: #fff; border: 1px solid #e0e0e0; border-radius: 8px;
  box-shadow: 0 6px 22px rgba(0,0,0,.12); padding: 8px 10px;
  min-width: 220px;
}
.tf-more-group { display: flex; align-items: center; gap: 5px; margin: 4px 0; }
.tf-more-label { width: 28px; font-size: 11px; color: #999; flex-shrink: 0; }

/* 属性面板可折叠分组（动画组）：整行可点，caret 指示展开态 */
.rp-group-h--fold { cursor: pointer; user-select: none; }
.rp-group-h--fold:hover { color: #1a73e8; }
.rp-fold-hint { margin-left: auto; font-size: 10.5px; color: #aaa; font-weight: 400; }
.rp-caret { display: inline-block; margin-left: 6px; font-size: 10px; color: #999; transition: transform .15s ease; }
.rp-caret.open { transform: rotate(90deg); }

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
/* 进入容器（P2-3b drill-in）：只留"祖先链 + 目标 + 子孙"，其余变暗且不可点 */
.ProseMirror.drill-active [data-drill-dim] { opacity: .15; pointer-events: none; transition: opacity .15s ease; }
.ProseMirror.drill-active [data-drill-keep] { opacity: 1; }
/* 布局模式（P2-3）：只给"真容器"（里层还有 section 的积木）描一圈淡线，叶块不描。
   用 outline 而不是 border —— outline 不参与布局，开关切换不会让版面动一下。
   容器判定用 :has(> .sg-view > section)：.sg-view 是内容层包装，子积木都挂在它下面。 */
.ProseMirror.sg-layout-mode section.sg-block:has(> .sg-view > section) {
  outline: 1px dashed rgba(13, 148, 136, .45);
  outline-offset: -1px;
}
/* 进入容器面包屑（吸顶） */
.drill-bar {
  /* 必须在选中蓝框（500）之上：用户 2026-10-31「框不能从面包屑里穿出来」 */
  position: sticky; top: 0; z-index: 600;
  display: flex; align-items: center; gap: 2px; flex-wrap: wrap;
  max-width: 640px; margin: 0 auto 8px; padding: 5px 10px;
  background: rgba(246,248,251,.97); border: 1px solid #e3e9f2; border-radius: 8px;
  font-size: 12px; box-shadow: 0 2px 8px rgba(20,30,50,.06);
}
.drill-sep { color: #b9c0cc; }
.drill-crumb {
  border: none; background: none; color: #1a73e8; cursor: pointer;
  font-size: 12px; padding: 1px 4px; border-radius: 4px;
}
.drill-crumb:hover { background: #e8f0fe; }
.drill-crumb.on { color: #333; font-weight: 600; cursor: default; }
.drill-exit {
  margin-left: auto; border: 1px solid #e3e6ea; background: #fff; color: #666;
  border-radius: 5px; padding: 1px 8px; font-size: 12px; cursor: pointer;
}
.drill-exit:hover { color: #d93025; border-color: #f3c2c2; background: #fdecec; }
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
/* 2026-10-31 用户：容器一层套一层时"轮廓阴影"很难看 → 去掉。
   ⚠️ 原来的 `section:hover { box-shadow }` 会同时命中**所有祖先 section**
   （hover 到子元素就等于 hover 到父级），所以嵌套越深，亮起的阴影圈数越多，
   正是"一层一层的阴影"。宁可不要这个悬停提示，也不要这种视觉噪音。 */
.ProseMirror section {
  border-radius: 4px;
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

/* 快捷键速查表（P4-D7）：两列排布，读起来像"卡片"而不是一张长表 */
.sc-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 18px; }
.sc-group { break-inside: avoid; }
.sc-title { font-size: 11px; font-weight: 600; color: #1a73e8; margin-bottom: 4px; letter-spacing: .3px; }
.sc-row { display: flex; gap: 8px; font-size: 12px; line-height: 1.9; color: #444; }
.sc-key {
  flex: none; min-width: 96px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 11px; color: #333; background: #f4f6f9; border: 1px solid #e3e7ec;
  border-radius: 4px; padding: 0 5px; line-height: 18px; align-self: center; text-align: center;
}
.sc-desc { color: #666; }
</style>

<style scoped>
/* ── 导入 HTML 对话框（第 63 批）────────────── */
.imp-wrap { display: flex; flex-direction: column; gap: 10px; }
.imp-hint {
  margin: 0; font-size: 12.5px; line-height: 1.75; color: #5C5C5A;
  background: #F6F8F7; border-left: 3px solid #1D9E75;
  padding: 10px 14px; border-radius: 0 6px 6px 0;
}
.imp-hint strong { color: #0F6E56; font-weight: 600; }
.imp-row { display: flex; gap: 10px; align-items: center; }
.imp-chk {
  font-size: 12.5px; color: #555; display: flex; align-items: center;
  gap: 5px; cursor: pointer; white-space: nowrap;
}
.imp-area {
  width: 100%; height: 220px; resize: vertical;
  border: 1px solid #DCDCDC; border-radius: 6px; padding: 10px 12px;
  font-family: ui-monospace, "Cascadia Code", Consolas, monospace;
  font-size: 12px; line-height: 1.6; color: #333; background: #FCFCFC;
  outline: none;
}
.imp-area:focus { border-color: #1a73e8; background: #fff; }
.imp-actions { display: flex; align-items: center; gap: 8px; }
.imp-stat { font-size: 11.5px; color: #777; line-height: 1.7; }
.imp-warn { color: #C2410C; }
.imp-blocks { border-top: 1px dashed #E5E5E5; padding-top: 8px; }
.imp-blocks-h { font-size: 11.5px; color: #888; margin-bottom: 6px; }
.imp-blocks-l { display: flex; flex-wrap: wrap; gap: 5px; }
.imp-block-chip {
  font-size: 11px; color: #555; background: #F2F2F0;
  padding: 2px 7px; border-radius: 3px;
}
.imp-tip { margin: 2px 0 0; font-size: 11.5px; color: #999; }
.imp-tip { margin: 2px 0 0; font-size: 11.5px; color: #999; }
</style>
