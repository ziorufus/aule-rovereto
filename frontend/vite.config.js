import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// In sviluppo /api viene inoltrato al backend FastAPI: frontend e backend restano
// sulla stessa origine, come in produzione.
export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: {
      '/api': { target: process.env.BACKEND_DEV_URL || 'http://127.0.0.1:8000', xfwd: true },
    },
  },
})
