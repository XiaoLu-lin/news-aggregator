import { request } from '@/utils/request'

interface ReqParams {
  keys: string[]
}

/** 拖拽排序后一次性提交新的顺序。 */
export function fetch(params: ReqParams) {
  return request.put<GlobalResponse<null>>('/api/sources/order', { data: params })
}
