/** 财经日历查询区间。 */
export type CalendarRange = 'today' | 'week'

/** 一条「将发生」的日历事件，独立于 NewsItem，不进快讯流。 */
export interface CalendarEvent {
  id: string
  date: string
  /** "全天" 或 "HH:MM"；源站 00:00 表示未给具体时刻 */
  time: string
  name: string
  type: string
  content: string
  city: string
}

export interface CalendarDay {
  date: string
  weekday: string
  count: number
  events: CalendarEvent[]
}

export interface CalendarData {
  range: CalendarRange
  start: string
  end: string
  source: string
  updated_at: number
  count: number
  days: CalendarDay[]
}
