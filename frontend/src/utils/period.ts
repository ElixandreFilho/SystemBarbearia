import { addDays, formatDate, formatDateLabel, parseDate } from './format'

export type PeriodKind = 'day' | 'week' | 'month' | 'year' | 'all' | 'custom'

export interface Period {
  kind: PeriodKind
  /** Dia escolhido; em "7 dias" é o último; em mês e ano, qualquer dia deles. */
  anchor: string
  /** Só usados em "Período", com datas livres. */
  from: string
  to: string
}

export interface DateRange {
  from: string
  to: string
}

export const PERIOD_KINDS: { value: PeriodKind; label: string }[] = [
  { value: 'day', label: 'Dia' },
  { value: 'week', label: '7 dias' },
  { value: 'month', label: 'Mês' },
  { value: 'year', label: 'Ano' },
  { value: 'all', label: 'Tudo' },
  { value: 'custom', label: 'Período' },
]

export const MONTHS = Array.from({ length: 12 }, (_, month) => {
  const name = new Intl.DateTimeFormat('pt-BR', { month: 'long' }).format(new Date(2026, month, 15))
  return name.charAt(0).toUpperCase() + name.slice(1)
})

export function newPeriod(kind: PeriodKind, current?: DateRange | null): Period {
  const today = formatDate(new Date())
  return { kind, anchor: today, from: current?.from ?? today, to: current?.to ?? today }
}

/** Primeiro e último dia, ou nulo para todo o histórico. */
export function rangeOf(period: Period): DateRange | null {
  const date = parseDate(period.anchor)
  const year = date.getFullYear()
  const month = date.getMonth()
  switch (period.kind) {
    case 'day':
      return { from: period.anchor, to: period.anchor }
    case 'week':
      return { from: addDays(period.anchor, -6), to: period.anchor }
    case 'month':
      return { from: formatDate(new Date(year, month, 1)), to: formatDate(new Date(year, month + 1, 0)) }
    case 'year':
      return { from: `${year}-01-01`, to: `${year}-12-31` }
    case 'custom':
      return { from: period.from, to: period.to }
    default:
      return null
  }
}

export function daysIn(range: DateRange): number {
  return Math.round((parseDate(range.to).getTime() - parseDate(range.from).getTime()) / 86_400_000) + 1
}

/** O mesmo período, `step` vezes adiante ou atrás. */
export function shiftPeriod(period: Period, step: number): Period {
  const date = parseDate(period.anchor)
  switch (period.kind) {
    case 'day':
      return { ...period, anchor: addDays(period.anchor, step) }
    case 'week':
      return { ...period, anchor: addDays(period.anchor, step * 7) }
    // Dia 1 evita que 31 de um mês pule o seguinte, mais curto.
    case 'month':
      return { ...period, anchor: formatDate(new Date(date.getFullYear(), date.getMonth() + step, 1)) }
    case 'year':
      return { ...period, anchor: `${date.getFullYear() + step}-01-01` }
    case 'custom': {
      const days = daysIn(period) * step
      return { ...period, from: addDays(period.from, days), to: addDays(period.to, days) }
    }
    default:
      return period
  }
}

export const shortDate = (value: string) => `${value.slice(8)}/${value.slice(5, 7)}`

export function periodLabel(period: Period): string {
  const range = rangeOf(period)
  if (!range) return 'Todo o histórico'
  if (period.kind === 'year') return range.from.slice(0, 4)
  if (period.kind === 'month') return `${MONTHS[Number(range.from.slice(5, 7)) - 1]} de ${range.from.slice(0, 4)}`
  if (range.from === range.to) return formatDateLabel(range.from)
  const sameYear = range.from.slice(0, 4) === range.to.slice(0, 4)
  return `${shortDate(range.from)}${sameYear ? '' : `/${range.from.slice(0, 4)}`} a ${shortDate(range.to)}/${range.to.slice(0, 4)}`
}

/** Trecho de URL para as rotas que filtram por data. */
export function rangeQuery(range: DateRange | null): string {
  return range ? `from=${range.from}&to=${range.to}` : ''
}
