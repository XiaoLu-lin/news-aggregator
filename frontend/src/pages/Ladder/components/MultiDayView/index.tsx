import { ArrowUp } from 'lucide-react'
import { Fragment } from 'react'
import { BoardBadge } from '../BoardBadge'
import { useStockDrawer } from '../StockDrawerContext'
import { useStockHover } from '../StockHoverDetail'

interface Props {
  data: Lianban.RangeDetail
  selectedPlates: Set<string>
}

function StockChip({ stock, bannum }: { stock: Lianban.RangeStock; bannum: number }) {
  const { show, hide } = useStockHover()
  const { open } = useStockDrawer()
  return (
    <div
      onClick={() => open(stock.code, stock.name)}
      onMouseEnter={(event) =>
        show(
          {
            name: stock.name,
            code: stock.code,
            bannum,
            tag: stock.bantype,
            plate: stock.reason,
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
      className="group relative min-w-0 cursor-pointer rounded-[4px] bg-muted/50 px-1 py-0.5 leading-4"
      title={`${stock.name} ${stock.code} · ${stock.bantype} · 封单 ${stock.fund ?? '--'} · 成交额 ${stock.amount ?? '--'}`}
    >
      <div className="flex min-w-0 items-center gap-0.5">
        <span className="truncate text-[11px] font-medium">{stock.name}</span>
        {stock.isup && (
          <span
            className="shrink-0 text-[11px] font-bold text-destructive"
            title="次日继续晋级"
          >
            <ArrowUp className="size-3" aria-hidden="true" />
          </span>
        )}
        <span className="ml-auto shrink-0 text-[11px] text-text-3">
          {stock.bantype}
        </span>
      </div>
      <div className="truncate text-[11px] text-text-3">{stock.reason || '--'}</div>
    </div>
  )
}

/**
 * 多日矩阵：行 = 连板高度（高→低），列 = 交易日（新→旧）。
 *
 * 列宽用 minmax(0,1fr) 平分容器，不设 min-w-max；日期多时压缩每格而不是横向滚动，
 * 窄屏按交易日横向滚动。空格保留「—」，让晋级路径连得起来。
 */
export function MultiDayView({ data, selectedPlates }: Props) {
  return (
    <div className="w-full overflow-x-auto pb-2">
      <div
        className="grid w-full gap-0.5"
        style={{
          gridTemplateColumns: `46px repeat(${data.dates.length}, minmax(108px, 1fr))`,
        }}
      >
        <div />
        {data.dates.map((day) => (
          <div
            key={day}
            className="truncate rounded-[5px] bg-muted px-1 py-1 text-center text-[11px] font-medium tabular-nums"
            title={day}
          >
            {day.slice(5)}
          </div>
        ))}

        {data.rows.map((row) => (
          <Fragment key={row.height}>
            <BoardBadge bannum={row.height} compact />
            {data.dates.map((day) => {
              const stocks = (row.cells[day] ?? []).filter(
                (stock) =>
                  selectedPlates.size === 0 || selectedPlates.has(stock.reason),
              )
              return (
                <div
                  key={day}
                  className="min-h-[48px] space-y-0.5 rounded-[5px] border-y border-r border-border bg-card p-0.5"
                >
                  {stocks.length === 0 ? (
                    <span className="px-1 text-[11px] text-text-3">—</span>
                  ) : (
                    stocks.map((stock) => (
                      <StockChip
                        key={`${day}-${stock.code}`}
                        stock={stock}
                        bannum={row.height}
                      />
                    ))
                  )}
                </div>
              )
            })}
          </Fragment>
        ))}
      </div>
    </div>
  )
}
