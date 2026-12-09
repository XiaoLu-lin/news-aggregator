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
