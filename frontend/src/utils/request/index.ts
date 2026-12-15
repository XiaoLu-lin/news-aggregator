import axios, { type AxiosError } from 'axios'
import { toast } from '@/components'
import { canRenew, recoveryFor } from './session'
import { Fetch } from './fetch'

const HTTP_UNAUTHORIZED = 401

/**
 * 全局 request 实例。
 *
 * - 走 Vite 代理（/api → 8000），生产由 Nginx 反代，路径保持一致
 * - withCredentials：httpOnly cookie 承载登录态，跨域也要带上
 * - cacheRequest：相同请求自动取消前一个，避免搜索防抖时的竞态
 * - beforeResponse：**业务失败（success=false）走正常响应，统一弹窗并中断**
 *
 * HTTP 层与业务层分离：后端除认证失效外都用 HTTP 200，
 * 业务成功失败靠响应体的 success 判断。这样 axios 都会进 beforeResponse，
 * 能统一拿到 alertMsg 弹窗，而不是掉进 responseError 只显示
 * "Request failed with status code 422"。
 *
 * SSE（/events）走 EventSource 直连，不经过这里。
 */
function filterEmptyFields(obj: Record<string, unknown>): Record<string, unknown> {
  if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return obj
  return Object.fromEntries(Object.entries(obj).filter(([, v]) => v !== ''))
}

const reported = new WeakSet<object>()

export function alreadyReported(error: unknown): boolean {
  return typeof error === 'object' && error !== null && reported.has(error)
}

export const request = new Fetch({
  recoveryFor,
  baseURL: '',
  timeout: 30_000,
  withCredentials: true,
  cacheRequest: true,
  cacheRequestFn: 'cancel',

  beforeRequest(config) {
    if (config.params && typeof config.params === 'object') {
      config.params = filterEmptyFields(config.params as Record<string, unknown>)
    }
    return config
  },

  beforeResponse(response) {
    const res = response.data as GlobalResponse<unknown>

    // 兼容非包裹响应（如 /healthz）：没有 success 字段就原样放行
    if (res === null || typeof res !== 'object' || typeof res.success !== 'boolean') {
      return response
    }

    // 无权限（业务码 300）：业务上视为失败，弹窗并中断
    // 真实 401 走 responseError，由路由守卫跳登录页
    if (!res.success) {
      const errMsg = res.alertMsg || '请求失败'
      const showMessage = (
        response.config as { otherOptions?: { showMessage?: boolean } }
      )?.otherOptions?.showMessage
      const failure = new Error(errMsg)
      if (showMessage !== false) {
        reported.add(failure)
        toast.error(errMsg)
      }
      // 抛成普通对象，调用方 catch 后从 .message 取到的是中文业务提示
      return Promise.reject(failure)
    }

    return response
  },

  responseError(error: AxiosError) {
    if (axios.isCancel(error) || error.code === 'ERR_CANCELED') {
      return Promise.reject(error)
    }

    // 401：默认弹窗告知用户（如登录失败「用户名或密码错误」）。
    // fetchMe 静默恢复登录态时传了 showMessage:false，那种不弹——路由守卫会跳登录页。
    if (error.response?.status === HTTP_UNAUTHORIZED) {
      if (canRenew(error.config?.url)) return Promise.reject(error)
      const showMessage = (
        error.config as { otherOptions?: { showMessage?: boolean } } | undefined
      )?.otherOptions?.showMessage
      if (showMessage !== false) {
        const payload = error.response?.data as GlobalResponse<unknown> | undefined
        reported.add(error)
        toast.error(payload?.alertMsg || '登录已过期，请重新登录')
      }
      return Promise.reject(error)
    }

    if (error.config?.url === '/api/auth/me' || error.config?.url === '/api/auth/refresh') {
      return Promise.reject(error)
    }
    if (error.code === 'ECONNABORTED') {
      reported.add(error)
      toast.error('请求超时，请稍后重试')
      return Promise.reject(error)
    }

    // 非 200 的 HTTP 错误（如 500）：后端异常处理器没兜住的情况
    const payload = error.response?.data as GlobalResponse<unknown> | undefined
    const errMsg = payload?.alertMsg || error.message || '网络错误'
    reported.add(error)
    toast.error(errMsg)
    return Promise.reject(error)
  },
})

/**
 * 判断错误是否因请求去重（cacheRequestFn:'cancel'）取消。
 * 这类错误不是业务失败——同参的新请求正在跑，调用方应忽略、不要写空数据或清状态。
 */
export function isCancelled(err: unknown): boolean {
  return axios.isCancel(err) || (err as { code?: string } | null)?.code === 'ERR_CANCELED'
}
