import { request } from '@/utils/request'

export function fetch(userId: string) {
  return request.delete<GlobalResponse<null>>(`/api/admin/sessions/${userId}`)
}
