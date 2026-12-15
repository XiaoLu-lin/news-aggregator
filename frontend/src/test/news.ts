import { vi } from 'vitest'

export function news(id: string, ctime = 1): News.Item {
  return {
    id, ctime, source: 'cls', source_name: '财联社', title: id, content: '',
    important: false, tags: [], reading: 0, url: null, stocks: [], verified: 0,
  }
}

export function page(items: News.Item[], next: string | null = null) {
  return { data: { data: { items, next, count: items.length, has_more: !!next } } }
}

export function source(key = 'cls', name = '财联社'): News.SourceItem {
  return {
    key, name, type: key, enabled: true, visible: true, interval: 20, sort: 0,
    builtin: true, url: null, status: 'ok', last_ok: 0, last_error: null,
    fail_count: 0, fetched: 0, running: true,
  }
}

export class Stream extends EventTarget {
  close = vi.fn()
  onerror: (() => void) | null = null
  emit(type: string, payload?: unknown) {
    this.dispatchEvent(new MessageEvent(type, { data: JSON.stringify(payload) }))
  }
}

export function mockStream() {
  const stream = new Stream()
  vi.stubGlobal('EventSource', vi.fn(class { constructor() { return stream } }))
  return stream
}
