import { LayoutGrid, RotateCcw } from 'lucide-react'
import { Badge, Button } from '@/components'
import { cn } from '@/lib/utils'
import { plateChipClass, type PlateRow } from '../../lib/ladder'

interface Props {
  rows: PlateRow[]
  selected: Set<string>
  onToggle: (plate: string) => void
  onReset: () => void
}

/** 热门板块筛选条：数字是该板块的封板成功数，点选可多选。 */
export function PlateChips({ rows, selected, onToggle, onReset }: Props) {
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-1.5">
      <LayoutGrid className="size-3.5 shrink-0 text-text-3" aria-hidden="true" />
      {selected.size > 0 && (
        <Button
          type="button"
          variant="ghost"
          size="xs"
          onClick={onReset}
          title="清除板块筛选，恢复初始状态"
          className="text-text-2"
        >
          <RotateCcw className="size-3" aria-hidden="true" />
          复位
        </Button>
      )}
      {rows.map((row) => {
        const active = selected.has(row.name)
        return (
          <Badge
            key={row.name}
            asChild
            variant="outline"
            className={cn(
              'cursor-pointer select-none transition-shadow',
              plateChipClass(row.tone),
              active && 'ring-1 ring-primary/60',
            )}
          >
            <button
              type="button"
              aria-pressed={active}
              title={`筛选 ${row.name}（${row.count} 只封板）`}
              onClick={() => onToggle(row.name)}
            >
              {row.name}
              <span className="ml-1 tabular-nums opacity-70">{row.count}</span>
            </button>
          </Badge>
        )
      })}
    </div>
  )
}
