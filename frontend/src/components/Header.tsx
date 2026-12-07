import type { ConnStatus } from '../types'

interface Props {
  status: ConnStatus
  runningCount: number
  totalCount: number
  onOpenSources: () => void
}

const CONN_LABEL: Record<ConnStatus, string> = {
  live: '实时',
  connecting: '连接中',
  error: '已断开',
}

/** 顶栏：品牌、连接状态、数据源入口。 */
export function TopBar({ status, runningCount, totalCount, onOpenSources }: Props) {
  return (
    <header className="topbar">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true" />
        <h1>财经快讯</h1>
        <span className={`pulse ${status}`} aria-hidden="true" />
        <span className={`conn ${status}`}>{CONN_LABEL[status]}</span>
      </div>

      <button className="src-btn" type="button" onClick={onOpenSources}>
        数据源 <b>{runningCount}</b>
        {totalCount > runningCount && <em>/ {totalCount}</em>}
      </button>
    </header>
  )
}
