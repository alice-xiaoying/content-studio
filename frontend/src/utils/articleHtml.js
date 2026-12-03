/**
 * 装配 HTML 顶层收编（第 52 批 · A1）
 *
 * 为什么需要：编辑器把「一个顶层 <section>」当一个积木。装配 Agent 产出的 HTML 大多是一串
 * `<section>`，但偶尔会夹带 `<p>` / `<h2>` / `<ul>` / `<img>` 这类顶层块，或者用 `<div>` 包一层。
 * 旧实现 `normalizeTopLevel` 只收集顶层 `<section>`，**其余顶层内容直接丢掉**，
 * `<style>` 也一起丢（用户那次真实运行：430 字 → 268 字）。
 *
 * 现在的规矩：
 *   1. `<section>` 原样保留；
 *   2. `<div>/<main>/<article>/<header>/<footer>` 里**含 section** → 剥壳递归（就是它包了一层）；
 *      不含 section → 自己当成一个内容块包进 section（保样式，别把背景/边框拆掉）；
 *   3. 其余块级元素（p/h1-h6/blockquote/ul/ol/figure/table/pre/img/hr…）逐个包一层朴素 `<section>`；
 *      连续的行内内容/文本合并成一个 section（不给每个字一个积木）；
 *   4. `<style>` 收集起来单独返回（后续动画批要用），`<script>/<iframe>` 直接丢（微信本来也不认）；
 *   5. **守恒断言**：收编前后"剥标签后的汉字数"必须相等；不等就回退原 HTML 并告警。
 *      ——宁可不收编，也不能悄悄吞字。
 *
 * ⚠️ 只做顶层结构整理，不碰任何内联样式与标签属性。
 */

const CJK = /[\u3400-\u4dbf\u4e00-\u9fff]/g

/** 剥标签后的汉字数（style/script 不计入）。用于守恒断言，也用于装配保留率 */
export function cjkCount(html) {
  try {
    const doc = new DOMParser().parseFromString(String(html || ''), 'text/html')
    doc.querySelectorAll('style,script,noscript').forEach(el => el.remove())
    const text = doc.body ? doc.body.textContent : doc.documentElement.textContent
    return (text || '').match(CJK)?.length || 0
  } catch {
    return 0
  }
}

const WRAPPER_TAGS = ['DIV', 'MAIN', 'ARTICLE', 'HEADER', 'FOOTER', 'CENTER']
const DROP_TAGS = ['SCRIPT', 'NOSCRIPT', 'IFRAME', 'OBJECT', 'EMBED', 'LINK', 'META']
// 行内元素：跟相邻文字合成一段，不单独变成积木
const INLINE_TAGS = ['SPAN', 'A', 'STRONG', 'EM', 'B', 'I', 'U', 'S', 'SMALL', 'CODE', 'SUB', 'SUP', 'MARK', 'BR', 'IMG']

/**
 * @param {string} html 装配 Agent 返回的 HTML
 * @returns {{html: string, styles: string[], stats: {before: number, after: number, reverted: boolean}|null}}
 */
export function normalizeArticleTopLevel(html) {
  const src = String(html || '')
  if (!src.trim()) return { html: src, styles: [], stats: null }

  const before = cjkCount(src)
  let doc
  try {
    doc = new DOMParser().parseFromString(src, 'text/html')
  } catch (e) {
    console.warn('[articleHtml] 解析失败，原样返回', e)
    return { html: src, styles: [], stats: null }
  }
  const body = doc.body
  if (!body || !body.childNodes.length) return { html: src, styles: [], stats: null }

  // <style> 通常在 head 里，DOMParser 也不会丢；单独取出来，别让它跟着 body 一起被处理
  const styles = Array.from(doc.querySelectorAll('style')).map(el => el.textContent || '')

  const sections = []
  // 连续的行内节点攒成一段，遇到块级元素先 flush
  const flushInline = (buf) => {
    if (!buf.length) return
    const meaningful = buf.some(n => (n.nodeType === 3 ? n.textContent.trim() : n.tagName !== 'BR'))
    if (!meaningful) { buf.length = 0; return }
    const sec = doc.createElement('section')
    buf.forEach(n => sec.appendChild(n))
    sections.push(sec.outerHTML)
    buf.length = 0
  }

  const walk = (parent) => {
    const buf = []
    for (const node of Array.from(parent.childNodes)) {
      if (node.nodeType === 3) {          // 纯文本
        if (node.textContent.trim()) buf.push(node)
        continue
      }
      if (node.nodeType === 8) continue   // 注释
      if (node.nodeType !== 1) continue
      const tag = node.tagName
      if (tag === 'STYLE') continue       // 已在 styles 里
      if (DROP_TAGS.includes(tag)) continue
      if (tag === 'SECTION') { flushInline(buf); sections.push(node.outerHTML); continue }
      if (INLINE_TAGS.includes(tag)) { buf.push(node); continue }
      if (WRAPPER_TAGS.includes(tag) && node.querySelector('section')) {
        // 只是一层壳：剥掉它继续往里走（它的样式本来就是容器样式，留在顶层会变成空壳积木）
        flushInline(buf)
        walk(node)
        continue
      }
      // 真正的内容块：整块包一层 section，保留它自己的标签与样式
      flushInline(buf)
      const sec = doc.createElement('section')
      sec.appendChild(node)
      sections.push(sec.outerHTML)
    }
    flushInline(buf)
  }
  walk(body)

  if (!sections.length) return { html: src, styles, stats: { before, after: before, reverted: false } }

  const result = sections.join('\n')
  const after = cjkCount(result)
  if (before !== after) {
    console.warn(`[articleHtml] 收编前后汉字数不等（${before} → ${after}），已回退原 HTML`)
    return { html: src, styles, stats: { before, after, reverted: true } }
  }
  return { html: result, styles, stats: { before, after, reverted: false } }
}
