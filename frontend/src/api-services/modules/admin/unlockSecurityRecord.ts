import { request } from '@/utils/request'

export function fetch(recordId: string) {
  return request.post<GlobalResponse<Admin.LockItem>>(
    `/api/admin/security/locks/${recordId}/unlock`,
  )
}
