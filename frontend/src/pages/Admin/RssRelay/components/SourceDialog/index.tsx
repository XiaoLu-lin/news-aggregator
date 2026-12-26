import { useState } from 'react'
import { Button, Dialog, DialogContent, DialogDescription, DialogTitle, Input, toast } from '@/components'
import { previewRelaySource } from '@/api-services/modules/admin'
import { alreadyReported } from '@/utils/request'
import { controlClass, FormActions, FormField, SwitchField, TextField } from '../../../components'

export function SourceDialog({ source, saving, onClose, onSave }: {
  source: Admin.RelaySource | null
  saving: boolean
  onClose: () => void
  onSave: (source: Admin.RelaySourceInput) => void
}) {
  const [draft, setDraft] = useState<Admin.RelaySourceInput>(() => source ?? {
    id: crypto.randomUUID(), name: '', url: '', interval: 10, retention_days: 7,
    enabled: true, show_on_home: false,
  })
  const [checking, setChecking] = useState(false)
  const [preview, setPreview] = useState<Admin.RelayPreviewItem[] | null>(null)

  const check = async () => {
    setChecking(true)
    setPreview(null)
    try {
      const response = await previewRelaySource.fetch(draft.url.trim())
      setPreview(response.data.data ?? [])
    } catch (err) {
      if (!alreadyReported(err)) toast.error('订阅解析失败')
    } finally {
      setChecking(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !saving) onClose() }}>
      <DialogContent className="h-[min(620px,calc(100dvh-2rem))]" onPointerDownOutside={(event) => event.preventDefault()}>
        <div className="border-b border-border px-5 py-4">
          <DialogTitle className="text-base font-semibold">{source ? '编辑 RSS 源' : '新增 RSS 源'}</DialogTitle>
          <DialogDescription className="mt-1 text-sm text-text-2">填写 RSS 或 Atom 订阅地址，保存后可用于飞书转发。</DialogDescription>
        </div>
        <form className="flex min-h-0 flex-1 flex-col" onSubmit={(event) => {
          event.preventDefault()
          if (!saving && !checking && draft.name.trim() && draft.url.trim()) onSave(draft)
        }}>
          <fieldset disabled={saving || checking} className="grid min-h-0 min-w-0 flex-1 content-start gap-4 overflow-y-auto px-5 py-4">
            <TextField label="源名称" value={draft.name} maxLength={64} placeholder="例如：技术周报"
              onChange={(name) => setDraft({ ...draft, name })} />
            <TextField label="RSS 地址" type="url" value={draft.url} maxLength={1000} placeholder="https://example.com/feed.xml"
              onChange={(url) => { setPreview(null); setDraft({ ...draft, url }) }} />
            <div>
              <Button type="button" disabled={!draft.url.trim()} onClick={() => void check()}>{checking ? '解析中…' : '测试解析'}</Button>
              {preview && (
                <div className="mt-2 rounded-md border border-border bg-muted/30 px-3 py-2 text-sm">
                  {preview.length ? <ul className="list-disc space-y-1 pl-4">
                    {preview.map((item, index) => <li key={`${item.ctime}-${index}`}>{item.title || '无标题'}</li>)}
                  </ul> : <p>订阅源暂无可预览条目。</p>}
                </div>
              )}
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <FormField label="采集间隔（秒）" hint="默认 10 秒，最短 10 秒。">
                {(id) => <Input id={id} className={controlClass} type="number" min={10} max={86400} required
                  value={draft.interval || ''} onChange={(event) => setDraft({ ...draft, interval: Number(event.target.value) })} />}
              </FormField>
              <FormField label="消息保留（天）" hint="只清理本地消息，已发到飞书的卡片照常保留。">
                {(id) => <Input id={id} className={controlClass} type="number" min={1} max={365} required
                  value={draft.retention_days || ''} onChange={(event) => setDraft({ ...draft, retention_days: Number(event.target.value) })} />}
              </FormField>
              <SwitchField label="启用采集" checked={draft.enabled} onChange={(enabled) => setDraft({ ...draft, enabled })} />
              <SwitchField label="在首页展示" checked={draft.show_on_home} onChange={(show_on_home) => setDraft({ ...draft, show_on_home })} />
            </div>
          </fieldset>
          <FormActions>
            <Button type="button" variant="ghost" disabled={saving} onClick={onClose}>取消</Button>
            <Button type="submit" variant="default" disabled={saving || checking || !draft.name.trim() || !draft.url.trim()}>
              {saving ? '保存中…' : '保存源'}
            </Button>
          </FormActions>
        </form>
      </DialogContent>
    </Dialog>
  )
}
