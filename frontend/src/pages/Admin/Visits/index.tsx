import { useCallback, useEffect, useMemo, useState } from 'react'
import { TrendingDown, TrendingUp } from 'lucide-react'
import { Button, Card, EmptyState, Skeleton, Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components'
import { fetchVisitsOverview, fetchVisitsRecords, fetchVisitsStats } from '@/api-services/modules/admin'
import { alreadyReported, isCancelled } from '@/utils/request'
import { cn } from '@/lib/utils'
import { AdminPageHeader, AdminPagination } from '../components'

const RANGES = [
  { key: 'today', label: '今日' },
  { key: '7d', label: '近 7 天' },
  { key: '30d', label: '近 30 天' },
] as const

type Range = (typeof RANGES)[number]['key']

/** 北京时间的 YYYY-MM-DD，与后端 visit_date 日界一致。 */
function todayCst(): string {
  const now = new Date(Date.now() + 8 * 3600 * 1000)
  return now.toISOString().slice(0, 10)
}

function fmtClock(unixSec: number): string {
  const d = new Date((unixSec + 8 * 3600) * 1000)
  return `${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}`
}

/**
 * 访问统计：PV/UV/新访客概览 + 按天趋势 + 来源分布 + 某日访客明细。
 *
 * 趋势用纯 CSS 柱状，不引图表库（与项目"轻量、无必要不加依赖"一致）。
 */
export function AdminVisitsPage() {
  const [range, setRange] = useState<Range>('7d')
  const [overview, setOverview] = useState<Admin.VisitsOverview | null>(null)
  const [stats, setStats] = useState<Admin.VisitsStats | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (): Promise<void> => {
    setLoading(true)
    setError(null)
    try {
      const [ov, st] = await Promise.all([
        fetchVisitsOverview.fetch(range),
        fetchVisitsStats.fetch(range),
      ])
      setOverview(ov.data.data)
      setStats(st.data.data)
    } catch (err) {
      if (isCancelled(err)) return
      setError(alreadyReported(err) ? '加载统计数据失败' : (err as Error).message)
    } finally {
      setLoading(false)
    }
  }, [range])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <div className="w-full px-5 py-5">
      <AdminPageHeader title="访问统计" />

      <div className="mb-4 flex gap-1">
        {RANGES.map((r) => (
          <Button
            key={r.key}
            size="sm"
            variant={range === r.key ? 'default' : 'outline'}
            onClick={() => setRange(r.key)}
          >
            {r.label}
          </Button>
        ))}
      </div>

      {error ? (
        <EmptyState tone="danger" text={error} action={<Button onClick={() => void load()}>重试</Button>} />
      ) : loading && !overview ? (
        <div className="grid gap-3 sm:grid-cols-3">
          <Skeleton className="h-24" /><Skeleton className="h-24" /><Skeleton className="h-24" />
        </div>
      ) : overview ? (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <MetricCard label="浏览量 PV" value={overview.current.pv} prev={overview.previous.pv} />
            <MetricCard label="访客数 UV" value={overview.current.uv} prev={overview.previous.uv} />
            <MetricCard label="新访客" value={overview.current.new_visitors} prev={overview.previous.new_visitors} />
          </div>
          <Card className="mt-3 p-4">
            <h3 className="mb-3 text-sm font-medium">每日趋势</h3>
            <TrendChart points={overview.series} />
          </Card>
          {stats && (
            <div className="mt-3 grid gap-3 md:grid-cols-3">
              <DistCard title="热门页面" items={stats.paths} />
              <DistCard title="设备" items={stats.devices} />
              <DistCard title="浏览器" items={stats.browsers} />
            </div>
          )}
        </>
      ) : null}

      {!error && <VisitorRecords range={range} />}
    </div>
  )
}

function MetricCard({ label, value, prev }: { label: string; value: number; prev: number }) {
  const delta = value - prev
  const pct = prev > 0 ? Math.round((delta / prev) * 100) : delta > 0 ? 100 : 0
  return (
    <Card className="p-4">
      <p className="text-[13px] text-text-2">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value.toLocaleString()}</p>
      <p className={cn('mt-1 flex items-center gap-1 text-xs', delta > 0 ? 'text-destructive' : delta < 0 ? 'text-green-600' : 'text-text-3')}>
        {delta !== 0 && (delta > 0 ? <TrendingUp className="size-3" /> : <TrendingDown className="size-3" />)}
        {delta === 0 ? '与上期持平' : `较上期 ${delta > 0 ? '+' : ''}${pct}%`}
      </p>
    </Card>
  )
}

