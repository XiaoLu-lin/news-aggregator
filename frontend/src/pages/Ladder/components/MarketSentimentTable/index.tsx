import { useEffect, useState } from 'react'
import { Button, Skeleton } from '@/components'
import { fetchMarketSentiment } from '@/api-services/modules/marketSentiment'
import { cn } from '@/lib/utils'

const DEFAULT_ROWS = 3

interface Props {
  /** 当前选中的交易日（来自天梯页面），用于高亮对应行 */
  activeDate?: string
}

/** 一组对比指标：左红右绿两个数值，配一个总标签。 */
function Pair({
  label,
  left,
  right,
}: {
  label: string
  left: number
  right: number
}) {
  return (
    <div className="flex min-w-0 flex-1 flex-col items-center gap-0.5">
      <span className="text-[10px] whitespace-nowrap text-text-3">{label}</span>
      <div className="flex items-baseline gap-1 text-[15px] font-semibold tabular-nums">
        <span className="text-destructive">{left}</span>
        <span className="text-[11px] font-normal text-text-3">:</span>
        <span className="text-[#1a9c6b]">{right}</span>
      </div>
    </div>
  )
}

/** 市场情绪概览：全市场涨跌家数 / 涨停跌停 / 涨跌分布 / 连板股。 */
export function MarketSentimentTable({ activeDate }: Props) {
  const [items, setItems] = useState<MarketSentiment.Item[]>([])
  const [loading, setLoading] = useState(true)
  const [expanded, setExpanded] = useState(false)

  useEffect(() => {
    fetchMarketSentiment(30)
      .then((res) => setItems((res.data.data as MarketSentiment.Result).items))
      .catch(() => setItems([]))
      .finally(() => setLoading(false))
  }, [])

  const visible = expanded ? items : items.slice(-DEFAULT_ROWS)
  const hasMore = items.length > DEFAULT_ROWS

  return (
    <div className="shrink-0 pt-3 pb-2.5">
      <div className="mb-2 flex items-center justify-between">
        <div className="flex items-baseline gap-2">
          <h3 className="text-[17px] font-semibold">市场情绪</h3>
          <span className="text-[11px] text-text-3">全市场 A 股 · 已剔除 ST / 北交所</span>
        </div>
        {hasMore && (
          <Button
            variant="link"
            size="xs"
            onClick={() => setExpanded((v) => !v)}
            className="h-auto p-0 text-[11px]"
          >
            {expanded ? '收起' : `展开全部 ${items.length} 天`}
          </Button>
        )}
      </div>

      {loading ? (
        <div className="space-y-2">
          {Array.from({ length: DEFAULT_ROWS }, (_, i) => (
            <Skeleton key={i} className="h-[52px] w-full rounded-[9px]" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-[9px] border border-border bg-muted/40 py-4 text-center text-[11px] text-text-3">
          暂无数据
        </div>
      ) : (
        <div className="space-y-2">
          {visible.map((r) => (
            <div
              key={r.date}
              className={cn(
                'flex items-center gap-3 rounded-[9px] border border-border bg-card px-3 py-2',
                'transition-colors',
                activeDate === r.date
                  ? 'border-destructive/40 bg-danger-soft/60'
                  : 'hover:bg-hover',
              )}
            >
              <div className="flex w-[76px] shrink-0 flex-col gap-0.5">
                <span className="text-[12px] font-semibold tabular-nums text-foreground">
                  {r.date.slice(5)}
                </span>
                <span className="text-[10px] tabular-nums text-text-3">{r.date.slice(0, 4)}</span>
              </div>
              <div className="flex min-w-0 flex-1 items-center divide-x divide-border">
                <Pair label="涨跌比" left={r.up_count} right={r.down_count} />
                <Pair label="涨停 : 跌停" left={r.limit_up} right={r.limit_down} />
                <Pair label="涨幅>5% : 跌幅>5%" left={r.up_over_5} right={r.down_over_5} />
                <div className="flex min-w-0 flex-1 flex-col items-center gap-0.5">
                  <span className="text-[10px] whitespace-nowrap text-text-3">连板股</span>
                  <span className="text-[15px] font-semibold tabular-nums text-foreground">
                    {r.consecutive}
                  </span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
