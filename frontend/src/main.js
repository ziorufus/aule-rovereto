import 'bootstrap/dist/css/bootstrap.min.css'
import './styles.css'

import { createApp } from 'vue'
import App from './App.vue'
import router from './router.js'

document.title = import.meta.env.VITE_SITE_TITLE || 'Aule del Dipartimento'

createApp(App).use(router).mount('#app')
