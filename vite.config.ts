import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  // The content security policy blocks inlined data: fonts.
  build: { assetsInlineLimit: 0 },
  plugins: [react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
