import { useVirtualizer } from '@tanstack/react-virtual'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Toaster, toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { cn } from '@/lib/utils'
import { fetchSources } from '../api'
import { NewsCard } from '../components/NewsCard'
import { SourceDrawer } from '../components/SourceDrawer'
import { useEventStream } from '../hooks/useEventStream'
import { useNewsFeed } from '../hooks/useNewsFeed'
import type { ConnStatus, SourceInfo } from '../types'

/** 每页条数。太大首屏慢，太小滚动时频繁请求。 */
const PAGE_SIZE = 30
/** 距离底部还剩几条时就预取下一页。 */
const PREFETCH = 4

const CONN_LABEL: Record<ConnStatus, string> = {
  live: '实时',
  connecting: '连接中',
  error: '已断开',
}

/**
 * 聚合快讯页。
 *
 * 左栏：搜索 + 数据源单选 + 只看重点开关；
 * 主栏：虚拟滚动列表，SSE 推送的新条目按当前筛选条件插到顶部。
 * 连接状态与数据源入口属于本页（只描述快讯的 SSE 与采集源），不挂在顶栏。
 */
export function NewsPage() {
  const [sources, setSources] = useState<SourceInfo[]>([])
  // 两个独立维度：看哪个源（activeSource）+ 是否只看加红（onlyImportant）
  const [onlyImportant, setOnlyImportant] = useState(false)
  const [activeSource, setActiveSource] = useState<string | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)

  const [input, setInput] = useState('')
  const [keyword, setKeyword] = useState('')

  const [scrollEl, setScrollEl] = useState<HTMLDivElement | null>(null)

  // 搜索防抖：停止输入 300ms 后才真正查询
  useEffect(() => {
    const timer = setTimeout(() => setKeyword(input.trim()), 300)
    return () => clearTimeout(timer)
  }, [input])

  const main = useNewsFeed({
    keyword,
    important: onlyImportant,
    source: activeSource ?? undefined,
    pageSize: PAGE_SIZE,
  })

  const status = useEventStream({
    onSnapshot: (list) => {
      // snapshot 是全量快照：只在「全部源 + 不限重点」时合并，否则会污染筛选结果
      if (keyword || onlyImportant || activeSource) return
      main.mergeTop(list)
    },
    onFlash: (item) => {
      if (keyword) return
      if (onlyImportant && !item.important) return
      if (activeSource && item.source !== activeSource) return
      main.pushTop(item)
    },
  })

  // 韭研社那条免登录通道是静态快照，半小时才更新一次，
  // 所以切到该源时也按半小时静默刷新一次，避免长时间停在旧数据上
  const refreshMain = main.refresh
  useEffect(() => {
    if (activeSource !== 'jiuyan') return
    const timer = setInterval(() => void refreshMain(), 30 * 60_000)
    return () => clearInterval(timer)
  }, [activeSource, refreshMain])

  const loadSources = useCallback(async (): Promise<void> => {
    try {
      setSources(await fetchSources())
    } catch {
      // 后端抖动时保留上一次的源列表，不要把界面清空
    }
  }, [])

  useEffect(() => {
    void loadSources()
    const timer = setInterval(() => void loadSources(), 30_000)
    return () => clearInterval(timer)
  }, [loadSources])

  const notify = useCallback((message: string) => toast(message), [])

  /** 关掉的源不进列表；源列表还没到时先全放行，避免白屏。 */
  const enabledKeys = useMemo(
    () => new Set(sources.filter((s) => s.enabled).map((s) => s.key)),
    [sources],
  )

  /** 筛选条里只列开着的源 */
  const enabledSources = useMemo(() => sources.filter((s) => s.enabled), [sources])

  const rows = useMemo(
    () => main.items.filter((item) => sources.length === 0 || enabledKeys.has(item.source)),
    [main.items, enabledKeys, sources.length],
  )

  const virtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scrollEl,
    estimateSize: () => 170,
    overscan: 6,
  })

  const virtualItems = virtualizer.getVirtualItems()
  const lastIndex = virtualItems.length ? virtualItems[virtualItems.length - 1].index : 0

  // 滚到接近底部就悄悄取下一页
  const loadMore = main.loadMore
  useEffect(() => {
    if (!main.hasMore || main.loading || main.loadingMore) return
    if (lastIndex >= rows.length - PREFETCH) loadMore()
  }, [lastIndex, rows.length, main.hasMore, main.loading, main.loadingMore, loadMore])

  const runningCount = sources.filter((s) => s.enabled).length

  /** 源筛选按钮：纵向列表，窄屏转为横向滚动胶囊。 */
  const sourceBtn = (active: boolean): string =>
    cn(
      'h-auto w-full justify-start rounded-md px-2.5 py-1 text-[13px] font-normal text-text-2',
      'hover:bg-[var(--hover)] hover:text-foreground',
      active && 'bg-[#f1f3f6] font-medium text-foreground',
      'max-[820px]:w-auto max-[820px]:shrink-0 max-[820px]:rounded-full max-[820px]:border max-[820px]:border-border max-[820px]:px-2.5',
      active && 'max-[820px]:border-primary max-[820px]:bg-primary max-[820px]:text-primary-foreground',
    )

  return (
    <>
      <main className="mx-auto flex min-h-0 w-full max-w-[1000px] flex-1 items-stretch px-6 max-[820px]:max-w-[720px] max-[820px]:flex-col max-[640px]:px-3.5">
        <aside
          className={cn(
            'mr-6 flex w-[176px] shrink-0 flex-col gap-3 border-r border-border pt-[18px] pb-4',
            'max-[820px]:mr-0 max-[820px]:w-full max-[820px]:flex-row max-[820px]:items-center',
            'max-[820px]:gap-2.5 max-[820px]:border-r-0 max-[820px]:border-b max-[820px]:py-3',
          )}
        >
          <div
            className={cn(
              'flex h-[30px] w-full shrink-0 items-center gap-1.5 rounded-full border border-border',
              'bg-background px-2.5 text-text-3 transition-colors focus-within:border-[#b9c6d6]',
              'max-[820px]:w-[170px] max-[640px]:w-[132px]',
            )}
          >
            <svg width="13" height="13" viewBox="0 0 13 13" aria-hidden="true" className="shrink-0">
              <circle cx="5.5" cy="5.5" r="4" fill="none" stroke="currentColor" strokeWidth="1.4" />
              <path
                d="M8.6 8.6 L11.4 11.4"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinecap="round"
              />
            </svg>
            <Input
              value={input}
              onChange={(ev) => setInput(ev.target.value)}
              placeholder="搜索标题或正文"
              spellCheck={false}
              aria-label="搜索快讯"
            />
            {input && (
              <button
                type="button"
                className="shrink-0 px-0.5 text-[11px] leading-none text-text-3 hover:text-foreground"
                onClick={() => setInput('')}
                aria-label="清除"
              >
                ✕
              </button>
            )}
          </div>

          <nav
            className={cn(
              'flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto [scrollbar-width:thin]',
              'max-[820px]:flex-row max-[820px]:gap-1 max-[820px]:overflow-x-auto max-[820px]:overflow-y-hidden',
              'max-[820px]:[scrollbar-width:none]',
            )}
            aria-label="按数据源筛选"
          >
            <Button
              variant="ghost"
              className={sourceBtn(activeSource === null)}
              onClick={() => setActiveSource(null)}
            >
              全部
            </Button>
            {enabledSources.map((source) => (
              <Button
                key={source.key}
                variant="ghost"
                className={sourceBtn(activeSource === source.key)}
                // 再点一次同一个源就取消，回到全部源
                onClick={() => setActiveSource((prev) => (prev === source.key ? null : source.key))}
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
            <span className="max-[640px]:hidden">只看重点</span>
            <Switch checked={onlyImportant} onCheckedChange={setOnlyImportant} aria-label="只看重点" />
          </div>
        </aside>

        <section className="flex min-w-0 flex-1 flex-col">
          {/* 页面级状态条：只对本页成立，所以放在页面里而不是顶栏 */}
          <div className="flex shrink-0 items-center gap-2 pt-[15px] pb-[3px]">
            <span
              className={cn(
                'size-1.5 shrink-0 rounded-full',
                status === 'live' && 'animate-pulse bg-[#16a34a]',
                status === 'error' && 'animate-pulse bg-destructive',
                status === 'connecting' && 'animate-pulse bg-[#d0a215]',
              )}
              aria-hidden="true"
            />
            <span className={cn('text-xs text-text-3', status === 'error' && 'text-destructive')}>
              {CONN_LABEL[status]}
            </span>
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
            ref={setScrollEl}
          >
            {main.loading ? (
              <p className="py-16 text-center text-[13px] text-text-3">加载中…</p>
            ) : rows.length === 0 ? (
              <p className="py-16 text-center text-[13px] text-text-3">
                {keyword
                  ? `没有找到「${keyword}」相关的快讯`
                  : activeSource
                    ? `${sources.find((s) => s.key === activeSource)?.name ?? ''} 暂时没有快讯`
                    : sources.length === 0
                      ? '正在等后端就绪…'
                      : '这个视图下暂时没有快讯'}
              </p>
            ) : (
              <>
                <div style={{ height: virtualizer.getTotalSize(), position: 'relative' }}>
                  {virtualItems.map((vi) => {
                    const item = rows[vi.index]
                    return (
                      <div
                        key={item.id}
                        data-index={vi.index}
                        ref={virtualizer.measureElement}
                        style={{
                          position: 'absolute',
                          top: 0,
                          left: 0,
                          width: '100%',
                          transform: `translateY(${vi.start}px)`,
                          paddingBottom: 10,
                        }}
                      >
                        <NewsCard item={item} />
                      </div>
                    )
                  })}
                </div>
                {main.loadingMore && (
                  <p className="py-4 text-center text-xs text-text-3">加载更多…</p>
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

      <SourceDrawer
        open={drawerOpen}
        sources={sources}
        onClose={() => setDrawerOpen(false)}
        onChanged={loadSources}
        notify={notify}
      />

      <Toaster position="bottom-center" />
    </>
  )
}
