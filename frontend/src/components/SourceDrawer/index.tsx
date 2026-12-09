import { useState } from 'react'
import {
  DndContext,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
} from '@dnd-kit/core'
import { SortableContext, arrayMove, verticalListSortingStrategy } from '@dnd-kit/sortable'
import { Button } from '@/components/ui/button'
import {
  Sheet,
  SheetBody,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import {
  deleteSource,
  patchSource,
  reorderSources,
} from '@/api-services/modules/news'
import type { SourceInfo } from '@/types'
import { AddSourceForm } from './AddSourceForm'
import { SourceItem } from './SourceItem'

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

  // 移动 8px 才算拖拽，避免点开关/删除按钮时误触发
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 8 } }),
  )

  const onDragEnd = async (event: DragEndEvent): Promise<void> => {
    const { active, over } = event
    if (!over || active.id === over.id) return
    const from = sources.findIndex((s) => s.key === active.id)
    const to = sources.findIndex((s) => s.key === over.id)
    if (from < 0 || to < 0) return
    try {
      await reorderSources.fetch({ keys: arrayMove(sources, from, to).map((s) => s.key) })
      await onChanged()
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err))
    }
  }

  const toggle = async (source: SourceInfo): Promise<void> => {
    const next = !source.enabled
    setBusy(source.key)
    try {
      // 采集与显示始终保持一致：使用者只需要「这个源要不要」
      await patchSource.fetch({ key: source.key, enabled: next, visible: next })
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
      await deleteSource.fetch({ key: source.key })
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
          <AddSourceForm onAdded={onChanged} notify={notify} />

          <DndContext
            sensors={sensors}
            collisionDetection={closestCenter}
            onDragEnd={(event) => void onDragEnd(event)}
          >
            <SortableContext
              items={sources.map((s) => s.key)}
              strategy={verticalListSortingStrategy}
            >
              {sources.map((source) => (
                <SourceItem
                  key={source.key}
                  source={source}
                  busy={busy === source.key}
                  onToggle={() => void toggle(source)}
                  onRemove={() => void remove(source)}
                />
              ))}
            </SortableContext>
          </DndContext>
        </SheetBody>
      </SheetContent>
    </Sheet>
  )
}
