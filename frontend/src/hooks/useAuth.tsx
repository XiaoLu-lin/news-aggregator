import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react'
import { fetchMe, login as apiLogin, logout as apiLogout, register as apiRegister } from '@/service'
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
    fetchMe()
      .then((me) => alive && setUser(me))
      .catch(() => alive && setUser(null))
      .finally(() => alive && setLoading(false))
    return () => {
      alive = false
    }
  }, [])

  const signIn = useCallback(async (username: string, password: string): Promise<void> => {
    await apiLogin(username, password)
    // 接口只回 username，再拉一次 me 拿完整用户信息
    setUser(await fetchMe())
  }, [])

  const signUp = useCallback(async (username: string, password: string): Promise<void> => {
    await apiRegister(username, password)
    setUser(await fetchMe())
  }, [])

  const signOut = useCallback(async (): Promise<void> => {
    await apiLogout()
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
