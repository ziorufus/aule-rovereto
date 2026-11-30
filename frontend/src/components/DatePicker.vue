<script setup>
import { Datepicker } from 'bootstrap'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { addDays } from '../time.js'

const model = defineModel({ type: String, required: true }) // YYYY-MM-DD

const button = ref(null)
const display = ref(null)
let picker = null

const onChange = (e) => {
  const d = e.dates?.[0]
  if (d && d !== model.value) model.value = d
}

onMounted(() => {
  picker = new Datepicker(button.value, {
    locale: 'it-IT',
    firstWeekday: 1,
    selectedDates: [model.value],
    displayElement: display.value,
    dateFormat: { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' },
  })
  button.value.addEventListener('change.bs.datepicker', onChange)
})

watch(model, (d) => {
  if (picker && picker.getSelectedDates()[0] !== d) picker.setSelectedDates([d])
})

onBeforeUnmount(() => {
  button.value?.removeEventListener('change.bs.datepicker', onChange)
  picker?.dispose()
})
</script>

<template>
  <div class="date-control btn-group" role="group" aria-label="Giorno">
    <button type="button" class="btn-outline theme-secondary btn-icon" title="Giorno precedente" @click="model = addDays(model, -1)">
      <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M10 3 5 8l5 5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
      <span class="visually-hidden">Giorno precedente</span>
    </button>
    <button ref="button" type="button" class="btn-outline theme-secondary date-button" aria-label="Scegli il giorno">
      <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><rect x="2" y="3" width="12" height="11" rx="2" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M2 6.5h12M5.5 1.5v3M10.5 1.5v3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
      <span ref="display" data-bs-datepicker-display></span>
    </button>
    <button type="button" class="btn-outline theme-secondary btn-icon" title="Giorno successivo" @click="model = addDays(model, 1)">
      <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="m6 3 5 5-5 5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
      <span class="visually-hidden">Giorno successivo</span>
    </button>
  </div>
</template>
