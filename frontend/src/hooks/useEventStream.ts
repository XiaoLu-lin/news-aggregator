import { fetchMe } from '@/api-services/modules/auth'
import { useEffect, useRef, useState } from 'react'

interface Handlers {
  onSnapshot: (items: News.Item[]) => void
  onFlash: (item: News.Item) => void
}

/**
 * 订阅后端 SSE 事件流。
 *
 * EventSource 断线会自动重连（浏览器内置），重连后会重新收到 snapshot，
 * 浏览器停止重连时，通过 me 检查并恢复会话，再订阅。
 */
export function useEventStream(handlers: Handlers): ConnStatus {
  const [status, setStatus] = useState<ConnStatus>('connecting')
  const ref = useRef(handlers)

  useEffect(() => {
    ref.current = handlers
  })

  useEffect(() => {
    let stopped = false
    let timer: number | undefined
    let current: EventSource | undefined

    async function resume() {
      try {
        await fetchMe.fetch()
        if (!stopped) connect()
      } catch {
        // 认证失效由 AuthProvider 处理，短暂断网时继续等待恢复。
        if (!stopped) timer = window.setTimeout(resume, 5000)
      }
    }

    function connect() {
      const es = new EventSource('/events')

      es.addEventListener('open', () => setStatus('live'))

      es.addEventListener('snapshot', (ev) => {
        const payload = JSON.parse((ev as MessageEvent).data) as { items: News.Item[] }
        ref.current.onSnapshot(payload.items ?? [])
        setStatus('live')
      })

      es.addEventListener('flash', (ev) => {
        ref.current.onFlash(JSON.parse((ev as MessageEvent).data) as News.Item)
      })

      current = es
      es.onerror = () => {
        setStatus('error')
        if (!stopped && es.readyState === EventSource.CLOSED) {
          window.clearTimeout(timer)
          timer = window.setTimeout(resume, 3000)
        }
      }
    }

    connect()
    return () => {
      stopped = true
      window.clearTimeout(timer)
      current?.close()
    }
  }, [])

  return status
}
