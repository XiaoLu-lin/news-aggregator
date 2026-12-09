/** 财经日历接口。 */
import type { CalendarData, CalendarRange } from '@/types'
import { readDetail } from '../client'

/**
 * 拉取日历事件清单。
 *
 * 单独走一遍 fetch 而不是复用 getJson：后端源站故障会带中文 detail，
 * 这里要把它原样抛给界面，避免「加载失败」被误读成「今天没安排」。
 * refresh 为 true 时让后端绕过自身的 1 小时缓存，供「刷新」按钮使用。
 */
export async function fetchCalendar(
  range: CalendarRange,
  options: { refresh?: boolean } = {},
): Promise<CalendarData> {
  const qs = new URLSearchParams({ range })
  if (options.refresh) qs.set('refresh', 'true')

  const res = await fetch(`/api/calendar?${qs.toString()}`, {
    cache: 'no-store',
    credentials: 'include',
  })
  if (!res.ok) {
    throw new Error(await readDetail(res, `财经日历加载失败（HTTP ${res.status}）`))
  }
  return (await res.json()) as CalendarData
}
