// 给 Agent 的"眼睛"：截当前工作室页面（编辑器 / 文章页 / 设置页）。
// 用法：node agent_page_shot.mjs <url> <输出前缀> [宽] [选择器] [full]
// 说明：
//  · 默认只截一屏（编辑器画布可能几万像素高，整页截图既慢又看不清）
//  · 传选择器（如 #wx）就只截那个元素
//  · full=1 才整页截（并自动限制在 6000px 内）
import puppeteer from 'puppeteer-core'

const url = process.argv[2]
const prefix = process.argv[3]
const width = Number(process.argv[4] || 1440)
const sel = process.argv[5] || ''
const full = process.argv[6] === '1'

const b = await puppeteer.launch({
  executablePath: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  headless: 'new',
  args: ['--no-sandbox', '--disable-dev-shm-usage'],
})
const p = await b.newPage()
await p.setViewport({ width, height: 900, deviceScaleFactor: 1 })
await p.goto(url, { waitUntil: 'networkidle2', timeout: 45000 }).catch((e) => {
  console.error('goto:', e.message)
})
// 等 Vue 挂载 / 文章渲染（编辑器是异步拉数据的）
await new Promise((r) => setTimeout(r, 1600))

const paths = []
let info = {}
if (sel) {
  const el = await p.$(sel)
  if (!el) {
    console.log(JSON.stringify({ ok: false, error: `没找到元素 ${sel}`, paths: [] }))
    await b.close()
    process.exit(0)
  }
  const out = `${prefix}_0.png`
  await el.screenshot({ path: out })
  const box = await el.boundingBox()
  info = { w: Math.round(box.width), h: Math.round(box.height) }
  paths.push(out)
} else if (full) {
  const h = await p.evaluate(() => Math.min(document.body.scrollHeight, 6000))
  const out = `${prefix}_0.png`
  await p.screenshot({ path: out, clip: { x: 0, y: 0, width, height: h } })
  info = { w: width, h }
  paths.push(out)
} else {
  const out = `${prefix}_0.png`
  await p.screenshot({ path: out })
  info = { w: width, h: 900 }
  paths.push(out)
}
const title = await p.title()
console.log(JSON.stringify({ ok: true, title, ...info, paths }))
await b.close()
