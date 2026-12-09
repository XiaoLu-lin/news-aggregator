import { cn } from '@/lib/utils'
import type { ConnStatus } from '@/types'

const LABEL: Record<ConnStatus, string> = {
  live: '实时',
  connecting: '连接中',
  error: '已断开',
}

/** 快讯页的 SSE 连接状态：一个小圆点 + 文案。
 *
 * 用 Fragment 而不是包一层 span，是为了让父容器的 gap 同时作用于圆点和文字。
 */
export function ConnIndicator({ status }: { status: ConnStatus }) {
  return (
    <>
      <span
        className={cn(
          'size-1.5 shrink-0 rounded-full',
          status === 'live' && 'animate-pulse bg-[#16a34a] dark:bg-[#4ade80]',
          status === 'error' && 'animate-pulse bg-destructive',
          status === 'connecting' && 'animate-pulse bg-[#d0a215] dark:bg-[#fbbf24]',
        )}
        aria-hidden="true"
      />
      <span className={cn('text-xs text-text-3', status === 'error' && 'text-destructive')}>
        {LABEL[status]}
      </span>
    </>
  )
}
