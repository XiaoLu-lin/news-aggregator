/** 认证接口的响应类型（全局 namespace，无需 import）。 */
declare namespace Auth {
  /** 注册/登录成功 */
  interface TokenDetail {
    access_token: string
    token_type: string
    username: string
  }

  /** 当前用户 */
  interface UserDetail {
    id: string
    username: string
    created_at: string
  }
}
