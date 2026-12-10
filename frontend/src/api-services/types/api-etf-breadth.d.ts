/** ETF 分时累计成交额接口类型（全局 namespace，无需 import）。 */
declare namespace EtfBreadth {
  interface Result {
    date: string | null
    /** 时间轴，HH:MM，241 点 */
    times: string[]
    /** 类别 -> 累计成交额数组（亿元），与 times 等长 */
    series: Record<string, number[]>
    etf_count: number
    category_counts?: Record<string, number>
  }
}
