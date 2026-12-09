import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react'
import {
  fetchMe as fetchMeApi,
  login as loginApi,
  logout as logoutApi,
  register as registerApi,
} from '@/api-services/modules/auth'
import type { UserResponse } from '@/types'

interface AuthValue {
  user: UserResponse | null
  /** 首次用 cookie 恢复登录态的过程未完成时为 true，路由守卫需等待它 */
  loading: boolean
  signIn: (username: string, password: string) => Promise<void>
  signUp: (username: string, password: string) => Promise<void>
  signOut: () => Promise<void>
}

const AuthContext = createContext<AuthValue | null>(null)

/** 全局登录态。挂载在 RouterProvider 外层，路由守卫才能读到。 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserResponse | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let alive = true
    fetchMeApi
      .fetch()
      .then((res) => alive && setUser(res.data.data as UserResponse))
      .catch(() => alive && setUser(null))
      .finally(() => alive && setLoading(false))
    return () => {
      alive = false
    }
  }, [])

  const signIn = useCallback(async (username: string, password: string): Promise<void> => {
    await loginApi.fetch({ username, password })
    // 接口只回 username，再拉一次 me 拿完整用户信息
    const res = await fetchMeApi.fetch()
    setUser(res.data.data as UserResponse)
  }, [])

  const signUp = useCallback(async (username: string, password: string): Promise<void> => {
    await registerApi.fetch({ username, password })
    const res = await fetchMeApi.fetch()
    setUser(res.data.data as UserResponse)
  }, [])

  const signOut = useCallback(async (): Promise<void> => {
    await logoutApi.fetch()
    setUser(null)
  }, [])

  return (
    <AuthContext.Provider value={{ user, loading, signIn, signUp, signOut }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth 必须在 AuthProvider 内使用')
  return ctx
}
