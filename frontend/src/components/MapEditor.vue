<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../api.js'
import { shortRoomName } from '../time.js'
import FloorMap from './FloorMap.vue'

const props = defineProps({
  map: { type: Object, required: true },
  rooms: { type: Array, required: true },
  usedRooms: { type: Object, required: true }, // Map room_code -> [nomi delle altre mappe]
})
const emit = defineEmits(['saved'])

const rows = ref([])
const saving = ref(false)
const error = ref('')
const saved = ref(false)
const hoveredId = ref(null)
const selectedId = ref(null)

const toRows = (m) =>
  m.layers.map((l) => ({ layer_id: l.layer_id, room_code: l.room_code || '', label: l.label || '', display_label: l.display_label || '', unusable: !!l.unusable }))
watch(() => props.map, (m) => (rows.value = toRows(m)), { immediate: true })

const roomsByCode = computed(() => new Map(props.rooms.map((r) => [r.code, r])))
const dirty = computed(() => JSON.stringify(rows.value) !== JSON.stringify(toRows(props.map)))
const mappedCount = computed(() => rows.value.filter((r) => r.room_code).length)

const optionLabel = (r) => {
  const others = props.usedRooms.get(r.code)
  return `${r.name} (${r.code})${others?.length ? ` — già su: ${others.join(', ')}` : ''}`
}

const previewLayers = computed(() =>
  rows.value.map((r) => {
    const room = roomsByCode.value.get(r.room_code)
    const label = r.label || shortRoomName(room?.name) || r.room_code || r.layer_id
    return {
      id: r.layer_id,
      interactive: true,
      fill: r.room_code && !r.unusable ? '#B9F4FF' : null,
      unusable: r.unusable,
      label,
      sublabel: [r.room_code || 'non associata', r.unusable && 'non utilizzabile'].filter(Boolean).join(' · '),
      title: `Livello "${r.layer_id}"`,
    }
  }),
)

function focusRow(layerId) {
  selectedId.value = layerId
  const el = document.getElementById(`layer-${props.map.id}-${layerId}`)
  el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  el?.focus()
}

async function save() {
  saving.value = true
  error.value = ''
  saved.value = false
  try {
    const payload = rows.value.map((r) => ({
      layer_id: r.layer_id,
      room_code: r.room_code || null,
      label: r.label || null,
      display_label: r.display_label || null,
      unusable: r.unusable,
    }))
    emit('saved', await api.put(`/api/admin/maps/${props.map.id}/layers`, payload))
    saved.value = true
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="map-editor">
    <div class="map-editor-table">
      <p class="small fg-secondary mb-2">
        {{ mappedCount }} livelli associati su {{ rows.length }}. Le aule non associate risultano sempre libere;
        l'etichetta è facoltativa (di default è il nome dell'aula). Un'aula "non utilizzabile" quando non è
        prenotata appare a righine rosse anziché libera. Il "nome display" (nome breve) è facoltativo e compare solo nelle
        miniature di <code>/display</code>: serve per le aule con nomi lunghi che lì non si leggono.
      </p>
      <table class="table table-sm align-middle mb-0">
        <thead>
          <tr>
            <th scope="col">Livello SVG</th>
            <th scope="col">Aula (API)</th>
            <th scope="col">Etichetta</th>
            <th scope="col" title="Nome breve, solo per le miniature di /display">Nome display</th>
            <th scope="col" class="text-center">Non utilizz.</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="r in rows"
            :key="r.layer_id"
            :class="{ 'row-highlight': r.layer_id === hoveredId || r.layer_id === selectedId }"
            @mouseenter="hoveredId = r.layer_id"
            @mouseleave="hoveredId = null"
          >
            <td><code>{{ r.layer_id }}</code></td>
            <td>
              <select
                :id="`layer-${map.id}-${r.layer_id}`"
                v-model="r.room_code"
                class="form-control form-control-sm"
                :aria-label="`Aula per il livello ${r.layer_id}`"
                @focus="selectedId = r.layer_id"
              >
                <option value="">— non associata —</option>
                <option v-if="r.room_code && !roomsByCode.has(r.room_code)" :value="r.room_code">
                  {{ r.room_code }} — non più presente nell'API
                </option>
                <option v-for="room in rooms" :key="room.code" :value="room.code">{{ optionLabel(room) }}</option>
              </select>
            </td>
            <td>
              <input
                v-model.trim="r.label"
                type="text"
                maxlength="100"
                class="form-control form-control-sm"
                :placeholder="shortRoomName(roomsByCode.get(r.room_code)?.name) || 'Etichetta'"
                :aria-label="`Etichetta per il livello ${r.layer_id}`"
                @focus="selectedId = r.layer_id"
              />
            </td>
            <td>
              <input
                v-model.trim="r.display_label"
                type="text"
                maxlength="50"
                class="form-control form-control-sm display-label-input"
                placeholder="—"
                :aria-label="`Nome breve per il display del livello ${r.layer_id}`"
                @focus="selectedId = r.layer_id"
              />
            </td>
            <td class="text-center">
              <input
                v-model="r.unusable"
                type="checkbox"
                class="form-check-input"
                :aria-label="`Livello ${r.layer_id} non utilizzabile`"
                @focus="selectedId = r.layer_id"
              />
            </td>
          </tr>
        </tbody>
      </table>
      <div class="d-flex align-items-center gap-2 mt-3">
        <button type="button" class="btn-solid theme-primary" :disabled="!dirty || saving" @click="save">
          {{ saving ? 'Salvataggio…' : 'Salva associazioni' }}
        </button>
        <button type="button" class="btn-outline theme-secondary" :disabled="!dirty || saving" @click="rows = toRows(map)">Annulla modifiche</button>
        <span v-if="error" class="small fg-danger">{{ error }}</span>
        <span v-else-if="saved && !dirty" class="small fg-success">Salvato</span>
      </div>
    </div>
    <div class="map-editor-preview">
      <FloorMap
        :svg-url="map.svg_url"
        :layers="previewLayers"
        :hovered-id="hoveredId"
        :selected-id="selectedId"
        @hover="hoveredId = $event"
        @select="focusRow"
      />
    </div>
  </div>
</template>
