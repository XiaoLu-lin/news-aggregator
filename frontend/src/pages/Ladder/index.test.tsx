import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { LadderPage } from './index'

const load = vi.hoisted(() => vi.fn())
vi.mock('@/api-services/modules/lianban', () => ({ fetch: load }))
vi.mock('@/api-services/modules/marketSentiment', () => ({
  fetchMarketSentiment: async () => ({ data: { data: { items: [] } } }),
}))

it('历史交易日刷新保持日期，重新打开保留选择，回到最新清除日期', async () => {
  const user = userEvent.setup()
  const latest = '2030-01-07'
  const previous = '2030-01-04'
  load.mockImplementation(async ({ date }) => ({ data: { data: {
    date: date ?? latest, groups: [], prev_date: previous, updated_at: 0,
  } } }))
  const first = render(<LadderPage />)
  await screen.findByText(latest)
  await user.click(screen.getByLabelText('向前'))
  await screen.findByText(previous)
  await user.click(screen.getByText('刷新'))
  expect(load).toHaveBeenLastCalledWith({ date: previous, refresh: true })
  first.unmount()
  render(<LadderPage />)
  await screen.findByText(previous)
  await user.click(screen.getByText('回到最新'))
  await waitFor(() => expect(screen.getByText(latest)).toBeTruthy())
  expect(screen.queryByText('回到最新')).toBeNull()
})
