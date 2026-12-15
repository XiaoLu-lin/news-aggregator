import { expect, it, vi } from 'vitest'
import { fmtNum, fmtTime } from './format'

it.each([
  [0, '0'], [9999, '9999'], [10000, '1.0万'], [12345, '1.2万'], [100000, '10万'],
] as const)('阅读数 %i 显示为 %s', (value, text) => expect(fmtNum(value)).toBe(text))

it('无时间显示占位符', () => expect(fmtTime(0)).toBe('--:--:--'))
it('同日补零，跨年显示月日', () => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date(2030, 0, 1, 12))
  expect(fmtTime(+new Date(2030, 0, 1, 1, 2, 3) / 1000)).toBe('01:02:03')
  expect(fmtTime(+new Date(2029, 11, 31, 23, 59, 59) / 1000)).toBe('12-31 23:59:59')
})
