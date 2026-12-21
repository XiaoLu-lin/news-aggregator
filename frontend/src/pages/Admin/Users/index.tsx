import { useCallback, useEffect, useState } from 'react'
import { Crown, Search, ShieldCheck } from 'lucide-react'
import {
  Badge, Button, Card, EmptyState, Input, Skeleton, Switch,
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow, toast,
} from '@/components'
import { fetchPermissions, fetchUsers, updateUserPermissions, updateUserRole } from '@/api-services/modules/admin'
import { useAuth } from '@/hooks/useAuth'
import { alreadyReported } from '@/utils/request'
import { isCancelled } from '@/utils/request'
import { cn } from '@/lib/utils'
import { AdminPageHeader, AdminPagination } from '../components'

const PAGE_SIZE = 20

/**
 * 用户管理：设定谁是管理员、给普通用户单独授权。
 *
 * - 角色开关：仅超级管理员可任命/取消管理员；super 行和本人行不可操作，
 *   其余情况开关禁用并提示原因，失败时 toast 提示并回滚。
 * - 权限：非管理员用户可展开勾选权限键，覆盖式保存，管理员也可授权。
 */
export function AdminUsersPage() {
  const { user: me } = useAuth()
  const canManageRoles = me?.role === 'super'
  const [perms, setPerms] = useState<Admin.PermissionItem[]>([])
  const [data, setData] = useState<Admin.UsersPage | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [expanded, setExpanded] = useState<string | null>(null)

  useEffect(() => {
    void fetchPermissions.fetch()
      .then((res) => setPerms(res.data.data ?? []))
      .catch(() => undefined) // 拉不到权限表只影响勾选项，不阻塞用户列表
  }, [])

  const load = useCallback(async (): Promise<void> => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchUsers.fetch({ q: query, page, size: PAGE_SIZE })
      setData(res.data.data)
    } catch (err) {
      if (isCancelled(err)) return
      setError(alreadyReported(err) ? '加载用户失败' : (err as Error).message)
    } finally {
      setLoading(false)
    }
  }, [query, page])

  useEffect(() => {
    void load()
  }, [load])

  const toggleRole = async (user: Admin.UserItem, next: boolean): Promise<void> => {
    const role = next ? 'admin' : 'user'
    try {
      await updateUserRole.fetch(user.id, role)
      setData((prev) =>
        prev ? { ...prev, items: prev.items.map((u) => (u.id === user.id ? { ...u, role } : u)) } : prev,
      )
      toast.success(next ? `${user.username} 已设为管理员` : `已取消 ${user.username} 的管理员`)
    } catch (err) {
      if (!alreadyReported(err)) toast.error((err as Error).message || '操作失败')
      void load() // 回滚到服务端真实状态
    }
  }

  const togglePerm = async (user: Admin.UserItem, key: string, on: boolean): Promise<void> => {
    const next = on ? [...user.permissions, key] : user.permissions.filter((k) => k !== key)
    try {
      const res = await updateUserPermissions.fetch(user.id, next)
      const saved = res.data.data?.permissions ?? next
      setData((prev) =>
        prev ? { ...prev, items: prev.items.map((u) => (u.id === user.id ? { ...u, permissions: saved } : u)) } : prev,
      )
    } catch (err) {
      if (!alreadyReported(err)) toast.error((err as Error).message || '保存权限失败')
    }
  }

  return (
    <div className="w-full px-5 py-5">
      <AdminPageHeader title="用户管理" />

      <div className="mb-3 flex items-center gap-2">
        <div className="relative w-56 max-w-full">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-text-3" />
          <Input
            value={query}
            onChange={(e) => { setQuery(e.target.value); setPage(1) }}
            placeholder="搜索用户名"
            className="pl-8"
            aria-label="搜索用户名"
          />
        </div>
      </div>

      {error ? (
        <EmptyState tone="danger" text={error} action={<Button onClick={() => void load()}>重试</Button>} />
      ) : loading && !data ? (
        <Skeleton className="h-64 w-full" />
      ) : data && data.items.length === 0 ? (
        <EmptyState text="没有匹配的用户" />
      ) : (
        <Card className="overflow-hidden">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-[240px]">用户名</TableHead>
                <TableHead className="w-[130px]">角色</TableHead>
                <TableHead className="w-[170px]">管理员</TableHead>
                <TableHead>近 7 日活跃</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data?.items.map((user) => (
                <UserRow
                  key={user.id}
                  user={user}
                  perms={perms}
                  expanded={expanded === user.id}
                  canManageRoles={canManageRoles}
                  isSelf={user.id === me?.id}
                  onToggleExpand={() => setExpanded((id) => (id === user.id ? null : user.id))}
                  onToggleRole={(next) => void toggleRole(user, next)}
                  onTogglePerm={(key, on) => void togglePerm(user, key, on)}
                />
              ))}
            </TableBody>
          </Table>
        </Card>
      )}

      {data && (
        <AdminPagination
          page={page}
          size={PAGE_SIZE}
          total={data.total}
          onChange={(p) => { setPage(p); setExpanded(null) }}
        />
      )}
    </div>
  )
}

