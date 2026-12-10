import { request } from '@/utils/request'

/** K 线 + 简介 + 涨跌停炸 + 尾盘封单。 */
export function fetch(code: string) {
  return request.get<GlobalResponse<Stock.StockDetail>>(`/api/stock/${code}/detail`)
}
