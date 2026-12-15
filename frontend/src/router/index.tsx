import { useLayoutEffect, type ReactNode } from 'react'
import { createBrowserRouter, Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '@/hooks/useAuth'
import { AppLayout } from '@/layouts/AppLayout'
import { CalendarPage } from '@/pages/Calendar'
import { LadderPage } from '@/pages/Ladder'
import { LoginPage } from '@/pages/Login'
import { Button } from '@/components'
import { LoaderCircle, WifiOff } from 'lucide-react'
import { RegisterPage } from '@/pages/Register'

const titles: Record<string, string> = {
  '/': '聚合快讯', '/calendar': '财经日历', '/ladder': '连板天梯', '/login': '登录', '/register': '注册',
}

function Gate({ children, guest = false }: { children: ReactNode; guest?: boolean }) {
  const { user, loading, offline, retry } = useAuth()
  const { pathname, search, hash, state } = useLocation()
  useLayoutEffect(() => {
    document.title = titles[pathname] + ' · 财经快讯'
  }, [pathname])

  if (loading) {
    return (
      <main className="flex h-dvh flex-col items-center justify-center gap-3 text-center" role="status">
        {offline ? (
          <>
            <WifiOff className="size-7 text-text-2" />
            <h1 className="text-lg font-semibold">无法连接服务</h1>
            <p className="text-sm text-text-2">请检查后端服务是否运行，页面会自动重试。</p>
            <Button onClick={retry}>重新连接</Button>
          </>
        ) : (
          <><LoaderCircle className="size-5 animate-spin" />正在连接服务…</>
        )}
      </main>
    )
  }
  if (!guest && !user) return <Navigate to="/login" replace state={{ from: pathname + search + hash }} />
  if (guest && user) {
    const from = state?.from
    return <Navigate to={typeof from === 'string' && /^\/(calendar|ladder)?([?#]|$)/.test(from) ? from : '/'} replace />
  }
  return <>{children}</>
}

export const router = createBrowserRouter([
  { path: '/login', element: <Gate guest><LoginPage /></Gate> },
  { path: '/register', element: <Gate guest><RegisterPage /></Gate> },
  {
    path: '/',
    element: (
      <Gate>
        <AppLayout />
      </Gate>
    ),
    children: [
      { index: true, element: null },
      { path: 'calendar', element: <CalendarPage /> },
      { path: 'ladder', element: <LadderPage /> },
    ],
  },
  { path: '*', element: <Navigate to="/" replace /> },
])
