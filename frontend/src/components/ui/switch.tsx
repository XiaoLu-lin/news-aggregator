import * as SwitchPrimitive from '@radix-ui/react-switch'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

/** 开关。尺寸沿用项目原样式（34×20 的胶囊 + 14px 圆形滑块）。 */
function Switch({ className, ...props }: ComponentProps<typeof SwitchPrimitive.Root>) {
  return (
    <SwitchPrimitive.Root
      data-slot="switch"
      className={cn(
        'peer inline-flex h-5 w-[34px] shrink-0 cursor-pointer items-center rounded-full border border-input bg-[#f1f3f6] transition-colors outline-none',
        'focus-visible:ring-2 focus-visible:ring-ring/40 disabled:cursor-not-allowed disabled:opacity-50',
        'data-[state=checked]:border-primary data-[state=checked]:bg-primary',
        className,
      )}
      {...props}
    >
      <SwitchPrimitive.Thumb
        data-slot="switch-thumb"
        className={cn(
          'pointer-events-none block size-3.5 rounded-full bg-white shadow-sm transition-transform',
          'data-[state=unchecked]:translate-x-[2px] data-[state=checked]:translate-x-[14px]',
        )}
      />
    </SwitchPrimitive.Root>
  )
}

export { Switch }
