import { useEffect, useRef, useState } from 'react'
import { Card, EmptyState, Input, Skeleton, Switch, Button, toast } from '@/components'
import { fetchFeishuSettings, fetchRuntimeParams, fetchSourceOptions, updateFeishuSettings, updateRuntimeParams } from '@/api-services/modules/admin'
import { alreadyReported, isCancelled } from '@/utils/request'
import { cn } from '@/lib/utils'
import { AdminPageHeader } from '../components'

/**
 * 系统配置：飞书群推送的运行期开关。
 *
 * webhook/secret 后端只回掩码；留空表示不改动（PATCH 语义，省略字段保持原值）。
 * 保存后立即推给运行中的 FeishuNotifier，无需重启。
 */
export function AdminSettingsPage() {
  const [settings, setSettings] = useState<Admin.FeishuSettings | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  // 表单草稿：只在用户实际编辑过的字段上发送，其余省略
  const [enabled, setEnabled] = useState(false)
  const [sources, setSources] = useState('')
  const [allSources, setAllSources] = useState('')
  const [onlyImportant, setOnlyImportant] = useState(true)
  const [webhook, setWebhook] = useState('')
  const [secret, setSecret] = useState('')
  const [sourceOptions, setSourceOptions] = useState<Admin.SourceOption[]>([])
  const dirty = useRef(new Set<string>())

  useEffect(() => {
    void fetchSourceOptions.fetch()
      .then((res) => setSourceOptions(res.data.data ?? []))
      .catch(() => undefined) // 拉不到字典时选择器退回文本输入，不阻塞配置页
  }, [])

  const load = async (): Promise<void> => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchFeishuSettings.fetch()
      const s = res.data.data
      if (s) {
        setSettings(s)
        setEnabled(s.enabled)
        setSources(s.sources)
        setAllSources(s.all_sources)
        setOnlyImportant(s.only_important)
        dirty.current.clear()
      }
    } catch (err) {
      if (isCancelled(err)) return
      setError(alreadyReported(err) ? '加载配置失败' : (err as Error).message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [])

  const mark = (key: string) => dirty.current.add(key)

  const save = async (): Promise<void> => {
    const patch: Admin.FeishuUpdate = {}
    if (dirty.current.has('enabled')) patch.enabled = enabled
    if (dirty.current.has('sources')) patch.sources = sources
    if (dirty.current.has('all_sources')) patch.all_sources = allSources
    if (dirty.current.has('only_important')) patch.only_important = onlyImportant
    if (dirty.current.has('webhook') && webhook.trim()) patch.webhook = webhook.trim()
    if (dirty.current.has('secret')) patch.secret = secret.trim()
    if (Object.keys(patch).length === 0) {
      toast.info('没有需要保存的改动')
      return
    }
    setSaving(true)
    try {
      const res = await updateFeishuSettings.fetch(patch)
      if (res.data.data) setSettings(res.data.data)
      setWebhook('')
      setSecret('')
      dirty.current.clear()
      toast.success('配置已保存并生效')
    } catch (err) {
      if (!alreadyReported(err)) toast.error((err as Error).message || '保存失败')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="w-full px-5 py-5">
      <AdminPageHeader title="系统配置" />

      {error ? (
        <EmptyState tone="danger" text={error} action={<Button onClick={() => void load()}>重试</Button>} />
      ) : loading || !settings ? (
        <Skeleton className="h-72 w-full" />
      ) : (
        <Card className="divide-y divide-border">
          <Row label="启用飞书推送" desc="关闭后新快讯不再推送到群">
            <Switch
              checked={enabled}
              aria-label="启用飞书推送"
              onCheckedChange={(v) => { setEnabled(v); mark('enabled') }}
            />
          </Row>

          <Field
            label="Webhook 地址"
            desc={settings.has_webhook ? `已配置（${settings.webhook_masked}），留空保持不变` : '机器人 webhook，含密钥，勿泄露'}
            value={webhook}
            placeholder={settings.has_webhook ? '不修改则留空' : 'https://open.feishu.cn/open-apis/bot/v2/hook/...'}
            type="password"
            onChange={(v) => { setWebhook(v); mark('webhook') }}
          />

          <Field
            label="签名校验密钥"
            desc={settings.has_secret ? '已配置，留空保持不变' : '机器人未开启签名校验可留空'}
            value={secret}
            placeholder="不修改则留空"
            type="password"
            onChange={(v) => { setSecret(v); mark('secret') }}
          />

          <SourcePicker
            label="推送源"
            desc="勾选允许推送的源，一个都不选表示不限源"
            value={sources}
            options={sourceOptions}
            onChange={(v) => { setSources(v); mark('sources') }}
          />

          <SourcePicker
            label="全量推送的源"
            desc="这些源不受「仅加红」限制，全部条目都推"
            value={allSources}
            options={sourceOptions}
            onChange={(v) => { setAllSources(v); mark('all_sources') }}
          />

          <Row label="仅推送加红条目" desc="开启后只有标红的快讯才推送（全量源除外）">
            <Switch
              checked={onlyImportant}
              aria-label="仅推送加红条目"
              onCheckedChange={(v) => { setOnlyImportant(v); mark('only_important') }}
            />
          </Row>

          <div className="flex justify-end gap-2 p-4">
            <Button variant="ghost" onClick={() => void load()} disabled={saving}>重置</Button>
            <Button onClick={() => void save()} disabled={saving}>
              {saving ? '保存中…' : '保存并生效'}
            </Button>
          </div>
        </Card>
      )}

      {!error && <RuntimeParamsCard />}
    </div>
  )
}

const PARAM_FIELDS: { key: keyof Admin.RuntimeParams; label: string; desc: string; min: number; max: number }[] = [
  { key: 'retention_days', label: '快讯保留天数', desc: '清理循环每轮读取，保存后下一轮生效', min: 7, max: 3650 },
  { key: 'visits_retention_days', label: '访问流水保留天数', desc: '每日清理一次', min: 7, max: 3650 },
  { key: 'page_size', label: '快讯默认页大小', desc: '前端首屏拉取的条数', min: 10, max: 500 },
  { key: 'keepalive', label: 'SSE 心跳间隔（秒）', desc: '新连接即时生效', min: 5, max: 120 },
]

/** 系统参数卡：DB 覆盖 env 默认值，保存即热生效（越界值由后端夹紧）。 */
function RuntimeParamsCard() {
  const [draft, setDraft] = useState<Admin.RuntimeParams | null>(null)
  const [saving, setSaving] = useState(false)
  const dirty = useRef(new Set<string>())

  const load = async (): Promise<void> => {
    try {
      const res = await fetchRuntimeParams.fetch()
      if (res.data.data) {
        setDraft(res.data.data)
        dirty.current.clear()
      }
    } catch (err) {
      if (!isCancelled(err)) toast.error('系统参数加载失败')
    }
  }

  useEffect(() => {
    void load()
  }, [])

  const save = async (): Promise<void> => {
    if (!draft) return
    const patch: Partial<Admin.RuntimeParams> = {}
    for (const f of PARAM_FIELDS) {
      if (!dirty.current.has(f.key)) continue
      const num = Number(draft[f.key])
      if (!Number.isInteger(num)) {
        toast.error(`「${f.label}」需要整数`)
        return
      }
      patch[f.key] = num
    }
    if (Object.keys(patch).length === 0) {
      toast.info('没有需要保存的改动')
      return
    }
    setSaving(true)
    try {
      const res = await updateRuntimeParams.fetch(patch)
      if (res.data.data) setDraft(res.data.data)
      dirty.current.clear()
      toast.success('参数已保存并生效')
    } catch (err) {
      if (!alreadyReported(err)) toast.error((err as Error).message || '保存失败')
    } finally {
      setSaving(false)
    }
  }

  if (!draft) {
    return <Skeleton className="mt-4 h-40 w-full" />
  }
  return (
    <Card className="mt-4 p-4">
      <h3 className="text-sm font-semibold">系统参数</h3>
      <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {PARAM_FIELDS.map((f) => (
          <div key={f.key}>
            <p className="mb-1 text-xs font-medium">{f.label}</p>
            <Input
              type="number"
              min={f.min}
              max={f.max}
              value={String(draft[f.key])}
              onChange={(e) => {
                setDraft({ ...draft, [f.key]: Number(e.target.value) })
                dirty.current.add(f.key)
              }}
            />
            <p className="mt-1 text-xs text-text-2">{f.min}-{f.max}，{f.desc}</p>
          </div>
        ))}
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="ghost" size="xs" onClick={() => void load()} disabled={saving}>重置</Button>
        <Button size="xs" onClick={() => void save()} disabled={saving}>
          {saving ? '保存中…' : '保存并生效'}
        </Button>
      </div>
    </Card>
  )
}

function Row({ label, desc, children }: { label: string; desc: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 p-4">
      <div>
        <p className="text-sm font-medium">{label}</p>
        <p className="mt-0.5 text-xs text-text-2">{desc}</p>
      </div>
      {children}
    </div>
  )
}

function Field({
  label, desc, value, onChange, placeholder, type = 'text',
}: {
  label: string
  desc: string
  value: string
  onChange: (v: string) => void
  placeholder?: string
  type?: string
}) {
  return (
    <div className="p-4">
      <p className="text-sm font-medium">{label}</p>
      <p className="mb-2 mt-0.5 text-xs text-text-2">{desc}</p>
      <Input type={type} value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
    </div>
  )
}

/**
 * 源多选：胶囊点选，值仍是逗号分隔的源键（与后端契约一致）。
 * 字典拉不到时退回手输，已保存但源已删除的键也渲染出来供移除。
 */
function SourcePicker({
  label, desc, value, options, onChange,
}: {
  label: string
  desc: string
  value: string
  options: Admin.SourceOption[]
  onChange: (next: string) => void
}) {
  const selected = value.split(',').map((s) => s.trim()).filter(Boolean)
  const merged = [...options]
  for (const key of selected) {
    if (!merged.some((o) => o.key === key)) merged.push({ key, name: key })
  }
  if (merged.length === 0) {
    return <Field label={label} desc={desc} value={value} onChange={onChange} placeholder="eastmoney,cls" />
  }
  const toggle = (key: string) => {
    const next = selected.includes(key) ? selected.filter((k) => k !== key) : [...selected, key]
    onChange(next.join(','))
  }
  return (
    <div className="p-4">
      <p className="text-sm font-medium">{label}</p>
      <p className="mb-2 mt-0.5 text-xs text-text-2">{desc}</p>
      <div className="flex flex-wrap gap-1.5">
        {merged.map((o) => {
          const on = selected.includes(o.key)
          return (
            <Button
              key={o.key}
              size="xs"
              variant={on ? 'soft' : 'outline'}
              aria-pressed={on}
              className={cn(on && 'font-medium')}
              onClick={() => toggle(o.key)}
            >
              {o.name}
            </Button>
          )
        })}
      </div>
    </div>
  )
}
