import { request } from '@/utils/request'

interface ReqParams {
  key: string
  name?: string
  enabled?: boolean
  visible?: boolean
  interval?: number
  sort?: number
}

/** 局部更新一个源的配置。 */
export function fetch(params: ReqParams) {
  const { key, ...body } = params
  return request.patch<GlobalResponse<News.SourceItem>>(
    `/api/sources/${encodeURIComponent(key)}`,
    { data: body },
  )
}
