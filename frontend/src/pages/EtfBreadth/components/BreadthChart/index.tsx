import { useEffect, useRef, useState } from 'react'
import {
  createChart,
  LineSeries,
  type IChartApi,
  type UTCTimestamp,
} from 'lightweight-charts'
import { cn } from '@/lib/utils'

/** 图表配色：与项目涨跌色一致，11 类各一色。表与图共用，保证颜色对应。 */
export const CATEGORY_COLORS = [
  '#e0442e', '#e08b2e', '#d1b02e', '#7bac2e', '#2ea67a',
  '#2e9eac', '#2e7ac4', '#5a5ec4', '#9a4ec4', '#c44e8a', '#7a8290',
]

interface Props {
  times: string[]
  series: Record<string, number[]>
}

interface Hover {
  time: string
  points: { name: string; value: number; color: string }[]
  x: number
}

/** ETF 分类累计成交额折线图。横轴用分钟索引，tooltip 映射回 HH:MM。 */
export function BreadthChart({ times, series }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [hover, setHover] = useState<Hover | null>(null)
  const [hidden, setHidden] = useState<Set<string>>(new Set())

  const names = Object.keys(series)
  const colorOf = (name: string): string =>
    CATEGORY_COLORS[names.indexOf(name) % CATEGORY_COLORS.length]

  useEffect(() => {
    const container = containerRef.current
    if (!container || times.length === 0) return

    const chart: IChartApi = createChart(container, {
      width: container.clientWidth,
      height: 460,
      layout: {
        background: { color: 'transparent' },
        textColor: '#9aa1ac',
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: 'rgba(128,128,128,0.08)' },
        horzLines: { color: 'rgba(128,128,128,0.08)' },
      },
      rightPriceScale: { borderColor: 'rgba(128,128,128,0.15)' },
      timeScale: {
        borderColor: 'rgba(128,128,128,0.15)',
        timeVisible: false,
        tickMarkFormatter: (t: number) => times[t] ?? '',
      },
      crosshair: { mode: 0 },
    })

    names.forEach((name) => {
      if (hidden.has(name)) return
      const line = chart.addSeries(LineSeries, {
        color: colorOf(name),
        lineWidth: 2,
        title: name,
        lastValueVisible: false,
        priceLineVisible: false,
        crosshairMarkerRadius: 3,
      })
      const values = series[name] ?? []
      line.setData(
        values.map((v, i) => ({ time: i as UTCTimestamp, value: v })),
      )
    })

    chart.timeScale().fitContent()

    chart.subscribeCrosshairMove((param) => {
      if (param.time == null || !param.point) {
        setHover(null)
        return
      }
      const idx = Number(param.time)
      if (!Number.isInteger(idx) || idx < 0 || idx >= times.length) {
        setHover(null)
        return
      }
      const points = names
        .filter((n) => !hidden.has(n))
        .map((n) => ({ name: n, value: series[n]?.[idx] ?? 0, color: colorOf(n) }))
        .sort((a, b) => b.value - a.value)
      setHover({ time: times[idx], points, x: param.point.x })
    })

    const observer = new ResizeObserver(() => {
      chart.applyOptions({ width: container.clientWidth })
    })
    observer.observe(container)
    return () => {
      observer.disconnect()
      chart.remove()
    }
    // names/series 内容变化时才重建；hidden 由下面 legend 点击控制
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [times, series, hidden])

  const toggle = (name: string): void => {
    setHidden((prev) => {
      const next = new Set(prev)
      if (next.has(name)) next.delete(name)
      else next.add(name)
      return next
    })
  }

  return (
    <div className="relative">
      <div className="mb-2 flex flex-wrap gap-1.5">
        {names.map((name) => (
          <button
            key={name}
            type="button"
            onClick={() => toggle(name)}
            className={cn(
              'flex items-center gap-1 rounded-[5px] border px-1.5 py-0.5 text-[11px] transition-opacity',
              hidden.has(name) ? 'opacity-40' : 'opacity-100',
            )}
          >
            <span
              className="size-2 rounded-full"
              style={{ backgroundColor: colorOf(name) }}
            />
            {name}
          </button>
        ))}
      </div>

      <div ref={containerRef} className="w-full" aria-label="ETF 分时累计成交额曲线" />

      {hover && (
        <div
          className="pointer-events-none absolute top-2 z-10 w-[190px] rounded-[7px] border border-border bg-popover p-2.5 text-[11px] leading-5 text-popover-foreground shadow-lg"
          style={{ left: Math.min(hover.x + 12, (containerRef.current?.clientWidth ?? 600) - 200) }}
        >
          <div className="mb-1 border-b border-border pb-1 tabular-nums">{hover.time}</div>
          {hover.points.slice(0, 8).map((p) => (
            <div key={p.name} className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1 truncate">
                <span className="size-1.5 shrink-0 rounded-full" style={{ backgroundColor: p.color }} />
                {p.name}
              </span>
              <span className="shrink-0 tabular-nums">{p.value.toFixed(2)}亿</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
