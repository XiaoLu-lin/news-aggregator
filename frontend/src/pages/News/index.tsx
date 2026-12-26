import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ArrowUp } from 'lucide-react'
import { Button, EmptyState, Skeleton, Switch, toast } from '@/components'
import { PAGE_WIDTH } from '@/lib/layout'
import { cn } from '@/lib/utils'
import { fetchSources } from '@/api-services/modules/news'
import { useEventStream } from '@/hooks/useEventStream'
import { usePreference } from '@/hooks/usePreference'
import { useNewsFeed } from '@/hooks/useNewsFeed'
import {
  ConnIndicator,
  NewsCard,
  NewsSkeleton,
  SearchInput,
  SourceDrawer,
} from './components'

/** 每页条数。太大首屏慢，太小滚动时频繁请求。 */
const PAGE_SIZE = 30
/** 距离底部还有多少像素时预取下一页，避免滚到底才请求出现空档。 */
const PREFETCH_PX = 400

/**
 * 聚合快讯页。
 *
 * 左栏：搜索 + 数据源单选 + 只看重点开关；
 * 主栏：阅读历史时暂存新快讯，回到顶部再显示。
 * 连接状态与数据源入口属于本页（只描述快讯的 SSE 与采集源），不挂在顶栏。
 */
export function NewsPage({ active = true }: { active?: boolean }) {
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [sourceError, setSourceError] = useState(false)
  const [unread, setUnread] = useState(0)
  const unseen = useRef(new Set<string>())
  useEffect(() => {
    function reset() {
      if (!document.hidden) {
        unseen.current.clear()
        setUnread(0)
      }
    }
    if (!active) setDrawerOpen(false)
    reset()
    document.addEventListener('visibilitychange', reset)
    return () => document.removeEventListener('visibilitychange', reset)
  }, [active])
  useEffect(() => {
    if (active) document.title = (unread ? '(' + unread + ') ' : '') + '聚合快讯 · 财经快讯'
  }, [active, unread])
  const [sources, setSources] = useState<News.SourceItem[]>([])
  const [relaySources, setRelaySources] = useState<NonNullable<News.SourcesDetail['relay_sources']>>([])
  const relayKeys = useRef('')
  const [sourcesLoading, setSourcesLoading] = useState(true)
  // 两个独立维度：看哪个源（activeSource）+ 是否只看加红（onlyImportant）
  const [onlyImportant, setOnlyImportant] = usePreference('important', false)
  const [sourceKey, saveSource] = usePreference('source', '')
  const activeSource = sourceKey || null

  const [input, setInput] = usePreference('keyword', '')
  const [keyword, setKeyword] = useState(input.trim())

  // 普通列表：卡片高度随「标题 / 正文行数 / 股票标签 / 展开全文」变化，
  // 虚拟滚动按固定估值定位会在测量前后跳变，导致重叠和忽大忽小的间距。
  // 每页才 30 条，直接渲染即可，滚动容器和触底哨兵各用一个 ref。
  const scrollRef = useRef<HTMLDivElement>(null)
  const sentinelRef = useRef<HTMLDivElement>(null)

  // 搜索防抖：停止输入 300ms 后才真正查询
  useEffect(() => {
    const timer = setTimeout(() => setKeyword(input.trim()), 300)
    return () => clearTimeout(timer)
  }, [input])

  /** 关掉的源不进列表；源列表还没到时先全放行，避免白屏。 */
  const enabledKeys = useMemo(
    () => new Set([...sources.filter((s) => s.enabled), ...relaySources].map((s) => s.key)),
    [sources, relaySources],
  )

  const [readingHistory, setReadingHistory] = useState(false)
  const [pending, setPending] = useState<News.Item[]>([])

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: 0 })
    setReadingHistory(false)
    setPending([])
  }, [keyword, onlyImportant, activeSource])

  const main = useNewsFeed({
    readingHistory,
    keyword,
    important: onlyImportant,
    source: activeSource ?? undefined,
    pageSize: PAGE_SIZE,
  })

  const acceptsSource = (key: string) => key.startsWith('relay-')
    ? sourcesLoading || enabledKeys.has(key)
    : sources.length === 0 || enabledKeys.has(key)

  function queueNews(list: News.Item[]) {
    const visibleIds = new Set(main.items.map((item) => item.id))
    setPending((prev) => {
      const queued = new Map(prev.map((item) => [item.id, item]))
      for (const item of list) {
        if (visibleIds.has(item.id) || !acceptsSource(item.source)) continue
        queued.set(item.id, item)
      }
      return queued.size === prev.length ? prev : [...queued.values()]
    })
  }

  function showLatest() {
    scrollRef.current?.scrollTo({ top: 0 })
    setReadingHistory(false)
    main.mergeTop(pending)
    setPending([])
    void main.refresh()
  }

  const status = useEventStream({
    onSnapshot: (list) => {
      // snapshot 是全量快照：只在「全部源 + 不限重点」时合并，否则会污染筛选结果
      if (keyword || onlyImportant || activeSource) return
      if (readingHistory) {
        const newest = main.items[0]?.ctime ?? 0
        queueNews(list.filter((item) => item.ctime >= newest))
        return
      }
      main.mergeTop(list)
    },
    onFlash: (item) => {
      if (keyword) return
      if (onlyImportant && !item.important) return
      if (activeSource && item.source !== activeSource) {
        if (!item.source_aliases?.includes(activeSource)) return
        item = { ...item, source: activeSource }
      }
      if (!acceptsSource(item.source)) return
      if (active && document.hidden && !main.items.some(row => row.id === item.id)) {
        unseen.current.add(item.id)
        setUnread(unseen.current.size)
      }
      if (readingHistory) queueNews([item])
      else if (item.source.startsWith('relay-')) main.mergeTop([item])
      else main.pushTop(item)
    },
  })

  // 韭研社那条免登录通道是静态快照，半小时才更新一次，
  // 所以切到该源时也按半小时静默刷新一次，避免长时间停在旧数据上
  const refreshMain = main.refresh
  useEffect(() => {
    if (!active || readingHistory || activeSource !== 'jiuyan') return
    const timer = setInterval(() => void refreshMain(), 30 * 60_000)
    return () => clearInterval(timer)
  }, [active, activeSource, refreshMain, readingHistory])

  const loadSources = useCallback(async (): Promise<void> => {
    try {
      const res = await fetchSources.fetch()
      const items = res.data.data?.items ?? []
      setSourceError(false)
      const relay = res.data.data?.relay_sources ?? []
      setSources(items)
      setRelaySources(relay)
      saveSource(prev => items.some(item => item.enabled && item.key === prev) || relay.some(item => item.key === prev) ? prev : '')
      const nextRelayKeys = relay.map((source) => source.key).sort().join(',')
      if (nextRelayKeys !== relayKeys.current) {
        relayKeys.current = nextRelayKeys
        void refreshMain()
      }
    } catch {
      setSourceError(true)
      // 后端抖动时保留上一次的源列表，不要把界面清空
    } finally {
      setSourcesLoading(false)
    }
  }, [refreshMain, saveSource])

  useEffect(() => {
    if (!active) return
    void loadSources()
    const timer = setInterval(() => void loadSources(), 30_000)
    return () => clearInterval(timer)
  }, [active, loadSources])

  const notify = useCallback((message: string) => toast(message), [])

  /** 筛选条里只列开着的源 */
  const enabledSources = useMemo(() => [...sources.filter((s) => s.enabled), ...relaySources], [sources, relaySources])

  const rows = useMemo(
    () => main.items.filter((item) => item.source.startsWith('relay-')
      ? sourcesLoading || enabledKeys.has(item.source)
      : sources.length === 0 || enabledKeys.has(item.source)),
    [main.items, enabledKeys, sources.length, sourcesLoading],
  )

  // 触底加载：哨兵进入视口（提前 PREFETCH_PX）就取下一页。
  // 用 IntersectionObserver 而非 scroll 事件，不必自己算高度，也不需要节流。
  const loadMore = main.loadMore
  useEffect(() => {
    const sentinel = sentinelRef.current
    if (!active || !sentinel || !main.hasMore || main.loading || main.loadingMore || main.moreFailed) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) loadMore()
      },
      { root: scrollRef.current, rootMargin: `0px 0px ${PREFETCH_PX}px 0px` },
    )
    observer.observe(sentinel)
    return () => observer.disconnect()
  }, [active, main.hasMore, main.loading, main.loadingMore, main.moreFailed, loadMore, rows.length > 0])

  const runningCount = sources.filter((s) => s.enabled).length

  return (
    <>
      <main className={cn('flex min-h-0 flex-1 items-stretch max-[820px]:flex-col', PAGE_WIDTH)}>
        <aside
          className={cn(
            'mr-6 flex w-[176px] shrink-0 flex-col gap-3 border-r border-border pt-[18px] pb-4',
            'max-[820px]:mr-0 max-[820px]:w-full max-[820px]:flex-row max-[820px]:items-center max-sm:flex-wrap',
            'max-[820px]:gap-2.5 max-[820px]:border-r-0 max-[820px]:border-b max-[820px]:py-3',
          )}
        >
          <SearchInput
            value={input}
            onChange={setInput}
            placeholder="搜索标题或正文"
            ariaLabel="搜索快讯"
            className="max-[820px]:w-[170px] max-sm:w-auto max-sm:flex-1"
          />

          <nav
            className={cn(
              'flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto [scrollbar-width:thin]',
              'max-sm:order-last max-sm:basis-full max-[820px]:flex-row max-[820px]:gap-1 max-[820px]:overflow-x-auto max-[820px]:overflow-y-hidden',
              'max-[820px]:[scrollbar-width:none]',
            )}
            aria-label="按数据源筛选"
          >
            <Button
              variant="nav"
              size="nav"
              active={activeSource === null}
              onClick={() => saveSource('')}
            >
              全部
            </Button>
            {sourcesLoading
              ? Array.from({ length: 8 }, (_, i) => (
                  <Skeleton key={i} className="mx-2.5 h-6 w-[80%] max-[820px]:mx-0 max-[820px]:w-20" />
                ))
              : enabledSources.map((source) => (
                  <Button
                    key={source.key}
                    variant="nav"
                    size="nav"
                    active={activeSource === source.key}
                    // 再点一次同一个源就取消，回到全部源
                    onClick={() => saveSource(activeSource === source.key ? '' : source.key)}
                  >
                    {source.name}
                  </Button>
                ))}
          </nav>

          {/* 与「看哪个源」相互独立的第二个维度 */}
          <div
            className={cn(
              'flex shrink-0 items-center justify-between gap-1.5 border-t border-border px-2.5 pt-2.5',
              'text-[13px] text-text-2 transition-colors',
              'max-[820px]:border-t-0 max-[820px]:px-0 max-[820px]:pt-0',
              onlyImportant && 'text-foreground',
            )}
          >
            <span>只看重点</span>
            <Switch checked={onlyImportant} onCheckedChange={setOnlyImportant} aria-label="只看重点" />
          </div>
        </aside>

        <section className="flex min-h-0 min-w-0 flex-1 flex-col">
          {/* 页面级状态条：只对本页成立，所以放在页面里而不是顶栏 */}
          <div className="flex shrink-0 items-center gap-2 pt-[15px] pb-[3px]">
            <ConnIndicator status={status} />
            <Button
              variant="outline"
              size="sm"
              className="ml-auto gap-0.5"
              onClick={() => setDrawerOpen(true)}
            >
              数据源 <b className="ml-0.5 font-semibold text-foreground">{runningCount}</b>
              {sources.length > runningCount && (
                <em className="ml-0.5 not-italic text-text-3">/ {sources.length}</em>
              )}
            </Button>
          </div>

          <div
            className="min-h-0 flex-1 overflow-y-auto overscroll-contain pt-[18px] pb-2 [scrollbar-width:thin]"
            ref={scrollRef}
            onScroll={(event) => {
              const away = event.currentTarget.scrollTop > 0
              if (!away && pending.length) showLatest()
              else if (away !== readingHistory) setReadingHistory(away)
            }}
          >
            {main.loading && main.items.length === 0 ? (
              <NewsSkeleton />
            ) : main.failed || (sourceError && !sources.length) ? (
              <EmptyState tone="danger" text={main.failed ? '快讯加载失败' : '数据源加载失败'}
                action={<Button size="sm" onClick={() => { void loadSources(); void main.reload() }}>重试</Button>} />
            ) : !sourcesLoading && !enabledSources.length ? (
              <EmptyState text="没有启用的数据源"
                action={<Button size="sm" onClick={() => setDrawerOpen(true)}>管理数据源</Button>} />
            ) : rows.length === 0 ? (
              <EmptyState
                text={
                  keyword
                    ? `没有找到「${keyword}」相关的快讯`
                    : activeSource
                      ? `${sources.find((s) => s.key === activeSource)?.name ?? ''} 暂时没有快讯`
                      : sources.length === 0
                        ? '正在等后端就绪…'
                        : '这个视图下暂时没有快讯'
                }
              />
            ) : (
              <>
                <ul className="flex flex-col gap-2.5">
                  {rows.map((item) => (
                    <li key={item.id}>
                      <NewsCard item={item} />
                    </li>
                  ))}
                </ul>
                {/* 触底哨兵：进入视口就预取下一页 */}
                <div ref={sentinelRef} aria-hidden="true" />
                {main.loadingMore && (
                  <div className="pt-2.5">
                    <NewsSkeleton count={2} />
                  </div>
                )}
                {main.moreFailed && (
                  <div className="flex justify-center py-4">
                    <Button size="sm" onClick={loadMore}>重新加载更多快讯</Button>
                  </div>
                )}
                {!main.hasMore && (
                  <p className="pt-4 pb-7 text-center text-xs text-text-3">
                    没有更多了 · 共 {rows.length} 条
                  </p>
                )}
              </>
            )}
          </div>
        </section>
      </main>

      {pending.length > 0 && (
        <Button
          className="fixed right-4 bottom-6 z-30 rounded-full px-4 shadow-lg sm:right-8"
          onClick={showLatest}
        >
          <ArrowUp className="size-3.5" aria-hidden="true" />
          <span aria-live="polite">有 {pending.length} 条新快讯</span>
        </Button>
      )}

      <SourceDrawer
        open={active && drawerOpen}
        sources={sources}
        onClose={() => setDrawerOpen(false)}
        onChanged={async () => { await loadSources(); await main.refresh() }}
        notify={notify}
      />
    </>
  )
}
