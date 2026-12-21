import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { RouterProvider } from 'react-router-dom'
import { AuthProvider } from '@/hooks/useAuth'
import { ThemeProvider } from '@/hooks/useTheme'
import { router } from './index'

const me = vi.hoisted(() => vi.fn())
vi.mock('@/api-services/modules/auth', () => ({
  fetchMe: { fetch: me },
  login: { fetch: vi.fn() },
  register: { fetch: vi.fn() },
  logout: { fetch: vi.fn() },
}))
// 后台各页的接口集中成 hoisted mock：默认返回空数据，单用例按需覆盖
const api = vi.hoisted(() => ({
  fetchPermissions: { fetch: vi.fn(async () => ({ data: { data: [] } })) },
  fetchUsers: { fetch: vi.fn(async () => ({ data: { data: { items: [] as Admin.UserItem[], total: 0, page: 1, size: 20 } } })) },
  fetchVisitsOverview: { fetch: vi.fn(async () => ({ data: { data: { range: '7d', current: { pv: 0, uv: 0, new_visitors: 0 }, previous: { pv: 0, uv: 0, new_visitors: 0 }, series: [], timezone: 'UTC+8' } } })) },
  fetchVisitsStats: { fetch: vi.fn(async () => ({ data: { data: { paths: [], devices: [], browsers: [] } } })) },
  fetchVisitsRecords: { fetch: vi.fn(async () => ({ data: { data: { items: [], total: 0, page: 1, size: 15 } } })) },
  fetchFeishuSettings: { fetch: vi.fn(async () => ({ data: { data: { enabled: false, webhook_masked: '', has_webhook: false, has_secret: false, sources: '', only_important: true, all_sources: '' } } })) },
  fetchSourceOptions: { fetch: vi.fn(async () => ({ data: { data: [] } })) },
  fetchRuntimeParams: { fetch: vi.fn(async () => ({ data: { data: { retention_days: 45, visits_retention_days: 180, page_size: 60, keepalive: 20 } } })) },
  updateRuntimeParams: { fetch: vi.fn() },
  fetchOpsStats: { fetch: vi.fn(async () => ({ data: { data: { news_count: 1200, user_count: 3, visits_7d: 40, push_ok_7d: 5, push_fail_7d: 0, db_size_bytes: 33554432, uptime_seconds: 7200, sse_clients: 2, collecting_sources: 4, push_enabled: true, push_pending: 0 } } })) },
  fetchOpsSources: { fetch: vi.fn(async () => ({ data: { data: [{ key: 'cls', name: '财联社', sort: 0, users: 2, enabled: 2, last_ok: 1734700000, fail_count: 0, last_error: '', status: 'ok' }] } })) },
  fetchOpsTasks: { fetch: vi.fn(async () => ({ data: { data: [{ name: 'news-retention', label: '快讯历史清理', cadence: '每 6 小时', last_run_at: 1734700000, ok: true, error: '' }] } })) },
  fetchOpsPushes: { fetch: vi.fn(async () => ({ data: { data: [] } })) },
  fetchAuditLog: { fetch: vi.fn(async () => ({ data: { data: [] } })) },
  refreshOpsSource: { fetch: vi.fn() },
  updateSourceEnabled: { fetch: vi.fn() },
  fetchAdminSessions: { fetch: vi.fn(async () => ({ data: { data: [{ user_id: 'u1', username: '阿爽', sessions: 2, last_active_at: 1734700000, expires_at: 1735400000 }] } })) },
  fetchSecurityLocks: { fetch: vi.fn(async () => ({ data: { data: [{ id: 'r1', kind: 'login_fail', ip: '1.2.3.4', username: 'bob', count: 5, locked_until: 1734709999 }] } })) },
  revokeAdminSessions: { fetch: vi.fn(async () => ({ data: { data: null } })) },
  unlockSecurityRecord: { fetch: vi.fn(async () => ({ data: { data: {} } })) },
  updateUserRole: { fetch: vi.fn() },
  updateUserPermissions: { fetch: vi.fn() },
  updateFeishuSettings: { fetch: vi.fn() },
}))
vi.mock('@/api-services/modules/admin', () => api)

beforeEach(() => vi.stubGlobal('navigator', { ...navigator, sendBeacon: vi.fn(() => true) }))
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it('非管理员访问后台被拦截并提示无权限', async () => {
  me.mockResolvedValue({ data: { data: { id: 'u1', username: '路人', role: 'user', permissions: [] } } })
  await act(async () => { await router.navigate('/admin/visits') })
  render(<ThemeProvider><AuthProvider><RouterProvider router={router} /></AuthProvider></ThemeProvider>)
  expect(await screen.findByText('你没有访问管理后台的权限')).toBeTruthy()
})

