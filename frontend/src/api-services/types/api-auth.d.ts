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
    /** 管理员角色，super/admin 隐含全部权限；super 仅由启动 seed/迁移产生 */
    role: 'super' | 'admin' | 'user'
    /** 单独授权给普通用户的权限键（admin 角色不依赖它） */
    permissions: string[]
  }
}
