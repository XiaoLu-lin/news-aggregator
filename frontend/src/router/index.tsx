import { useLayoutEffect, type ReactNode } from 'react'
import { createBrowserRouter, Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '@/hooks/useAuth'
import { AppLayout } from '@/layouts/AppLayout'
import { AdminLayout } from '@/layouts/AdminLayout'
import { AdminFeishuTargetsPage, AdminOpsPage, AdminSessionsPage, AdminSettingsPage, AdminUsersPage, AdminVisitsPage } from '@/pages/Admin'
import { CalendarPage } from '@/pages/Calendar'
import { LadderPage } from '@/pages/Ladder'
import { LoginPage } from '@/pages/Login'
import { Button, EmptyState } from '@/components'
import { LoaderCircle, WifiOff } from 'lucide-react'
import { RegisterPage } from '@/pages/Register'

const titles: Record<string, string> = {
  '/': '聚合快讯', '/calendar': '财经日历', '/ladder': '连板天梯', '/login': '登录', '/register': '注册',
  '/admin/login': '管理后台登录', '/admin/visits': '访问统计', '/admin/users': '用户管理', '/admin/settings': '系统配置',
  '/admin/rss-relay': 'RSS 转发', '/admin/feishu-targets': '飞书推送目标', '/admin/ops': '系统运维', '/admin/sessions': '会话与安全',
}

function Gate({ children, guest = false }: { children: ReactNode; guest?: boolean }) {
  const { user, loading, offline, retry } = useAuth()
  const { pathname, search, hash, state } = useLocation()
  useLayoutEffect(() => {
    document.title = (titles[pathname] ?? '财经快讯') + ' · 财经快讯'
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
  if (!guest && !user) {
    // 管理员去独立的后台登录页，普通用户回前台登录，互不串门
    if (pathname.startsWith('/admin')) return <Navigate to="/admin/login" replace />
    return <Navigate to="/login" replace state={{ from: pathname + search + hash }} />
  }
  if (guest && user) {
    const from = state?.from
    return <Navigate to={typeof from === 'string' && /^\/(calendar|ladder)?([?#]|$)/.test(from) ? from : '/'} replace />
  }
  return <>{children}</>
}

/** 后台守卫：未登录跳后台登录，已登录非管理员跳前台。 */
function AdminGate({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  const { pathname } = useLocation()
  // 后台标题独立于前台：访问统计/用户管理/系统配置随路由自动切换
  useLayoutEffect(() => {
    document.title = (titles[pathname] ?? '管理后台') + ' · 管理后台'
  }, [pathname])
  if (loading) {
    return (
      <main className="flex h-dvh items-center justify-center gap-2 text-text-2" role="status">
        <LoaderCircle className="size-5 animate-spin" />正在校验管理员身份…
      </main>
    )
  }
  if (!user) return <Navigate to="/admin/login" replace />
  if (user.role !== 'admin' && user.role !== 'super') {
    return (
      <main className="flex h-dvh flex-col items-center justify-center">
        <EmptyState
          text="你没有访问管理后台的权限"
          hint="该页面仅对管理员开放，如需权限请联系管理员分配。"
          action={<Button onClick={() => window.location.href = '/'}>返回快讯</Button>}
        />
      </main>
    )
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
  // 后台登录复用登录页：登录后由 AdminLoginGate 送进后台首页
  { path: '/admin/login', element: <AdminLoginGate><LoginPage /></AdminLoginGate> },
  {
    path: '/admin',
    element: (
      <AdminGate>
        <AdminLayout />
      </AdminGate>
    ),
    children: [
      { index: true, element: <Navigate to="/admin/visits" replace /> },
      { path: 'visits', element: <AdminVisitsPage /> },
      { path: 'users', element: <AdminUsersPage /> },
      { path: 'rss-relay', lazy: async () => {
        const { AdminRssRelayPage } = await import('@/pages/Admin/RssRelay')
        return { Component: AdminRssRelayPage }
      } },
      { path: 'feishu-targets', element: <AdminFeishuTargetsPage /> },
      { path: 'settings', element: <AdminSettingsPage /> },
      { path: 'ops', element: <AdminOpsPage /> },
      { path: 'sessions', element: <AdminSessionsPage /> },
    ],
  },
  { path: '*', element: <Navigate to="/" replace /> },
])

/** 后台登录页守卫：已登录（无论是否管理员）都不该停留在登录页。 */
function AdminLoginGate({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  useLayoutEffect(() => {
    document.title = '管理后台登录 · 财经快讯'
  }, [])
  if (loading) {
    return (
      <main className="flex h-dvh items-center justify-center gap-2 text-text-2" role="status">
        <LoaderCircle className="size-5 animate-spin" />正在连接服务…
      </main>
    )
  }
  if (user) return <Navigate to="/admin" replace />
  return <>{children}</>
}
