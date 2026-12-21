/** Admin 后台接口的响应类型（全局 namespace，无需 import）。 */
declare namespace Admin {
  interface PermissionItem {
    key: string
    label: string
  }

  interface UserItem {
    id: string
    username: string
    role: 'super' | 'admin' | 'user'
    permissions: string[]
    created_at: string | null
    /** 近 7 日在 visits 流水中出现的天数 */
    active_days: number
  }

  interface UsersPage {
    items: UserItem[]
    total: number
    page: number
    size: number
  }

  interface VisitsMetrics {
    pv: number
    uv: number
    new_visitors: number
  }

  interface VisitsPoint {
    date: string
    pv: number
    uv: number
  }

  interface VisitsOverview {
    range: string
    current: VisitsMetrics
    previous: VisitsMetrics
    series: VisitsPoint[]
    timezone: string
  }

  interface VisitRecord {
    visitor_key: string
    username: string | null
    pv: number
    first_at: number
    last_at: number
    device: string
    browser: string
    os: string
    referrer: string
  }

  interface RecordsPage {
    items: VisitRecord[]
    total: number
    page: number
    size: number
  }

  interface DistItem {
    name: string
    pv: number
    uv: number
  }

  interface VisitsStats {
    paths: DistItem[]
    devices: DistItem[]
    browsers: DistItem[]
  }

  /** GET 返回的展示视图：凭证只回掩码 */
  interface FeishuSettings {
    enabled: boolean
    webhook_masked: string
    has_webhook: boolean
    has_secret: boolean
    sources: string
    only_important: boolean
    all_sources: string
  }

  /** PUT 补丁：省略的字段保持原值 */
  interface FeishuUpdate {
    enabled?: boolean
    webhook?: string
    secret?: string
    sources?: string
    only_important?: boolean
    all_sources?: string
  }

  /** GET /api/admin/settings/sources：全局源字典（跨用户去重） */
  interface SourceOption {
    key: string
    name: string
  }

  /** GET /api/admin/ops/stats：运行概览计数 */
  interface OpsStats {
    news_count: number
    user_count: number
    visits_7d: number
    push_ok_7d: number
    push_fail_7d: number
    db_size_bytes: number
    uptime_seconds: number
    sse_clients: number
    collecting_sources: number
    push_enabled: boolean
    push_pending: number
  }

  /** GET /api/admin/ops/sources：跨用户聚合的源采集健康 */
  interface SourceHealth {
    key: string
    name: string
    sort: number
    users: number
    enabled: number
    last_ok: number
    fail_count: number
    last_error: string
    status: 'ok' | 'retrying' | 'degraded' | 'disabled'
  }

  /** GET /api/admin/ops/tasks：后台任务心跳 */
  interface TaskState {
    name: string
    label: string
    cadence: string
    last_run_at: number
    ok: boolean
    error: string
  }

  /** GET /api/admin/ops/pushes：飞书推送流水 */
  interface PushLogItem {
    created_at: number
    source_key: string
    status: 'ok' | 'fail'
    reason: string
    headline: string
  }

  /** GET /api/admin/sessions：按用户汇总的活跃登录会话 */
  interface SessionGroup {
    user_id: string
    username: string
    sessions: number
    last_active_at: number
    expires_at: number
  }

  /** GET /api/admin/security/locks：仍在生效的锁定/封禁记录 */
  interface LockItem {
    id: string
    kind: string
    ip: string
    username: string
    count: number
    locked_until: number
  }

  /** GET /api/admin/audit：管理操作流水 */
  interface AuditItem {
    created_at: number
    admin_name: string
    action: string
    detail: string
  }

  /** GET/PUT /api/admin/settings/params：运行时系统参数 */
  interface RuntimeParams {
    retention_days: number
    visits_retention_days: number
    page_size: number
    keepalive: number
  }
}
