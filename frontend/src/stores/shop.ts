import { ref } from 'vue'
import { defineStore } from 'pinia'

import { ApiError, apiRequest, SHOP_SUSPENDED_EVENT } from '../services/api'
import { lastShop, rememberShop, shopSlug } from '../utils/shopLink'

const NAME_KEY = `shop-name:${shopSlug}`
const PHOTO_KEY = `shop-photo:${shopSlug}`

function saved(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

/** Nome e foto da barbearia, definidos pelo administrador e mostrados para todos. */
export const useShopStore = defineStore('shop', () => {
  // O último nome conhecido evita que a tela abra com um texto e troque em seguida.
  const name = ref(saved(NAME_KEY) || 'Barbearia')
  const avatarId = ref(saved(PHOTO_KEY))
  /** O endereço aberto não é de nenhuma barbearia. */
  const missing = ref(false)
  /** Acesso suspenso: ninguém entra nem agenda até ser reativado. */
  const suspended = ref(false)
  /** `null` até o servidor responder. */
  const resetByEmail = ref<boolean | null>(null)
  window.addEventListener(SHOP_SUSPENDED_EVENT, () => {
    suspended.value = true
  })

  function setName(value: string) {
    name.value = value
    try {
      localStorage.setItem(NAME_KEY, value)
    } catch {
      // Sem armazenamento local o nome continua valendo nesta visita.
    }
  }

  function setPhoto(id: string | null) {
    avatarId.value = id
    try {
      if (id) localStorage.setItem(PHOTO_KEY, id)
      else localStorage.removeItem(PHOTO_KEY)
    } catch {
      // Sem armazenamento local a foto continua valendo nesta visita.
    }
  }

  async function load() {
    try {
      const shop = await apiRequest<{
        slug: string
        name: string
        suspended: boolean
        avatar_id: string | null
        password_reset_by_email: boolean
      }>('/shop')
      setName(shop.name)
      setPhoto(shop.avatar_id)
      rememberShop(shop.slug)
      missing.value = false
      suspended.value = shop.suspended
      resetByEmail.value = shop.password_reset_by_email
    } catch (error) {
      // Sem resposta do servidor, mantém o último nome conhecido.
      if (!(error instanceof ApiError) || error.status !== 404) return
      missing.value = true
      if (lastShop() === shopSlug) rememberShop(null)
    }
  }

  return { name, avatarId, missing, suspended, resetByEmail, setName, setPhoto, load }
})
