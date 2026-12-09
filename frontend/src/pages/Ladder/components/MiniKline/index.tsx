import type { KlinePoint } from '@/types'
import { cn } from '@/lib/utils'

interface Props {
  points: KlinePoint[]
  className?: string
}

const W = 120
const H = 44

/**
 * 近 20 日 K 线缩略图：红涨绿跌（中国习惯），叠一条 MA5。
 * 数据来自 getKlineByCodes 的 his_kline：[date, open, close, high, low, volume]。
 */
export function MiniKline({ points, className }: Props) {
  const bars: Array<{
    date: string
    open: number
    close: number
    high: number
    low: number
  }> = []
  for (const point of points) {
    if (
      point.open == null ||
      point.close == null ||
      point.high == null ||
      point.low == null
    ) {
      continue
    }
    bars.push({
      date: point.date,
      open: point.open,
      close: point.close,
      high: point.high,
      low: point.low,
    })
  }
  if (bars.length < 2) return <span className="text-text-3">--</span>

  const min = Math.min(...bars.map((bar) => bar.low))
  const max = Math.max(...bars.map((bar) => bar.high))
  const span = max - min || 1
  const y = (value: number): number => H - 3 - ((value - min) / span) * (H - 6)
  const step = (W - 4) / bars.length
  const x = (index: number): number => 2 + index * step + step / 2
  const bodyWidth = Math.max(2, step * 0.55)

  const ma5 = bars.map((_, index) => {
    const from = Math.max(0, index - 4)
    const slice = bars.slice(from, index + 1)
    return y(slice.reduce((sum, bar) => sum + bar.close, 0) / slice.length)
  })
  const maLine = ma5
    .map((value, index) => `${x(index).toFixed(1)},${value.toFixed(1)}`)
    .join(' ')

  return (
    <svg
      width={W}
      height={H}
      viewBox={`0 0 ${W} ${H}`}
      className={cn('shrink-0', className)}
      role="img"
      aria-label="近 20 日 K 线"
    >
      {bars.map((bar, index) => {
        const rising = bar.close >= bar.open
        const color = rising ? '#e0442e' : '#1a9c6b'
        const top = y(Math.max(bar.open, bar.close))
        const bottom = y(Math.min(bar.open, bar.close))
        return (
          <g key={`${bar.date}-${index}`}>
            <line
              x1={x(index)}
              x2={x(index)}
              y1={y(bar.high)}
              y2={y(bar.low)}
              stroke={color}
              strokeWidth={0.8}
            />
            <rect
              x={x(index) - bodyWidth / 2}
              y={top}
              width={bodyWidth}
              height={Math.max(1, bottom - top)}
              fill={color}
            />
          </g>
        )
      })}
      <polyline
        points={maLine}
        fill="none"
        stroke="#4b90e0"
        strokeWidth={1}
        opacity={0.8}
      />
    </svg>
  )
}
