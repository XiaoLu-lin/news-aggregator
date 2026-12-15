import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchNewsPage } from '@/api-services/modules/news'
import { canStart, mergeNews, trimLiveFeed, type RequestMode } from './newsFeed'

interface Options {
  /** 关键词，空串表示不搜 */
  keyword?: string
  /** 只看加红 */
  important?: boolean
  /** 限定某个源（如 jiuyan） */
  source?: string
  readingHistory: boolean
  pageSize?: number
}

/**
 * 实时浏览时在内存里保留的条目上限。
 *
 * 列表不再做虚拟滚动，数组长度直接决定 DOM 数量；页面挂一整天，
 * SSE 持续往顶部插，没有上限就是内存泄漏。截掉的是最旧的尾部，
 * 用户继续下滑时靠游标分页补齐。
 */
const MAX_ITEMS = 800

interface Feed {
  items: News.Item[]
  hasMore: boolean
  loading: boolean
  loadingMore: boolean
  failed: boolean
  moreFailed: boolean
  /** 滚到底时调用，取下一页 */
  loadMore: () => void
  /** 从头重拉（切关键词/切筛选时用），会进入 loading 态 */
  reload: () => Promise<void>
  /** 后台静默重拉：不闪 loading、不清空列表，用于定时刷新 */
  refresh: () => Promise<void>
  /** 把一批新条目并进来并去重排序，给 SSE snapshot 用 */
  mergeTop: (list: News.Item[]) => void
  /** 单条插入顶部，给 SSE flash 用 */
  pushTop: (item: News.Item) => void
}

/**
 * 一条分页数据流的完整状态机。
 *
 * 主栏（全部快讯）和侧栏（韭研社）各持有一份，互不干扰；
 * 两者共用同一套「游标分页 + 过期响应丢弃」逻辑，避免重复实现。
 */
export function useNewsFeed({
  keyword = '',
  important = false,
  source,
  readingHistory,
  pageSize = 30,
}: Options): Feed {
  const [items, setItems] = useState<News.Item[]>([])
  const [hasMore, setHasMore] = useState(true)
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)

  const cursorRef = useRef<string | null>(null)
  const [failed, setFailed] = useState(false)
  const [moreFailed, setMoreFailed] = useState(false)
  const active = useRef<{ mode: RequestMode } | null>(null)

  useEffect(() => {
    if (readingHistory && active.current?.mode === 'refresh') active.current = null
  }, [readingHistory])

  // 阅读历史时允许继续翻页。回到顶部后按后端 ctime:id 格式恢复截断处的游标。
  useEffect(() => {
    if (readingHistory || loading || loadingMore) return
    const trimmed = trimLiveFeed(items, MAX_ITEMS)
    if (!trimmed) return
    cursorRef.current = trimmed.cursor
    setHasMore(true)
    setItems(trimmed.items)
  }, [items, readingHistory, loading, loadingMore])

  const fetchPage = useCallback(
    async (mode: RequestMode): Promise<void> => {
      if (!canStart(active.current?.mode ?? null, mode)) return
      const request = { mode }
      active.current = request
      const before = mode === 'more' ? cursorRef.current : null
      if (mode !== 'refresh') {
        if (mode === 'reload') setFailed(false)
        setMoreFailed(false)
        setLoading(mode === 'reload')
        setLoadingMore(mode === 'more')
      }

      try {
        const res = await fetchNewsPage.fetch({
          limit: pageSize,
          before,
          q: keyword || undefined,
          important,
          source,
        })
        const page = res.data.data
        // 期间又发起了新请求（改关键词等），这次结果直接丢弃
        if (active.current !== request) return
        if (!page) throw new Error('快讯响应缺少 data')
        if (mode === 'refresh') {
          setItems((prev) => mergeNews(prev, page.items, 'top'))
          return
        }
        cursorRef.current = page.next
        setHasMore(page.has_more)
        if (mode === 'reload') setItems((prev) => mergeNews(prev, page.items, 'top'))
        else setItems((prev) => mergeNews(prev, page.items, 'end'))
      } catch {
        // 请求层负责提示错误，分页失败时保留游标供手动重试。
        if (active.current === request && mode === 'reload') setFailed(true)
        if (active.current === request && mode === 'more') setMoreFailed(true)
      } finally {
        if (active.current === request) {
          active.current = null
          if (mode !== 'refresh') {
            setLoading(false)
            setLoadingMore(false)
          }
        }
      }
    },
    [keyword, important, source, pageSize],
  )

  const reload = useCallback(() => fetchPage('reload'), [fetchPage])
  const refresh = useCallback(() => fetchPage('refresh'), [fetchPage])

  // 关键词 / 筛选 / 源变了就从头加载
  useEffect(() => {
    cursorRef.current = null
    setItems([])
    setHasMore(false)
    void reload()
    return () => { active.current = null }
  }, [reload])

  const loadMore = useCallback((): void => {
    if (hasMore && !loading && !loadingMore) void fetchPage('more')
  }, [fetchPage, hasMore, loading, loadingMore])

  const mergeTop = useCallback((list: News.Item[]): void => {
    setItems((prev) => mergeNews(prev, list, 'top'))
  }, [])

  const pushTop = useCallback((item: News.Item): void => {
    setItems((prev) =>
      prev.some((x) => x.id === item.id) ? prev : [item, ...prev],
    )
  }, [])

  return { items, hasMore, loading, loadingMore, failed, moreFailed, loadMore, reload, refresh, mergeTop, pushTop }
}
