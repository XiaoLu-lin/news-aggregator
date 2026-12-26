import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from '@/components'
import { cn } from '@/lib/utils'

/** 后台页面统一标题栏：吸顶，内容在主区滚动时保持可见。 */
export function AdminPageHeader({ title, className }: { title: string; className?: string }) {
  return (
    <div className={cn(
      'sticky top-0 z-10 -mx-5 -mt-5 mb-4 border-b border-border bg-background/92 px-5 py-3 backdrop-blur-[10px]',
      className,
    )}>
      <h2 className="text-base font-semibold">{title}</h2>
    </div>
  )
}

/** 简单页码分页：总数已知时用，配合后端 page/size。 */
export function AdminPagination({
  page,
  size,
  total,
  onChange,
}: {
  page: number
  size: number
  total: number
  onChange: (page: number) => void
}) {
  const pages = Math.max(1, Math.ceil(total / size))
  if (total === 0) return null
  return (
    <div className="mt-3 flex items-center justify-between text-sm text-text-2">
      <span>共 {total} 条</span>
      <div className="flex items-center gap-1">
        <Button
          variant="outline"
          size="icon"
          aria-label="上一页"
          disabled={page <= 1}
          onClick={() => onChange(page - 1)}
        >
          <ChevronLeft className="size-4" />
        </Button>
        <span className="min-w-16 text-center">
          {page} / {pages}
        </span>
        <Button
          variant="outline"
          size="icon"
          aria-label="下一页"
          disabled={page >= pages}
          onClick={() => onChange(page + 1)}
        >
          <ChevronRight className="size-4" />
        </Button>
      </div>
    </div>
  )
}

export { controlClass, FormActions, FormCard, FormField, pickRules, RuleFields, SwitchField, TextField } from './SettingsForm'
