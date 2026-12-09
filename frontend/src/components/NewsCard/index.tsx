import { useEffect, useRef, useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { cn } from '@/lib/utils'
import type { NewsItem } from '@/types'
import { fmtNum, fmtTime } from '@/utils'

interface Props {
  item: NewsItem
}

/**
 * 一条快讯的卡片。
 *
 * 头部一行交代「谁发的、什么时候、有多重要」，正文两行截断，
 * 底部左侧标签、右侧「展开全文 / 原文」。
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

  const hasFoot = item.tags.length > 0 || Boolean(item.url) || overflow || item.reading > 0

  return (
    <Card
      onClick={() => overflow && setOpen((v) => !v)}
      className={cn(
        'px-4 py-3.5 transition-[border-color,box-shadow]',
        // hover 只改上/右/下三边：左边框留给「加红」的红条独占，
        // 否则 hover:border-input 的特异性更高，会把红条冲成灰色
        'hover:border-y-input hover:border-r-input hover:shadow-[0_1px_4px_rgba(16,24,40,0.05)]',
        // 加红只用左侧 3px 红条表达，标题保持黑色
        item.important
          ? 'border-l-[3px] border-l-destructive pl-[13px]'
          : 'hover:border-l-input',
        overflow && 'cursor-pointer',
      )}
    >
      <CardHeader className="text-xs text-text-3">
        <span className="font-medium text-text-2">{item.source_name}</span>
        <span className="h-[11px] w-px shrink-0 bg-input" aria-hidden="true" />
        <span className="tabular-nums">{fmtTime(item.ctime)}</span>
        {item.important && <Badge variant="danger">加红</Badge>}
        {item.verified >= 2 && <Badge variant="verified">{item.verified} 家报道</Badge>}
      </CardHeader>

      {item.title && <CardTitle className="mt-[7px] mb-1 leading-[1.5]">{item.title}</CardTitle>}

      <CardContent>
        <p
          ref={bodyRef}
          className={cn('text-[13.5px] leading-[1.68] text-text-2', !open && 'line-clamp-2')}
        >
          {body}
        </p>

        {item.stocks.length > 0 && (
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            {item.stocks.map((stock) => {
              // 红涨绿跌，跟国内行情软件一致
              const tone =
                stock.change > 0
                  ? 'text-[#d13b3b] dark:text-[#f87171]'
                  : stock.change < 0
                    ? 'text-[#16a34a] dark:text-[#4ade80]'
                    : 'text-text-3'
              return (
                <Badge
                  key={stock.code || stock.name}
                  className="gap-0 px-[7px] text-[11.5px] leading-[1.7]"
                >
                  {stock.name}
                  <b className={cn('ml-1.5 font-medium tabular-nums', tone)}>
                    {stock.change > 0 ? '+' : ''}
                    {stock.change.toFixed(2)}%
                  </b>
                </Badge>
              )
            })}
          </div>
        )}
      </CardContent>

      {hasFoot && (
        <CardFooter className="mt-2.5 flex-wrap">
          {item.tags.map((tag) => (
            <Badge key={tag}>{tag}</Badge>
          ))}

          {item.reading > 0 && (
            <span className="text-[11.5px] tabular-nums text-text-3">阅 {fmtNum(item.reading)}</span>
          )}

          <span className="ml-auto inline-flex items-center gap-2.5">
            {overflow && (
              <Button
                variant="ghost"
                size="xs"
                onClick={(ev) => {
                  ev.stopPropagation()
                  setOpen((v) => !v)
                }}
              >
                {open ? '收起' : '展开全文'}
                <svg
                  className={cn('size-2.5 transition-transform', open && 'rotate-180')}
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
              </Button>
            )}
            {item.url && (
              <Button variant="soft" size="xs" asChild onClick={(ev) => ev.stopPropagation()}>
                <a href={item.url} target="_blank" rel="noreferrer">
                  查看原文
                  <svg className="size-[11px]" viewBox="0 0 11 11" aria-hidden="true">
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
              </Button>
            )}
          </span>
        </CardFooter>
      )}
    </Card>
  )
}
