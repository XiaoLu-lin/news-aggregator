import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  __resetTrackerForTest,
  getVisitorId,
  reportPageView,
  shouldTrack,
} from './usePageViewTracker'

afterEach(() => {
  __resetTrackerForTest()
  vi.restoreAllMocks()
})

describe('shouldTrack', () => {
  it('只统计前台页面，跳过后台和接口路径', () => {
    expect(shouldTrack('/')).toBe(true)
    expect(shouldTrack('/calendar')).toBe(true)
    expect(shouldTrack('/ladder')).toBe(true)
    expect(shouldTrack('/login')).toBe(true)
    expect(shouldTrack('/admin/visits')).toBe(false)
    expect(shouldTrack('/api/visits')).toBe(false)
    expect(shouldTrack('/random')).toBe(false)
  })
})

describe('getVisitorId', () => {
  it('同一会话复用同一 id', () => {
    const a = getVisitorId()
    expect(a).toBeTruthy()
    expect(getVisitorId()).toBe(a)
  })
})

describe('reportPageView', () => {
  it('优先用 sendBeacon 上报，携带 path 与 visitor_id', () => {
    const beacon = vi.fn((_url: string, _data: unknown): boolean => true)
    vi.stubGlobal('navigator', { sendBeacon: beacon })
    vi.stubGlobal('Blob', class { constructor(public parts: unknown[], public opts: unknown) {} })
    reportPageView('/calendar')
    expect(beacon).toHaveBeenCalledTimes(1)
    const [url, blob] = beacon.mock.calls[0]
    expect(url).toBe('/api/visits')
    expect(blob).toBeInstanceOf(Blob)
  })

  it('sendBeacon 失败时降级 fetch keepalive', () => {
    const beacon = vi.fn((_url: string, _data: unknown): boolean => false)
    const fetchMock = vi.fn((_url: string, _init: RequestInit): Promise<void> => Promise.resolve())
    vi.stubGlobal('navigator', { sendBeacon: beacon })
    vi.stubGlobal('fetch', fetchMock)
    vi.stubGlobal('Blob', class { constructor(public parts: unknown[], public opts: unknown) {} })
    reportPageView('/')
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock.mock.calls[0][1]).toMatchObject({ keepalive: true, method: 'POST' })
  })
})
