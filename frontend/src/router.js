import { createRouter, createWebHistory } from 'vue-router'
import PublicView from './views/PublicView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'public', component: PublicView },
    { path: '/display', name: 'display', component: () => import('./views/DisplayView.vue') },
    { path: '/admin', name: 'admin', component: () => import('./views/AdminView.vue') },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})
