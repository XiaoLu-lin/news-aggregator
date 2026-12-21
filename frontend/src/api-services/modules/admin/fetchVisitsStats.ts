import { request } from '@/utils/request'

export function fetch(range: 'today' | '7d' | '30d') {
  return request.get<GlobalResponse<Admin.VisitsStats>>('/api/admin/visits/stats', {
    query: { range },
  })
}
