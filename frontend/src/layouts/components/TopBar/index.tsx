import { ChevronDown, LogOut, Moon, ShieldCheck, Sun, UserRound } from 'lucide-react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { Button } from '@/components'
import {
  NavigationMenu,
  NavigationMenuItem, NavigationMenuTrigger, NavigationMenuContent,
  NavigationMenuLink,
  NavigationMenuList,
} from '@/components'
import { useAuth } from '@/hooks/useAuth'
import { useTheme } from '@/hooks/useTheme'

const TABS = [
  { to: '/', label: '聚合快讯', end: true },
  { to: '/calendar', label: '财经日历', end: false },
  { to: '/ladder', label: '连板天梯', end: false },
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
    <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-4 max-sm:gap-1 border-b border-border bg-background/92 px-6 backdrop-blur-[10px] max-[640px]:px-3.5">
      <div className="flex items-center gap-2.25 max-sm:hidden">
        <span className="size-3.5 shrink-0 rounded-[3px] bg-destructive" aria-hidden="true" />
        <h1 className="text-[15px] font-semibold tracking-[0.2px]">财经快讯</h1>
      </div>

      <NavigationMenu aria-label="主导航" className="min-w-0 overflow-x-auto [scrollbar-width:none]">
        <NavigationMenuList>
          {TABS.map((tab) => {
            const active = tab.end ? pathname === tab.to : pathname.startsWith(tab.to)
            return (
              <NavigationMenuItem key={tab.to}>
                <NavigationMenuLink className="whitespace-nowrap max-sm:px-1.5" asChild active={active}>
                  <NavLink to={tab.to} end={tab.end}>
                    {tab.label}
                  </NavLink>
                </NavigationMenuLink>
              </NavigationMenuItem>
            )
          })}
        </NavigationMenuList>
      </NavigationMenu>

      <div className="ml-auto flex shrink-0 items-center gap-1">
        <Button variant="ghost" size="icon" onClick={toggle} aria-label="切换明暗主题">
          {theme === 'dark' ? <Sun className="size-3.5" /> : <Moon className="size-3.5" />}
        </Button>
        <NavigationMenu aria-label="账号">
          <NavigationMenuList>
            <NavigationMenuItem>
              <NavigationMenuTrigger asChild>
                <Button variant="ghost" size="sm" className="text-text-2 max-sm:px-1" aria-label="账号菜单">
                  <UserRound className="size-3.5" />
                  <span className="max-w-32 truncate max-sm:hidden">{user?.username}</span>
                  <ChevronDown className="size-3" />
                </Button>
              </NavigationMenuTrigger>
              <NavigationMenuContent className="absolute top-full right-0 w-44 rounded-lg border border-border bg-popover p-1 shadow-lg">
                <p className="truncate border-b border-border px-3 py-2 text-sm">{user?.username}</p>
                {(user?.role === 'admin' || user?.role === 'super') && (
                  <Button asChild variant="ghost" className="mt-1 w-full justify-start rounded-md text-text-2 hover:bg-muted">
                    <Link to="/admin"><ShieldCheck className="size-3.5" />管理后台</Link>
                  </Button>
                )}
                <Button variant="ghost" className="mt-1 w-full justify-start rounded-md text-text-2 hover:bg-muted"
                  onClick={() => void signOut().catch(() => undefined)}>
                  <LogOut className="size-3.5" />退出登录
                </Button>
              </NavigationMenuContent>
            </NavigationMenuItem>
          </NavigationMenuList>
        </NavigationMenu>
      </div>
    </header>
  )
}
