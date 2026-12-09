import { request } from '@/utils/request'

interface ReqParams {
  username: string
  password: string
}

/** 注册即登录。 */
export function fetch(params: ReqParams) {
  return request.post<GlobalResponse<Auth.TokenDetail>>('/api/auth/register', { data: params })
}
