import { NavLink } from 'react-router-dom'
import { cn } from '@/lib/utils'

const TABS = [
  { to: '/', label: '聚合快讯', end: true },
  { to: '/calendar', label: '财经日历', end: false },
]

/**
 * 顶栏只放全站通用的东西：品牌 + 导航。
 *
 * 页面专属的操作（连接状态、数据源入口、数据来源标注）各自放在页面内部，
 * 这样切换路由时顶栏内容恒定，不会出现「一点 tab 上半部分也跟着变」。
 */
export function TopBar() {
  return (
    <header className="sticky top-0 z-20 flex h-14 items-center gap-4 border-b border-border bg-background/92 px-6 backdrop-blur-[10px] max-[640px]:px-3.5">
      <div className="flex items-center gap-2.25">
        <span className="size-3.5 shrink-0 rounded-[3px] bg-destructive" aria-hidden="true" />
        <h1 className="text-[15px] font-semibold tracking-[0.2px]">财经快讯</h1>
      </div>

      <nav
        className="flex items-center gap-0.5 rounded-full bg-[#f4f6f9] p-0.75 max-[820px]:ml-3 max-[640px]:ml-2"
        aria-label="主导航"
      >
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end={tab.end}
            className={({ isActive }) =>
              cn(
                'rounded-full px-3.5 py-[5px] text-[12.5px] leading-[1.4] whitespace-nowrap',
                'text-text-2 transition-colors hover:text-foreground',
                'max-[820px]:px-2.5 max-[640px]:px-2 max-[640px]:text-xs',
                isActive && 'bg-background font-medium text-foreground shadow-[0_1px_3px_rgba(16,24,40,0.08)]',
              )
            }
          >
            {tab.label}
          </NavLink>
        ))}
      </nav>
    </header>
  )
}
