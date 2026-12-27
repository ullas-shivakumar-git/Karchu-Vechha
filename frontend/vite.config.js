import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server :{
    proxy : {
      '/listen' : 'http://localhost:8000',
      '/nutrition' : 'http://localhost:8000',
      '/summary' : 'http://localhost:8000',
      '/speak' : 'http://localhost:8000'
    }
  }
})
