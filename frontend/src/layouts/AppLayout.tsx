import { Outlet } from 'react-router-dom'
import { TopBar } from '../components/TopBar'

/** 全站通用外壳：只有顶栏 + 路由出口，不掺任何页面内容。 */
export function AppLayout() {
  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      <TopBar />
      <Outlet />
    </div>
  )
}
