import { request } from '@/utils/request'

export function fetch(params?: { limit?: number }) {
  return request.get<GlobalResponse<Admin.PushLogItem[]>>('/api/admin/ops/pushes', {
    query: params,
  })
}
