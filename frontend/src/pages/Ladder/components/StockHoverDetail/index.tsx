import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { createPortal } from 'react-dom'
import { Badge } from '@/components'
import { cn } from '@/lib/utils'
import { formatAmount } from '../../lib/ladder'

/** 悬浮详情需要的股票字段，调用方只传值不管浮层怎么显示。 */
export interface StockHoverInfo {
  name: string
  code: string
  market?: string
  bannum: number
  /** 板型标记：一字 / T字 / 炸 / 硬板 / 回封 / 长腿 / 分歧 */
  tag: string
  plate: string
  zf: number | null
  ftime: string | null
  etime: string | null
  fund: number | null
  amount: number | null
  realsz: number | null
  realhs: number | null
}

interface HoverContextValue {
  show: (info: StockHoverInfo, anchor: HTMLElement) => void
  hide: () => void
}

const HoverContext = createContext<HoverContextValue | null>(null)

/** 子组件调 show/hide 上报悬浮，浮层由 Provider 统一管理。 */
export function useStockHover(): HoverContextValue {
  const ctx = useContext(HoverContext)
  if (!ctx) throw new Error('useStockHover 必须在 StockHoverProvider 内使用')
  return ctx
}

const WIDTH = 292
const HEIGHT = 180

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex min-w-0 items-baseline justify-between gap-2">
      <span className="shrink-0 text-text-3">{label}</span>
      <span className="truncate tabular-nums" title={value}>
        {value}
      </span>
    </div>
  )
}

/**
 * 页面级单例浮层。
 *
 * 之前每只股票各渲染一个 Portal + 一对事件监听，单日 160+ 只、多日 400+ 只
 * 会拖慢列表；现在整页只有一个浮层，股票卡只上报 hover 信息。
 * 浮层挂在 body（脱离触发卡片的 transform），位置按触发元素算并夹在视口内。
 */
export function StockHoverProvider({ children }: { children: ReactNode }) {
  const [info, setInfo] = useState<StockHoverInfo | null>(null)
  const [visible, setVisible] = useState(false)
  const [position, setPosition] = useState({ top: 0, left: 0 })
  const anchorRef = useRef<HTMLElement | null>(null)
  const timerRef = useRef(0)

  const place = useCallback((): void => {
    const anchor = anchorRef.current
    if (!anchor) return
    const rect = anchor.getBoundingClientRect()
    // 左边缘贴着触发元素左边缘，浮层向右展开；右边放不下才翻到左侧
    let left = rect.left
    if (left + WIDTH > window.innerWidth - 8) {
      left = Math.max(8, rect.right - WIDTH)
    }
    let top = rect.bottom + 6
    if (top + HEIGHT > window.innerHeight - 8) {
      top = Math.max(8, rect.top - HEIGHT - 6)
    }
    setPosition({ top, left })
  }, [])

  const show = useCallback(
    (next: StockHoverInfo, anchor: HTMLElement): void => {
      anchorRef.current = anchor
      setInfo(next)
      place()
      // 卡片上浮有 300ms 动画，结束后再校准一次位置
      window.clearTimeout(timerRef.current)
      timerRef.current = window.setTimeout(place, 320)
      setVisible(true)
    },
    [place],
  )

  const hide = useCallback((): void => {
    window.clearTimeout(timerRef.current)
    setVisible(false)
  }, [])

  useEffect(() => () => window.clearTimeout(timerRef.current), [])

  const zfText =
    info?.zf == null ? '--' : `${info.zf > 0 ? '+' : ''}${info.zf.toFixed(2)}%`

  return (
    <HoverContext.Provider value={{ show, hide }}>
      {children}
      {createPortal(
        <div
          role="tooltip"
          style={{ top: position.top, left: position.left }}
          className={cn(
            'pointer-events-none fixed z-50 w-[292px]',
            'rounded-[9px] border border-border bg-popover p-3 text-[11px] leading-5 text-popover-foreground',
            'shadow-[0_12px_32px_-8px_rgba(0,0,0,0.28),0_2px_8px_rgba(0,0,0,0.08)]',
            'transition-[opacity,transform] duration-300 ease-out',
            visible
              ? 'visible translate-y-0 opacity-100'
              : 'invisible translate-y-3 opacity-0',
          )}
        >
          {info && (
            <>
              <div className="flex items-center gap-1.5 pb-1.5">
                <span className="text-[13px] font-semibold">{info.name}</span>
                {info.market && <span className="text-text-3">{info.market}</span>}
                <span className="tabular-nums text-text-3">{info.code}</span>
                <span className="ml-auto shrink-0 font-medium text-destructive">
                  {info.bannum}连板
                </span>
              </div>
              {info.tag && (
                <div className="pb-1.5">
                  <Badge
                    variant="outline"
                    className="border-[#f6b8ae] px-1 text-[#e0442e] dark:border-[#5c2b25] dark:text-[#ff9c86]"
                  >
                    {info.tag}
                  </Badge>
                </div>
              )}
              <div className="grid grid-cols-2 gap-x-4 gap-y-0.5 border-t border-border pt-1.5">
                <Row label="题材" value={info.plate || '--'} />
                <Row label="涨幅" value={zfText} />
                <Row label="首封" value={info.ftime ?? '--'} />
                <Row label="末封" value={info.etime ?? '--'} />
                <Row label="封单" value={formatAmount(info.fund)} />
                <Row label="成交额" value={formatAmount(info.amount)} />
                <Row label="实际流通" value={formatAmount(info.realsz)} />
                <Row
                  label="实际换手"
                  value={info.realhs == null ? '--' : `${info.realhs.toFixed(2)}%`}
                />
              </div>
            </>
          )}
        </div>,
        document.body,
      )}
    </HoverContext.Provider>
  )
}
