/**
 * 字体库：文字图层可选字体
 * - value = CSS font-family（编辑器显示 + 公众号导出，读者设备有则显示、无则降级系统默认）
 * - file = 转形状用字体文件（public/fonts 下；空 = 转形状回退黑体）
 * 公众号限制：不支持 @font-face 外部字体，只能用系统字体，故提供常见系统字体
 */
export const FONTS = [
  { value: '', name: '默认（跟随系统）', file: '' },
  { value: 'SimHei', name: '黑体', file: 'simhei.ttf' },
  { value: 'KaiTi', name: '楷体', file: 'simkai.ttf' },
  { value: 'FangSong', name: '仿宋', file: 'simfang.ttf' },
  { value: 'SimSun', name: '宋体', file: 'simsun.ttf' },
  { value: 'Microsoft YaHei', name: '微软雅黑', file: 'msyh.ttf' },
  { value: 'DengXian', name: '等线', file: '' },
  { value: 'PingFang SC', name: '苹方', file: '' },
  { value: 'Arial', name: 'Arial', file: '' },
]

/** 根据 fontFamily 找转形状字体文件（无则回退黑体） */
export function fontFileFor(family) {
  const f = FONTS.find(x => x.value === family && x.file)
  return f ? f.file : 'simhei.ttf'
}
