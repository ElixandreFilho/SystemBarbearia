import { ref } from 'vue'
import { defineStore } from 'pinia'

import { apiRequest } from '../services/api'
import { errorText } from '../utils/format'
import { whatsappUrl, withoutNinthDigit } from '../utils/phone'
import { useAuthStore } from './auth'

const PATH = '/admin/customers/whatsapp'

/**
 * Qual número abre o WhatsApp de cada cliente. O aplicativo não avisa se achou a conta,
 * então vale a última opção que o barbeiro usou.
 */
export const useWhatsappStore = defineStore('whatsapp', () => {
  const auth = useAuthStore()
  const withoutNinth = ref(new Set<string>())
  const errorMessage = ref('')

  const isWithoutNinth = (phone: string) => withoutNinth.value.has(phone)

  /** `retry` devolve a outra opção, quando existe. */
  function url(phone: string | null | undefined, message = '', retry = false): string | undefined {
    const short = withoutNinthDigit(phone)
    if (!phone || (retry && !short)) return undefined
    return whatsappUrl(short && isWithoutNinth(phone) !== retry ? short : phone, message)
  }

  async function load() {
    try {
      withoutNinth.value = new Set(await apiRequest<string[]>(PATH, {}, auth.accessToken ?? undefined))
    } catch {
      // Sem a lista, os botões usam o número como está no cadastro.
    }
  }

  /** Guarda a outra opção. Só muda a tela depois da resposta, para não trocar o link durante o toque. */
  async function swap(phone: string) {
    const without = !isWithoutNinth(phone)
    errorMessage.value = ''
    try {
      await apiRequest<void>(
        PATH,
        // O toque abre outro aplicativo: o pedido precisa terminar mesmo com a página em segundo plano.
        { method: 'PUT', body: JSON.stringify({ phone, without_ninth: without }), keepalive: true },
        auth.accessToken ?? undefined,
      )
      const next = new Set(withoutNinth.value)
      if (without) next.add(phone)
      else next.delete(phone)
      withoutNinth.value = next
    } catch (error) {
      errorMessage.value = errorText(error, 'Não foi possível guardar o número do WhatsApp deste cliente.')
    }
  }

  return { errorMessage, isWithoutNinth, url, load, swap }
})
