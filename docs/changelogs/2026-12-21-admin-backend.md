# Admin 后台技术方案

- 日期：2026-12-21
- 状态：待评审（涉及数据库结构变更与认证机制调整，按 AGENTS.md 需用户确认后实施）
- 参考实现：`/Users/lhl/Desktop/code/ai-tools`（Fastify + React 19 的 Admin 后台，架构思想复用，代码按本项目 FastAPI + React 18 栈重写）

## 一、背景与目标

### 背景

本项目目前是纯"登录用户看快讯"的形态：`users` 表只有 id/username/password_hash/created_at 四个字段，没有任何角色概念；飞书推送、数据源等业务配置全部固化在环境变量里，改配置要重启；也没有任何访问数据可观。

ai-tools 项目已经验证了一套完整的 Admin 后台做法：独立 `/admin` 布局 + 服务端鉴权依赖 + 访问流水表聚合统计 + `app_settings` KV 配置表。本项目要复刻的是这套**模式**，而不是照搬它的单管理员模型——因为我们已有真实的多用户账号体系，管理员应该就是一种用户角色。

### 目标

| # | 目标 | 验收标准 |
|---|---|---|
| G1 | 管理员账号体系 | 首次启动自动 seed 一个默认管理员账号；非管理员访问 `/api/admin/*` 一律 401/403 |
| G2 | 角色与权限分配 | 管理员可在后台把任意用户设为管理员/取消，并勾选其权限项；权限在对应接口上实际生效 |
| G3 | `/admin` 后台入口 | 已登录管理员访问 `/admin` 进入独立后台布局；普通用户访问显示无权限提示 |
| G4 | 访问统计 | 后台可看今日/7 天/30 天 PV、UV 及按天趋势、热门页面、访客明细；数据自动过期清理 |
| G5 | 系统配置 | 管理员可在后台修改飞书推送等运行期配置，保存后**不重启即生效**；环境变量作为兜底默认值 |

不做的事（本期范围外）：多租户、审计日志导出、IP 归属地解析（ip2region）、富文本内容管理（ai-tools 的工具/文章 CRUD 是它的业务，与本项目无关）。

## 二、需求拆解

```mermaid
graph LR
  A[Admin 后台] --> B[M1 身份与权限<br/>role 列 + require_admin]
  A --> C[M2 用户管理页<br/>设管理员 / 分配权限]
  A --> D[M3 访问统计<br/>埋点流水 + 聚合查询]
  A --> E[M4 系统配置<br/>app_settings + 热生效]
  B --> C
  B --> D
  B --> E
```

四个模块可独立交付、独立验收，建议按 M1 → M2 → M3 → M4 顺序实施（M3/M4 互不依赖，可并行）。

## 三、关键设计

### 3.1 身份模型：role 列 + 权限键（轻量 RBAC）

**决策**：在 `users` 表加两列，不建独立的 roles/permissions 关联表。

| 字段 | 类型 | 说明 |
|---|---|---|
| `role` | String(16)，默认 `"user"` | `"admin"` / `"user"`。admin 隐含全部权限 |
| `permissions` | Text，默认 `"[]"` | JSON 数组，权限键列表。仅对 `role='user'` 但被单独授权的用户有意义 |

权限键注册表（后端硬编码，前端从接口拉取展示）：

| 权限键 | 含义 |
|---|---|
| `users:manage` | 用户管理、管理员设置 |
| `visits:view` | 访问统计查看 |
| `settings:edit` | 系统配置修改 |

理由：
- ai-tools 是单管理员、密码走环境变量，没有用户表；本项目已有真实用户体系，管理员复用现有登录流程（JWT + HttpOnly cookie + `login_sessions`），**不新增第二套认证机制**，前端的 401 续期协调、会话撤销全部免费继承。
- 完整 RBAC（roles 表 + 角色-权限 + 用户-角色两张关联表）对这个体量的个人工具是过度设计；"role 列 + 权限键数组"已经满足"我自己配置谁是管理员、谁有什么权限"。后续真要角色模板再加表，`permissions` 的判定逻辑不变。

