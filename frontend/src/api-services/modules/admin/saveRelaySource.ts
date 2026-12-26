import { request } from '@/utils/request'

export function fetch(source: Admin.RelaySourceInput) {
  return request.put<GlobalResponse<Admin.RelayConfig>>('/api/admin/rss-relay/source', { data: source })
}
