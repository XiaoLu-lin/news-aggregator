import type {
  LadderSortKey,
  LianbanData,
  LianbanGroup,
  LianbanStock,
  RangeRow,
} from '@/types'

/** 板块热度前 5 名依次上色，其余灰描边——与源站的排序无关，按封板数算。 */
export type PlateTone = 'red' | 'orange' | 'pink' | 'purple' | 'gold' | 'muted'

const TONES: PlateTone[] = ['red', 'orange', 'pink', 'purple', 'gold']

export interface PlateRow {
  name: string
  count: number
  tone: PlateTone
}

/** 只统计封板成功的股票；淘汰股不计入热度。 */
export function buildPlateRows(groups: LianbanGroup[]): PlateRow[] {
  const counts = new Map<string, number>()
  for (const group of groups) {
    for (const stock of group.stocks) {
      if (stock.status !== '成' || !stock.plate) continue
      counts.set(stock.plate, (counts.get(stock.plate) ?? 0) + 1)
    }
  }
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1]) // 同数保持首次出现顺序，颜色不跳
    .map(([name, count], index) => ({
      name,
      count,
      tone: TONES[index] ?? 'muted',
    }))
}

export interface PlateColumn extends PlateRow {
  /** 板块内封板股票的成交额合计（元） */
  amount: number
  byHeight: Map<number, LianbanStock[]>
}

/** 板块视图的一列：该题材下各连板高度的股票，只统计封板成功的。 */
export function buildPlateColumns(groups: LianbanGroup[]): PlateColumn[] {
  const columns = new Map<string, PlateColumn>()
  for (const group of groups) {
    for (const stock of group.stocks) {
      if (stock.status !== '成' || !stock.plate) continue
      let column = columns.get(stock.plate)
      if (!column) {
        column = {
          name: stock.plate,
          count: 0,
          tone: 'muted',
          amount: 0,
          byHeight: new Map(),
        }
        columns.set(stock.plate, column)
      }
      column.count += 1
      column.amount += stock.amount ?? 0
      const bucket = column.byHeight.get(group.bannum) ?? []
      bucket.push(stock)
      column.byHeight.set(group.bannum, bucket)
    }
  }
  const ranked = [...columns.values()].sort((a, b) => b.count - a.count)
  ranked.forEach((column, index) => {
    column.tone = TONES[index] ?? 'muted'
  })
  return ranked
}

/** 板块矩阵的 CSV，带 BOM 让 Excel 正确识别中文。 */
export function plateCsv(
  data: LianbanData,
  columns: PlateColumn[],
  heights: number[],
): string {
  const cell = (text: string): string => `"${text.replaceAll('"', '""')}"`
  const lines: string[] = []
  lines.push(['题材 / 指标', ...columns.map((column) => cell(column.name))].join(','))
  lines.push(
    ['涨停数', ...columns.map((column) => String(column.count))].join(','),
  )
  lines.push(
    ['成交额', ...columns.map((column) => cell(formatAmount(column.amount)))].join(','),
  )
  for (const height of heights) {
    lines.push(
      [
        height === 1 ? '首板' : `${height}板`,
        ...columns.map((column) =>
          cell((column.byHeight.get(height) ?? []).map((stock) => stock.name).join('、')),
        ),
      ].join(','),
    )
  }
  lines.unshift(`"交易日",${cell(data.date)}`)
  return lines.join('\r\n')
}

/** 多日视图的板块热度：区间内所有封板股票都计入。 */
export function buildPlateRowsFromRange(rows: RangeRow[]): PlateRow[] {
  const counts = new Map<string, number>()
  for (const row of rows) {
    for (const stocks of Object.values(row.cells)) {
      for (const stock of stocks) {
        if (!stock.reason) continue
        counts.set(stock.reason, (counts.get(stock.reason) ?? 0) + 1)
      }
    }
  }
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1])
    .map(([name, count], index) => ({ name, count, tone: TONES[index] ?? 'muted' }))
}

/**
 * chip 配色照 components/ui/badge.tsx 的写法：显式给暗色变体，
 * 因为这些是板块语义色，不属于 shadcn 的通用 token。
 */
export function plateChipClass(tone: PlateTone): string {
  switch (tone) {
    case 'red':
      return 'border-transparent bg-[#fff0ec] text-[#e0442e] dark:bg-[#3a1d1a] dark:text-[#ff9c86]'
    case 'orange':
      return 'border-transparent bg-[#fff3e6] text-[#c46f14] dark:bg-[#3a2a16] dark:text-[#ffb963]'
    case 'pink':
      return 'border-transparent bg-[#ffedf3] text-[#d94a80] dark:bg-[#3a1c2a] dark:text-[#ff8fb8]'
    case 'purple':
      return 'border-transparent bg-[#f2effa] text-[#6d4fa8] dark:bg-[#2a2140] dark:text-[#c4b5fd]'
    case 'gold':
      return 'border-transparent bg-[#fbf4dd] text-[#a98416] dark:bg-[#373014] dark:text-[#e8cb70]'
    default:
      return 'border-border text-muted-foreground'
  }
}

export const SORT_ITEMS: { key: LadderSortKey; label: string }[] = [
  { key: 'zf', label: '涨幅' },
  { key: 'ftime', label: '首封' },
  { key: 'etime', label: '末封' },
  { key: 'fund', label: '封单' },
  { key: 'amount', label: '成交额' },
  { key: 'realsz', label: '实际流通' },
  { key: 'realhs', label: '实际换手' },
]

/** 时间类越早越靠前，数值类越大越靠前；空值一律沉底。 */
export function sortStocks(
  stocks: LianbanStock[],
  key: LadderSortKey,
): LianbanStock[] {
  const ascending = key === 'ftime' || key === 'etime'
  return [...stocks].sort((a, b) => {
    const av = a[key]
    const bv = b[key]
    if (av == null && bv == null) return a.code.localeCompare(b.code)
    if (av == null) return 1
    if (bv == null) return -1
    const diff =
      typeof av === 'string' && typeof bv === 'string'
        ? av.localeCompare(bv)
        : Number(av) - Number(bv)
    if (diff === 0) return a.code.localeCompare(b.code)
    return ascending ? diff : -diff
  })
}

/** 卡片右侧那格：跟随排序规则切换成对应指标，否则排序结果对用户不可见。 */
export function formatMetric(
  stock: LianbanStock,
  key: LadderSortKey,
): string {
  const value = stock[key]
  if (value == null) return '--'
  switch (key) {
    case 'zf': {
      const zf = Number(value)
      return `${zf > 0 ? '+' : ''}${zf.toFixed(2)}%`
    }
    case 'ftime':
    case 'etime':
      return String(value)
    case 'realhs':
      return `${Number(value).toFixed(2)}%`
    default:
      return formatAmount(Number(value))
  }
}

/** 元 → 亿 / 万；保留一位小数（过万后整数太粗）。 */
export function formatAmount(n: number | null): string {
  if (n == null) return '--'
  if (n >= 1e8) return `${(n / 1e8).toFixed(1)}亿`
  if (n >= 1e4) return `${(n / 1e4).toFixed(0)}万`
  return String(n)
}
