import { ref, watch } from 'vue'

const theme = ref(document.documentElement.getAttribute('data-bs-theme') === 'dark' ? 'dark' : 'light')

watch(theme, (t) => {
  document.documentElement.setAttribute('data-bs-theme', t)
  localStorage.setItem('theme', t)
})

export function useTheme() {
  const toggle = () => (theme.value = theme.value === 'dark' ? 'light' : 'dark')
  return { theme, toggle }
}
