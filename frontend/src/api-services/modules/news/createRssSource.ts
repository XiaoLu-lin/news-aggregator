import { request } from '@/utils/request'

interface ReqParams {
  name: string
  url: string
  interval?: number
}

/** 新增一个 RSS / Atom 订阅源。 */
export function fetch(params: ReqParams) {
  return request.post<ApiResponse<News.SourceItem>>('/api/sources', { data: params })
}
