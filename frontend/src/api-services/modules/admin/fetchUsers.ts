import { request } from '@/utils/request'

export function fetch(params: { q?: string; page?: number; size?: number }) {
  return request.get<GlobalResponse<Admin.UsersPage>>('/api/admin/users', { query: params })
}
