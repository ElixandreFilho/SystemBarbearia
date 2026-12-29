import { formatTime, parseDate } from './format'
import { shopUrl } from './shopLink'

interface Booking {
  customer_name: string
  date: string
  start_time: string
  service_names: string[]
}

const firstName = (name: string) => name.trim().split(/\s+/)[0]
const dayAndTime = ({ date, start_time }: Booking) =>
  `${parseDate(date).toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' })}, às ${formatTime(start_time)}`

export function reminderMessage(booking: Booking, shop: string): string {
  return `Olá, ${firstName(booking.customer_name)}! Passando para lembrar do seu horário na ${shop}: ${dayAndTime(booking)} (${booking.service_names.join(' + ')}). Se não puder vir, me avise por aqui.`
}

export function cancellationMessage(booking: Booking, shop: string): string {
  return `Olá, ${firstName(booking.customer_name)}! Seu horário de ${dayAndTime(booking)}, na ${shop}, foi cancelado. Para marcar outro: ${shopUrl}`
}

export function temporaryPasswordMessage(name: string, password: string, shop: string): string {
  return `Olá, ${firstName(name)}! Sua senha provisória na ${shop} é ${password}\n\nEntre em ${shopUrl}/login com seu telefone. Ela vale por 24 horas, e você cria a sua própria senha ao entrar.`
}

/** Para o barbeiro, enviada pelo dono do sistema. */
export function barberAccessMessage(
  name: string,
  password: string,
  shop: string,
  link: string,
  identifier: string,
  isNew: boolean,
): string {
  const intro = isNew ? `A agenda da ${shop} está pronta.` : `Aqui está o seu novo acesso à agenda da ${shop}.`
  const share = isNew ? `\n\nO link para os seus clientes agendarem é ${link}` : ''
  return `Olá, ${firstName(name)}! ${intro}\n\nEntre em ${link}/login com seu ${identifier}. Senha provisória: ${password}\n\nEla vale por 24 horas, e você cria a sua própria senha ao entrar.${share}`
}
