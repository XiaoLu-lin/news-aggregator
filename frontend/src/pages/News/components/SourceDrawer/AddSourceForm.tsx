import { alreadyReported } from '@/utils/request'
import { useState } from 'react'
import { Button, Input } from '@/components'
import { cn } from '@/lib/utils'
import { createRssSource, previewRss } from '@/api-services/modules/news'

interface Props {
  onAdded: () => void | Promise<void>
  notify: (message: string) => void
}

/**
 * 添加 RSS / Atom 订阅源。
 *
 * 关键设计：先「试抓」再「添加」。用户填完地址先探一次能否解析，
 * 避免加进去才发现是 404、或者给的是普通网页而不是 feed；
 * 试抓结果会列出前三条标题，能直观确认抓的是不是想要的内容。
 */
export function AddSourceForm({ onAdded, notify }: Props) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [url, setUrl] = useState('')
  const [preview, setPreview] = useState<News.RssPreviewDetail | null>(null)
  const [pending, setPending] = useState(false)

  const reset = (): void => {
    setName('')
    setUrl('')
    setPreview(null)
  }

  /** 试抓：只探测，不落库。 */
  const probe = async (): Promise<void> => {
    const target = url.trim()
    if (!target) {
      notify('先填订阅地址')
      return
    }
    setPending(true)
    setPreview(null)
    try {
      const res = await previewRss.fetch({ url: target })
      setPreview(res.data.data ?? null)
    } catch (err) {
      if (!alreadyReported(err)) notify(err instanceof Error ? err.message : String(err))
    } finally {
      setPending(false)
    }
  }

  const submit = async (): Promise<void> => {
    const finalName = name.trim()
    const finalUrl = url.trim()
    if (!finalName || !finalUrl) {
      notify('名称和订阅地址都要填')
      return
    }
    setPending(true)
    try {
      await createRssSource.fetch({ name: finalName, url: finalUrl })
      await onAdded()
      notify(`已添加「${finalName}」`)
      reset()
      setOpen(false)
    } catch (err) {
      if (!alreadyReported(err)) notify(err instanceof Error ? err.message : String(err))
    } finally {
      setPending(false)
    }
  }

  if (!open) {
    return (
      <div className="border-b border-border py-3">
        <Button
          variant="ghost"
          size="xs"
          className="px-0 text-ring hover:text-foreground"
          onClick={() => setOpen(true)}
        >
          + 添加订阅源
        </Button>
      </div>
    )
  }

  return (
    <div className="space-y-2 border-b border-border py-3">
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-medium text-foreground">添加订阅源</span>
        <Button
          variant="ghost"
          size="xs"
          className="px-0 text-text-3 hover:text-foreground"
          onClick={() => {
            setOpen(false)
            reset()
          }}
        >
          取消
        </Button>
      </div>

      <Input
        value={name}
        onChange={(ev) => setName(ev.target.value)}
        placeholder="显示名称，如 36氪"
        aria-label="源名称"
        className="h-8 rounded-md border border-border px-2.5"
      />
      <Input
        value={url}
        onChange={(ev) => setUrl(ev.target.value)}
        placeholder="订阅地址 https://example.com/feed.xml"
        aria-label="订阅地址"
        spellCheck={false}
        className="h-8 rounded-md border border-border px-2.5"
      />

      <div className="flex items-center gap-2">
        <Button variant="outline" size="sm" onClick={() => void probe()} disabled={pending}>
          试抓
        </Button>
        <Button size="sm" onClick={() => void submit()} disabled={pending}>
          添加
        </Button>
      </div>

      {preview && (
        <div
          className={cn(
            'rounded-md px-2.5 py-2 text-xs leading-[1.7]',
            preview.ok ? 'bg-hover text-text-2' : 'bg-danger-soft text-destructive',
          )}
        >
          {preview.ok ? (
            <>
              <p className="font-medium">可解析，共 {preview.count ?? 0} 条</p>
              <ul className="mt-1 space-y-0.5 text-text-3">
                {preview.items.map((item, i) => (
                  <li key={i} className="truncate">
                    · {item.title || '(无标题)'}
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p>抓取失败：{preview.error ?? '未知原因'}</p>
          )}
        </div>
      )}
    </div>
  )
}
