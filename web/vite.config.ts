import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// base './' so the built app also works as static files (no server); dev proxy to the FastAPI server
export default defineConfig({
  base: './',
  plugins: [react()],
  server: {
    proxy: { '/api': 'http://localhost:8000', '/work': 'http://localhost:8000' },
  },
})
