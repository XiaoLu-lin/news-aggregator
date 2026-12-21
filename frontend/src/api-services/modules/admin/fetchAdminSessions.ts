import { request } from '@/utils/request'

export function fetch() {
  return request.get<GlobalResponse<Admin.SessionGroup[]>>('/api/admin/sessions')
}
