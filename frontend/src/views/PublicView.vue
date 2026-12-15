<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api.js'
import DatePicker from '../components/DatePicker.vue'
import FloorMap from '../components/FloorMap.vue'
import RoomDialog from '../components/RoomDialog.vue'
import RoomList from '../components/RoomList.vue'
import ThemeToggle from '../components/ThemeToggle.vue'
import TimeSlider from '../components/TimeSlider.vue'
import {
  DAY_END,
  DAY_START,
  FREE_SOON_MINUTES,
  fmtTime,
  formatDateTime,
  isValidIso,
  nowMinutes,
  roomStatus,
  shortRoomName,
  toMinutes,
  todayIso,
} from '../time.js'

const SITE_TITLE = import.meta.env.VITE_SITE_TITLE || 'Aule del Dipartimento'

const route = useRoute()
const router = useRouter()

// --- Stato (inizializzato dall'URL, così un link riporta alla stessa vista) ----------
const q = route.query
const maps = ref([])
const mapId = ref(Number(q.map) || null)
const date = ref(isValidIso(q.date) ? q.date : todayIso())
const minutes = ref(
  /^\d{2}:\d{2}$/.test(q.time || '') ? Math.min(DAY_END, Math.max(DAY_START, toMinutes(q.time))) : nowMinutes(),
)
const day = ref({ events: [], types: [], synced_at: null, last_sync: null })
const loadingMaps = ref(true)
const loadingDay = ref(false)
const error = ref('')
const selectedId = ref(null)
const hoveredId = ref(null)
const mobileTab = ref('map')

// Sopra il breakpoint md (768px) elenco e mappa sono sempre visibili insieme
const desktopQuery = matchMedia('(width >= 768px)')
const isDesktop = ref(desktopQuery.matches)
const onDesktopChange = (e) => (isDesktop.value = e.matches)
desktopQuery.addEventListener('change', onDesktopChange)
onBeforeUnmount(() => desktopQuery.removeEventListener('change', onDesktopChange))

// Marca con .line-start i figli che aprono una riga, così il separatore "·" non compare a capo
function markLineStarts(el) {
  let prevTop = null
  for (const child of el.children) {
    const top = child.offsetTop
    child.classList.toggle('line-start', prevTop === null || top > prevTop)
    prevTop = top
  }
}
const vLineStarts = {
  mounted(el) {
    el._lineObserver = new ResizeObserver(() => markLineStarts(el))
    el._lineObserver.observe(el)
    for (const child of el.children) el._lineObserver.observe(child)
  },
  updated: markLineStarts,
  unmounted(el) {
    el._lineObserver.disconnect()
  },
}

// Modalità "Adesso": data e ora seguono il tempo finché l'utente non cambia slider o giorno.
// È attiva anche all'apertura senza data/ora nell'URL.
const live = ref(!q.date && !q.time)
const LIVE_TICK_MS = 15_000

function followNow() {
  const today = todayIso()
  if (date.value !== today) date.value = today // a mezzanotte ricarica i dati del nuovo giorno
  minutes.value = nowMinutes()
}

const liveTimer = setInterval(() => live.value && followNow(), LIVE_TICK_MS)
const onVisible = () => document.visibilityState === 'visible' && live.value && followNow()
document.addEventListener('visibilitychange', onVisible)
onBeforeUnmount(() => {
  clearInterval(liveTimer)
  document.removeEventListener('visibilitychange', onVisible)
})

function setDateManually(d) {
  live.value = false
  date.value = d
}
function setTimeManually(m) {
  live.value = false
  minutes.value = m
}

// In modalità "Adesso" l'URL non contiene data e ora, così un link (o un ricaricamento) resta "live"
watch([mapId, date, minutes, live], () => {
  const query = { map: mapId.value ?? undefined }
  if (!live.value) Object.assign(query, { date: date.value, time: fmtTime(minutes.value) })
  router.replace({ query })
})

// --- Caricamento dati -----------------------------------------------------------------
let dayRequest = 0
/** `background`: aggiornamento periodico, senza indicatore e senza svuotare i dati se fallisce. */
async function loadDay({ background = false } = {}) {
  const token = ++dayRequest
  if (!background) loadingDay.value = true
  try {
    const data = await api.get(`/api/events?date=${date.value}`)
    if (token === dayRequest) {
      day.value = data
      error.value = ''
    }
  } catch (e) {
    if (token === dayRequest && !background) {
      day.value = { ...day.value, events: [], synced_at: null }
      error.value = `Impossibile caricare le prenotazioni: ${e.message}`
    }
  } finally {
    if (token === dayRequest) loadingDay.value = false
  }
}

