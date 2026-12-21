import { useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '@/hooks/useAuth'
import { usePageViewTracker } from '@/hooks/usePageViewTracker'
import { PreferenceScope } from '@/hooks/usePreference'
import { NewsPage } from '@/pages/News'
import { TopBar } from './components'

/** 首次访问快讯后保留列表和滚动容器，切换账号时销毁。 */
export function AppLayout() {
  const { user } = useAuth()
  usePageViewTracker()
  const showNews = useLocation().pathname === '/'
  const [visited, setVisited] = useState(showNews)
  useEffect(() => {
    if (showNews) setVisited(true)
  }, [showNews])
  return (
    <PreferenceScope.Provider key={user?.id} value={user?.id ?? 'guest'}>
      <div className="flex h-dvh flex-col overflow-hidden">
        <TopBar />
        {(visited || showNews) && (
          <div className={showNews ? 'flex min-h-0 flex-1' : 'hidden'}>
            <NewsPage active={showNews} />
          </div>
        )}
        <Outlet />
      </div>
    </PreferenceScope.Provider>
  )
}
