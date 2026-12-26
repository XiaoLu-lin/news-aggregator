import { useState } from 'react'
import { Button, Dialog, DialogContent, DialogDescription, DialogTitle, Select } from '@/components'
import { FormActions, FormField, RuleFields, SwitchField, TextField, pickRules } from '../../../components'

type TargetPatch = NonNullable<Admin.FeishuUpdate['target']>

export function TargetDialog({ target, options, saving, onClose, onSave }: {
  target: Admin.FeishuTarget | null
  options: Admin.SourceOption[]
  saving: boolean
  onClose: () => void
  onSave: (target: TargetPatch) => void
}) {
  const [draft, setDraft] = useState<Admin.FeishuTargetSettings>(() => target ?? {
    id: crypto.randomUUID(),
    name: '',
    enabled: true,
    inherit: false,
    sources: '',
    only_important: false,
    all_sources: '',
  })
  const [webhook, setWebhook] = useState('')
  const [secret, setSecret] = useState('')
  const [clearSecret, setClearSecret] = useState(false)
  const allowsAllSources = Boolean(target && !target.inherit && !target.sources)
  const missingSources = !draft.inherit && !draft.sources && !allowsAllSources
  const canSave = Boolean(draft.name.trim() && (target?.has_webhook || webhook.trim()) && !missingSources)

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}>
      <DialogContent
        className="h-[min(640px,calc(100dvh-2rem))]"
        onPointerDownOutside={(event) => event.preventDefault()}
        onEscapeKeyDown={(event) => {
          if (event.target instanceof Element && event.target.closest('[data-slot="select-trigger"][aria-expanded="true"]')) {
            event.preventDefault()
          }
        }}>
        <div className="border-b border-border px-5 py-4">
          <DialogTitle className="text-base font-semibold">{target ? '编辑飞书目标' : '新增飞书目标'}</DialogTitle>
          <DialogDescription className="mt-1 text-sm text-text-2">设置群机器人地址，并选择要发送到这个群的快讯来源。</DialogDescription>
        </div>
        <form className="flex min-h-0 flex-1 flex-col" onSubmit={(event) => {
          event.preventDefault()
          if (!canSave || saving) return
          onSave({
            ...draft,
            name: draft.name.trim(),
            webhook: webhook.trim() || undefined,
            secret: clearSecret ? '' : secret.trim() || undefined,
          })
        }}>
          <fieldset disabled={saving} className="min-h-0 min-w-0 flex-1 overflow-y-auto">
            <div className="grid gap-4 px-5 py-4">
              <TextField label="目标名称" value={draft.name} maxLength={40} placeholder="例如：RSS 资讯群"
                onChange={(name) => setDraft({ ...draft, name })} />
              <TextField label="Webhook 地址" type="password" value={webhook} maxLength={500} onChange={setWebhook}
                hint={target?.has_webhook ? `已保存 ${target.webhook_masked}，留空保留。` : '粘贴飞书群自定义机器人的 Webhook。'} />
              <div className="grid items-start gap-4 sm:grid-cols-2">
                <TextField label="签名校验密钥" type="password" value={secret} maxLength={200}
                  hint={target?.has_secret ? '已配置，留空保留。' : '机器人启用签名校验时填写。'}
                  onChange={(value) => { setSecret(value); setClearSecret(false) }} />
                {target?.has_secret && <SwitchField label="清除已保存的密钥" checked={clearSecret}
                  onChange={(checked) => { setClearSecret(checked); setSecret('') }} />}
              </div>
              <div className="grid items-start gap-4 border-t border-border pt-4 sm:grid-cols-2">
                <FormField label="推送规则">
                  {(id) => (
                    <Select id={id} label="推送规则" value={draft.inherit ? 'common' : 'custom'}
                      options={[
                        { value: 'custom', label: '指定推送源' },
                        { value: 'common', label: '使用通用规则' },
                      ]}
                      onChange={(mode) => setDraft({ ...draft, inherit: mode === 'common' })} />
                  )}
                </FormField>
                <SwitchField label="启用此地址" checked={draft.enabled}
                  onChange={(enabled) => setDraft({ ...draft, enabled })} />
              </div>
              {!draft.inherit && (
                <RuleFields requireSource={!allowsAllSources} rules={pickRules(draft)} options={options}
                  onChange={(rules) => setDraft({ ...draft, ...rules })} />
              )}
            </div>
          </fieldset>
          <FormActions>
            <Button type="button" variant="ghost" disabled={saving} onClick={onClose}>取消</Button>
            <Button type="submit" variant="default" disabled={!canSave || saving}>{saving ? '保存中…' : '保存目标'}</Button>
          </FormActions>
        </form>
      </DialogContent>
    </Dialog>
  )
}
