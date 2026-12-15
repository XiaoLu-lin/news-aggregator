export function stock(overrides: Partial<Lianban.Stock> = {}): Lianban.Stock {
  return {
    code: '001', name: '甲', market: '测试', status: '成', plate: '芯片', tag: '',
    zf: null, open: null, high: null, low: null, close: null, pre_close: null,
    ftime: null, etime: null, fund: null, amount: null, realsz: null, realhs: null,
    ...overrides,
  }
}

export function group(bannum: number, ...stocks: Lianban.Stock[]): Lianban.Group {
  const jinji = stocks.filter(item => item.status === '成').length
  return {
    bannum, title: String(bannum), stocks, total: stocks.length, jinji,
    probaby: stocks.length ? Math.round(jinji / stocks.length * 100) : 0,
  }
}

export const range: Lianban.RangeDetail = {
  start: '2030-01-04', end: '2030-01-07', dates: ['2030-01-04', '2030-01-07'],
  max_height: 2,
  rows: [
    { height: 2, cells: {
      '2030-01-07': [{ ...stock(), reason: '芯片', lianban: 2, isup: false, bantype: '硬板', showHeightTag: false }],
    } },
    { height: 1, cells: {
      '2030-01-04': [
        { ...stock(), reason: '芯片', lianban: 1, isup: true, bantype: '硬板', showHeightTag: false },
        { ...stock({ name: '乙', code: '002' }), reason: '电力', lianban: 1, isup: false, bantype: '回封', showHeightTag: false },
      ],
    } },
  ],
}
