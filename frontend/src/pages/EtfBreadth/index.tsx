import { useEffect, useState } from 'react'
import { Button, Skeleton } from '@/components'
import { fetchEtfBreadth } from '@/api-services/modules/etfBreadth'
import { PAGE_WIDTH } from '@/lib/layout'
import { BreadthChart } from './components/BreadthChart'
import { CategoryTable } from './components/CategoryTable'

/** ETF 分时累计成交额页：按跟踪指数分类，看当日资金集中在哪里。 */
export function EtfBreadthPage() {
  const [data, setData] = useState<EtfBreadth.Result | null>(null)
  const [loading, setLoading] = useState(true)

  const load = () => {
    setLoading(true)
    fetchEtfBreadth()
      .then((res) => setData(res.data.data as EtfBreadth.Result))
      .catch(() => setData(null))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <section className={`flex min-h-0 flex-1 flex-col overflow-hidden ${PAGE_WIDTH}`}>
      <div className="shrink-0 border-b border-border pt-[18px] pb-3">
        <div className="flex items-end justify-between gap-3">
          <div>
            <h2 className="text-[17px] font-semibold">ETF 分时累计成交额</h2>
            <p className="mt-0.5 text-xs text-text-3">
              按跟踪指数分类 · 分钟级累计 · 单位亿元
              {data?.date ? ` · ${data.date}` : ''}
              {data?.etf_count ? ` · ${data.etf_count} 只 ETF` : ''}
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={load} disabled={loading}>
            刷新
          </Button>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-auto px-1 py-3 [scrollbar-width:thin]">
        {loading ? (
          <div className="space-y-3">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-[460px] w-full rounded-[9px]" />
          </div>
        ) : !data || data.times.length === 0 ? (
          <div className="rounded-[9px] border border-border bg-muted/40 py-16 text-center text-sm text-text-3">
            暂无数据，请先运行抓取脚本
          </div>
        ) : (
          <>
            <BreadthChart times={data.times} series={data.series} />
            <CategoryTable data={data} />
          </>
        )}
      </div>
    </section>
  )
}