it('管理员进入后台看到访问统计页', async () => {
  me.mockResolvedValue({ data: { data: { id: 'a1', username: '管理员', role: 'admin', permissions: [] } } })
  await act(async () => { await router.navigate('/admin/visits') })
  render(<ThemeProvider><AuthProvider><RouterProvider router={router} /></AuthProvider></ThemeProvider>)
  expect(await screen.findByText('管理后台')).toBeTruthy()
  await waitFor(() => expect(screen.getByText('浏览量 PV')).toBeTruthy())
  expect(screen.getByText('访客明细')).toBeTruthy()
})

it('未登录访问后台跳转后台登录页', async () => {
  me.mockRejectedValue(Object.assign(new Error('unauthorized'), { isAxiosError: true, response: { status: 401 } }))
  await act(async () => { await router.navigate('/admin/users') })
  render(<ThemeProvider><AuthProvider><RouterProvider router={router} /></AuthProvider></ThemeProvider>)
  await waitFor(() => expect(router.state.location.pathname).toBe('/admin/login'))
})

async function asAdmin(path: string) {
  me.mockResolvedValue({ data: { data: { id: 'a1', username: '管理员', role: 'admin', permissions: [] } } })
  await act(async () => { await router.navigate(path) })
  render(<ThemeProvider><AuthProvider><RouterProvider router={router} /></AuthProvider></ThemeProvider>)
}

it('系统运维页展示概览、源健康与任务心跳', async () => {
  await asAdmin('/admin/ops')
  expect(await screen.findByText('快讯总量')).toBeTruthy()
  expect(screen.getByText('1,200')).toBeTruthy()
  expect(screen.getByText('财联社')).toBeTruthy()
  expect(screen.getByText('快讯历史清理')).toBeTruthy()
  expect(screen.getByText('操作日志')).toBeTruthy()
})

it('会话与安全页撤销会话走 ConfirmDialog，确认后调用接口', async () => {
  const confirmSpy = vi.spyOn(window, 'confirm').mockImplementation(() => true)
  await asAdmin('/admin/sessions')
  expect(await screen.findByText('阿爽')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: '撤销' }))
  // 确认前不发请求，也不允许弹原生 confirm
  expect(await screen.findByText('撤销「阿爽」的全部会话？')).toBeTruthy()
  expect(api.revokeAdminSessions.fetch).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: '全部撤销' }))
  await waitFor(() => expect(api.revokeAdminSessions.fetch).toHaveBeenCalledWith('u1'))
  expect(confirmSpy).not.toHaveBeenCalled()
  confirmSpy.mockRestore()
})

it('会话与安全页可解锁登录锁定记录', async () => {
  await asAdmin('/admin/sessions')
  expect(await screen.findByText('登录失败锁定')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: '解锁' }))
  await waitFor(() => expect(api.unlockSecurityRecord.fetch).toHaveBeenCalledWith('r1'))
})

it('配置页在飞书卡之外渲染系统参数卡', async () => {
  await asAdmin('/admin/settings')
  expect(await screen.findByText('系统参数')).toBeTruthy()
  expect(screen.getByText('快讯保留天数')).toBeTruthy()
  expect(screen.getByDisplayValue('45')).toBeTruthy()
})

it('超级管理员进入用户管理：super 徽标、本人行锁定、他人可任命', async () => {
  me.mockResolvedValue({ data: { data: { id: 's1', username: '超管', role: 'super', permissions: [] } } })
  api.fetchUsers.fetch.mockResolvedValue({ data: { data: { items: [
    { id: 's1', username: '超管', role: 'super', permissions: [], created_at: null, active_days: 3 },
    { id: 'a2', username: '小管', role: 'admin', permissions: [], created_at: null, active_days: 1 },
  ], total: 2, page: 1, size: 20 } } })
  await act(async () => { await router.navigate('/admin/users') })
  render(<ThemeProvider><AuthProvider><RouterProvider router={router} /></AuthProvider></ThemeProvider>)
  expect(await screen.findByText('超级管理员')).toBeTruthy()
  const selfSwitch = screen.getByLabelText('设置 超管 为管理员') as HTMLButtonElement
  const adminSwitch = screen.getByLabelText('设置 小管 为管理员') as HTMLButtonElement
  expect(selfSwitch.disabled).toBe(true)
  expect(adminSwitch.disabled).toBe(false)
})

it('普通管理员在用户管理页不能操作角色开关', async () => {
  api.fetchUsers.fetch.mockResolvedValue({ data: { data: { items: [
    { id: 'u9', username: '小明', role: 'user', permissions: [], created_at: null, active_days: 0 },
  ], total: 1, page: 1, size: 20 } } })
  await asAdmin('/admin/users')
  expect(await screen.findByText('小明')).toBeTruthy()
  const targetSwitch = screen.getByLabelText('设置 小明 为管理员') as HTMLButtonElement
  expect(targetSwitch.disabled).toBe(true)
})
