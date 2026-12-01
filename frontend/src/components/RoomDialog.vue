<script setup>
import { computed, ref, watch } from 'vue'
import { DAY_END, DAY_START, fmtTime, formatDateLong, toMinutes } from '../time.js'

const props = defineProps({
  room: { type: Object, default: null }, // { label, room, roomCode, events, status }
  date: { type: String, required: true },
  minutes: { type: Number, required: true },
})
const emit = defineEmits(['close'])

const dialog = ref(null)

watch(
  () => props.room,
  (r) => {
    if (r && !dialog.value.open) dialog.value.showModal()
    else if (!r && dialog.value?.open) dialog.value.close()
  },
)

const span = DAY_END - DAY_START
const pct = (m) => `${((Math.min(DAY_END, Math.max(DAY_START, m)) - DAY_START) / span) * 100}%`
const hours = computed(() => {
  const out = []
  for (let m = 8 * 60; m < DAY_END; m += 120) out.push(m)
  return out
})
const blocks = computed(() =>
  (props.room?.events || [])
    .filter((e) => toMinutes(e.end) > DAY_START && toMinutes(e.start) < DAY_END)
    .map((e) => ({
      e,
      left: pct(toMinutes(e.start)),
      width: `calc(${pct(toMinutes(e.end))} - ${pct(toMinutes(e.start))})`,
    })),
)
const isCurrent = (e) => toMinutes(e.start) <= props.minutes && props.minutes < toMinutes(e.end)

function onBackdrop(e) {
  if (e.target === dialog.value) dialog.value.close()
}
</script>

<template>
  <dialog ref="dialog" class="dialog dialog-lg room-dialog" aria-labelledby="room-dialog-title" @close="emit('close')" @click="onBackdrop">
    <template v-if="room">
      <div class="dialog-header">
        <div class="min-w-0">
          <h2 id="room-dialog-title" class="dialog-title fs-xl mb-0">{{ room.label }}</h2>
          <div class="small fg-secondary">
            <template v-if="room.room">{{ room.room.name }} · </template>{{ room.roomCode }}
            <template v-if="room.room?.capacity"> · {{ room.room.capacity }} posti</template>
          </div>
        </div>
        <button type="button" class="btn-close" aria-label="Chiudi" @click="dialog.close()"></button>
      </div>
      <div class="dialog-body">
        <p class="mb-3">
          <span class="status-dot me-1" :class="{ 'is-free': room.status.free, 'is-soon': room.status.free && room.status.soon, 'is-unusable': room.status.unusable }" :style="room.status.event ? { backgroundColor: room.status.event.color } : null"></span>
          <strong>{{ room.status.text }}</strong>
          <span class="fg-secondary"> — {{ formatDateLong(date) }}, ore {{ fmtTime(minutes) }}</span>
        </p>

        <div class="timeline" aria-hidden="true">
          <div class="timeline-track" :class="{ 'is-unusable': room.unusable }">
            <div
              v-for="(b, i) in blocks"
              :key="i"
              class="timeline-block"
              :style="{ left: b.left, width: b.width, backgroundColor: b.e.color }"
              :title="`${b.e.start}–${b.e.end} ${b.e.name}`"
            ></div>
            <div class="timeline-now" :style="{ left: pct(minutes) }"></div>
          </div>
          <div class="timeline-hours">
            <span v-for="h in hours" :key="h" :style="{ left: pct(h) }">{{ fmtTime(h) }}</span>
          </div>
        </div>

        <h3 class="fs-md fw-semibold mt-4 mb-2">Prenotazioni del giorno</h3>
        <p v-if="!room.events.length" class="fg-secondary mb-0">Nessuna prenotazione.</p>
        <ul v-else class="list-group">
          <li v-for="(e, i) in room.events" :key="i" class="list-group-item d-flex gap-3" :class="{ 'event-current': isCurrent(e) }">
            <span class="event-swatch" :style="{ backgroundColor: e.color }" aria-hidden="true"></span>
            <div class="min-w-0">
              <div class="fw-medium">{{ e.start }}–{{ e.end }} · {{ e.name }}</div>
              <div class="small fg-secondary">
                {{ e.type }}<template v-if="e.teachers"> · {{ e.teachers }}</template>
              </div>
            </div>
          </li>
        </ul>
      </div>
    </template>
  </dialog>
</template>
