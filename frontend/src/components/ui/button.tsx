import { Slot } from '@radix-ui/react-slot'
import { cva, type VariantProps } from 'class-variance-authority'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

/**
 * 按钮。
 *
 * 尺寸和圆角按项目原样式定制（原按钮都是 24–30px 高的胶囊），
 * 而不是沿用 shadcn 默认的 h-9 方角——否则整站按钮会突然变大变方。
 *
 * 另外收编了两个「导航类」变体，把原先散在页面里的样式集中到这里：
 *   tab —— 顶栏水平导航（选中态白底浮起）
 *   nav —— 左侧竖排筛选（选中态浅灰底，窄屏自动转胶囊）
 * 选中与否由 `active` 属性控制，落到 DOM 上是 `data-active`。
 */
const buttonVariants = cva(
  'inline-flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap font-medium transition-colors outline-none select-none disabled:pointer-events-none disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-ring/40',
  {
    variants: {
      variant: {
        default: 'bg-primary text-primary-foreground hover:bg-primary/90',
        outline:
          'border border-border bg-background text-muted-foreground hover:border-input hover:text-foreground',
        ghost: 'text-text-3 hover:text-link',
        soft: 'border border-[#dce6f2] bg-[#f5f9fd] text-ring hover:border-[#b9d3ed] hover:bg-[#e8f1fb]',
        destructive: 'bg-destructive text-destructive-foreground hover:bg-destructive/90',
        link: 'text-ring underline-offset-4 hover:underline',
        tab: 'rounded-full text-text-2 hover:text-foreground data-[active]:bg-background data-[active]:font-medium data-[active]:text-foreground data-[active]:shadow-[0_1px_3px_rgba(16,24,40,0.08)]',
        nav: 'justify-start rounded-md text-text-2 hover:bg-hover hover:text-foreground data-[active]:bg-[#f1f3f6] data-[active]:font-medium data-[active]:text-foreground',
      },
      size: {
        none: '',
        xs: 'h-6 rounded-full px-2 text-xs',
        sm: 'h-7 rounded-full px-3 text-xs',
        default: 'h-[30px] rounded-full px-3.5 text-[12.5px]',
        icon: 'size-7 rounded-full',
        tab: 'h-auto px-3.5 py-[5px] text-[12.5px] leading-[1.4] max-[820px]:px-2.5 max-[640px]:px-2 max-[640px]:text-xs',
        nav: 'h-auto w-full px-2.5 py-1 text-[13px] font-normal max-[820px]:w-auto max-[820px]:shrink-0 max-[820px]:rounded-full max-[820px]:border max-[820px]:border-border max-[820px]:px-2.5 max-[820px]:data-[active]:border-primary max-[820px]:data-[active]:bg-primary max-[820px]:data-[active]:text-primary-foreground',
      },
    },
    defaultVariants: { variant: 'outline', size: 'default' },
  },
)

function Button({
  className,
  variant,
  size,
  asChild = false,
  active = false,
  ...props
}: ComponentProps<'button'> &
  VariantProps<typeof buttonVariants> & { asChild?: boolean; active?: boolean }) {
  const Comp = asChild ? Slot : 'button'
  return (
    <Comp
      data-slot="button"
      data-active={active || undefined}
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    />
  )
}

export { Button, buttonVariants }
