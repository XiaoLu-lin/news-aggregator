import { useCallback, useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import {
  Badge, Button, Card, ConfirmDialog, EmptyState, Skeleton,
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow, toast,
} from '@/components'
import { fetchAdminSessions, fetchSecurityLocks, revokeAdminSessions, unlockSecurityRecord } from '@/api-services/modules/admin'
import { alreadyReported, isCancelled } from '@/utils/request'
import { cn } from '@/lib/utils'
import { AdminPageHeader } from '../components'

/**
 * 会话与安全：查看各设备的活跃登录会话并可强制下线，处理登录失败锁定的 IP/账号。
 * 会话「最近活跃」由刷新凭证过期时间倒推近似，精度到天级窗口。
 */
export function AdminSessionsPage() {
  const [sessions, setSessions] = useState<Admin.SessionGroup[]>([])
  const [locks, setLocks] = useState<Admin.LockItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [revokeTarget, setRevokeTarget] = useState<Admin.SessionGroup | null>(null)
  const [revoking, setRevoking] = useState(false)

  const load = useCallback(async (): Promise<void> => {
    setError(null)
    try {
      const [s, l] = await Promise.all([fetchAdminSessions.fetch(), fetchSecurityLocks.fetch()])
      setSessions(s.data.data ?? [])
      setLocks(l.data.data ?? [])
    } catch (err) {
      if (isCancelled(err)) return
      setError(alreadyReported(err) ? '加载会话数据失败' : (err as Error).message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const doRevoke = async (): Promise<void> => {
    const row = revokeTarget
    if (!row) return
    setRevoking(true)
    try {
      await revokeAdminSessions.fetch(row.user_id)
      toast.success(`已撤销 ${row.username} 的会话`)
      setRevokeTarget(null)
      void load()
    } catch (err) {
      if (!alreadyReported(err)) toast.error((err as Error).message || '撤销失败')
    } finally {
      setRevoking(false)
    }
  }

  const unlock = async (row: Admin.LockItem): Promise<void> => {
    setBusyId(row.id)
    try {
      await unlockSecurityRecord.fetch(row.id)
      setLocks((prev) => prev.filter((r) => r.id !== row.id))
      toast.success('已解除锁定')
    } catch (err) {
      if (!alreadyReported(err)) toast.error((err as Error).message || '解锁失败')
    } finally {
      setBusyId(null)
    }
  }

  if (error) {
    return (
      <div className="w-full px-5 py-5">
        <AdminPageHeader title="会话与安全" />
        <EmptyState tone="danger" text={error} action={<Button onClick={() => void load()}>重试</Button>} />
      </div>
    )
  }

  return (
    <div className="w-full px-5 py-5">
      <AdminPageHeader title="会话与安全" />

      {loading ? (
        <>
          <Skeleton className="mb-4 h-64 w-full" />
          <Skeleton className="h-40 w-full" />
        </>
      ) : (
        <>
          <Card className="mb-4 p-4">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-sm font-semibold">活跃会话</h3>
              <Button variant="outline" size="xs" onClick={() => void load()}>
                <RefreshCw className="size-3" /> 刷新
              </Button>
            </div>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-[180px]">用户</TableHead>
                  <TableHead className="w-[100px]">会话数</TableHead>
                  <TableHead className="w-[150px]">最近活跃</TableHead>
                  <TableHead className="w-[150px]">凭证到期</TableHead>
                  <TableHead className="w-[110px]">操作</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {sessions.map((row) => (
                  <TableRow key={row.user_id}>
                    <TableCell className="font-medium">{row.username}</TableCell>
                    <TableCell className="tabular-nums">{row.sessions}</TableCell>
                    <TableCell className={cn('tabular-nums text-text-2', isStale(row.last_active_at) && 'text-text-3')}>
                      {fmtTime(row.last_active_at)}
                    </TableCell>
                    <TableCell className="tabular-nums text-text-2">{fmtTime(row.expires_at)}</TableCell>
                    <TableCell>
                      <Button
                        size="xs"
                        variant="outline"
                        className="text-destructive"
                        disabled={busyId === row.user_id}
                        onClick={() => setRevokeTarget(row)}
                      >
                        撤销
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
                {sessions.length === 0 && (
                  <TableRow><TableCell colSpan={5} className="text-center text-text-3">暂无活跃会话</TableCell></TableRow>
                )}
              </TableBody>
            </Table>
          </Card>

          <Card className="p-4">
            <h3 className="mb-3 text-sm font-semibold">安全锁定</h3>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-[110px]">类型</TableHead>
                  <TableHead className="w-[150px]">IP</TableHead>
                  <TableHead className="w-[150px]">用户名</TableHead>
                  <TableHead className="w-[90px]">失败次数</TableHead>
                  <TableHead className="w-[150px]">锁定至</TableHead>
                  <TableHead className="w-[90px]">操作</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {locks.map((row) => (
                  <TableRow key={row.id}>
                    <TableCell>
                      <Badge variant={row.kind === 'ip_ban' ? 'danger' : 'default'}>
                        {LOCK_KIND_LABELS[row.kind] ?? row.kind}
                      </Badge>
                    </TableCell>
                    <TableCell className="tabular-nums">{row.ip || '—'}</TableCell>
                    <TableCell>{row.username || '—'}</TableCell>
                    <TableCell className="tabular-nums text-destructive">{row.count}</TableCell>
                    <TableCell className="tabular-nums text-text-2">{fmtTime(row.locked_until)}</TableCell>
                    <TableCell>
                      <Button
                        size="xs"
                        variant="outline"
                        disabled={busyId === row.id}
                        onClick={() => void unlock(row)}
                      >
                        解锁
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
                {locks.length === 0 && (
                  <TableRow><TableCell colSpan={6} className="text-center text-text-3">当前没有锁定记录</TableCell></TableRow>
                )}
              </TableBody>
            </Table>
          </Card>
        </>
      )}

      <ConfirmDialog
        open={revokeTarget !== null}
        onOpenChange={(next) => !next && setRevokeTarget(null)}
        title={`撤销「${revokeTarget?.username ?? ''}」的全部会话？`}
        description={`该用户当前有 ${revokeTarget?.sessions ?? 0} 个活跃会话，撤销后对方在所有设备上都需要重新登录。`}
        confirmText="全部撤销"
        danger
        busy={revoking}
        onConfirm={() => void doRevoke()}
      />
    </div>
  )
}

const LOCK_KIND_LABELS: Record<string, string> = {
  login_fail: '登录失败锁定',
  register: '注册限制',
  ip_ban: 'IP 封禁',
}

/** 超过 3 天没活跃的行淡化显示 */
function isStale(unix: number): boolean {
  return Date.now() / 1000 - unix > 3 * 86400
}

function fmtTime(unix: number): string {
  if (!unix) return '—'
  const d = new Date(unix * 1000)
  const pad = (v: number) => String(v).padStart(2, '0')
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}
