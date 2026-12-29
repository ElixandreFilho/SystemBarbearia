import { ref } from 'vue'
import { defineStore } from 'pinia'

import { ApiError, apiRequest, setSessionRenewer } from '../services/api'

interface OwnerAuth {
  access_token: string
  owner: { name: string; email: string }
}

/** Sessão do dono do sistema, separada das contas das barbearias. */
export const useOwnerStore = defineStore('owner', () => {
  const accessToken = ref<string | null>(null)
  const name = ref('')

  function apply(data: OwnerAuth) {
    accessToken.value = data.access_token
    name.value = data.owner.name
  }

  async function login(email: string, password: string) {
    apply(await apiRequest<OwnerAuth>('/owner/login', { method: 'POST', body: JSON.stringify({ email, password }) }))
  }

  async function renew(): Promise<string | null> {
    try {
      apply(await apiRequest<OwnerAuth>('/owner/refresh', { method: 'POST' }))
    } catch (error) {
      // Queda de rede não encerra a sessão; só a recusa do servidor encerra.
      if (error instanceof ApiError && error.status !== 401) throw error
      accessToken.value = null
    }
    return accessToken.value
  }
  setSessionRenewer(renew)

  async function logout() {
    await apiRequest<void>('/owner/logout', { method: 'POST' }).catch(() => undefined)
    accessToken.value = null
  }

  /** Pedido já autenticado à área do dono. */
  function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
    return apiRequest<T>(
      `/owner${path}`,
      { method, body: body === undefined ? undefined : JSON.stringify(body) },
      accessToken.value ?? undefined,
    )
  }

  return { accessToken, name, login, renew, logout, request }
})
