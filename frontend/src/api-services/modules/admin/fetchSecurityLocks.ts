import { request } from '@/utils/request'

export function fetch() {
  return request.get<GlobalResponse<Admin.LockItem[]>>('/api/admin/security/locks')
}
