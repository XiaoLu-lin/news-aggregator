import { Skeleton } from '@/components'

/** 抽屉 Tab 加载占位。只在首次无数据时渲染，切回已有数据不闪。 */

/** 列表型：异动 / 资讯 / 公告 / 讨论 —— 一行日期 + 两行正文。 */
export function ListSkeleton({ rows = 8 }: { rows?: number }) {
  return (
    <ul className="min-h-0 flex-1 overflow-hidden px-4 py-2 pb-6">
      {Array.from({ length: rows }, (_, i) => (
        <li key={i} className="border-b border-border py-2">
          <Skeleton className="h-2.5 w-24" />
          <Skeleton className="mt-2 h-3.5 w-full" />
          <Skeleton className="mt-1.5 h-3.5 w-4/5" />
        </li>
      ))}
    </ul>
  )
}

/** 概念表型：筛选行 + 表头 + 数据行，结构与真实表格对齐，切到数据不跳版。 */
export function ConceptSkeleton({ chips = 6 }: { chips?: number }) {
  return (
    <div className="flex min-h-0 flex-1 flex-col px-4 pt-3">
      <div className="mb-2.5 flex shrink-0 flex-wrap items-center gap-1.5">
        <Skeleton className="h-6 w-[94px]" />
        <Skeleton className="ml-1 h-3 w-12" />
        {Array.from({ length: chips }, (_, i) => (
          <Skeleton key={i} className="h-5 w-14" />
        ))}
      </div>
      <div className="min-h-0 flex-1 overflow-hidden">
        <div className="flex gap-2 border-b border-border py-1.5">
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-3 flex-1" />
          ))}
        </div>
        {Array.from({ length: 12 }, (_, row) => (
          <div key={row} className="flex gap-2 border-b border-border py-1.5">
            {Array.from({ length: 6 }, (_, i) => (
              <Skeleton key={i} className="h-3.5 flex-1" />
            ))}
          </div>
        ))}
      </div>
    </div>
  )
}
