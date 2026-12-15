import { usePreference } from '@/hooks/usePreference'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { CalendarDays, ChevronLeft, ChevronRight, RefreshCw } from 'lucide-react'
import { Button, EmptyState, Skeleton } from '@/components'
import {
  fetch as fetchLadder,
  fetchKline,
  fetchLadderRange,
} from '@/api-services/modules/lianban'
import { PAGE_WIDTH } from '@/lib/layout'
import { cn } from '@/lib/utils'
import { fmtTime } from '@/utils/format'
import {
  ListView,
  LadderRow,
  MarketSentimentTable,
  MultiDayView,
  PlateChips,
  PlateView,
  SortTabs,
  StockDrawerProvider,
  StockHoverProvider,
  LadderSkeleton,
  ListViewSkeleton,
} from './components'
import { buildPlateRows, buildPlateRowsFromRange } from './lib/ladder'

const VIEWS = ['单日', '多日', '列表', '板块'] as const
type LadderView = (typeof VIEWS)[number]
const ENABLED: Record<LadderView, boolean> = {
  单日: true,
  多日: true,
  列表: true,
  板块: true,
}

const pad2 = (n: number): string => String(n).padStart(2, '0')

/** K 线骨架最短显示时长（毫秒），避免缓存命中时一闪而过。 */
const KLINE_SKELETON_MS = 600

