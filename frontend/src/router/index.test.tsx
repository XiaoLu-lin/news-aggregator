import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, AxiosHeaders } from 'axios'
import { RouterProvider } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import { AuthProvider } from '@/hooks/useAuth'
import { ThemeProvider } from '@/hooks/useTheme'
import { router } from './index'

const me = vi.hoisted(() => vi.fn())
vi.mock('@/api-services/modules/auth', () => ({
  fetchMe: { fetch: me },
  login: { fetch: vi.fn() },
}))
vi.mock('@/api-services/modules/calendar', () => ({
  fetchCalendar: { fetch: async () => ({ data: { data: { start: '2030-01-01', days: [] } } }) },
}))

it('服务离线时允许手动恢复，登录后返回原页面并保留查询参数', async () => {
  const user = userEvent.setup()
  const expired = new AxiosError('未登录', undefined, undefined, undefined, {
    status: 401, headers: {}, data: {}, statusText: '', config: { headers: new AxiosHeaders() },
  })
  me.mockRejectedValueOnce(new Error('离线')).mockRejectedValueOnce(expired)
    .mockResolvedValue({ data: { data: { id: 'demo', username: '示例账号' } } })
  await act(async () => { await router.navigate('/calendar?from=test') })
  render(<ThemeProvider><AuthProvider><RouterProvider router={router} /></AuthProvider></ThemeProvider>)
  await user.click(await screen.findByText('重新连接'))
  await user.type(await screen.findByLabelText('用户名'), 'demo')
  await user.type(screen.getByLabelText('密码'), 'example')
  await user.click(screen.getByRole('button', { name: '登录' }))
  await waitFor(() => expect(router.state.location.pathname).toBe('/calendar'))
  expect(router.state.location.search).toBe('?from=test')
  await screen.findByRole('heading', { name: '财经日历' })
  expect(document.title).toBe('财经日历 · 财经快讯')
  await user.click(screen.getByLabelText('账号菜单'))
  expect(await screen.findByText('退出登录')).toBeTruthy()
})
