/** 财经日历接口的响应类型（全局 namespace，无需 import）。 */
declare namespace Calendar {
  interface EventItem {
    id: string
    date: string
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
    range: string
    start: string
    end: string
    source: string
    updated_at: number
    count: number
    days: DayItem[]
  }
}
