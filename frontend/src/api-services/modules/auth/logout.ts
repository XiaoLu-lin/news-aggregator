import { request } from '@/utils/request'

/** 退出登录，清除 cookie。 */
export function fetch() {
  return request.post<GlobalResponse<null>>('/api/auth/logout')
}
