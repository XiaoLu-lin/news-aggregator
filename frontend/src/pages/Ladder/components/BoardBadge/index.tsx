import { cn } from '@/lib/utils'

interface Props {
  bannum: number
  /** 多日矩阵列多，用更窄的版本 */
  compact?: boolean
}

/** 梯队左侧徽标：高位暖橙、2 板浅蓝、首板灰；高度由父级 flex 拉伸。 */
export function BoardBadge({ bannum, compact = false }: Props) {
  const tone =
    bannum >= 4
      ? 'bg-[#ffede4] text-[#ef5a32] dark:bg-[#3d211a] dark:text-[#ff9c7c]'
      : bannum === 3
        ? 'bg-[#fff5e3] text-[#e08a22] dark:bg-[#3a2d19] dark:text-[#ffbf70]'
        : bannum === 2
          ? 'bg-[#e9f3ff] text-[#2f7fd1] dark:bg-[#1b2b3d] dark:text-[#8abcf5]'
          : 'bg-muted text-foreground'

  return (
    <div
      className={cn(
        'flex shrink-0 flex-col items-center justify-center rounded-[7px]',
        compact ? 'w-[46px] py-1' : 'w-[58px] py-2',
        tone,
      )}
    >
      <span
        className={cn(
          'leading-none font-semibold tabular-nums',
          compact ? 'text-[17px]' : 'text-[22px]',
        )}
      >
        {bannum}
      </span>
      <span className={cn('opacity-80', compact ? 'mt-0.5 text-[9px]' : 'mt-1 text-[10px]')}>
        连板
      </span>
    </div>
  )
}
