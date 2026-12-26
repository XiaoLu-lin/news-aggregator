import { request } from '@/utils/request'

export function fetch(target: Admin.RelayTargetInput) {
  return request.put<GlobalResponse<Admin.RelayConfig>>('/api/admin/rss-relay/target', { data: target })
}
