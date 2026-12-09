/** 数据源配置接口（快讯页的「数据源」抽屉用）。 */
import type { RssPreview, SourceInfo } from '@/types'
import { getJson, send } from '../client'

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

/** 拖拽排序后一次性提交新的顺序。 */
export async function reorderSources(keys: string[]): Promise<void> {
  await send('/api/sources/order', 'PUT', { keys })
}
