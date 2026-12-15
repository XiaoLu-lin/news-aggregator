import { AxiosError, type AxiosAdapter, type InternalAxiosRequestConfig } from 'axios'
import { expect, it, vi } from 'vitest'
import { toast } from '@/components'
import { request, isCancelled } from './index'

vi.mock('sonner', () => ({ toast: { error: vi.fn() } }))

function response(config: InternalAxiosRequestConfig, data: unknown, status = 200) {
  return { config, data, status, statusText: '', headers: {} }
}

function send(adapter: AxiosAdapter, options = {}, query = {}) {
  return request.get('/test', { query }, { originOptions: { adapter }, ...options })
}

const ok: AxiosAdapter = async config => response(config, { success: true })

it('相同参数顺序不同也复用请求，完成后清除缓存', async () => {
  const adapter = vi.fn(ok)
  const options = { cacheRequestFn: 'return' }
  const first = send(adapter, options, { a: 1, b: 2 })
  expect(send(adapter, options, { b: 2, a: 1 })).toBe(first)
  await first
  await send(adapter, options, { a: 1, b: 2 })
  expect(adapter).toHaveBeenCalledTimes(2)
})

it('不同查询参数独立执行', async () => {
  const adapter = vi.fn(ok)
  await Promise.all([send(adapter, {}, { q: '甲' }), send(adapter, {}, { q: '乙' })])
  expect(adapter).toHaveBeenCalledTimes(2)
})

it('取消旧请求后仍能命中新请求缓存', async () => {
  const old = send(ok)
  let release = () => {}
  const latest = send(config => new Promise(resolve => {
    release = () => resolve(response(config, {}))
  }))
  expect(await old.catch(isCancelled)).toBe(true)
  const reused = send(ok, { cacheRequestFn: 'return' })
  release()
  await Promise.all([latest, reused])
  expect(reused).toBe(latest)
  expect(toast.error).not.toHaveBeenCalled()
})

it('主动取消不弹错', async () => {
  const pending = send(ok)
  pending.cancel?.()
  expect(await pending.catch(isCancelled)).toBe(true)
  expect(toast.error).not.toHaveBeenCalled()
})

it('过滤空字符串，保留零值与 false', async () => {
  const res = await send(ok, {}, { q: '', limit: 0, important: false })
  expect(res.config.params).toEqual({ limit: 0, important: false })
})

it('裸响应保留原结构', async () => {
  const res = await send(async config => response(config, { ok: true }))
  expect(res.data).toEqual({ ok: true })
})

it.each([true, false])('业务失败拒绝请求并遵循 showMessage=%s', async showMessage => {
  const failed = send(async config => response(config, { success: false, alertMsg: '加载失败' }), { showMessage })
  await expect(failed).rejects.toThrow('加载失败')
  expect(toast.error).toHaveBeenCalledTimes(Number(showMessage))
})

it.each([true, false])('401 保留 HTTP 状态且遵循 showMessage=%s', async showMessage => {
  const failed = send(async config => {
    throw new AxiosError('拒绝', undefined, config, undefined, response(config, { alertMsg: '请登录' }, 401))
  }, { showMessage })
  await expect(failed).rejects.toMatchObject({ response: { status: 401 } })
  expect(toast.error).toHaveBeenCalledTimes(Number(showMessage))
  if (showMessage) expect(toast.error).toHaveBeenCalledWith('请登录')
})

it.each([['ECONNABORTED', '请求超时，请稍后重试'], ['ERR_NETWORK', '离线']])('%s 后提示且允许重试', async (code, text) => {
  await expect(send(async () => { throw new AxiosError('离线', code) })).rejects.toMatchObject({ code })
  expect(toast.error).toHaveBeenCalledWith(text)
  await expect(send(ok, { cacheRequestFn: 'return' })).resolves.toMatchObject({ status: 200 })
})
