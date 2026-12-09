import { request } from '@/utils/request'

interface ReqParams {
  url: string
}

/** 试抓订阅地址，确认能解析再添加。 */
export function fetch(params: ReqParams) {
  return request.get<GlobalResponse<News.RssPreviewDetail>>('/api/rss/preview', {
    query: { url: params.url },
  })
}