function TrendChart({ points }: { points: Admin.VisitsPoint[] }) {
  const max = Math.max(1, ...points.map((p) => p.pv))
  if (points.length <= 1) {
    return <EmptyState text="当日数据点较少，切换到更长区间看趋势" className="py-8" />
  }
  return (
    <div className="flex h-40 items-end gap-1.5">
      {points.map((p) => (
        <div key={p.date} className="group flex h-full flex-1 flex-col items-center justify-end gap-1">
          <span className="text-[10px] tabular-nums text-text-3 opacity-0 transition-opacity group-hover:opacity-100">
            {p.pv}
          </span>
          <div
            className="w-full rounded-t bg-primary/70 transition-colors group-hover:bg-primary"
            style={{ height: `${(p.pv / max) * 100}%` }}
            title={`${p.date}：PV ${p.pv} / UV ${p.uv}`}
          />
          <span className="text-[10px] tabular-nums text-text-3">{p.date.slice(5)}</span>
        </div>
      ))}
    </div>
  )
}

function DistCard({ title, items }: { title: string; items: Admin.DistItem[] }) {
  const max = Math.max(1, ...items.map((i) => i.pv))
  return (
    <Card className="p-4">
      <h3 className="mb-3 text-sm font-medium">{title}</h3>
      {items.length === 0 ? (
        <p className="py-4 text-center text-xs text-text-3">暂无数据</p>
      ) : (
        <ul className="space-y-2">
          {items.map((i) => (
            <li key={i.name}>
              <div className="flex justify-between text-xs">
                <span className="truncate text-foreground">{i.name || '—'}</span>
                <span className="ml-2 shrink-0 tabular-nums text-text-3">UV {i.uv}</span>
              </div>
              <div className="mt-1 h-1.5 rounded-full bg-muted">
                <div className="h-full rounded-full bg-primary/60" style={{ width: `${(i.pv / max) * 100}%` }} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function VisitorRecords({ range }: { range: Range }) {
  const [date, setDate] = useState(todayCst())
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Admin.RecordsPage | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setPage(1)
  }, [date, range])

  const load = useCallback(async (): Promise<void> => {
    setLoading(true)
    try {
      const res = await fetchVisitsRecords.fetch({ date, page, size: 15 })
      setData(res.data.data)
    } finally {
      setLoading(false)
    }
  }, [date, page])

  useEffect(() => {
    void load()
  }, [load])

  const totalLabel = useMemo(() => (data ? `${data.total} 位访客` : ''), [data])

  return (
    <Card className="mt-3 overflow-hidden">
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <h3 className="text-sm font-medium">访客明细</h3>
        <input
          type="date"
          value={date}
          max={todayCst()}
          onChange={(e) => setDate(e.target.value)}
          aria-label="选择日期"
          className="h-8 rounded-md border border-input bg-background px-2 text-sm"
        />
      </div>
      {loading && !data ? (
        <Skeleton className="m-4 h-32" />
      ) : data && data.items.length === 0 ? (
        <EmptyState text="当天暂无访问记录" />
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>访客</TableHead>
              <TableHead>设备</TableHead>
              <TableHead>浏览器 / 系统</TableHead>
              <TableHead>来源</TableHead>
              <TableHead>浏览数</TableHead>
              <TableHead>首次 / 最近</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.items.map((r) => (
              <TableRow key={r.visitor_key}>
                <TableCell className="font-medium">
                  {r.username ?? <span className="text-text-3">游客</span>}
                </TableCell>
                <TableCell>{DEVICE_LABEL[r.device] ?? r.device}</TableCell>
                <TableCell className="text-text-2">{[r.browser, r.os].filter(Boolean).join(' / ') || '—'}</TableCell>
                <TableCell>{REFERRER_LABEL[r.referrer] ?? r.referrer}</TableCell>
                <TableCell className="tabular-nums">{r.pv}</TableCell>
                <TableCell className="tabular-nums text-text-2">
                  {fmtClock(r.first_at)} – {fmtClock(r.last_at)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <div className="px-4 py-2 text-xs text-text-3">{totalLabel}</div>
      {data && (
        <div className="px-4 pb-3">
          <AdminPagination page={page} size={15} total={data.total} onChange={setPage} />
        </div>
      )}
    </Card>
  )
}

const DEVICE_LABEL: Record<string, string> = { desktop: '桌面', mobile: '移动', tablet: '平板' }
const REFERRER_LABEL: Record<string, string> = { direct: '直接访问', internal: '站内', external: '外部' }
