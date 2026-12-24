/** Leva ao próximo passo. No computador os painéis ficam lado a lado e só o fim (`end`) pode estar fora da vista. */
export function scrollToPanel(panel?: HTMLElement | null, block: 'start' | 'end' = 'start') {
  if (!panel || (block === 'start' && !window.matchMedia('(max-width: 1099px)').matches)) return
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  panel.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block })
}
