import { request } from '@/utils/request'

export function fetch(targetId: string) {
  return request.post<GlobalResponse<{ sent: number; missing: string[] }>>(`/api/admin/rss-relay/target/${targetId}/test`)
}
