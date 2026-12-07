import { useEffect, useRef, useState } from 'react'
import type { NewsItem } from '../types'
import { fmtNum, fmtTime } from '../utils'

interface Props {
  item: NewsItem
}

/**
 * 一条快讯的卡片形态。
 *
 * 头部一行交代「谁发的、什么时候、有多重要」，正文两行截断，
 * 底部左侧是标签、右侧是「展开全文 / 收起」与原文入口。
 *
 * 是否显示「展开全文」不靠字数猜，而是实测正文是否真的溢出——
 * 短讯在宽屏下本来就完整，不该多出一个点了没反应的按钮。
 */
export function NewsCard({ item }: Props) {
  const [open, setOpen] = useState(false)
  const [overflow, setOverflow] = useState(false)
  const bodyRef = useRef<HTMLParagraphElement>(null)

  // 财联社正文以【标题】开头，剥掉避免标题重复显示
  const body =
    item.title && item.content.startsWith(`【${item.title}】`)
      ? item.content.slice(item.title.length + 2).trim()
      : item.content

  useEffect(() => {
    // 已展开时正文全部可见，保持上一次的判定，否则按钮会突然消失
    if (open) return

    const measure = (): void => {
      const el = bodyRef.current
      if (!el) return
      setOverflow(el.scrollHeight - el.clientHeight > 2)
    }

    measure()
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [open, body])

  const hasFoot = item.tags.length > 0 || Boolean(item.url) || overflow

  return (
    <article
      className={`card${item.important ? ' imp' : ''}${overflow ? ' expandable' : ''}`}
      onClick={() => overflow && setOpen((v) => !v)}
    >
      <div className="card-head">
        <span className="c-src">{item.source_name}</span>
        <span className="c-sep" aria-hidden="true" />
        <span className="c-time">{fmtTime(item.ctime)}</span>
        {item.important && <span className="c-flag">加红</span>}
        {item.verified >= 2 && <span className="c-ver">{item.verified} 家报道</span>}
      </div>

      {item.title && <h2 className="c-title">{item.title}</h2>}

      <p ref={bodyRef} className={`c-body${open ? ' expand' : ''}`}>
        {body}
      </p>

      {item.stocks.length > 0 && (
        <div className="c-stocks">
          {item.stocks.map((stock) => {
            const tone = stock.change > 0 ? ' up' : stock.change < 0 ? ' down' : ''
            return (
              <span className={`stock${tone}`} key={stock.code || stock.name}>
                {stock.name}
                <b>
                  {stock.change > 0 ? '+' : ''}
                  {stock.change.toFixed(2)}%
                </b>
              </span>
            )
          })}
        </div>
      )}

      {hasFoot && (
        <div className="c-foot">
          {item.tags.map((tag) => (
            <span key={tag} className="chip">
              {tag}
            </span>
          ))}

          {item.reading > 0 && (
            <span className="c-read">阅 {fmtNum(item.reading)}</span>
          )}

          <span className="c-actions">
            {overflow && (
              <button
                type="button"
                className="c-more"
                onClick={(ev) => {
                  ev.stopPropagation()
                  setOpen((v) => !v)
                }}
              >
                {open ? '收起' : '展开全文'}
                <svg
                  className={`chev${open ? ' up' : ''}`}
                  width="10"
                  height="10"
                  viewBox="0 0 10 10"
                  aria-hidden="true"
                >
                  <path
                    d="M2 3.8 L5 6.8 L8 3.8"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </button>
            )}
            {item.url && (
              <a
                className="c-source"
                href={item.url}
                target="_blank"
                rel="noreferrer"
                onClick={(ev) => ev.stopPropagation()}
              >
                查看原文
                <svg width="11" height="11" viewBox="0 0 11 11" aria-hidden="true">
                  <path
                    d="M2.2 5.5 H8.2 M5.6 3 L8.4 5.5 L5.6 8"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </a>
            )}
          </span>
        </div>
      )}
    </article>
  )
}
