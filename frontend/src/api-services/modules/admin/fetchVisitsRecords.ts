import { request } from '@/utils/request'

export function fetch(params: { date: string; page?: number; size?: number }) {
  return request.get<GlobalResponse<Admin.RecordsPage>>('/api/admin/visits/records', {
    query: params,
  })
}
