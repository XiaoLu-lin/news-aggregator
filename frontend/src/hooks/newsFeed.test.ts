import { describe, expect, it } from 'vitest'
import { canStart, mergeNews, trimLiveFeed } from './newsFeed'

function item(id: string, ctime: number): News.Item {
  return {
    id, ctime, source: 'cls', source_name: '财联社', title: '', content: '',
    important: false, tags: [], reading: 0, url: null, stocks: [], verified: 0,
  }
}

describe('快讯合并', () => {
  const old = item('a', 1)
  const latest = item('b', 2)
  it('静默刷新保留历史并按时间倒序合并', () => {
    expect(mergeNews([old], [old, latest], 'top')).toEqual([latest, old])
  })
  it('重连快照不会重复插入已推送消息', () => {
    const current = [latest]
    expect(mergeNews(current, [latest], 'top')).toBe(current)
  })
  it('空列表也会去除同批重复项', () => {
    expect(mergeNews([], [latest, latest], 'top')).toEqual([latest])
  })
  it('分页保留已有顺序并去除交叠项', () => {
    expect(mergeNews([latest], [latest, old, old], 'end')).toEqual([latest, old])
  })
  it('相同时间不同 ID 的快讯均保留', () => {
    expect(mergeNews([old], [item('c', 1)], 'top')).toHaveLength(2)
  })
})

describe('实时列表截断', () => {
  const rows = Array.from({ length: 830 }, (_, i) => item(String(i), 1000 - i))
  it('未超过上限时不修改游标', () => {
    expect(trimLiveFeed(rows.slice(0, 800), 800)).toBeNull()
  })
  it('截断游标指向最后一条保留的消息', () => {
    const result = trimLiveFeed(rows, 800)
    expect(result?.items).toHaveLength(800)
    expect(result?.cursor).toBe('201:799')
    expect(rows).toHaveLength(830)
  })
})

describe('请求优先级', () => {
  it.each(['reload', 'more', 'refresh'] as const)('%s 期间跳过静默刷新', (mode) => {
    expect(canStart(mode, 'refresh')).toBe(false)
  })
  it('空闲时允许刷新', () => expect(canStart(null, 'refresh')).toBe(true))
  it('分页优先于静默刷新', () => expect(canStart('refresh', 'more')).toBe(true))
  it('连续触底不会重复分页', () => expect(canStart('more', 'more')).toBe(false))
  it('切换筛选可中断分页', () => expect(canStart('more', 'reload')).toBe(true))
})
