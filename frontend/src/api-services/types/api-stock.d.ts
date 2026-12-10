/** 股票详情接口的响应类型（全局 namespace，无需 import）。 */
declare namespace Stock {
  interface KlineBar {
    date: string
    open: number
    close: number
    low: number
    high: number
    volume: number
  }

  interface ZtDtZb {
    zt: string[]
    dt: string[]
    zb: string[]
  }

  interface Weimai {
    today: Record<string, number>
    last: Record<string, number>
    mtime: string
  }

  interface CompareItem {
    code: string
    name: string
  }

  /** K 线 + 简介 + 涨跌停炸 + 尾盘 */
  interface StockDetail {
    code: string
    name: string
    base_describe: string
    base_business: string
    gn: string[]
    industry: string[]
    compare_type: string
    compare_list: CompareItem[]
    kline: KlineBar[]
    zt_dt_zb: ZtDtZb
    weimai: Weimai
  }

  interface NewsItem {
    title: string
    show_time: string
    media: string
    url: string
  }

  interface Announcement {
    pubdate: string
    title: string
    art_code: string
    url: string
  }

  interface Comment {
    createtime: string
    title: string
    article_id: string
    url: string
  }

  interface YidongItem {
    date: string
    expound: string
  }

  interface ConceptItem {
    code: string
    name: string
    count: number
    plate: string
    change: number | null
    float_mv: number | null
    price: number | null
  }

  interface ConceptData {
    concepts: string[]
    items: ConceptItem[]
  }

  interface ListResult<T> {
    items: T[]
  }
}
