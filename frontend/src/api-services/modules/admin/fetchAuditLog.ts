import { request } from '@/utils/request'

export function fetch(params?: { limit?: number }) {
  return request.get<GlobalResponse<Admin.AuditItem[]>>('/api/admin/audit', {
    query: params,
  })
}
