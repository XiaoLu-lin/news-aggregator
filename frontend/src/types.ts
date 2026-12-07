/** 快讯关联的个股及其当日涨跌幅。 */
export interface NewsStock {
  name: string
  code: string
  change: number
}

export interface NewsItem {
  id: string
  source: string
  source_name: string
  title: string
  content: string
  ctime: number
  important: boolean
  tags: string[]
  reading: number
  url: string | null
  stocks: NewsStock[]
  verified: number
}

/** 一页快讯，配合游标做无限滚动。 */
export interface NewsPage {
  items: NewsItem[]
  count: number
  has_more: boolean
  /** 下一页游标，形如 "1796608775:gelonghui:2797240"；没有下一页时为 null */
  next: string | null
}

/** 后端 sources 表公开出来的形状。 */
export interface SourceInfo {
  key: string
  type: string
  name: string
  /** 是否参与采集（后端真的去抓） */
  enabled: boolean
  /** 是否参与显示（前端列表里出现） */
  visible: boolean
  interval: number
  sort: number
  /** 内置源不可删除 */
  builtin: boolean
  url: string | null
  status: 'ok' | 'error' | 'idle' | 'paused'
  last_ok: number
  last_error: string | null
  fail_count: number
  fetched: number
  running: boolean
}

/** 订阅源试抓结果。 */
export interface RssPreview {
  ok: boolean
  count?: number
  error?: string
  items: { title: string; ctime: number; url: string | null }[]
}

export type ConnStatus = 'connecting' | 'live' | 'error'

export interface Stats {
  total: number
  important: number
}

/** 顶部两个视图。快讯是「已发生」，日历是「将发生」，数据互不掺。 */
export type View = 'news' | 'calendar'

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
