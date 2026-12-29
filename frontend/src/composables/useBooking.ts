import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch, type UnwrapNestedRefs } from 'vue'

import { apiRequest } from '../services/api'
import type { AvailabilityResponse, BookingRules, Service, SlotStatus } from '../types/booking'
import { readDraft } from '../utils/bookingDraft'
import { addDays, errorText, formatDate, formatTime, parseDate } from '../utils/format'

// Cada consulta mantém o banco ligado: atualiza sem pressa e para quando ninguém mexe na tela.
// Ao confirmar, o servidor confere o horário de novo.
const REFRESH_INTERVAL = 60_000
const IDLE_LIMIT = 4 * 60_000
const ACTIVITY = ['pointerdown', 'keydown', 'scroll'] as const

interface BookingOptions {
  token?: () => string | undefined
  /** Aceita horários em que só cabe parte dos serviços escolhidos. */
  allowPartial?: boolean
}

/** Agenda do cliente: dias, horários livres e ocupados em tempo real e serviços escolhidos. */
export function useBooking({ token = () => undefined, allowPartial = false }: BookingOptions = {}) {
  const services = ref<Service[]>([])
  const rules = ref<BookingRules>({
    today: formatDate(new Date()),
    booking_window_days: 6,
    min_cancellation_notice_minutes: 60,
  })
  const day = ref(rules.value.today)
  const time = ref('')
  const serviceIds = ref<string[]>([])
  /** Um horário é livre quando cabe pelo menos o serviço mais curto. */
  const board = ref<AvailabilityResponse | null>(null)
  /** Horários para os serviços escolhidos; vazio enquanto consulta. */
  const fitting = ref<AvailabilityResponse | null>(null)
  const loading = ref(true)
  const started = ref(false)
  const errorMessage = ref('')
  const updatedAt = ref('')

  const selectedServices = computed(() => services.value.filter((item) => serviceIds.value.includes(item.id)))
  const totalDuration = computed(() => selectedServices.value.reduce((sum, item) => sum + item.duration_minutes, 0))
  const totalPrice = computed(() => selectedServices.value.reduce((sum, item) => sum + item.price_cents, 0))

  const partialMinutesAt = (value: string) =>
    (allowPartial && fitting.value?.partial_slots.find((slot) => slot.start_time === value)?.available_minutes) || 0

  const slots = computed(() => {
    if (!board.value) return []
    const statusOf = (value: string): SlotStatus => {
      if (!fitting.value || fitting.value.slots.includes(value)) return 'free'
      return partialMinutesAt(value) ? 'partial' : 'short'
    }
    return [
      ...board.value.slots.map((value) => ({
        time: value,
        status: statusOf(value),
        minutes: partialMinutesAt(value),
      })),
      ...board.value.occupied_slots.map((value) => ({ time: value, status: 'busy' as SlotStatus, minutes: 0 })),
    ].sort((a, b) => a.time.localeCompare(b.time))
  })
  const partialMinutes = computed(() => slots.value.find((slot) => slot.time === time.value)?.minutes ?? 0)

  const problem = computed(() => {
    if (!time.value || !board.value) return ''
    const label = formatTime(time.value)
    const slot = slots.value.find((item) => item.time === time.value)
    if (!slot || slot.status === 'busy') return `O horário das ${label} não está mais livre. Escolha outro.`
    if (slot.status === 'short')
      return `Os serviços escolhidos levam ${totalDuration.value} min e não cabem às ${label}. Escolha outro horário livre ou menos serviços.`
    return ''
  })
  const ready = computed(() =>
    Boolean(time.value && selectedServices.value.length && fitting.value && !problem.value),
  )
  const dayLabel = computed(() =>
    parseDate(day.value).toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' }),
  )

  function fetchDay(date: string, ids: string[] = []) {
    const query = new URLSearchParams({ date })
    ids.forEach((id) => query.append('service_ids', id))
    return apiRequest<AvailabilityResponse>(`/availability?${query}`, {}, token())
  }

  /** Hoje ou, fora do expediente, o próximo dia com atendimento. */
  async function firstOpenDay() {
    const { today, booking_window_days: days } = rules.value
    for (let ahead = 0; ahead <= Math.min(days, 7); ahead += 1) {
      const date = addDays(today, ahead)
      const data = await fetchDay(date).catch(() => null)
      if (!data) break
      if (data.slots.length || data.occupied_slots.length) return date
    }
    return today
  }

  let requestId = 0

  async function loadBoard() {
    // Respostas podem chegar fora de ordem; só a última pedida vale.
    const current = ++requestId
    try {
      const [boardData, fittingData] = await Promise.all([
        fetchDay(day.value),
        serviceIds.value.length ? fetchDay(day.value, serviceIds.value) : null,
      ])
      if (current !== requestId) return
      board.value = boardData
      fitting.value = fittingData
      errorMessage.value = ''
      updatedAt.value = new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
    } catch (error) {
      if (current === requestId) errorMessage.value = errorText(error, 'Não foi possível consultar os horários.')
    } finally {
      if (current === requestId) loading.value = false
    }
  }

  async function loadShop() {
    const [serviceData, rulesData] = await Promise.all([
      apiRequest<Service[]>('/services', {}, token()),
      apiRequest<BookingRules>('/booking-rules', {}, token()),
    ])
    services.value = serviceData
    rules.value = rulesData
    // O dia virou, o período mudou ou um serviço saiu do catálogo com a tela aberta.
    const lastDay = addDays(rulesData.today, rulesData.booking_window_days)
    if (day.value < rulesData.today || day.value > lastDay) day.value = rulesData.today
    const available = serviceIds.value.filter((id) => serviceData.some((item) => item.id === id))
    if (available.length !== serviceIds.value.length) serviceIds.value = available
  }

  async function start() {
    loading.value = true
    errorMessage.value = ''
    try {
      await loadShop()
    } catch (error) {
      errorMessage.value = errorText(error, 'Não foi possível abrir a agenda.')
      loading.value = false
      return
    }
    const { today } = rules.value
    if (day.value === today && !time.value) {
      const openDay = await firstOpenDay()
      // Enquanto procurava, a pessoa pode ter escolhido outro dia: vale a escolha dela.
      if (day.value === today && !time.value) day.value = openDay
    }
    await nextTick()
    await loadBoard()
    started.value = true
  }

  async function refresh() {
    if (document.visibilityState !== 'visible') return
    if (!started.value) return start()
    await loadBoard()
  }

  let lastActivity = Date.now()
  const isIdle = () => Date.now() - lastActivity >= IDLE_LIMIT

  /** Quem volta a mexer na tela parada recebe os horários atuais na hora. */
  function onActivity() {
    const wasIdle = isIdle()
    lastActivity = Date.now()
    if (wasIdle) void refresh()
  }

  async function onVisibilityChange() {
    if (document.visibilityState !== 'visible') return
    lastActivity = Date.now()
    if (started.value) await loadShop().catch(() => undefined)
    await refresh()
  }

  // Escolha feita antes de entrar na conta, ou antes de voltar do login.
  const draft = readDraft()
  if (draft) {
    day.value = draft.date
    time.value = draft.time
    serviceIds.value = draft.serviceIds
  }

  watch(day, () => {
    time.value = ''
    board.value = null
    fitting.value = null
    loading.value = true
    void loadBoard()
  })
  watch(serviceIds, () => {
    fitting.value = null
    void loadBoard()
  })

  const timer = setInterval(() => {
    if (!isIdle()) void refresh()
  }, REFRESH_INTERVAL)
  ACTIVITY.forEach((name) => window.addEventListener(name, onActivity, { passive: true }))
  document.addEventListener('visibilitychange', onVisibilityChange)
  onMounted(start)
  onBeforeUnmount(() => {
    clearInterval(timer)
    ACTIVITY.forEach((name) => window.removeEventListener(name, onActivity))
    document.removeEventListener('visibilitychange', onVisibilityChange)
  })

  return {
    services,
    rules,
    day,
    time,
    serviceIds,
    slots,
    loading,
    started,
    errorMessage,
    updatedAt,
    selectedServices,
    totalDuration,
    totalPrice,
    partialMinutes,
    problem,
    ready,
    dayLabel,
    refresh,
  }
}

/** Objeto reativo entregue aos componentes da agenda. */
export type Booking = UnwrapNestedRefs<ReturnType<typeof useBooking>>
