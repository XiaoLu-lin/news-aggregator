import { request } from '@/utils/request'

interface ReqParams {
  /** 6 位股票代码，逗号分隔 */
  codes: string
  refresh?: boolean
}

/** 批量 K 线（含近 20 个交易日），供列表视图画走势。 */
export function fetch(params: ReqParams) {
  return request.get<GlobalResponse<Lianban.KlineDetail>>(
    '/api/lianban/kline',
    {
      query: {
        codes: params.codes,
        refresh: params.refresh ? 'true' : undefined,
      },
    },
    { cacheRequestFn: 'return' },
  )
}
