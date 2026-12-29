/** Cada barbearia tem o próprio endereço: meusistema.com/<barbearia>/login. */
const STORAGE_KEY = 'last-shop'
// Endereços de antes de haver mais de uma barbearia: não são nomes de barbearia.
const APP_PAGES = ['admin', 'cadastro', 'dashboard', 'login', 'recuperar-senha', 'reset-password', 'sistema']

const first = location.pathname.split('/')[1]?.toLowerCase() ?? ''

/** Área do dono do sistema, fora de qualquer barbearia. */
export const isOwnerArea = first === 'sistema'
export const shopSlug = /^[a-z0-9][a-z0-9-]{2,59}$/.test(first) && !APP_PAGES.includes(first) ? first : null
export const shopUrl = `${location.origin}/${shopSlug ?? ''}`

export function lastShop(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

/** Lembra a barbearia, para quem abrir o sistema sem o link completo. */
export function rememberShop(slug: string | null) {
  try {
    if (slug) localStorage.setItem(STORAGE_KEY, slug)
    else localStorage.removeItem(STORAGE_KEY)
  } catch {
    // Sem armazenamento local, basta usar o link completo.
  }
}
