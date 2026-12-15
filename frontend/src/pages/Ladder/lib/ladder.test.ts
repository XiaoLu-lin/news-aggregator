import { expect, it } from 'vitest'
import { group, range, stock } from '@/test/ladder'
import {
  buildPlateColumns, buildPlateRows, buildPlateRowsFromRange, formatAmount,
  formatMetric, plateCsv, sortStocks,
} from './ladder'

it.each(['zf', 'fund', 'amount', 'realsz', 'realhs'] as const)('%s 降序，负数排在空值前', key => {
  const low = stock({ [key]: -1 })
  const high = stock({ [key]: 0 })
  const missing = stock()
  const original = [missing, low, high]
  expect(sortStocks(original, key)).toEqual([high, low, missing])
  expect(original[0]).toBe(missing)
})

it.each(['ftime', 'etime'] as const)('%s 按封板时间升序，缺失排最后', key => {
  const early = stock({ [key]: '09:30:01' })
  const late = stock({ [key]: '14:59:59' })
  expect(sortStocks([late, stock(), early], key)).toEqual([early, late, stock()])
})

it.each([null, 1])('指标相同（%s）按代码排序', amount => {
  const rows = [stock({ code: '002', amount }), stock({ code: '001', amount })]
  expect(sortStocks(rows, 'amount').map(row => row.code)).toEqual(['001', '002'])
})

it.each([
  [null, '--'], [0, '0'], [9999, '9999'], [10000, '1万'], [1e8, '1.0亿'], [1.26e8, '1.3亿'],
] as const)('成交额 %s 显示为 %s', (n, expected) => expect(formatAmount(n)).toBe(expected))

it.each([
  [null, '--'], [0, '0.00%'], [1.234, '+1.23%'], [-2, '-2.00%'],
] as const)('涨幅 %s 显示为 %s', (zf, expected) => expect(formatMetric(stock({ zf }), 'zf')).toBe(expected))

it('只统计封板成功且有题材的股票，复合题材按原名统计', () => {
  const groups = [group(1, stock({ status: '炸' }), stock({ status: '败' }), stock({ plate: '' }), stock({ plate: '甲+乙' }))]
  expect(buildPlateRows(groups)).toEqual([{ name: '甲+乙', count: 1, tone: 'red' }])
  expect(buildPlateColumns(groups)).toHaveLength(1)
})

it('不同高度分别分组并汇总成交额，空金额计零', () => {
  const groups = [
    group(1, stock({ amount: 12 }), stock({ code: '002', plate: '电力' })),
    group(2, stock({ code: '003', amount: 8 }), stock({ code: '004' })),
  ]
  const [first] = buildPlateColumns(groups)
  expect(first).toMatchObject({ name: '芯片', count: 3, amount: 20 })
  expect(first.byHeight.get(2)?.map(s => s.code)).toEqual(['003', '004'])
  expect(first.byHeight.get(1)).toHaveLength(1)
})

it('同热度保留首次出现顺序，第六名不高亮', () => {
  const names = ['乙', '甲', '丙', '丁', '戊', '己']
  const rows = buildPlateRows([group(1, ...names.map(plate => stock({ plate })))])
  expect(rows.map(row => row.name)).toEqual(names)
  expect(rows[5].tone).toBe('muted')
})

it('跨日同一股票每天分别计入板块热度', () => {
  expect(buildPlateRowsFromRange(range.rows)).toEqual([
    { name: '芯片', count: 2, tone: 'red' }, { name: '电力', count: 1, tone: 'orange' },
  ])
})

it('空数据无板块', () => {
  expect(buildPlateRows([])).toEqual([])
  expect(buildPlateColumns([])).toEqual([])
  expect(buildPlateRowsFromRange([])).toEqual([])
})

it('CSV 保留中文、逗号、换行和双引号，并标出空梯队', () => {
  const groups = [group(1, stock({ plate: '甲,乙', name: '股"名\n测试', amount: 1e8 }))]
  const data: Lianban.LadderDetail = {
    date: range.start, prev_date: null, next_date: null, source: '', updated_at: 0, groups,
    stats: { sealed: 1, broken: 0, failed: 0, board_max: 1 },
  }
  expect(plateCsv(data, buildPlateColumns(groups), [2, 1])).toBe([
    '"交易日","2030-01-04"', '题材 / 指标,"甲,乙"', '涨停数,1', '成交额,"1.0亿"',
    '2板,""', '首板,"股""名\n测试"',
  ].join('\r\n'))
})
