/** HTTP 基础封装：所有接口都经过这里。
 *
 * 认证走 httpOnly cookie，所有请求都必须带 credentials，
 * 否则浏览器不会跨域（localhost:5173 → 8000）发送 cookie。
 */

/** GET 一个 JSON。失败时抛 `${url} -> HTTP ${status}`。 */
export async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url, { cache: 'no-store', credentials: 'include' })
  if (!res.ok) throw new Error(`${url} -> HTTP ${res.status}`)
  return (await res.json()) as T
}

/**
 * 从错误响应里取出后端的 detail 字段。
 *
 * 后端业务异常统一带 detail（中文提示），能拿到就用它，拿不到才回退到默认文案——
 * 直接抛 HTTP 500 对使用者没有任何信息量。
 */
export async function readDetail(res: Response, fallback: string): Promise<string> {
  try {
    const payload = (await res.json()) as { detail?: string }
    if (payload?.detail) return payload.detail
  } catch {
    // 后端没给 JSON 就沿用默认文案
  }
  return fallback
}

/** 统一处理写请求，把后端 detail 里的中文提示原样抛出来。 */
export async function send<T>(url: string, method: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    cache: 'no-store',
    credentials: 'include',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) {
    throw new Error(await readDetail(res, `${method} ${url} -> HTTP ${res.status}`))
  }
  return (await res.json()) as T
}
