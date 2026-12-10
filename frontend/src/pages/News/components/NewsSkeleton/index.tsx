import { Skeleton } from '@/components'

interface Props {
  /** 首屏多张；触底加载时只出 2 张，避免页面突然变长 */
  count?: number
}

/** 快讯卡片骨架：仿 NewsCard 的头部 / 标题 / 正文两行 / 底部标签。 */
export function NewsSkeleton({ count = 5 }: Props) {
  return (
    <ul className="flex flex-col gap-2.5" aria-busy="true">
      {Array.from({ length: count }, (_, i) => (
        <li
          key={i}
          className="rounded-[12px] border border-border bg-card px-4 py-3.5"
        >
          <div className="flex items-center gap-2">
            <Skeleton className="h-3 w-16" />
            <Skeleton className="h-3 w-20" />
            <Skeleton className="h-3 w-12" />
          </div>
          <Skeleton className="mt-2.5 h-4 w-3/5" />
          <div className="mt-2 space-y-1.5">
            <Skeleton className="h-3 w-full" />
            <Skeleton className="h-3 w-4/5" />
          </div>
          <div className="mt-2.5 flex gap-1.5">
            <Skeleton className="h-4 w-10" />
            <Skeleton className="h-4 w-14" />
          </div>
        </li>
      ))}
    </ul>
  )
}
