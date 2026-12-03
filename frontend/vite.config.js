import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// In sviluppo /api viene inoltrato al backend FastAPI: frontend e backend restano
// sulla stessa origine, come in produzione.
export default defineConfig({
  plugins: [vue()],
  // La pagina /display gira anche sul browser (vecchio Chromium) di Anthias:
  // la sintassi JS viene abbassata a ES2019 invece del default "baseline" di Vite.
  build: { target: ['es2019', 'chrome80'] },
  server: {
    proxy: {
      '/api': { target: process.env.BACKEND_DEV_URL || 'http://127.0.0.1:8000', xfwd: true },
    },
  },
})
