import { createApp } from 'vue'
import { createPinia } from 'pinia'
import '@fontsource/instrument-serif/400.css'
import '@fontsource/manrope/400.css'
import '@fontsource/manrope/500.css'
import '@fontsource/manrope/600.css'
import 'vuetify/styles'
import '@mdi/font/css/materialdesignicons.css'
import { createVuetify } from 'vuetify'
import * as components from './vuetify-components'

import App from './App.vue'
import router from './router'
import { apiRequest } from './services/api'
import { isOwnerArea, lastShop, shopSlug } from './utils/shopLink'
import './styles/tokens.css'
import './styles/design-tokens.css'
import './styles/themes.css'
import './styles/main.css'
import './styles/panel.css'
import './styles/client.css'
import './styles/buttons.css'
import './styles/dialogs.css'

const vuetify = createVuetify({
  components,
  theme: {
    defaultTheme: 'barbearia',
    themes: {
      barbearia: {
        colors: {
          ink: 'rgb(var(--color-ink-rgb))',
          'navy-deep': 'rgb(var(--color-navy-deep-rgb))',
          navy: 'rgb(var(--color-navy-rgb))',
          'steel-blue': 'rgb(var(--color-steel-blue-rgb))',
          paper: 'rgb(var(--color-paper-rgb))',
          slate: 'rgb(var(--color-slate-rgb))',
          primary: 'rgb(var(--color-steel-blue-rgb))',
          secondary: 'rgb(var(--color-slate-rgb))',
          error: '#C75146',
          warning: '#B8860B',
          success: '#2F9E6B',
          info: 'rgb(var(--color-navy-rgb))',
          confirmed: '#2F9E6B',
          completed: 'rgb(var(--color-steel-blue-rgb))',
          cancelled: '#C75146',
          'no-show': '#B8860B',
          background: 'rgb(var(--color-paper-rgb))',
          surface: 'rgb(var(--color-paper-rgb))',
        },
      },
    },
  },
  defaults: {
    VAppBar: {
      elevation: 0,
    },
    VBtn: {
      elevation: 0,
      minHeight: 44,
    },
    VCard: {
      rounded: '0',
      elevation: 0,
    },
    VTextField: {
      variant: 'underlined',
      density: 'comfortable',
      hideDetails: 'auto',
    },
  },
})

/** Sem a barbearia no endereço, usa a última aberta neste aparelho ou a única que existir. */
async function findShop(): Promise<string | null> {
  if (shopSlug) return null
  return lastShop() ?? (await apiRequest<{ slug: string }>('/shop').catch(() => null))?.slug ?? null
}

// À parte, para clientes e barbeiros não baixarem a área do dono.
if (isOwnerArea) {
  void import('./OwnerApp.vue').then(({ default: OwnerApp }) =>
    createApp(OwnerApp).use(createPinia()).use(vuetify).mount('#app'),
  )
} else void findShop().then((slug) => {
  if (slug) location.replace(`/${slug}${location.pathname}${location.search}`)
  else createApp(App).use(createPinia()).use(vuetify).use(router).mount('#app')
})
