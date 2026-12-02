<script setup>
/**
 * Pagina per il display all'ingresso (monitor 16:9, solo tema chiaro).
 * Tre colonne: a sinistra e a destra le aule occupate di ciascun piano, al centro le miniature 2×2.
 *   ┌──────────┬─────┬─────┬──────────┐
 *   │ mappa 1  │  1  │  2  │ mappa 2  │
 *   ├──────────┼─────┼─────┼──────────┤
 *   │ mappa 3  │  3  │  4  │ mappa 4  │
 *   └──────────┴─────┴─────┴──────────┘
 * Segue sempre l'ora attuale. Per simulare un momento preciso (che resta fisso):
 *   ?datetime=2026-12-02T11:00   (oppure con spazio o "_" al posto di "T")
 *   ?date=2026-12-02&time=11:00  (anche uno solo dei due)
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api.js'
import FloorMap from '../components/FloorMap.vue'
import { fmtTime, formatDateLong, isValidIso, roomStatus, shortRoomName, toMinutes, todayIso } from '../time.js'

const TICK_MS = 15_000 // aggiornamento dell'ora
const EVENTS_RELOAD_MS = 5 * 60_000 // ricarica delle prenotazioni
const MAPS_RELOAD_MS = 60 * 60_000 // ricarica delle mappe (modifiche dall'admin)
const UPCOMING_MINUTES = 60 // prenotazioni "in arrivo": iniziano entro quest'intervallo (in giallo)
const MIN_SCALE = 0.55 // riduzione massima del testo di una tabella troppo piena

const route = useRoute()
const parseTime = (s) => {
  const m = /^(\d{1,2}):(\d{2})$/.exec(s || '')
  return m && +m[1] <= 24 && +m[2] < 60 ? Math.min(24 * 60, +m[1] * 60 + +m[2]) : null
}
const dt = /^(\d{4}-\d{2}-\d{2})[T _](\d{1,2}:\d{2})$/.exec(String(route.query.datetime || '').trim())
const fixedDate = dt && isValidIso(dt[1]) ? dt[1] : isValidIso(route.query.date) ? route.query.date : null
const fixedTime = dt ? parseTime(dt[2]) : parseTime(route.query.time)

const realNow = () => {
  const d = new Date()
  return d.getHours() * 60 + d.getMinutes()
}
const date = ref(fixedDate || todayIso())
const minutes = ref(fixedTime ?? realNow())
const maps = ref([])
const events = ref([])
const error = ref('')

// --- Solo tema chiaro (ripristinato uscendo dalla pagina) ---------------------------
const prevTheme = document.documentElement.getAttribute('data-bs-theme')
document.documentElement.setAttribute('data-bs-theme', 'light')
onBeforeUnmount(() => prevTheme && document.documentElement.setAttribute('data-bs-theme', prevTheme))

// --- Dati -----------------------------------------------------------------------------
async function loadMaps() {
  try {
    maps.value = (await api.get('/api/maps')).slice(0, 4)
  } catch (e) {
    if (!maps.value.length) error.value = `Mappe non disponibili (${e.message})`
  }
}
async function loadEvents() {
  try {
    const d = date.value
    const data = await api.get(`/api/events?date=${d}`)
    if (d === date.value) {
      events.value = data.events
      error.value = ''
    }
  } catch (e) {
    // in caso di errore si tengono i dati precedenti; il messaggio compare solo se non c'è nulla
    if (!events.value.length) error.value = `Prenotazioni non disponibili (${e.message})`
  }
}

function tick() {
  if (fixedDate || fixedTime != null) return
  const today = todayIso()
  if (today !== date.value) {
    date.value = today
    events.value = []
    loadEvents()
  }
  minutes.value = realNow()
}

const timers = [
  setInterval(tick, TICK_MS),
  setInterval(loadEvents, EVENTS_RELOAD_MS),
  setInterval(loadMaps, MAPS_RELOAD_MS),
]
onBeforeUnmount(() => timers.forEach(clearInterval))
loadMaps()
loadEvents()

// --- Stato delle aule -------------------------------------------------------------------
const eventsByRoom = computed(() => {
  const out = new Map()
  for (const e of events.value) {
    if (!out.has(e.room_code)) out.set(e.room_code, [])
    out.get(e.room_code).push(e)
  }
  return out
})

const floors = computed(() =>
  maps.value.map((m) => {
    const rooms = m.layers.map((l) => {
      const evs = l.room_code ? eventsByRoom.value.get(l.room_code) || [] : []
      return {
        id: l.layer_id,
        mapped: !!l.room_code,
        label: l.label || shortRoomName(l.room?.name) || l.room_code || l.layer_id,
        status: roomStatus(evs, minutes.value, { unusable: l.unusable }),
        upcoming: evs.filter((e) => {
          const d = toMinutes(e.start) - minutes.value
          return d > 0 && d <= UPCOMING_MINUTES
        }),
      }
    })
    // più livelli possono puntare alla stessa aula: in tabella compare una volta sola
    const seen = new Set()
    const busy = rooms
      .filter((r) => r.mapped && r.status.event && !seen.has(r.label) && seen.add(r.label))
      .map((r) => {
        const e = r.status.event
        return {
          id: r.id,
          label: r.label,
          color: e.color,
          name: e.name,
          teachers: e.teachers,
          type: e.type,
          start: e.start,
          until: fmtTime(r.status.until),
        }
      })
      .sort((a, b) => a.label.localeCompare(b.label, 'it', { numeric: true, sensitivity: 'base' }))
    // prenotazioni che iniziano entro UPCOMING_MINUTES (anche in aule ora occupate), in ordine di inizio
    const seenNext = new Set()
    const upcoming = rooms
      .filter((r) => r.mapped && !seenNext.has(r.label) && seenNext.add(r.label))
      .flatMap((r) =>
        r.upcoming.map((e) => ({
          id: `${r.id}-${e.start}`,
          label: r.label,
          color: e.color,
          name: e.name,
          teachers: e.teachers,
          start: e.start,
          until: e.end,
          inMinutes: toMinutes(e.start) - minutes.value,
        })),
      )
      .sort((a, b) => a.inMinutes - b.inMinutes || a.label.localeCompare(b.label, 'it', { numeric: true }))
    const mapped = rooms.filter((r) => r.mapped)
    return {
      id: m.id,
      name: m.name,
      svgUrl: m.svg_url,
      busy,
      upcoming,
      freeCount: mapped.filter((r) => r.status.free).length,
      unusableCount: mapped.filter((r) => r.status.unusable).length,
      layers: rooms.map((r) => ({
        id: r.id,
        interactive: false,
        fill: r.status.event ? r.status.event.color : null,
        freeSoon: r.status.free && r.upcoming.length > 0, // libera ora, ma occupata entro l'ora
        unusable: !!r.status.unusable,
        label: r.mapped ? r.label : null,
        sublabel: null,
        title: r.label,
      })),
    }
  }),
)

// posizioni: 0 = alto-sx, 1 = alto-dx, 2 = basso-sx, 3 = basso-dx
const SLOTS = [
  { side: 'left', row: 1 },
  { side: 'right', row: 1 },
  { side: 'left', row: 2 },
  { side: 'right', row: 2 },
]
const panels = computed(() => floors.value.map((f, i) => ({ ...f, ...SLOTS[i], index: i + 1 })))

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`

const clock = computed(() => fmtTime(Math.min(minutes.value, 24 * 60 - 1)))
const dateLabel = computed(() => {
  const s = formatDateLong(date.value)
  return s.charAt(0).toUpperCase() + s.slice(1)
})

// --- Adattamento del testo: se una tabella non ci sta, si riduce il carattere ------------
const panelEls = ref([])
async function fitPanels() {
  await nextTick()
  for (const el of panelEls.value) {
    const body = el?.querySelector('.dp-body')
    if (!body) continue
    let scale = 1
    el.style.setProperty('--dp-scale', scale)
    while (body.scrollHeight > body.clientHeight + 1 && scale > MIN_SCALE) {
      scale = Math.max(MIN_SCALE, scale - 0.05)
      el.style.setProperty('--dp-scale', scale)
    }
  }
}
watch(panels, fitPanels, { deep: true })
const onResize = () => fitPanels()
onMounted(() => {
  window.addEventListener('resize', onResize)
  document.fonts?.ready.then(fitPanels)
})
onBeforeUnmount(() => window.removeEventListener('resize', onResize))
</script>

<template>
  <div class="display">
    <div v-if="error" class="dp-error">{{ error }}</div>

    <section
      v-for="p in panels"
      :key="p.id"
      ref="panelEls"
      class="dp-panel"
      :class="`dp-${p.side} dp-row-${p.row}`"
    >
      <header class="dp-panel-header">
        <span class="dp-index">{{ p.index }}</span>
        <span class="dp-floor">{{ p.name }}</span>
        <span class="dp-counts">
          <span>{{ plural(p.busy.length, 'occupata', 'occupate') }}</span> ·
          <span>{{ plural(p.freeCount, 'libera', 'libere') }}</span>
          <template v-if="p.unusableCount"> · <span>{{ plural(p.unusableCount, 'non utilizzabile', 'non utilizzabili') }}</span></template>
        </span>
      </header>
      <div class="dp-body">
        <table v-if="p.busy.length || p.upcoming.length" class="dp-table">
          <tbody>
            <tr v-for="r in p.busy" :key="r.id">
              <td class="dp-room">
                <div class="dp-room-inner">
                  <span class="dp-swatch" :style="{ background: r.color }"></span>
                  <div>{{ r.label }}</div>
                </div>
              </td>
              <td class="dp-event">
                <div class="dp-name">{{ r.name }}</div>
                <div v-if="r.teachers" class="dp-teachers">{{ r.teachers }}</div>
              </td>
              <td class="dp-time">
                <div>{{ r.start }}</div>
                <div>{{ r.until }}</div>
              </td>
            </tr>
            <tr v-for="r in p.upcoming" :key="r.id" class="dp-upcoming">
              <td class="dp-room">
                <div class="dp-room-inner">
                  <span class="dp-swatch" :style="{ background: r.color }"></span>
                  <div>
                    {{ r.label }}
                    <div class="dp-in">tra {{ r.inMinutes }} min</div>
                  </div>
                </div>
              </td>
              <td class="dp-event">
                <div class="dp-name">{{ r.name }}</div>
                <div v-if="r.teachers" class="dp-teachers">{{ r.teachers }}</div>
              </td>
              <td class="dp-time">
                <div>{{ r.start }}</div>
                <div>{{ r.until }}</div>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-else class="dp-empty">Tutte le aule sono libere per la prossima ora</div>
      </div>
    </section>

    <div class="dp-center">
      <div class="dp-clock">
        <span class="dp-time-now">{{ clock }}</span>
        <span class="dp-date">{{ dateLabel }}</span>
      </div>
      <div class="dp-grid">
        <figure v-for="p in panels" :key="p.id" class="dp-thumb">
          <figcaption><span class="dp-index">{{ p.index }}</span> {{ p.name }}</figcaption>
          <FloorMap :svg-url="p.svgUrl" :layers="p.layers" :label-scale="3" />
        </figure>
      </div>
    </div>
  </div>
</template>
