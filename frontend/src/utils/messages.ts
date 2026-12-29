import { formatTime, parseDate } from './format'
import { shopUrl } from './shopLink'

interface Booking {
  customer_name: string
  date: string
  start_time: string
  service_names: string[]
}

const firstName = (name: string) => name.trim().split(/\s+/)[0]
/** O link fica sozinho na linha: colado a outras palavras, nem todo celular o torna clicável. */
const accessSteps = (link: string, identifier: string, password: string) =>
  `Entre com seu ${identifier} neste link:\n${link}/login\n\nSenha provisória: ${password}\n\nEla vale por 24 horas, e você cria a sua própria senha ao entrar.`

export type MessageKind = 'reminder' | 'cancellation'

/** Dados que o barbeiro pode usar no texto, entre chaves. */
export const MESSAGE_FIELDS = ['cliente', 'dia', 'hora', 'serviços', 'barbearia', 'link'] as const

export const DEFAULT_MESSAGES: Record<MessageKind, string> = {
  reminder:
    'Olá, {cliente}! Passando para lembrar do seu horário na {barbearia}: {dia}, às {hora} ({serviços}). Se não puder vir, me avise por aqui.',
  cancellation:
    'Olá, {cliente}! Seu horário de {dia}, às {hora}, na {barbearia}, foi cancelado.\n\nPara marcar outro:\n{link}',
}

/** Sem texto próprio da barbearia, vale o padrão. */
export function bookingMessage(kind: MessageKind, text: string | null | undefined, booking: Booking, shop: string): string {
  const values: Record<(typeof MESSAGE_FIELDS)[number], string> = {
    cliente: firstName(booking.customer_name),
    dia: parseDate(booking.date).toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' }),
    hora: formatTime(booking.start_time),
    serviços: booking.service_names.join(' + '),
    barbearia: shop,
    link: shopUrl,
  }
  return (text?.trim() || DEFAULT_MESSAGES[kind]).replace(
    /\{([^{}]+)\}/g,
    (whole, name: string) => values[name.trim().toLowerCase() as keyof typeof values] ?? whole,
  )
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
