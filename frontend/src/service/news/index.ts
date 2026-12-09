/** 聚合快讯接口。 */
import type { NewsPage } from '@/types'
import { getJson } from '../client'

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
