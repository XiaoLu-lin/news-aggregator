# news-aggregator

[![CI](https://github.com/XiaoLu-lin/news-aggregator/actions/workflows/ci.yml/badge.svg)](https://github.com/XiaoLu-lin/news-aggregator/actions/workflows/ci.yml)

多源财经快讯聚合。把 12 个来源的电报 / 快讯汇成一条时间流，按源筛选、按「加红」过滤、关键词搜索，滚动到底自动续页。

同一事件被多个源报道时会标出「N 家报道」——单源容易漏，交叉验证过的信息更可信。

支持多用户：注册登录后每个账号有自己的数据源配置，快讯按「该用户启用中的源」过滤。

## 特性

- **12 个数据源**（10 个内置适配器 + 2 个预置 RSS），内置源与通用 RSS 通道并存
- **实时推送**：SSE 推新，断线自动重连，重连后自动补齐
- **飞书群推送**：配置群自定义机器人 webhook 后，把财联社的全部快讯和东方财富、金十数据、同花顺、华尔街见闻的加红快讯以卡片发到飞书群；发送不阻塞采集，失败重试、自动限速
- **游标分页 + 触底加载**：滚到距底部 400px 自动取下一页，不用 offset 分页
- **多维筛选**：按源（单选）× 按重要度（开关）× 关键词，三者可自由组合
- **快讯阅读**：向下翻阅时继续分页，新消息暂存在右下角提示中。点击提示或滚回顶部即可查看。顶部实时列表最多保留 800 条，继续下翻可加载更早的消息。
- **市场情绪**：在连板天梯查看涨跌家数、涨跌分布和涨跌停统计。
- **个股信息**：支持查看个股详情、概念匹配、相关新闻及公告。
- **源可配置**：启停、改名、拖拽排序都存在库里，改完即时生效，不用重启
- **自愈**：单源失败走指数退避，连续无更新自动降频，不影响其他源
- **财经日历**：东方财富单一数据源，`today` / `week` 两个视图，进程内 TTL 缓存
- **连板天梯**：断线侠单一数据源；单日梯队（8 列卡片 + 悬停详情 + 7 种排序）、多日矩阵（高度 × 交易日 + 晋级标记）、平铺列表（20 日走势缩略图）、板块视图（题材 × 连板高度 + 涨停数/成交额汇总 + 导出 CSV）；单日快照保留 30 天，可切换历史日期
- **多用户隔离**：httpOnly cookie + JWT，源配置按用户隔离，快讯全局共享不重复抓取
- **管理后台**：`/admin` 独立入口，管理员账号种子、用户角色与权限分配、前台访问统计（PV/UV/新访客/趋势/访客明细）、飞书推送在线配置（改完即时生效，不用重启）、系统运维（源采集健康、任务心跳、推送流水、操作审计）、会话与安全（在线会话撤销、登录锁定解锁）、运行时系统参数在线调整
- **防滥用**：同账号同 IP 密码连错 3 次锁定 1 分钟；同 IP 1 小时内注册满 3 个账号即封杀，过期记录每 45 天清理
- **明暗主题**：默认亮色，记住上次选择并在首屏渲染前应用

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | FastAPI · SQLAlchemy 2 (async) · SQLite/WAL · httpx · PyJWT · bcrypt |
| 前端 | React 19 · Vite 6 · TypeScript 5.7 · Tailwind CSS 4 |
| 前端 UI | shadcn/ui (Radix) · lucide-react · sonner · dnd-kit · react-router-dom 7 |
| 请求层 | axios（`utils/request/` 封装：请求去重 + 统一错误提示） |
| 部署 | Docker Compose · Nginx（静态托管 + SSE 反代） |
| 测试 | Vitest + Testing Library（快讯、请求、数据源、行情、日历和主题）和 pytest（覆盖分页游标 / 间隔夹紧 / 退避与健康判定 / RSS 解析 / 种子认领 / 响应包裹与路由注解 / 登录锁定与注册封杀 / 连板快照与多日矩阵 / K 线归一化） |

## 数据源

**内置适配器（10 个）**

| 源 | 说明 |
|---|---|
| 金十数据 | 电报，默认排在筛选列表最前 |
| 财联社 | 电报，含关联个股与涨跌幅 |
| 东方财富 | 7×24 快讯 |
| 新浪财经 | 直播快讯 |
| 同花顺 | 对高频敏感，间隔下限 20 秒 |
| 华尔街见闻 | `global-channel`，即「全球直播」频道 |
| 格隆汇 | 对高频敏感，间隔下限 20 秒 |
| 科创板日报 | Next.js 内嵌 `__NEXT_DATA__` |
| 时报快讯 | 人民财讯，JSON 接口需 `X-Requested-With` 头 |
| 韭研社 | SSR + `window.__NUXT__`，用 quickjs 在进程内还原 |

**RSS 通道（2 个预置）**

| 源 | 默认状态 | 说明 |
|---|---|---|
| 美联储 | 启用 | 官方新闻稿 RSS，每 10 分钟拉一次 |
| 彭博市场 | **停用** | 国内需代理才能访问，没有代理时开启会一直失败 |

任何返回 RSS / Atom 的地址都能接——不支持普通网页和 JSON API，因为那需要各自的字段映射或签名。

**行情快照源（1 个，不进快讯采集）**

| 源 | 用途 | 说明 |
|---|---|---|
| 断线侠 | 连板天梯 | `lianban_day.json`（只给最新交易日，落盘积累 30 天）；`getLianbanRangeData`（多日矩阵）、`getKlineByCodes`（批量 K 线）按需拉取不落表 |

## 快速开始

### 前置要求

- **Python ≥ 3.11** 与 [uv](https://docs.astral.sh/uv/)
- **Node ≥ 20** 与 pnpm 9（`package.json` 里已声明 `packageManager`，corepack 会自动对齐）
- **C 编译器**：韭研社源依赖 `quickjs`，它是 C 扩展、没有预编译包，安装时必须现场编译
  - macOS：`xcode-select --install`
  - Debian/Ubuntu：`apt install build-essential`
  - Windows：如需编译请准备 Visual Studio Build Tools 的 C++ 工具链。若本机无法编译 quickjs，可使用 WSL 或 Docker。

  不装编译器的话 `uv sync` 会在编译 quickjs 这一步失败。

### Docker（推荐）

```bash
cp .env.example .env
# 生成密钥填进 .env 的 NEWS_SECRET_KEY（留空会启动失败，见「配置」）
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose up -d --build
# 在浏览器访问 http://localhost:8080
```

### 本地开发

```bash
# 后端
cd backend
uv sync --group dev
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000

# 前端（另开一个终端）
cd frontend
pnpm install
pnpm dev          # http://localhost:5173，已配置 API/SSE 代理
```

> 后端使用单 worker，避免开启自动重载。启动或重启遇到问题时，参见[本地开发排障](docs/troubleshooting.md)。

首次启动会自动建表、写入 10 个内置源与 2 个预置 RSS，然后开始采集。打开前端**需要先注册一个账号**——源配置属于账号，未登录看不到快讯。

### 浏览偏好

同一标签页内按账号保留快讯筛选、日历展开日期、天梯视图、日期、排序、题材和市场情绪折叠状态。切换站内页面时保留快讯滚动位置，刷新整个浏览器页面后重新加载列表。市场情绪可折叠，完整历史在右侧抽屉中查看。

### 登录续期

登录后访问凭证默认有效 7 天。到期后首次访问受保护接口时，浏览器会自动续期并重试一次。每次成功续期都会重置 30 天刷新窗口，普通请求不会延长窗口。超过窗口需要重新登录。退出只影响当前会话。

升级前的登录可用至原到期时间，重新登录一次后启用自动续期。

### 测试

```bash
# 后端
(cd backend && uv run pytest -q)

# 前端单元测试和组件测试、类型检查与生产构建
(cd frontend && pnpm test && pnpm build)
```

在 `frontend/` 中运行 `pnpm test:watch` 可监听文件变化，`pnpm test:coverage` 生成 [覆盖率报告](frontend/coverage/index.html)。测试使用 jsdom 和模拟数据，无需启动后端。

## API

| 接口 | 说明 |
|---|---|
| `POST /api/auth/register` | 注册即登录，下发 httpOnly cookie；同 IP 1 小时满 3 个账号后拒绝 |
| `POST /api/auth/login` | 用户名 + 密码登录；同账号同 IP 连错 3 次后锁定 1 分钟 |
| `POST /api/auth/refresh` | 轮换当前会话的两个 HttpOnly Cookie |
| `POST /api/auth/logout` | 撤销当前会话并清除 Cookie（幂等） |
| `GET /api/auth/me` | 当前用户，用于刷新页面后恢复登录态 |
| `GET /api/market-sentiment` | 市场情绪快照 |
| `GET /api/stock/{code}/concepts` | 个股概念匹配 |
| `GET /api/news` | 分页查询。`limit` / `before`（游标）/ `q` / `source` / `important` |
| `GET /api/sources` | 当前用户的源配置与运行状态 |
| `PATCH /api/sources/{key}` | 改启用、显示、名称、间隔 |
| `PUT /api/sources/order` | 拖拽排序后批量写 `sort` |
| `POST /api/sources` | 新增 RSS 源 |
| `DELETE /api/sources/{key}` | 删除自定义源（内置源只能停用，历史数据保留） |
| `GET /api/rss/preview?url=` | 试抓订阅地址，确认能解析再添加 |
| `GET /api/calendar` | 财经日历。`range=today\|week`，`refresh=true` 绕过缓存 |
| `GET /api/lianban` | 连板天梯。`date=YYYY-MM-DD` 读历史快照（无则报「暂无快照」），不传则拉最新并落盘；`refresh=true` 强制重拉覆盖当天 |
| `GET /api/lianban/range` | 多日矩阵。`start` / `end` 为 YYYY-MM-DD，区间上限 60 天；只含封板成功的股票 |
| `GET /api/lianban/kline` | 批量 K 线。`codes=002268,000521`，最多 200 个 6 位代码；含近 20 个交易日 |
| `GET /events` | SSE 事件流（`snapshot` + `flash`，20 秒心跳） |
| `POST /api/visits` | 前台页面浏览上报（公开，按 UA/路径/IP 频率过滤，异常静默） |
| `GET /api/admin/users` | 用户列表（管理员）：`q` 搜索 + 分页，含 7 日活跃天数 |
| `PUT /api/admin/users/{id}/role` | 提升/降级管理员（仅超级管理员可操作；不能改自己和超级管理员） |
| `PUT /api/admin/users/{id}/permissions` | 分配细粒度权限键（未知键自动过滤，改后撤销该用户会话） |
| `GET /api/admin/visits/overview` / `records` / `stats` | 访问统计：PV/UV 环比、访客明细分页、路径/设备/浏览器分布 |
| `GET` / `PUT /api/admin/settings/feishu` | 飞书推送配置读写；webhook/密钥脱敏返回，PATCH 语义，保存后即时生效 |
| `GET` / `PUT /api/admin/settings/params` | 运行时系统参数（保留天数、页大小、SSE 心跳）读写，保存热生效 |
| `GET /api/admin/ops/stats` / `sources` / `tasks` / `pushes` | 运维视图：运行计数、跨用户源采集健康、后台任务心跳、飞书推送流水 |
| `POST /api/admin/ops/sources/{key}/refresh` / `PUT .../enabled` | 手动触发重采 / 跨用户全局启停某源 |
| `GET /api/admin/sessions` / `DELETE /api/admin/sessions/{user_id}` | 活跃登录会话汇总 / 强制撤销某用户全部会话 |
| `GET /api/admin/security/locks` / `POST .../{id}/unlock` | 查看生效中的登录锁定与 IP 封禁 / 手动解锁 |
| `GET /api/admin/audit` | 管理操作审计流水 |
| `GET /healthz` | 健康检查（公开，不要求登录）。`degraded` 是持续故障，`failing` 只是本次失败在重试 |

两点约定：

- 分页用 `ctime:id` 复合游标而不是 offset：快讯持续插入，offset 分页会重复和漏条。
- 除认证失效（真实 HTTP 401）外，业务失败一律 `HTTP 200` + `success:false` + 中文 `alertMsg`。
  SSE 与 `/healthz` 刻意不套 `GlobalResponse`，保持裸结构。

## 配置

全部通过环境变量覆盖，前缀 `NEWS_`，见 `.env.example`。

| 变量 | 默认 | 说明 |
|---|---|---|
| `NEWS_HOST` / `NEWS_PORT` | `0.0.0.0` / `8000` | 监听地址与端口，容器内用 `0.0.0.0` |
| `NEWS_DB_URL` | `sqlite+aiosqlite:///./data/news.db` | 数据库连接串 |
| `NEWS_PAGE_SIZE` | 60 | SSE 建连时下发的快照条数上限 |
| `NEWS_RETENTION_DAYS` | 45 | 历史保留天数，过期自动清理 |
| `NEWS_KEEPALIVE` | 20 | SSE 心跳间隔（秒），需小于反代空闲超时 |
| `NEWS_CORS_ORIGINS` | localhost | 允许跨域的前端来源，逗号分隔 |
| `NEWS_SECRET_KEY` | 开发默认值 | JWT 签名密钥（HS256，≥32 字节）。**部署必须替换**，`docker compose` 里留空会直接启动失败 |
| `NEWS_COOKIE_SECURE` | false | HTTPS 部署时设 true，cookie 只走加密连接 |
| `NEWS_TOKEN_EXPIRE_HOURS` | 168 | 访问凭证有效期（小时） |
| `NEWS_REFRESH_EXPIRE_DAYS` | 30 | 从登录或上一次成功续期算起的刷新窗口（天） |
| `NEWS_FEISHU_WEBHOOK` | 空 | 飞书群自定义机器人 webhook；留空不推送。地址内含凭证，勿提交 |
| `NEWS_FEISHU_SECRET` | 空 | 机器人开启「签名校验」时的密钥；未开启留空 |
| `NEWS_FEISHU_SOURCES` | `eastmoney,cls,jin10,ths,wscn` | 允许推送的源键，逗号分隔；留空不限源 |
| `NEWS_FEISHU_ONLY_IMPORTANT` | `true` | 未列入 `NEWS_FEISHU_ALL_SOURCES` 的源是否只推加红 |
| `NEWS_FEISHU_ALL_SOURCES` | `cls` | 这些源加红与不加红全部推送，不受「仅加红」限制 |
| `NEWS_ADMIN_USERNAME` / `NEWS_ADMIN_PASSWORD` | `admin` / 空 | 首次启动且库里无超级管理员时种子创建为超级管理员；密码留空则随机生成并打印一次启动日志 |
| `NEWS_VISITS_RETENTION_DAYS` | 180 | 访问统计流水保留天数，后台任务自动清理过期记录 |

### 飞书群推送

1. 飞书群右上角 `…` → 设置 → 群机器人 → 添加机器人 → **自定义机器人** → 添加
2. 复制 webhook 地址填到 `NEWS_FEISHU_WEBHOOK`；若开了「签名校验」，把密钥填到 `NEWS_FEISHU_SECRET`
3. 重启后端。之后财联社的全部快讯，以及东方财富、金十数据、同花顺、华尔街见闻的**加红快讯**会以卡片 JSON 2.0 发到该群：卡片头为新闻标题（优先快讯标题，空标题从句首【】或首行兜底提取，截 40 字）+ 副标题「来源 · 北京时间」，重要条目用红色卡片头；卡片体为约 240 字摘要（去掉与标题重复的【】前缀）、关联个股（红涨绿跌）、「查看原文」按钮；不再展示标签行，标题不出现“加红”字样。范围可用 `NEWS_FEISHU_SOURCES` / `NEWS_FEISHU_ONLY_IMPORTANT` / `NEWS_FEISHU_ALL_SOURCES` 调整

说明：发送在独立协程里串行执行，按飞书限制收敛为最小间隔 0.25 秒、每分钟最多 90 条，单条最多尝试 3 次（含首次）；队列在内存里（上限 500，满了丢最旧），重启会丢掉尚未发出的消息，历史快讯仍可在网页查看。

### 管理后台

管理员账号在首次启动时按 `NEWS_ADMIN_USERNAME` / `NEWS_ADMIN_PASSWORD` 种子创建为**超级管理员**（用户名默认 `admin`，系统内唯一；库里已有超级管理员则跳过，存量管理员不会被自动转正；密码未提供时随机生成并打印一次启动日志，注意去日志里取，后续启动不再生成）。前台顶部「账号」菜单里管理员可见「管理后台」入口，或直接访问 `/admin`。

- **用户管理**：搜索用户、开关管理员角色、为普通用户勾选细粒度权限（用户与权限管理 / 访问统计查看 / 系统配置修改）。管理员与超级管理员默认拥有全部权限；任命或取消管理员只有超级管理员能操作，不能修改自己的角色，超级管理员只能由本人调整。角色或权限变更后该用户所有会话立即撤销，需重新登录。
- **访问统计**：前台页面（快讯、日历、天梯、登录、注册）浏览自动上报，按 UTC+8 日界统计 PV / UV / 新访客和环比，含路径、设备、浏览器分布与访客明细。爬虫 UA、超频上报不计入；IP 只存哈希，流水按 `NEWS_VISITS_RETENTION_DAYS` 自动清理。
- **系统配置**：调整飞书通用推送规则，以及快讯/访问保留天数、默认页大小和 SSE 心跳。
- **飞书推送目标**：在 `/admin/feishu-targets` 查询、新增或编辑群机器人。先在数据源管理添加 RSS 等来源，再在目标弹窗里选择要发送到该群的源。同一个源可以配置到多个群。旧 Webhook 自动显示为「原有飞书群」，可继续使用通用规则。保存即生效，数据库配置优先于环境变量。Webhook 脱敏显示，凭证留空保留，签名密钥可显式清除。每个目标单独排队、限速和重试，飞书流水在标题前标记群名称。
- **RSS 转发**：在 `/admin/rss-relay` 添加 RSS 或 Atom 源，可在保存前测试解析，然后给飞书目标绑定一个或多个 RSS 源。转发使用默认飞书卡片，首次采集建立基线，后续新增与待发送记录一同入库。待发送记录可在重启后继续投递，失败会在消息保留期内退避重试。每个源可独立开启「在首页展示」，开启后内容按发布时间混排在原快讯流，并可按来源筛选。RSS 源默认每 10 秒检查一次，消息默认在本地保留 7 天，均可按源调整。现有财经采集源和飞书通用规则保持原配置。
- **系统运维**：运行概览（快讯量、DB 大小、在线时长、SSE 连接、推送成败）、跨用户源采集健康（可一键重采、全局启停）、后台任务心跳、飞书推送流水（保留 7 天）与管理操作审计。
- **会话与安全**：按用户汇总活跃登录会话并可强制撤销；查看仍在生效的登录失败锁定 / IP 封禁并手动解锁。

## 已知限制

这些是实际踩过、写在代码注释里的事实，不是猜测：

- **韭研社有约 30 分钟延迟**。免登录只能拿到 SSR 静态快照，页面数据大约半小时滚动一次；实时流需要登录态 + 签名接口。
- **彭博需要代理**。`feeds.bloomberg.com` 在国内直连不可达，且它 301 跳到 `www.bloomberg.com/feeds/...`，必须跟随跳转。
- **华尔街日报中文站不可用**。Cloudflare 反爬返回 401；它的 RSS 也已停更（最后更新在 2026 年 1 月）。
- **SQLite 单写**，适合单机自用。多实例部署需要换 PostgreSQL 并去掉单 worker 约束。
- **必须单 worker 运行**。多 worker 会让每个进程各起一套采集协程，重复请求源站且状态分裂。
- **快讯表全局共享**。多用户只隔离「源配置」，不隔离条目：同一个源被多个用户启用时只抓一次，
  任何人启用它就能看到这批快讯。这是刻意的省请求设计，不是漏隔离。

## 说明

采集频率、退避、并发都做了限制（每个源独立协程、间隔有下限、失败指数退避），但使用时仍请遵守各数据源的服务条款，不要用于商业转售。

## 许可证

[MIT](LICENSE)
