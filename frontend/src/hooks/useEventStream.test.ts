import { act, renderHook } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { mockStream, news } from '@/test/news'
import { useEventStream } from './useEventStream'

const me = vi.hoisted(() => vi.fn())
vi.mock('@/api-services/modules/auth', () => ({ fetchMe: { fetch: me } }))

function mount() {
  const stream = mockStream()
  const handlers = { onFlash: vi.fn(), onSnapshot: vi.fn() }
  return { ...renderHook(useEventStream, { initialProps: handlers }), stream, handlers }
}

it('连接失败后收到重连快照恢复在线', () => {
  const { stream, result, handlers } = mount()
  expect(result.current).toBe('connecting')
  act(() => stream.emit('open'))
  expect(result.current).toBe('live')
  act(() => stream.onerror?.())
  expect(result.current).toBe('error')
  act(() => stream.emit('snapshot', { items: [news('重连')] }))
  expect(handlers.onSnapshot).toHaveBeenCalledWith([news('重连')])
  expect(result.current).toBe('live')
})

it('筛选变化后复用连接并使用新回调', () => {
  const { stream, handlers, rerender } = mount()
  const onFlash = vi.fn()
  rerender({ ...handlers, onFlash })
  act(() => stream.emit('flash', news('推送')))
  expect(onFlash).toHaveBeenCalledWith(news('推送'))
  expect(handlers.onFlash).not.toHaveBeenCalled()
  expect(EventSource).toHaveBeenCalledTimes(1)
})

it('卸载关闭订阅', () => {
  const { stream, unmount } = mount()
  unmount()
  expect(stream.close).toHaveBeenCalledOnce()
})

it('浏览器停止重连后先恢复登录再重新订阅', async () => {
  vi.useFakeTimers()
  const { stream } = mount()
  Object.defineProperty(EventSource, 'CLOSED', { value: 2 })
  Object.defineProperty(stream, 'readyState', { value: 2 })
  act(() => stream.onerror?.())
  await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
  expect(me).toHaveBeenCalledOnce()
  expect(EventSource).toHaveBeenCalledTimes(2)
})
