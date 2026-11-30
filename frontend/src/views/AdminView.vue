<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api.js'
import MapEditor from '../components/MapEditor.vue'
import ThemeToggle from '../components/ThemeToggle.vue'

const route = useRoute()
const LOGIN_ERRORS = {
  forbidden: "L'account Google usato non è autorizzato ad accedere all'amministrazione.",
  login: 'Accesso con Google non riuscito, riprova.',
}

const me = ref(null)
const maps = ref([])
const rooms = ref([])
const sync = ref(null)
const loading = ref(true)
const error = ref(LOGIN_ERRORS[route.query.error] || '')
const notice = ref('')
const expandedId = ref(null)
const busy = ref(false)

const newName = ref('')
const newFile = ref(null)
const newFileInput = ref(null)

async function loadAll() {
  const [m, r, s] = await Promise.all([api.get('/api/admin/maps'), api.get('/api/admin/rooms'), api.get('/api/admin/sync')])
  maps.value = m
  rooms.value = r
  sync.value = s
}

onMounted(async () => {
  try {
    me.value = await api.get('/api/auth/me')
    if (me.value.is_admin) await loadAll()
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
})

async function run(fn, okMessage) {
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await fn()
    if (okMessage) notice.value = okMessage
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

const warningsText = (m) => (m.warnings?.length ? ` Attenzione: ${m.warnings.join('; ')}.` : '')

function replaceMap(updated) {
  maps.value = maps.value.map((m) => (m.id === updated.id ? updated : m))
}

const createMap = () =>
  run(async () => {
    const fd = new FormData()
    fd.append('name', newName.value)
    fd.append('file', newFile.value)
    const m = await api.post('/api/admin/maps', fd)
    maps.value.push(m)
    expandedId.value = m.id
    newName.value = ''
    newFile.value = null
    newFileInput.value.value = ''
    notice.value = `Mappa "${m.name}" creata con ${m.layers.length} livelli.${warningsText(m)}`
  })

const renameMap = (m, name) => {
  if (!name.trim() || name.trim() === m.name) return
  run(async () => {
    const fd = new FormData()
    fd.append('name', name.trim())
    replaceMap(await api.patch(`/api/admin/maps/${m.id}`, fd))
  }, 'Nome aggiornato.')
}

const replaceSvg = (m, event) => {
  const file = event.target.files[0]
  event.target.value = ''
  if (!file) return
  run(async () => {
    const fd = new FormData()
    fd.append('file', file)
    const updated = await api.patch(`/api/admin/maps/${m.id}`, fd)
    replaceMap(updated)
    notice.value = `SVG di "${updated.name}" sostituito (${updated.layers.length} livelli). Le associazioni dei livelli non più presenti sono state rimosse.${warningsText(updated)}`
  })
}

const moveMap = (index, delta) =>
  run(async () => {
    const ids = maps.value.map((m) => m.id)
    const [id] = ids.splice(index, 1)
    ids.splice(index + delta, 0, id)
    maps.value = await api.put('/api/admin/maps/order', { ids })
  })

const deleteMap = (m) => {
  if (!confirm(`Eliminare la mappa "${m.name}" e tutte le sue associazioni?`)) return
  run(async () => {
    await api.del(`/api/admin/maps/${m.id}`)
    maps.value = maps.value.filter((x) => x.id !== m.id)
  }, `Mappa "${m.name}" eliminata.`)
}

const logout = async () => {
  await api.post('/api/auth/logout')
  me.value = { user: null, is_admin: false }
}

/** aula -> mappe su cui è già associata (per segnalarlo nei menu a discesa) */
const usedRoomsFor = (mapId) => {
  const out = new Map()
  for (const m of maps.value) {
    if (m.id === mapId) continue
    for (const l of m.layers) if (l.room_code) out.set(l.room_code, [...(out.get(l.room_code) || []), m.name])
  }
  return out
}
const usedRooms = computed(() => new Map(maps.value.map((m) => [m.id, usedRoomsFor(m.id)])))
</script>

<template>
  <div class="admin-page">
    <header class="app-header">
      <div class="header-left">
        <h1 class="app-title">Amministrazione aule</h1>
      </div>
      <div class="header-controls">
        <RouterLink to="/" class="btn-outline theme-secondary">Sito pubblico</RouterLink>
        <template v-if="me?.is_admin">
          <span class="small fg-secondary">{{ me.user.email }}</span>
          <button type="button" class="btn-outline theme-secondary" @click="logout">Esci</button>
        </template>
        <ThemeToggle />
      </div>
    </header>

    <main class="admin-main">
      <div v-if="error" class="alert theme-danger">{{ error }}</div>
      <div v-if="notice" class="alert theme-success">{{ notice }}</div>

      <div v-if="loading" class="spinner-border" role="status"><span class="visually-hidden">Caricamento…</span></div>

      <div v-else-if="!me?.is_admin" class="card login-card">
        <div class="card-body">
          <h2 class="fs-lg">Accesso riservato</h2>
          <p class="fg-secondary">L'area amministrativa è accessibile solo all'account autorizzato.</p>
          <a href="/api/auth/login" class="btn-solid theme-primary">Accedi con Google</a>
        </div>
      </div>

      <template v-else>
        <section class="card mb-4">
          <div class="card-body">
            <h2 class="fs-lg mb-3">Mappe</h2>
            <p v-if="!maps.length" class="fg-secondary">Nessuna mappa: caricane una qui sotto.</p>
            <ul class="list-group mb-4">
              <li v-for="(m, i) in maps" :key="m.id" class="list-group-item">
                <div class="map-row">
                  <div class="btn-group" role="group" aria-label="Ordine">
                    <button type="button" class="btn-outline theme-secondary btn-sm" :disabled="busy || i === 0" title="Sposta su" @click="moveMap(i, -1)">↑</button>
                    <button type="button" class="btn-outline theme-secondary btn-sm" :disabled="busy || i === maps.length - 1" title="Sposta giù" @click="moveMap(i, 1)">↓</button>
                  </div>
                  <input
                    type="text"
                    class="form-control form-control-sm map-name-input"
                    :value="m.name"
                    maxlength="100"
                    aria-label="Nome della mappa"
                    @change="renameMap(m, $event.target.value)"
                  />
                  <span class="small fg-secondary text-nowrap">
                    {{ m.layers.filter((l) => l.room_code).length }}/{{ m.layers.length }} aule associate
                  </span>
                  <div class="ms-auto d-flex gap-2 flex-wrap">
                    <button type="button" class="btn-solid theme-primary btn-sm" @click="expandedId = expandedId === m.id ? null : m.id">
                      {{ expandedId === m.id ? 'Chiudi' : 'Associa aule' }}
                    </button>
                    <label class="btn-outline theme-secondary btn-sm mb-0">
                      Sostituisci SVG
                      <input type="file" accept=".svg,image/svg+xml" class="visually-hidden" :disabled="busy" @change="replaceSvg(m, $event)" />
                    </label>
                    <button type="button" class="btn-outline theme-danger btn-sm" :disabled="busy" @click="deleteMap(m)">Elimina</button>
                  </div>
                </div>
                <MapEditor v-if="expandedId === m.id" class="mt-3" :map="m" :rooms="rooms" :used-rooms="usedRooms.get(m.id)" @saved="replaceMap" />
              </li>
            </ul>

            <h3 class="fs-md fw-semibold">Nuova mappa</h3>
            <form class="new-map-form" @submit.prevent="createMap">
              <div>
                <label class="form-label" for="new-map-name">Nome (es. "Piano terra")</label>
                <input id="new-map-name" v-model="newName" type="text" class="form-control" required maxlength="100" />
              </div>
              <div>
                <label class="form-label" for="new-map-file">File SVG</label>
                <input id="new-map-file" ref="newFileInput" type="file" accept=".svg,image/svg+xml" class="form-control" required @change="newFile = $event.target.files[0] || null" />
              </div>
              <div class="align-self-end">
                <button type="submit" class="btn-solid theme-primary" :disabled="busy || !newName || !newFile">Carica</button>
              </div>
            </form>
            <p class="form-text mb-0">
              Livelli dell'SVG: <code>sfondo</code> (contorno dell'edificio), <code>scritte</code> (etichette, lasciate invariate);
              tutti gli altri livelli sono aule da associare.
            </p>
          </div>
        </section>

        <section v-if="sync" class="card">
          <div class="card-body">
            <h2 class="fs-lg mb-3">Sincronizzazione con EasyAcademy</h2>
            <dl class="sync-grid mb-0">
              <dt>Stato</dt>
              <dd>{{ sync.enabled ? 'attiva' : 'disattivata (SYNC_ENABLED=false)' }}</dd>
              <dt>Configurazione</dt>
              <dd>
                {{ sync.num_days }} giorni, una richiesta ogni {{ sync.query_interval }} minuti
                <template v-if="sync.today_every_n_ticks > 0">, oggi riaggiornato ogni {{ sync.today_every_n_ticks }} richieste</template>
              </dd>
              <dt>Ultima richiesta riuscita</dt>
              <dd>{{ sync.last_run || '—' }}</dd>
              <dt>Prossimo giorno della rotazione</dt>
              <dd>{{ sync.cursor || '—' }}</dd>
              <dt>Giorni sincronizzati</dt>
              <dd>{{ sync.days_synced }} · {{ sync.rooms }} aule note</dd>
              <dt>Ultimo errore</dt>
              <dd>{{ sync.last_error || '—' }}</dd>
            </dl>
          </div>
        </section>
      </template>
    </main>
  </div>
</template>
