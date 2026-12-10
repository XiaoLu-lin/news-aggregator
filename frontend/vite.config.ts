import { fileURLToPath, URL } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// 开发期由 Vite 代理到本地后端，避免 CORS；生产由 Nginx 反代，路径保持一致。
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    // shadcn 生成的组件用 @/components/ui/... 引入，这里给出对应别名
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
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
    rollupOptions: {
      output: {
        // 把不常变的三方库单独拆出来：业务代码改动不会让它们的缓存失效，
        // 顺带避免单个 chunk 超过 500 kB 的告警
        manualChunks: {
          'vendor-react': ['react', 'react-dom', 'react-router-dom'],
          'vendor-radix': [
            '@radix-ui/react-dialog',
            '@radix-ui/react-navigation-menu',
            '@radix-ui/react-slot',
            '@radix-ui/react-switch',
          ],
          'vendor-ui': ['sonner', 'class-variance-authority', 'clsx', 'tailwind-merge'],
          'vendor-charts': ['lightweight-charts'],
        },
      },
    },
  },
})
