import { Skeleton } from '@/components'

/** 列表加载占位：表头 + 若干行，列结构与真实表格一致，切到数据时不跳版。 */
export function ListViewSkeleton() {
  return (
    <div className="overflow-hidden pb-2">
      <div className="flex gap-2 border-b border-border px-2 py-2">
        {Array.from({ length: 13 }, (_, i) => (
          <Skeleton key={i} className="h-3 flex-1" />
        ))}
      </div>
      {Array.from({ length: 8 }, (_, row) => (
        <div key={row}>
          {row % 3 === 0 && (
            <div className="bg-[#fff1f0] px-2 py-1 dark:bg-[#331f1f]">
              <Skeleton className="h-4 w-16" />
            </div>
          )}
          <div className="flex items-center gap-2 border-b border-border px-2 py-2">
            {Array.from({ length: 13 }, (_, i) => (
              <Skeleton key={i} className="h-4 flex-1" />
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}
