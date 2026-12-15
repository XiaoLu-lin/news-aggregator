import { usePreference } from '@/hooks/usePreference'
import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components'
import { Button, EmptyState } from '@/components'
import { CalendarSkeleton, CalendarTimeline } from './components'
import { PAGE_WIDTH } from '@/lib/layout'
import { cn } from '@/lib/utils'
import { fetchCalendar } from '@/api-services/modules/calendar'
import { fmtTime } from '@/utils/format'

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

/** 折叠状态下的一行摘要：前两条够用，再多就挤了。 */
function briefOf(day: Calendar.DayItem | null): string {
  if (!day || day.events.length === 0) return '暂无安排'
  return day.events
    .slice(0, 2)
    .map((e) => `${e.time} ${e.name}`)
    .join(' · ')
}

/**
 * 财经日历页：7 天手风琴。
 *
 * 每天一行，点开就在该行下方展开当天时间轴，默认展开今天。
 * 之前是「上半详情 + 下半列表」的两段式，点下面的行要跳回上面看详情，
 * 视线来回跳，交互绕；就地展开更符合直觉。
 *
 * 只请求一次 range=week（今天起 7 天），用返回的 start 当「今天」，
 * 其余日期在前端推导——没有事件的日期也要列出来，否则分不清「真没有」还是「没加载」。
 */
export function CalendarPage() {
  const [data, setData] = useState<Calendar.CalendarDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (refresh = false): Promise<void> => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchCalendar.fetch({ range: 'week', refresh })
      setData(res.data.data as Calendar.CalendarDetail)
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
  const [opened, setOpened] = usePreference('calendarDay', 'today')

  const byDate = useMemo(() => {
    const map = new Map<string, Calendar.DayItem>()
    for (const day of data?.days ?? []) map.set(day.date, day)
    return map
  }, [data])

  /** 今天起 7 天（含没有事件的日期）。 */
  const dates = useMemo(() => {
    if (!today) return []
    return Array.from({ length: 7 }, (_, i) => addDays(today, i))
  }, [today])

  return (
    <section className={cn('flex min-h-0 flex-1 flex-col', PAGE_WIDTH)}>
      <div
        className={cn(
          'flex shrink-0 items-end justify-between gap-4 border-b border-border pt-[22px] pb-3.5',
          'max-[820px]:flex-col max-[820px]:items-start max-[820px]:gap-3',
        )}
      >
        <div>
          <h2 className="text-lg font-semibold">财经日历</h2>
          <p className="mt-0.5 text-xs text-text-3">
            数据来源 {data?.source ?? '东方财富'}
            {data ? ` · 更新于 ${fmtTime(data.updated_at)}` : ''}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load(true)} disabled={loading}>
          刷新
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain pt-1 pb-7 [scrollbar-width:thin]">
        {error ? (
          <EmptyState
            tone="danger"
            text={error}
            className="py-14"
            action={
              <Button variant="outline" size="sm" onClick={() => void load(true)}>
                重试
              </Button>
            }
          />
        ) : !data ? (
          <CalendarSkeleton />
        ) : (
          <Accordion type="single" collapsible value={opened === '' || dates.includes(opened) ? opened : today} onValueChange={setOpened}>
            {dates.map((date) => {
              const day = byDate.get(date)
              const isToday = date === today
              const count = day?.events.length ?? 0
              return (
                <AccordionItem key={date} value={date}>
                  <AccordionTrigger>
                    <span className="w-[76px] shrink-0 text-[13px] font-medium tabular-nums text-foreground max-[640px]:w-[68px]">
                      {isToday ? '今天' : `${date.slice(5)} ${weekdayOf(date)}`}
                    </span>
                    <span className="min-w-0 flex-1 truncate text-xs text-text-2">
                      {isToday
                        ? `${date.slice(5)} ${weekdayOf(date)} · ${count} 条`
                        : briefOf(day ?? null)}
                    </span>
                    {!isToday && count > 0 && (
                      <span className="shrink-0 text-xs tabular-nums text-text-3">
                        +{count}
                      </span>
                    )}
                  </AccordionTrigger>

                  <AccordionContent>
                    {day && count > 0 ? (
                      <CalendarTimeline events={day.events} />
                    ) : (
                      <EmptyState text="这一天没有安排" className="py-8" />
                    )}
                  </AccordionContent>
                </AccordionItem>
              )
            })}
          </Accordion>
        )}
      </div>
    </section>
  )
}
