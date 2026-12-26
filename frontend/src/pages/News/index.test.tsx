import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, it, vi } from 'vitest'
import { mockStream, news, page, source } from '@/test/news'
import { NewsPage } from './index'

const load = vi.hoisted(() => vi.fn())
const loadSources = vi.hoisted(() => vi.fn())
vi.mock('@/api-services/modules/news', () => ({
  fetchNewsPage: { fetch: load },
  fetchSources: { fetch: loadSources },
}))

beforeEach(() => {
  load.mockReset().mockResolvedValue(page([news('原有消息')]))
  loadSources.mockReset().mockResolvedValue({ data: { data: { items: [source()] } } })
  vi.stubGlobal('IntersectionObserver', class { observe() {} disconnect() {} })
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  Object.defineProperty(HTMLElement.prototype, 'scrollTo', {
    configurable: true,
    value(this: HTMLElement, options: ScrollToOptions) { this.scrollTop = options.top ?? 0 },
  })
})

async function mount() {
  const stream = mockStream()
  const user = userEvent.setup()
  render(<NewsPage />)
  await screen.findByText('原有消息')
  const panel = screen.getByRole('list').parentElement!
  const scroll = (top: number) => fireEvent.scroll(panel, { target: { scrollTop: top } })
  const push = (item: News.Item) => act(() => stream.emit('flash', item))
  return { stream, panel, scroll, push, user }
}

it('阅读时暂存消息，快照和推送去重，点击提示回到顶部', async () => {
  const { panel, scroll, push, stream, user } = await mount()
  scroll(180)
  const latest = news('新消息', 2)
  push(latest)
  push(latest)
  act(() => stream.emit('snapshot', { items: [latest, news('原有消息')] }))
  expect(screen.queryByText('新消息')).toBeNull()
  expect(panel.scrollTop).toBe(180)
  load.mockResolvedValueOnce(page([latest]))
  await user.click(screen.getByRole('button', { name: '有 1 条新快讯' }))
  expect(panel.scrollTop).toBe(0)
  expect(screen.queryByText(/条新快讯/)).toBeNull()
  expect(screen.getByText('新消息')).toBeTruthy()
})

it('手动滚回顶部清空消息计数', async () => {
  const { scroll, push } = await mount()
  scroll(80)
  push(news('甲'))
  push(news('乙'))
  expect(screen.getByText('有 2 条新快讯')).toBeTruthy()
  await act(async () => { scroll(0) })
  expect(screen.queryByText(/条新快讯/)).toBeNull()
})

it('切换数据源清空暂存，并忽略其他来源', async () => {
  const { scroll, push, user } = await mount()
  scroll(90)
  push(news('待查看'))
  await user.click(screen.getByRole('button', { name: '财联社' }))
  expect(screen.queryByText(/条新快讯/)).toBeNull()
  push({ ...news('金十消息'), source: 'jin10' })
  expect(screen.queryByText('金十消息')).toBeNull()
  expect(load).toHaveBeenLastCalledWith(expect.objectContaining({ source: 'cls' }))
})

it('只看重点时过滤普通推送', async () => {
  const { user, push } = await mount()
  await user.click(screen.getByRole('switch', { name: '只看重点' }))
  push(news('普通'))
  push({ ...news('重点快讯'), important: true })
  expect(screen.queryByText('普通')).toBeNull()
  expect(screen.getByText('重点快讯')).toBeTruthy()
})

it('搜索防抖只提交最后的关键词，搜索期间忽略实时推送', async () => {
  const { push } = await mount()
  vi.useFakeTimers()
  const input = screen.getByLabelText('搜索快讯')
  fireEvent.change(input, { target: { value: '芯' } })
  act(() => vi.advanceTimersByTime(200))
  fireEvent.change(input, { target: { value: ' 芯片 ' } })
  act(() => vi.advanceTimersByTime(299))
  expect(load).toHaveBeenCalledOnce()
  await act(async () => { await vi.advanceTimersByTimeAsync(1) })
  expect(load).toHaveBeenCalledTimes(2)
  expect(load).toHaveBeenLastCalledWith(expect.objectContaining({ q: '芯片' }))
  push(news('无关消息'))
  expect(screen.queryByText('无关消息')).toBeNull()
})

it('首次失败可重试，不显示成空列表', async () => {
  mockStream()
  load.mockRejectedValueOnce(new Error('断网'))
  render(<NewsPage />)
  await userEvent.click(await screen.findByText('重试'))
  expect(await screen.findByText('原有消息')).toBeTruthy()
})

it('查看暂存推送时，旧快照不会覆盖尚未落入快照的新消息', async () => {
  const { scroll, push, user } = await mount()
  scroll(120)
  push(news('刚推送', 3))
  await user.click(screen.getByText('有 1 条新快讯'))
  expect(screen.getByText('刚推送')).toBeTruthy()
  expect(screen.getByText('原有消息')).toBeTruthy()
})

it('后台标签页按 ID 计数，回到前台清零', async () => {
  const { push } = await mount()
  const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true)
  push(news('后台快讯', 3))
  push(news('后台快讯', 3))
  expect(document.title).toBe('(1) 聚合快讯 · 财经快讯')
  hidden.mockReturnValue(false)
  fireEvent(document, new Event('visibilitychange'))
  expect(document.title).toBe('聚合快讯 · 财经快讯')
})

it('独立 RSS 来源加入现有首页，普通消息按发布时间混排', async () => {
  loadSources.mockResolvedValue({ data: { data: {
    items: [source()], relay_sources: [{ key: 'relay-tech', name: '技术周报' }],
  } } })
  const { push } = await mount()
  expect(await screen.findByRole('button', { name: '技术周报' })).toBeTruthy()
  push({ ...news('RSS 公开消息', 2), source: 'relay-tech', source_name: '技术周报' })
  push({ ...news('未公开的 RSS', 3), source: 'relay-hidden' })
  expect(screen.getByText('RSS 公开消息')).toBeTruthy()
  expect(screen.queryByText('未公开的 RSS')).toBeNull()
})
