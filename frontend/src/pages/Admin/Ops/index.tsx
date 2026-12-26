import { useCallback, useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import {
  Badge, Button, Card, EmptyState, Skeleton, Switch,
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow, toast,
} from '@/components'
import {
  fetchAuditLog, fetchOpsPushes, fetchOpsSources, fetchOpsStats, fetchOpsTasks,
  refreshOpsSource, updateSourceEnabled,
} from '@/api-services/modules/admin'
import { alreadyReported, isCancelled } from '@/utils/request'
import { cn } from '@/lib/utils'
import { AdminPageHeader } from '../components'

/**
 * 系统运维：运行概览、源采集健康、任务心跳、推送流水、操作审计。
 * 单页只读为主，写操作只有「重采」与「全局启停」。
 */
export function AdminOpsPage() {
  const [stats, setStats] = useState<Admin.OpsStats | null>(null)
  const [sources, setSources] = useState<Admin.SourceHealth[]>([])
  const [tasks, setTasks] = useState<Admin.TaskState[]>([])
  const [pushes, setPushes] = useState<Admin.PushLogItem[]>([])
  const [audit, setAudit] = useState<Admin.AuditItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busyKey, setBusyKey] = useState<string | null>(null)

  const load = useCallback(async (): Promise<void> => {
    setError(null)
    try {
      const [s, src, t, p, a] = await Promise.all([
        fetchOpsStats.fetch(),
        fetchOpsSources.fetch(),
        fetchOpsTasks.fetch(),
        fetchOpsPushes.fetch({ limit: 50 }),
        fetchAuditLog.fetch({ limit: 50 }),
      ])
      setStats(s.data.data)
      setSources(src.data.data ?? [])
      setTasks(t.data.data ?? [])
      setPushes(p.data.data ?? [])
      setAudit(a.data.data ?? [])
    } catch (err) {
      if (isCancelled(err)) return
      setError(alreadyReported(err) ? '加载运维数据失败' : (err as Error).message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const doRefresh = async (key: string): Promise<void> => {
    setBusyKey(key)
    try {
      await refreshOpsSource.fetch(key)
      toast.success(`已触发「${key}」重新采集`)
      void load()
    } catch (err) {
      if (!alreadyReported(err)) toast.error((err as Error).message || '触发失败')
    } finally {
      setBusyKey(null)
    }
  }

  const toggleEnabled = async (row: Admin.SourceHealth, next: boolean): Promise<void> => {
    setBusyKey(row.key)
    try {
      const res = await updateSourceEnabled.fetch(row.key, next)
      const users = res.data.data?.users ?? 0
      toast.success(`「${row.name}」已${next ? '启用' : '停用'}（影响 ${users} 个用户配置）`)
      void load()
    } catch (err) {
      if (!alreadyReported(err)) toast.error((err as Error).message || '操作失败')
    } finally {
      setBusyKey(null)
    }
  }

  if (error) {
    return (
      <div className="w-full px-5 py-5">
        <AdminPageHeader title="系统运维" />
        <EmptyState tone="danger" text={error} action={<Button onClick={() => void load()}>重试</Button>} />
      </div>
    )
  }
  if (loading || !stats) {
    return (
      <div className="w-full px-5 py-5">
        <AdminPageHeader title="系统运维" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="mt-4 h-64 w-full" />
        <Skeleton className="mt-4 h-48 w-full" />
      </div>
    )
  }

  return (
    <div className="w-full px-5 py-5">
      <AdminPageHeader title="系统运维" />

      <div className="mb-4 flex justify-end">
        <Button variant="outline" size="xs" onClick={() => void load()}>
          <RefreshCw className="size-3" /> 刷新
        </Button>
      </div>

      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <Stat label="快讯总量" value={fmtNum(stats.news_count)} />
        <Stat label="注册用户" value={fmtNum(stats.user_count)} />
        <Stat label="7 日访问" value={fmtNum(stats.visits_7d)} />
        <Stat
          label="7 日推送 成/败"
          value={`${fmtNum(stats.push_ok_7d)} / ${fmtNum(stats.push_fail_7d)}`}
          tone={stats.push_fail_7d > 0 ? 'warn' : 'ok'}
        />
        <Stat label="数据库大小" value={fmtBytes(stats.db_size_bytes)} />
        <Stat label="服务运行" value={fmtDuration(stats.uptime_seconds)} />
        <Stat label="SSE 在线" value={fmtNum(stats.sse_clients)} />
        <Stat label="采集中源" value={fmtNum(stats.collecting_sources)} />
        <Stat
          label="飞书推送"
          value={stats.push_enabled ? `启用（待发送 ${stats.push_pending}）` : '已关闭'}
          tone={stats.push_enabled ? 'ok' : undefined}
        />
      </div>

      <Section title="源采集状态">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-[180px]">源</TableHead>
              <TableHead className="w-[90px]">状态</TableHead>
              <TableHead className="w-[110px]">启用用户</TableHead>
              <TableHead className="w-[130px]">最后成功</TableHead>
              <TableHead className="w-[70px]">连败</TableHead>
              <TableHead>最近错误</TableHead>
              <TableHead className="w-[130px]">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sources.map((row) => (
              <TableRow key={row.key}>
                <TableCell>
                  <span className="font-medium">{row.name}</span>
                  <span className="ml-1.5 text-xs text-text-3">{row.key}</span>
                </TableCell>
                <TableCell><StatusBadge status={row.status} /></TableCell>
                <TableCell className="tabular-nums">{row.enabled} / {row.users}</TableCell>
                <TableCell className="tabular-nums text-text-2">{fmtTime(row.last_ok)}</TableCell>
                <TableCell className={cn('tabular-nums', row.fail_count >= 3 && 'text-destructive')}>
                  {row.fail_count}
                </TableCell>
                <TableCell className="max-w-[320px] truncate text-xs text-text-2" title={row.last_error || undefined}>
                  {row.last_error || '—'}
                </TableCell>
                <TableCell>
                  <div className="flex items-center gap-2">
                    <Button
                      size="xs"
                      variant="outline"
                      disabled={busyKey === row.key}
                      onClick={() => void doRefresh(row.key)}
                    >
                      重采
                    </Button>
                    <Switch
                      checked={row.enabled > 0}
                      aria-label={`${row.name} 全局启停`}
                      disabled={busyKey === row.key}
                      onCheckedChange={(v) => void toggleEnabled(row, v)}
                    />
                  </div>
                </TableCell>
              </TableRow>
            ))}
            {sources.length === 0 && (
              <TableRow><TableCell colSpan={7} className="text-center text-text-3">暂无采集源</TableCell></TableRow>
            )}
          </TableBody>
        </Table>
      </Section>

      <Section title="后台任务">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-[180px]">任务</TableHead>
              <TableHead className="w-[130px]">节奏</TableHead>
              <TableHead className="w-[150px]">最后运行</TableHead>
              <TableHead className="w-[80px]">结果</TableHead>
              <TableHead>错误</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {tasks.map((t) => (
              <TableRow key={t.name}>
                <TableCell className="font-medium">{t.label}</TableCell>
                <TableCell className="text-text-2">{t.cadence}</TableCell>
                <TableCell className="tabular-nums text-text-2">
                  {t.last_run_at ? fmtTime(t.last_run_at) : '尚未运行'}
                </TableCell>
                <TableCell>
                  {t.last_run_at === 0 ? (
                    <Badge variant="outline">待运行</Badge>
                  ) : t.ok ? (
                    <Badge variant="verified">正常</Badge>
                  ) : (
                    <Badge variant="danger">异常</Badge>
                  )}
                </TableCell>
                <TableCell className="max-w-[320px] truncate text-xs text-text-2" title={t.error || undefined}>
                  {t.error || '—'}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>

      <div className="grid gap-4 xl:grid-cols-2">
        <Section title="最近推送">
          <PushTable rows={pushes} />
        </Section>
        <Section title="操作日志">
          <AuditTable rows={audit} />
        </Section>
      </div>
    </div>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Card className="mb-4 p-4">
      <h3 className="mb-3 text-sm font-semibold">{title}</h3>
      {children}
    </Card>
  )
}

function PushTable({ rows }: { rows: Admin.PushLogItem[] }) {
  if (rows.length === 0) {
    return <p className="py-6 text-center text-sm text-text-3">暂无推送记录</p>
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="w-[110px]">时间</TableHead>
          <TableHead className="w-[90px]">源</TableHead>
          <TableHead className="w-[60px]">结果</TableHead>
          <TableHead>目标、标题与原因</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r, i) => (
          <TableRow key={`${r.created_at}-${i}`}>
            <TableCell className="tabular-nums text-text-2">{fmtTime(r.created_at)}</TableCell>
            <TableCell>{r.source_key}</TableCell>
            <TableCell>
              {r.status === 'ok'
                ? <Badge variant="verified">成功</Badge>
                : <Badge variant="danger">失败</Badge>}
            </TableCell>
            <TableCell className="max-w-[360px]">
              <p className="truncate" title={r.headline}>{r.headline || '—'}</p>
              {r.reason && <p className="truncate text-xs text-text-3" title={r.reason}>{r.reason}</p>}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

function AuditTable({ rows }: { rows: Admin.AuditItem[] }) {
  if (rows.length === 0) {
    return <p className="py-6 text-center text-sm text-text-3">暂无操作记录</p>
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="w-[110px]">时间</TableHead>
          <TableHead className="w-[100px]">操作人</TableHead>
          <TableHead className="w-[120px]">动作</TableHead>
          <TableHead>详情</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r, i) => (
          <TableRow key={`${r.created_at}-${i}`}>
            <TableCell className="tabular-nums text-text-2">{fmtTime(r.created_at)}</TableCell>
            <TableCell>{r.admin_name}</TableCell>
            <TableCell>{AUDIT_LABELS[r.action] ?? r.action}</TableCell>
            <TableCell className="max-w-[320px] truncate text-text-2" title={r.detail}>{r.detail || '—'}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

const AUDIT_LABELS: Record<string, string> = {
  role: '修改角色',
  permissions: '修改权限',
  feishu: '飞书配置',
  rss_relay_source: 'RSS 源配置',
  rss_relay_target: 'RSS 转发目标',
  params: '系统参数',
  source_refresh: '触发重采',
  source_enabled: '源全局启停',
  sessions_revoke: '撤销会话',
  unlock: '手动解锁',
}

function StatusBadge({ status }: { status: Admin.SourceHealth['status'] }) {
  if (status === 'ok') return <Badge variant="verified">正常</Badge>
  if (status === 'idle') return <Badge variant="outline">待采集</Badge>
  if (status === 'retrying') return <Badge variant="default">重试中</Badge>
  if (status === 'degraded') return <Badge variant="danger">异常</Badge>
  return <Badge variant="outline">已停用</Badge>
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: 'ok' | 'warn' }) {
  return (
    <Card className="px-4 py-3">
      <p className="text-xs text-text-2">{label}</p>
      <p className={cn(
        'mt-1 text-lg font-semibold tabular-nums',
        tone === 'warn' && 'text-destructive',
      )}>
        {value}
      </p>
    </Card>
  )
}

function fmtNum(n: number): string {
  return n.toLocaleString()
}

function fmtTime(unix: number): string {
  if (!unix) return '—'
  const d = new Date(unix * 1000)
  const pad = (v: number) => String(v).padStart(2, '0')
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function fmtDuration(sec: number): string {
  if (sec < 60) return `${sec} 秒`
  if (sec < 3600) return `${Math.floor(sec / 60)} 分钟`
  if (sec < 86400) return `${Math.floor(sec / 3600)} 小时 ${Math.floor((sec % 3600) / 60)} 分`
  return `${Math.floor(sec / 86400)} 天 ${Math.floor((sec % 86400) / 3600)} 小时`
}

function fmtBytes(bytes: number): string {
  if (bytes <= 0) return '—'
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}
