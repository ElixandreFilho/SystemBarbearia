import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    // Só nesta máquina. Para abrir no celular pela rede local use `npm run dev:lan`.
    host: 'localhost',
    port: 5180,
    strictPort: true,
  },
})
