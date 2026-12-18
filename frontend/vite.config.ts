import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The backend runs on port 8000; /api requests are proxied so the browser sees one origin.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
