import { useEffect, useState } from 'react'
import { deleteSource, patchSource } from '../api'
import type { SourceInfo } from '../types'
import { SOURCE_COLORS, sourceStatus } from '../utils'

interface Props {
  open: boolean
  sources: SourceInfo[]
  onClose: () => void
  onChanged: () => void | Promise<void>
  notify: (message: string) => void
}

/**
 * 数据源管理抽屉。
 *
 * 每个源只有一个开关：开 = 采集且显示，关 = 不采集也不显示。
 * 采集间隔属于系统内部参数，不暴露给使用者——由适配器默认值和后端自适应降频决定。
 */
export function SourceDrawer({ open, sources, onClose, onChanged, notify }: Props) {
  const [busy, setBusy] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    const onKey = (ev: KeyboardEvent): void => {
      if (ev.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null

  const toggle = async (source: SourceInfo): Promise<void> => {
    const next = !source.enabled
    setBusy(source.key)
    try {
      // 采集与显示始终保持一致：使用者只需要「这个源要不要」
      await patchSource(source.key, { enabled: next, visible: next })
      await onChanged()
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(null)
    }
  }

  const remove = async (source: SourceInfo): Promise<void> => {
    if (!window.confirm(`删除「${source.name}」？历史快讯会保留。`)) {
      return
    }
    setBusy(source.key)
    try {
      await deleteSource(source.key)
      await onChanged()
      notify(`已删除「${source.name}」`)
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      <div className="drawer-mask" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-label="数据源管理">
        <div className="drawer-head">
          <div>
            <h3>数据源</h3>
            <p>关掉的源不再抓取，也不出现在列表里</p>
          </div>
          <button className="drawer-close" type="button" onClick={onClose} aria-label="关闭">
            ✕
          </button>
        </div>

        <div className="drawer-body">
          {sources.map((source) => {
            const tone = sourceStatus(source)
            return (
              <div className="src-item" key={source.key}>
                <button
                  type="button"
                  className={`toggle${source.enabled ? ' on' : ''}`}
                  disabled={busy === source.key}
                  onClick={() => toggle(source)}
                  aria-label={source.enabled ? `关闭 ${source.name}` : `开启 ${source.name}`}
                >
                  <i />
                </button>

                <span
                  className="src-dot"
                  style={{ background: SOURCE_COLORS[source.key] ?? '#9aa1ac' }}
                />

                <span className={`src-name${source.enabled ? '' : ' dim'}`}>{source.name}</span>
                <span className={`src-status ${tone.tone}`}>{tone.label}</span>

                {!source.builtin && (
                  <button
                    className="src-del"
                    type="button"
                    disabled={busy === source.key}
                    onClick={() => remove(source)}
                    title={`删除 ${source.name}`}
                  >
                    删除
                  </button>
                )}
              </div>
            )
          })}
        </div>
      </aside>
    </>
  )
}
