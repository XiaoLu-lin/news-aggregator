import { cn } from '@/lib/utils'

/** 加载占位块。用主题 muted 底色 + 呼吸动画，明暗主题都跟随。 */
function Skeleton({ className, ...props }: React.ComponentProps<'div'>) {
  return (
    <div
      data-slot="skeleton"
      className={cn('animate-pulse rounded-[5px] bg-muted', className)}
      {...props}
    />
  )
}

export { Skeleton }
