import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { range } from '@/test/ladder'
import { MarketSentimentTable, MultiDayView, StockDrawerProvider, StockHoverProvider } from '.'

const load = vi.hoisted(() => vi.fn())
vi.mock('@/api-services/modules/marketSentiment', () => ({ fetchMarketSentiment: load }))

function matrix(plates: string[]) {
  render(
    <StockDrawerProvider>
      <StockHoverProvider>
        <MultiDayView data={range} selectedPlates={new Set(plates)} />
      </StockHoverProvider>
    </StockDrawerProvider>,
  )
}

it('跨周交易日顺序正确，仅为晋级股显示标记', () => {
  matrix([])
  expect(screen.getAllByTitle(/^2030-/).map(el => el.title)).toEqual(range.dates)
  expect(screen.getAllByTitle('次日继续晋级')).toHaveLength(1)
  expect(screen.getAllByText('—')).toHaveLength(2)
})

it('多日矩阵按选中板块过滤', () => {
  matrix(['电力'])
  expect(screen.queryByText('甲')).toBeNull()
  expect(screen.getByText('乙')).toBeTruthy()
  expect(screen.queryByTitle('次日继续晋级')).toBeNull()
})

it.each(['空列表', '请求失败', '缺少数据'])('市场情绪%s时展示对应状态', async scenario => {
  if (scenario === '请求失败') load.mockRejectedValueOnce(new Error('离线'))
  else load.mockResolvedValueOnce({ data: { data: scenario === '空列表' ? { items: [] } : null } })
  render(<MarketSentimentTable />)
  expect(await screen.findByText(scenario === '空列表' ? '暂无数据' : '市场情绪加载失败')).toBeTruthy()
})

it('默认最近三天，展开查看历史和零值，再收起', async () => {
  const user = userEvent.setup()
  const items: MarketSentiment.Item[] = [7, 8, 9, 10].map(day => ({
    date: '2030-01-' + String(day).padStart(2, '0'), up_count: 1000 + day,
    down_count: 100, limit_up: 5, limit_down: 1, up_over_5: 10, down_over_5: 6,
    consecutive: 0, universe: 1200,
  }))
  load.mockResolvedValueOnce({ data: { data: { items } } })
  render(<MarketSentimentTable />)
  const expand = await screen.findByText('展开全部 4 天')
  expect(screen.queryByText('01-07')).toBeNull()
  expect(screen.getAllByText('0')).toHaveLength(3)
  await user.click(expand)
  expect(screen.getByText('1007')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: '收起' }))
  expect(screen.queryByText('1007')).toBeNull()
})

it('市场情绪加载失败后可重新加载，并记住折叠选择', async () => {
  load.mockRejectedValueOnce(new Error('离线')).mockResolvedValue({ data: { data: { items: [] } } })
  const first = render(<MarketSentimentTable />)
  await userEvent.click(await screen.findByText('重试'))
  expect(await screen.findByText('暂无数据')).toBeTruthy()
  await userEvent.click(screen.getByText('市场情绪'))
  first.unmount()
  render(<MarketSentimentTable />)
  expect(screen.getByText('市场情绪').getAttribute('aria-expanded')).toBe('false')
})
