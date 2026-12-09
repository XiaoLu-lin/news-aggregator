import { Outlet } from 'react-router-dom'
import { Toaster } from 'sonner'
import { TopBar } from '@/components/TopBar'

/** 全站通用外壳：顶栏 + 路由出口 + 全局 toast 容器。 */
export function AppLayout() {
  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      <TopBar />
      <Outlet />
      {/* Toaster 必须挂在这里：两个页面都能弹提示，且全局只渲染一次 */}
      <Toaster position="bottom-center" />
    </div>
  )
}
