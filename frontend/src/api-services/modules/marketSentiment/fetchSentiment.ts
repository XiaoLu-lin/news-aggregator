import { request } from '@/utils/request'

/** 最近 N 个交易日的市场情绪快照。用 return 策略避免 StrictMode 双跑误报。 */
export function fetch(limit: number = 10) {
  return request.get<GlobalResponse<MarketSentiment.Result>>(
    '/api/market-sentiment',
    { query: { limit } },
    { cacheRequestFn: 'return' },
  )
}
