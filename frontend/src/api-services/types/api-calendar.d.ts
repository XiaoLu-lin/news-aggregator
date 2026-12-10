/** 财经日历接口的响应类型（全局 namespace，无需 import）。 */
declare namespace Calendar {
  type Range = 'today' | 'week'

  /** 一条「将发生」的日历事件 */
  interface EventItem {
    id: string
    date: string
    /** "全天" 或 "HH:MM"；源站 00:00 表示未给具体时刻 */
    time: string
    name: string
    type: string
    content: string
    city: string
  }

  interface DayItem {
    date: string
    weekday: string
    count: number
    events: EventItem[]
  }

  /** 日历清单 */
  interface CalendarDetail {
    range: Range
    start: string
    end: string
    source: string
    updated_at: number
    count: number
    days: DayItem[]
  }
}
