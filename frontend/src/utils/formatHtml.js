/**
 * 公众号排版导出工具
 * 将 Tiptap 内容格式化为适合公众号的 HTML
 */

/**
 * 格式化文章内容为公众号适用格式
 * @param {string} rawHtml - Tiptap 输出的原始 HTML
 * @param {object} options
 * @param {string} options.title - 文章标题
 * @param {string} [options.mode='clipboard'] - 'clipboard' | 'export' | 'wechat'
 * @returns {string} 格式化后的 HTML
 */
export function formatArticleHtml(rawHtml, options = {}) {
  const { title = '', mode = 'clipboard', background = '' } = options

  if (!rawHtml) return ''

  // 1. 解析 HTML
  const parser = new DOMParser()
  const doc = parser.parseFromString(rawHtml, 'text/html')
  const body = doc.body

  // 2. 清理 Tiptap/ProseMirror 数据属性
  cleanDataAttributes(body)

  // 3. 为裸露的块元素添加边距
  normalizeBlockMargins(body)

  // 4. 处理图片 URL（保持原样，见函数注释）
  dropDeadRefs(body)

  // 5. 移除空节点
  removeEmptyNodes(body)

  // 5.5 缩放折算成字号（P4 · 2026-11-02）
  // 编辑器里"缩放文字块"用的是 transform:scale；公众号/剪贴板对 transform 的支持不可靠，
  // 于是导出的字号还是原来的 → 编辑器里看着大、发出去变回去。
  // 这里把**纯文字块**的等比 scale 折成 font-size（并把 scale 从 transform 里摘掉），
  // 折完等于"用字号变大"，浏览器 / 微信算出来都一样；非等比（图片类）不折，保持原样。
  foldTextScale(body)

  // 6. 获取干净的 HTML
  let cleanHtml = body.innerHTML
  const bgStyle = background ? ` style="background:${escapeHtml(background)}"` : ''
  // 导出模式的 body CSS 里**不能再带 `style="…"`**（那是 HTML 属性语法，写进 CSS 整条声明失效）。
  // 旧实现直接 slice(1) 拼进去 → `body { …; style="background:#f5f5f5" }`，
  // 浏览器整条丢弃，于是「文章背景」在导出的单文件里从来没生效过。
  const bgCss = background ? ` background:${escapeHtml(background)};` : ''

  // 7. 根据模式输出
  if (mode === 'clipboard') {
    // 剪贴板模式：纯内容 HTML，无外层包裹
    return cleanHtml
  }

  if (mode === 'export') {
    // 导出模式：完整 HTML 文档（文章背景铺在 body）
    return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>${escapeHtml(title)}</title>
  <style>
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; font-size: 15px; line-height: 1.8; color: #333; padding: 20px; max-width: 640px; margin: 0 auto;${bgCss} }
    img { max-width: 100%; height: auto; }
  </style>
</head>
<body${bgStyle}>${cleanHtml}</body>
</html>`
  }

  if (mode === 'wechat') {
    // 公众号模式：内容外包一层带背景的容器（微信正文背景）
    return background
      ? `<section${bgStyle}>${cleanHtml}</section>`
      : cleanHtml
  }

  return cleanHtml
}

/**
 * 复制到剪贴板（纯内容 HTML）：图片转 base64 内嵌，粘贴到公众号编辑器也能显示/自动转存
 */
export async function getClipboardHtml(rawHtml, title = '') {
  let html = formatArticleHtml(rawHtml, { title, mode: 'clipboard' })
  html = await inlineImages(html)
  return html
}

/**
 * 下载导出（完整 HTML 文档）
 */
/**
 * 导出 HTML（单文件自包含）：本地/外链图片内嵌为 base64，双击文件即可完整显示
 */
export async function getExportHtml(rawHtml, title = '', background = '') {
  let html = formatArticleHtml(rawHtml, { title, mode: 'export', background })
  html = await inlineImages(html)
  return html
}

async function inlineImages(html) {
  const temp = document.createElement('div')
  temp.innerHTML = html
  const targets = []
  temp.querySelectorAll('img').forEach(el => targets.push({ el, attr: 'src' }))
  temp.querySelectorAll('image').forEach(el => targets.push({ el, attr: 'href' }))
  for (const { el, attr } of targets) {
    const src = el.getAttribute(attr)
    if (!src || src.startsWith('data:')) continue
    try {
      const blob = await fetchImageBlob(src)
      if (!blob.type.startsWith('image/')) continue
      const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader()
        reader.onload = () => resolve(reader.result)
        reader.onerror = reject
        reader.readAsDataURL(blob)
      })
      el.setAttribute(attr, dataUrl)
    } catch {
      // 加载失败：相对路径兜底转完整 URL（至少本机能显示）
      if (src.startsWith('/')) el.setAttribute(attr, location.origin + src)
    }
  }
  return temp.innerHTML
}

/**
 * 取图片二进制。先直连；跨域被拒（微信图床 mmbiz.qpic.cn 就是这种）再走本站代理。
 * 2026-12-04 验收：导出时 6 张微信图全部 fetch 失败 → 导出的"自包含 HTML"其实没内嵌，
 * 断网/换机打开就是破图，但界面上没有任何提示。代理端点本身带 SSRF 校验与缓存。
 */
async function fetchImageBlob(src) {
  // 外链图优先走本站代理：微信图床等带防盗链的站点直连必失败（还会在控制台刷一片 CORS 红字），
  // 代理端点自带 Referer 与 SSRF 校验，成功后同样能拿到二进制。
  if (/^https?:/i.test(src)) {
    try {
      const resp = await fetch('/api/contentcraft/proxy-image?url=' + encodeURIComponent(src))
      if (resp.ok) return await resp.blob()
    } catch { /* 代理失败再试直连 */ }
  }
  const resp = await fetch(src)
  if (resp.ok) return await resp.blob()
  throw new Error('image fetch failed')
}


// ====== 辅助函数 ======

function cleanDataAttributes(root) {
  // 移除 Tiptap/ProseMirror 添加的 data-* 属性
  const attrsToRemove = [
    'data-type', 'data-id', 'data-node-type',
    'data-view', 'data-placeholder-active',
    'data-box', 'data-sg-path', 'data-anim',
  ]
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT, null, false)
  while (walker.nextNode()) {
    const el = walker.currentNode
    attrsToRemove.forEach(attr => el.removeAttribute(attr))
    // 移除空 class
    if (el.hasAttribute('class') && el.getAttribute('class').trim() === '') {
      el.removeAttribute('class')
    }
  }
}

function normalizeBlockMargins(root) {
  // 为直接子元素的裸露块级元素添加合理边距
  const children = Array.from(root.children)
  children.forEach(el => {
    const tag = el.tagName.toLowerCase()
    // 如果元素没有内联 margin 且是块级元素，添加默认边距
    if (!el.getAttribute('style')?.includes('margin') && !el.closest('section')) {
      if (['h1', 'h2', 'h3', 'p', 'blockquote', 'ul', 'ol', 'pre', 'table'].includes(tag)) {
        const currentStyle = el.getAttribute('style') || ''
        el.setAttribute('style', `${currentStyle};margin:8px 0`.replace(/^;/, ''))
      }
    }
  })
}

/**
 * 导出/复制前清掉「已经无用但会被微信优先采用」的图片引用。
 *
 * 旧实现这里是**空壳**（`function normalizeImageUrls(root) {}`，只有一句注释），
 * 但装配/公众号导入进来的 `<img>` 常常是「src + data-src 双写」：
 * 本地化之后 `src` 已经指向 `/uploads/…`，`data-src` 还留着 `https://mmbiz.qpic.cn/…`，
 * 微信侧懒加载优先读 `data-src` → 发出去照样是外链（要么裂、要么被抓取）。
 * 所以这里做一件确定的事：**src 已经是本地路径时，删掉 data-src**，避免两份地址打架。
 */
function dropDeadRefs(root) {
  root.querySelectorAll('img').forEach((el) => {
    const src = el.getAttribute('src') || ''
    const dataSrc = el.getAttribute('data-src')
    if (!dataSrc) return
    const srcLocal = /^(\/|https?:\/\/(localhost|127\.0\.0\.1)\/|data:)/i.test(src)
    if (srcLocal || src === dataSrc) el.removeAttribute('data-src')
  })
}

/**
 * 把纯文字块的等比 `transform: scale(f)` 折算成 `font-size × f`，并把 scale 从 transform 里摘掉。
 *
 * 为什么不担心"双重放大"：折完**同时删掉 scale**，所以浏览器里视觉等价；
 * 微信若保留 transform，此时也没有 scale 可保留；若丢弃 transform，字号已经变大 —— 两种情况都对。
 * 边界：只折"没有图片/嵌套积木/媒体"且有文字的元素；非等比（sx≠sy）一律不动（图片块就是这种）。
 */
function foldTextScale(root) {
  const RE_SCALE = /scale\(\s*(-?[\d.]+)\s*(?:,\s*(-?[\d.]+)\s*)?\)/i
  const els = [...root.querySelectorAll('[style*="scale("]')]
  for (const el of els) {
    const st = el.getAttribute('style') || ''
    const m = RE_SCALE.exec(st)
    if (!m) continue
    const sx = Math.abs(parseFloat(m[1]))
    const sy = m[2] != null ? Math.abs(parseFloat(m[2])) : sx
    if (!(sx > 0) || !(sy > 0)) continue
    if (Math.abs(sx - 1) < 0.01 && Math.abs(sy - 1) < 0.01) continue
    if (Math.abs(sx - sy) > 0.02) continue                       // 非等比：多半是图片，别折
    if (el.querySelector('img,svg,video,canvas,section')) continue // 只折纯文字叶子
    if (!(el.textContent || '').trim()) continue

    // 往下把每个显式 font-size 都乘上去；一个都没有就在外层补一个（正文默认 15px）
    let hit = false
    const bump = (node) => {
      const s = node.getAttribute && node.getAttribute('style')
      if (!s) return false
      const fs = /font-size\s*:\s*([\d.]+)px/i.exec(s)
      if (!fs) return false
      const v = Math.round(parseFloat(fs[1]) * sx * 10) / 10
      node.setAttribute('style', s.replace(/font-size\s*:\s*[\d.]+px/i, 'font-size:' + v + 'px'))
      return true
    }
    if (bump(el)) hit = true
    el.querySelectorAll('*').forEach((n) => { if (bump(n)) hit = true })
    if (!hit) {
      const v = Math.round(15 * sx * 10) / 10
      el.setAttribute('style', st + (st.trim().endsWith(';') ? '' : ';') + 'font-size:' + v + 'px;')
    }

    // 摘掉 scale，保留 rotate / translate / flip 等
    const kept = st.replace(/scale\(\s*-?[\d.]+\s*(?:,\s*-?[\d.]+\s*)?\)/gi, '')
      .replace(/;;+/g, ';').replace(/^\s*;\s*/, '').replace(/[\s;]+$/, '')
    if (kept.replace(/[\s;]/g, '')) el.setAttribute('style', kept + ';')
    else el.removeAttribute('style')
  }
}

function removeEmptyNodes(root) {
  // 移除空的 span、p 等
  const emptyTags = ['span', 'p', 'div']
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT, null, false)
  const toRemove = []
  while (walker.nextNode()) {
    const el = walker.currentNode
    if (emptyTags.includes(el.tagName.toLowerCase())) {
      const text = el.textContent.trim()
      if (text === '' && el.children.length === 0 && !el.querySelector('img, br, hr, svg')) {
        toRemove.push(el)
      }
    }
  }
  toRemove.forEach(el => el.remove())
}

function escapeHtml(str) {
  if (!str) return ''
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;')
}
