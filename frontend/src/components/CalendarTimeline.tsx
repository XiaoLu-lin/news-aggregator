import { useState } from 'react'
import type { CalendarEvent } from '../types'

interface Props {
  events: CalendarEvent[]
}

/**
 * 单日事件的时间轴。
 *
 * 左侧时间、中间节点、右侧名称与类型；有正文的行可以点开看详情。
 * 「全天」用淡色显示，具体时刻用深色加粗，方便一眼扫出当天的时间骨架。
 */
export function CalendarTimeline({ events }: Props) {
  const [openId, setOpenId] = useState<string | null>(null)

  return (
    <div className="tl">
      {events.map((ev) => {
        const expandable = ev.content.length > 0
        const open = openId === ev.id
        return (
          <div
            key={ev.id}
            className={`tl-item${expandable ? ' expandable' : ''}${open ? ' open' : ''}`}
            onClick={() => expandable && setOpenId((prev) => (prev === ev.id ? null : ev.id))}
          >
            <span className={`tl-time${ev.time === '全天' ? '' : ' at'}`}>{ev.time}</span>
            <span className="tl-dot" aria-hidden="true" />
            <div className="tl-body">
              <p className="tl-name">{ev.name}</p>
              <div className="tl-tags">
                <span className="tl-type">{ev.type}</span>
                {ev.city && <span className="tl-city">{ev.city}</span>}
              </div>
              {ev.content && <p className="tl-content">{ev.content}</p>}
            </div>
          </div>
        )
      })}
    </div>
  )
}
