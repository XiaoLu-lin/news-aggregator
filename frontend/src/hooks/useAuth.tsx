import axios from 'axios'
import { SESSION_EXPIRED, withSessionLock } from '@/utils/request/session'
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

interface AuthValue {
  user: Auth.UserDetail | null
  /** 首次用 cookie 恢复登录态的过程未完成时为 true，路由守卫需等待它 */
  loading: boolean
  offline: boolean
  retry: () => void
  signIn: (username: string, password: string) => Promise<void>
  signUp: (username: string, password: string) => Promise<void>
  signOut: () => Promise<void>
}

const AuthContext = createContext<AuthValue | null>(null)

/** 全局登录态。挂载在 RouterProvider 外层，路由守卫才能读到。 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Auth.UserDetail | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [offline, setOffline] = useState(false)
  const retry = useCallback(() => setAttempt(n => n + 1), [])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let alive = true
    let timer: number | undefined
    const expire = () => {
      setUser(null)
      setLoading(false)
    }
    const restore = async () => {
      try {
        const res = await fetchMeApi.fetch()
        if (!alive) return
        setUser(res.data.data as Auth.UserDetail)
        setLoading(false)
      } catch (error) {
        if (!alive) return
        if (axios.isAxiosError(error) && error.response?.status === 401) expire()
        else {
          setOffline(true)
          timer = window.setTimeout(retry, 5000)
        }
      }
    }
    window.addEventListener(SESSION_EXPIRED, expire)
    setOffline(false)
    const slow = window.setTimeout(() => setOffline(true), 5000)
    void restore().finally(() => window.clearTimeout(slow))
    return () => {
      alive = false
      window.clearTimeout(slow)
      window.clearTimeout(timer)
      window.removeEventListener(SESSION_EXPIRED, expire)
    }
  }, [attempt, retry])

  const signIn = useCallback(async (username: string, password: string): Promise<void> => {
    await loginApi.fetch({ username, password })
    // 接口只回 username，再拉一次 me 拿完整用户信息
    const res = await fetchMeApi.fetch()
    setUser(res.data.data as Auth.UserDetail)
  }, [])

  const signUp = useCallback(async (username: string, password: string): Promise<void> => {
    await registerApi.fetch({ username, password })
    const res = await fetchMeApi.fetch()
    setUser(res.data.data as Auth.UserDetail)
  }, [])

  const signOut = useCallback(async (): Promise<void> => {
    await withSessionLock(() => logoutApi.fetch())
    setUser(null)
  }, [])

  return (
    <AuthContext.Provider value={{ user, loading, offline, retry, signIn, signUp, signOut }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth 必须在 AuthProvider 内使用')
  return ctx
}
