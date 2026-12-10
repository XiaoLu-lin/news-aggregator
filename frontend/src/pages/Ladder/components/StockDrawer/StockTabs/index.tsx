import { useEffect, useState } from 'react'
import {
  fetchAnnouncements,
  fetchComments,
  fetchConcepts,
  fetchNews,
  fetchYidong,
} from '@/api-services/modules/stock'
import { cn } from '@/lib/utils'
import { isCancelled } from '@/utils/request'
import { ConceptTable } from '../ConceptTable'
import { FengdanChart } from '../FengdanChart'
import { ListSkeleton } from '../TabSkeleton'

interface Props {
  code: string
  concepts: string[]
  weimai: Stock.Weimai
}

const TABS = ['封单', '概念匹配', '异动', '资讯', '公告', '讨论'] as const
type Tab = (typeof TABS)[number]

/** 抽屉下半部分的六个 Tab，内容按需加载并缓存本地状态。 */
export function StockTabs({ code, concepts, weimai }: Props) {
  const [tab, setTab] = useState<Tab>('概念匹配')
  const [conceptData, setConceptData] = useState<Stock.ConceptData | null>(null)
  const [news, setNews] = useState<Stock.NewsItem[]>([])
  const [newsLoading, setNewsLoading] = useState(false)
  const [announcements, setAnnouncements] = useState<Stock.Announcement[]>([])
  const [announcementsLoading, setAnnouncementsLoading] = useState(false)
  const [comments, setComments] = useState<Stock.Comment[]>([])
  const [commentsLoading, setCommentsLoading] = useState(false)
  const [yidong, setYidong] = useState<Stock.YidongItem[]>([])
  const [yidongLoading, setYidongLoading] = useState(false)

  useEffect(() => {
    if (tab !== '概念匹配' || conceptData || concepts.length === 0) return
    fetchConcepts({ code, gn: concepts.join(',') })
      .then((res) => setConceptData(res.data.data as Stock.ConceptData))
      .catch((err) => {
        // 被去重取消的请求：真正生效的那个还在路上，忽略、保持骨架
        if (isCancelled(err)) return
        setConceptData({ concepts, items: [] })
      })
  }, [tab, code, concepts, conceptData])

  // 请求去重会取消同参旧请求；被取消的既不能写空数据，也不能复位 loading，
  // 否则 StrictMode 下第一个请求被取消时，第二个还在跑页面就闪成「暂无数据」。
  useEffect(() => {
    function load<T>(
      request: () => Promise<unknown>,
      onData: (data: T[]) => void,
      setLoading: (v: boolean) => void,
    ): void {
      setLoading(true)
      request()
        .then((res) => {
          onData((res as Stock.ListResult<T>).items)
          setLoading(false)
        })
        .catch((err) => {
          // 被去重取消的请求：真正生效的那个还在路上，不写数据也不碰 loading
          if (isCancelled(err)) return
          onData([])
          setLoading(false)
        })
    }

    if (tab === '资讯' && news.length === 0) {
      load<Stock.NewsItem>(
        () => fetchNews(code).then((res) => res.data.data),
        setNews,
        setNewsLoading,
      )
    }
    if (tab === '公告' && announcements.length === 0) {
      load<Stock.Announcement>(
        () => fetchAnnouncements(code).then((res) => res.data.data),
        setAnnouncements,
        setAnnouncementsLoading,
      )
    }
    if (tab === '讨论' && comments.length === 0) {
      load<Stock.Comment>(
        () => fetchComments(code).then((res) => res.data.data),
        setComments,
        setCommentsLoading,
      )
    }
    if (tab === '异动' && yidong.length === 0) {
      load<Stock.YidongItem>(
        () => fetchYidong(code).then((res) => res.data.data),
        setYidong,
        setYidongLoading,
      )
    }
  }, [tab, code, news.length, announcements.length, comments.length, yidong.length])

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 border-b border-border">
        {TABS.map((item) => (
          <button
            key={item}
            type="button"
            onClick={() => setTab(item)}
            className={cn(
              'flex-1 py-2 text-[12px] whitespace-nowrap',
              tab === item
                ? 'border-b-2 border-destructive font-medium text-destructive'
                : 'text-text-2 hover:text-foreground',
            )}
          >
            {item}
          </button>
        ))}
      </div>

      <div className="flex min-h-0 flex-1 flex-col">
        {tab === '概念匹配' && (
          <ConceptTable
            data={conceptData ?? { concepts, items: [] }}
            loading={concepts.length > 0 && conceptData === null}
          />
        )}

      {tab === '封单' && (
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3 pb-6 [scrollbar-width:thin]">
          <div className="mb-1 flex items-center justify-center gap-5 text-[11px] text-text-2">
            <span className="flex items-center gap-1.5">
              <span className="size-1.5 rounded-full bg-destructive" />
              今日涨停封单（亿）
            </span>
            <span className="flex items-center gap-1.5">
              <span className="size-1.5 rounded-full bg-[#4b90e0]" />
              昨日涨停封单（亿）
            </span>
          </div>
          {Object.keys(weimai.today).length > 0 || Object.keys(weimai.last).length > 0 ? (
            <FengdanChart today={weimai.today} last={weimai.last} />
          ) : (
            <p className="py-12 text-center text-xs text-text-3">暂无封单数据</p>
          )}
        </div>
      )}

      {tab === '异动' &&
        (yidongLoading && yidong.length === 0 ? (
          <ListSkeleton />
        ) : (
          <ul className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-2 pb-6 [scrollbar-width:thin]">
            {yidong.map((item) => (
              <li key={item.date} className="border-b border-border py-2 text-[12px]">
                <span className="mr-2 tabular-nums text-text-2">{item.date}</span>
                <p className="mt-1 leading-[1.7] text-text-2">{item.expound}</p>
              </li>
            ))}
            {yidong.length === 0 && <EmptyHint />}
          </ul>
        ))}

      {tab === '资讯' && (
        <LinkList
          loading={newsLoading}
          items={news.map((item) => ({
            key: item.title + item.show_time,
            meta: `${item.media} · ${item.show_time}`,
            title: item.title,
            url: item.url,
          }))}
        />
      )}

      {tab === '公告' && (
        <LinkList
          loading={announcementsLoading}
          items={announcements.map((item) => ({
            key: item.art_code,
            meta: item.pubdate,
            title: item.title,
            url: item.url,
          }))}
        />
      )}

      {tab === '讨论' && (
        <LinkList
          loading={commentsLoading}
          items={comments.map((item) => ({
            key: item.article_id,
            meta: item.createtime,
            title: item.title,
            url: item.url,
          }))}
        />
        )}
      </div>
    </div>
  )
}

function EmptyHint() {
  return <p className="py-8 text-center text-xs text-text-3">暂无数据</p>
}

function LinkList({
  items,
  loading,
}: {
  items: { key: string; meta: string; title: string; url: string }[]
  loading: boolean
}) {
  if (loading && items.length === 0) return <ListSkeleton />
  if (items.length === 0) return <EmptyHint />
  return (
    <ul className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-2 pb-6 [scrollbar-width:thin]">
      {items.map((item) => (
        <li key={item.key} className="border-b border-border py-2 text-[12px]">
          <span className="text-text-2">{item.meta}</span>
          <a
            href={item.url}
            target="_blank"
            rel="noreferrer"
            className="mt-1 block leading-[1.6] hover:text-ring"
          >
            {item.title}
          </a>
        </li>
      ))}
    </ul>
  )
}
