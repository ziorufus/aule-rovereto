<script setup>
/**
 * Mappa SVG di un piano.
 * - `layers`: [{ id, fill (colore o null = libera a righine), freeSoon (righine gialle),
 *   unusable (righine rosse, se fill è null), label, sublabel, title, interactive }]
 * - il livello `sfondo` ha solo il contorno (5px, bianco/nero a seconda del tema)
 * - il livello `scritte` resta invariato (cambia solo il colore del testo col tema)
 */
import { nextTick, onMounted, ref, watch } from 'vue'

const props = defineProps({
  svgUrl: { type: String, default: null },
  layers: { type: Array, default: () => [] },
  selectedId: { type: String, default: null },
  hoveredId: { type: String, default: null },
  active: { type: Boolean, default: true },
  // moltiplica la dimensione di base delle etichette (le etichette restano comunque dentro l'aula)
  labelScale: { type: Number, default: 1 },
  // righe massime per il nome dell'aula: si sceglie il numero di righe (fino a questo) con il carattere
  // più grande, andando a capo solo tra parole intere
  labelMaxLines: { type: Number, default: 2 },
})
const emit = defineEmits(['select', 'hover'])

const SVG_NS = 'http://www.w3.org/2000/svg'
const SHAPES = 'rect, polygon, path, circle, ellipse, polyline, line'
const svgCache = new Map()

const canvas = ref(null)
const svgText = ref('')
const error = ref('')
let layerEls = new Map()

async function load(url) {
  error.value = ''
  if (!url) {
    svgText.value = ''
    return
  }
  try {
    if (!svgCache.has(url)) {
      const res = await fetch(url)
      if (!res.ok) throw new Error(res.status)
      svgCache.set(url, await res.text())
    }
    if (url !== props.svgUrl) return // nel frattempo è cambiata mappa
    svgText.value = svgCache.get(url)
  } catch {
    error.value = 'Impossibile caricare la mappa'
    svgText.value = ''
  }
  await nextTick()
  setup()
}

function setup() {
  layerEls = new Map()
  const svg = canvas.value?.querySelector('svg')
  if (!svg) return
  svg.setAttribute('role', 'group')
  svg.setAttribute('preserveAspectRatio', 'xMidYMid meet')

  let defs = svg.querySelector(':scope > defs')
  if (!defs) {
    defs = document.createElementNS(SVG_NS, 'defs')
    svg.prepend(defs)
  }
  defs.insertAdjacentHTML(
    'beforeend',
    `<pattern id="free-stripes" patternUnits="userSpaceOnUse" width="10" height="10" patternTransform="rotate(45)">
       <rect width="10" height="10" fill="#ffffff"/>
       <rect width="3" height="10" fill="#d5d9de"/>
     </pattern>
     <pattern id="free-stripes-soon" patternUnits="userSpaceOnUse" width="10" height="10" patternTransform="rotate(45)">
       <rect width="10" height="10" fill="#ffffff"/>
       <rect width="3" height="10" fill="#f5c400"/>
     </pattern>
     <pattern id="unusable-stripes" patternUnits="userSpaceOnUse" width="10" height="10" patternTransform="rotate(45)">
       <rect width="10" height="10" fill="#ffffff"/>
       <rect width="3" height="10" fill="#e5484d"/>
     </pattern>`,
  )

  for (const g of svg.querySelectorAll(':scope > g[id]')) {
    if (g.id === 'sfondo') {
      g.classList.add('map-outline')
      for (const s of g.querySelectorAll(SHAPES)) s.style.fill = 'none'
    } else if (g.id === 'scritte') {
      g.classList.add('map-labels')
    } else {
      layerEls.set(g.id, g)
    }
  }
  paint()
  drawLabels()
}

