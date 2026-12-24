import { formatDate } from './format'
import { shopSlug } from './shopLink'

/** Horário que o visitante escolheu antes de entrar na conta. Não reserva nada. */
export interface BookingDraft {
  date: string
  time: string
  serviceIds: string[]
}

const STORAGE_KEY = `booking-draft:${shopSlug}`

export function readDraft(): BookingDraft | null {
  try {
    const draft = JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? 'null') as BookingDraft | null
    if (!draft?.time || !Array.isArray(draft.serviceIds) || !draft.serviceIds.length) return null
    return draft.date >= formatDate(new Date()) ? draft : null
  } catch {
    return null
  }
}

export function saveDraft(draft: BookingDraft) {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(draft))
  } catch {
    // Sem armazenamento, a pessoa só precisa escolher de novo depois de entrar.
  }
}

export function clearDraft() {
  try {
    sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    // Nada foi guardado.
  }
}
