import { request } from '@/utils/request'

export function fetch(userId: string, role: 'admin' | 'user') {
  return request.put<GlobalResponse<{ id: string; role: string }>>(
    `/api/admin/users/${userId}/role`,
    { data: { role } },
  )
}
