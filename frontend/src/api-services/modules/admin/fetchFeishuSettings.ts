import { request } from '@/utils/request'

export function fetch() {
  return request.get<GlobalResponse<Admin.FeishuSettings>>('/api/admin/settings/feishu')
}