function paint() {
  const byId = new Map(props.layers.map((l) => [l.id, l]))
  for (const [id, g] of layerEls) {
    const layer = byId.get(id) || { id, fill: null }
    g.classList.add('room-layer')
    g.classList.toggle('is-free', !layer.fill && !layer.unusable)
    g.classList.toggle('is-free-soon', !layer.fill && !layer.unusable && !!layer.freeSoon)
    g.classList.toggle('is-unusable', !layer.fill && !!layer.unusable)
    g.classList.toggle('is-selected', id === props.selectedId)
    g.classList.toggle('is-hover', id === props.hoveredId)
    g.classList.toggle('is-interactive', !!layer.interactive)
    if (layer.interactive) {
      g.setAttribute('tabindex', '0')
      g.setAttribute('role', 'button')
    } else {
      g.removeAttribute('tabindex')
      g.removeAttribute('role')
    }
    g.setAttribute('aria-label', layer.title || id)
    let title = g.querySelector(':scope > title')
    if (!title) {
      title = document.createElementNS(SVG_NS, 'title')
      g.prepend(title)
    }
    title.textContent = layer.title || ''
    const pattern = layer.unusable ? 'unusable-stripes' : layer.freeSoon ? 'free-stripes-soon' : 'free-stripes'
    for (const s of g.querySelectorAll(SHAPES)) s.style.fill = layer.fill || `url(#${pattern})`
  }
}

function makeText(x, y, size, weight, content) {
  const t = document.createElementNS(SVG_NS, 'text')
  t.setAttribute('x', x)
  t.setAttribute('y', y)
  t.setAttribute('text-anchor', 'middle')
  t.setAttribute('dominant-baseline', 'central')
  t.setAttribute('font-size', size)
  t.setAttribute('font-weight', weight)
  t.setAttribute('stroke-width', size * 0.22)
  t.setAttribute('class', 'room-label')
  t.textContent = content
  return t
}

/** Riquadro delle sole forme del livello (i testi, es. una "Scala" finita nel livello, sono esclusi). */
function shapesBBox(g) {
  const toG = g.getCTM()?.inverse()
  let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity
  for (const s of g.querySelectorAll(SHAPES)) {
    const b = s.getBBox()
    if (!b.width && !b.height) continue
    const m = toG && s.getCTM() ? toG.multiply(s.getCTM()) : null
    for (const [px, py] of [[b.x, b.y], [b.x + b.width, b.y], [b.x, b.y + b.height], [b.x + b.width, b.y + b.height]]) {
      const x = m ? m.a * px + m.c * py + m.e : px
      const y = m ? m.b * px + m.d * py + m.f : py
      x1 = Math.min(x1, x); y1 = Math.min(y1, y); x2 = Math.max(x2, x); y2 = Math.max(y2, y)
    }
  }
  return x2 > x1 && y2 > y1 ? { x: x1, y: y1, width: x2 - x1, height: y2 - y1 } : null
}

/**
 * Divide le parole in `k` righe minimizzando la riga più larga.
 * `widths`: larghezza di ogni parola, `space`: larghezza dello spazio. Restituisce { lines, width }.
 */
function splitLines(words, widths, space, k) {
  const n = words.length
  if (k >= n) return { lines: [...words], width: Math.max(...widths) }
  const lineW = (i, j) => widths.slice(i, j).reduce((a, b) => a + b, 0) + space * (j - i - 1)
  let best = null
  // tutte le combinazioni di k-1 punti di taglio (le etichette hanno poche parole)
  const cut = (from, left, cuts) => {
    if (left === 0) {
      const bounds = [0, ...cuts, n]
      const width = Math.max(...bounds.slice(1).map((b, i) => lineW(bounds[i], b)))
      if (!best || width < best.width) best = { bounds, width }
      return
    }
    for (let c = from; c <= n - left; c++) cut(c + 1, left - 1, [...cuts, c])
  }
  cut(1, k - 1, [])
  return { lines: best.bounds.slice(1).map((b, i) => words.slice(best.bounds[i], b).join(' ')), width: best.width }
}

/**
 * Sceglie la disposizione dell'etichetta con il carattere più grande:
 * titolo su 1..labelMaxLines righe, sottotitolo su 1..2 righe. A parità (entro il 5%) meno righe.
 */
