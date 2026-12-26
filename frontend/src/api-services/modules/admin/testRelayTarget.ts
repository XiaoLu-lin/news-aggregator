import { request } from '@/utils/request'

export function fetch(targetId: string) {
  return request.post<GlobalResponse<{ sent: boolean }>>(`/api/admin/rss-relay/target/${targetId}/test`)
}
