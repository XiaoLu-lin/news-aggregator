import { useEffect, useState } from 'react'
import { Plus } from 'lucide-react'
import { Badge, Button, Card, EmptyState, Skeleton, Table, TableBody, TableCell, TableHead, TableHeader, TableRow, toast } from '@/components'
import { fetchRelayConfig, saveRelaySource, saveRelayTarget, testRelayTarget } from '@/api-services/modules/admin'
import { alreadyReported, isCancelled } from '@/utils/request'
import { AdminPageHeader, AdminPagination, TextField } from '../components'
import { SourceDialog, TargetDialog } from './components'

type Mode = 'source' | 'target'
type Editing = { kind: 'source'; row: Admin.RelaySource | null } | { kind: 'target'; row: Admin.RelayTarget | null }

const PAGE_SIZE = 15
const EMPTY_CONFIG: Admin.RelayConfig = { sources: [], targets: [] }

function formatTime(seconds: number) {
  return seconds ? new Date(seconds * 1000).toLocaleString('zh-CN', { hour12: false }) : '暂无'
}

export function AdminRssRelayPage() {
  const [mode, setMode] = useState<Mode>('source')
  const [config, setConfig] = useState(EMPTY_CONFIG)
  const [editing, setEditing] = useState<Editing | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [saving, setSaving] = useState(false)
  const [testingId, setTestingId] = useState<string | null>(null)
  const [keyword, setKeyword] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)

  const load = async () => {
    setLoading(true)
    setError(false)
    try {
      const response = await fetchRelayConfig.fetch()
      if (response.data.data) setConfig(response.data.data)
      else setError(true)
    } catch (err) {
      if (!isCancelled(err)) setError(true)
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { void load() }, [])

  const reset = () => {
    setKeyword('')
    setQuery('')
    setPage(1)
  }
  const selectMode = (next: Mode) => {
    setMode(next)
    reset()
  }
  const save = async (input: Admin.RelaySourceInput | Admin.RelayTargetInput) => {
    setSaving(true)
    try {
      const response = 'url' in input ? await saveRelaySource.fetch(input) : await saveRelayTarget.fetch(input)
      if (!response.data.data) return
      setConfig(response.data.data)
      if (!editing?.row) reset()
      setEditing(null)
      toast.success('配置已保存')
    } catch (err) {
      if (!alreadyReported(err)) toast.error('保存失败')
    } finally {
      setSaving(false)
    }
  }

  const sendTest = async (target: Admin.RelayTarget) => {
    setTestingId(target.id)
    try {
      const response = await testRelayTarget.fetch(target.id)
      const result = response.data.data
      const missing = result?.missing ?? []
      const suffix = missing.length ? `，${missing.join('、')}暂无历史消息` : ''
      toast.success(`已发送 ${result?.sent ?? 0} 条测试消息到「${target.name}」${suffix}`)
    } catch (err) {
      if (!alreadyReported(err)) toast.error((err as Error).message || '测试发送失败')
    } finally {
      setTestingId(null)
    }
  }

  const names = new Map(config.sources.map((source) => [source.id, source.name]))
  const sourceRows = config.sources.filter((source) => (
    [source.name, source.url].some((text) => text.toLowerCase().includes(query))
  ))
  const targetRows = config.targets.filter((target) => (
    [target.name, target.webhook_masked, ...target.source_ids.map((id) => names.get(id) ?? '')]
      .some((text) => text.toLowerCase().includes(query))
  ))
  const total = mode === 'source' ? sourceRows.length : targetRows.length
  const currentPage = Math.min(page, Math.max(1, Math.ceil(total / PAGE_SIZE)))
  const offset = (currentPage - 1) * PAGE_SIZE

  return (
    <div className="flex h-full min-h-0 w-full flex-col overflow-hidden px-5 py-5">
      <AdminPageHeader title="RSS 转发" className="static shrink-0" />
      {error ? <EmptyState tone="danger" text="加载 RSS 转发配置失败" action={<Button onClick={() => void load()}>重试</Button>} />
        : loading ? <Skeleton className="h-56 w-full" /> : (
        <>
          <div role="group" aria-label="RSS 转发配置" className="mb-4 flex shrink-0 flex-wrap gap-2">
            <Button variant={mode === 'source' ? 'default' : 'outline'} aria-pressed={mode === 'source'}
              onClick={() => selectMode('source')}>RSS 源</Button>
            <Button variant={mode === 'target' ? 'default' : 'outline'} aria-pressed={mode === 'target'}
              onClick={() => selectMode('target')}>飞书目标</Button>
          </div>
          <Card className="flex min-h-0 flex-col overflow-hidden">
            <form className="flex shrink-0 flex-wrap items-end gap-3 border-b border-border p-4" onSubmit={(event) => {
              event.preventDefault()
              setQuery(keyword.trim().toLowerCase())
              setPage(1)
            }}>
              <div className="w-full sm:w-64">
                <TextField label={mode === 'source' ? '查找 RSS 源' : '查找飞书目标'} value={keyword}
                  onChange={setKeyword} placeholder={mode === 'source' ? '源名称或订阅地址' : '目标名称、地址尾号或来源'} />
              </div>
              <Button type="submit" className="h-9 rounded-md">查询</Button>
              <Button type="button" variant="ghost" className="h-9 rounded-md" onClick={reset}>重置</Button>
              <Button type="button" variant="default" className="ml-auto h-9 rounded-md"
                disabled={mode === 'target' && !config.sources.length}
                onClick={() => setEditing({ kind: mode, row: null })}>
                <Plus size={14} />{mode === 'source' ? '新增 RSS 源' : '新增飞书目标'}
              </Button>
            </form>
            <Table key={`${mode}:${query}:${currentPage}`} className="min-w-[700px]"
              containerClassName="min-h-0 overflow-auto overscroll-contain">
              <TableHeader className="sticky top-0 z-10 border-b border-border bg-card">
                <TableRow>
                  {(mode === 'source'
                    ? ['源名称', 'RSS 地址', '首页展示', '保留', '采集状态', '操作']
                    : ['目标名称', 'Webhook 地址', '推送源', '启用状态', '最近投递', '操作']
                  ).map((heading, index) => <TableHead key={heading} className={index === 5 ? 'px-4 py-3 text-right' : 'px-4 py-3'}>{heading}</TableHead>)}
                </TableRow>
              </TableHeader>
              <TableBody>
                {mode === 'source' ? sourceRows.slice(offset, offset + PAGE_SIZE).map((source) => (
                  <TableRow key={source.id}>
                    <TableCell className="px-4 py-3 font-medium">{source.name}</TableCell>
                    <TableCell className="max-w-64 px-4"><p className="truncate" title={source.url}>{source.url}</p></TableCell>
                    <TableCell className="px-4"><Badge variant={source.show_on_home ? 'verified' : 'outline'}>{source.show_on_home ? '显示' : '隐藏'}</Badge></TableCell>
                    <TableCell className="px-4">{source.retention_days} 天</TableCell>
                    <TableCell className="max-w-56 px-4">
                      <p className="truncate" title={source.last_error}>
                        {!source.enabled ? '已停用' : source.last_error || (source.last_ok ? '采集成功' : '等待采集')}
                      </p>
                      {!!source.last_ok && <p className="text-text-2">{formatTime(source.last_ok)}</p>}
                    </TableCell>
                    <TableCell className="px-4 text-right"><Button size="sm" aria-label={`编辑 ${source.name}`}
                      onClick={() => setEditing({ kind: 'source', row: source })}>编辑</Button></TableCell>
                  </TableRow>
                )) : targetRows.slice(offset, offset + PAGE_SIZE).map((target) => {
                  const bound = target.source_ids.map((id) => names.get(id) ?? id).join('、')
                  return (
                    <TableRow key={target.id}>
                      <TableCell className="px-4 py-3 font-medium">{target.name}</TableCell>
                      <TableCell className="px-4 font-mono">{target.webhook_masked}</TableCell>
                      <TableCell className="max-w-64 px-4"><p className="truncate" title={bound}>{bound}</p></TableCell>
                      <TableCell className="px-4"><Badge variant={target.enabled ? 'verified' : 'outline'}>{target.enabled ? '已启用' : '已停用'}</Badge></TableCell>
                      <TableCell className="px-4">{target.last_sent ? `${target.last_send_ok ? '成功' : '失败'} · ${formatTime(target.last_sent)}` : '暂无'}</TableCell>
                      <TableCell className="px-4 text-right">
                        <div className="flex justify-end gap-2">
                          <Button size="sm" variant="outline" disabled={testingId === target.id || !target.enabled}
                            onClick={() => void sendTest(target)}>
                            {testingId === target.id ? '发送中…' : '测试发送'}
                          </Button>
                          <Button size="sm" aria-label={`编辑 ${target.name}`}
                            onClick={() => setEditing({ kind: 'target', row: target })}>编辑</Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  )
                })}
                {total === 0 && <TableRow><TableCell colSpan={6} className="px-4 py-9 text-center text-sm text-text-2">
                  {query ? '没有符合条件的记录' : mode === 'source' ? '暂无 RSS 源，点击「新增 RSS 源」开始配置。'
                    : config.sources.length ? '暂无飞书目标。' : '先在「RSS 源」添加订阅，再为它配置飞书目标。'}
                </TableCell></TableRow>}
              </TableBody>
            </Table>
          </Card>
          <div className="shrink-0">
            <AdminPagination page={currentPage} size={PAGE_SIZE} total={total} onChange={setPage} />
          </div>
          {editing?.kind === 'source' && <SourceDialog source={editing.row} saving={saving}
            onClose={() => setEditing(null)} onSave={(source) => void save(source)} />}
          {editing?.kind === 'target' && <TargetDialog target={editing.row} sources={config.sources} saving={saving}
            onClose={() => setEditing(null)} onSave={(target) => void save(target)} />}
        </>
      )}
    </div>
  )
}
