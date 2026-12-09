import axios, { type AxiosError } from 'axios'
import { toast } from 'sonner'
import { Fetch } from './fetch'

/**
 * 全局 request 实例。
 *
 * - 走 Vite 代理（/api → 8000），生产由 Nginx 反代，路径保持一致
 * - withCredentials：httpOnly cookie 承载登录态，跨域也要带上
 * - cacheRequest：相同请求自动取消前一个，避免搜索防抖时的竞态
 * - beforeResponse：code !== 0 统一 toast.error(msg) 并 reject
 *
 * SSE（/events）走 EventSource 直连，不经过这里——EventSource 无法自定义
 * 拦截器，也不该被 JSON 包裹。
 */
function filterEmptyFields(obj: Record<string, unknown>): Record<string, unknown> {
  if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return obj
  return Object.fromEntries(Object.entries(obj).filter(([, v]) => v !== ''))
}

export const request = new Fetch({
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
    const res = response.data as ApiResponse<unknown>

    // 后端异常处理器统一输出 {code,msg,data:null}
    if (res?.code !== undefined && res.code !== 0) {
      const errMsg = res.msg || '请求失败'
      if ((response.config as { otherOptions?: { showMessage?: boolean } })?.otherOptions?.showMessage !== false) {
        toast.error(errMsg)
      }
      // 抛成普通对象，调用方 catch 后统一从 .message 取文案
      return Promise.reject(new Error(errMsg))
    }
    return response
  },

  responseError(error: AxiosError) {
    // 取消的请求不提示（请求去重或组件卸载）
    if (axios.isCancel(error) || error.code === 'ERR_CANCELED') {
      return Promise.reject(error)
    }

    // 401：未登录是正常态，路由守卫会跳登录页，不弹 toast 打扰
    if (error.response?.status === 401) {
      return Promise.reject(error)
    }

    if (error.code === 'ECONNABORTED') {
      toast.error('请求超时，请稍后重试')
      return Promise.reject(error)
    }

    const payload = error.response?.data as ApiResponse<unknown> | undefined
    const errMsg = payload?.msg || error.message || '网络错误'
    toast.error(errMsg)
    return Promise.reject(error)
  },
})
