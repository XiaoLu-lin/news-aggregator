import { alreadyReported } from '@/utils/request'
import { X } from 'lucide-react'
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
import { Button, ConfirmDialog } from '@/components'
import {
  Sheet,
  SheetBody,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components'
import {
  deleteSource,
  patchSource,
  reorderSources,
} from '@/api-services/modules/news'
import { AddSourceForm } from './AddSourceForm'
import { SourceItem } from './SourceItem'

interface Props {
  open: boolean
  sources: News.SourceItem[]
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
  const [optimistic, setOptimistic] = useState<News.SourceItem[] | null>(null)
  const displayed = optimistic ?? sources
  const [busy, setBusy] = useState<string | null>(null)
  const [confirmDelete, setConfirmDelete] = useState<News.SourceItem | null>(null)

  // 移动 8px 才算拖拽，避免点开关/删除按钮时误触发
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 8 } }),
  )

  const onDragEnd = async (event: DragEndEvent): Promise<void> => {
    const { active, over } = event
    if (busy || optimistic || !over || active.id === over.id) return
    const from = sources.findIndex((s) => s.key === active.id)
    const to = sources.findIndex((s) => s.key === over.id)
    if (from < 0 || to < 0) return
    const next = arrayMove(sources, from, to)
    setOptimistic(next)
    try {
      await reorderSources.fetch({ keys: next.map((s) => s.key) })
      await onChanged()
    } catch (err) {
      if (!alreadyReported(err)) notify(err instanceof Error ? err.message : String(err))
    } finally {
      setOptimistic(null)
    }
  }

  const toggle = async (source: News.SourceItem): Promise<void> => {
    const next = !source.enabled
    setBusy(source.key)
    try {
      // 采集与显示始终保持一致：使用者只需要「这个源要不要」
      await patchSource.fetch({ key: source.key, enabled: next, visible: next })
      await onChanged()
    } catch (err) {
      if (!alreadyReported(err)) notify(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(null)
    }
  }

  const remove = async (): Promise<void> => {
    const source = confirmDelete
    if (!source) return
    setBusy(source.key)
    try {
      await deleteSource.fetch({ key: source.key })
      await onChanged()
      notify(`已删除「${source.name}」`)
      setConfirmDelete(null)
    } catch (err) {
      if (!alreadyReported(err)) notify(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      <Sheet open={open} onOpenChange={(next) => !next && onClose()}>
      <SheetContent>
        <SheetHeader>
          <div>
            <SheetTitle>数据源</SheetTitle>
            <SheetDescription>拖动左侧手柄可调整数据源顺序</SheetDescription>
          </div>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="关闭" className="text-sm">
            <X className="size-3.5" />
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
              items={displayed.map((s) => s.key)}
              strategy={verticalListSortingStrategy}
            >
              {displayed.map((source) => (
                <SourceItem
                  key={source.key}
                  source={source}
                  busy={!!optimistic || busy === source.key}
                  onToggle={() => void toggle(source)}
                  onRemove={() => setConfirmDelete(source)}
                />
              ))}
            </SortableContext>
          </DndContext>
        </SheetBody>
      </SheetContent>
      </Sheet>

      <ConfirmDialog
        open={confirmDelete !== null}
        onOpenChange={(next) => !next && busy !== confirmDelete?.key && setConfirmDelete(null)}
        title={`删除「${confirmDelete?.name ?? ''}」？`}
        description="只移除该源的采集配置，历史快讯会保留。"
        confirmText="删除"
        danger
        busy={busy === confirmDelete?.key}
        onConfirm={() => void remove()}
      />
    </>
  )
}
