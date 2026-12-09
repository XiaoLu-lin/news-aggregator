import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

/**
 * 输入框。
 *
 * 默认是「无边框」形态：搜索框外面还有一层带图标和清除按钮的胶囊容器，
 * 边框由容器负责，这里只提供排版与聚焦态重置。
 */
function Input({ className, type, ...props }: ComponentProps<'input'>) {
  return (
    <input
      type={type}
      data-slot="input"
      className={cn(
        'h-full w-full min-w-0 border-0 bg-transparent text-[12.5px] text-foreground outline-none',
        'placeholder:text-text-3 disabled:cursor-not-allowed disabled:opacity-50',
        className,
      )}
      {...props}
    />
  )
}

export { Input }
