import { request } from '@/utils/request'

export function fetch() {
  return request.get<GlobalResponse<Admin.SourceHealth[]>>('/api/admin/ops/sources')
}
