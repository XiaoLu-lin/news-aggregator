import type { ReactNode } from 'react'
import { createBrowserRouter, Navigate } from 'react-router-dom'
import { useAuth } from '@/hooks/useAuth'
import { AppLayout } from '@/layouts/AppLayout'
import { CalendarPage } from '@/pages/Calendar'
import { EtfBreadthPage } from '@/pages/EtfBreadth'
import { LadderPage } from '@/pages/Ladder'
import { LoginPage } from '@/pages/Login'
import { NewsPage } from '@/pages/News'
import { RegisterPage } from '@/pages/Register'

/** 整站要求登录：未登录一律跳登录页，但要等 cookie 恢复登录态结束再判断。 */
function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) {
    return <p className="flex h-dvh items-center justify-center text-sm text-text-3">加载中…</p>
  }
  return user ? <>{children}</> : <Navigate to="/login" replace />
}

/** 已登录时不再显示登录/注册页。 */
function GuestOnly({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) {
    return <p className="flex h-dvh items-center justify-center text-sm text-text-3">加载中…</p>
  }
  return user ? <Navigate to="/" replace /> : <>{children}</>
}

export const router = createBrowserRouter([
  { path: '/login', element: <GuestOnly><LoginPage /></GuestOnly> },
  { path: '/register', element: <GuestOnly><RegisterPage /></GuestOnly> },
  {
    path: '/',
    element: (
      <RequireAuth>
        <AppLayout />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <NewsPage /> },
      { path: 'calendar', element: <CalendarPage /> },
      { path: 'ladder', element: <LadderPage /> },
      { path: 'etf-breadth', element: <EtfBreadthPage /> },
    ],
  },
  { path: '*', element: <Navigate to="/" replace /> },
])
