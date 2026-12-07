import { useEffect, useRef, useState } from 'react'
import type { ConnStatus, NewsItem } from '../types'

interface Handlers {
  onSnapshot: (items: NewsItem[]) => void
  onFlash: (item: NewsItem) => void
}

/**
 * 订阅后端 SSE 事件流。
 *
 * EventSource 断线会自动重连（浏览器内置），重连后会重新收到 snapshot，
 * 因此这里不需要手写重连逻辑，只需把连接状态反映到 UI。
 */
export function useEventStream(handlers: Handlers): ConnStatus {
  const [status, setStatus] = useState<ConnStatus>('connecting')
  const ref = useRef(handlers)

  useEffect(() => {
    ref.current = handlers
  })

  useEffect(() => {
    const es = new EventSource('/events')

    es.addEventListener('open', () => setStatus('live'))

    es.addEventListener('snapshot', (ev) => {
      const payload = JSON.parse((ev as MessageEvent).data) as { items: NewsItem[] }
      ref.current.onSnapshot(payload.items ?? [])
      setStatus('live')
    })

    es.addEventListener('flash', (ev) => {
      ref.current.onFlash(JSON.parse((ev as MessageEvent).data) as NewsItem)
    })

    es.onerror = () => setStatus('error')

    return () => es.close()
  }, [])

  return status
}
