import { request } from '@/utils/request'

export function fetch() {
  return request.get<GlobalResponse<Admin.SourceOption[]>>('/api/admin/settings/sources')
}
