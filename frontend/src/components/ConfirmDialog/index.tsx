import {
  AlertDialog, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'

/**
 * 跨页复用的二次确认弹窗：删除、撤销等不可逆操作用它替代浏览器原生 confirm。
 * onConfirm 里自己做异步；busy 期间禁止关闭与重复提交。
 */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmText = '确认',
  cancelText = '取消',
  danger = false,
  busy = false,
  onConfirm,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  confirmText?: string
  cancelText?: string
  danger?: boolean
  busy?: boolean
  onConfirm: () => void
}) {
  return (
    <AlertDialog
      open={open}
      onOpenChange={(next) => {
        if (!busy) onOpenChange(next)
      }}
    >
      <AlertDialogContent>
        <AlertDialogTitle>{title}</AlertDialogTitle>
        {/* Radix 要求 Content 关联描述；无文案时用隐藏节点兜底，避免控制台告警 */}
        <AlertDialogDescription className={description ? undefined : 'sr-only'}>
          {description || title}
        </AlertDialogDescription>
        <div className="mt-5 flex justify-end gap-2">
          <AlertDialogCancel asChild>
            <Button variant="outline" size="sm" disabled={busy}>
              {cancelText}
            </Button>
          </AlertDialogCancel>
          <Button
            variant={danger ? 'destructive' : 'default'}
            size="sm"
            disabled={busy}
            onClick={() => {
              if (!busy) onConfirm()
            }}
          >
            {busy ? '处理中…' : confirmText}
          </Button>
        </div>
      </AlertDialogContent>
    </AlertDialog>
  )
}
