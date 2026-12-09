import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchNewsPage } from '@/api-services/modules/news'
import type { NewsItem } from '@/types'

interface Options {
  /** 关键词，空串表示不搜 */
  keyword?: string
  /** 只看加红 */
  important?: boolean
  /** 限定某个源（如 jiuyan） */
  source?: string
  pageSize?: number
}

/**
 * 单个数据流在内存里保留的条目上限。
 *
 * 列表不再做虚拟滚动，数组长度直接决定 DOM 数量；页面挂一整天，
 * SSE 持续往顶部插，没有上限就是内存泄漏。截掉的是最旧的尾部，
 * 用户继续下滑时靠游标分页补齐。
 */
const MAX_ITEMS = 800

const cap = (list: NewsItem[]): NewsItem[] =>
  list.length > MAX_ITEMS ? list.slice(0, MAX_ITEMS) : list

interface Feed {
  items: NewsItem[]
  hasMore: boolean
  loading: boolean
  loadingMore: boolean
  /** 滚到底时调用，取下一页 */
  loadMore: () => void
  /** 从头重拉（切关键词/切筛选时用），会进入 loading 态 */
  reload: () => Promise<void>
  /** 后台静默重拉：不闪 loading、不清空列表，用于定时刷新 */
  refresh: () => Promise<void>
  /** 把一批新条目并进来并去重排序，给 SSE snapshot 用 */
  mergeTop: (list: NewsItem[]) => void
  /** 单条插入顶部，给 SSE flash 用 */
  pushTop: (item: NewsItem) => void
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
  pageSize = 30,
}: Options): Feed {
  const [items, setItems] = useState<NewsItem[]>([])
  const [hasMore, setHasMore] = useState(true)
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)

  const cursorRef = useRef<string | null>(null)
  const reqIdRef = useRef(0)

  const fetchPage = useCallback(
    async (before: string | null, replace: boolean, silent = false): Promise<void> => {
      const rid = ++reqIdRef.current
      if (!silent) {
        if (replace) setLoading(true)
        else setLoadingMore(true)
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
        if (rid !== reqIdRef.current) return
        if (!page) throw new Error('快讯响应缺少 data')

        cursorRef.current = page.next
        setHasMore(page.has_more)

        if (replace) {
          setItems(page.items)
        } else {
          setItems((prev) => {
            const seen = new Set(prev.map((x) => x.id))
            return cap([...prev, ...page.items.filter((x) => !seen.has(x.id))])
          })
        }
      } catch {
        if (rid === reqIdRef.current) setHasMore(false)
      } finally {
        if (rid === reqIdRef.current && !silent) {
          setLoading(false)
          setLoadingMore(false)
        }
      }
    },
    [keyword, important, source, pageSize],
  )

  // 关键词 / 筛选 / 源变了就从头加载
  useEffect(() => {
    cursorRef.current = null
    void fetchPage(null, true)
  }, [fetchPage])

  const loadMore = useCallback((): void => {
    if (!hasMore || loading || loadingMore) return
    void fetchPage(cursorRef.current, false)
  }, [fetchPage, hasMore, loading, loadingMore])

  const reload = useCallback(async (): Promise<void> => {
    cursorRef.current = null
    await fetchPage(null, true)
  }, [fetchPage])

  const refresh = useCallback(async (): Promise<void> => {
    cursorRef.current = null
    await fetchPage(null, true, true)
  }, [fetchPage])

  const mergeTop = useCallback((list: NewsItem[]): void => {
    setItems((prev) => {
      if (prev.length === 0) return list
      const map = new Map(prev.map((x) => [x.id, x]))
      let added = 0
      for (const item of list) {
        if (!map.has(item.id)) {
          map.set(item.id, item)
          added += 1
        }
      }
      if (added === 0) return prev
      return cap([...map.values()].sort((a, b) => b.ctime - a.ctime))
    })
  }, [])

  const pushTop = useCallback((item: NewsItem): void => {
    setItems((prev) =>
      prev.some((x) => x.id === item.id) ? prev : cap([item, ...prev]),
    )
  }, [])

  return { items, hasMore, loading, loadingMore, loadMore, reload, refresh, mergeTop, pushTop }
}