function UserRow({
  user,
  perms,
  expanded,
  canManageRoles,
  isSelf,
  onToggleExpand,
  onToggleRole,
  onTogglePerm,
}: {
  user: Admin.UserItem
  perms: Admin.PermissionItem[]
  expanded: boolean
  canManageRoles: boolean
  isSelf: boolean
  onToggleExpand: () => void
  onToggleRole: (next: boolean) => void
  onTogglePerm: (key: string, on: boolean) => void
}) {
  const isSuper = user.role === 'super'
  const isAdmin = user.role === 'admin'
  const roleLocked = isSuper || isSelf || !canManageRoles
  const roleTitle = isSuper
    ? '超级管理员只能由本人调整'
    : isSelf
      ? '不能修改自己的角色'
      : !canManageRoles
        ? '仅超级管理员能任命或取消管理员'
        : undefined
  return (
    <>
      <TableRow>
        <TableCell className="font-medium">{user.username}</TableCell>
        <TableCell>
          {isSuper ? (
            <Badge className="gap-1">
              <Crown className="size-3" />超级管理员
            </Badge>
          ) : isAdmin ? (
            <Badge className="gap-1">
              <ShieldCheck className="size-3" />管理员
            </Badge>
          ) : user.permissions.length > 0 ? (
            <Badge variant="outline">{user.permissions.length} 项权限</Badge>
          ) : (
            <span className="text-text-3">普通用户</span>
          )}
        </TableCell>
        <TableCell>
          <div className="flex items-center gap-2" title={roleTitle}>
            <Switch
              checked={isSuper || isAdmin}
              disabled={roleLocked}
              onCheckedChange={onToggleRole}
              aria-label={`设置 ${user.username} 为管理员`}
            />
            {!isAdmin && !isSuper && perms.length > 0 && (
              <Button variant="ghost" size="sm" className="text-text-2" onClick={onToggleExpand} aria-expanded={expanded}>
                {expanded ? '收起' : '授权'}
              </Button>
            )}
          </div>
        </TableCell>
        <TableCell className={cn(user.active_days > 0 ? 'text-foreground' : 'text-text-3')}>
          {user.active_days > 0 ? `${user.active_days} 天` : '—'}
        </TableCell>
      </TableRow>
      {expanded && !isAdmin && !isSuper && (
        <TableRow>
          <TableCell colSpan={4} className="bg-muted/40">
            <div className="flex flex-wrap gap-x-5 gap-y-2 py-1">
              {perms.map((p) => (
                <label key={p.key} className="flex cursor-pointer items-center gap-2 text-sm">
                  <Switch
                    checked={user.permissions.includes(p.key)}
                    onCheckedChange={(on) => onTogglePerm(p.key, on)}
                    aria-label={`${user.username} 的 ${p.label} 权限`}
                  />
                  {p.label}
                </label>
              ))}
            </div>
          </TableCell>
        </TableRow>
      )}
    </>
  )
}
