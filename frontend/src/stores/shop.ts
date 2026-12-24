import { ref } from 'vue'
import { defineStore } from 'pinia'

import { ApiError, apiRequest } from '../services/api'
import { lastShop, rememberShop, shopSlug } from '../utils/shopLink'

const STORAGE_KEY = `shop-name:${shopSlug}`

function savedName(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

/** Nome da barbearia, definido pelo administrador e mostrado para todos. */
export const useShopStore = defineStore('shop', () => {
  // O último nome conhecido evita que a tela abra com um texto e troque em seguida.
  const name = ref(savedName() || 'Barbearia')
  /** O endereço aberto não é de nenhuma barbearia. */
  const missing = ref(false)

  function setName(value: string) {
    name.value = value
    try {
      localStorage.setItem(STORAGE_KEY, value)
    } catch {
      // Sem armazenamento local o nome continua valendo nesta visita.
    }
  }

  async function load() {
    try {
      const shop = await apiRequest<{ slug: string; name: string }>('/shop')
      setName(shop.name)
      rememberShop(shop.slug)
      missing.value = false
    } catch (error) {
      // Sem resposta do servidor, mantém o último nome conhecido.
      if (!(error instanceof ApiError) || error.status !== 404) return
      missing.value = true
      if (lastShop() === shopSlug) rememberShop(null)
    }
  }

  return { name, missing, setName, load }
})
