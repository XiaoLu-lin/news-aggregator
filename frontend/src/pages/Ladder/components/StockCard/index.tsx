import { Badge } from '@/components'
import { cn } from '@/lib/utils'
import { formatMetric, plateChipClass, type PlateTone } from '../../lib/ladder'
import { useStockDrawer } from '../StockDrawerContext'
import { useStockHover } from '../StockHoverDetail'

interface Props {
  stock: Lianban.Stock
  bannum: number
  sortKey: Lianban.SortKey
  tone: PlateTone
  /** 炸板 / 失败股：灰卡片，不打乱排序位置 */
  eliminated: boolean
}

/** 单只股票卡片：左侧竖条留给「加红」，hover 只改上/右/下边框。 */
export function StockCard({ stock, bannum, sortKey, tone, eliminated }: Props) {
  const bar = eliminated
    ? 'bg-text-3'
    : bannum >= 3
      ? 'bg-[#fb934c]'
      : 'bg-[#4b90e0]'
  const isBoom = stock.status === '炸'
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
            market: stock.market,
            bannum,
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
        'group relative flex cursor-pointer h-[62px] flex-col justify-center rounded-[7px] border-y border-r border-border bg-card py-1.5 pr-2 pl-2.5',
        'transition-[transform,box-shadow,border-color] duration-300 ease-out',
        'hover:-translate-y-1 hover:z-10 hover:border-y-input hover:border-r-input',
        'hover:shadow-[0_6px_16px_-4px_rgba(0,0,0,0.2),0_2px_6px_rgba(0,0,0,0.06)]',
        eliminated && 'opacity-60',
      )}
    >
      <span
        aria-hidden="true"
        className={cn('absolute inset-y-2 left-0 w-[3px] rounded-r-full', bar)}
      />
      <div className="flex min-w-0 items-baseline justify-between gap-1">
        <span className="truncate text-[13px] font-medium" title={stock.name}>
          {stock.name}
        </span>
        <span className="shrink-0 text-[11px] tabular-nums text-text-3">
          {formatMetric(stock, sortKey)}
        </span>
      </div>
      <div className="mt-1 flex min-w-0 items-center gap-1 overflow-hidden">
        {stock.plate && (
          <Badge
            variant="outline"
            className={cn('min-w-0 truncate', plateChipClass(tone))}
            title={stock.plate}
          >
            {stock.plate}
          </Badge>
        )}
        {stock.tag && (
          <Badge
            variant="outline"
            className={cn(
              'border-transparent px-1',
              isBoom
                ? 'border-border text-text-3'
                : 'border-[#f6b8ae] text-[#e0442e] dark:border-[#5c2b25] dark:text-[#ff9c86]',
            )}
          >
            {stock.tag}
          </Badge>
        )}
        {eliminated && !isBoom && (
          <Badge variant="outline" className="border-border px-1 text-text-3">
            败
          </Badge>
        )}
      </div>
    </div>
  )
}
