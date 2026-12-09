import { useEffect, useRef, useState } from 'react'
import { Badge } from '@/components'
import { cn } from '@/lib/utils'
import { formatAmount } from '../../lib/ladder'

interface Props {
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
 * 股票悬浮详情浮层。
 *
 * 用 fixed 定位但跟随触发元素：鼠标进入时取父元素（group）的位置，
 * 优先贴在它右下方，右侧/下方空间不够就翻到左上方并夹在视口内。
 * 这样既不脱离鼠标太远，也不会被表格的 overflow 容器裁掉。
 */
export function StockHoverDetail({
  name,
  code,
  market,
  bannum,
  tag,
  plate,
  zf,
  ftime,
  etime,
  fund,
  amount,
  realsz,
  realhs,
}: Props) {
  const ref = useRef<HTMLDivElement>(null)
  const [position, setPosition] = useState<{ top: number; left: number } | null>(null)

  useEffect(() => {
    const parent = ref.current?.parentElement
    if (!parent) return
    const onEnter = (): void => {
      const rect = parent.getBoundingClientRect()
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
    }
    parent.addEventListener('mouseenter', onEnter)
    return () => parent.removeEventListener('mouseenter', onEnter)
  }, [])

  const zfText =
    zf == null ? '--' : `${zf > 0 ? '+' : ''}${zf.toFixed(2)}%`

  return (
    <div
      ref={ref}
      role="tooltip"
      style={{ top: position?.top ?? 0, left: position?.left ?? 0 }}
      className={cn(
        'pointer-events-none invisible fixed z-50 w-[292px]',
        'rounded-[9px] border border-border bg-popover p-3 text-[11px] leading-5 text-popover-foreground',
        'shadow-[0_12px_32px_-8px_rgba(0,0,0,0.28),0_2px_8px_rgba(0,0,0,0.08)]',
        'translate-y-3 opacity-0 transition-[opacity,transform] duration-200 ease-out',
        'group-hover:visible group-hover:translate-y-0 group-hover:opacity-100',
      )}
    >
      <div className="flex items-center gap-1.5 pb-1.5">
        <span className="text-[13px] font-semibold">{name}</span>
        {market && <span className="text-text-3">{market}</span>}
        <span className="tabular-nums text-text-3">{code}</span>
        <span className="ml-auto shrink-0 font-medium text-destructive">
          {bannum}连板
        </span>
      </div>
      {tag && (
        <div className="pb-1.5">
          <Badge
            variant="outline"
            className="border-[#f6b8ae] px-1 text-[#e0442e] dark:border-[#5c2b25] dark:text-[#ff9c86]"
          >
            {tag}
          </Badge>
        </div>
      )}
      <div className="grid grid-cols-2 gap-x-4 gap-y-0.5 border-t border-border pt-1.5">
        <Row label="题材" value={plate || '--'} />
        <Row label="涨幅" value={zfText} />
        <Row label="首封" value={ftime ?? '--'} />
        <Row label="末封" value={etime ?? '--'} />
        <Row label="封单" value={formatAmount(fund)} />
        <Row label="成交额" value={formatAmount(amount)} />
        <Row label="实际流通" value={formatAmount(realsz)} />
        <Row label="实际换手" value={realhs == null ? '--' : `${realhs.toFixed(2)}%`} />
      </div>
    </div>
  )
}
