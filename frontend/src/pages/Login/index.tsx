import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { useAuth } from '@/hooks/useAuth'

export function LoginPage() {
  const { signIn } = useAuth()
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (ev: FormEvent): Promise<void> => {
    ev.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await signIn(username, password)
      navigate('/', { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : '登录失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center px-6">
      <Card className="w-full max-w-sm p-6">
        <h1 className="text-lg font-semibold text-foreground">登录</h1>
        <p className="mt-1 text-xs text-text-3">登录后可查看你的快讯和财经日历</p>

        <form onSubmit={(ev) => void submit(ev)} className="mt-5 space-y-3">
          <Input
            value={username}
            onChange={(ev) => setUsername(ev.target.value)}
            placeholder="用户名"
            aria-label="用户名"
            autoComplete="username"
            className="h-9 rounded-md border border-border px-3"
          />
          <Input
            value={password}
            onChange={(ev) => setPassword(ev.target.value)}
            type="password"
            placeholder="密码"
            aria-label="密码"
            autoComplete="current-password"
            className="h-9 rounded-md border border-border px-3"
          />

          {error && <p className="text-xs leading-[1.7] text-destructive">{error}</p>}

          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? '登录中…' : '登录'}
          </Button>
        </form>

        <p className="mt-4 text-center text-xs text-text-3">
          还没有账号？
          <Link to="/register" className="ml-1 text-ring hover:underline">
            注册
          </Link>
        </p>
      </Card>
    </div>
  )
}
