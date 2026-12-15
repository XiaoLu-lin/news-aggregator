import { useEffect, useRef, useState } from 'react'
import { ChartTooltip, type TooltipRow } from '@/components'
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

    const colors = getComputedStyle(container)
    const rise = colors.getPropertyValue('--destructive').trim()
    const fall = colors.getPropertyValue('--fall').trim()
    const chart: IChartApi = createChart(container, {
      width: container.clientWidth,
      height: 240,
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
      timeScale: {
        borderColor: 'rgba(128,128,128,0.15)',
        timeVisible: false,
        // 卡死两端：前后都滑不出数据范围（数据从哪天到哪天就看到哪天）
        fixLeftEdge: true,
        fixRightEdge: true,
      },
      crosshair: { mode: 0 },
    })

    const time = (date: string): UTCTimestamp =>
      (new Date(`${date}T00:00:00`).getTime() / 1000) as UTCTimestamp

    const candles = chart.addSeries(CandlestickSeries, {
      upColor: rise,
      downColor: fall,
      borderUpColor: rise,
      borderDownColor: fall,
      wickUpColor: rise,
      wickDownColor: fall,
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
        ...toMarker(marks.zt, 'arrowUp', rise, 'belowBar', '涨停'),
        ...toMarker(marks.dt, 'arrowDown', fall, 'aboveBar', '跌停'),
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
        color: bar.close >= bar.open ? rise + '80' : fall + '80',
      })),
    )

    // 默认可见最后约 60 个交易日（≈3 个月）；数据仍是全量，可向左滑看更早。
    // fixLeftEdge/fixRightEdge 卡两端，rightOffset:0 让右边缘贴最后一根 K 线。
    const visibleBars = 60
    chart.timeScale().applyOptions({ rightOffset: 0, barSpacing: 6 })
    chart.timeScale().setVisibleLogicalRange({
      from: Math.max(0, shown.length - visibleBars),
      to: shown.length - 1,
    })
    // 双保险：拖拽/缩放后若越界（如数据量少于可视窗口），立即钳制回数据范围内
    chart.timeScale().subscribeVisibleLogicalRangeChange((range) => {
      if (!range) return
      const max = shown.length - 1
      if (range.from < 0 || range.to > max) {
        chart.timeScale().setVisibleLogicalRange({
          from: Math.max(0, Math.min(range.from, max)),
          to: Math.max(0, Math.min(range.to, max)),
        })
      }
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
        <ChartTooltip
          x={hover.x}
          y={hover.y}
          containerWidth={containerRef.current?.clientWidth ?? 300}
          containerHeight={containerRef.current?.clientHeight ?? 240}
          title={hover.date}
          badge="常规K线"
          rows={
            [
              { label: '开盘价', value: hover.open.toFixed(2) },
              { label: '最高价', value: hover.high.toFixed(2) },
              { label: '最低价', value: hover.low.toFixed(2) },
              { label: '收盘价', value: hover.close.toFixed(2) },
              {
                label: '涨跌幅',
                value: `${hover.change > 0 ? '+' : ''}${hover.change.toFixed(2)}%`,
                tone: hover.change >= 0 ? 'up' : 'down',
              },
              { label: '成交量', value: `${(hover.volume / 10000).toFixed(2)}万手` },
            ] satisfies TooltipRow[]
          }
        />
      )}
    </div>
  )
}
