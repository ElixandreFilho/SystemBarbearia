export interface Service {
  id: string
  name: string
  description: string | null
  price_cents: number
  duration_minutes: number
  is_active: boolean
}

export interface BookingRules {
  today: string
  booking_window_days: number
  min_cancellation_notice_minutes: number
}

export interface AvailabilityResponse {
  date: string
  duration_minutes: number
  slots: string[]
  occupied_slots: string[]
  partial_slots: { start_time: string; available_minutes: number }[]
}

/** `short`: livre, mas os serviços escolhidos não cabem. `partial`: cabe só uma parte deles. */
export type SlotStatus = 'free' | 'busy' | 'short' | 'partial'
