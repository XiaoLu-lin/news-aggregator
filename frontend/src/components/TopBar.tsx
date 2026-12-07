import { NavLink } from 'react-router-dom'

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
    <header className="topbar">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true" />
        <h1>财经快讯</h1>
      </div>

      <nav className="topnav" aria-label="主导航">
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end={tab.end}
            className={({ isActive }) => `topnav-item${isActive ? ' on' : ''}`}
          >
            {tab.label}
          </NavLink>
        ))}
      </nav>
    </header>
  )
}
