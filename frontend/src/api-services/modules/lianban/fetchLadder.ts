import { request } from '@/utils/request'

interface ReqParams {
  /** YYYY-MM-DD；不传则拉最新交易日并落盘 */
  date?: string
  /** true 时让后端绕过 TTL 强制重拉并覆盖当天快照 */
  refresh?: boolean
}

/**
 * 拉取某交易日的连板天梯。
 *
 * 用 return 而非全局默认的 cancel：StrictMode 下首次挂载会连发两次相同请求，
 * cancel 策略会把第一个 abort 掉，页面 catch 到 axios 的 "canceled" 误报成错误。
 */
export function fetch(params: ReqParams = {}) {
  return request.get<GlobalResponse<Lianban.LadderDetail>>(
    '/api/lianban',
    {
      query: {
        date: params.date,
        refresh: params.refresh ? 'true' : undefined,
      },
    },
    { cacheRequestFn: 'return' },
  )
}
