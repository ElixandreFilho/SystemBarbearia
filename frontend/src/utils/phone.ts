/** Só DDD e número, como o servidor guarda. */
export function phoneDigits(value: string): string {
  const digits = value.replace(/\D/g, '').replace(/^0+/, '')
  return digits.startsWith('55') && digits.length > 11 ? digits.slice(2) : digits
}

/** (85) 99999-0000. Números incompletos de cadastros antigos aparecem como estão. */
export function formatPhone(value: string | null | undefined): string {
  const digits = phoneDigits(value ?? '')
  if (digits.length !== 10 && digits.length !== 11) return value ?? ''
  return `(${digits.slice(0, 2)}) ${digits.slice(2, -4)}-${digits.slice(-4)}`
}

/** Contas antigas do WhatsApp seguem registradas sem o nono dígito, e o iPhone não as acha pelo número atual. */
export function withoutNinthDigit(phone: string | null | undefined): string | undefined {
  const digits = phoneDigits(phone ?? '')
  return digits.length === 11 && digits[2] === '9' ? digits.slice(0, 2) + digits.slice(3) : undefined
}

/** Abre a conversa com a mensagem pronta; quem envia é a pessoa. Sem número completo, não há link. */
export function whatsappUrl(phone: string | null | undefined, message = ''): string | undefined {
  const digits = phoneDigits(phone ?? '')
  if (digits.length !== 10 && digits.length !== 11) return undefined
  return `https://wa.me/55${digits}${message ? `?text=${encodeURIComponent(message)}` : ''}`
}
