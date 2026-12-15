import axios from 'axios'

export const SESSION_EXPIRED = 'auth:expired'
let pending: Promise<void> | undefined
let generation = 0

export function canRenew(url = '') {
  return url.startsWith('/api/') && (!url.startsWith('/api/auth/') || url === '/api/auth/me')
}

export async function withSessionLock<T>(action: () => Promise<T>): Promise<T> {
  if (navigator.locks) return navigator.locks.request('auth-refresh', action)
  return action()
}

async function renew() {
  const { refresh } = await import('@/api-services/modules/auth')
  // 同源标签页共享 Cookie，串行轮换以免同时消费相同的刷新凭证。
  await withSessionLock(() => refresh.fetch())
  generation++
}

export function recoveryFor(url: string) {
  if (!canRenew(url)) return undefined
  const started = generation
  return async function recover<T>(retry: () => Promise<T>): Promise<T> {
    try {
      if (started === generation) {
        pending ??= renew().finally(() => { pending = undefined })
        await pending
      }
      return await retry()
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 401) {
        window.dispatchEvent(new Event(SESSION_EXPIRED))
      }
      throw error
    }
  }
}