**补列迁移**：SQLite `ALTER TABLE users ADD COLUMN` 走现有 `ensure_*_columns` 模式（参照 `news/schema.py` 的 `ensure_news_columns`），挂进 `infra/database.py:init_db()`（`backend/app/infra/database.py:64-80`）。旧行自动取默认值 `user`，不会破坏现有账号。

**默认管理员 seed**：启动时（`init_db` 之后）执行 `admin/service.py:ensure_admin_account()`：

1. 若 `users` 表已存在任何 `role='admin'` 的行 → 什么都不做（幂等，不覆盖用户后续改动，遵循 `seed_builtin` 的"只补缺"原则）。
2. 否则读取环境变量 `NEWS_ADMIN_USERNAME`（默认 `admin`）、`NEWS_ADMIN_PASSWORD`：
   - 已设置 → 用该用户名密码创建 admin（用户名已被占用则改密码并提权，打 warning 日志）。
   - 未设置 → 生成随机密码，bcrypt 入库，**仅在日志打印一次**"默认管理员已创建，密码 xxx，请登录后立即修改"。
3. README 补充这两个环境变量说明。

### 3.2 后端鉴权依赖与新模块

新建 `backend/app/modules/admin/`（models.py / router.py / service.py / schema.py / dependencies.py / seed.py）：

```python
# modules/admin/dependencies.py
async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise ForbiddenError("需要管理员权限")   # 新增 core/exception.py: ForbiddenError → HTTP 403
    return user

async def require_perm(key: str):
    """依赖工厂：admin 直接通过，普通用户须在 permissions 列表内。"""
```

复用现有 `get_current_user`（`backend/app/modules/auth/dependencies.py:20`），admin 路由整体挂 `dependencies=[Depends(require_admin)]`，细粒度接口再叠加 `require_perm`。admin 接口统一 `/api/admin` 前缀。

### 3.3 接口契约

响应全部走现有 `ok()/GlobalResponse` 信封；未登录 401（复用现有拦截器自动续期逻辑），已登录非管理员 403。

| 方法 | 路径 | 权限 | 用途 |
|---|---|---|---|
| GET | `/api/admin/users?page&size&q` | `users:manage` | 用户列表（id、用户名、role、权限、注册时间、近 7 日访问天数、是否管理员） |
| PUT | `/api/admin/users/{id}/role` | `users:manage` | 设为/取消管理员，body `{role}` |
| PUT | `/api/admin/users/{id}/permissions` | `users:manage` | 覆盖式保存权限键 `{permissions: [...]}` |
| DELETE | `/api/admin/users/{id}` | `users:manage` | 删除账号（撤销其全部会话）。本期可选 |
| GET | `/api/admin/permissions` | admin | 权限键注册表（供前端渲染勾选项） |
| GET | `/api/admin/visits/overview?range=today\|7d\|30d` | `visits:view` | PV/UV/环比 + 按天序列 |
| GET | `/api/admin/visits/records?date&page&size` | `visits:view` | 访客流水分页 |
| GET | `/api/admin/visits/stats?range` | `visits:view` | 热门页面 / 设备 / 浏览器分布 |
| GET | `/api/admin/settings` | admin | 读取全部系统配置（含来源标注 env/db） |
| PUT | `/api/admin/settings/feishu` | `settings:edit` | 保存飞书推送配置并即时应用 |
| POST | `/api/visits` | 公开 | 前端埋点上报（见 3.5） |

同时修改既有接口：`GET /api/auth/me` 返回体增加 `role`、`permissions`（前端类型 `Auth.UserDetail`，`frontend/src/api-services/types/api-auth.d.ts:11` 同步扩展）。

**防锁死护栏**（service 层强校验）：
- 不允许取消自己的管理员身份，除非存在另一个 admin；
- 系统必须至少保留一名 admin，`users:manage` 权限只有 admin 持有，天然防越权自提。

### 3.4 访问统计：埋点流水 + 查询时聚合

复用 ai-tools 方案并按本项目情况裁剪（站点基本全站登录，游客只有登录/注册页）：

**数据模型** `visits` 表（`modules/admin/visits_models.py` 或独立 `modules/visits/`，倾向前者——统计属 admin 域，不服务前台业务）：

