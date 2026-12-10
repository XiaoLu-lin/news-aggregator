import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

export interface TooltipRow {
  label: string
  value: string
  /** 数值色调：涨红跌绿，走项目 token */
  tone?: 'up' | 'down'
  /** 标签前的颜色圆点（多序列图例用） */
  dot?: string
}

interface Props {
  /** 鼠标在图表容器内的坐标 */
  x: number
  y: number
  /** 图表容器宽高，用于边缘翻转 */
  containerWidth: number
  containerHeight?: number
  title: ReactNode
  badge?: string
  rows: TooltipRow[]
  className?: string
}

/** 图表通用悬浮卡片：跟随光标，靠右自动翻转，不遮挡数据。 */
export function ChartTooltip({
  x,
  y,
  containerWidth,
  containerHeight,
  title,
  badge,
  rows,
  className,
}: Props) {
  const width = 200
  // 高度按内容估算：header 一行 + 每行 20px + 上下 padding
  const height = 46 + rows.length * 20
  // 右侧空间不足时翻到光标左边
  const left = x + width + 24 > containerWidth ? Math.max(4, x - width - 12) : x + 12
  // 下方放不下时翻到光标上方，避免卡片溢出图表底部
  const top =
    containerHeight != null && y + height + 12 > containerHeight
      ? Math.max(4, y - height - 12)
      : Math.max(4, y - 20)

  return (
    <div
      data-slot="chart-tooltip"
      className={cn(
        'pointer-events-none absolute z-10 rounded-[7px] border border-border bg-popover p-2.5 text-[11px] leading-5 text-popover-foreground shadow-lg',
        className,
      )}
      style={{ left, top, width }}
    >
      <div className="mb-1 flex items-center justify-between gap-2 border-b border-border pb-1">
        <span className="min-w-0 truncate tabular-nums">{title}</span>
        {badge && (
          <span className="shrink-0 rounded bg-muted px-1 text-[10px] text-text-3">
            {badge}
          </span>
        )}
      </div>
      {rows.map((row) => (
        <div key={row.label} className="flex items-center justify-between gap-2">
          <span className="flex min-w-0 items-center gap-1">
            {row.dot && (
              <span
                className="size-1.5 shrink-0 rounded-full"
                style={{ backgroundColor: row.dot }}
              />
            )}
            <span className="truncate">{row.label}</span>
          </span>
          <span
            className={cn(
              'shrink-0 tabular-nums',
              row.tone === 'up' && 'font-medium text-destructive',
              row.tone === 'down' && 'font-medium text-[#1a9c6b]',
            )}
          >
            {row.value}
          </span>
        </div>
      ))}
    </div>
  )
}
