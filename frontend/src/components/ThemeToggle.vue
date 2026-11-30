<script setup>
import { useTheme } from '../theme.js'

const { theme, toggle } = useTheme()
</script>

<template>
  <button
    type="button"
    class="btn-outline theme-secondary btn-icon"
    :title="theme === 'dark' ? 'Passa al tema chiaro' : 'Passa al tema scuro'"
    :aria-pressed="theme === 'dark'"
    @click="toggle"
  >
    <svg v-if="theme === 'dark'" viewBox="0 0 16 16" width="18" height="18" aria-hidden="true"><circle cx="8" cy="8" r="3.25" fill="currentColor"/><path d="M8 1v1.5M8 13.5V15M1 8h1.5M13.5 8H15M3.05 3.05l1.06 1.06M11.89 11.89l1.06 1.06M3.05 12.95l1.06-1.06M11.89 4.11l1.06-1.06" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
    <svg v-else viewBox="0 0 16 16" width="18" height="18" aria-hidden="true"><path d="M13.5 9.8A5.75 5.75 0 0 1 6.2 2.5a5.75 5.75 0 1 0 7.3 7.3Z" fill="currentColor"/></svg>
    <span class="visually-hidden">Cambia tema</span>
  </button>
</template>
