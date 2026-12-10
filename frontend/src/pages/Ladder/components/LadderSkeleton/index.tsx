import { Skeleton } from '@/components'
import { cn } from '@/lib/utils'

/** 单日梯队骨架：左侧连板徽标 + 右侧卡片网格，行数与列数对齐真实布局。 */
export function LadderSkeleton() {
  const rows = [
    { height: '5', cards: 1 },
    { height: '4', cards: 2 },
    { height: '3', cards: 4 },
    { height: '2', cards: 8 },
    { height: '1', cards: 8 },
  ]
  return (
    <div className="w-full pb-2">
      {rows.map((row, index) => (
        <div key={row.height} className="flex gap-2 py-1.5">
          <Skeleton
            className={cn(
              'flex w-[58px] shrink-0 flex-col items-center justify-center gap-1 rounded-[7px] py-2',
              index < 3 && 'bg-[#fff0e6] dark:bg-[#3a2a1c]',
            )}
          >
            <Skeleton className="h-5 w-5 bg-black/10 dark:bg-white/10" />
            <Skeleton className="h-2 w-6 bg-black/10 dark:bg-white/10" />
          </Skeleton>
          <ul
            className={cn(
              'grid min-w-0 flex-1 grid-cols-[repeat(8,minmax(0,1fr))] gap-1.5',
              'max-[1200px]:grid-cols-[repeat(6,minmax(0,1fr))]',
              'max-[900px]:grid-cols-4 max-[640px]:grid-cols-2',
            )}
          >
            {Array.from({ length: row.cards }, (_, i) => (
              <li key={i} className="min-w-0">
                <div className="flex h-[62px] flex-col justify-center gap-2 rounded-[7px] border-y border-r border-border bg-card py-1.5 pr-2 pl-2.5">
                  <Skeleton className="h-3 w-3/4" />
                  <div className="flex gap-1">
                    <Skeleton className="h-3 w-10" />
                    <Skeleton className="h-3 w-6" />
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  )
}