| 列 | 类型 | 说明 |
|---|---|---|
| `id` | Integer PK autoinc | |
| `created_at` | Integer | Unix 秒（遵循项目时间戳约定） |
| `visit_date` | String(10)，index | `YYYY-MM-DD`，按可配时区（默认 `Asia/Shanghai`）计算日界 |
| `visitor_key` | String(64)，index | 登录用户为 `u:{user_id}`；游客为前端 localStorage 匿名 UUID `a:{uuid}`。UV = `COUNT(DISTINCT visitor_key)` |
| `user_id` | String(36)，nullable index | 便于按账号聚合 |
| `path` | String(200) | 站内路由（不含 query） |
| `device_type` / `browser` / `os` | String | 后端 UA 正则解析（小工具函数，不引第三方库） |
| `referrer_host` | String(100)，nullable | 来源归类：direct / internal / external |
| `ip_hash` | String(16) | `sha256(ip + salt)[:16]`，不落明文 IP（个人工具无需精确 IP，规避隐私面） |

索引：`(visit_date)`、`(visit_date, visitor_key)`、`(visitor_key)`。

**采集链路**（前端 `hooks/usePageViewTracker.ts`，挂在 `AppLayout` 与登录/注册页）：

```mermaid
sequenceDiagram
  participant U as 浏览器
  participant A as POST /api/visits
  participant DB as visits 表
  U->>U: 路由变化 / 首次挂载
  U->>U: shouldTrack? 跳过 /admin/*, /api/*
  U->>A: sendBeacon(路径, 匿名ID)（fetch keepalive 降级）
  A->>A: bot UA 过滤 → 内存限流桶(IP 每分钟 N 条) → 解析 UA/归因
  A->>DB: 插一行流水（恒返回 success，不暴露过滤结果）
```

**查询口径**：PV=`COUNT(*)`，UV=`COUNT(DISTINCT visitor_key)`，新访客=该 `visitor_key` 首条记录落在窗口内。全部查询时 SQL 聚合，不做预聚合表（日流量千级以内绰绰有余）。

**保留期清理**：仿照 `modules/lianban/retention.py`，默认保留 180 天，挂进 lifespan 的每日清理循环。

### 3.5 系统配置：`app_settings` KV 表 + 热生效

**存储**：`app_settings(key String PK, value Text-JSON, updated_at Integer)`。本期一个 key：`feishu`。

**飞书配置迁移**：现有 `Settings.feishu_*`（`core/config.py:45-51`）是进程级只读。改为：

1. `admin/feishu_config.py` 定义 `FeishuRuntimeConfig`（enabled、webhook、secret、sources、only_important），读取顺序 **DB 行 > 环境变量默认值**。
2. `FeishuNotifier` 增加 `reload(config)` 方法（或改为每次发送前从配置 service 读取，推送频率低、开销可忽略，倾向后者更简单）。
3. 后台保存接口写 DB 后立即生效；`enabled=false` 即总开关，解决"临时停推不用重启"。
4. 敏感字段（webhook、secret）读取接口返回**掩码**（末 4 位），保存时"未修改则不覆盖"。不提交进 git 的要求不变。

后续可再纳入的 key（本期留接口不做页面）：市场情绪采集开关、快讯历史保留天数。

### 3.6 前端 Admin 布局与守卫

- **路由**（`frontend/src/router/index.tsx`）：新增独立分支，不进现有 `AppLayout`：

```tsx
{ path: '/admin/*', element: <AdminGate><AdminLayout /></AdminGate> }
```

