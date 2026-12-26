import { useId, type ReactNode } from 'react'
import { Card, CardHeader, CardTitle, CardFooter, Input, MultiSelect, Switch } from '@/components'

export function pickRules({ sources, all_sources, only_important }: Admin.FeishuRules): Admin.FeishuRules {
  return { sources, all_sources, only_important }
}

export function RuleFields({ rules, options, onChange, requireSource }: {
  rules: Admin.FeishuRules
  options: Admin.SourceOption[]
  onChange: (rules: Admin.FeishuRules) => void
  requireSource?: boolean
}) {
  return (
    <div className="grid items-start gap-4 sm:grid-cols-2">
      <SourcePicker label="推送源" hint={requireSource ? '至少选择一个要推送到此地址的来源。' : '留空时允许所有源。'}
        emptyText={requireSource ? '请选择推送源' : '全部来源'} value={rules.sources} options={options}
        onChange={(sources) => onChange({ ...rules, sources })} />
      <SwitchField label="仅推送加红条目" checked={rules.only_important}
        onChange={(only_important) => onChange({ ...rules, only_important })} />
      {rules.only_important && (
        <SourcePicker label="全量推送的源" hint="在允许推送的源中，这些源的普通快讯也会发送。"
          emptyText="无全量源" value={rules.all_sources} options={options}
          onChange={(all_sources) => onChange({ ...rules, all_sources })} />
      )}
    </div>
  )
}

export const controlClass = 'h-9 w-full rounded-md border border-border bg-background px-3 text-sm text-foreground outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/20'

export function FormCard({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return (
    <Card>
      <CardHeader className="flex-col items-start gap-1 px-5 pt-4 pb-5">
        <CardTitle><h2>{title}</h2></CardTitle>
        {description && <p className="text-xs text-text-2">{description}</p>}
      </CardHeader>
      {children}
    </Card>
  )
}

export function FormActions({ children }: { children: ReactNode }) {
  return <CardFooter className="justify-end gap-2 border-t border-border px-5 py-3">{children}</CardFooter>
}

export function FormField({ label, hint, children }: {
  label: string
  hint?: string
  children: (id: string) => ReactNode
}) {
  const id = useId()
  return (
    <div className="grid min-w-0 gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">{label}</label>
      {children(id)}
      {hint && <p className="text-xs text-text-2">{hint}</p>}
    </div>
  )
}

export function TextField({ label, hint, value, onChange, placeholder, maxLength, type = 'text' }: {
  label: string
  hint?: string
  value: string
  onChange: (value: string) => void
  placeholder?: string
  maxLength?: number
  type?: string
}) {
  return (
    <FormField label={label} hint={hint}>
      {(id) => <Input id={id} className={controlClass} type={type} value={value}
        placeholder={placeholder} maxLength={maxLength} onChange={(event) => onChange(event.target.value)} />}
    </FormField>
  )
}

export function SwitchField({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <FormField label={label}>
      {(id) => (
        <div className="flex h-9 items-center gap-2">
          <Switch id={id} checked={checked} onCheckedChange={onChange} />
          <span className="text-sm text-text-2">{checked ? '开启' : '关闭'}</span>
        </div>
      )}
    </FormField>
  )
}

function SourcePicker({ label, hint, emptyText, value, options, onChange }: {
  label: string
  hint: string
  emptyText: string
  value: string
  options: Admin.SourceOption[]
  onChange: (next: string) => void
}) {
  const selected = value.split(',').map((key) => key.trim()).filter(Boolean)
  const names = new Map(options.map(({ key, name }) => [key, name]))
  for (const key of selected) {
    if (!names.has(key)) names.set(key, key)
  }

  return (
    <FormField label={label} hint={hint}>
      {(id) => (
        <MultiSelect id={id} label={label} placeholder={emptyText}
          options={Array.from(names, ([key, name]) => ({ value: key, label: name }))}
          value={selected} onChange={(keys) => onChange(keys.join(','))} />
      )}
    </FormField>
  )
}