function layoutLabel(g, box, base, title, sub) {
  const measure = (text, weight) => {
    const t = makeText(0, 0, base, weight, text)
    g.appendChild(t)
    const w = t.getComputedTextLength()
    t.remove()
    return w
  }
  const prepare = (text, weight) => {
    const words = text.split(/\s+/).filter(Boolean)
    return { words, widths: words.map((w) => measure(w, weight)), space: measure('a a', weight) - measure('aa', weight) }
  }
  const subK = title ? 0.8 : 1
  const T = title ? prepare(title, 700) : null
  const S = sub ? prepare(sub, 500) : null
  const range = (n) => Array.from({ length: n }, (_, i) => i + 1)
  const maxW = box.width * 0.88
  const maxH = box.height * 0.9

  const options = []
  for (const tk of T ? range(Math.min(props.labelMaxLines, T.words.length)) : [0])
    for (const sk of S ? range(Math.min(2, S.words.length)) : [0]) {
      const t = T ? splitLines(T.words, T.widths, T.space, tk) : { lines: [], width: 0 }
      const u = S ? splitLines(S.words, S.widths, S.space, sk) : { lines: [], width: 0 }
      const widest = Math.max(t.width, u.width * subK) // a dimensione `base`
      const height = (t.lines.length + u.lines.length * subK) * base * 1.2
      options.push({
        lines: [
          ...t.lines.map((text) => ({ text, weight: 700, k: 1 })),
          ...u.lines.map((text) => ({ text, weight: 500, k: subK })),
        ],
        size: base * Math.min(1, maxW / widest, maxH / height),
      })
    }
  const top = Math.max(...options.map((o) => o.size))
  return options.filter((o) => o.size >= top * 0.95).sort((a, b) => a.lines.length - b.lines.length)[0]
}

function drawLabels() {
  if (!props.active) return
  const svg = canvas.value?.querySelector('svg')
  if (!svg) return
  const vb = svg.viewBox.baseVal
  // dimensione di base uniforme per tutta la mappa (in unità del viewBox)
  const base = Math.max(6, Math.min(vb.width || 800, vb.height || 600) / 30) * props.labelScale
  const byId = new Map(props.layers.map((l) => [l.id, l]))

  for (const [id, g] of layerEls) {
    g.querySelectorAll(':scope > .room-label').forEach((el) => el.remove())
    const layer = byId.get(id)
    const title = layer?.label || null
    const sub = layer ? layer.sublabel : 'libera'
    if (!title && !sub) continue
    const box = shapesBBox(g)
    if (!box) continue

    const { lines, size } = layoutLabel(g, box, base, title, sub)
    const lineH = (l) => l.k * size * 1.2
    let y = box.y + box.height / 2 - lines.reduce((acc, l) => acc + lineH(l), 0) / 2
    const cx = box.x + box.width / 2
    for (const l of lines) {
      const h = lineH(l)
      g.appendChild(makeText(cx, y + h / 2, l.k * size, l.weight, l.text))
      y += h
    }
  }
}

function layerFromEvent(e) {
  const g = e.target.closest?.('.room-layer.is-interactive')
  return g && canvas.value?.contains(g) ? g.id : null
}

const onClick = (e) => {
  const id = layerFromEvent(e)
  if (id) emit('select', id)
}
const onKeydown = (e) => {
  if (e.key !== 'Enter' && e.key !== ' ') return
  const id = layerFromEvent(e)
  if (id) {
    e.preventDefault()
    emit('select', id)
  }
}
const onOver = (e) => emit('hover', layerFromEvent(e))
const onLeave = () => emit('hover', null)

watch(() => props.svgUrl, load)
watch(() => props.layers, () => (paint(), drawLabels()), { deep: true })
watch(() => [props.selectedId, props.hoveredId], paint)
watch(
  () => props.active,
  async (a) => {
    if (a) {
      await nextTick()
      drawLabels()
    }
  },
)
onMounted(() => load(props.svgUrl))
</script>

<template>
  <div class="floor-map">
    <div v-if="error" class="alert theme-danger m-3">{{ error }}</div>
    <div v-else-if="!svgText && svgUrl" class="floor-map-loading">
      <div class="spinner-border" role="status"><span class="visually-hidden">Caricamento…</span></div>
    </div>
    <div
      ref="canvas"
      class="floor-map-canvas"
      v-html="svgText"
      @click="onClick"
      @keydown="onKeydown"
      @mouseover="onOver"
      @mouseleave="onLeave"
    ></div>
  </div>
</template>
