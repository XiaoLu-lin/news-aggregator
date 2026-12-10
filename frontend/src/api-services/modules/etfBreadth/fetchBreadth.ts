import { request } from '@/utils/request'

/** ETF 分时累计成交额（最新交易日）。用 return 策略避免 StrictMode 双跑误报。 */
export function fetch() {
  return request.get<GlobalResponse<EtfBreadth.Result>>(
    '/api/etf-breadth',
    {},
    { cacheRequestFn: 'return' },
  )
}
