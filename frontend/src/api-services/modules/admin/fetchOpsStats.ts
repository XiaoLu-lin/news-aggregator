import { request } from '@/utils/request'

export function fetch() {
  return request.get<GlobalResponse<Admin.OpsStats>>('/api/admin/ops/stats')
}
