import { AxiosError, AxiosHeaders, type AxiosAdapter, type InternalAxiosRequestConfig } from 'axios'
import { expect, it, vi } from 'vitest'
import { request } from './index'
import { SESSION_EXPIRED } from './session'

const refresh = vi.hoisted(() => vi.fn())
vi.mock('@/api-services/modules/auth', () => ({ refresh: { fetch: refresh } }))

function unauthorized(config?: InternalAxiosRequestConfig) {
  return new AxiosError('登录过期', undefined, config, undefined, {
    status: 401, data: {}, headers: {}, statusText: '', config: config ?? { headers: new AxiosHeaders() },
  })
}

function get(url: string, adapter: AxiosAdapter) {
  return request.get(url, undefined, { originOptions: { adapter }, showMessage: false })
}

it('并发 401 共享一次轮换，各自重试一次', async () => {
  let renewed = false
  refresh.mockImplementationOnce(async () => { renewed = true })
  const adapter = vi.fn<AxiosAdapter>(async config => {
    if (!renewed) throw unauthorized(config)
    return { config, data: { success: true }, status: 200, statusText: '', headers: {} }
  })
  await Promise.all([get('/api/auth/me', adapter), get('/api/news', adapter)])
  expect(refresh).toHaveBeenCalledOnce()
  expect(adapter).toHaveBeenCalledTimes(4)
})

it.each(['login', 'register', 'logout', 'refresh'])('%s 的 401 不触发续期', async path => {
  await expect(get('/api/auth/' + path, async config => { throw unauthorized(config) })).rejects.toThrow()
  expect(refresh).not.toHaveBeenCalled()
})

it('续期后仍为 401 时停止重试并通知路由', async () => {
  const expired = vi.fn()
  window.addEventListener(SESSION_EXPIRED, expired, { once: true })
  const adapter = vi.fn<AxiosAdapter>(async config => { throw unauthorized(config) })
  await expect(get('/api/news', adapter)).rejects.toThrow()
  expect(adapter).toHaveBeenCalledTimes(2)
  expect(expired).toHaveBeenCalledOnce()
})

it('刷新接口拒绝续期时不重发原请求', async () => {
  refresh.mockRejectedValueOnce(unauthorized())
  const adapter = vi.fn<AxiosAdapter>(async config => { throw unauthorized(config) })
  await expect(get('/api/news', adapter)).rejects.toThrow()
  expect(adapter).toHaveBeenCalledOnce()
})

it('刷新网络故障不清除登录态', async () => {
  refresh.mockRejectedValueOnce(new Error('网络故障'))
  const expired = vi.fn()
  window.addEventListener(SESSION_EXPIRED, expired)
  try {
    await expect(get('/api/news', async config => { throw unauthorized(config) })).rejects.toThrow('网络故障')
    expect(expired).not.toHaveBeenCalled()
  } finally {
    window.removeEventListener(SESSION_EXPIRED, expired)
  }
})
