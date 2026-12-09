/** 认证接口。认证状态由 httpOnly cookie 承载，这里只关心调用与错误。 */
import type { TokenResponse, UserResponse } from '@/types'
import { getJson, send } from '../client'

export async function register(username: string, password: string): Promise<TokenResponse> {
  return send<TokenResponse>('/api/auth/register', 'POST', { username, password })
}

export async function login(username: string, password: string): Promise<TokenResponse> {
  return send<TokenResponse>('/api/auth/login', 'POST', { username, password })
}

export async function logout(): Promise<void> {
  await send('/api/auth/logout', 'POST')
}

/** 用 cookie 恢复登录态；未登录时后端返回 401，由调用方处理。 */
export async function fetchMe(): Promise<UserResponse> {
  return getJson<UserResponse>('/api/auth/me')
}
