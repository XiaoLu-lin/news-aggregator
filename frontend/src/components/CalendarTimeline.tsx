import { useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import type { CalendarEvent } from '../types'

interface Props {
  events: CalendarEvent[]
}

/**
 * 单日事件的时间轴。
 *
 * 左侧时间、中间竖线节点、右侧名称与类型；有正文的行可以点开看详情。
 * 「全天」用淡色显示，具体时刻用深色加粗，方便一眼扫出当天的时间骨架。
 *
 * 竖线和圆点靠绝对定位压在 padding 里，窄屏时整套左移（48px / 38px）。
 */
export function CalendarTimeline({ events }: Props) {
  const [openId, setOpenId] = useState<string | null>(null)

  return (
    <div className="relative pl-[58px] max-[640px]:pl-12">
      {/* 竖线：不到底，最后一条下面留白 */}
      <div
        className="absolute top-2 bottom-3.5 left-[46px] w-px bg-border max-[640px]:left-[38px]"
        aria-hidden="true"
      />

      {events.map((ev) => {
        const expandable = ev.content.length > 0
        const open = openId === ev.id
        return (
          <div
            key={ev.id}
            className={cn('group relative pb-4 last:pb-0', expandable && 'cursor-pointer')}
            onClick={() => expandable && setOpenId((prev) => (prev === ev.id ? null : ev.id))}
          >
            <span
              className={cn(
                'absolute top-px -left-[58px] w-10 text-right text-xs tabular-nums whitespace-nowrap',
                'max-[640px]:-left-12 max-[640px]:w-[34px]',
                ev.time === '全天' ? 'text-text-3' : 'font-medium text-foreground',
              )}
            >
              {ev.time}
            </span>

            <span
              className="absolute top-[3px] -left-[18px] size-[13px] rounded-full border-[1.5px] border-input bg-card max-[640px]:-left-4"
              aria-hidden="true"
            />

            <div className="min-w-0">
              <p className="text-[13.5px] leading-[1.55] text-foreground transition-colors group-hover:text-ring">
                {ev.name}
              </p>
              <div className="mt-1.25 flex items-center gap-1.75">
                <Badge>{ev.type}</Badge>
                {ev.city && <span className="text-[11.5px] text-text-3">{ev.city}</span>}
              </div>
              {ev.content && (
                <p
                  className={cn(
                    'mt-2 rounded-md bg-[var(--hover)] px-3 py-2.5 text-[12.5px] leading-[1.75] text-text-2',
                    !open && 'hidden',
                  )}
                >
                  {ev.content}
                </p>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
