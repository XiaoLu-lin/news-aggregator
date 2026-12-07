import type { CalendarData, CalendarRange, NewsPage, RssPreview, SourceInfo } from './types'

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url, { cache: 'no-store' })
  if (!res.ok) throw new Error(`${url} -> HTTP ${res.status}`)
  return (await res.json()) as T
}

/** 统一处理写请求，把后端 detail 里的中文提示原样抛出来。 */
async function send<T>(url: string, method: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    cache: 'no-store',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) {
    let message = `${method} ${url} -> HTTP ${res.status}`
    try {
      const payload = (await res.json()) as { detail?: string }
      if (payload?.detail) message = payload.detail
    } catch {
      // 后端没给 JSON 就沿用状态码信息
    }
    throw new Error(message)
  }
  return (await res.json()) as T
}

/** 分页拉取快讯。before 传上一页返回的 next 游标，不传即取最新一页。 */
export async function fetchNewsPage(params: {
  limit?: number
  before?: string | null
  q?: string
  important?: boolean
  source?: string
}): Promise<NewsPage> {
  const sp = new URLSearchParams()
  sp.set('limit', String(params.limit ?? 30))
  if (params.before) sp.set('before', params.before)
  if (params.q) sp.set('q', params.q)
  if (params.important) sp.set('important', 'true')
  if (params.source) sp.set('source', params.source)
  return getJson<NewsPage>(`/api/news?${sp.toString()}`)
}

/** 拉取全部数据源的配置与状态。 */
export async function fetchSources(): Promise<SourceInfo[]> {
  const data = await getJson<{ items: SourceInfo[] }>('/api/sources')
  return data.items
}

/** 局部更新一个源：可改 name / enabled / visible / interval / sort。 */
export async function patchSource(
  key: string,
  body: Partial<Pick<SourceInfo, 'name' | 'enabled' | 'visible' | 'interval' | 'sort'>>,
): Promise<SourceInfo> {
  return send<SourceInfo>(`/api/sources/${encodeURIComponent(key)}`, 'PATCH', body)
}

/** 新增一个 RSS / Atom 订阅源。 */
export async function createRssSource(body: {
  name: string
  url: string
  interval?: number
}): Promise<SourceInfo> {
  return send<SourceInfo>('/api/sources', 'POST', body)
}

/** 删除一个自定义源，历史快讯保留。 */
export async function deleteSource(key: string): Promise<{ deleted: string }> {
  return send<{ deleted: string }>(`/api/sources/${encodeURIComponent(key)}`, 'DELETE')
}

/** 试抓订阅地址，确认能解析再添加。 */
export async function previewRss(url: string): Promise<RssPreview> {
  return getJson<RssPreview>(`/api/rss/preview?url=${encodeURIComponent(url)}`)
}

/**
 * 财经日历事件清单。
 *
 * 单独走一遍 fetch 而不是复用 getJson：后端源站故障会带中文 detail，
 * 这里要把它原样抛给界面，避免「加载失败」被误读成「今天没安排」。
 * refresh 为 true 时让后端绕过自身的 1 小时缓存，供界面「刷新」按钮使用。
 */
export async function fetchCalendar(
  range: CalendarRange,
  options: { refresh?: boolean } = {},
): Promise<CalendarData> {
  const qs = new URLSearchParams({ range })
  if (options.refresh) qs.set('refresh', 'true')
  const res = await fetch(`/api/calendar?${qs.toString()}`, { cache: 'no-store' })
  if (!res.ok) {
    let message = `财经日历加载失败（HTTP ${res.status}）`
    try {
      const payload = (await res.json()) as { detail?: string }
      if (payload?.detail) message = payload.detail
    } catch {
      // 后端没给 JSON 就沿用状态码信息
    }
    throw new Error(message)
  }
  return (await res.json()) as CalendarData
}
