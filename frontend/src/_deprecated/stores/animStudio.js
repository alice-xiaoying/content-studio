/**
 * 动画工作台状态层（Pinia）——剪映风格重构 P0
 * 集中管理：项目信息 / 图层 / 选中态 / 时间轴（关键帧/播放头）/ UI 状态
 * 持久化：动画数据仍是积木 attrs.anim（anim.type='scene'），apply() 写回
 */
import { ref, reactive, computed } from 'vue'
import { defineStore } from 'pinia'
import gsap from 'gsap'
import { useEditorStore } from './editor'
import { ANIM_TRIGGERS, ANIM_EASINGS, ANIM_PROPS, animToGsap, normalizeKeyframes, groupKeyframes, interpolateProp } from '../components/animPresets.js'
import { collectSectionTree } from '../components/tiptap/sectionTree.js'

// 提示回调：组件挂载时注入 naive message（Pinia store 内无法直接 useMessage）
let notify = (msg, type) => console.log('[anim]', msg)
export function setAnimNotify(fn) { notify = fn || ((m) => console.log('[anim]', m)) }

let uidCounter = 0
const nextUid = () => ++uidCounter

export const useAnimStudioStore = defineStore('animStudio', () => {
  const editorStore = useEditorStore()

  // ===== 项目信息 =====
  const projectName = ref('未命名动画')
  const fps = ref(30)

  // ===== 动画数据（场景） =====
  const anim = reactive({ type: 'scene', id: 'sgc' + Date.now().toString(36), trigger: 'auto', duration: 2000, delay: 0, easing: 'ease', count: 1, direction: 'normal', layers: [] })

  // ===== 选中态 =====
  const selectedLayerId = ref(null)
  const selectedKf = ref(null)
  // 删除图层前的快照：仅供 Ctrl+Z 还原"删错"这一种情况（完整的工作台撤销见 v3.1）
  const lastDeletedLayer = ref(null)
  const selectedProps = reactive({ x: 0, y: 0, scale: 1, rotate: 0, opacity: 1 })

  // ===== 时间轴 =====
  const playheadMs = ref(0)
  const timelineZoom = ref(1)
  const snapEnabled = ref(true)

  // ===== 播放 =====
  const playing = ref(false)
  const previewLoop = ref(false)
  const gsapTweens = ref([])

  // ===== UI =====
  const galleryVisible = ref(false)
  const ctxMenu = reactive({ show: false, x: 0, y: 0, layerId: null })
  const renamingId = ref(null)
  const renameVal = ref('')
  const dragSortIdx = ref(-1)
  const dragTip = reactive({ show: false, x: 0, y: 0, text: '' })
  const canvasZoom = ref(100) // 画布视图缩放（%，不影响实际尺寸）
  const showGrid = ref(false)
  const showRulers = ref(false)

  // ===== 计算 =====
  const layers = computed(() => anim.layers)
  const cur = computed(() => anim.layers.find(l => l.id === selectedLayerId.value) || null)
  const curAnim = computed(() => {
    if (!cur.value) return { duration: 1000, trigger: 'auto', easing: 'ease', count: 1, delay: 0 }
    if (!cur.value.anim) cur.value.anim = { trigger: 'auto', duration: 1000, delay: 0, easing: 'ease', count: 1, direction: 'normal', keyframes: [] }
    return cur.value.anim
  })
  const curKfs = computed(() => curAnim.value.keyframes || [])
  const targetEl = computed(() => editorStore.activeSectionDom)
  const playheadPct = computed(() => {
    const d = curAnim.value.duration || 1000
    return d > 0 ? (playheadMs.value / d) * 100 : 0
  })

  // ===== 工具 =====
  function kfColor(key) {
    return { x: '#4c9aff', y: '#4c9aff', scale: '#4caf50', rotate: '#ff9800', opacity: '#ab47bc' }[key] || '#0078d4'
  }
  function fmtTime(ms) {
    const m = Math.floor(ms / 60000)
    const s = Math.floor((ms % 60000) / 1000)
    const mm = String(ms % 1000).padStart(3, '0')
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}:${mm}`
  }
  function layerName(l) {
    return l.name || (l.type === 'text' ? (l.text || '文字').slice(0, 8) : { image: '图片', rect: '矩形', circle: '圆形', svg: 'SVG' }[l.type] || l.type)
  }
  function layerIcon(l) {
    return { image: '🖼', text: '🔤', rect: '▭', circle: '◯', svg: '🧩' }[l.type] || '❓'
  }
  function kfsFor(key) {
    return (curKfs.value || []).filter(k => k.prop === key)
  }
  function newKf(prop, time, value) {
    return { id: 'kf' + nextUid() + Math.random().toString(36).slice(2, 6), prop, time, value }
  }
  function defaultLayerAnim() {
    return { trigger: 'auto', duration: 1000, delay: 0, easing: 'ease', count: 1, direction: 'normal', keyframes: [] }
  }
  function layerKfs(layer) {
    return (layer && layer.anim && Array.isArray(layer.anim.keyframes)) ? layer.anim.keyframes : []
  }
  function propKfs(layer, prop) {
    return layerKfs(layer).filter(k => k.prop === prop).sort((a, b) => a.time - b.time)
  }
  function hasKfs(layer, prop) { return propKfs(layer, prop).length > 0 }

  /** 某属性在播放头时刻的表现值（有帧线性插值，无帧用静态值） */
  function getPropValueAt(layer, prop) {
    const groups = groupKeyframes(normalizeKeyframes(layer.anim || {}))
    const defs = {
      x: layer.x || 0,
      y: layer.y || 0,
      scale: 1,
      rotate: layer.rotate || 0,
      opacity: layer.opacity !== undefined ? layer.opacity : 1,
    }
    return interpolateProp(groups[prop], playheadMs.value, defs[prop])
  }

  /** 更新或创建关键帧（画布拖拽联动：同时间 ±10ms 有帧则更新值，否则新建） */
  function updateOrCreateKf(layer, prop, time, value) {
    if (!layer.anim) layer.anim = defaultLayerAnim()
    if (!Array.isArray(layer.anim.keyframes)) layer.anim.keyframes = []
    const exist = layer.anim.keyframes.find(k => k.prop === prop && Math.abs(k.time - time) < 10)
    if (exist) exist.value = Math.round(value * 100) / 100
    else layer.anim.keyframes.push(newKf(prop, Math.round(time), Math.round(value * 100) / 100))
  }

  /** 选中关键帧 */
  function selectKf(kf) {
    selectedKf.value = kf
  }
  function updateSelectedKfValue(v) {
    if (!selectedKf.value) return
    selectedKf.value.value = Number(v) || 0
    apply()
  }
  function deleteKf() {
    if (!selectedKf.value || !cur.value) return
    const idx = layerKfs(cur.value).findIndex(k => k.id === selectedKf.value.id)
    if (idx >= 0) layerKfs(cur.value).splice(idx, 1)
    selectedKf.value = null
    apply()
  }

  // ===== 图层操作 =====
  function newLayer(type, partial = {}) {
    const n = anim.layers.length
    const base = {
      id: 'ly' + nextUid(),
      type,
      name: { image: '图片', text: '文字', rect: '矩形', circle: '圆形', svg: 'SVG' }[type] + (n + 1),
      visible: true,
      locked: false,
      x: 30 + (n % 3) * 50,
      y: 40 + (n % 2) * 60,
      w: type === 'text' ? 160 : 140,
      h: type === 'text' ? 40 : 100,
      rotate: 0,
      anim: defaultLayerAnim(),
    }
    if (type === 'text') { base.text = '文字'; base.fontSize = 20; base.color = '#333333'; base.bold = false }
    if (type === 'rect' || type === 'circle') { base.color = '#0078d4'; base.radius = 8 }
    return { ...base, ...partial }
  }
  function addLayer(type) {
    const l = newLayer(type)
    anim.layers.push(l)
    selectLayer(l.id)
    apply()
  }
  function removeLayer(id) {
    const idx = anim.layers.findIndex(l => l.id === id)
    if (idx < 0) return false
    // 先存快照，Ctrl+Z 可还原（防误删；完整撤销见 v3.1）
    lastDeletedLayer.value = { index: idx, layer: JSON.parse(JSON.stringify(anim.layers[idx])) }
    anim.layers.splice(idx, 1)
    if (selectedLayerId.value === id) selectedLayerId.value = null
    apply()
    return true
  }
  /** 还原上一次删除的图层（Ctrl/Cmd+Z） */
  function restoreLastDeletedLayer() {
    const snap = lastDeletedLayer.value
    if (!snap) return false
    const idx = Math.max(0, Math.min(snap.index, anim.layers.length))
    anim.layers.splice(idx, 0, snap.layer)
    lastDeletedLayer.value = null
    selectLayer(snap.layer.id)
    apply()
    return true
  }
  function toggleVisible(l) { l.visible = l.visible === false ? true : false; apply() }
  function toggleLock(l) { l.locked = !l.locked; apply() }
  function selectLayer(id) { selectedLayerId.value = id; selectedKf.value = null; ctxMenu.show = false }

  // 图层排序（拖拽行）
  let sortFrom = -1
  function startLayerSort(i) {
    if (renamingId.value) return
    sortFrom = i
    dragSortIdx.value = i
    const move = ev => {
      const rows = document.querySelectorAll('.as-li')
      let target = -1
      rows.forEach((row, idx) => {
        const r = row.getBoundingClientRect()
        if (ev.clientY > r.top && ev.clientY < r.bottom) target = idx
      })
      if (target >= 0 && target !== sortFrom) {
        const item = anim.layers.splice(sortFrom, 1)[0]
        anim.layers.splice(target, 0, item)
        sortFrom = target
      }
    }
    const up = () => {
      dragSortIdx.value = -1
      document.removeEventListener('mousemove', move)
      document.removeEventListener('mouseup', up)
      apply()
    }
    document.addEventListener('mousemove', move)
    document.addEventListener('mouseup', up)
  }

  // 重命名
  function startRename(l) {
    if (renamingId.value === l.id) return
    renamingId.value = l.id
    renameVal.value = l.name || ''
  }
  function finishRename(l) {
    if (renamingId.value !== l.id) return
    l.name = renameVal.value.trim() || layerName(l)
    renamingId.value = null
    apply()
  }

  // 右键菜单
  function onLayersCtx(e, layerId) {
    selectLayer(layerId)
    ctxMenu.show = true
    ctxMenu.x = Math.min(e.clientX, window.innerWidth - 140)
    ctxMenu.y = e.clientY
    ctxMenu.layerId = layerId
  }
  function ctxCopy() {
    const l = anim.layers.find(x => x.id === ctxMenu.layerId)
    if (!l) return
    const copy = JSON.parse(JSON.stringify(l))
    copy.id = 'ly' + nextUid()
    copy.x += 16
    copy.y += 16
    copy.name = (l.name || '图层') + ' 副本'
    copy.anim.keyframes = (copy.anim.keyframes || []).map(k => ({ ...k, props: { ...k.props } }))
    anim.layers.push(copy)
    selectLayer(copy.id)
    apply()
    ctxMenu.show = false
    notify('已复制图层')
  }
  function ctxRename() {
    const l = anim.layers.find(x => x.id === ctxMenu.layerId)
    if (l) startRename(l)
    ctxMenu.show = false
  }
  function ctxDelete() {
    const l = anim.layers.find(x => x.id === ctxMenu.layerId)
    if (l) removeLayer(l.id)
    ctxMenu.show = false
  }

  // 图库 / SVG 导入
  function openGallery() { galleryVisible.value = true }
  function onGalleryInsert(img) {
    const url = img.filepath.startsWith('/') ? img.filepath : '/uploads/' + img.filename
    const l = newLayer('image', { src: url, w: 240, h: 160 })
    anim.layers.push(l)
    selectLayer(l.id)
    apply()
    galleryVisible.value = false
    notify('图片已加入画板')
  }
  function onSvgFile(svgText) {
    if (!/<svg[\s>]/i.test(svgText || '')) { notify('不是有效的 SVG 文件', 'warn'); return false }
    const l = newLayer('svg', { svg: svgText, w: 160, h: 160 })
    anim.layers.push(l)
    selectLayer(l.id)
    apply()
    notify('SVG 已加入画板')
    return true
  }

  // ===== 画布操作 =====
  const handles = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w']
  let dragLayer = null
  function startDragLayer(l, e) {
    if (l.locked) { selectLayer(l.id); return }
    selectLayer(l.id)
    // 拖拽前清 GSAP 残留 transform（播放中暂停/停止后 transform 停在中途值，
    // 不清会导致 left/top 与 transform 叠加 → 图层横跳）
    killTweens()
    const board = targetEl.value
    if (board && document.body.contains(board)) {
      const el = board.querySelector(`[data-layer="${l.id}"]`)
      if (el) { el.style.transform = ''; el.style.opacity = '' }
    }
    dragLayer = l
    const startX = e.clientX, startY = e.clientY
    const origX = l.x, origY = l.y
    // 画布有 scale(canvasZoom) 缩放——鼠标位移必须除以缩放比例，
    // 否则图层移动量 ≠ 鼠标移动量 → 缩放≠100% 时图层跑偏/在边界弹回（反复横跳）
    const k = canvasZoom.value / 100
    const move = ev => {
      if (!dragLayer) return
      const dx = (ev.clientX - startX) / k
      const dy = (ev.clientY - startY) / k
      l.x = Math.round(Math.min(620, Math.max(0, origX + dx)))
      l.y = Math.round(Math.min(340, Math.max(0, origY + dy)))
      dragTip.show = true
      dragTip.x = l.x + l.w / 2 - 40
      dragTip.y = l.y - 22
      dragTip.text = `X:${l.x} Y:${l.y}`
    }
    const up = () => {
      const layer = dragLayer
      dragLayer = null
      dragTip.show = false
      document.removeEventListener('mousemove', move)
      document.removeEventListener('mouseup', up)
      // 画布修改联动关键帧：位置属性已激活（有关键帧）→ 在当前播放头更新/创建关键帧
      if (layer && (hasKfs(layer, 'x') || hasKfs(layer, 'y'))) {
        const t = playheadMs.value
        updateOrCreateKf(layer, 'x', t, layer.x)
        updateOrCreateKf(layer, 'y', t, layer.y)
      }
      apply()
    }
    document.addEventListener('mousemove', move)
    document.addEventListener('mouseup', up)
  }
  function startResize(hk, e) {
    const l = cur.value
    if (!l || l.locked) return
    const startX = e.clientX, startY = e.clientY
    const o = { x: l.x, y: l.y, w: l.w, h: l.h }
    // 画布 scale(canvasZoom)——resize 位移同样要除以缩放比例
    const k = canvasZoom.value / 100
    const move = ev => {
      const dx = (ev.clientX - startX) / k, dy = (ev.clientY - startY) / k
      if (hk.includes('e')) l.w = Math.max(10, Math.round(o.w + dx))
      if (hk.includes('s')) l.h = Math.max(10, Math.round(o.h + dy))
      if (hk.includes('w')) { l.w = Math.max(10, Math.round(o.w - dx)); l.x = o.x + (o.w - l.w) }
      if (hk.includes('n')) { l.h = Math.max(10, Math.round(o.h - dy)); l.y = o.y + (o.h - l.h) }
      dragTip.show = true
      dragTip.x = l.x + l.w / 2 - 50
      dragTip.y = l.y - 22
      dragTip.text = `${l.w}×${l.h}`
    }
    const up = () => {
      dragTip.show = false
      document.removeEventListener('mousemove', move)
      document.removeEventListener('mouseup', up)
      apply()
    }
    document.addEventListener('mousemove', move)
    document.addEventListener('mouseup', up)
  }
  function onOriginChange(key, e) {
    const v = e.target.value
    cur.value[key] = v === '' || v === undefined ? undefined : Number(v)
    apply()
  }
  function startDragAnchor(l, e) {
    selectLayer(l.id)
    const move = ev => {
      const layerEl = e.target.parentElement
      if (!layerEl) return
      const r = layerEl.getBoundingClientRect()
      l.originX = Math.round(Math.min(l.w, Math.max(0, ev.clientX - r.left)))
      l.originY = Math.round(Math.min(l.h, Math.max(0, ev.clientY - r.top)))
    }
    const up = () => {
      document.removeEventListener('mousemove', move)
      document.removeEventListener('mouseup', up)
      apply()
    }
    document.addEventListener('mousemove', move)
    document.addEventListener('mouseup', up)
  }

  // ===== 时间轴 =====
  const expandedLayers = reactive({}) // 图层轨道展开状态 { layerId: bool }
  function toggleExpand(id) { expandedLayers[id] = !expandedLayers[id] }
  function isExpanded(id) { return !!expandedLayers[id] }
  function sortLayerKfs(layer) {
    if (layer && layer.anim) layer.anim.keyframes.sort((a, b) => a.p - b.p)
  }
  function pctOfEvent(e, el) {
    const rect = el.getBoundingClientRect()
    if (!rect.width) return 0
    return Math.min(100, Math.max(0, ((e.clientX - rect.left) / rect.width) * 100))
  }

  /** 给指定图层某属性在 time(ms) 处打关键帧（值 = 该时刻表现值） */
  function addKfToLayer(layer, prop, time) {
    if (!layer) return
    if (!layer.anim) layer.anim = defaultLayerAnim()
    if (!Array.isArray(layer.anim.keyframes)) layer.anim.keyframes = []
    const value = getPropValueAt(layer, prop)
    const exist = layer.anim.keyframes.find(k => k.prop === prop && Math.abs(k.time - time) < 10)
    if (exist) { exist.value = Math.round(value * 100) / 100 }
    else { layer.anim.keyframes.push(newKf(prop, Math.round(time), Math.round(value * 100) / 100)) }
    selectLayer(layer.id)
    const kf = layer.anim.keyframes.filter(k => k.prop === prop).sort((a, b) => b.time - a.time)[0]
    if (kf) selectKf(kf)
    apply()
  }

  /** 主轨道双击：5 属性全部打关键帧（值 = 播放头时刻表现值） */
  function onMainDblClick(layer, e, laneEl) {
    if (!laneEl) return
    const t = pctToTime(pctOfEvent(e, laneEl))
    ;['x', 'y', 'scale', 'rotate', 'opacity'].forEach(p => addKfToLayer(layer, p, t))
  }

  /** 属性轨道双击：该属性在双击位置打关键帧 */
  function onTrackDblClick(layer, prop, e, laneEl) {
    if (!laneEl) return
    const t = pctToTime(pctOfEvent(e, laneEl))
    addKfToLayer(layer, prop, t)
  }

  /** p% → time(ms) */
  function pctToTime(p) {
    return Math.round((p / 100) * (curAnim.value.duration || 1000))
  }

  /** 某图层所有关键帧（主轨道合并显示，同 time 去重） */
  function allKfsFor(layer) {
    const seen = {}
    return layerKfs(layer).filter(k => { if (seen[k.time]) return false; seen[k.time] = true; return true })
  }
  function startDragPlayhead(e, tlEl) {
    const move = ev => {
      const p = pctOfEvent(ev, tlEl)
      playheadMs.value = (p / 100) * (curAnim.value.duration || 1000)
      if (snapEnabled.value) playheadMs.value = Math.round(playheadMs.value / 10) * 10
      seekGsap(playheadMs.value)
    }
    const up = () => {
      document.removeEventListener('mousemove', move)
      document.removeEventListener('mouseup', up)
    }
    move(e)
    document.addEventListener('mousemove', move)
    document.addEventListener('mouseup', up)
  }
  function startDragKf(kf, laneEl) {
    selectKf(kf)
    const move = ev => {
      const p = pctOfEvent(ev, laneEl)
      let t = pctToTime(p)
      if (snapEnabled.value) t = Math.round(t / 10) * 10
      kf.time = Math.max(0, t)
    }
    const up = () => {
      document.removeEventListener('mousemove', move)
      document.removeEventListener('mouseup', up)
      apply()
    }
    document.addEventListener('mousemove', move)
    document.addEventListener('mouseup', up)
  }
  function addKfAtPlayhead() {
    if (!cur.value) { notify('请先选中图层', 'warn'); return }
    ;['x', 'y', 'scale', 'rotate', 'opacity'].forEach(p => addKfToLayer(cur.value, p, playheadMs.value))
  }
  function deleteKf() {
    if (!selectedKf.value || !cur.value) return
    const idx = layerKfs(cur.value).findIndex(k => k.id === selectedKf.value.id)
    if (idx >= 0) layerKfs(cur.value).splice(idx, 1)
    selectedKf.value = null
    apply()
  }
  function setLayerTrigger(v) {
    curAnim.value.trigger = v
    curAnim.value.count = v === 'loop' ? -1 : 1
    apply()
  }

  // ===== 预览（GSAP） =====
  function buildTargets() {
    const board = targetEl.value
    if (!board || !document.body.contains(board)) return []
    const list = []
    anim.layers.forEach(l => {
      if (l.visible === false) return
      if (l.anim && Array.isArray(l.anim.keyframes) && l.anim.keyframes.length) {
        const el = board.querySelector(`[data-layer="${l.id}"]`)
        const g = animToGsap(l.anim)
        if (el && g) {
          const ox = l.originX !== undefined ? l.originX : (l.w || 120) / 2
          const oy = l.originY !== undefined ? l.originY : (l.h || 90) / 2
          list.push({ el, g, origin: `${ox}px ${oy}px` })
        }
      }
    })
    return list
  }
  function killTweens() {
    // 先清 transform（GSAP 播放后残留 translate/scale/rotate 在图层 DOM 上，
    // 不清会导致拖拽时 left/top + transform 叠加 → 图层反复横跳）
    const board = targetEl.value
    if (board && document.body.contains(board)) {
      board.querySelectorAll('[data-layer]').forEach(el => {
        el.style.transform = ''
        el.style.opacity = ''
      })
    }
    gsapTweens.value.forEach(t => t && t.kill())
    gsapTweens.value = []
  }
  function previewNow() {
    const board = targetEl.value
    if (!board || !document.body.contains(board)) { notify('未找到画板，请重新点右栏「SVG 动画」新建', 'warn'); return }
    killTweens()
    const targets = buildTargets()
    const gsapPropMap = { x: 'x', y: 'y', scale: 'scale', rotate: 'rotation', opacity: 'opacity' }
    targets.forEach((t, i) => {
      t.el.style.animationName = 'none' // 停 CSS 动画防冲突
      const vars = {
        paused: true,
        repeat: t.g.vars.repeat,
        yoyo: t.g.vars.yoyo,
        delay: t.g.vars.delay,
        onUpdate: i === 0 ? () => { if (playing.value) playheadMs.value = gsapTweens.value[0] ? gsapTweens.value[0].totalTime() * 1000 : 0 } : undefined,
        onComplete: i === 0 ? () => { playing.value = false; playheadMs.value = curAnim.value.duration || 1000 } : undefined,
      }
      if (previewLoop.value) vars.repeat = -1
      const tl = gsap.timeline(vars)
      // 按属性分组组装：同一属性用相对定位 '<' 连续衔接（避免绝对时间插入导致
      // 同属性多 tween 互相覆盖 → 图层来回抖/跳变），不同属性用绝对时间对齐
      const byProp = {}
      t.g.segments.forEach(seg => {
        if (seg.dur <= 0) return
        ;(byProp[seg.prop] = byProp[seg.prop] || []).push(seg)
      })
      Object.entries(byProp).forEach(([prop, segs]) => {
        segs.forEach((seg, i) => {
          const pos = i === 0 ? seg.time / 1000 : '<'
          tl.to(t.el, { [gsapPropMap[prop]]: seg.value, duration: seg.dur, ease: t.g.vars.ease }, pos)
        })
      })
      t.tween = tl
    })
    gsapTweens.value = targets.map(t => t.tween)
    playing.value = true
    gsapTweens.value.forEach(tl => tl && tl.play())
  }
  function seekGsap(ms) {
    gsapTweens.value.forEach(t => {
      if (t) { t.pause(); try { t.totalTime(ms / 1000) } catch {} }
    })
  }
  function togglePlay() {
    if (playing.value) {
      gsapTweens.value.forEach(t => t && t.pause())
      playing.value = false
    } else {
      if (gsapTweens.value.length && !previewLoop.value) {
        const anyFinished = gsapTweens.value.some(t => t && t.progress() >= 1)
        if (anyFinished) { previewNow(); return }
        gsapTweens.value.forEach(t => t && t.play())
        playing.value = true
      } else {
        previewNow()
      }
    }
  }
  function restart() { previewNow() }

  // ===== 应用 / 打开 / 关闭 =====
  function apply() {
    const cfg = { ...anim, layers: anim.layers.map(l => ({ ...l, anim: l.anim ? { ...l.anim, keyframes: (l.anim.keyframes || []).map(k => ({ p: k.p, props: { ...k.props } })) } : null })) }
    editorStore.setActiveSectionAnim(cfg)
  }
  function open() {
    const a = editorStore.getActiveSectionAnim()
    const base = { type: 'scene', id: 'sgc' + Date.now().toString(36), trigger: 'auto', duration: 2000, delay: 0, easing: 'ease', count: 1, direction: 'normal', layers: [] }
    if (a && a.type === 'scene') {
      Object.assign(anim, base, a)
      anim.layers = (a.layers || []).map(l => ({
        ...l,
        anim: l.anim ? { ...defaultLayerAnim(), ...l.anim, keyframes: normalizeKeyframes(l.anim) } : null,
      }))
    } else {
      Object.assign(anim, base)
    }
    selectedLayerId.value = null
    selectedKf.value = null
    playheadMs.value = 0
    previewLoop.value = false
    // 兜底：activeSectionDom 无效时自动查找动画画板积木（anim.type==='scene'）并选中
    ensureBoardTarget()
  }

  /** 确保画板目标有效：从编辑器找场景画板积木（优先当前选中，否则找第一个 scene 积木） */
  function ensureBoardTarget() {
    const ed = editorStore.editor
    if (!ed || !ed.view) return
    // 当前选中有效则直接用
    const curDom = targetEl.value
    if (curDom && document.body.contains(curDom)) return
    // 找第一个 scene 画板积木
    try {
      const tree = collectSectionTree(ed)
      const item = tree.find(t => t.anim && t.anim.type === 'scene')
      if (item && typeof item.pos === 'number') {
        const dom = ed.view.nodeDOM(item.pos)
        const el = dom && dom.tagName === 'SECTION' ? dom : (dom ? dom.closest?.('section') : null)
        if (el) {
          editorStore.activeSectionPos = item.pos
          editorStore.activeSectionPath = null
          editorStore.activeSectionDom = el
        }
      }
    } catch {}
  }
  function close() {
    killTweens()
    playing.value = false
  }

  return {
    // project
    projectName, fps,
    // data
    anim, layers,
    // selection
    selectedLayerId, selectedKf, cur, curAnim, curKfs,
    // keyframes
    kfsFor, propKfs, hasKfs, getPropValueAt, addKfToLayer, updateOrCreateKf, updateSelectedKfValue,
    addKfAtPlayhead, deleteKf,
    // timeline
    playheadMs, playheadPct, timelineZoom, snapEnabled, expandedLayers, toggleExpand, isExpanded,
    allKfsFor, onMainDblClick, onTrackDblClick,
    // play
    playing, previewLoop,
    // ui
    galleryVisible, ctxMenu, renamingId, renameVal, dragSortIdx, dragTip, canvasZoom, showGrid, showRulers,
    // computed helpers
    targetEl, handles, kfColor, fmtTime, layerName, layerIcon,
    // actions
    addLayer, removeLayer, restoreLastDeletedLayer, lastDeletedLayer, toggleVisible, toggleLock, selectLayer, selectKf,
    startLayerSort, startRename, finishRename, onLayersCtx, ctxCopy, ctxRename, ctxDelete,
    openGallery, onGalleryInsert, onSvgFile,
    startDragLayer, startResize, onOriginChange, startDragAnchor,
    startDragPlayhead, startDragKf, onTrackDblClick, addKfAtPlayhead, deleteKf, setLayerTrigger,
    previewNow, seekGsap, togglePlay, restart, killTweens,
    apply, open, close,
    ANIM_TRIGGERS, ANIM_EASINGS, ANIM_PROPS,
  }
})
