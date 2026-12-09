import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import { SOURCE_COLORS, sourceStatus } from '@/lib/source'
import { cn } from '@/lib/utils'
import type { SourceInfo } from '@/types'

interface Props {
  source: SourceInfo
  busy: boolean
  onToggle: () => void
  onRemove: () => void
}

/** 抽屉里的一行源：开关 + 品牌色点 + 名称 + 状态 + 删除。 */
export function SourceItem({ source, busy, onToggle, onRemove }: Props) {
  const tone = sourceStatus(source)

  return (
    <div className="flex items-center gap-2.5 border-b border-border py-3">
      <Switch
        checked={source.enabled}
        disabled={busy}
        onCheckedChange={onToggle}
        aria-label={source.enabled ? `关闭 ${source.name}` : `开启 ${source.name}`}
      />

      <span
        className="size-[7px] shrink-0 rounded-full"
        style={{ background: SOURCE_COLORS[source.key] ?? '#9aa1ac' }}
        aria-hidden="true"
      />

      <span className={cn('flex-1 truncate text-[13.5px]', !source.enabled && 'text-text-3')}>
        {source.name}
      </span>

      <span
        className={cn(
          'shrink-0 text-[11.5px] whitespace-nowrap',
          tone.tone === 'ok' && 'text-[#15803d]',
          tone.tone === 'warn' && 'text-destructive',
          tone.tone === 'off' && 'text-text-3',
        )}
      >
        {tone.label}
      </span>

      {!source.builtin && (
        <Button
          variant="ghost"
          size="xs"
          className="px-1 text-text-3 hover:text-destructive"
          disabled={busy}
          onClick={onRemove}
          title={`删除 ${source.name}`}
        >
          删除
        </Button>
      )}
    </div>
  )
}
