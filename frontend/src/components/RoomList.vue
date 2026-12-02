<script setup>
defineProps({
  rooms: { type: Array, required: true }, // [{ id, label, room, status }]
  selectedId: { type: String, default: null },
  hoveredId: { type: String, default: null },
})
const emit = defineEmits(['select', 'hover'])
</script>

<template>
  <div v-if="!rooms.length" class="p-3 fg-secondary small">Nessuna aula associata a questa mappa.</div>
  <ul v-else class="list-group list-group-flush room-list">
    <li v-for="r in rooms" :key="r.id" class="list-group-item p-0" :class="{ 'is-hover': r.id === hoveredId }">
      <button
        type="button"
        class="room-list-item"
        :class="{ active: r.id === selectedId }"
        @click="emit('select', r.id)"
        @mouseenter="emit('hover', r.id)"
        @mouseleave="emit('hover', null)"
        @focus="emit('hover', r.id)"
        @blur="emit('hover', null)"
      >
        <span
          class="status-dot"
          :class="{ 'is-free': r.status.free, 'is-soon': r.status.free && r.status.soon, 'is-unusable': r.status.unusable }"
          :style="r.status.event ? { backgroundColor: r.status.event.color } : null"
          aria-hidden="true"
        ></span>
        <span class="flex-grow-1 min-w-0">
          <span class="d-block fw-medium text-truncate">{{ r.label }}</span>
          <span v-if="r.status.unusable" class="d-block small fg-secondary">
            <span class="status-unusable">Non utilizzabile</span>
          </span>
          <span v-else class="d-block small fg-secondary">
            <span :class="r.status.free ? 'status-free' : 'status-busy'">{{ r.status.free ? 'Libera' : 'Occupata' }}</span>
            · {{ r.status.text.replace(/^(Libera|Occupata) /, '') }}
          </span>
          <span v-if="r.status.event" class="d-block small room-list-events" :title="r.status.names">{{ r.status.names }}</span>
        </span>
      </button>
    </li>
  </ul>
</template>
