import { NavLink, useLocation } from 'react-router-dom'
import { Button } from '@/components/ui/button'

const TABS = [
  { to: '/', label: '聚合快讯', end: true },
  { to: '/calendar', label: '财经日历', end: false },
]

/**
 * 顶栏只放全站通用的东西：品牌 + 导航。
 *
 * 页面专属的操作（连接状态、数据源入口、数据来源标注）各自放在页面内部，
 * 这样切换路由时顶栏内容恒定。
 *
 * 导航用 Button(asChild) 包 NavLink，而不是 shadcn 的 Tabs：
 * Tabs 渲染成 <button>，会丢掉 <a> 的链接语义（中键新窗口 / cmd+click / 复制链接），
 * 它的 a11y 角色（tablist/tabpanel）也不是给路由跳转用的。
 */
export function TopBar() {
  const { pathname } = useLocation()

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
        {TABS.map((tab) => {
          const active = tab.end ? pathname === tab.to : pathname.startsWith(tab.to)
          return (
            <Button key={tab.to} asChild variant="tab" size="tab" active={active}>
              <NavLink to={tab.to} end={tab.end}>
                {tab.label}
              </NavLink>
            </Button>
          )
        })}
      </nav>
    </header>
  )
}
