import { request } from '@/utils/request'

export function fetch() {
  return request.get<GlobalResponse<Admin.RuntimeParams>>('/api/admin/settings/params')
}
