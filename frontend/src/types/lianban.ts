/** 连板天梯：单源快照，按交易日切换。与快讯流、财经日历互不混用。 */

export type LianbanStatus = '成' | '炸' | '败'

/** 排序规则；时间类升序，数值类降序，空值一律排末尾。 */
export type LadderSortKey =
  | 'zf'
  | 'ftime'
  | 'etime'
  | 'fund'
  | 'amount'
  | 'realsz'
  | 'realhs'

export interface LianbanStock {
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
  /** HH:MM:SS，源站没有时为 null */
  ftime: string | null
  etime: string | null
  /** 封单额（元） */
  fund: number | null
  /** 成交额（元） */
  amount: number | null
  /** 实际流通市值（元） */
  realsz: number | null
  /** 实际换手率（%） */
  realhs: number | null
  plate: string
  /** 一字 / T字 / 炸 */
  tag: string
}

export interface LianbanGroup {
  bannum: number
  title: string
  /** 该梯队触板总数 */
  total: number
  /** 封板成功数 */
  jinji: number
  /** 晋级率，成 ÷ 总数（百分数整数） */
  probaby: number
  stocks: LianbanStock[]
}

export interface LianbanStats {
  sealed: number
  broken: number
  failed: number
  board_max: number
}

export interface LianbanData {
  date: string
  prev_date: string | null
  next_date: string | null
  source: string
  updated_at: number
  stats: LianbanStats
  groups: LianbanGroup[]
}

/** 多日矩阵中的一只股票（源站只给封板成功的）。 */
export interface RangeStock {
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
  /** 题材/板块 */
  reason: string
  ftime: string | null
  etime: string | null
  realsz: number | null
  realhs: number | null
  amount: number | null
  /** 次日是否继续晋级 */
  isup: boolean
  /** 硬板 / 回封 / 长腿 / 分歧 / 一字 / T字 */
  bantype: string
  showHeightTag: boolean
}

export interface RangeRow {
  height: number
  /** key 为 YYYY-MM-DD，value 为该日达到该高度的股票 */
  cells: Record<string, RangeStock[]>
}

export interface LadderRange {
  start: string
  end: string
  dates: string[]
  max_height: number
  rows: RangeRow[]
}

/** his_kline 的顺序是 date / open / close / high / low / volume(手)。 */
export interface KlinePoint {
  date: string
  open: number | null
  close: number | null
  high: number | null
  low: number | null
  volume: number | null
}

export interface KlineStock {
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

export interface LadderKline {
  codes: string[]
  items: KlineStock[]
}
