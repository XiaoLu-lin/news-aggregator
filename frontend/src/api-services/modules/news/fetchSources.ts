import { request } from '@/utils/request'

/** 拉取当前用户的数据源配置与运行状态。 */
export function fetch() {
  return request.get<GlobalResponse<News.SourcesDetail>>('/api/sources')
}
