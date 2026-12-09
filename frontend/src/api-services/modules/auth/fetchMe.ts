import { request } from '@/utils/request'

/**
 * 用 cookie 恢复登录态。
 * 未登录返 401 是正常态——路由守卫据此跳登录页，不该弹 toast 打扰，
 * 所以显式关闭错误提示。
 */
export function fetch() {
  return request.get<GlobalResponse<Auth.UserDetail>>('/api/auth/me', undefined, {
    showMessage: false,
  })
}
