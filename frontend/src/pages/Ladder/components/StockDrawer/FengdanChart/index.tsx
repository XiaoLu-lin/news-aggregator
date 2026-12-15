import { useEffect, useRef, useState } from 'react'
import { createChart, LineSeries, type IChartApi, type UTCTimestamp } from 'lightweight-charts'

interface Props {
  today: Record<string, number>
  last: Record<string, number>
}

interface Hover {
  time: string
  today: number
  last: number
  x: number
  y: number
}

interface Point {
  time: UTCTimestamp
  value: number
  label: string
}

/** 封单曲线：今日（红）vs 昨日（蓝），单位亿元。 */
export function FengdanChart({ today, last }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [hover, setHover] = useState<Hover | null>(null)

  useEffect(() => {
    const container = containerRef.current
    if (!container) return

    const colors = getComputedStyle(container)
    const rise = colors.getPropertyValue('--destructive').trim()
    const chart: IChartApi = createChart(container, {
      width: container.clientWidth,
      height: 320,
      layout: {
        background: { color: 'transparent' },
        textColor: colors.getPropertyValue('--text-3').trim(),
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: 'rgba(128,128,128,0.08)' },
        horzLines: { color: 'rgba(128,128,128,0.08)' },
      },
      rightPriceScale: { borderColor: 'rgba(128,128,128,0.15)' },
      timeScale: { borderColor: 'rgba(128,128,128,0.15)', timeVisible: true, secondsVisible: false },
      crosshair: { mode: 0 },
    })

    // 固定日期 + 当日时分秒做时间戳，只为了时间轴排序与显示。
    // 源站 addtime 缺失时 key 会是 "0"/"1" 这类序号，必须严格校验格式。
    const base = Date.UTC(2026, 0, 1) / 1000
    const stamp = (time: string): UTCTimestamp | null => {
      const m = /^(\d{1,2}):(\d{2})(?::(\d{2}))?$/.exec(time.trim())
      if (!m) return null
      const h = Number(m[1])
      const min = Number(m[2])
      const sec = Number(m[3] ?? 0)
      if (h > 23 || min > 59 || sec > 59) return null
      return (base + h * 3600 + min * 60 + sec) as UTCTimestamp
    }

    // lightweight-charts 要求 time 严格升序：过滤非法时间 -> 数值排序 -> 同点去重。
    // 不能按 key 字符串排序（"10:00" 会排在 "9:30" 前面，和解析后的时间戳顺序不一致）。
    const toPoints = (raw: Record<string, number>): Point[] => {
      const byTs = new Map<UTCTimestamp, Point>()
      for (const [label, value] of Object.entries(raw ?? {})) {
        const ts = stamp(label)
        if (ts == null || !Number.isFinite(value)) continue
        byTs.set(ts, { time: ts, value, label })
      }
      return [...byTs.values()].sort((a, b) => a.time - b.time)
    }

    const todayPoints = toPoints(today)
    const lastPoints = toPoints(last)

    const todaySeries = chart.addSeries(LineSeries, {
      color: rise,
      lineWidth: 2,
      title: '今日涨停封单（亿）',
      crosshairMarkerRadius: 4,
    })
    if (todayPoints.length) {
      todaySeries.setData(todayPoints.map(({ time, value }) => ({ time, value })))
    }

    const lastSeries = chart.addSeries(LineSeries, {
      color: '#4b90e0',
      lineWidth: 2,
      title: '昨日涨停封单（亿）',
      crosshairMarkerRadius: 4,
    })
    if (lastPoints.length) {
      lastSeries.setData(lastPoints.map(({ time, value }) => ({ time, value })))
    }

    chart.timeScale().fitContent()

    const byTime = new Map(todayPoints.map((p) => [p.time, p]))
    const lastByTime = new Map(lastPoints.map((p) => [p.time, p.value]))
    chart.subscribeCrosshairMove((param) => {
      if (!param.time || !param.point || param.point.x < 0 || param.point.y < 0) {
        setHover(null)
        return
      }
      const t = param.time as UTCTimestamp
      const point = byTime.get(t)
      if (!point) {
        setHover(null)
        return
      }
      setHover({
        time: point.label,
        today: point.value,
        last: lastByTime.get(t) ?? 0,
        x: param.point.x,
        y: param.point.y,
      })
    })

    const observer = new ResizeObserver(() => {
      chart.applyOptions({ width: container.clientWidth })
    })
    observer.observe(container)
    return () => {
      observer.disconnect()
      chart.remove()
    }
  }, [today, last])

  return (
    <div ref={containerRef} className="relative w-full" aria-label="封单曲线">
      {hover && (
        <div
          className="pointer-events-none absolute z-10 w-[200px] rounded-[7px] border border-border bg-popover p-2.5 text-[11px] leading-5 text-popover-foreground shadow-lg"
          style={{
            left: Math.min(hover.x + 12, (containerRef.current?.clientWidth ?? 300) - 210),
            top: Math.max(4, hover.y - 20),
          }}
        >
          <div className="mb-1 border-b border-border pb-1 tabular-nums">{hover.time}</div>
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1">
              <span className="size-1.5 rounded-full bg-destructive" />
              今日涨停封单（亿）
            </span>
            <span className="tabular-nums">{hover.today.toFixed(2)}</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1">
              <span className="size-1.5 rounded-full bg-[#4b90e0]" />
              昨日涨停封单（亿）
            </span>
            <span className="tabular-nums">{hover.last.toFixed(2)}</span>
          </div>
        </div>
      )}
    </div>
  )
}
