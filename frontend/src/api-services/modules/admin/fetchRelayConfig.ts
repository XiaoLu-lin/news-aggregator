import { request } from '@/utils/request'

export function fetch() {
  return request.get<GlobalResponse<Admin.RelayConfig>>('/api/admin/rss-relay')
}
