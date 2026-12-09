import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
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
 * 点下面任一行，上半就切到那天。一屏同时覆盖「今天几点有什么」和「本周还有哪些大事」，
 * 不用在「今日 / 本周」之间来回切换。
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
    <section className="cal-view">
      <div className="cal-head">
        <div className="cal-title">
          <h2>财经日历</h2>
          <p>
            数据来源 {data?.source ?? '东方财富'}
            {data ? ` · 更新于 ${fmtTime(data.updated_at)}` : ''}
          </p>
        </div>
        <div className="cal-tools">
          <button
            className="cal-refresh"
            type="button"
            onClick={() => void load(true)}
            disabled={loading}
          >
            刷新
          </button>
        </div>
      </div>

      <div className="cal-scroll">
        {error ? (
          <div className="cal-error">
            <p>{error}</p>
            <button type="button" onClick={() => void load(true)}>
              重试
            </button>
          </div>
        ) : !data ? (
          <p className="empty">加载中…</p>
        ) : (
          <>
            <div className="cal-detail" ref={detailRef}>
              <div className="cal-detail-head">
                <span className="cal-detail-title">
                  {activeDate === today ? '今天' : `${activeDate.slice(5)} ${weekdayOf(activeDate)}`}
                </span>
                <span className="cal-detail-meta">
                  {activeDate === today ? `${activeDate.slice(5)} · ` : ''}
                  {activeEvents.length} 条
                </span>
              </div>

              {activeEvents.length > 0 ? (
                <div className="cal-detail-body">
                  <CalendarTimeline events={activeEvents} />
                </div>
              ) : (
                <p className="empty">这一天没有安排</p>
              )}
            </div>

            <div className="cal-upcoming">
              <div className="cal-upcoming-head">接下来 6 天</div>
              {upcoming.map(({ date, day }) => (
                <button
                  key={date}
                  type="button"
                  className={`cal-day-row${selected === date ? ' on' : ''}`}
                  onClick={() => pick(date)}
                >
                  <span className="cal-row-date">
                    {date.slice(5)} {weekdayOf(date)}
                  </span>
                  <span className="cal-row-events">{briefOf(day)}</span>
                  {day && day.count > 0 && <span className="cal-row-count">+{day.count}</span>}
                </button>
              ))}
            </div>
          </>
        )}
      </div>
    </section>
  )
}
