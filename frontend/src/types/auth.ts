/** 认证接口的类型。 */
export interface TokenResponse {
  access_token: string
  token_type: string
  username: string
}

export interface UserResponse {
  id: string
  username: string
  created_at: string
}
