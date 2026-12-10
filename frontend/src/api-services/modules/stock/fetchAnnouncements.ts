import { request } from '@/utils/request'

/** 公告 Tab。 */
export function fetch(code: string) {
  return request.get<GlobalResponse<Stock.ListResult<Stock.Announcement>>>(
    `/api/stock/${code}/announcements`,
  )
}
