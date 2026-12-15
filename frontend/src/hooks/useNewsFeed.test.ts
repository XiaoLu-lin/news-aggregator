import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { news, page } from '@/test/news'
import { useNewsFeed } from './useNewsFeed'

const fetchPage = vi.hoisted(() => vi.fn())
vi.mock('@/api-services/modules/news', () => ({ fetchNewsPage: { fetch: fetchPage } }))

beforeEach(() => {
  fetchPage.mockReset().mockResolvedValue(page([news('首条', 2)], '2:首条'))
})

function mount() {
  return renderHook((props) => useNewsFeed(props), {
    initialProps: { source: 'cls', readingHistory: false },
  })
}

async function ready() {
  const hook = mount()
  await waitFor(() => expect(hook.result.current.loading).toBe(false))
  return hook
}

it('切换源后忽略旧请求的迟到结果', async () => {
  let finish = () => {}
  fetchPage.mockImplementationOnce(() => new Promise(resolve => {
    finish = () => resolve(page([news('旧源')]))
  }))
  const { result, rerender } = mount()
  rerender({ source: 'jin10', readingHistory: false })
  await waitFor(() => expect(result.current.loading).toBe(false))
  await act(async () => finish())
  expect(result.current.items.map(x => x.id)).toEqual(['首条'])
  expect(fetchPage).toHaveBeenLastCalledWith(expect.objectContaining({ source: 'jin10' }))
})

it('同一轮连续触底只发一次请求，并在末页停止', async () => {
  const { result } = await ready()
  fetchPage.mockResolvedValueOnce(page([news('历史')]))
  await act(async () => {
    result.current.loadMore()
    result.current.loadMore()
  })
  expect(result.current.items).toHaveLength(2)
  expect(result.current.hasMore).toBe(false)
  act(() => result.current.loadMore())
  expect(fetchPage).toHaveBeenCalledTimes(2)
})

it('分页失败后用原游标重试', async () => {
  const { result } = await ready()
  fetchPage.mockRejectedValueOnce(new Error('离线'))
  await act(async () => result.current.loadMore())
  expect(result.current.moreFailed).toBe(true)
  await act(async () => result.current.loadMore())
  expect(fetchPage.mock.calls[2]).toEqual(fetchPage.mock.calls[1])
  expect(result.current.moreFailed).toBe(false)
})

it.each([true, false])('刷新成功与否均保留历史和下一页游标，成功=%s', async (success) => {
  const { result } = await ready()
  fetchPage.mockResolvedValueOnce(page([news('历史')], '1:历史'))
  await act(async () => result.current.loadMore())
  if (success) fetchPage.mockResolvedValueOnce(page([news('新增', 3)]))
  else fetchPage.mockRejectedValueOnce(new Error('超时'))
  await act(() => result.current.refresh())
  expect(result.current.items.map(x => x.id)).toEqual(success ? ['新增', '首条', '历史'] : ['首条', '历史'])
  await act(async () => result.current.loadMore())
  expect(fetchPage).toHaveBeenLastCalledWith(expect.objectContaining({ before: '1:历史' }))
})

it('分页中跳过静默刷新并恢复加载状态', async () => {
  const { result } = await ready()
  await act(async () => {
    result.current.loadMore()
    await result.current.refresh()
  })
  expect(fetchPage).toHaveBeenCalledTimes(2)
  expect(result.current.loadingMore).toBe(false)
})

it('历史超过 800 条，回顶部截断后从保留的末条继续', async () => {
  const { result, rerender } = await ready()
  rerender({ source: 'cls', readingHistory: true })
  fetchPage.mockResolvedValueOnce(page(Array.from({ length: 810 }, (_, i) => news(String(i)))))
  await act(async () => result.current.loadMore())
  expect(result.current.items).toHaveLength(811)
  rerender({ source: 'cls', readingHistory: false })
  expect(result.current.items).toHaveLength(800)
  await act(async () => result.current.loadMore())
  expect(fetchPage).toHaveBeenLastCalledWith(expect.objectContaining({ before: '1:798' }))
})

it('StrictMode 重复挂载时忽略第一次请求的取消结果', async () => {
  fetchPage.mockRejectedValueOnce(new Error('已取消'))
  const { result } = renderHook(() => useNewsFeed({ readingHistory: false }), { reactStrictMode: true })
  await waitFor(() => expect(result.current.loading).toBe(false))
  expect(fetchPage).toHaveBeenCalledTimes(2)
  expect(result.current.items).toEqual([news('首条', 2)])
  expect(result.current.hasMore).toBe(true)
})