/** 按本地日期加减天数，避开 UTC 解析把日期算偏一天。 */
function shiftDay(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00`)
  d.setDate(d.getDate() + days)
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
}

/**
 * 连板天梯页：单日梯队 / 多日矩阵 / 平铺列表 三个视图共用顶部工具条。
 *
 * 单日快照落表；多日与 K 线是同源的只读接口，不落表。
 * 排序、板块筛选、淘汰股开关都在前端做，只有换日期 / 换区间 / 刷新才打后端。
 */
export function LadderPage() {
  const [view, setView] = usePreference<LadderView>('view', '单日')
  const [data, setData] = useState<Lianban.LadderDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [sortKey, setSortKey] = usePreference<Lianban.SortKey>('sort', 'etime')
  const [showEliminated, setShowEliminated] = usePreference('eliminated', false)
  const [plates, savePlates] = usePreference<string[]>('plates', [])
  const selectedPlates = useMemo(() => new Set(plates), [plates])
  const [historyDate, setHistoryDate] = usePreference('historyDate', '')

  const [windowEnd, setWindowEnd] = usePreference('rangeEnd', '')
  const dateWindow = useMemo(() => {
    const end = windowEnd || data?.date
    return end ? { start: shiftDay(end, -8), end } : null
  }, [windowEnd, data?.date])
  const [rangeData, setRangeData] = useState<Lianban.RangeDetail | null>(null)
  const [rangeLoading, setRangeLoading] = useState(false)
  const [rangeError, setRangeError] = useState<string | null>(null)

  const [klineMap, setKlineMap] = useState<Map<string, Lianban.KlineStock>>(new Map())
  const [klineLoading, setKlineLoading] = useState(false)
  /** 还没加载过走势图 —— 只有这一轮显示骨架 */
  const klineLoadedRef = useRef(true)

  // ---------------- 单日快照 ----------------
  const load = useCallback(
    async (options: { date?: string; refresh?: boolean } = {}): Promise<void> => {
      setLoading(true)
      setError(null)
      try {
        const res = await fetchLadder(options)
        setData(res.data.data as Lianban.LadderDetail)
      } catch (err) {
        setError(err instanceof Error ? err.message : '连板天梯加载失败')
      } finally {
        setLoading(false)
      }
    },
    [],
  )

  useEffect(() => {
    void load({ date: historyDate || undefined })
  }, [load, historyDate])

  // ---------------- 多日矩阵 ----------------
  const loadRange = useCallback(
    async (refresh = false): Promise<void> => {
      if (!dateWindow) return
      setRangeLoading(true)
      setRangeError(null)
      try {
        const res = await fetchLadderRange({ ...dateWindow, refresh })
        setRangeData(res.data.data as Lianban.RangeDetail)
      } catch (err) {
        setRangeError(err instanceof Error ? err.message : '多日连板加载失败')
      } finally {
        setRangeLoading(false)
      }
    },
    [dateWindow],
  )

  useEffect(() => {
    if (view === '多日') void loadRange()
  }, [view, loadRange])

  // ---------------- 列表 K 线 ----------------
  const codesParam = useMemo(() => {
    const codes = new Set<string>()
    for (const group of data?.groups ?? []) {
      for (const stock of group.stocks) codes.add(stock.code)
    }
    return [...codes].slice(0, 200).join(',')
  }, [data])

  const loadKline = useCallback(
    async (refresh = false): Promise<void> => {
      if (!codesParam) return
      // 只有首次（还没有任何走势图）才显示骨架；后续刷新静默替换，不闪屏
      const firstLoad = klineLoadedRef.current
      if (firstLoad) setKlineLoading(true)
      const started = Date.now()
      try {
        const res = await fetchKline({ codes: codesParam, refresh })
        const items = (res.data.data as Lianban.KlineDetail).items
        // 首次加载骨架至少留 600ms，避免缓存命中时一闪而过
        const remain = KLINE_SKELETON_MS - (Date.now() - started)
        if (firstLoad && remain > 0) {
          await new Promise((resolve) => setTimeout(resolve, remain))
        }
        setKlineMap(new Map(items.map((item) => [item.code, item])))
        klineLoadedRef.current = false
      } catch {
        // 走势图缺失不能让整个列表不可用，格子会显示「--」
      } finally {
        setKlineLoading(false)
      }
    },
    [codesParam],
  )

  useEffect(() => {
    if (view === '列表') void loadKline()
  }, [view, loadKline])

  // ---------------- 共用派生数据 ----------------
  const plateRows = useMemo(() => {
    if (view === '多日' && rangeData) return buildPlateRowsFromRange(rangeData.rows)
    return data ? buildPlateRows(data.groups) : []
  }, [view, rangeData, data])

  const tones = useMemo(
    () => new Map(plateRows.map((row) => [row.name, row.tone])),
    [plateRows],
  )

  const groups = useMemo(() => {
    if (!data) return []
    if (selectedPlates.size === 0) return data.groups
    return data.groups.map((group) => ({
      ...group,
      stocks: group.stocks.filter((stock) => selectedPlates.has(stock.plate)),
    }))
  }, [data, selectedPlates])

  const visibleCount = useMemo(() => {
    let count = 0
    for (const group of groups) {
      for (const stock of group.stocks) {
        if (showEliminated || stock.status === '成') count += 1
      }
    }
    return count
  }, [groups, showEliminated])

  const togglePlate = (plate: string): void => {
    savePlates((prev) => {
      const next = new Set(prev)
      if (next.has(plate)) next.delete(plate)
      else next.add(plate)
      return [...next]
    })
  }

  const changeDate = (day: string | null | undefined): void => {
    if (day == null || loading) return
    savePlates([])
    setWindowEnd('')
    setHistoryDate(day)
  }

  const shiftWindow = (days: number): void => {
    if (dateWindow) setWindowEnd(shiftDay(dateWindow.end, days))
  }

  const showLatest = (): void => {
    changeDate('')
    if (!historyDate) void load({ refresh: true })
  }

  const refresh = (): void => {
    if (view === '多日' && dateWindow) void loadRange(true)
    else {
      void load({ date: historyDate || undefined, refresh: true })
      if (view === '列表') void loadKline(true)
    }
  }

  const stats = data?.stats
  const busy = loading || (view === '多日' && rangeLoading)

  return (
    <StockDrawerProvider>
      <StockHoverProvider>
        <section className={cn('flex min-h-0 flex-1 flex-col', PAGE_WIDTH)}>
          <div className="max-h-[60dvh] shrink-0 overflow-y-auto">
            <MarketSentimentTable activeDate={data?.date} />

            <div className="shrink-0 border-b border-border pt-[18px] pb-3">
              <div className="flex items-center justify-between gap-3 max-[640px]:flex-wrap">
                <div className="flex items-center gap-1">
                  {VIEWS.map((item) => (
                    <Button variant="ghost" size="xs" aria-pressed={view === item}
                      key={item}
                      type="button"
                      disabled={!ENABLED[item]}
                      title={ENABLED[item] ? undefined : '后续版本开放'}
                      onClick={() => setView(item)}
                      className={cn(
                        'rounded-full px-2.5 py-1 text-[12px]',
                        view === item
                          ? 'bg-muted font-medium text-foreground'
                          : ENABLED[item]
                            ? 'text-text-2 hover:bg-hover hover:text-foreground'
                            : 'cursor-not-allowed text-text-3 opacity-60',
                      )}
                    >
                      {item}
                    </Button>
                  ))}
                </div>

                <div className="flex items-center gap-1">
                  <Button
                    variant="ghost"
                    size="icon"
                    disabled={view === '多日' ? !dateWindow || busy : !data?.prev_date || busy}
                    onClick={() =>
                      view === '多日' ? shiftWindow(-7) : changeDate(data?.prev_date)
                    }
                    aria-label="向前"
                  >
                    <ChevronLeft className="size-4" />
                  </Button>
                  <span className="flex items-center gap-1.5 text-[13px] font-medium tabular-nums">
                    <CalendarDays className="size-3.5 text-text-3" aria-hidden="true" />
                    {view === '多日'
                      ? dateWindow
                        ? `${dateWindow.start} ~ ${dateWindow.end}`
                        : '----'
                      : (data?.date ?? '----')}
                  </span>
                  <Button
                    variant="ghost"
                    size="icon"
                    disabled={view === '多日' ? !dateWindow || busy : !data?.next_date || busy}
                    onClick={() =>
                      view === '多日' ? shiftWindow(7) : changeDate(data?.next_date)
                    }
                    aria-label="向后"
                  >
                    <ChevronRight className="size-4" />
                  </Button>
                </div>
              </div>

              <div className="mt-2 flex items-end justify-between gap-3 max-[820px]:flex-col max-[820px]:items-start">
                <div>
                  <h2 className="text-lg font-semibold">连板天梯</h2>
                  <p className="mt-0.5 text-xs text-text-3">
                    数据来源 {data?.source ?? '断线侠'}
                    {stats && view !== '多日'
                      ? ` · 封板 ${stats.sealed} · 炸板 ${stats.broken} · 最高 ${stats.board_max} 板`
                      : ''}
                    {data && view !== '多日' ? ` · 更新于 ${fmtTime(data.updated_at)}` : ''}
                    {view === '多日' && rangeData
                      ? ` · ${rangeData.dates.length} 个交易日 · 最高 ${rangeData.max_height} 板`
                      : ''}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {(historyDate || (view === '多日' && windowEnd)) && (
                    <Button size="sm" onClick={showLatest} disabled={busy}>回到最新</Button>
                  )}
                  <Button variant="outline" size="sm" onClick={refresh} disabled={busy}>
                    <RefreshCw className={cn('size-3.5', busy && 'animate-spin')} aria-hidden="true" />
                    {busy ? '刷新中' : '刷新'}
                  </Button>
                </div>
              </div>
            </div>

            {view !== '多日' && view !== '板块' && (
              <div className="shrink-0 border-b border-border py-2.5">
                <SortTabs
                  sortKey={sortKey}
                  onSortChange={setSortKey}
                  showEliminated={showEliminated}
                  onShowEliminatedChange={setShowEliminated}
                />
              </div>
            )}

            <div className="shrink-0 py-2">
              {plateRows.length === 0 && (loading || !data) ? (
                <div className="flex flex-wrap items-center gap-1.5">
                  <Skeleton className="size-3.5 shrink-0 rounded-[3px]" />
                  {[64, 56, 48, 48, 40, 40, 40, 36, 36, 36, 32, 32, 28].map((w, i) => (
                    <Skeleton key={i} className="h-5 rounded-sm" style={{ width: w }} />
                  ))}
                </div>
              ) : (
                <PlateChips
                  rows={plateRows}
                  selected={selectedPlates}
                  onToggle={togglePlate}
                  onReset={() => savePlates([])}
                />
              )}
            </div>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain pb-7 [scrollbar-width:thin]">
            {view === '多日' && !dateWindow && error ? (
              <EmptyState tone="danger" text={error} action={<Button onClick={refresh}>重试</Button>} />
            ) : view === '多日' ? (
              rangeError ? (
                <EmptyState
                  tone="danger"
                  text={rangeError}
                  className="py-14"
                  action={
                    <Button variant="outline" size="sm" onClick={() => void loadRange(true)}>
                      重试
                    </Button>
                  }
                />
              ) : !rangeData ? (
                <LadderSkeleton />
              ) : (
                <MultiDayView data={rangeData} selectedPlates={selectedPlates} />
              )
            ) : error ? (
              <EmptyState
                tone="danger"
                text={error}
                className="py-14"
                action={
                  <Button variant="outline" size="sm" onClick={() => void load({ date: historyDate || undefined, refresh: true })}>
                    重试
                  </Button>
                }
              />
            ) : !data ? (
              view === '列表' ? <ListViewSkeleton /> : <LadderSkeleton />
            ) : visibleCount === 0 ? (
              <EmptyState text="当前筛选下没有股票" className="py-12" />
            ) : view === '板块' ? (
              <PlateView data={data} selectedPlates={selectedPlates} />
            ) : view === '列表' ? (
              <ListView
                data={data}
                sortKey={sortKey}
                showEliminated={showEliminated}
                selectedPlates={selectedPlates}
                klineMap={klineMap}
                klineLoading={klineLoading}
                tones={tones}
              />
            ) : (
              groups.map((group) => (
                <LadderRow
                  key={group.bannum}
                  group={group}
                  sortKey={sortKey}
                  showEliminated={showEliminated}
                  tones={tones}
                />
              ))
            )}
          </div>
        </section>
      </StockHoverProvider>
    </StockDrawerProvider>
  )
}