// In modalità "Adesso" (es. schermo lasciato acceso) i dati del giorno si riscaricano ogni tanto
const LIVE_RELOAD_MS = 5 * 60_000
const reloadTimer = setInterval(() => live.value && loadDay({ background: true }), LIVE_RELOAD_MS)
onBeforeUnmount(() => clearInterval(reloadTimer))

onMounted(async () => {
  try {
    maps.value = await api.get('/api/maps')
    if (!maps.value.some((m) => m.id === mapId.value)) mapId.value = maps.value[0]?.id ?? null
  } catch (e) {
    error.value = `Impossibile caricare le mappe: ${e.message}`
  } finally {
    loadingMaps.value = false
  }
})
loadDay()
watch(date, () => loadDay()) // oltre al ricaricamento periodico in modalità "Adesso"

function goNow() {
  live.value = true
  followNow()
}

// --- Occupazione (calcolata lato client) ----------------------------------------------
const currentMap = computed(() => maps.value.find((m) => m.id === mapId.value) || null)

const eventsByRoom = computed(() => {
  const out = new Map()
  for (const e of day.value.events) {
    if (!out.has(e.room_code)) out.set(e.room_code, [])
    out.get(e.room_code).push(e)
  }
  return out
})

const rooms = computed(() =>
  (currentMap.value?.layers || []).map((l) => {
    const events = l.room_code ? eventsByRoom.value.get(l.room_code) || [] : []
    const status = roomStatus(events, minutes.value, { unusable: l.unusable })
    return {
      id: l.layer_id,
      mapped: !!l.room_code,
      roomCode: l.room_code,
      room: l.room,
      unusable: !!l.unusable,
      label: l.label || shortRoomName(l.room?.name) || l.room_code || null,
      events,
      status,
    }
  }),
)

const listRooms = computed(() =>
  rooms.value
    .filter((r) => r.mapped)
    .sort((a, b) => a.label.localeCompare(b.label, 'it', { numeric: true, sensitivity: 'base' })),
)

const mapLayers = computed(() =>
  rooms.value.map((r) => ({
    id: r.id,
    interactive: r.mapped,
    fill: r.status.event ? r.status.event.color : null,
    freeSoon: r.status.free && r.status.soon,
    unusable: !!r.status.unusable,
    label: r.mapped ? r.label : null,
    sublabel: r.status.unusable
      ? 'non utilizzabile'
      : !r.status.free
      ? `occupata fino alle ${fmtTime(r.status.until)}`
      : !r.mapped
        ? 'libera'
        : r.status.next
          ? `libera fino alle ${r.status.next.start}`
          : 'libera per il resto della giornata',
    title: r.mapped
      ? `${r.label} — ${r.status.text}${r.status.event ? `: ${r.status.names}` : ''}`
      : r.status.unusable
        ? 'Aula non utilizzabile'
        : 'Aula libera',
  })),
)

const selectedRoom = computed(() => rooms.value.find((r) => r.id === selectedId.value && r.mapped) || null)
const counts = computed(() => {
  const free = listRooms.value.filter((r) => r.status.free).length
  const unusable = listRooms.value.filter((r) => r.status.unusable).length
  return { free, unusable, busy: listRooms.value.length - free - unusable }
})

// Legenda: tutti i tipi di evento noti (anche se oggi non compaiono), con il loro colore
const eventTypes = computed(() => day.value.types || [])

function selectMap(id) {
  mapId.value = id
  selectedId.value = null
  hoveredId.value = null
}
</script>

