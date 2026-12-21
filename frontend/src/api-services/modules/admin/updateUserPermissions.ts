import { request } from '@/utils/request'

export function fetch(userId: string, permissions: string[]) {
  return request.put<GlobalResponse<{ id: string; permissions: string[] }>>(
    `/api/admin/users/${userId}/permissions`,
    { data: { permissions } },
  )
}
