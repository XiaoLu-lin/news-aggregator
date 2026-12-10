import { useEffect, useRef, useState } from 'react'
import {
  CandlestickSeries,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  LineSeries,
  type IChartApi,
  type SeriesMarker,
  type SeriesMarkerBarPosition,
  type UTCTimestamp,
} from 'lightweight-charts'

interface Props {
  bars: Stock.KlineBar[]
  marks?: { zt: string[]; dt: string[]; zb: string[] }
}

interface HoverInfo {
  date: string
  open: number
  high: number
  low: number
  close: number
  change: number
  volume: number
  x: number
  y: number
}

/** K 线保留全部历史，默认可见近 3 个月（可左滑看更早）；hover 出 OHLC 浮层。 */
export function StockKline({ bars, marks }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [hover, setHover] = useState<HoverInfo | null>(null)
  // marks 来自 detail、与 bars 同源但不是同一引用；用内容 key 做依赖避免反复重建图表
  const marksKey = marks ? `${marks.zt.join(',')}|${marks.dt.join(',')}|${marks.zb.join(',')}` : ''

  useEffect(() => {
    const container = containerRef.current
    if (!container || bars.length === 0) return

    // 数据全量给图表，只在视口上默认展示近 3 个月；用户可左滑看更早，
    // 右侧由 rightOffset:0 卡住，不能划到今天之后
    const shown = bars

    const chart: IChartApi = createChart(container, {
      width: container.clientWidth,
      height: 240,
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
      timeScale: { borderColor: 'rgba(128,128,128,0.15)', timeVisible: false },
      crosshair: { mode: 0 },
    })

    const time = (date: string): UTCTimestamp =>
      (new Date(`${date}T00:00:00`).getTime() / 1000) as UTCTimestamp

    const candles = chart.addSeries(CandlestickSeries, {
      upColor: '#e0442e',
      downColor: '#1a9c6b',
      borderUpColor: '#e0442e',
      borderDownColor: '#1a9c6b',
      wickUpColor: '#e0442e',
      wickDownColor: '#1a9c6b',
    })
    candles.setData(
      shown.map((bar) => ({
        time: time(bar.date),
        open: bar.open,
        high: bar.high,
        low: bar.low,
        close: bar.close,
      })),
    )

    // 涨停/跌停/炸板标记：源站给的是日期字符串，映射到 K 线时间轴。
    // 只保留落在当前 K 线范围内的日期，避免 lightweight-charts 因时间不在序列里报错。
    if (marks) {
      const barDates = new Set(shown.map((bar) => bar.date))
      const toMarker = (
        dates: string[],
        shape: SeriesMarker<UTCTimestamp>['shape'],
        color: string,
        position: SeriesMarkerBarPosition,
        text: string,
      ): SeriesMarker<UTCTimestamp>[] =>
        dates
          .filter((date) => barDates.has(date))
          .map((date) => ({
            time: time(date),
            position,
            shape,
            color,
            text,
          }))
      const markers = [
        ...toMarker(marks.zt, 'arrowUp', '#e0442e', 'belowBar', '涨停'),
        ...toMarker(marks.dt, 'arrowDown', '#1a9c6b', 'aboveBar', '跌停'),
        ...toMarker(marks.zb, 'circle', '#f0a92a', 'aboveBar', '炸板'),
      ].sort((a, b) => a.time - b.time)
      if (markers.length) createSeriesMarkers(candles, markers)
    }

    const ma = (days: number, color: string): void => {
      const series = chart.addSeries(LineSeries, {
        color,
        lineWidth: 1,
        priceLineVisible: false,
        lastValueVisible: false,
      })
      series.setData(
        shown.map((bar, index) => {
          const from = Math.max(0, index - days + 1)
          const slice = shown.slice(from, index + 1)
          const avg = slice.reduce((sum, item) => sum + item.close, 0) / slice.length
          return { time: time(bar.date), value: avg }
        }),
      )
    }
    ma(5, '#f0a92a')
    ma(10, '#4b90e0')
    ma(20, '#a76bd4')

    const volumes = chart.addSeries(HistogramSeries, {
      priceFormat: { type: 'volume' },
      priceScaleId: 'volume',
      lastValueVisible: false,
      priceLineVisible: false,
    })
    chart.priceScale('volume').applyOptions({ scaleMargins: { top: 0.86, bottom: 0 } })
    volumes.setData(
      shown.map((bar) => ({
        time: time(bar.date),
        value: bar.volume,
        color: bar.close >= bar.open ? 'rgba(224,68,46,0.5)' : 'rgba(26,156,107,0.5)',
      })),
    )

    // 默认可见最后约 60 个交易日（≈3 个月）；数据仍是全量，可向左滑看更早。
    // rightOffset:0 保证右边缘就是今天，时间轴不能划到未来。
    const visibleBars = 60
    chart.timeScale().applyOptions({ rightOffset: 0, barSpacing: 6 })
    chart.timeScale().setVisibleLogicalRange({
      from: Math.max(0, shown.length - visibleBars),
      to: shown.length - 1,
    })

    // hover 浮层：用日期反查原始 bar，算涨跌幅
    const byTime = new Map(shown.map((bar) => [time(bar.date), bar]))
    const indexByTime = new Map(shown.map((bar, i) => [time(bar.date), i]))
    chart.subscribeCrosshairMove((param) => {
      if (!param.time || !param.point || param.point.x < 0 || param.point.y < 0) {
        setHover(null)
        return
      }
      const t = param.time as UTCTimestamp
      const bar = byTime.get(t)
      if (!bar) {
        setHover(null)
        return
      }
      const idx = indexByTime.get(t) ?? 0
      const prev = shown[Math.max(0, idx - 1)]
      const change = prev.close ? ((bar.close - prev.close) / prev.close) * 100 : 0
      setHover({
        date: bar.date,
        open: bar.open,
        high: bar.high,
        low: bar.low,
        close: bar.close,
        change,
        volume: bar.volume,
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
    // marksKey 参与依赖：标记内容变了才重画，父组件传新对象但内容不变时不重建
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bars, marksKey])

  return (
    <div ref={containerRef} className="relative w-full" aria-label="股票 K 线图">
      {hover && (
        <div
          className="pointer-events-none absolute z-10 w-[180px] rounded-[7px] border border-border bg-popover p-2.5 text-[11px] leading-5 text-popover-foreground shadow-lg"
          style={{
            left: Math.min(hover.x + 12, (containerRef.current?.clientWidth ?? 300) - 190),
            top: Math.max(4, hover.y - 20),
          }}
        >
          <div className="mb-1 flex items-center justify-between border-b border-border pb-1">
            <span className="tabular-nums">{hover.date}</span>
            <span className="rounded bg-muted px-1 text-[10px] text-text-3">常规K线</span>
          </div>
          <Row label="开盘价" value={hover.open.toFixed(2)} />
          <Row label="最高价" value={hover.high.toFixed(2)} />
          <Row label="最低价" value={hover.low.toFixed(2)} />
          <Row label="收盘价" value={hover.close.toFixed(2)} />
          <Row
            label="涨跌幅"
            value={(`${hover.change > 0 ? '+' : ''}${hover.change.toFixed(2)}%`)}
            tone={hover.change >= 0 ? 'up' : 'down'}
          />
          <Row label="成交量" value={`${(hover.volume / 10000).toFixed(2)}万手`} />
        </div>
      )}
    </div>
  )
}

function Row({
  label,
  value,
  tone,
}: {
  label: string
  value: string
  tone?: 'up' | 'down'
}) {
  return (
    <div className="flex items-baseline justify-between gap-2">
      <span className="text-text-2">{label}</span>
      <span
        className={
          tone === 'up'
            ? 'font-medium text-destructive'
            : tone === 'down'
              ? 'font-medium text-[#1a9c6b]'
              : 'tabular-nums'
        }
      >
        {value}
      </span>
    </div>
  )
}
