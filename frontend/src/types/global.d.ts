/**
 * 全局 API 响应类型——所有接口统一 {code, msg, data}。
 *
 * declare global 让它在任意文件里直接可用，无需 import。
 * 按项目后端契约定制（skill 原版是 success/alertMsg，这里换成 code/msg）。
 */
declare global {
  /** 统一响应包裹。code=0 成功，非 0 看 msg。 */
  interface ApiResponse<T = unknown> {
    code: number
    msg: string
    data: T | null
  }

  /** 游标分页数据（本项目用游标而非 pageNum，后端返回 next） */
  interface CursorPage<T = unknown> {
    items: T[]
    count: number
    has_more: boolean
    next: string | null
  }
}

export {}
