import { request } from '@/utils/request'

export function fetch(patch: Partial<Admin.RuntimeParams>) {
  return request.put<GlobalResponse<Admin.RuntimeParams>>('/api/admin/settings/params', {
    data: patch,
  })
}
