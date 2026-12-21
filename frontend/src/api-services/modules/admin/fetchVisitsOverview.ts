import { request } from '@/utils/request'

export function fetch(range: 'today' | '7d' | '30d') {
  return request.get<GlobalResponse<Admin.VisitsOverview>>('/api/admin/visits/overview', {
    query: { range },
  })
}
