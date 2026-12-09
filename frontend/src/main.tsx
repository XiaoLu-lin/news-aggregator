import React from 'react'
import ReactDOM from 'react-dom/client'
import { RouterProvider } from 'react-router-dom'
import { Toaster } from '@/components/ui/sonner'
import { AuthProvider } from '@/hooks/useAuth'
import { ThemeProvider } from '@/hooks/useTheme'
import { router } from './router'
import './index.css'

ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
  <React.StrictMode>
    <ThemeProvider>
      {/* AuthProvider 必须在 RouterProvider 外层，路由守卫才能读到登录态 */}
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
      {/* 全局只挂一次：登录/注册页不在 AppLayout 下，也要能弹接口错误 */}
      <Toaster position="top-center" />
    </ThemeProvider>
  </React.StrictMode>,
)
