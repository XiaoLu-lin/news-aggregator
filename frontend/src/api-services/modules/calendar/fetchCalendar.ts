import { request } from '@/utils/request'

interface ReqParams {
  range: 'today' | 'week'
  /** true 时让后端绕过自身缓存强制重拉 */
  refresh?: boolean
}

/** 拉取财经日历事件清单。 */
export function fetch(params: ReqParams) {
  return request.get<GlobalResponse<Calendar.CalendarDetail>>('/api/calendar', {
    query: {
      range: params.range,
      refresh: params.refresh ? 'true' : undefined,
    },
  })
}
