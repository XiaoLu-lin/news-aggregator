import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { CalendarPage } from './index'

const load = vi.hoisted(() => vi.fn())
vi.mock('@/api-services/modules/calendar', () => ({ fetchCalendar: { fetch: load } }))

const start = '2030-12-30'
const events = ['开盘', '会议', '发布会'].map((name, i) => ({
  name, id: String(i), time: '全天', city: '', type: '财经', date: '2031-01-01', content: '',
}))
const week: Calendar.CalendarDetail = {
  start, end: '2031-01-05', source: '日历', updated_at: 0, range: 'week', count: 3,
  days: [{ date: '2031-01-01', weekday: '周三', count: events.length, events }],
}
const result = { data: { data: week } }

it('以接口起始日展开今天，跨年补齐七天', async () => {
  load.mockResolvedValueOnce(result)
  render(<CalendarPage />)
  expect(await screen.findByText('这一天没有安排')).toBeTruthy()
  expect(load).toHaveBeenCalledWith({ range: 'week', refresh: false })
  expect(screen.getAllByRole('heading', { level: 3 })).toHaveLength(7)
  expect(screen.getByText(/^01-05/)).toBeTruthy()
})

it('摘要只取两项，展开该日期后可见全部事件', async () => {
  const user = userEvent.setup()
  load.mockResolvedValueOnce(result)
  render(<CalendarPage />)
  const summary = await screen.findByText('全天 开盘 · 全天 会议')
  expect(screen.queryByText('发布会')).toBeNull()
  await user.click(summary)
  expect(await screen.findByText('发布会')).toBeTruthy()
  expect(load).toHaveBeenCalledOnce()
})

it('加载失败后点击重试强制刷新', async () => {
  const user = userEvent.setup()
  load.mockRejectedValueOnce(new Error('暂不可用')).mockResolvedValueOnce(result)
  render(<CalendarPage />)
  await user.click(await screen.findByText('重试'))
  expect(await screen.findByText('今天')).toBeTruthy()
  expect(load).toHaveBeenLastCalledWith({ range: 'week', refresh: true })
})

it('保留展开日期，有详情的事件可用键盘切换', async () => {
  const user = userEvent.setup()
  const details = { ...events[0], content: '事件详情' }
  const days = [{ ...week.days[0], events: [details] }]
  load.mockResolvedValue({ data: { data: { ...week, days } } })
  const first = render(<CalendarPage />)
  await user.click(await screen.findByText('全天 开盘'))
  first.unmount()
  render(<CalendarPage />)
  const button = await screen.findByRole('button', { name: '开盘' })
  button.focus()
  await user.keyboard('{Enter}')
  expect(button.getAttribute('aria-expanded')).toBe('true')
  await user.keyboard(' ')
  expect(button.getAttribute('aria-expanded')).toBe('false')
})
