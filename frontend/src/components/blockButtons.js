/**
 * 基础积木定义（BlockToolbar 🧱 积木 tab 与 PptStudio 组件菜单共用）
 */
export const BLOCK_BUTTONS = [
  {
    id: 'heading1', icon: 'H₁', label: '大标题', tip: '插入一级标题',
    html: '<section style="padding:14px 16px;margin:10px 0;"><h1 style="font-size:22px;margin:0;line-height:1.5;color:#333;">大标题</h1></section>',
  },
  {
    id: 'heading2', icon: 'H₂', label: '中标题', tip: '插入二级标题',
    html: '<section style="padding:14px 16px;margin:10px 0;"><h2 style="font-size:18px;margin:0;line-height:1.5;color:#333;">中标题</h2></section>',
  },
  {
    id: 'paragraph', icon: '¶', label: '段落', tip: '插入正文段落',
    html: '<section style="padding:14px 16px;margin:10px 0;"><p style="margin:0;line-height:1.8;color:#333;font-size:15px;">请输入正文内容...</p></section>',
  },
  {
    id: 'para-center', icon: '≡', label: '居中文字', tip: '插入居中对齐的文字',
    html: '<section style="padding:14px 16px;margin:10px 0;"><p style="margin:0;line-height:1.8;color:#333;font-size:15px;text-align:center;">居中文字</p></section>',
  },
  {
    id: 'para-right', icon: '≫', label: '右对齐文字', tip: '插入右对齐的文字',
    html: '<section style="padding:14px 16px;margin:10px 0;"><p style="margin:0;line-height:1.8;color:#333;font-size:15px;text-align:right;">右对齐文字</p></section>',
  },
  {
    id: 'para-left', icon: '≪', label: '左对齐文字', tip: '插入左对齐的文字',
    html: '<section style="padding:14px 16px;margin:10px 0;"><p style="margin:0;line-height:1.8;color:#333;font-size:15px;text-align:left;">左对齐文字</p></section>',
  },
  {
    id: 'card', icon: '◻', label: '卡片', tip: '插入信息卡片',
    html: '<section style="padding:16px;margin:10px 0;border:1px solid #eee;"><p style="margin:0;color:#333;font-size:15px;line-height:1.8;">卡片内容</p></section>',
  },
  {
    id: 'divider', icon: '—', label: '分割线', tip: '插入分割线',
    html: '<section style="padding:8px 16px;margin:10px 0;text-align:center;"><div style="border-top:1px solid #ddd;margin:0;"></div></section>',
  },
]
