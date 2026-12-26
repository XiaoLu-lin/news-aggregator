import { request } from '@/utils/request'

export function fetch(url: string) {
  return request.post<GlobalResponse<Admin.RelayPreviewItem[]>>('/api/admin/rss-relay/preview', { data: { url } })
}
