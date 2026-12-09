import { request } from '@/utils/request'

/** 请求参数：只在当前文件内用，不 export */
interface ReqParams {
  limit?: number
  before?: string | null
  q?: string
  important?: boolean
  source?: string
}

/** 分页拉取快讯。before 传上一页的 next 游标，不传取最新一页。 */
export function fetch(params: ReqParams) {
  return request.get<GlobalResponse<News.PageDetail>>('/api/news', {
    query: {
      limit: params.limit ?? 30,
      before: params.before,
      q: params.q,
      important: params.important ? 'true' : undefined,
      source: params.source,
    },
  })
}
