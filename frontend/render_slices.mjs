// 把工作流产出的 HTML 渲染并切成若干屏，供视觉模型"看见"自己的排版。
// 用法：node render_slices.mjs <html路径> <输出前缀> [每屏高度]
import puppeteer from 'puppeteer-core'
import fs from 'fs'

const src = process.argv[2]
const prefix = process.argv[3]
const sliceH = Number(process.argv[4] || 1500)
const html = fs.readFileSync(src, 'utf8')

const b = await puppeteer.launch({
  executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  headless: 'new', args: ['--no-sandbox', '--allow-file-access-from-files']
})
const p = await b.newPage()
await p.setViewport({ width: 700, height: 1200, deviceScaleFactor: 1 })
// 用 file:// 按真实路径加载，否则 HTML 里的相对图片路径（imgs/xxx.jpg）
// 没有基准 URL → 截图里全是破图，视觉模型看到的是假象。
const { pathToFileURL } = await import('url')
await p.goto(pathToFileURL(src).href, { waitUntil: 'networkidle0', timeout: 30000 }).catch(() => {})
await new Promise(r => setTimeout(r, 500))
const el = await p.$('#wx') || await p.$('body')
const box = await el.boundingBox()
const n = Math.min(6, Math.ceil(box.height / sliceH))
const paths = []
for (let i = 0; i < n; i++) {
  const y = box.y + i * sliceH
  const h = Math.min(sliceH, box.height - i * sliceH)
  const out = `${prefix}_${i}.png`
  await p.screenshot({ path: out, clip: { x: box.x, y, width: box.width, height: h } })
  paths.push(out)
}
console.log(JSON.stringify({ count: n, height: Math.round(box.height), paths }))
await b.close()
