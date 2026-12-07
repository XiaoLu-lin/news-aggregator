import { useVirtualizer } from '@tanstack/react-virtual'
import { useCallback, useEffect, useMemo, useState } from 'react'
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
 * 连接状态与数据源入口属于本页（只描述快讯的 SSE 与采集源），不再挂在顶栏。
 */
export function NewsPage() {
  const [sources, setSources] = useState<SourceInfo[]>([])
  // 两个独立维度：看哪个源（activeSource）+ 是否只看加红（onlyImportant）
  const [onlyImportant, setOnlyImportant] = useState(false)
  const [activeSource, setActiveSource] = useState<string | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [toast, setToast] = useState<string | null>(null)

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

  const notify = useCallback((message: string) => setToast(message), [])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), 3200)
    return () => clearTimeout(timer)
  }, [toast])

  /** 关掉的源不进列表；源列表还没到时先全放行，避免白屏。 */
  const enabledKeys = useMemo(
    () => new Set(sources.filter((s) => s.enabled).map((s) => s.key)),
    [sources],
  )

  /** 筛选条里只列开着的源 */
  const enabledSources = useMemo(
    () => sources.filter((s) => s.enabled),
    [sources],
  )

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

  return (
    <>
      <main className="page">
        <aside className="col-filter">
          <div className="fsearch">
            <svg width="13" height="13" viewBox="0 0 13 13" aria-hidden="true">
              <circle cx="5.5" cy="5.5" r="4" fill="none" stroke="currentColor" strokeWidth="1.4" />
              <path
                d="M8.6 8.6 L11.4 11.4"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinecap="round"
              />
            </svg>
            <input
              value={input}
              onChange={(ev) => setInput(ev.target.value)}
              placeholder="搜索标题或正文"
              spellCheck={false}
              aria-label="搜索快讯"
            />
            {input && (
              <button type="button" className="fclear" onClick={() => setInput('')} aria-label="清除">
                ✕
              </button>
            )}
          </div>

          <nav className="snav" aria-label="按数据源筛选">
            <button
              type="button"
              className={`snav-item${activeSource === null ? ' on' : ''}`}
              onClick={() => setActiveSource(null)}
            >
              全部
            </button>
            {enabledSources.map((source) => (
              <button
                key={source.key}
                type="button"
                className={`snav-item${activeSource === source.key ? ' on' : ''}`}
                // 再点一次同一个源就取消，回到全部源
                onClick={() => setActiveSource((prev) => (prev === source.key ? null : source.key))}
              >
                {source.name}
              </button>
            ))}
          </nav>

          {/* 与「看哪个源」相互独立的第二个维度 */}
          <div className={`fimp${onlyImportant ? ' on' : ''}`}>
            <span>只看重点</span>
            <button
              type="button"
              className={`toggle${onlyImportant ? ' on' : ''}`}
              onClick={() => setOnlyImportant((v) => !v)}
              aria-label={onlyImportant ? '取消只看重点' : '只看重点'}
            >
              <i />
            </button>
          </div>
        </aside>

        <section className="col-main">
          {/* 页面级状态条：只对本页成立，所以放在页面里而不是顶栏 */}
          <div className="news-head">
            <span className={`pulse ${status}`} aria-hidden="true" />
            <span className={`conn ${status}`}>{CONN_LABEL[status]}</span>
            <button className="src-btn" type="button" onClick={() => setDrawerOpen(true)}>
              数据源 <b>{runningCount}</b>
              {sources.length > runningCount && <em>/ {sources.length}</em>}
            </button>
          </div>

          <div className="feed-scroll" ref={setScrollEl}>
            {main.loading ? (
              <p className="empty">加载中…</p>
            ) : rows.length === 0 ? (
              <p className="empty">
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
                {main.loadingMore && <p className="feed-note">加载更多…</p>}
                {!main.hasMore && <p className="feed-note">没有更多了 · 共 {rows.length} 条</p>}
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

      {toast && <div className="toast">{toast}</div>}
    </>
  )
}
