export type RequestMode = 'reload' | 'more' | 'refresh'

// 分页可以抢占静默刷新，只有重新加载可以打断前台请求。
export function canStart(active: RequestMode | null, next: RequestMode): boolean {
  return !active || next === 'reload' || (next === 'more' && active === 'refresh')
}

export function mergeNews(current: News.Item[], incoming: News.Item[], position: 'top' | 'end') {
  const seen = new Set(current.map((item) => item.id))
  const added = incoming.filter((item) => {
    if (seen.has(item.id)) return false
    seen.add(item.id)
    return true
  })
  if (!added.length) return current
  if (position === 'end') return [...current, ...added]
  return [...added, ...current].sort((a, b) => b.ctime - a.ctime)
}

export function trimLiveFeed(items: News.Item[], limit: number) {
  if (items.length <= limit) return null
  const last = items[limit - 1]
  return { items: items.slice(0, limit), cursor: `${last.ctime}:${last.id}` }
}