`AdminGate` 仿照现有 `Gate`（16-45 行）：loading → Spinner；未登录 → `Navigate to="/login" state.from="/admin/..."`（**沿用现有 `/^\/(calendar|ladder)?/` 白名单思路，扩展加入 `admin` 前缀，防开放重定向**）；已登录非 admin → 渲染无权限页（EmptyState + 返回快讯按钮），不重复做一套 `/admin/login`。
- **目录**：`pages/Admin/{Users,Visits,Settings}/index.tsx` + 各自 `components/`；`layouts/AdminLayout/`（侧栏导航：用户管理 / 访问统计 / 系统配置，参照 ai-tools 的固定 w-56 侧栏 + 移动端 Sheet）；`api-services/modules/admin/` 一接口一文件。
- **入口**：TopBar 用户菜单里按 `user.role === 'admin'` 条件渲染"管理后台"项（`lucide-react` 的 `ShieldCheck`，16px）。
- **图表**：趋势图沿用 ai-tools 的纯 CSS/DIV 柱状自绘，不新增图表依赖（现有 lightweight-charts 只用于 K 线，引 ECharts 违背依赖确认规则）。
- 权限键在 UI 上渲染为 Checkbox 组，非 admin 用户即使被单独授权，本期入口仍只对 admin 展示（授权普通用户用于后续细粒度场景，本期以 admin 全流程为主）。

## 四、影响范围

| 位置 | 变更 | 严重度 |
|---|---|---|
| `backend/app/modules/auth/models.py` | User 加 `role`/`permissions` 列 | 中（迁移） |
| `backend/app/infra/database.py` | init_db 导入新 models + `ensure_user_columns`/建表 | 中 |
| `backend/app/core/exception.py` | 新增 `ForbiddenError`（HTTP 403，项目首个） | 低 |
| `backend/app/core/config.py` | 新增 admin seed 与统计时区/保留天数配置项 | 低 |
| `backend/app/modules/auth/`（schemas/router/service） | me 返回 role/permissions；注册默认 role=user | 低 |
| `backend/app/modules/admin/`（新增域） | models/router/service/schema/dependencies/seed + 统计、配置 | 新增 |
| `backend/app/modules/notification/feishu.py` | 配置改为运行时可读，支持开关热生效 | 中 |
| `backend/app/main.py` | include admin router；lifespan 挂 seed 与 visits 清理 | 低 |
| `frontend/src/router/index.tsx`、`types/api-auth.d.ts`、`hooks/useAuth.tsx`（类型透传） | /admin 路由、UserDetail 扩展 | 低 |
| `frontend/src/pages/Admin/`、`layouts/AdminLayout/`、`api-services/modules/admin/`、`hooks/usePageViewTracker.ts` | 新增 | 新增 |
| README.md / AGENTS.md | 环境变量、模块职责表、部署说明同步 | 低 |

数据库为增量补列 + 新建两张表（`visits`、`app_settings`），无破坏性变更，无需数据迁移脚本之外的操作。

## 五、风险与应对

| 风险 | 影响 | 应对 |
|---|---|---|
| 补列/seed 在老库首启失败 | 服务起不来 | 迁移幂等（先查 `PRAGMA table_info` 再 ALTER）；seed 全程 try/except，失败只降级为"无管理员"并打 error，不阻断启动；用备份 db 做升级回归测试 |
| 误操作取消最后一名管理员 | 后台永久不可达 | service 层拒绝"取消后系统无 admin"的请求，返回中文错误提示 |
| `/api/visits` 公开端点被刷 | 表膨胀、磁盘 | UA bot 正则 + IP 内存令牌桶 + path 白名单（只收站内路由）+ 单行 < 1KB + 180 天清理；上限失控时配置一键停采 |
| 飞书 webhook/secret 经接口泄露 | 安全事故 | GET 只回掩码；写接口仅 `settings:edit`；日志不打配置内容；不进 git |
| SSE 长连接与普通请求鉴权路径不同 | admin 上线后掉登录 | 沿用 HttpOnly cookie 方案不动；`/events` 依赖不引入 role 判定，回归验证 SSE 断线重连 |
| 403 与 401 语义混淆触发自动续期 | 反复重试、误报过期 | `utils/request` 拦截器只对 401 走续期，403 直接展示权限提示（核对现有 session.ts 分流） |
| 时区日界口径不一 | UV/PV 对不上体感 | visit_date 统一按 `Asia/Shanghai` 计算并在接口返回口径说明；测试用受控时钟覆盖跨日边界 |
| 开放重定向（登录后回跳 /admin） | 安全 | 回跳白名单正则收紧为 `^\/(calendar|ladder|admin)?` |

## 六、TODO 清单

每阶段独立可验证；前置：从最新 `main` 拉 `feat/admin-backend` 分支。

