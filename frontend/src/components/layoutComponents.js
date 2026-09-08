/**
 * 公众号排版组件库
 * 全部组件默认透明底色，无背景
 * 用户可通过颜色面板自定义底色/文字色等
 * 装饰性元素（SVG描边、左侧色条、标签底色等）保留为设计特征
 */

export const componentCategories = [
  { key: 'layoutPreset', label: '📝 版式', icon: '📝' },
  { key: 'header', label: '🏷️ 标题', icon: '🏷️' },
  { key: 'card', label: '📦 卡片', icon: '📦' },
  { key: 'divider', label: '➖ 分割线', icon: '➖' },
  { key: 'layout', label: '📐 布局', icon: '📐' },
  { key: 'quote', label: '💬 引用', icon: '💬' },
  { key: 'imageText', label: '🖼️ 图文', icon: '🖼️' },
  { key: 'link', label: '🔗 超链接', icon: '🔗' },
  { key: 'footer', label: '📱 页脚', icon: '📱' },
]

export const layoutComponents = [
  // ========== 基础版式（居左/居中/右/两端，一点即用） ==========
  {
    id: 'preset-text-left',
    category: 'layoutPreset',
    name: '左对齐文字',
    preview: '正文靠左',
    html: `<section style="margin:12px 0;padding:14px 16px;"><p style="margin:0;font-size:15px;line-height:1.8;color:#333;text-align:left;">左对齐正文文字</p></section>`,
  },
  {
    id: 'preset-text-center',
    category: 'layoutPreset',
    name: '居中文字',
    preview: '正文居中',
    html: `<section style="margin:12px 0;padding:14px 16px;"><p style="margin:0;font-size:15px;line-height:1.8;color:#333;text-align:center;">居中正文文字</p></section>`,
  },
  {
    id: 'preset-text-right',
    category: 'layoutPreset',
    name: '右对齐文字',
    preview: '正文靠右',
    html: `<section style="margin:12px 0;padding:14px 16px;"><p style="margin:0;font-size:15px;line-height:1.8;color:#333;text-align:right;">右对齐正文文字</p></section>`,
  },
  {
    id: 'preset-text-justify',
    category: 'layoutPreset',
    name: '两端对齐文字',
    preview: '正文两端对齐',
    html: `<section style="margin:12px 0;padding:14px 16px;"><p style="margin:0;font-size:15px;line-height:1.8;color:#333;text-align:justify;">两端对齐正文文字内容</p></section>`,
  },
  {
    id: 'preset-title-center',
    category: 'layoutPreset',
    name: '居中标题',
    preview: '标题居中',
    html: `<section style="margin:12px 0;padding:14px 16px;"><h2 style="margin:0;font-size:18px;line-height:1.5;color:#333;font-weight:bold;text-align:center;">居中标题</h2></section>`,
  },
  {
    id: 'preset-title-right',
    category: 'layoutPreset',
    name: '右对齐标题',
    preview: '标题靠右',
    html: `<section style="margin:12px 0;padding:14px 16px;"><h2 style="margin:0;font-size:18px;line-height:1.5;color:#333;font-weight:bold;text-align:right;">右对齐标题</h2></section>`,
  },

  // ========== 标题 ==========
  {
    id: 'h-left-bar',
    category: 'header',
    name: '左侧色块标题',
    preview: '左侧色块+文字',
    html: `<section style="margin:12px 0;display:flex;align-items:center;">
  <span style="display:inline-block;width:6px;height:24px;background:#1a73e8;border-radius:3px;margin-right:10px;"></span>
  <h2 style="margin:0;font-size:18px;color:#333;line-height:1.5;font-weight:bold;">标题文字</h2>
</section>`,
  },
  {
    id: 'h-bottom-line',
    category: 'header',
    name: '底线标题',
    preview: '底部装饰线',
    html: `<section style="margin:12px 0;">
  <h2 style="margin:0 0 8px;font-size:18px;color:#333;line-height:1.5;font-weight:bold;text-align:center;">标题文字</h2>
  <div style="width:60px;height:3px;background:#1a73e8;margin:0 auto;border-radius:2px;"></div>
</section>`,
  },
  {
    id: 'h-double-line',
    category: 'header',
    name: '双线标题',
    preview: '上下双线',
    html: `<section style="margin:16px 0;text-align:center;">
  <div style="border-top:2px solid #1a73e8;height:2px;"></div>
  <h2 style="margin:8px 0;font-size:17px;color:#333;line-height:1.5;font-weight:bold;display:inline-block;padding:0 16px;">标题文字</h2>
  <div style="border-top:2px solid #1a73e8;height:2px;"></div>
</section>`,
  },
  {
    id: 'h-bg-yellow',
    category: 'header',
    name: '黄色底色标题',
    preview: '秀米黄底色',
    html: `<section style="margin:12px 0;text-align:center;">
  <h2 style="display:inline-block;margin:0;padding:8px 24px;font-size:17px;color:#3e3e3e;line-height:1.5;font-weight:bold;border-radius:4px;border:1px solid #f9dc3d;">标题文字</h2>
</section>`,
  },
  {
    id: 'h-bg-orange',
    category: 'header',
    name: '橙色底色标题',
    preview: '秀米橙底色',
    html: `<section style="margin:12px 0;text-align:center;">
  <h2 style="display:inline-block;margin:0;padding:8px 24px;font-size:17px;color:#3e3e3e;line-height:1.5;font-weight:bold;border-radius:4px;border:1px solid #ffcf50;">标题文字</h2>
</section>`,
  },
  {
    id: 'h-left-border',
    category: 'header',
    name: '左边竖条标题',
    preview: '左边竖条装饰',
    html: `<section style="margin:12px 0;">
  <h2 style="margin:0;padding-left:14px;font-size:18px;color:#333;line-height:1.5;font-weight:bold;border-left:4px solid #f9dc3d;">标题文字</h2>
</section>`,
  },
  {
    id: 'h-icon-tag',
    category: 'header',
    name: '图标标签标题',
    preview: '图标+标签',
    html: `<section style="margin:12px 0;display:flex;align-items:center;gap:8px;">
  <span style="display:inline-block;padding:2px 10px;font-size:12px;color:#1a73e8;border:1px solid #1a73e8;border-radius:3px;white-space:nowrap;">推荐</span>
  <h2 style="margin:0;font-size:17px;color:#333;line-height:1.5;font-weight:bold;">标题文字</h2>
</section>`,
  },

  // ========== 卡片（去掉底色和有色边框，只保留圆角和留白）==========
  {
    id: 'card-yellow',
    category: 'card',
    name: '黄色卡片',
    preview: '秀米经典黄',
    html: `<section style="margin:12px 0;border-radius:9px;padding:18px 20px;border:1px solid #e0e0e0;">
  <p style="margin:0 0 8px;font-size:15px;color:#333;line-height:1.8;font-weight:bold;">标题</p>
  <p style="margin:0;font-size:14px;color:#666;line-height:1.8;">卡片内容文字描述</p>
</section>`,
  },
  {
    id: 'card-blue',
    category: 'card',
    name: '蓝色卡片',
    preview: '秀米经典蓝',
    html: `<section style="margin:12px 0;border-radius:9px;padding:18px 20px;border:1px solid #e0e0e0;">
  <p style="margin:0 0 8px;font-size:15px;color:#333;line-height:1.8;font-weight:bold;">📌 提示</p>
  <p style="margin:0;font-size:14px;color:#666;line-height:1.8;">卡片内容文字描述</p>
</section>`,
  },
  {
    id: 'card-green',
    category: 'card',
    name: '绿色卡片',
    preview: '秀米经典绿',
    html: `<section style="margin:12px 0;border-radius:9px;padding:18px 20px;border:1px solid #e0e0e0;">
  <p style="margin:0 0 8px;font-size:15px;color:#333;line-height:1.8;font-weight:bold;">✅ 完成</p>
  <p style="margin:0;font-size:14px;color:#666;line-height:1.8;">卡片内容文字描述</p>
</section>`,
  },
  {
    id: 'card-orange',
    category: 'card',
    name: '橙色卡片',
    preview: '秀米经典橙',
    html: `<section style="margin:12px 0;border-radius:9px;padding:18px 20px;border:1px solid #e0e0e0;">
  <p style="margin:0 0 8px;font-size:15px;color:#333;line-height:1.8;font-weight:bold;">⚠️ 注意</p>
  <p style="margin:0;font-size:14px;color:#666;line-height:1.8;">卡片内容文字描述</p>
</section>`,
  },
  {
    id: 'card-shadow',
    category: 'card',
    name: '投影卡片',
    preview: '带阴影效果',
    html: `<section style="margin:12px 0;border-radius:9px;padding:20px;box-shadow:0 2px 12px rgba(0,0,0,0.08);">
  <p style="margin:0 0 8px;font-size:15px;color:#333;line-height:1.8;font-weight:bold;text-align:center;">📢 通知</p>
  <p style="margin:0;font-size:14px;color:#666;line-height:1.8;text-align:center;">卡片内容文字描述</p>
</section>`,
  },
  {
    id: 'card-border-left',
    category: 'card',
    name: '左边框卡片',
    preview: '左侧色带',
    html: `<section style="margin:12px 0;display:flex;">
  <div style="width:5px;background:#1a73e8;border-radius:3px 0 0 3px;"></div>
  <div style="flex:1;padding:14px 18px;border-radius:0 9px 9px 0;">
    <p style="margin:0;font-size:15px;color:#333;line-height:1.8;">卡片内容文字描述</p>
  </div>
</section>`,
  },
  {
    id: 'card-icon-top',
    category: 'card',
    name: '图标卡片',
    preview: '顶部图标',
    html: `<section style="margin:12px 0;text-align:center;border-radius:9px;padding:24px 18px;">
  <div style="font-size:36px;margin-bottom:8px;">💡</div>
  <p style="margin:0 0 6px;font-size:16px;color:#333;line-height:1.5;font-weight:bold;">温馨提示</p>
  <p style="margin:0;font-size:14px;color:#666;line-height:1.8;">卡片内容文字描述</p>
</section>`,
  },
  {
    id: 'card-dashed',
    category: 'card',
    name: '虚线边框卡片',
    preview: '虚线风格',
    html: `<section style="margin:12px 0;border:1px dashed #ccc;border-radius:9px;padding:16px 18px;text-align:center;">
  <p style="margin:0;font-size:15px;color:#333;line-height:1.8;">卡片内容文字描述</p>
</section>`,
  },
  {
    id: 'card-bg-dark',
    category: 'card',
    name: '深色卡片',
    preview: '深底白字',
    html: `<section style="margin:12px 0;border-radius:9px;padding:20px;text-align:center;border:1px solid #e0e0e0;">
  <p style="margin:0 0 8px;font-size:16px;color:#333;line-height:1.5;font-weight:bold;">标题</p>
  <p style="margin:0;font-size:14px;color:#666;line-height:1.8;">卡片内容文字描述</p>
</section>`,
  },
  {
    id: 'card-gradient',
    category: 'card',
    name: '渐变卡片',
    preview: '蓝紫渐变',
    html: `<section style="margin:12px 0;border-radius:9px;padding:20px;text-align:center;border:1px solid #e0e0e0;">
  <p style="margin:0 0 8px;font-size:16px;color:#333;line-height:1.5;font-weight:bold;">标题</p>
  <p style="margin:0;font-size:14px;color:#666;line-height:1.8;">卡片内容文字描述</p>
</section>`,
  },
  {
    id: 'card-number',
    category: 'card',
    name: '数字序号卡',
    preview: '带大数字',
    html: `<section style="margin:12px 0;display:flex;gap:14px;align-items:flex-start;">
  <div style="width:40px;height:40px;border:2px solid #1a73e8;border-radius:50%;display:flex;align-items:center;justify-content:center;flex-shrink:0;">
    <span style="color:#1a73e8;font-size:20px;font-weight:bold;">1</span>
  </div>
  <div style="flex:1;">
    <p style="margin:0 0 4px;font-size:15px;color:#333;line-height:1.5;font-weight:bold;">第一步</p>
    <p style="margin:0;font-size:14px;color:#666;line-height:1.8;">步骤说明内容</p>
  </div>
</section>`,
  },

  // ========== 分割线 ==========
  {
    id: 'divider-thin',
    category: 'divider',
    name: '细线分割',
    preview: '简单细线',
    html: `<section style="margin:20px 0;border-top:1px solid #e0e0e0;height:1px;"></section>`,
  },
  {
    id: 'divider-dashed',
    category: 'divider',
    name: '虚线分割',
    preview: '简单虚线',
    html: `<section style="margin:20px 0;border-top:1px dashed #ccc;height:1px;"></section>`,
  },
  {
    id: 'divider-dot',
    category: 'divider',
    name: '圆点分割',
    preview: '三个圆点',
    html: `<section style="margin:20px 0;text-align:center;font-size:16px;color:#ccc;letter-spacing:8px;">· · ·</section>`,
  },
  {
    id: 'divider-color',
    category: 'divider',
    name: '彩色分割',
    preview: '蓝色实线',
    html: `<section style="margin:20px 0;border-top:2px solid #1a73e8;height:2px;"></section>`,
  },
  {
    id: 'divider-gradient',
    category: 'divider',
    name: '渐变分割',
    preview: '渐变淡出',
    html: `<section style="margin:20px 0;height:2px;background:linear-gradient(90deg,transparent,#1a73e8,transparent);"></section>`,
  },
  {
    id: 'divider-line-text',
    category: 'divider',
    name: '文字分割线',
    preview: '中间有文字',
    html: `<section style="margin:20px 0;display:flex;align-items:center;color:#999;font-size:13px;">
  <span style="flex:1;border-top:1px solid #e0e0e0;"></span>
  <span style="padding:0 12px;white-space:nowrap;">正文</span>
  <span style="flex:1;border-top:1px solid #e0e0e0;"></span>
</section>`,
  },
  {
    id: 'divider-double',
    category: 'divider',
    name: '双线分割',
    preview: '双实线',
    html: `<section style="margin:20px 0;">
  <div style="border-top:1px solid #e0e0e0;height:4px;"></div>
  <div style="border-top:1px solid #e0e0e0;height:1px;"></div>
</section>`,
  },

  // ========== 布局（flex 容器，去掉底色）==========
  {
    id: 'layout-2col',
    category: 'layout',
    name: '两栏布局',
    preview: '两栏等宽',
    html: `<section style="margin:12px 0;display:flex;">
  <section style="flex:1;min-width:0;padding:14px 12px;text-align:center;">
    <section style="display:block;"><p style="margin:0;font-size:14px;color:#333;line-height:1.8;">左栏</p></section>
  </section>
  
  <section style="flex:1;min-width:0;padding:14px 12px;text-align:center;">
    <section style="display:block;"><p style="margin:0;font-size:14px;color:#333;line-height:1.8;">右栏</p></section>
  </section>
</section>`,
  },
  {
    id: 'layout-3col',
    category: 'layout',
    name: '三栏布局',
    preview: '三栏等宽+分隔线',
    html: `<section style="margin:12px 0;display:flex;">
  <section style="flex:1;min-width:0;padding:10px 8px;text-align:center;">
    <section style="display:block;"><p style="margin:0;font-size:13px;color:#333;line-height:1.6;">栏目一</p></section>
  </section>
  
  <section style="flex:1;min-width:0;padding:10px 8px;text-align:center;">
    <section style="display:block;"><p style="margin:0;font-size:13px;color:#333;line-height:1.6;">栏目二</p></section>
  </section>
  
  <section style="flex:1;min-width:0;padding:10px 8px;text-align:center;">
    <section style="display:block;"><p style="margin:0;font-size:13px;color:#333;line-height:1.6;">栏目三</p></section>
  </section>
</section>`,
  },
  {
    id: 'layout-2col-wide',
    category: 'layout',
    name: '左窄右宽',
    preview: '左侧栏+主区',
    html: `<section style="margin:12px 0;display:flex;">
  <section style="width:30%;min-width:0;padding:12px;text-align:center;">
    <section style="display:block;"><p style="margin:0;font-size:13px;color:#666;line-height:1.6;">侧栏</p></section>
  </section>
  
  <section style="flex:1;min-width:0;padding:12px 14px;">
    <section style="display:block;"><p style="margin:0;font-size:14px;color:#333;line-height:1.8;">主区域内容文字</p></section>
  </section>
</section>`,
  },
  {
    id: 'layout-2row',
    category: 'layout',
    name: '上下布局',
    preview: '上下分层+分隔线',
    html: `<section style="margin:12px 0;">
  <section style="padding:12px 14px;text-align:center;">
    <section style="display:block;"><p style="margin:0;font-size:14px;color:#333;line-height:1.8;">上部分内容</p></section>
  </section>
  <section style="border-top:1px solid #e0e0e0;margin:0 8px;height:1px;overflow:visible;"></section>
  <section style="padding:12px 14px;text-align:center;">
    <section style="display:block;"><p style="margin:0;font-size:14px;color:#333;line-height:1.8;">下部分内容</p></section>
  </section>
</section>`,
  },
  {
    id: 'layout-card-row',
    category: 'layout',
    name: '图标横排',
    preview: '三个图标横排',
    html: `<section style="margin:12px 0;display:flex;gap:12px;justify-content:center;">
  <div style="flex:0 1 33.33%;min-width:0;text-align:center;padding:12px 8px;">
    <div style="width:48px;height:48px;border-radius:50%;display:flex;align-items:center;justify-content:center;margin:0 auto 6px;font-size:20px;">📚</div>
    <p style="margin:0;font-size:13px;color:#333;line-height:1.5;">学习</p>
  </div>
  <div style="flex:0 1 33.33%;min-width:0;text-align:center;padding:12px 8px;">
    <div style="width:48px;height:48px;border-radius:50%;display:flex;align-items:center;justify-content:center;margin:0 auto 6px;font-size:20px;">🏃</div>
    <p style="margin:0;font-size:13px;color:#333;line-height:1.5;">运动</p>
  </div>
  <div style="flex:0 1 33.33%;min-width:0;text-align:center;padding:12px 8px;">
    <div style="width:48px;height:48px;border-radius:50%;display:flex;align-items:center;justify-content:center;margin:0 auto 6px;font-size:20px;">🎨</div>
    <p style="margin:0;font-size:13px;color:#333;line-height:1.5;">艺术</p>
  </div>
</section>`,
  },

  // ========== 表格（去掉行列背景色）==========
  {
    id: 'table-3col',
    category: 'layout',
    name: '三列表格',
    preview: '3列表格',
    html: `<section style="margin:12px 0;">
  <table style="width:100%;border-collapse:collapse;font-size:14px;color:#333;">
    <thead>
      <tr>
        <th style="padding:10px 12px;border:1px solid #e0e0e0;text-align:center;">项目</th>
        <th style="padding:10px 12px;border:1px solid #e0e0e0;text-align:center;">内容</th>
        <th style="padding:10px 12px;border:1px solid #e0e0e0;text-align:center;">备注</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td style="padding:8px 12px;border:1px solid #e0e0e0;text-align:center;">数据A</td>
        <td style="padding:8px 12px;border:1px solid #e0e0e0;text-align:center;">描述</td>
        <td style="padding:8px 12px;border:1px solid #e0e0e0;text-align:center;">说明</td>
      </tr>
      <tr>
        <td style="padding:8px 12px;border:1px solid #e0e0e0;text-align:center;">数据B</td>
        <td style="padding:8px 12px;border:1px solid #e0e0e0;text-align:center;">描述</td>
        <td style="padding:8px 12px;border:1px solid #e0e0e0;text-align:center;">说明</td>
      </tr>
    </tbody>
  </table>
</section>`,
  },
  {
    id: 'table-2col',
    category: 'layout',
    name: '两列简约表',
    preview: '2列无边框',
    html: `<section style="margin:12px 0;">
  <table style="width:100%;border-collapse:collapse;font-size:14px;color:#333;">
    <tbody>
      <tr>
        <td style="padding:8px 12px;color:#999;white-space:nowrap;vertical-align:top;">名称</td>
        <td style="padding:8px 12px;">具体内容描述</td>
      </tr>
      <tr>
        <td style="padding:8px 12px;color:#999;white-space:nowrap;vertical-align:top;border-top:1px solid #eee;">时间</td>
        <td style="padding:8px 12px;border-top:1px solid #eee;">2024年9月</td>
      </tr>
      <tr>
        <td style="padding:8px 12px;color:#999;white-space:nowrap;vertical-align:top;border-top:1px solid #eee;">地点</td>
        <td style="padding:8px 12px;border-top:1px solid #eee;">学校报告厅</td>
      </tr>
    </tbody>
  </table>
</section>`,
  },

  // ========== 引用（去掉底色）==========
  {
    id: 'quote-gray',
    category: 'quote',
    name: '灰底引用',
    preview: '灰色引用框',
    html: `<section style="margin:12px 0;border-radius:9px;padding:16px 18px;border:1px solid #e0e0e0;">
  <p style="margin:0;font-size:15px;color:#666;line-height:1.8;font-style:italic;">"引用文字内容"</p>
</section>`,
  },
  {
    id: 'quote-left',
    category: 'quote',
    name: '左边框引用',
    preview: '蓝色左侧框',
    html: `<section style="margin:12px 0;border-left:4px solid #1a73e8;padding:14px 18px;border-radius:0 9px 9px 0;">
  <p style="margin:0;font-size:15px;color:#555;line-height:1.8;">引用文字内容</p>
</section>`,
  },
  {
    id: 'quote-yellow',
    category: 'quote',
    name: '黄底高亮',
    preview: '黄色引用',
    html: `<section style="margin:12px 0;border-radius:9px;padding:14px 18px;border:1px solid #e0e0e0;">
  <p style="margin:0;font-size:15px;color:#333;line-height:1.8;">📌 重点：引用文字内容</p>
</section>`,
  },
  {
    id: 'quote-icon',
    category: 'quote',
    name: '引号引用',
    preview: '带大引号',
    html: `<section style="margin:12px 0;text-align:center;border-radius:9px;padding:20px;">
  <div style="font-size:40px;color:#ddd;line-height:1;margin-bottom:4px;">"</div>
  <p style="margin:0;font-size:16px;color:#555;line-height:1.8;font-style:italic;">引用名言或金句</p>
  <p style="margin:6px 0 0;font-size:13px;color:#999;">—— 出处</p>
</section>`,
  },

  // ========== 图文组合（去掉占位图片底色）==========
  {
    id: 'img-left',
    category: 'imageText',
    name: '左图右文',
    preview: '图左文字右',
    html: `<section style="margin:12px 0;display:flex;gap:14px;align-items:flex-start;">
  <div class="sg-img-ph" style="width:120px;height:120px;flex-shrink:0;border-radius:9px;overflow:hidden;border:1px solid #e0e0e0;display:flex;align-items:center;justify-content:center;font-size:12px;color:#999;cursor:pointer;">🖼️ 点击插入图片</div>
  <div style="flex:1;min-width:0;">
    <p style="margin:0 0 6px;font-size:16px;color:#333;line-height:1.5;font-weight:bold;">图片标题</p>
    <p style="margin:0;font-size:14px;color:#666;line-height:1.6;">图片描述文字内容</p>
  </div>
</section>`,
  },
  {
    id: 'img-top',
    category: 'imageText',
    name: '上图下文',
    preview: '图上文字下',
    html: `<section style="margin:12px 0;">
  <div class="sg-img-ph" style="width:100%;height:180px;border-radius:9px;overflow:hidden;border:1px solid #e0e0e0;display:flex;align-items:center;justify-content:center;font-size:13px;color:#999;margin-bottom:10px;cursor:pointer;">🖼️ 点击插入图片</div>
  <p style="margin:0 0 4px;font-size:16px;color:#333;line-height:1.5;font-weight:bold;">图片标题</p>
  <p style="margin:0;font-size:14px;color:#666;line-height:1.6;">图片描述文字内容</p>
</section>`,
  },
  {
    id: 'img-two',
    category: 'imageText',
    name: '双图并排',
    preview: '双图排列',
    html: `<section style="margin:12px 0;display:flex;gap:8px;">
  <div class="sg-img-ph" style="flex:1;height:120px;border-radius:6px;overflow:hidden;border:1px solid #e0e0e0;display:flex;align-items:center;justify-content:center;font-size:12px;color:#999;cursor:pointer;">🖼️ 图1</div>
  <div class="sg-img-ph" style="flex:1;height:120px;border-radius:6px;overflow:hidden;border:1px solid #e0e0e0;display:flex;align-items:center;justify-content:center;font-size:12px;color:#999;cursor:pointer;">🖼️ 图2</div>
</section>`,
  },

  // ========== 滑动图集（横滑切换：overflow-x + scroll-snap，微信内置浏览器原生触摸滑动） ==========
  {
    id: 'swipe-gallery',
    category: 'imageText',
    name: '横滑图集',
    preview: '左右滑动切换图片',
    html: `<section style="margin:12px 0;">
  <div style="display:flex;gap:10px;overflow-x:auto;scroll-snap-type:x mandatory;-webkit-overflow-scrolling:touch;padding:2px;border-radius:10px;">
    <div class="sg-img-ph" data-fill="1" style="flex:0 0 84%;scroll-snap-align:center;aspect-ratio:4/3;border:1px dashed #c9d2de;border-radius:10px;background:#f7f8fa;display:flex;align-items:center;justify-content:center;font-size:13px;color:#999;cursor:pointer;">🖼️ 图1（左右滑动）</div>
    <div class="sg-img-ph" data-fill="1" style="flex:0 0 84%;scroll-snap-align:center;aspect-ratio:4/3;border:1px dashed #c9d2de;border-radius:10px;background:#f7f8fa;display:flex;align-items:center;justify-content:center;font-size:13px;color:#999;cursor:pointer;">🖼️ 图2</div>
    <div class="sg-img-ph" data-fill="1" style="flex:0 0 84%;scroll-snap-align:center;aspect-ratio:4/3;border:1px dashed #c9d2de;border-radius:10px;background:#f7f8fa;display:flex;align-items:center;justify-content:center;font-size:13px;color:#999;cursor:pointer;">🖼️ 图3</div>
    <div class="sg-img-ph" data-fill="1" style="flex:0 0 84%;scroll-snap-align:center;aspect-ratio:4/3;border:1px dashed #c9d2de;border-radius:10px;background:#f7f8fa;display:flex;align-items:center;justify-content:center;font-size:13px;color:#999;cursor:pointer;">🖼️ 图4</div>
  </div>
  <div style="text-align:center;font-size:11px;color:#bbb;margin-top:8px;">← 左右滑动查看更多 →</div>
</section>`,
  },

  // ========== 超链接（秀米中"按钮"实为超链接：点击跳转外部链接）==========
  {
    id: 'link-text',
    category: 'link',
    name: '文字链接',
    preview: '带下划线的文字链接',
    html: `<section style="margin:12px 0;text-align:center;">
  <a href="#" style="font-size:15px;color:#1a73e8;text-decoration:underline;">链接文字</a>
</section>`,
  },
  {
    id: 'link-blue',
    category: 'link',
    name: '蓝色链接按钮',
    preview: '填充蓝色按钮样式',
    html: `<section style="margin:16px 0;text-align:center;">
  <a href="#" style="display:inline-block;padding:12px 36px;border-radius:25px;font-size:15px;text-decoration:none;border:2px solid #1a73e8;color:#1a73e8;">点击查看详情</a>
</section>`,
  },
  {
    id: 'link-yellow',
    category: 'link',
    name: '黄色链接按钮',
    preview: '秀米风格黄',
    html: `<section style="margin:16px 0;text-align:center;">
  <a href="#" style="display:inline-block;padding:12px 36px;border-radius:25px;font-size:15px;text-decoration:none;font-weight:bold;border:2px solid #f9dc3d;color:#3e3e3e;">立即报名</a>
</section>`,
  },
  {
    id: 'link-outline',
    category: 'link',
    name: '描边链接按钮',
    preview: '白色底描边',
    html: `<section style="margin:16px 0;text-align:center;">
  <a href="#" style="display:inline-block;color:#1a73e8;border:2px solid #1a73e8;padding:10px 34px;border-radius:25px;font-size:15px;text-decoration:none;">了解更多</a>
</section>`,
  },
  {
    id: 'link-card',
    category: 'link',
    name: '卡片式链接',
    preview: '整卡可点击跳转',
    html: `<section style="margin:12px 0;border:1px solid #e0e0e0;border-radius:9px;overflow:hidden;">
  <a href="#" style="display:block;text-decoration:none;padding:14px 16px;">
    <span style="display:block;font-size:15px;color:#333;font-weight:bold;line-height:1.5;margin-bottom:4px;">卡片链接标题</span>
    <span style="display:block;font-size:13px;color:#999;line-height:1.6;">卡片链接描述文字，点击跳转</span>
  </a>
</section>`,
  },
  {
    id: 'link-group',
    category: 'link',
    name: '双链接',
    preview: '两个链接按钮',
    html: `<section style="margin:16px 0;text-align:center;display:flex;gap:10px;justify-content:center;">
  <a href="#" style="display:inline-block;padding:10px 24px;border-radius:25px;font-size:14px;text-decoration:none;border:2px solid #1a73e8;color:#1a73e8;">主要链接</a>
  <a href="#" style="display:inline-block;color:#666;border:1px solid #ddd;padding:10px 24px;border-radius:25px;font-size:14px;text-decoration:none;">次要链接</a>
</section>`,
  },

  // ========== 页脚（去掉底色）==========
  {
    id: 'footer-qr',
    category: 'footer',
    name: '二维码关注',
    preview: '公众号二维码',
    html: `<section style="margin:24px 0;padding:24px 20px;border-radius:12px;text-align:center;border:1px solid #eee;">
  <div style="width:110px;height:110px;margin:0 auto 10px;border:1px solid #ddd;border-radius:8px;display:flex;align-items:center;justify-content:center;font-size:12px;color:#999;">二维码</div>
  <p style="margin:0 0 4px;font-size:15px;color:#333;font-weight:bold;">长按识别二维码</p>
  <p style="margin:0;font-size:13px;color:#999;">关注公众号获取更多内容</p>
</section>`,
  },
  {
    id: 'footer-simple',
    category: 'footer',
    name: '简单页脚',
    preview: '版权信息',
    html: `<section style="margin:24px 0;padding:16px 0;border-top:1px solid #e0e0e0;text-align:center;">
  <p style="margin:0 0 4px;font-size:13px;color:#999;line-height:1.6;">编辑 | 某某学校</p>
  <p style="margin:0;font-size:13px;color:#999;line-height:1.6;">审核 | 某某部门</p>
</section>`,
  },
  {
    id: 'footer-info',
    category: 'footer',
    name: '信息尾栏',
    preview: '完整信息尾',
    html: `<section style="margin:24px 0;padding:20px;border-radius:12px;text-align:center;border:1px solid #eee;">
  <p style="margin:0 0 8px;font-size:15px;color:#333;font-weight:bold;">某某学校公众号</p>
  <p style="margin:0 0 3px;font-size:12px;color:#999;line-height:1.6;">文案｜某某部门</p>
  <p style="margin:0 0 3px;font-size:12px;color:#999;line-height:1.6;">摄影｜某某</p>
  <p style="margin:0;font-size:12px;color:#999;line-height:1.6;">审核｜某某</p>
</section>`,
  },
  {
    id: 'footer-follow',
    category: 'footer',
    name: '关注引导',
    preview: '关注引导',
    html: `<section style="margin:24px 0;padding:20px;border-radius:12px;text-align:center;border:1px solid #eee;">
  <p style="margin:0 0 6px;font-size:16px;color:#333;font-weight:bold;">感谢阅读</p>
  <p style="margin:0;font-size:13px;color:#666;line-height:1.6;">如果喜欢我们的内容，欢迎关注转发</p>
</section>`,
  },
]
