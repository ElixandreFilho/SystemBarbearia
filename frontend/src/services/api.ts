import { shopSlug } from '../utils/shopLink'

// Publicado, o próprio site repassa /api (functions/api): o cookie de sessão exige o mesmo endereço.
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? 'http://localhost:8010/api/v1' : '/api/v1')

export function avatarUrl(avatarId: string): string {
  return `${API_BASE_URL}/avatars/${avatarId}`
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

const FIELD_LABELS: Record<string, string> = {
  full_name: 'nome',
  email: 'e-mail',
  phone: 'telefone',
  username: 'nome de usuário',
  password: 'senha (mínimo de 8 caracteres)',
  name: 'nome',
  price_cents: 'preço',
  duration_minutes: 'duração',
  booking_window_days: 'dias para agendar (de 1 a 31)',
  timezone: 'fuso horário',
  date: 'data',
  start_time: 'horário inicial',
  end_time: 'horário final',
  slug: 'link',
  barber_name: 'responsável',
  barber_phone: 'WhatsApp',
  barber_email: 'e-mail',
  monthly_price_cents: 'valor mensal',
  due_on: 'data',
}

function describeValidationItem(item: unknown): string {
  if (!item || typeof item !== 'object') return typeof item === 'string' ? item : 'Dados inválidos.'
  const { msg, loc } = item as { msg?: string; loc?: unknown[] }
  // Mensagens escritas por nós vêm com este prefixo; as demais são do validador, em inglês.
  if (msg?.startsWith('Value error, ')) return `${msg.slice('Value error, '.length)}.`
  const field = FIELD_LABELS[String(loc?.at(-1) ?? '')]
  return field ? `Confira o campo ${field}.` : 'Confira os dados informados.'
}

function formatApiDetail(detail: unknown): string {
  let message = 'Não foi possível concluir a operação.'
  if (typeof detail === 'string') message = detail
  else if (Array.isArray(detail)) message = [...new Set(detail.map(describeValidationItem))].join(' ')
  else if (detail && typeof detail === 'object' && 'message' in detail) message = String(detail.message)
  return message.charAt(0).toUpperCase() + message.slice(1)
}

/** Avisa a store da barbearia, em qualquer pedido, que o acesso foi suspenso. */
export const SHOP_SUSPENDED_EVENT = 'shop-suspended'

type SessionRenewer = () => Promise<string | null>
let renewSession: SessionRenewer | null = null

/** A store de autenticação registra aqui como renovar o token (evita import circular). */
export function setSessionRenewer(renewer: SessionRenewer) {
  renewSession = renewer
}

async function send(path: string, options: RequestInit, accessToken?: string): Promise<Response> {
  const headers = new Headers(options.headers)
  if (!headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  if (shopSlug) headers.set('X-Shop', shopSlug)
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  try {
    return await fetch(`${API_BASE_URL}${path}`, { ...options, headers, credentials: 'include' })
  } catch {
    throw new ApiError(0, 'Sem conexão com o servidor. Verifique sua internet e tente novamente.')
  }
}

async function sendChecked(path: string, options: RequestInit, accessToken?: string): Promise<Response> {
  let response = await send(path, options, accessToken)
  // O token de acesso dura poucos minutos: renova uma vez e repete o pedido.
  if (response.status === 401 && accessToken && renewSession) {
    const renewed = await renewSession()
    if (!renewed) throw new ApiError(401, 'Sua sessão expirou. Entre novamente.')
    response = await send(path, options, renewed)
  }
  if (response.status === 423) window.dispatchEvent(new Event(SHOP_SUSPENDED_EVENT))
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new ApiError(response.status, formatApiDetail(body.detail))
  }
  return response
}

export async function apiRequest<T>(path: string, options: RequestInit = {}, accessToken?: string): Promise<T> {
  const response = await sendChecked(path, options, accessToken)
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

/** Envia a foto nova ou, com nulo, remove a atual. */
export function sendPhoto<T>(path: string, photo: Blob | null, accessToken?: string): Promise<T> {
  const options: RequestInit = photo
    ? { method: 'PUT', body: photo, headers: { 'Content-Type': photo.type } }
    : { method: 'DELETE' }
  return apiRequest<T>(path, options, accessToken)
}

/** Baixa um arquivo que exige login, o que um link comum não consegue fazer. */
export async function downloadFile(path: string, fileName: string, accessToken?: string): Promise<void> {
  const blob = await (await sendChecked(path, {}, accessToken)).blob()
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  document.body.append(link)
  link.click()
  link.remove()
  // O Safari ainda lê o endereço depois do clique.
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}
