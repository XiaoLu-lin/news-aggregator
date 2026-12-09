import type { LadderSortKey, LianbanGroup } from '@/types'
import { cn } from '@/lib/utils'
import { sortStocks, type PlateTone } from '../../lib/ladder'
import { BoardBadge } from '../BoardBadge'
import { StockCard } from '../StockCard'

interface Props {
  group: LianbanGroup
  sortKey: LadderSortKey
  showEliminated: boolean
  tones: Map<string, PlateTone>
}

/** 一个梯队一行：左侧徽标高随卡片行数拉伸，右侧固定 8 列网格自动换行。 */
export function LadderRow({ group, sortKey, showEliminated, tones }: Props) {
  const stocks = sortStocks(group.stocks, sortKey).filter(
    (stock) => showEliminated || stock.status === '成',
  )
  if (stocks.length === 0) return null

  return (
    <div className="flex gap-2 py-1.5">
      <BoardBadge bannum={group.bannum} />
      <ul
        className={cn(
          'grid min-w-0 flex-1 grid-cols-[repeat(8,minmax(0,1fr))] gap-1.5',
          'max-[1200px]:grid-cols-[repeat(6,minmax(0,1fr))]',
          'max-[900px]:grid-cols-4 max-[640px]:grid-cols-2',
        )}
      >
        {stocks.map((stock) => (
          <li key={`${group.bannum}-${stock.code}`} className="min-w-0">
            <StockCard
              stock={stock}
              bannum={group.bannum}
              sortKey={sortKey}
              tone={tones.get(stock.plate) ?? 'muted'}
              eliminated={stock.status !== '成'}
            />
          </li>
        ))}
      </ul>
    </div>
  )
}
