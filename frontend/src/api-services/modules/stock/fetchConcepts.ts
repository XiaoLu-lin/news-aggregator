import { request } from '@/utils/request'

interface ReqParams {
  code: string
  /** 逗号分隔的概念，如 存储芯片,机器人概念 */
  gn: string
}

/** 概念匹配 Tab（含腾讯行情补的涨幅/流通市值）。 */
export function fetch(params: ReqParams) {
  return request.get<GlobalResponse<Stock.ConceptData>>(
    `/api/stock/${params.code}/concepts`,
    { query: { gn: params.gn } },
  )
}
