import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { ApiError, apiRequest, setSessionRenewer } from '../services/api'
import type { AuthResponse, PasswordChangeRequired, User } from '../types/auth'

interface LoginPayload {
  identifier: string
  password: string
}

interface RegisterPayload {
  full_name: string
  phone: string
  username?: string
  email?: string
  password: string
}

export const useAuthStore = defineStore('auth', () => {
  const accessToken = ref<string | null>(null)
  const user = ref<User | null>(null)
  const isAuthenticated = computed(() => Boolean(accessToken.value && user.value))

  function applyAuth(data: AuthResponse) {
    accessToken.value = data.access_token
    user.value = data.user
  }

  /** Devolve a autorização para criar a senha quando a informada é provisória; nesse caso não há sessão. */
  async function login(payload: LoginPayload): Promise<string | null> {
    const data = await apiRequest<AuthResponse | PasswordChangeRequired>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
    if ('password_change_token' in data) return data.password_change_token
    applyAuth(data)
    return null
  }

  async function register(payload: RegisterPayload) {
    applyAuth(await apiRequest<AuthResponse>('/auth/register', { method: 'POST', body: JSON.stringify(payload) }))
  }

  function clearSession() {
    accessToken.value = null
    user.value = null
  }

  let renewal: Promise<string | null> | null = null

  async function requestNewToken(): Promise<string | null> {
    const refresh = () => apiRequest<AuthResponse>('/auth/refresh', { method: 'POST' })
    try {
      // Entre abas, uma renovação por vez: o cookie muda a cada uso.
      applyAuth(navigator.locks ? await navigator.locks.request('auth-refresh', refresh) : await refresh())
      return accessToken.value
    } catch (error) {
      // Queda de rede não encerra a sessão; só a recusa do servidor encerra.
      if (error instanceof ApiError && error.status !== 401) throw error
      clearSession()
      return null
    }
  }

  function renewSession() {
    renewal ??= requestNewToken().finally(() => {
      renewal = null
    })
    return renewal
  }
  setSessionRenewer(renewSession)

  async function restoreSession() {
    await renewSession().catch(() => null)
  }

  async function logout() {
    await apiRequest<void>('/auth/logout', { method: 'POST' }, accessToken.value ?? undefined).catch(() => undefined)
    clearSession()
  }

  const homePath = computed(() => (user.value?.role === 'ADMIN' ? '/admin' : '/dashboard'))

  return { accessToken, user, isAuthenticated, homePath, login, register, restoreSession, logout }
})
