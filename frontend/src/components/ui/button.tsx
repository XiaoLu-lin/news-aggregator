import { Slot } from '@radix-ui/react-slot'
import { cva, type VariantProps } from 'class-variance-authority'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

/**
 * 按钮。
 *
 * 尺寸和圆角按项目原样式定制（原按钮都是 24–30px 高的胶囊），
 * 而不是沿用 shadcn 默认的 h-9 方角——否则整站按钮会突然变大变方。
 */
const buttonVariants = cva(
  'inline-flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap font-medium transition-colors outline-none select-none disabled:pointer-events-none disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-ring/40',
  {
    variants: {
      variant: {
        default: 'bg-primary text-primary-foreground hover:bg-primary/90',
        outline: 'border border-border bg-background text-muted-foreground hover:border-input hover:text-foreground',
        ghost: 'text-text-3 hover:text-link',
        soft: 'border border-[#dce6f2] bg-[#f5f9fd] text-ring hover:border-[#b9d3ed] hover:bg-[#e8f1fb]',
        destructive: 'bg-destructive text-destructive-foreground hover:bg-destructive/90',
        link: 'text-ring underline-offset-4 hover:underline',
      },
      size: {
        xs: 'h-6 rounded-full px-2 text-xs',
        sm: 'h-7 rounded-full px-3 text-xs',
        default: 'h-[30px] rounded-full px-3.5 text-[12.5px]',
        icon: 'size-7 rounded-full',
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
  ...props
}: ComponentProps<'button'> & VariantProps<typeof buttonVariants> & { asChild?: boolean }) {
  const Comp = asChild ? Slot : 'button'
  return (
    <Comp
      data-slot="button"
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    />
  )
}

export { Button, buttonVariants }
