import { request } from '@/utils/request'

/** 资讯 Tab。 */
export function fetch(code: string) {
  return request.get<GlobalResponse<Stock.ListResult<Stock.NewsItem>>>(
    `/api/stock/${code}/news`,
  )
}
