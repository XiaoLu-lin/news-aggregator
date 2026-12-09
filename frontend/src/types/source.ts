/** 后端 sources 表公开出来的形状。 */
export interface SourceInfo {
  key: string
  type: string
  name: string
  /** 是否参与采集（后端真的去抓） */
  enabled: boolean
  /** 是否参与显示（前端列表里出现） */
  visible: boolean
  interval: number
  sort: number
  /** 内置源不可删除 */
  builtin: boolean
  url: string | null
  status: 'ok' | 'error' | 'idle' | 'paused'
  last_ok: number
  last_error: string | null
  fail_count: number
  fetched: number
  running: boolean
}

/** 订阅源试抓结果。 */
export interface RssPreview {
  ok: boolean
  count?: number
  error?: string
  items: { title: string; ctime: number; url: string | null }[]
}

/** 源状态的展示色：ok 绿 / warn 红 / off 灰。 */
export type SourceTone = 'ok' | 'warn' | 'off'
