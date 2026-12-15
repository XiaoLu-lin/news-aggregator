import { useEffect, useState } from 'react'
import { ChevronDown, X } from 'lucide-react'
import { usePreference } from '@/hooks/usePreference'
import { Button, Sheet, SheetContent, SheetBody, SheetDescription, SheetHeader, SheetTitle, Skeleton } from '@/components'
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
      <span className="text-[11px] whitespace-nowrap text-text-3">{label}</span>
      <div className="flex items-baseline gap-1 text-[15px] font-semibold tabular-nums">
        <span className="text-destructive">{left}</span>
        <span className="text-[11px] font-normal text-text-3">:</span>
        <span className="text-fall">{right}</span>
      </div>
    </div>
  )
}

function DayRow({ day: r, activeDate }: Props & { day: MarketSentiment.Item }) {
  return (
    <div
      className={cn(
        'flex items-center gap-3 max-[600px]:gap-1 rounded-[9px] border border-border bg-card px-3 py-2',
        'transition-colors',
        activeDate === r.date
          ? 'border-destructive/40 bg-danger-soft/60'
          : 'hover:bg-hover',
      )}
    >
      <div className="flex w-[68px] max-[600px]:w-11 shrink-0 flex-col gap-0.5">
        <span className="text-[12px] font-semibold tabular-nums text-foreground">
          {r.date.slice(5)}
        </span>
        <span className="text-[11px] tabular-nums text-text-3">{r.date.slice(0, 4)}</span>
      </div>
      <div className="grid min-w-0 flex-1 grid-cols-4 items-center gap-y-1 max-[600px]:grid-cols-2">
        <Pair label="涨跌比" left={r.up_count} right={r.down_count} />
        <Pair label="涨停 : 跌停" left={r.limit_up} right={r.limit_down} />
        <Pair label="涨幅>5% : 跌幅>5%" left={r.up_over_5} right={r.down_over_5} />
        <div className="flex min-w-0 flex-1 flex-col items-center gap-0.5">
          <span className="text-[11px] whitespace-nowrap text-text-3">连板股</span>
          <span className="text-[15px] font-semibold tabular-nums text-foreground">
            {r.consecutive}
          </span>
        </div>
      </div>
    </div>
  )
}

export function MarketSentimentTable({ activeDate }: Props) {
  const [items, setItems] = useState<MarketSentiment.Item[]>([])
  const [collapsed, setCollapsed] = usePreference('sentimentCollapsed', false)
  const [expanded, setExpanded] = useState(false)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)

  async function load() {
    setFailed(false)
    setLoading(true)
    try {
      const result = await fetchMarketSentiment(30)
      const rows = result.data.data?.items
      if (!Array.isArray(rows)) throw new Error('缺少市场情绪数据')
      setItems(rows)
    } catch {
      setFailed(true)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void load() }, [])

  return (
    <section className="shrink-0 pt-3">
      <div className="flex items-center justify-between gap-2">
        <Button size="none" variant="ghost" className="text-base font-semibold text-foreground"
          aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}>
          市场情绪
          <ChevronDown className={cn('size-4 transition-transform', collapsed && '-rotate-90')} />
        </Button>
        <span className="mr-auto text-xs text-text-2 max-sm:hidden">全市场 A 股 · 已剔除 ST / 北交所</span>
        {items.length > DEFAULT_ROWS && (
          <Button variant="link" size="xs" onClick={() => setExpanded(true)}>展开全部 {items.length} 天</Button>
        )}
      </div>
      {!collapsed && (
        <div className="mt-2 max-h-[30dvh] space-y-2 overflow-y-auto">
          {loading ? <Skeleton className="h-36 w-full" /> : failed ? (
            <div className="flex items-center justify-center gap-3 py-3 text-sm" role="alert">
              市场情绪加载失败 <Button size="xs" onClick={() => void load()}>重试</Button>
            </div>
          ) : !items.length ? <p className="py-3 text-center text-sm text-text-2">暂无数据</p> :
            items.slice(-DEFAULT_ROWS).map(day => <DayRow key={day.date} day={day} activeDate={activeDate} />)}
        </div>
      )}
      <Sheet open={expanded} onOpenChange={setExpanded}>
        <SheetContent className="w-[760px]">
          <SheetHeader>
            <div>
              <SheetTitle>市场情绪 · 最近 {items.length} 个交易日</SheetTitle>
              <SheetDescription>按交易日倒序排列，已剔除 ST 和北交所</SheetDescription>
            </div>
            <Button size="icon" variant="ghost" aria-label="收起" onClick={() => setExpanded(false)}><X className="size-4" /></Button>
          </SheetHeader>
          <SheetBody className="space-y-2">
            {items.slice().reverse().map(day => <DayRow key={day.date} day={day} activeDate={activeDate} />)}
          </SheetBody>
        </SheetContent>
      </Sheet>
    </section>
  )
}
