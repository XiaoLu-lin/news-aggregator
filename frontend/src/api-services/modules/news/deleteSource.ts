import { request } from '@/utils/request'

interface ReqParams {
  key: string
}

/** 删除一个自定义源，历史快讯保留。 */
export function fetch(params: ReqParams) {
  return request.delete<GlobalResponse<{ deleted: string }>>(
    `/api/sources/${encodeURIComponent(params.key)}`,
  )
}
