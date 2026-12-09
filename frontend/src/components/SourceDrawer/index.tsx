import { useState } from 'react'
import { Button } from '@/components/ui/button'
import {
  Sheet,
  SheetBody,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { Switch } from '@/components/ui/switch'
import { cn } from '@/lib/utils'
import { deleteSource, patchSource } from '@/service'
import type { SourceInfo } from '@/types'
import { SOURCE_COLORS, sourceStatus } from '@/lib/source'

interface Props {
  open: boolean
  sources: SourceInfo[]
  onClose: () => void
  onChanged: () => void | Promise<void>
  notify: (message: string) => void
}

/**
 * 数据源管理抽屉（Sheet）。
 *
 * 每个源只有一个开关：开 = 采集且显示，关 = 不采集也不显示。
 * 采集间隔属于系统内部参数，不暴露给使用者——由适配器默认值和后端自适应降频决定。
 *
 * Escape 关闭与点遮罩关闭都交给 Radix Dialog，不再手写键盘监听。
 */
export function SourceDrawer({ open, sources, onClose, onChanged, notify }: Props) {
  const [busy, setBusy] = useState<string | null>(null)

  const toggle = async (source: SourceInfo): Promise<void> => {
    const next = !source.enabled
    setBusy(source.key)
    try {
      // 采集与显示始终保持一致：使用者只需要「这个源要不要」
      await patchSource(source.key, { enabled: next, visible: next })
      await onChanged()
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(null)
    }
  }

  const remove = async (source: SourceInfo): Promise<void> => {
    if (!window.confirm(`删除「${source.name}」？历史快讯会保留。`)) {
      return
    }
    setBusy(source.key)
    try {
      await deleteSource(source.key)
      await onChanged()
      notify(`已删除「${source.name}」`)
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(null)
    }
  }

  return (
    <Sheet open={open} onOpenChange={(next) => !next && onClose()}>
      <SheetContent>
        <SheetHeader>
          <div>
            <SheetTitle>数据源</SheetTitle>
            <SheetDescription>关掉的源不再抓取，也不出现在列表里</SheetDescription>
          </div>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="关闭" className="text-sm">
            ✕
          </Button>
        </SheetHeader>

        <SheetBody>
          {sources.map((source) => {
            const tone = sourceStatus(source)
            return (
              <div
                key={source.key}
                className="flex items-center gap-2.5 border-b border-border py-3"
              >
                <Switch
                  checked={source.enabled}
                  disabled={busy === source.key}
                  onCheckedChange={() => void toggle(source)}
                  aria-label={source.enabled ? `关闭 ${source.name}` : `开启 ${source.name}`}
                />

                <span
                  className="size-[7px] shrink-0 rounded-full"
                  style={{ background: SOURCE_COLORS[source.key] ?? '#9aa1ac' }}
                  aria-hidden="true"
                />

                <span
                  className={cn(
                    'flex-1 truncate text-[13.5px]',
                    !source.enabled && 'text-text-3',
                  )}
                >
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
                    disabled={busy === source.key}
                    onClick={() => void remove(source)}
                    title={`删除 ${source.name}`}
                  >
                    删除
                  </Button>
                )}
              </div>
            )
          })}
        </SheetBody>
      </SheetContent>
    </Sheet>
  )
}
