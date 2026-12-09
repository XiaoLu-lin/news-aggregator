import { Toaster as Sonner, type ToasterProps } from 'sonner'
import { useTheme } from '@/hooks/useTheme'

/**
 * Toast 容器——shadcn/ui 的 Sonner 封装。
 *
 * shadcn 官方版用 next-themes 取主题，本项目用的是自己的 useTheme()，
 * 所以这里改成从项目主题读，其余结构与 shadcn 保持一致：
 * 把主题、CSS 变量映射交给 Sonner，让弹窗跟随明暗主题与项目配色。
 */
function Toaster({ ...props }: ToasterProps) {
  const { theme } = useTheme()

  return (
    <Sonner
      theme={theme}
      className="toaster group"
      style={
        {
          '--normal-bg': 'var(--popover)',
          '--normal-text': 'var(--popover-foreground)',
          '--normal-border': 'var(--border)',
        } as React.CSSProperties
      }
      {...props}
    />
  )
}

export { Toaster }
