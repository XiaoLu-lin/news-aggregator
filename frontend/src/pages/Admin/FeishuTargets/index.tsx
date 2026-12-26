import { useEffect, useState } from 'react'
import { Plus } from 'lucide-react'
import { Badge, Button, Card, EmptyState, Skeleton, Table, TableBody, TableCell, TableHead, TableHeader, TableRow, toast } from '@/components'
import { fetchFeishuSettings, fetchSourceOptions, updateFeishuSettings } from '@/api-services/modules/admin'
import { alreadyReported, isCancelled } from '@/utils/request'
import { AdminPageHeader, AdminPagination, TextField } from '../components'
import { TargetDialog } from './components'

const PAGE_SIZE = 15

export function AdminFeishuTargetsPage() {
  const [settings, setSettings] = useState<Admin.FeishuSettings | null>(null)
  const [sources, setSources] = useState<Admin.SourceOption[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [saving, setSaving] = useState(false)
  const [editing, setEditing] = useState<{ target: Admin.FeishuTarget | null } | null>(null)
  const [keyword, setKeyword] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)

  const load = async () => {
    setLoading(true)
    setError(false)
    try {
      const [settingsResponse, sourcesResponse] = await Promise.all([fetchFeishuSettings.fetch(), fetchSourceOptions.fetch()])
      const config = settingsResponse.data.data
      if (!config) {
        setError(true)
        return
      }
      setSettings(config)
      setSources(sourcesResponse.data.data ?? [])
    } catch (err) {
      if (!isCancelled(err)) setError(true)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
  }, [])

  const save = async (target: NonNullable<Admin.FeishuUpdate['target']>) => {
    setSaving(true)
    try {
      const response = await updateFeishuSettings.fetch({ target })
      const saved = response.data.data
      if (!saved) return
      setSettings(saved)
      if (editing && !editing.target) {
        setKeyword('')
        setQuery('')
        setPage(Math.max(1, Math.ceil(saved.targets.length / PAGE_SIZE)))
      }
      setEditing(null)
      toast.success('飞书目标已保存并生效')
    } catch (err) {
      if (!alreadyReported(err)) toast.error((err as Error).message || '保存失败')
    } finally {
      setSaving(false)
    }
  }

  const sourceNames = new Map(sources.map(({ key, name }) => [key, name]))
  const rows = (settings?.targets ?? []).map((target) => {
    const sourceKeys = (target.inherit ? settings?.sources ?? '' : target.sources).split(',').map((key) => key.trim()).filter(Boolean)
    const sourceSummary = sourceKeys.map((key) => sourceNames.get(key) ?? key).join('、') || '全部来源'
    return { target, sourceKeys, sourceSummary }
  }).filter(({ target, sourceKeys, sourceSummary }) =>
    [target.name, target.webhook_masked, sourceSummary, ...sourceKeys].some((text) => text.toLowerCase().includes(query)),
  )
  const currentPage = Math.min(page, Math.max(1, Math.ceil(rows.length / PAGE_SIZE)))
  const visibleRows = rows.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE)

  return (
    <div className="w-full px-5 py-5">
      <AdminPageHeader title="飞书推送目标" />
      {error ? (
        <EmptyState tone="danger" text="加载飞书目标失败" action={<Button onClick={() => void load()}>重试</Button>} />
      ) : loading || !settings ? (
        <Skeleton className="h-56 w-full" />
      ) : (
        <>
          <Card>
            <form className="flex flex-wrap items-end gap-3 border-b border-border p-4" onSubmit={(event) => {
              event.preventDefault()
              setQuery(keyword.trim().toLowerCase())
              setPage(1)
            }}>
              <div className="w-full sm:w-64">
                <TextField label="查找目标" value={keyword} onChange={setKeyword} placeholder="目标名称、地址尾号或推送源" />
              </div>
              <div className="flex flex-wrap gap-2">
                <Button type="submit" className="h-9 rounded-md">查询</Button>
                <Button type="button" variant="ghost" className="h-9 rounded-md" onClick={() => {
                  setKeyword('')
                  setQuery('')
                  setPage(1)
                }}>重置</Button>
              </div>
              <Button type="button" variant="default" className="ml-auto h-9 rounded-md" onClick={() => setEditing({ target: null })}>
                <Plus size={14} /> 新增
              </Button>
            </form>
            <Table className="min-w-[620px]">
              <TableHeader className="border-b border-border bg-muted/30">
                <TableRow>
                  <TableHead className="px-4 py-3">目标名称</TableHead>
                  <TableHead className="px-4">Webhook 地址</TableHead>
                  <TableHead className="px-4">推送源</TableHead>
                  <TableHead className="px-4">状态</TableHead>
                  <TableHead className="px-4 text-right">操作</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {visibleRows.map(({ target, sourceSummary }) => (
                  <TableRow key={target.id}>
                    <TableCell className="px-4 py-3 font-medium">{target.name}</TableCell>
                    <TableCell className="px-4 font-mono text-text-2">{target.webhook_masked || '未配置'}</TableCell>
                    <TableCell className="max-w-72 px-4">
                      {target.inherit && <Badge variant="outline" className="mb-1">通用规则</Badge>}
                      <p className="truncate text-text-2" title={sourceSummary}>{sourceSummary}</p>
                    </TableCell>
                    <TableCell className="px-4">
                      <Badge variant={target.enabled ? 'verified' : 'default'}>{target.enabled ? '已启用' : '已停用'}</Badge>
                    </TableCell>
                    <TableCell className="px-4 text-right">
                      <Button size="sm" aria-label={`编辑 ${target.name}`} onClick={() => setEditing({ target })}>编辑</Button>
                    </TableCell>
                  </TableRow>
                ))}
                {visibleRows.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={5} className="px-4 py-9 text-center text-sm text-text-2">
                      {query ? '没有符合条件的飞书目标' : '暂无飞书目标，点击「新增」开始配置。'}
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </Card>
          <AdminPagination page={currentPage} size={PAGE_SIZE} total={rows.length} onChange={setPage} />
          {editing && (
            <TargetDialog target={editing.target} options={sources} saving={saving}
              onClose={() => setEditing(null)} onSave={(target) => void save(target)} />
          )}
        </>
      )}
    </div>
  )
}
