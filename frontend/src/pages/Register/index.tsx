import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { useAuth } from '@/hooks/useAuth'

export function RegisterPage() {
  const { signUp } = useAuth()
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (ev: FormEvent): Promise<void> => {
    ev.preventDefault()
    if (password !== confirm) {
      setError('两次输入的密码不一致')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await signUp(username, password)
      navigate('/', { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : '注册失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center px-6">
      <Card className="w-full max-w-sm p-6">
        <h1 className="text-lg font-semibold text-foreground">注册</h1>
        <p className="mt-1 text-xs text-text-3">用户名 3–32 位，密码至少 6 位</p>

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
            autoComplete="new-password"
            className="h-9 rounded-md border border-border px-3"
          />
          <Input
            value={confirm}
            onChange={(ev) => setConfirm(ev.target.value)}
            type="password"
            placeholder="确认密码"
            aria-label="确认密码"
            autoComplete="new-password"
            className="h-9 rounded-md border border-border px-3"
          />

          {error && <p className="text-xs leading-[1.7] text-destructive">{error}</p>}

          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? '注册中…' : '注册'}
          </Button>
        </form>

        <p className="mt-4 text-center text-xs text-text-3">
          已有账号？
          <Link to="/login" className="ml-1 text-ring hover:underline">
            登录
          </Link>
        </p>
      </Card>
    </div>
  )
}
