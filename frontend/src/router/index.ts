import { createRouter, createWebHistory } from 'vue-router'

import { useAuthStore } from '../stores/auth'
import LoginView from '../views/LoginView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    // A entrada da aplicação deve sempre começar pela tela de login.
    { path: '/', redirect: '/login' },
    { path: '/login', component: LoginView, meta: { guestOnly: true } },
    { path: '/cadastro', component: () => import('../views/RegisterView.vue'), meta: { guestOnly: true } },
    { path: '/recuperar-senha', component: () => import('../views/ForgotPasswordView.vue'), meta: { guestOnly: true } },
    { path: '/reset-password', component: () => import('../views/ResetPasswordView.vue'), meta: { guestOnly: true } },
    { path: '/dashboard', component: () => import('../views/DashboardView.vue'), meta: { requiresAuth: true } },
    { path: '/admin', component: () => import('../views/AdminView.vue'), meta: { requiresAuth: true, adminOnly: true } },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.user && to.meta.requiresAuth) await auth.restoreSession()
  if (to.meta.requiresAuth && !auth.isAuthenticated) return '/login'
  if (to.meta.adminOnly && auth.user?.role !== 'ADMIN') return '/dashboard'
  if (to.meta.guestOnly && auth.isAuthenticated) return auth.homePath
})

export default router
