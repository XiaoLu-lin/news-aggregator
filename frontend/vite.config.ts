import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// 开发期由 Vite 代理到本地后端，避免 CORS；生产由 Nginx 反代，路径保持一致。
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/events': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
})
