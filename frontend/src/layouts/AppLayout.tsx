import { Outlet } from 'react-router-dom'
import { TopBar } from '@/components/TopBar'

/** 全站通用外壳：顶栏 + 路由出口。Toaster 挂在 main.tsx 全局层。 */
export function AppLayout() {
  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      <TopBar />
      <Outlet />
    </div>
  )
}
