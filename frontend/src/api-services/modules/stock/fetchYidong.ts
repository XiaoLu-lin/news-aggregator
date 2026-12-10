import { request } from '@/utils/request'

/** 异动 Tab。 */
export function fetch(code: string) {
  return request.get<GlobalResponse<Stock.ListResult<Stock.YidongItem>>>(
    `/api/stock/${code}/yidong`,
  )
}
