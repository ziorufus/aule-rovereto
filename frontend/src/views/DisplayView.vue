<script setup>
/**
 * Pagina per il display all'ingresso (monitor 16:9, solo tema chiaro).
 * Tre colonne: a sinistra e a destra le aule occupate di ciascun piano, al centro le miniature 2×2.
 *   ┌──────────┬─────┬─────┬──────────┐
 *   │ mappa 1  │  1  │  2  │ mappa 2  │
 *   ├──────────┼─────┼─────┼──────────┤
 *   │ mappa 3  │  3  │  4  │ mappa 4  │
 *   └──────────┴─────┴─────┴──────────┘
 * Segue l'ora attuale (orologio ogni 15 s, prenotazioni ogni REFRESH_SECONDS). Per simulare un momento preciso (che resta fisso):
 *   ?datetime=2026-12-02T11:00   (oppure con spazio o "_" al posto di "T")
 *   ?date=2026-12-02&time=11:00  (anche uno solo dei due)
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api.js'
import FloorMap from '../components/FloorMap.vue'
import { fmtTime, formatDateLong, isValidIso, roomStatus, shortRoomName, toMinutes, todayIso } from '../time.js'

const TICK_MS = 15_000 // avanzamento dell'orologio
// Ogni quanti secondi si interroga /api/events (sovrascrivibile con ?refresh=SECONDI, minimo 10).
// Il backend aggiorna i dati da EasyAcademy ogni QUERY_INTERVAL minuti: scendere molto sotto il minuto non serve.
const REFRESH_SECONDS = 60
const MAPS_RELOAD_MS = 60 * 60_000 // ricarica delle mappe (modifiche dall'admin)
const REQUEST_TIMEOUT_MS = 20_000 // una richiesta che non risponde entro questo tempo conta come fallita
const STALE_AFTER_FAILURES = 3 // dopo tanti fallimenti di fila compare un avviso discreto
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
// Ogni richiesta parte solo dopo che la precedente è terminata (setTimeout a catena, nessuna
// sovrapposizione). Se fallisce si tengono i dati che ci sono e si riprova al giro successivo.
const refreshMs = Math.max(10, Number(route.query.refresh) || REFRESH_SECONDS) * 1000
const failures = ref(0)
const lastOk = ref(null) // Date dell'ultimo aggiornamento riuscito

async function loadMaps() {
  try {
    maps.value = (await api.get('/api/maps', { timeout: REQUEST_TIMEOUT_MS })).slice(0, 4)
  } catch (e) {
    if (!maps.value.length) error.value = `Mappe non disponibili (${e.message})`
  }
}
async function loadEvents() {
  const d = date.value
  try {
    const data = await api.get(`/api/events?date=${d}`, { timeout: REQUEST_TIMEOUT_MS })
    if (d !== date.value) return // nel frattempo è cambiato il giorno
    events.value = data.events
    error.value = ''
    failures.value = 0
    lastOk.value = new Date()
  } catch (e) {
    failures.value++
    if (!events.value.length) error.value = `Prenotazioni non disponibili (${e.message})`
  }
}

let stopped = false
const timeouts = new Map() // un timeout in attesa per ciascun ciclo
function every(ms, fn) {
  const loop = async () => {
    await fn()
    if (!stopped) timeouts.set(fn, setTimeout(loop, ms))
  }
  loop()
}

function tick() {
  if (fixedDate || fixedTime != null) return // simulazione: l'ora resta ferma
  const today = todayIso()
  if (today !== date.value) {
    date.value = today // mezzanotte: si passa al giorno nuovo
    events.value = []
    loadEvents()
  }
  minutes.value = realNow()
}

const tickTimer = setInterval(tick, TICK_MS)
every(refreshMs, loadEvents)
every(MAPS_RELOAD_MS, loadMaps)
onBeforeUnmount(() => {
  stopped = true
  clearInterval(tickTimer)
  timeouts.forEach(clearTimeout)
})

const staleNotice = computed(() =>
  failures.value >= STALE_AFTER_FAILURES && events.value.length && lastOk.value
    ? `Dati non aggiornati dalle ${fmtTime(lastOk.value.getHours() * 60 + lastOk.value.getMinutes())}: nuovo tentativo in corso…`
    : '',
)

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
        roomCode: l.room_code,
        label: l.label || shortRoomName(l.room?.name) || l.room_code || l.layer_id,
        displayLabel: l.display_label || null, // nome breve, solo per le miniature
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
      .filter((r) => r.mapped && r.status.event && !seen.has(r.roomCode) && seen.add(r.roomCode))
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
          until: e.end, // fine di questo evento (non "occupata fino a", che unisce eventi consecutivi)
        }
      })
      .sort((a, b) => a.label.localeCompare(b.label, 'it', { numeric: true, sensitivity: 'base' }))
    // prenotazioni che iniziano entro UPCOMING_MINUTES (anche in aule ora occupate), in ordine di inizio
    const seenNext = new Set()
    const upcoming = rooms
      .filter((r) => r.mapped && !seenNext.has(r.roomCode) && seenNext.add(r.roomCode))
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
        label: r.mapped ? r.displayLabel || r.label : null,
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

// --- Altezze delle tabelle e adattamento del testo ----------------------------------------
// In ogni colonna laterale le due tabelle si dividono l'altezza in base al contenuto:
// - se ci stanno entrambe, lo spazio in più si divide a metà;
// - altrimenti la più corta, se sta in mezza colonna, prende solo l'altezza che le serve
//   e il resto va all'altra; se sono lunghe tutte e due, l'altezza è proporzionale al contenuto.
// Se una tabella ancora non ci sta, se ne riduce il carattere (fino a MIN_SCALE).
const root = ref(null)

function fitText(panel) {
  const body = panel.querySelector('.dp-body')
  let scale = 1
  panel.style.setProperty('--dp-scale', scale)
  while (body.scrollHeight > body.clientHeight + 1 && scale > MIN_SCALE) {
    scale = Math.max(MIN_SCALE, scale - 0.05)
    panel.style.setProperty('--dp-scale', scale)
  }
}

async function fitColumns() {
  await nextTick()
  for (const col of root.value?.querySelectorAll('.dp-col') || []) {
    const panels = [...col.querySelectorAll(':scope > .dp-panel')]
    if (!panels.length) continue
    // altezza naturale (carattere pieno, nessun vincolo)
    for (const p of panels) {
      p.style.setProperty('--dp-scale', 1)
      p.style.height = 'auto'
    }
    const natural = panels.map((p) => p.scrollHeight)
    const gap = parseFloat(getComputedStyle(col).rowGap) || 0
    const avail = col.clientHeight - gap * (panels.length - 1)
    let heights
    if (panels.length === 1) heights = [avail]
    else {
      const [a, b] = natural
      if (a + b <= avail) {
        const extra = (avail - a - b) / 2
        heights = [a + extra, b + extra]
      } else if (Math.min(a, b) <= avail / 2) {
        heights = a <= b ? [a, avail - a] : [avail - b, b]
      } else {
        const ha = (avail * a) / (a + b)
        heights = [ha, avail - ha]
      }
    }
    panels.forEach((p, i) => {
      p.style.height = `${Math.floor(heights[i])}px`
      fitText(p)
    })
  }
}
watch(panels, fitColumns, { deep: true })
const onResize = () => fitColumns()
onMounted(() => {
  window.addEventListener('resize', onResize)
  document.fonts?.ready.then(fitColumns)
})
onBeforeUnmount(() => window.removeEventListener('resize', onResize))
</script>

<template>
  <div ref="root" class="display">
    <div v-if="error" class="dp-error">{{ error }}</div>
    <div v-else-if="staleNotice" class="dp-error dp-stale">{{ staleNotice }}</div>

    <!-- colonne laterali: le due tabelle si dividono l'altezza in base al contenuto (vedi fitColumns) -->
    <div v-for="side in ['left', 'right']" :key="side" class="dp-col" :class="`dp-${side}`">
    <section
      v-for="p in panels.filter((x) => x.side === side)"
      :key="p.id"
      class="dp-panel"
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
    </div>

    <div class="dp-center">
      <div class="dp-clock">
        <span class="dp-time-now">{{ clock }}</span>
        <span class="dp-date">{{ dateLabel }}</span>
      </div>
      <div class="dp-grid">
        <figure v-for="p in panels" :key="p.id" class="dp-thumb">
          <figcaption><span class="dp-index">{{ p.index }}</span> {{ p.name }}</figcaption>
          <FloorMap :svg-url="p.svgUrl" :layers="p.layers" :label-scale="3" :label-max-lines="4" />
        </figure>
      </div>
    </div>
  </div>
</template>
