import { request } from '@/utils/request'

interface ReqParams {
  range: 'today' | 'week'
  /** true 时让后端绕过自身缓存强制重拉 */
  refresh?: boolean
}

/**
 * 拉取财经日历事件清单。
 *
 * 用 return 而非全局默认的 cancel：StrictMode 下首次挂载会连发两次相同请求，
 * cancel 策略会把第一个 abort 掉，页面 catch 到 axios 的 "canceled" 误报成错误。
 * return 策略让两次调用复用同一个 promise，只发一次请求且都不报错。
 */
export function fetch(params: ReqParams) {
  return request.get<GlobalResponse<Calendar.CalendarDetail>>(
    '/api/calendar',
    {
      query: {
        range: params.range,
        refresh: params.refresh ? 'true' : undefined,
      },
    },
    { cacheRequestFn: 'return' },
  )
}
