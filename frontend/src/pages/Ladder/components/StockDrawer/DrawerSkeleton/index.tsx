import { Skeleton } from '@/components'

/** 抽屉首屏骨架：按真实布局描绘简介 / K 线 / Tab 轮廓，切到数据时外壳不跳版。 */

/** 简介：标题 + 5 行「label + 内容」，内容长短交错模拟真实文字。 */
function ProfileSkeleton() {
  const widths = ['w-[88%]', 'w-[72%]', 'w-[90%]', 'w-[64%]', 'w-[80%]']
  return (
    <div className="px-3 py-2.5">
      <div className="mb-2 flex items-center gap-2">
        <span className="h-3.5 w-[3px] rounded-[2px] bg-destructive/70" />
        <Skeleton className="h-3.5 w-10" />
      </div>
      <div className="text-[12px]">
        {widths.map((width, i) => (
          <div key={i} className="flex gap-3 border-b border-border py-1.5 last:border-b-0">
            <Skeleton className="h-3.5 w-[54px] shrink-0" />
            <Skeleton className={`h-3.5 ${width}`} />
          </div>
        ))}
      </div>
    </div>
  )
}

/** K 线：标题 + 网格线 + 高低错落的蜡烛竖条 + 底部时间轴。 */
function KlineSkeleton() {
  // 固定高度序列，形状稳定不随渲染抖动
  const bars = [40, 55, 48, 62, 38, 70, 58, 66, 44, 52, 74, 60, 50, 68, 42, 56, 64, 46, 72, 54, 60, 38, 66, 50]
  return (
    <div className="px-2 py-2">
      <div className="mb-1.5 flex items-center gap-2 pl-2">
        <span className="h-3.5 w-[3px] rounded-[2px] bg-destructive/70" />
        <Skeleton className="h-3.5 w-8" />
      </div>
      <div className="relative h-[220px] border-b border-l border-border pl-1">
        {[25, 50, 75].map((top) => (
          <div
            key={top}
            className="absolute left-0 right-0 border-t border-dashed border-border"
            style={{ top: `${top}%` }}
          />
        ))}
        <div className="flex h-full items-end gap-[3px] pr-2">
          {bars.map((height, i) => (
            <Skeleton key={i} className="min-w-0 flex-1 rounded-[1px]" style={{ height: `${height}%` }} />
          ))}
        </div>
      </div>
      <div className="mt-1.5 flex justify-between">
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-2 w-10" />
        ))}
      </div>
    </div>
  )
}

/** 下半区：6 个 Tab 头 + 概念表表头与数据行。 */
function TabsSkeleton() {
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 border-b border-border">
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="flex-1 px-2 py-2.5">
            <Skeleton className="mx-auto h-3 w-10" />
          </div>
        ))}
      </div>
      <div className="flex min-h-0 flex-1 flex-col px-4 pt-3">
        <div className="mb-2.5 flex shrink-0 flex-wrap items-center gap-1.5">
          <Skeleton className="h-6 w-[94px]" />
          <Skeleton className="ml-1 h-3 w-12" />
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-5 w-14" />
          ))}
        </div>
        <div className="flex gap-2 border-b border-border py-1.5">
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-3 flex-1" />
          ))}
        </div>
        {Array.from({ length: 7 }, (_, row) => (
          <div key={row} className="flex gap-2 border-b border-border py-2">
            {Array.from({ length: 6 }, (_, i) => (
              <Skeleton key={i} className="h-3.5 flex-1" />
            ))}
          </div>
        ))}
      </div>
    </div>
  )
}

export function DrawerSkeleton() {
  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
      <div className="grid shrink-0 grid-cols-2 gap-3 border-b border-border px-3 py-2.5 [@media(min-height:960px)]:grid-cols-1">
        <div className="rounded-[9px] border border-border [@media(min-height:960px)]:order-2">
          <ProfileSkeleton />
        </div>
        <div className="rounded-[9px] border border-border [@media(min-height:960px)]:order-1">
          <KlineSkeleton />
        </div>
      </div>
      <TabsSkeleton />
    </div>
  )
}
