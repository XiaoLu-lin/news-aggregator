import { Button, Switch } from '@/components'
import { cn } from '@/lib/utils'
import type { LadderSortKey } from '@/types'
import { SORT_ITEMS } from '../../lib/ladder'

interface Props {
  sortKey: LadderSortKey
  onSortChange: (key: LadderSortKey) => void
  showEliminated: boolean
  onShowEliminatedChange: (value: boolean) => void
}

/** 排序规则 + 淘汰股开关。排序在前端做，切规则不再打后端。 */
export function SortTabs({
  sortKey,
  onSortChange,
  showEliminated,
  onShowEliminatedChange,
}: Props) {
  return (
    <div className="flex flex-wrap items-center gap-1.5 max-[640px]:gap-1">
      <span className="mr-0.5 text-[12px] text-text-3">排序规则</span>
      {SORT_ITEMS.map((item) => (
        <Button
          key={item.key}
          type="button"
          variant="ghost"
          size="xs"
          aria-pressed={sortKey === item.key}
          onClick={() => onSortChange(item.key)}
          className={cn(
            'border',
            sortKey === item.key
              ? 'border-[#f6b8ae] bg-[#fff0f3] text-[#e0442e] dark:border-[#5c2b25] dark:bg-[#3a1d22] dark:text-[#ff9c86]'
              : 'border-transparent text-text-2 hover:text-foreground',
          )}
        >
          {item.label}
        </Button>
      ))}

      <span aria-hidden="true" className="mx-1 h-4 w-px bg-border" />

      <label className="flex cursor-pointer items-center gap-1.5 text-[12px] text-text-2">
        <Switch
          checked={showEliminated}
          onCheckedChange={onShowEliminatedChange}
          aria-label="显示淘汰股"
        />
        显示淘汰股
      </label>
    </div>
  )
}
