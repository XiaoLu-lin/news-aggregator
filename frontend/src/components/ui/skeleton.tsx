import { cn } from '@/lib/utils'

/** 加载占位块。专用骨架色 + 左右扫光，明暗主题都跟随。 */
function Skeleton({ className, ...props }: React.ComponentProps<'div'>) {
  return (
    <div
      data-slot="skeleton"
      className={cn(
        'animate-skeleton rounded-[5px] bg-skeleton bg-[length:200%_100%] bg-[linear-gradient(90deg,var(--skeleton)_25%,var(--skeleton-shine)_50%,var(--skeleton)_75%)]',
        className,
      )}
      {...props}
    />
  )
}

export { Skeleton }
