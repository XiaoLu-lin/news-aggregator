import { request } from '@/utils/request'

interface ReqParams {
  username: string
  password: string
}

/** 用户名 + 密码登录。 */
export function fetch(params: ReqParams) {
  return request.post<ApiResponse<Auth.TokenDetail>>('/api/auth/login', { data: params })
}
