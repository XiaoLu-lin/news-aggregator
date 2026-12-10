import { useEffect, useState } from 'react'
import { Sheet, SheetContent, SheetHeader, SheetTitle } from '@/components'
import { fetchDetail } from '@/api-services/modules/stock'
import { isCancelled } from '@/utils/request'
import { DrawerSkeleton } from './DrawerSkeleton'
import { StockKline } from './StockKline'
import { StockProfile } from './StockProfile'
import { StockTabs } from './StockTabs'

interface Props {
  code: string | null
  name: string
  onClose: () => void
}

/** 股票详情抽屉：上半区简介+K线并排，下半区 Tab 各自滚动，整页不滚动。 */
export function StockDrawer({ code, name, onClose }: Props) {
  const [detail, setDetail] = useState<Stock.StockDetail | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!code) {
      setDetail(null)
      return
    }
    setLoading(true)
    fetchDetail(code)
      .then((res) => {
        setDetail(res.data.data as Stock.StockDetail)
        setLoading(false)
      })
      .catch((err) => {
        // 切股票时旧请求被去重取消，忽略——不能清空刚加载的新数据
        if (isCancelled(err)) return
        setDetail(null)
        setLoading(false)
      })
  }, [code])

  return (
    <Sheet open={Boolean(code)} onOpenChange={(open) => !open && onClose()}>
      <SheetContent
        onOpenAutoFocus={(event) => event.preventDefault()}
        className="w-[840px] max-w-[96vw] gap-0 p-0 outline-none"
      >
        <SheetHeader className="shrink-0 px-4 py-3">
          <SheetTitle className="flex items-center gap-2">
            {name}
            {code && (
              <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-normal text-text-2">
                {code}
              </span>
            )}
          </SheetTitle>
        </SheetHeader>

        {loading || !detail ? (
          <DrawerSkeleton />
        ) : (
          <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
            {/* 上半区固定高度：简介与 K 线并排；窄屏改上下排列 */}
            <div className="grid shrink-0 grid-cols-2 gap-3 border-b border-border px-3 py-2.5 [@media(min-height:960px)]:grid-cols-1">
              <div className="rounded-[9px] border border-border [@media(min-height:960px)]:order-2">
                <StockProfile detail={detail} />
              </div>
              <div className="rounded-[9px] border border-border px-2 py-2 [@media(min-height:960px)]:order-1">
                <h3 className="mb-1 border-l-[3px] border-destructive pl-2 text-[13px] font-semibold">
                  K 线
                </h3>
                <StockKline bars={detail.kline} marks={detail.zt_dt_zb} />
              </div>
            </div>

            {/* 下半区：Tab 头固定，内容在剩余高度内滚动，不撑长整个抽屉 */}
            <StockTabs
              key={detail.code}
              code={detail.code}
              concepts={detail.gn}
              weimai={detail.weimai}
            />
          </div>
        )}
      </SheetContent>
    </Sheet>
  )
}
