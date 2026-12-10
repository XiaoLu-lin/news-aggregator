/** 市场情绪接口类型（全局 namespace，无需 import）。 */
declare namespace MarketSentiment {
  interface Item {
    date: string
    up_count: number
    down_count: number
    limit_up: number
    limit_down: number
    up_over_5: number
    down_over_5: number
    consecutive: number
    universe: number
  }

  interface Result {
    items: Item[]
  }
}
