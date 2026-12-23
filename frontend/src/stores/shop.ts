import { ref } from 'vue'
import { defineStore } from 'pinia'

import { apiRequest } from '../services/api'

const STORAGE_KEY = 'shop-name'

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
      setName((await apiRequest<{ name: string }>('/shop')).name)
    } catch {
      // Sem resposta do servidor, mantém o último nome conhecido.
    }
  }

  return { name, setName, load }
})
