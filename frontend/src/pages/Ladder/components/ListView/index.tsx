import { Fragment, useMemo, type ReactNode } from 'react'
import { Badge, Skeleton } from '@/components'
import { cn } from '@/lib/utils'
import {
  formatAmount,
  plateChipClass,
  sortStocks,
  type PlateTone,
} from '../../lib/ladder'
import { MiniKline } from '../MiniKline'
import { useStockDrawer } from '../StockDrawerContext'

interface Props {
  data: Lianban.LadderDetail
  sortKey: Lianban.SortKey
  showEliminated: boolean
  selectedPlates: Set<string>
  klineMap: Map<string, Lianban.KlineStock>
  klineLoading: boolean
  tones: Map<string, PlateTone>
}

function Head({ children }: { children: ReactNode }) {
  return (
    <th className="border-b border-border px-2 py-1.5 text-left text-[11px] font-medium whitespace-nowrap text-text-3">
      {children}
    </th>
  )
}

function Cell({
  children,
  className,
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <td
      className={cn(
        'border-b border-border px-2 py-1 text-[12px] whitespace-nowrap tabular-nums',
        className,
      )}
    >
      {children}
    </td>
  )
}

/** 列表视图：按连板梯队分组，每组表头一行，股票行带题材与历史 K 线。 */
export function ListView({
  data,
  sortKey,
  showEliminated,
  selectedPlates,
  klineMap,
  klineLoading,
  tones,
}: Props) {
  const { open } = useStockDrawer()
  const groups = useMemo(
    () =>
      data.groups
        .map((group) => ({
          ...group,
          stocks: (
            sortStocks(group.stocks, sortKey) as Array<
              Lianban.Stock & { bannum: number }
            >
          ).filter(
            (stock) =>
              (showEliminated || stock.status === '成') &&
              (selectedPlates.size === 0 || selectedPlates.has(stock.plate)),
          ),
        }))
        .filter((group) => group.stocks.length > 0),
    [data, sortKey, showEliminated, selectedPlates],
  )

  return (
    <div className="overflow-auto pb-2 [scrollbar-width:thin]">
      <table className="w-full min-w-[1080px] border-collapse">
        <thead className="sticky top-0 z-10 bg-background">
          <tr>
            <Head>名称</Head>
            <Head>涨跌幅</Head>
            <Head>最新价</Head>
            <Head>股票代码</Head>
            <Head>连板</Head>
            <Head>竞价</Head>
            <Head>首封时间</Head>
            <Head>末封时间</Head>
            <Head>封单量</Head>
            <Head>实际换手</Head>
            <Head>实际成交额</Head>
            <Head>成交额</Head>
            <Head>历史K线</Head>
          </tr>
        </thead>
        <tbody>
          {groups.map((group) => (
            <Fragment key={group.bannum}>
              <tr className="bg-[#fff1f0] dark:bg-[#331f1f]">
                <td colSpan={13} className="px-2 py-1">
                  <span className="mr-2 inline-flex size-5 items-center justify-center rounded-[4px] bg-destructive text-[11px] font-semibold text-destructive-foreground">
                    {group.bannum}
                  </span>
                  <span className="text-[12px] font-medium text-destructive">
                    {group.stocks.length}只
                  </span>
                </td>
              </tr>
              {group.stocks.map((stock) => (
                <tr
                  key={stock.code}
                  onClick={() => open(stock.code, stock.name)}
                  className={cn(
                    'cursor-pointer hover:bg-[#eef5ff] dark:hover:bg-[#1b2b3d]',
                    stock.status !== '成' && 'opacity-60',
                  )}
                >
                  <Cell>
                    <div className="font-medium">{stock.name}</div>
                    {stock.plate && (
                      <Badge
                        variant="outline"
                        className={cn(
                          'mt-0.5',
                          plateChipClass(tones.get(stock.plate) ?? 'muted'),
                        )}
                      >
                        {stock.plate}
                      </Badge>
                    )}
                  </Cell>
                  <Cell
                    className={
                      (stock.zf ?? 0) >= 0 ? 'text-destructive' : 'text-[#1a9c6b]'
                    }
                  >
                    {stock.zf == null
                      ? '--'
                      : `${stock.zf > 0 ? '+' : ''}${stock.zf.toFixed(2)}%`}
                  </Cell>
                  <Cell>{stock.close ?? '--'}</Cell>
                  <Cell className="text-text-2">{stock.code}</Cell>
                  <Cell className="font-medium text-[#2f7fd1] dark:text-[#8abcf5]">
                    {group.bannum}板
                  </Cell>
                  <Cell>{stock.open ?? '--'}</Cell>
                  <Cell className="text-text-2">{stock.ftime ?? '--'}</Cell>
                  <Cell className="text-text-2">{stock.etime ?? '--'}</Cell>
                  <Cell>{formatAmount(stock.fund)}</Cell>
                  <Cell>
                    {stock.realhs == null ? '--' : `${stock.realhs.toFixed(2)}%`}
                  </Cell>
                  <Cell>{formatAmount(stock.realsz)}</Cell>
                  <Cell>{formatAmount(stock.amount)}</Cell>
                  <Cell className="py-0.5">
                    {klineLoading && !klineMap.has(stock.code) ? (
                      <Skeleton className="h-[44px] w-[120px]" />
                    ) : (
                      <MiniKline points={klineMap.get(stock.code)?.kline ?? []} />
                    )}
                  </Cell>
                </tr>
              ))}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  )
}
