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

/** O link fica sozinho na linha: colado a outras palavras, nem todo celular o torna clicável. */
const accessSteps = (link: string, identifier: string, password: string) =>
  `Entre com seu ${identifier} neste link:\n${link}/login\n\nSenha provisória: ${password}\n\nEla vale por 24 horas, e você cria a sua própria senha ao entrar.`

export function reminderMessage(booking: Booking, shop: string): string {
  return `Olá, ${firstName(booking.customer_name)}! Passando para lembrar do seu horário na ${shop}: ${dayAndTime(booking)} (${booking.service_names.join(' + ')}). Se não puder vir, me avise por aqui.`
}

export function cancellationMessage(booking: Booking, shop: string): string {
  return `Olá, ${firstName(booking.customer_name)}! Seu horário de ${dayAndTime(booking)}, na ${shop}, foi cancelado.\n\nPara marcar outro:\n${shopUrl}`
}

export function temporaryPasswordMessage(name: string, password: string, shop: string): string {
  return `Olá, ${firstName(name)}! Aqui está o seu acesso à ${shop}.\n\n${accessSteps(shopUrl, 'telefone', password)}`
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
  const share = isNew ? `\n\nLink para os seus clientes agendarem:\n${link}` : ''
  return `Olá, ${firstName(name)}! ${intro}\n\n${accessSteps(link, identifier, password)}${share}`
}
