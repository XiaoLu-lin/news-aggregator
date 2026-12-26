import { useEffect, useRef, useState } from 'react'
import { CardContent, EmptyState, Input, Skeleton, Button, toast } from '@/components'
import { fetchFeishuSettings, fetchRuntimeParams, fetchSourceOptions, updateFeishuSettings, updateRuntimeParams } from '@/api-services/modules/admin'
import { alreadyReported, isCancelled } from '@/utils/request'
import { cn } from '@/lib/utils'
import { PAGE_WIDTH } from '@/lib/layout'
import { AdminPageHeader, controlClass, FormActions, FormCard, FormField, pickRules, RuleFields } from '../components'

export function AdminSettingsPage() {
  return (
    <div className={cn(PAGE_WIDTH, 'py-5')}>
      <AdminPageHeader title="系统配置" />
      <div className="grid gap-4">
        <FeishuSettingsPanel />
        <RuntimeParamsCard />
      </div>
    </div>
  )
}

function FeishuSettingsPanel() {
  const [settings, setSettings] = useState<Admin.FeishuSettings | null>(null)
  const [rules, setRules] = useState<Admin.FeishuRules | null>(null)
  const [sourceOptions, setSourceOptions] = useState<Admin.SourceOption[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchFeishuSettings.fetch()
      if (res.data.data) {
        setSettings(res.data.data)
        setRules(pickRules(res.data.data))
      }
    } catch (err) {
      if (!isCancelled(err)) setError('加载飞书配置失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
    void fetchSourceOptions.fetch()
      .then((res) => setSourceOptions(res.data.data ?? []))
      .catch(() => undefined) // 源字典不可用时仍可编辑已有配置
  }, [])

  const save = async (patch: Admin.FeishuUpdate) => {
    setSaving(true)
    try {
      const res = await updateFeishuSettings.fetch(patch)
      const saved = res.data.data
      if (!saved) return
      setSettings(saved)
      setRules(pickRules(saved))
      toast.success('配置已保存并生效')
    } catch (err) {
      if (!alreadyReported(err)) toast.error((err as Error).message || '保存失败')
    } finally {
      setSaving(false)
    }
  }

  if (error) return <EmptyState tone="danger" text={error} action={<Button onClick={() => void load()}>重试</Button>} />
  if (loading || !settings || !rules) return <Skeleton className="h-72 w-full" />

  const savedRules = pickRules(settings)
  const rulesChanged = rules.sources !== savedRules.sources
    || rules.all_sources !== savedRules.all_sources
    || rules.only_important !== savedRules.only_important
  return (
    <FormCard title="通用推送规则" description="选择「使用通用规则」的飞书地址会跟随这里的配置。">
      <form onSubmit={(event) => {
        event.preventDefault()
        if (rulesChanged && !saving) void save(rules)
      }}>
        <fieldset disabled={saving} className="min-w-0">
          <CardContent className="px-5 pb-5">
            <RuleFields rules={rules} options={sourceOptions} onChange={setRules} />
          </CardContent>
          <FormActions>
            <Button type="submit" variant="default" disabled={saving || !rulesChanged}>保存通用规则</Button>
          </FormActions>
        </fieldset>
      </form>
    </FormCard>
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
    <FormCard title="系统参数">
      <form onSubmit={(event) => { event.preventDefault(); if (!saving) void save() }}>
        <fieldset disabled={saving} className="min-w-0">
          <CardContent className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
            {PARAM_FIELDS.map((field) => (
              <FormField key={field.key} label={field.label} hint={`${field.min}–${field.max}，${field.desc}`}>
                {(id) => (
                  <Input
                    id={id}
                    className={controlClass}
                    type="number"
                    min={field.min}
                    max={field.max}
                    value={String(draft[field.key])}
                    onChange={(event) => {
                      setDraft({ ...draft, [field.key]: Number(event.target.value) })
                      dirty.current.add(field.key)
                    }}
                  />
                )}
              </FormField>
            ))}
          </CardContent>
          <FormActions>
            <Button type="button" variant="ghost" onClick={() => void load()}>重置</Button>
            <Button type="submit" variant="default">{saving ? '保存中…' : '保存系统参数'}</Button>
          </FormActions>
        </fieldset>
      </form>
    </FormCard>
  )
}
