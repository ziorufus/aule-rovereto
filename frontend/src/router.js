import { createRouter, createWebHistory } from 'vue-router'
import PublicView from './views/PublicView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'public', component: PublicView },
    { path: '/admin', name: 'admin', component: () => import('./views/AdminView.vue') },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})