**M1 身份与权限（后端）**
- [ ] `users` 加 `role`/`permissions` 列 + `ensure_user_columns` 补列迁移 + 单测（旧库升级、幂等）
- [ ] `ForbiddenError` + `require_admin` / `require_perm` 依赖 + 单测（401/403 分流）
- [ ] `ensure_admin_account()` seed 逻辑（env 指定 / 随机密码两条路径）+ 单测
- [ ] `me` 返回 role/permissions + 前端 `Auth.UserDetail` 类型同步
- [ ] 权限：数据库结构变更 + seed 认证机制——**开工前向用户确认**

**M2 用户管理（后端 + 前端）**
- [ ] `/api/admin/users` 列表/角色/权限接口 + 防锁死护栏 + pytest
- [ ] AdminLayout（侧栏/移动端抽屉/退出登录）+ AdminGate 路由守卫 + 无权限页
- [ ] 用户管理页：表格、角色 Switch、权限 Checkbox、确认弹窗；Vitest（权限渲染、非 admin 拦截）
- [ ] TopBar 管理员入口（按 role 条件渲染）

**M3 访问统计**
- [ ] `visits` 表 + 索引 + `/api/visits` 上报接口（bot 过滤、限流、UA 解析、visitor_key 规则）+ pytest（含跨日边界）
- [ ] `usePageViewTracker` hook（sendBeacon 降级、路径过滤、StrictMode 重复挂载检查）
- [ ] overview/records/stats 查询接口（时区日界、环比、分页）+ pytest
- [ ] 统计页：指标卡、CSS 柱状趋势、分布卡、流水分页表
- [ ] retention 清理任务挂 lifespan + 单测

**M4 系统配置**
- [ ] `app_settings` 表 + 配置 service（DB>env 合并、掩码、UPSERT）+ 单测
- [ ] FeishuNotifier 接入运行时配置，enabled 热生效 + 回归（开/关/改源）
- [ ] 设置页：飞书配置表单（webhook 掩码输入、源多选、重点开关、测试推送按钮可选）
- [ ] README + AGENTS.md 同步（新环境变量、admin 模块职责行）

**整体验收**
- [ ] 老库升级冒烟：现有账号登录不受影响、SSE 正常
- [ ] `uv run pytest -q`、`pnpm test`、`pnpm build` 全绿；关键界面人工过一遍明暗主题与窄屏

## 七、待用户确认的决策点

1. 默认管理员创建方式：启动日志打印随机密码（无感）vs 必须先在 `.env` 设置 `NEWS_ADMIN_PASSWORD`（更安全）——推荐后者，未设置时回退前者。
2. 是否允许管理员删除普通用户账号（本期 DELETE 接口标了可选）。
3. 访问统计是否需要记录游客（未登录访问登录页）——当前设计支持（匿名 visitor_key），如只要登录用户口径可再裁剪。

## 八、实现落地与偏差说明（2026-12-21）

功能已全部实现并通过验收（后端 pytest 180 通过、前端 Vitest 114 通过、build 干净、临时库端到端冒烟）。与原方案的偏差：

1. **未新增 `ForbiddenError`**：项目已有 `core/exception.py` 的 `ForbiddenError`（HTTP 200 + `statusCode: 300` + 中文提示），与现有响应契约一致，直接复用，不引入 403。前端 `utils/request` 按 `statusCode` 分流，权限失败不会触发自动续期。
2. **`/admin/login` 复用现有 `LoginPage`**：路由守卫未登录时跳转 `/admin/login`（渲染同一登录组件，仅换页面标题），不再单独做一套后台登录页；`/admin` 白名单防开放重定向逻辑保持不变。
3. **不做修改密码功能**（用户确认）：管理员密码仅来自 `NEWS_ADMIN_PASSWORD`，未设置时启动日志打印一次随机密码；后续密码管理不在本期范围。
4. **管理员种子**按方案决策点 1 实现：仅当库里没有任何管理员时创建；用户名撞车则提权而非报错。
5. TODO 清单中「测试推送按钮」为可选项，本期未做；「管理员删除用户」DELETE 接口也未纳入本期。
