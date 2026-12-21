import { request } from '@/utils/request'

export function fetch() {
  return request.get<GlobalResponse<Admin.TaskState[]>>('/api/admin/ops/tasks')
}
