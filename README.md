# news-aggregator

[![CI](https://github.com/XiaoLu-lin/news-aggregator/actions/workflows/ci.yml/badge.svg)](https://github.com/XiaoLu-lin/news-aggregator/actions/workflows/ci.yml)

多源财经快讯聚合。把 11 个来源的电报 / 快讯汇成一条时间流，按源筛选、按「加红」过滤、关键词搜索，滚动到底自动续页。

同一事件被多个源报道时会标出「N 家报道」——单源容易漏，交叉验证过的信息更可信。

## 特性

- **11 个数据源**，内置适配器与通用 RSS 通道并存
- **实时推送**：SSE 推新，断线自动重连，重连后自动补齐
- **游标分页 + 虚拟滚动**：列表只渲染视口内的卡片，滚到底自动加载
- **多维筛选**：按源（单选）× 按重要度（开关）× 关键词，三者可自由组合
- **源可配置**：启停、改名、间隔都在库里，改完即时生效，不用重启
- **自愈**：单源失败走指数退避，连续无更新自动降频，不影响其他源

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | FastAPI · SQLAlchemy 2 (async) · SQLite/WAL · httpx |
| 前端 | React 19 · Vite 6 · TypeScript · @tanstack/react-virtual |
| 部署 | Docker Compose · Nginx（静态托管 + SSE 反代） |
| 测试 | pytest（36 项，覆盖分页游标 / 间隔夹紧 / RSS 解析 / 健康判定） |

## 数据源

**内置适配器（9 个）**

| 源 | 说明 |
|---|---|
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

## 快速开始

### 前置要求

- **Python ≥ 3.11** 与 [uv](https://docs.astral.sh/uv/)
- **Node ≥ 20** 与 pnpm 9（`package.json` 里已声明 `packageManager`，corepack 会自动对齐）
- **C 编译器**：韭研社源依赖 `quickjs`，它是 C 扩展、没有预编译包，安装时必须现场编译
  - macOS：`xcode-select --install`
  - Debian/Ubuntu：`apt install build-essential`

  不装编译器的话 `uv sync` 会在编译 quickjs 这一步失败。

### Docker（推荐）

```bash
cp .env.example .env
docker compose up -d --build
open http://localhost:8080
```

### 本地开发

```bash
# 后端
cd backend
uv sync --group dev
uv run uvicorn app.main:app --reload --port 8000

# 前端（另开一个终端）
cd frontend
pnpm install
pnpm dev          # http://localhost:5173，已配置 API/SSE 代理
```

### 测试

```bash
cd backend
uv run pytest -q
```

## API

| 接口 | 说明 |
|---|---|
| `GET /api/news` | 分页查询。`limit` / `before`（游标）/ `q` / `source` / `important` |
| `GET /api/sources` | 源配置与运行状态 |
| `PATCH /api/sources/{key}` | 改启用、显示、名称、间隔 |
| `POST /api/sources` | 新增 RSS 源 |
| `DELETE /api/sources/{key}` | 删除自定义源（内置源只能停用，历史数据保留） |
| `GET /api/rss/preview?url=` | 试抓订阅地址，确认能解析再添加 |
| `GET /events` | SSE 事件流 |
| `GET /healthz` | 健康检查。`degraded` 是持续故障，`failing` 只是本次失败在重试 |

分页用 `ctime:id` 复合游标而不是 offset：快讯持续插入，offset 分页会重复和漏条。

## 配置

全部通过环境变量覆盖，前缀 `NEWS_`，见 `.env.example`。

| 变量 | 默认 | 说明 |
|---|---|---|
| `NEWS_DB_URL` | `sqlite+aiosqlite:///./data/news.db` | 数据库连接串 |
| `NEWS_PAGE_SIZE` | 60 | 单次查询上限 |
| `NEWS_RETENTION_DAYS` | 45 | 历史保留天数，过期自动清理 |
| `NEWS_CORS_ORIGINS` | localhost | 允许跨域的前端来源 |

## 已知限制

这些是实际踩过、写在代码注释里的事实，不是猜测：

- **韭研社有约 30 分钟延迟**。免登录只能拿到 SSR 静态快照，页面数据大约半小时滚动一次；实时流需要登录态 + 签名接口。
- **彭博需要代理**。`feeds.bloomberg.com` 在国内直连不可达，且它 301 跳到 `www.bloomberg.com/feeds/...`，必须跟随跳转。
- **华尔街日报中文站不可用**。Cloudflare 反爬返回 401；它的 RSS 也已停更（最后更新在 2026 年 1 月）。
- **SQLite 单写**，适合单机自用。多实例部署需要换 PostgreSQL 并去掉单 worker 约束。
- **必须单 worker 运行**。多 worker 会让每个进程各起一套采集协程，重复请求源站且状态分裂。

## 说明

采集频率、退避、并发都做了限制（每个源独立协程、间隔有下限、失败指数退避），但使用时仍请遵守各数据源的服务条款，不要用于商业转售。

## 许可证

[MIT](LICENSE)
