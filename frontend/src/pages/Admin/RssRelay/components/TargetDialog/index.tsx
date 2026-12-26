import { useState } from 'react'
import { Button, Dialog, DialogContent, DialogDescription, DialogTitle, MultiSelect } from '@/components'
import { FormActions, FormField, SwitchField, TextField } from '../../../components'

export function TargetDialog({ target, sources, saving, onClose, onSave }: {
  target: Admin.RelayTarget | null
  sources: Admin.RelaySource[]
  saving: boolean
  onClose: () => void
  onSave: (target: Admin.RelayTargetInput) => void
}) {
  const [draft, setDraft] = useState<Admin.RelayTargetInput>(() => target ?? {
    id: crypto.randomUUID(), name: '', source_ids: [], enabled: true,
  })
  const [clearSecret, setClearSecret] = useState(false)
  const canSave = Boolean(draft.name.trim() && (target || draft.webhook?.trim()) && draft.source_ids.length)
  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}>
      <DialogContent className="h-[min(560px,calc(100dvh-2rem))]"
        onPointerDownOutside={(event) => event.preventDefault()}
        onEscapeKeyDown={(event) => {
          if (event.target instanceof Element && event.target.closest('[data-slot="select-trigger"][aria-expanded="true"]')) {
            event.preventDefault()
          }
        }}>
        <div className="border-b border-border px-5 py-4">
          <DialogTitle className="text-base font-semibold">{target ? '编辑转发目标' : '新增转发目标'}</DialogTitle>
          <DialogDescription className="mt-1 text-sm text-text-2">所选来源的新消息将使用默认卡片发送到这个群。</DialogDescription>
        </div>
        <form className="flex min-h-0 flex-1 flex-col" onSubmit={(event) => {
          event.preventDefault()
          if (canSave && !saving) onSave({
            ...draft,
            webhook: draft.webhook?.trim() || undefined,
            secret: clearSecret ? '' : draft.secret?.trim() || undefined,
          })
        }}>
          <fieldset disabled={saving} className="grid min-h-0 min-w-0 flex-1 content-start gap-4 overflow-y-auto px-5 py-4">
            <TextField label="目标名称" value={draft.name} maxLength={64} placeholder="例如：技术资讯群"
              onChange={(name) => setDraft({ ...draft, name })} />
            <TextField label="Webhook 地址" type="password" value={draft.webhook ?? ''} maxLength={500}
              hint={target ? `已保存 ${target.webhook_masked}，留空保留。` : '粘贴飞书群自定义机器人的 Webhook。'}
              onChange={(webhook) => setDraft({ ...draft, webhook })} />
            <TextField label="签名校验密钥" type="password" value={draft.secret ?? ''} maxLength={200}
              hint={target?.has_secret ? '已配置，留空保留。' : '机器人启用签名校验时填写。'}
              onChange={(secret) => { setDraft({ ...draft, secret }); setClearSecret(false) }} />
            <FormField label="推送源" hint="可多选，只显示在本模块添加的 RSS 源。">
              {(id) => <MultiSelect id={id} label="推送源" value={draft.source_ids}
                options={sources.map((source) => ({ value: source.id, label: source.name }))}
                onChange={(source_ids) => setDraft({ ...draft, source_ids })} />}
            </FormField>
            <div className="grid gap-4 sm:grid-cols-2">
              <SwitchField label="启用转发" checked={draft.enabled} onChange={(enabled) => setDraft({ ...draft, enabled })} />
              {target?.has_secret && <SwitchField label="清除已保存的密钥" checked={clearSecret}
                onChange={(checked) => { setClearSecret(checked); setDraft({ ...draft, secret: undefined }) }} />}
            </div>
          </fieldset>
          <FormActions>
            <Button type="button" variant="ghost" disabled={saving} onClick={onClose}>取消</Button>
            <Button type="submit" variant="default" disabled={saving || !canSave}>{saving ? '保存中…' : '保存目标'}</Button>
          </FormActions>
        </form>
      </DialogContent>
    </Dialog>
  )
}
