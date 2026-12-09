/** 聚合快讯与数据源接口的响应类型（全局 namespace，无需 import）。 */
declare namespace News {
  /** 一条快讯 */
  interface Item {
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
    stocks: { name: string; code: string; change: number }[]
    verified: number
  }

  /** 分页快讯（游标分页） */
  interface PageDetail {
    items: Item[]
    count: number
    has_more: boolean
    next: string | null
  }

  /** 数据源配置 */
  interface SourceItem {
    key: string
    type: string
    name: string
    enabled: boolean
    visible: boolean
    interval: number
    sort: number
    builtin: boolean
    url: string | null
    status: 'ok' | 'error' | 'idle' | 'paused'
    last_ok: number
    last_error: string | null
    fail_count: number
    fetched: number
    running: boolean
  }

  /** 数据源列表 */
  interface SourcesDetail {
    items: SourceItem[]
    types: string[]
    subscribers: number
  }

  /** RSS 试抓结果 */
  interface RssPreviewDetail {
    ok: boolean
    count?: number
    error?: string
    items: { title: string; ctime: number; url: string | null }[]
  }
}
