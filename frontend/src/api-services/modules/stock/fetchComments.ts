import { request } from '@/utils/request'

/** 讨论 Tab。 */
export function fetch(code: string) {
  return request.get<GlobalResponse<Stock.ListResult<Stock.Comment>>>(
    `/api/stock/${code}/comments`,
  )
}
