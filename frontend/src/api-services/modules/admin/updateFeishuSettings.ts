import { request } from '@/utils/request'

export function fetch(patch: Admin.FeishuUpdate) {
  return request.put<GlobalResponse<Admin.FeishuSettings>>('/api/admin/settings/feishu', {
    data: patch,
  })
}
