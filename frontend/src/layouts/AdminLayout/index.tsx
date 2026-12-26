import { useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { BarChart3, ExternalLink, KeyRound, LogOut, Menu, Rss, Send, ServerCog, Settings, ShieldCheck, Users } from 'lucide-react'
import { Button } from '@/components'
import { useAuth } from '@/hooks/useAuth'
import { cn } from '@/lib/utils'

const NAV = [
  { to: '/admin/visits', label: '访问统计', icon: BarChart3 },
  { to: '/admin/users', label: '用户管理', icon: Users },
  { to: '/admin/settings', label: '系统配置', icon: Settings },
  { to: '/admin/feishu-targets', label: '飞书推送目标', icon: Send },
  { to: '/admin/rss-relay', label: 'RSS 转发', icon: Rss },
  { to: '/admin/ops', label: '系统运维', icon: ServerCog },
  { to: '/admin/sessions', label: '会话与安全', icon: KeyRound },
]

/**
 * 管理后台布局：左侧固定导航 + 右侧内容。
 *
 * 与前台 AppLayout 完全分离——后台要的是稳定的操作台，不是阅读流。
 * 窄屏下导航收成顶部横向条，避免侧栏挤占内容宽度。
 */
export function AdminLayout() {
  const { user, signOut } = useAuth()
  const { pathname } = useLocation()
  const [mobileNavOpen, setMobileNavOpen] = useState(false)

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-muted/30">
      <header className="flex h-14 shrink-0 items-center gap-3 border-b border-border bg-background px-5">
        <ShieldCheck className="size-4 shrink-0 text-primary" aria-hidden="true" />
        <h1 className="text-[15px] font-semibold tracking-[0.2px]">管理后台</h1>
        <div className="ml-auto flex items-center gap-1">
          <Button variant="ghost" size="sm" className="text-text-2" asChild>
            <a href="/">
              <ExternalLink className="size-3.5" />前台
            </a>
          </Button>
          <span className="max-w-28 truncate text-sm text-text-2 max-sm:hidden">{user?.username}</span>
          <Button
            variant="ghost"
            size="sm"
            className="text-text-2"
            aria-label="退出登录"
            onClick={() => void signOut().catch(() => undefined)}
          >
            <LogOut className="size-3.5" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="text-text-2 sm:hidden"
            aria-label="展开导航"
            aria-expanded={mobileNavOpen}
            onClick={() => setMobileNavOpen((v) => !v)}
          >
            <Menu className="size-4" />
          </Button>
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        <aside className="hidden w-52 shrink-0 flex-col gap-1 border-r border-border bg-background p-3 sm:flex">
          {NAV.map((item) => (
            <NavRow key={item.to} {...item} active={pathname.startsWith(item.to)} />
          ))}
        </aside>

        {mobileNavOpen && (
          <nav className="fixed inset-x-0 top-14 z-20 flex gap-1 border-b border-border bg-background p-2 sm:hidden">
            {NAV.map((item) => (
              <NavRow key={item.to} {...item} active={pathname.startsWith(item.to)} compact onClick={() => setMobileNavOpen(false)} />
            ))}
          </nav>
        )}

        <main className="min-w-0 flex-1 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  )
}

function NavRow({
  to,
  label,
  icon: Icon,
  active,
  compact = false,
  onClick,
}: {
  to: string
  label: string
  icon: typeof BarChart3
  active: boolean
  compact?: boolean
  onClick?: () => void
}) {
  return (
    <NavLink
      to={to}
      onClick={onClick}
      className={cn(
        'flex items-center gap-2 rounded-md px-3 py-2 text-sm transition-colors',
        compact && 'flex-1 justify-center px-2',
        active ? 'bg-primary/10 font-medium text-primary' : 'text-text-2 hover:bg-muted',
      )}
      aria-current={active ? 'page' : undefined}
    >
      <Icon className="size-4" />
      {label}
    </NavLink>
  )
}
