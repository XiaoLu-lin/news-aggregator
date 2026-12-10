import { NavLink, useLocation } from 'react-router-dom'
import { Button } from '@/components'
import {
  NavigationMenu,
  NavigationMenuItem,
  NavigationMenuLink,
  NavigationMenuList,
} from '@/components'
import { useAuth } from '@/hooks/useAuth'
import { useTheme } from '@/hooks/useTheme'

const TABS = [
  { to: '/', label: '聚合快讯', end: true },
  { to: '/calendar', label: '财经日历', end: false },
  { to: '/ladder', label: '连板天梯', end: false },
  { to: '/etf-breadth', label: 'ETF 资金', end: false },
]

/**
 * 顶栏只放全站通用的东西：品牌 + 导航。
 *
 * 页面专属的操作（连接状态、数据源入口、数据来源标注）各自放在页面内部，
 * 这样切换路由时顶栏内容恒定。
 *
 * 导航用 NavigationMenu（nav > ul > li > a），既不是 Tabs 也不是胶囊分段控件：
 *   - Tabs 渲染成 <button>，会丢掉 <a> 的链接语义（中键新窗口 / cmd+click / 复制链接），
 *     它的 a11y 角色 tablist/tabpanel 也不是给路由跳转用的；
 *   - 胶囊是「同一页面内切换视图」的视觉语言，放在跨页导航上会被误读成筛选器。
 */
export function TopBar() {
  const { pathname } = useLocation()
  const { user, signOut } = useAuth()
  const { theme, toggle } = useTheme()

  return (
    <header className="sticky top-0 z-20 flex h-14 items-center gap-4 border-b border-border bg-background/92 px-6 backdrop-blur-[10px] max-[640px]:px-3.5">
      <div className="flex items-center gap-2.25">
        <span className="size-3.5 shrink-0 rounded-[3px] bg-destructive" aria-hidden="true" />
        <h1 className="text-[15px] font-semibold tracking-[0.2px]">财经快讯</h1>
      </div>

      <NavigationMenu aria-label="主导航" className="max-[820px]:ml-2">
        <NavigationMenuList>
          {TABS.map((tab) => {
            const active = tab.end ? pathname === tab.to : pathname.startsWith(tab.to)
            return (
              <NavigationMenuItem key={tab.to}>
                <NavigationMenuLink asChild active={active}>
                  <NavLink to={tab.to} end={tab.end}>
                    {tab.label}
                  </NavLink>
                </NavigationMenuLink>
              </NavigationMenuItem>
            )
          })}
        </NavigationMenuList>
      </NavigationMenu>

      <div className="ml-auto flex items-center gap-2">
        <span className="text-xs text-text-3">{user?.username}</span>

        <Button variant="ghost" size="icon" onClick={toggle} aria-label="切换明暗主题">
          {theme === 'dark' ? (
            <svg
              className="size-3.5"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z" />
            </svg>
          ) : (
            <svg
              className="size-3.5"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              aria-hidden="true"
            >
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
            </svg>
          )}
        </Button>

        <Button variant="ghost" size="xs" onClick={() => void signOut()}>
          退出
        </Button>
      </div>
    </header>
  )
}
