import { request } from '@/utils/request'

export function fetch(key: string, enabled: boolean) {
  return request.put<GlobalResponse<{ key: string; enabled: boolean; users: number }>>(
    `/api/admin/ops/sources/${key}/enabled`,
    { data: { enabled } },
  )
}
