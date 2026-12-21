import { request } from '@/utils/request'

/** 权限键注册表，供用户管理页渲染勾选项。 */
export function fetch() {
  return request.get<GlobalResponse<Admin.PermissionItem[]>>('/api/admin/permissions')
}
