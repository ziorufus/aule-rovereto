<script setup>
import { computed } from 'vue'
import { DAY_END, DAY_START, STEP, fmtTime } from '../time.js'

const model = defineModel({ type: Number, required: true }) // minuti dalla mezzanotte

// Lo slider va a passi di STEP minuti; "Adesso" può impostare un minuto qualsiasi.
const snapped = computed(() => Math.round((model.value - DAY_START) / STEP) * STEP + DAY_START)
const fill = computed(() => (snapped.value - DAY_START) / (DAY_END - DAY_START))
</script>

<template>
  <div class="time-control">
    <label for="time-slider" class="time-label" aria-live="polite">
      <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><circle cx="8" cy="8" r="6.25" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M8 4.5V8l2.5 1.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
      <span class="fw-medium">{{ fmtTime(model) }}</span>
    </label>
    <div class="form-range" :style="{ '--bs-range-fill': fill }">
      <input
        id="time-slider"
        type="range"
        class="form-range-input"
        :min="DAY_START"
        :max="DAY_END"
        :step="STEP"
        :value="snapped"
        :aria-valuetext="fmtTime(model)"
        @input="model = Number($event.target.value)"
      />
    </div>
  </div>
</template>
