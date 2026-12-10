/** 公共类型：跨接口的全局响应包裹 + 通用状态。 */

/**
 * 全局 API 响应类型——skill 约定的完整 GlobalResponse。
 *
 * 关键：success 是业务成功标志，前端据此判断是否继续往下走；
 * alertMsg 是给用户看的提示，失败时弹窗展示。
 */
declare global {
  /** 统一响应包裹 */
  interface GlobalResponse<T = unknown> {
    /** 业务是否成功——前端核心判断字段 */
    success: boolean
    /** 业务数据 */
    data: T | null
    /** 用户可见的错误提示（弹窗/toast 用），成功时为空串 */
    alertMsg: string
    /** 业务状态码：200 成功 / 300 无权限 / 400 校验失败 / ... */
    statusCode: number
    /** 系统错误信息（供开发调试，不展示给用户） */
    errorMsg?: string
    /** 日志追踪号 */
    traceLogId?: string
  }

  /** 游标分页数据（本项目用游标而非 pageNum，后端返回 next） */
  interface CursorPage<T = unknown> {
    items: T[]
    count: number
    has_more: boolean
    next: string | null
  }

  /** 通用连接状态 */
  type ConnStatus = 'connecting' | 'live' | 'error'
}

export {}
