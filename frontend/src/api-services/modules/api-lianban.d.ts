/** 连板天梯接口的响应类型（全局 namespace，无需 import）。 */
declare namespace Lianban {
  type LianbanStatus = '成' | '炸' | '败'

  interface Stock {
    code: string
    name: string
    market: string
    status: LianbanStatus
    zf: number | null
    open: number | null
    high: number | null
    low: number | null
    close: number | null
    pre_close: number | null
    ftime: string | null
    etime: string | null
    fund: number | null
    amount: number | null
    realsz: number | null
    realhs: number | null
    plate: string
    tag: string
  }

  interface Group {
    bannum: number
    title: string
    total: number
    jinji: number
    probaby: number
    stocks: Stock[]
  }

  interface Stats {
    sealed: number
    broken: number
    failed: number
    board_max: number
  }

  interface LadderDetail {
    date: string
    prev_date: string | null
    next_date: string | null
    source: string
    updated_at: number
    stats: Stats
    groups: Group[]
  }

  interface RangeStock {
    code: string
    name: string
    zf: number | null
    open: number | null
    high: number | null
    low: number | null
    close: number | null
    pre_close: number | null
    fund: number | null
    lianban: number
    reason: string
    ftime: string | null
    etime: string | null
    realsz: number | null
    realhs: number | null
    amount: number | null
    isup: boolean
    bantype: string
    showHeightTag: boolean
  }

  interface RangeRow {
    height: number
    cells: Record<string, RangeStock[]>
  }

  interface RangeDetail {
    start: string
    end: string
    dates: string[]
    max_height: number
    rows: RangeRow[]
  }

  interface KlinePoint {
    date: string
    open: number | null
    close: number | null
    high: number | null
    low: number | null
    volume: number | null
  }

  interface KlineStock {
    code: string
    date: string
    open: number | null
    high: number | null
    low: number | null
    close: number | null
    pre_close: number | null
    ulimit: number | null
    dlimit: number | null
    amount: number | null
    fund: number | null
    kline: KlinePoint[]
  }

  interface KlineDetail {
    codes: string[]
    items: KlineStock[]
  }
}
