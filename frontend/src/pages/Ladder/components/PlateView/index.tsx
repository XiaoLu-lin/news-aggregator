import { useMemo, useState } from 'react'
import { Download } from 'lucide-react'
import { Badge, Button } from '@/components'
import { cn } from '@/lib/utils'
import {
  buildPlateColumns,
  formatAmount,
  plateChipClass,
  plateCsv,
} from '../../lib/ladder'
import { useStockDrawer } from '../StockDrawerContext'
import { useStockHover } from '../StockHoverDetail'

interface Props {
  data: Lianban.LadderDetail
  selectedPlates: Set<string>
}

type SortBy = 'count' | 'amount'

/** 板块视图：列是题材，行是连板高度，顶部两行是涨停数与成交额汇总。 */
export function PlateView({ data, selectedPlates }: Props) {
  const [sortBy, setSortBy] = useState<SortBy>('count')
  const { show, hide } = useStockHover()
  const { open } = useStockDrawer()
  const columns = useMemo(() => buildPlateColumns(data.groups), [data])

  const visibleColumns = useMemo(() => {
    const filtered =
      selectedPlates.size === 0
        ? columns
        : columns.filter((column) => selectedPlates.has(column.name))
    return [...filtered].sort((a, b) =>
      sortBy === 'count' ? b.count - a.count : b.amount - a.amount,
    )
  }, [columns, selectedPlates, sortBy])

  const heights = useMemo(
    () =>
      [...new Set(data.groups.map((group) => group.bannum))]
        .sort((a, b) => b - a)
        .filter((height) =>
          columns.some((column) => (column.byHeight.get(height) ?? []).length > 0),
        ),
    [data, columns],
  )

  const exportCsv = (): void => {
    const csv = plateCsv(data, visibleColumns, heights)
    const blob = new Blob(['\ufeff', csv], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `连板天梯-板块-${data.date}.csv`
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div>
      <div className="mb-2 flex items-center justify-between gap-3 max-[640px]:flex-wrap">
        <div className="flex items-center gap-1.5">
          <span className="text-[12px] text-text-3">排序规则</span>
          {(
            [
              { key: 'count', label: '涨停数' },
              { key: 'amount', label: '成交额' },
            ] as const
          ).map((item) => (
            <Button
              key={item.key}
              type="button"
              variant="ghost"
              size="xs"
              aria-pressed={sortBy === item.key}
              onClick={() => setSortBy(item.key)}
              className={cn(
                'border',
                sortBy === item.key
                  ? 'border-[#f6b8ae] bg-[#fff0f3] text-[#e0442e] dark:border-[#5c2b25] dark:bg-[#3a1d22] dark:text-[#ff9c86]'
                  : 'border-transparent text-text-2 hover:text-foreground',
              )}
            >
              {item.label}
            </Button>
          ))}
        </div>
        <Button variant="outline" size="sm" onClick={exportCsv}>
          <Download className="size-3.5" aria-hidden="true" />
          导出 Excel
        </Button>
      </div>

      <div className="overflow-auto pb-2 [scrollbar-width:thin]">
        <table className="w-full min-w-[1200px] border-collapse text-[11px]">
          <thead>
            <tr>
              <th className="sticky left-0 z-10 min-w-[76px] border border-border bg-background px-2 py-1.5 text-left font-medium whitespace-nowrap text-text-3">
                题材 / 指标
              </th>
              {visibleColumns.map((column) => (
                <th
                  key={column.name}
                  className="min-w-[104px] border border-border px-1.5 py-1.5 text-center font-normal whitespace-nowrap"
                >
                  <Badge
                    variant="outline"
                    className={plateChipClass(column.tone)}
                    title={`${column.name} · 涨停数 ${column.count}`}
                  >
                    {column.name} {column.count}
                  </Badge>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <th className="sticky left-0 z-10 border border-border bg-background px-2 py-1.5 text-left font-medium text-text-3">
                涨停数
              </th>
              {visibleColumns.map((column) => (
                <td
                  key={column.name}
                  className="border border-border px-1.5 py-1.5 text-center font-medium tabular-nums text-destructive"
                >
                  {column.count}
                </td>
              ))}
            </tr>
            <tr>
              <th className="sticky left-0 z-10 border border-border bg-background px-2 py-1.5 text-left font-medium text-text-3">
                成交额
              </th>
              {visibleColumns.map((column) => (
                <td
                  key={column.name}
                  className="border border-border px-1.5 py-1.5 text-center tabular-nums text-destructive"
                >
                  {formatAmount(column.amount)}
                </td>
              ))}
            </tr>
            {heights.map((height) => (
              <tr key={height}>
                <th className="sticky left-0 z-10 border border-border bg-background px-2 py-1.5 text-left font-medium whitespace-nowrap text-foreground">
                  {height === 1 ? '首板' : `${height}板`}
                </th>
                {visibleColumns.map((column) => {
                  const stocks = column.byHeight.get(height) ?? []
                  return (
                    <td
                      key={column.name}
                      className="border border-border px-1.5 py-1 align-top"
                    >
                      <div className="flex flex-col gap-0.5">
                        {stocks.map((stock) => (
                          <div
                            key={stock.code}
                            onClick={() => open(stock.code, stock.name)}
                            onMouseEnter={(event) =>
                              show(
                                {
                                  name: stock.name,
                                  code: stock.code,
                                  market: stock.market,
                                  bannum: height,
                                  tag: stock.tag,
                                  plate: stock.plate,
                                  zf: stock.zf,
                                  ftime: stock.ftime,
                                  etime: stock.etime,
                                  fund: stock.fund,
                                  amount: stock.amount,
                                  realsz: stock.realsz,
                                  realhs: stock.realhs,
                                },
                                event.currentTarget,
                              )
                            }
                            onMouseLeave={hide}
                            className={cn(
                              'group relative flex w-full cursor-pointer items-center rounded-[5px] border border-border bg-card px-1.5 py-0.5 text-[11px] leading-4',
                              'hover:border-[#2f7fd1] hover:bg-[#eef5ff] dark:hover:bg-[#1b2b3d]',
                            )}
                          >
                            <span
                              className={cn(
                                'block w-full truncate text-center',
                                /^(30|68)/.test(stock.code)
                                  ? 'text-[#6d4fa8] dark:text-[#c4b5fd]'
                                  : 'text-foreground',
                              )}
                            >
                              {stock.name}
                            </span>
                            {stock.tag && (
                              <span
                                className={cn(
                                  'absolute -top-1 -right-1 rounded-[3px] px-1 text-[11px] leading-4 text-white',
                                  stock.tag === 'T字'
                                    ? 'bg-[#f08a22]'
                                    : 'bg-destructive',
                                )}
                              >
                                {stock.tag}
                              </span>
                            )}
                          </div>
                        ))}
                      </div>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
