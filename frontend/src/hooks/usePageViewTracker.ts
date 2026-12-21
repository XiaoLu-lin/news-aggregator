import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'

const VISITOR_KEY = 'cls_anon_visitor'
/** 同一路由短暂重复触发（StrictMode 双挂载、layout 重渲染）只报一次 */
const DEDUP_MS = 2000

let lastReport: { path: string; at: number } | null = null

/** 匿名访客 id：登录后服务端以 user_id 为准，这里只服务登录页游客。 */
export function getVisitorId(): string {
  try {
    let id = localStorage.getItem(VISITOR_KEY)
    if (!id) {
      id = typeof crypto.randomUUID === 'function'
        ? crypto.randomUUID()
        : `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`
      localStorage.setItem(VISITOR_KEY, id)
    }
    return id
  } catch {
    // 隐私模式禁用 storage 时退化为会话级随机 id
    return `session-${Math.random().toString(36).slice(2, 10)}`
  }
}

/** 只统计前台页面；后台与接口路径不产流水。 */
export function shouldTrack(path: string): boolean {
  return path === '/' || /^\/(calendar|ladder|login|register)$/.test(path)
}

/**
 * 页面浏览埋点：路由变化时向后端上报一次。
 *
 * 用 sendBeacon 而非 utils/request——切换页面/关窗时的上报不能被
 * 请求去重取消，也不该弹错误提示打扰阅读；埋点失败静默丢弃。
 */
export function reportPageView(path: string): void {
  const body = JSON.stringify({ path, visitor_id: getVisitorId() })
  const send = typeof navigator !== 'undefined' ? navigator.sendBeacon?.bind(navigator) : undefined
  if (send) {
    try {
      if (send('/api/visits', new Blob([body], { type: 'application/json' }))) return
    } catch {
      // sendBeacon 在部分环境不可用，落到 fetch
    }
  }
  if (typeof fetch !== 'function') return
  void fetch('/api/visits', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    keepalive: true,
    body,
  }).catch(() => undefined)
}

export function usePageViewTracker(): void {
  const { pathname } = useLocation()
  useEffect(() => {
    if (!shouldTrack(pathname)) return
    const now = Date.now()
    if (lastReport && lastReport.path === pathname && now - lastReport.at < DEDUP_MS) return
    lastReport = { path: pathname, at: now }
    reportPageView(pathname)
  }, [pathname])
}

/** 仅供测试重置模块级去重状态 */
export function __resetTrackerForTest(): void {
  lastReport = null
}
