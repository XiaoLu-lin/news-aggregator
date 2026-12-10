import { Skeleton } from '@/components'

/** 日历手风琴骨架：仿 7 天折叠行，展开的第一天带时间轴占位。 */
export function CalendarSkeleton() {
  return (
    <div className="pt-1">
      {Array.from({ length: 7 }, (_, day) => (
        <div key={day} className="border-b border-border py-3">
          <div className="flex items-center gap-3">
            <Skeleton className="h-4 w-[68px] shrink-0" />
            <Skeleton className="h-3 flex-1" />
            <Skeleton className="size-3.5 shrink-0" />
          </div>
          {day === 0 && (
            <div className="mt-4 space-y-4 pl-[58px] max-[640px]:pl-12">
              {Array.from({ length: 4 }, (_, i) => (
                <div key={i} className="flex items-start gap-3">
                  <Skeleton className="h-3 w-10 shrink-0" />
                  <div className="flex-1 space-y-1.5">
                    <Skeleton className="h-3.5 w-2/5" />
                    <Skeleton className="h-3 w-16" />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  )
}
