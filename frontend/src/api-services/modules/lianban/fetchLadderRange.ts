import { request } from '@/utils/request'

interface ReqParams {
  start: string
  end: string
  refresh?: boolean
}

/** 多日连板矩阵（高度 × 交易日），数据源自带历史，不落快照表。 */
export function fetch(params: ReqParams) {
  return request.get<GlobalResponse<Lianban.RangeDetail>>(
    '/api/lianban/range',
    {
      query: {
        start: params.start,
        end: params.end,
        refresh: params.refresh ? 'true' : undefined,
      },
    },
    { cacheRequestFn: 'return' },
  )
}
