import { request } from '@/utils/request'

export function fetch() {
  return request.post<GlobalResponse<null>>('/api/auth/refresh', undefined, {
    showMessage: false,
    cacheRequestFn: 'return',
  })
}
