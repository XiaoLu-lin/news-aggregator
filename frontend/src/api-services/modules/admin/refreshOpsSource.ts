import { request } from '@/utils/request'

export function fetch(key: string) {
  return request.post<GlobalResponse<null>>(`/api/admin/ops/sources/${key}/refresh`)
}