<template>
  <div class="public-page">
    <header class="app-header">
      <div class="header-left">
        <h1 class="app-title">{{ SITE_TITLE }}</h1>
        <nav class="map-chips" aria-label="Mappe">
          <button
            v-for="m in maps"
            :key="m.id"
            type="button"
            class="chip chip-big"
            :class="{ active: m.id === mapId }"
            :aria-pressed="m.id === mapId"
            @click="selectMap(m.id)"
          >
            {{ m.name }}
          </button>
        </nav>
      </div>
      <div class="header-controls">
        <DatePicker :model-value="date" @update:model-value="setDateManually" />
        <TimeSlider :model-value="minutes" @update:model-value="setTimeManually" />
        <button
          type="button"
          class="btn-now theme-primary"
          :class="live ? 'btn-solid' : 'btn-outline'"
          :aria-pressed="live"
          :title="live ? 'Data e ora seguono il tempo reale' : 'Torna a oggi, ora attuale, e segui il tempo'"
          @click="goNow"
        >
          <span v-if="live" class="live-dot" aria-hidden="true"></span>Adesso
        </button>
        <ThemeToggle />
      </div>
    </header>

    <div v-if="error" class="alert theme-danger mx-3 mb-2">{{ error }}</div>

    <ul class="nav nav-tabs md:d-none px-3" role="tablist">
      <li class="nav-item">
        <button type="button" class="nav-link" :class="{ active: mobileTab === 'map' }" role="tab" :aria-selected="mobileTab === 'map'" @click="mobileTab = 'map'">Mappa</button>
      </li>
      <li class="nav-item">
        <button type="button" class="nav-link" :class="{ active: mobileTab === 'list' }" role="tab" :aria-selected="mobileTab === 'list'" @click="mobileTab = 'list'">
          Elenco <span class="fg-secondary small">({{ counts.free }} libere)</span>
        </button>
      </li>
    </ul>

    <main class="app-main">
      <aside class="room-panel" :class="{ 'is-hidden-mobile': mobileTab !== 'list' }" aria-label="Elenco aule">
        <div class="room-panel-header">
          <span class="fw-semibold">{{ currentMap?.name || 'Aule' }}</span>
          <span class="small fg-secondary">{{ counts.free }} libere · {{ counts.busy }} occupate<template v-if="counts.unusable"> · {{ counts.unusable }} non utilizzabili</template></span>
        </div>
        <div class="room-panel-body">
          <RoomList :rooms="listRooms" :selected-id="selectedId" :hovered-id="hoveredId" @select="selectedId = $event" @hover="hoveredId = $event" />
        </div>
        <div class="room-panel-footer small fg-secondary">
          <span v-if="loadingDay">Caricamento prenotazioni…</span>
          <span v-else-if="day.synced_at">Dati aggiornati al {{ formatDateTime(day.synced_at) }}</span>
          <span v-else>Dati non ancora disponibili per questo giorno</span>
        </div>
      </aside>

      <section class="map-panel" :class="{ 'is-hidden-mobile': mobileTab !== 'map' }" aria-label="Mappa">
        <h2 v-if="currentMap" class="map-title">{{ currentMap.name }}</h2>
        <div v-if="!loadingMaps && !maps.length" class="empty-state">
          <p class="mb-1 fw-medium">Nessuna mappa configurata.</p>
          <p class="small fg-secondary mb-0">Le mappe si aggiungono dall'area amministrativa.</p>
        </div>
        <FloorMap
          v-else-if="currentMap"
          :svg-url="currentMap.svg_url"
          :layers="mapLayers"
          :selected-id="selectedId"
          :hovered-id="hoveredId"
          :active="isDesktop || mobileTab === 'map'"
          @select="selectedId = $event"
          @hover="hoveredId = $event"
        />
        <div class="map-legend-wrap">
          <p class="map-legend-note small">
            Le aule segnate come "non utilizzabili" possono essere usate solamente previa prenotazione.
          </p>
          <div class="map-legend small">
            <span><span class="status-dot is-free"></span> libera</span>
            <span><span class="status-dot is-free is-soon"></span> libera per {{ FREE_SOON_MINUTES }} min o meno</span>
            <span><span class="status-dot is-unusable"></span> non utilizzabile</span>
            <span v-for="t in eventTypes" :key="t.name">
              <span class="status-dot" :style="{ background: t.color }"></span> {{ t.name }}
            </span>
          </div>
        </div>
      </section>
    </main>
    <footer v-line-starts class="app-footer small fg-secondary">
      <span>Dati orari: <a href="https://easyacademy.unitn.it/" target="_blank" rel="noopener">EasyAcademy UniTrento</a></span>
      <span>Ultimo aggiornamento: {{ day.last_sync ? formatDateTime(day.last_sync) : '—' }}</span>
      <span>Mappe schematiche ricavate dalle piante degli edifici</span>
      <span>Pagina non ufficiale, realizzata da <a href="https://webapps.unitn.it/du/it/Persona/PER0206285">Alessio Palmero Aprosio</a>
        su idea <a href="https://povo.unitintrento.it/" target="_blank" rel="noopener">UNITiN</a></span>
    </footer>

    <RoomDialog :room="selectedRoom" :date="date" :minutes="minutes" @close="selectedId = null" />
  </div>
</template>
