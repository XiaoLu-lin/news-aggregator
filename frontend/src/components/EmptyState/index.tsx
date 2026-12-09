import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

interface Props {
  text: string
  hint?: string
  action?: ReactNode
  /** 错误提示用 danger（红色），其余用 muted。 */
  tone?: 'muted' | 'danger'
  className?: string
}

/**
 * 列表区的加载 / 空 / 错误占位。
 *
 * 原来每个页面都手写 `py-16 text-center text-[13px] text-text-3`，
 * 抽出来后间距、字号只有一处定义；需要重试按钮时传 action。
 */
export function EmptyState({ text, hint, action, tone = 'muted', className }: Props) {
  return (
    <div className={cn('px-4 py-16 text-center', className)}>
      <p
        className={cn(
          'text-[13px] leading-[1.7]',
          tone === 'danger' ? 'text-destructive' : 'text-text-3',
        )}
      >
        {text}
      </p>
      {hint && <p className="mt-1 text-xs text-text-3">{hint}</p>}
      {action && <div className="mt-3.5 flex justify-center">{action}</div>}
    </div>
  )
}
