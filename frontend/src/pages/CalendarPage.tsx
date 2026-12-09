import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { fetchCalendar } from '../api'
import { CalendarTimeline } from '../components/CalendarTimeline'
import type { CalendarData, CalendarDay, CalendarEvent } from '../types'
import { fmtTime } from '../utils'

const pad2 = (n: number): string => String(n).padStart(2, '0')

/** 在 YYYY-MM-DD 上加天数，按本地时间解析，避免 UTC 时区把日期算偏一天。 */
function addDays(iso: string, n: number): string {
  const d = new Date(`${iso}T00:00:00`)
  d.setDate(d.getDate() + n)
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
}

const WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']

/** 从 YYYY-MM-DD 取星期，同样按本地时间解析。 */
function weekdayOf(iso: string): string {
  return WEEKDAYS[new Date(`${iso}T00:00:00`).getDay()]
}

/** 「接下来」列表里的一行摘要：前两条够用，再多就挤了。 */
function briefOf(day: CalendarDay | null): string {
  if (!day || day.events.length === 0) return '暂无安排'
  return day.events
    .slice(0, 2)
    .map((e) => `${e.time} ${e.name}`)
    .join(' · ')
}

/**
 * 财经日历页：两段式布局。
 *
 * 上半是选中日期（默认今天）的完整时间轴，下半是未来 6 天每天一行的紧凑预告；
 * 点下面任一行，上半就切到那天。
 *
 * 只请求一次 range=week（今天起 7 天），用返回的 start 当「今天」，
 * 其余日期在前端推导——没有事件的日期也要列出来，否则用户不知道那天是真空还是没加载。
 */
export function CalendarPage() {
  const [data, setData] = useState<CalendarData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const detailRef = useRef<HTMLDivElement>(null)

  const load = useCallback(async (refresh = false): Promise<void> => {
    setLoading(true)
    setError(null)
    try {
      setData(await fetchCalendar('week', { refresh }))
    } catch (err) {
      setError(err instanceof Error ? err.message : '财经日历加载失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const today = data?.start ?? ''

  const byDate = useMemo(() => {
    const map = new Map<string, CalendarDay>()
    for (const day of data?.days ?? []) map.set(day.date, day)
    return map
  }, [data])

  const activeDate = selected ?? today
  const activeDay = byDate.get(activeDate)
  const activeEvents: CalendarEvent[] = activeDay?.events ?? []

  const upcoming = useMemo(() => {
    if (!today) return []
    return Array.from({ length: 6 }, (_, i) => {
      const date = addDays(today, i + 1)
      return { date, day: byDate.get(date) ?? null }
    })
  }, [today, byDate])

  const pick = useCallback((date: string): void => {
    setSelected(date)
    detailRef.current?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }, [])

  return (
    <section className="mx-auto flex min-h-0 w-full max-w-[1000px] flex-1 flex-col px-6 max-[820px]:max-w-[720px] max-[640px]:px-3.5">
      <div
        className={cn(
          'flex shrink-0 items-end justify-between gap-4 border-b border-border pt-[22px] pb-3.5',
          'max-[820px]:flex-col max-[820px]:items-start max-[820px]:gap-3',
        )}
      >
        <div>
          <h2 className="text-[17px] font-semibold">财经日历</h2>
          <p className="mt-0.5 text-xs text-text-3">
            数据来源 {data?.source ?? '东方财富'}
            {data ? ` · 更新于 ${fmtTime(data.updated_at)}` : ''}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load(true)} disabled={loading}>
          刷新
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain pt-3.5 pb-7 [scrollbar-width:thin]">
        {error ? (
          <div className="py-14 text-center">
            <p className="text-[13px] leading-[1.7] text-destructive">{error}</p>
            <Button
              variant="outline"
              size="sm"
              className="mt-3.5"
              onClick={() => void load(true)}
            >
              重试
            </Button>
          </div>
        ) : !data ? (
          <p className="py-16 text-center text-[13px] text-text-3">加载中…</p>
        ) : (
          <>
            <div className="pb-1" ref={detailRef}>
              <div className="flex items-baseline gap-2 pb-3">
                <span className="text-[15px] font-semibold">
                  {activeDate === today ? '今天' : `${activeDate.slice(5)} ${weekdayOf(activeDate)}`}
                </span>
                <span className="text-xs text-text-3">
                  {activeDate === today ? `${activeDate.slice(5)} · ` : ''}
                  {activeEvents.length} 条
                </span>
              </div>

              {activeEvents.length > 0 ? (
                <div className="max-h-[44vh] overflow-y-auto overscroll-contain pr-1 [scrollbar-width:thin]">
                  <CalendarTimeline events={activeEvents} />
                </div>
              ) : (
                <p className="py-10 text-center text-[13px] text-text-3">这一天没有安排</p>
              )}
            </div>

            <div className="mt-[22px] border-t border-border pt-3.5">
              <div className="mb-1 text-xs text-text-3">接下来 6 天</div>
              {upcoming.map(({ date, day }) => (
                <button
                  key={date}
                  type="button"
                  className={cn(
                    'flex w-full items-baseline gap-3 border-b border-border py-2.5 text-left transition-colors last:border-b-0',
                    'hover:bg-[var(--hover)]',
                    selected === date && 'bg-[#f1f3f6]',
                  )}
                  onClick={() => pick(date)}
                >
                  <span className="w-[74px] shrink-0 text-[12.5px] font-medium tabular-nums text-foreground max-[640px]:w-[66px]">
                    {date.slice(5)} {weekdayOf(date)}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-xs text-text-2">{briefOf(day)}</span>
                  {day && day.count > 0 && (
                    <Badge className="shrink-0 bg-transparent px-0 text-[11.5px] tabular-nums">
                      +{day.count}
                    </Badge>
                  )}
                </button>
              ))}
            </div>
          </>
        )}
      </div>
    </section>
  )
}
