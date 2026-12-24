import { createRouter, createWebHistory } from 'vue-router'

import { useAuthStore } from '../stores/auth'
import HomeView from '../views/HomeView.vue'
import { shopSlug } from '../utils/shopLink'

const router = createRouter({
  // A barbearia faz parte da base: as rotas abaixo são sempre as da barbearia aberta.
  history: createWebHistory(shopSlug ? `/${shopSlug}` : '/'),
  routes: [
    // A agenda é a porta de entrada: o login só é pedido na hora de confirmar.
    { path: '/', component: HomeView, meta: { guestOnly: true, restoresSession: true } },
    { path: '/login', component: () => import('../views/LoginView.vue'), meta: { guestOnly: true } },
    { path: '/cadastro', component: () => import('../views/RegisterView.vue'), meta: { guestOnly: true } },
    { path: '/recuperar-senha', component: () => import('../views/ForgotPasswordView.vue'), meta: { guestOnly: true } },
    { path: '/reset-password', component: () => import('../views/ResetPasswordView.vue'), meta: { guestOnly: true } },
    { path: '/dashboard', component: () => import('../views/DashboardView.vue'), meta: { requiresAuth: true } },
    { path: '/admin', component: () => import('../views/AdminView.vue'), meta: { requiresAuth: true, adminOnly: true } },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.user && (to.meta.requiresAuth || to.meta.restoresSession)) await auth.restoreSession()
  if (to.meta.requiresAuth && !auth.isAuthenticated) return '/login'
  if (to.meta.adminOnly && auth.user?.role !== 'ADMIN') return '/dashboard'
  if (to.meta.guestOnly && auth.isAuthenticated) return auth.homePath
})

export default router
