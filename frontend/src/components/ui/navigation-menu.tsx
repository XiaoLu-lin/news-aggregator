import * as NavigationMenuPrimitive from '@radix-ui/react-navigation-menu'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

/**
 * 顶部导航菜单。
 *
 * Radix 的 Root 会渲染成 `<nav>`，内部结构是 nav > ul > li > a，
 * 这是导航栏该有的语义（不是 Tabs 的 tablist/tabpanel）。
 */
function NavigationMenu({
  className,
  children,
  ...props
}: ComponentProps<typeof NavigationMenuPrimitive.Root>) {
  return (
    <NavigationMenuPrimitive.Root
      data-slot="navigation-menu"
      className={cn('relative flex max-w-max items-center', className)}
      {...props}
    >
      {children}
    </NavigationMenuPrimitive.Root>
  )
}

function NavigationMenuList({
  className,
  ...props
}: ComponentProps<typeof NavigationMenuPrimitive.List>) {
  return (
    <NavigationMenuPrimitive.List
      data-slot="navigation-menu-list"
      className={cn('flex list-none items-center gap-1', className)}
      {...props}
    />
  )
}

function NavigationMenuItem({
  className,
  ...props
}: ComponentProps<typeof NavigationMenuPrimitive.Item>) {
  return (
    <NavigationMenuPrimitive.Item
      data-slot="navigation-menu-item"
      className={cn('relative', className)}
      {...props}
    />
  )
}

/**
 * 导航链接。
 *
 * 当前项由 Radix 的 `active` 属性驱动（落到 data-active）：
 * 文字加深加粗 + 底部一条 2px 短线作为位置指示，不用胶囊背景。
 * 传 `asChild` 可以让它包住 react-router 的 NavLink，保留 <a> 语义。
 */
function NavigationMenuLink({
  className,
  ...props
}: ComponentProps<typeof NavigationMenuPrimitive.Link>) {
  return (
    <NavigationMenuPrimitive.Link
      data-slot="navigation-menu-link"
      className={cn(
        'relative inline-flex cursor-pointer items-center rounded-md px-2.5 py-1.5 text-[13px] text-text-2',
        'transition-colors outline-none hover:text-foreground',
        'focus-visible:ring-2 focus-visible:ring-ring/40',
        'data-[active]:font-medium data-[active]:text-foreground',
        'data-[active]:after:absolute data-[active]:after:inset-x-2.5 data-[active]:after:-bottom-px',
        'data-[active]:after:h-0.5 data-[active]:after:rounded-full data-[active]:after:bg-primary',
        'data-[active]:after:content-[""]',
        className,
      )}
      {...props}
    />
  )
}

export { NavigationMenu, NavigationMenuItem, NavigationMenuLink, NavigationMenuList }

export const NavigationMenuTrigger = NavigationMenuPrimitive.Trigger
export const NavigationMenuContent = NavigationMenuPrimitive.Content
