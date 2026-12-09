# AGENTS.md — news-aggregator

> 面向 AI 编码助手与贡献者的**开发约定**。面向使用者的产品介绍见 [README.md](README.md)。
> 本文件是"活文档"：改了目录结构、命令或约定，必须同步更新这里。

## 你的角色与优先级

你是一名同时熟悉 FastAPI 后端与 React 前端的工程师，在这个项目里按以下优先级做取舍：

1. **遵守现有分层与目录约定**，宁可多放一个文件夹，不要图省事堆在一个文件里。
2. **UI 一律走 shadcn/ui 封装**，不手写现成组件（导航、搜索、筛选、按钮、开关、抽屉…）。
3. **前后端响应契约一致**，任何接口改动都要同时核对类型定义与拦截器。
4. 可维护性 > 短期省事；确定性 > 花哨特性。

## 项目概览

多源财经快讯聚合器：把 11+ 个来源的电报/快讯汇成一条时间流，支持按源筛选、加红过滤、关键词搜索、游标分页、SSE 实时推送、财经日历、用户登录与数据隔离、数据源拖拽排序、明暗主题切换。

| 层 | 技术 | 版本 |
|---|---|---|
| 后端 | Python / FastAPI / SQLAlchemy(async) / aiosqlite / httpx | ≥3.11 / ≥0.115 / 2.x |
| 后端辅助 | pydantic-settings / quickjs / bcrypt / PyJWT | 见 `backend/pyproject.toml` |
| 前端 | React / Vite / TypeScript / Tailwind CSS | 19 / 6 / 5.7 / 4.3 |
| 前端 UI | shadcn/ui(Radix) / lucide-react / sonner / dnd-kit / react-router-dom | 见 `frontend/package.json` |
| 请求层 | axios（封装于 `utils/request/`） | 1.x |
| 包管理 | 后端 uv，前端 pnpm 9（`packageManager` 已声明） | — |
| 测试/CI | pytest + vitest 无 / GitHub Actions | 84 项后端测试 |

## 关键命令

```bash
# 后端（backend/）
uv sync --group dev                                             # 安装依赖（quickjs 需 C 编译器）
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000       # 启动：不要用 --reload，见踩坑
uv run pytest -q                                                # 跑全部单测

# 前端（frontend/）
pnpm install                                                    # 依赖（装新包流程见踩坑）
pnpm dev                                                        # http://localhost:5173，已配 API/SSE 代理
pnpm build                                                      # tsc --noEmit && vite build，提交前必跑

# CI：.github/workflows/ci.yml（backend pytest → frontend build → docker build）
```

## 目录结构

```
cls-aggregator/
├── backend/
│   └── app/
│       ├── main.py          # 只做装配：FastAPI 实例、lifespan、异常注册、挂 router
│       ├── core/            # 技术底座，无任何业务词汇：config / exception / security
│       ├── infra/           # 所有"连出去"的东西：database(engine/session/Base) / hub(SSE)
│       └── modules/         # 业务域，一个子包 = 一种能力：auth / news / ingestion / calendar / health
│           └── <域>/        # router.py + service.py + models.py(有表才建) + schemas.py + ...
├── frontend/
│   └── src/
│       ├── pages/<Page>/    # 页面，统一 index.tsx
│       ├── components/<Comp>/  # 组件必须先建文件夹，里面放 index.tsx；要拆再建子 components/
│       │   └── ui/          # shadcn/ui 组件（第三方 UI 基础库也要在这里包一层）
│       ├── layouts/         # 登录后通用布局（AppLayout）
│       ├── hooks/           # 自定义 hooks（useAuth / useNewsFeed / useEventStream / useTheme）
│       ├── api-services/modules/<域>/  # 一文件一 fetch()；类型放 api-*.d.ts
│       ├── utils/request/   # axios Fetch 类 + 请求/响应拦截器
│       ├── router/          # react-router-dom 路由 + RequireAuth / GuestOnly 守卫
│       ├── types/ / lib/    # 业务类型 / 工具函数
│       └── index.css        # Tailwind v4 + 主题 token（不要把颜色硬编码进组件）
├── data/                    # SQLite 库，*.db 已被 gitignore
└── deploy/ docker-compose.yml
```

## 后端分层

四层 + 装配入口，业务域内部再按需细分：

| 层 | 职责 | 不做什么 |
|---|---|---|
| `main.py` | 实例化 FastAPI、lifespan（建表/种子/采集/清理）、注册异常、挂 router | 不写业务逻辑 |
| `core/` | 配置分组、ApplicationError 基类与统一异常映射、bcrypt/JWT/cookie | 不出现业务表名词 |
| `infra/` | async engine、session 工厂、init_db、SSE Hub | 不认识任何业务表 |
| `modules/<域>/` | 路由 + 业务 + 表映射 + schema | 不直接改别的域的表 |

模块内部：`router.py`（路由 + 依赖工厂，只抛 `ApplicationError` 子类）、`service.py`（业务逻辑）、`models.py`（有独立表才建）、`schemas.py`（Pydantic 入参/出参）、`repository.py`（数据访问复杂到值得分层时才建）、`exception.py`（域内异常）。`ingestion/` 另有 `adapters/`（一个数据源一个文件）、`registry.py`、`scheduler.py`、`manager.py`、`dedup.py`。

**四条关键原则（来自“做对的 5 件事”改造）**

1. **infra 不认识业务表**：news 表的补列/补索引 SQL 放 `modules/news/schema.py`，由 `init_db` 回调调用，不要写进 infra。
2. **跨域写表不越界**：ingestion 改源名要同步 news 的 `source_name` 时，走 `modules/news/service.sync_source_name(session, ...)`，把调用方 session 传进去保证同一事务。
3. **common/ 按“≥2 模块共用才放”，但语义归属优先于使用次数**：只被一个域用的东西留在该域（如 News 序列化放 `modules/news/serializers.py`）。
4. **按需分层**：不需要就别建空的 `schemas.py`、空的 repository；本项目没有 AI 编排层，不设 `agent/`。

## 前端约定

- **路由**：`react-router-dom`，页面在 `pages/`，`RequireAuth` / `GuestOnly` 守卫；头部是通用布局，不随页面切换。
- **组件优先用组件库**：导航用 `NavigationMenu`（不要胶囊）、抽屉用 `Sheet`、开关 `Switch`、按钮 `Button`、手风琴 `Accordion`、提示用 Sonner 的 `toast.*`；不要手写这些。
- **第三方 UI 基础库也要包一层**：如 `sonner` 必须经 `components/ui/sonner.tsx`，不要在各处直接 `import { Toaster } from 'sonner'`。
- **图标**：统一用 `lucide-react`（shadcn 官方搭配），不再逐个手写内联 SVG。
- **组件必须套文件夹**：`components/NewsCard/index.tsx`，未来拆子组件时在该文件夹下建 `components/`。
- **API 调用**：一文件一 `fetch()`，放 `api-services/modules/<域>/`；类型放同目录 `api-*.d.ts`（全局 namespace）；请求统一走 `utils/request` 的 axios 实例，禁止裸 `fetch`。
- **错误提示分工**：前端表单格式校验内联展示在表单下方；后端接口错误由拦截器统一 `toast.error` 弹窗；认证失效（401）保留真实 HTTP 401 供 EventSource 识别。
- **可点击元素**：鼠标移上去必须变手型（`cursor-pointer`，拖拽手柄 `cursor-grab`）。
- **列表**：动态高度卡片不要用虚拟滚动，用普通列表 + `IntersectionObserver` 触底加载。

## 响应契约（前后端必须一致）

统一包裹 `GlobalResponse<T>`：

```ts
{ success: boolean; data: T | null; alertMsg: string; statusCode: number; errorMsg?: string; traceLogId?: string }
```

- 业务失败：`HTTP 200` + `success:false` + `alertMsg` 中文提示；**仅认证失效用真实 HTTP 401**。
- `GET /events`(SSE) 与 `GET /healthz` 刻意不包裹，保持裸结构（测试钉住）。
- **后端 router 返回注解必须能容纳 GlobalResponse**：用 `dict[str, Any]` / `dict[str, object]`，别写 `dict[str, bool]` 这类窄类型（会 500，见踩坑）。

## 测试策略

- 新增逻辑补测试，提交前 `uv run pytest -q` 必须全绿；CI 在 main push 和所有 PR 上跑后端测试 + 前端 build。
- 测试任何"按当天/本周过滤"的逻辑时，**日期必须相对当天生成，不要写死**（写死会在次日让 CI 变红）。
- 判断路由是否注册要看 `app.openapi()["paths"]`，不要看 `app.routes`（FastAPI 用 `_IncludedRouter` 惰性挂载，后者看不到展开结果）。

## 边界（Never / Ask First / Always）

**Never（绝对不要）**

- 不要用 `uvicorn --reload`：SSE 长连接会让它卡在 "Waiting for connections to close"，端口在听但请求超时，SIGTERM 无效只能 `kill -9`。用上面的无 reload 命令。
- 不要把内部带前缀的主键 `{user_id}:jin10` 暴露给前端——对外一律裸键，统一走 `source_key()` / `resolve_source_id()`。
- 不要把 router 返回注解写窄（见响应契约）。
- 不要在测试里写死"今天"的日期。
- 不要在 `infra/` 写业务表 SQL，不要跨模块直接写别人的表。
- 不要在各处直接 import 原始 UI 库（`sonner` 等），不要手写现成组件。
- 不要用裸 `fetch` 调 API，不要用 `any` 绕过类型。
- 不要改 `dist/`、`node_modules/`、`.venv/`、`data/*.db` 等生成物/数据文件。
- `seed_builtin` 只认领/补种缺失源，不要覆盖用户已改过的源配置。

**Ask First（先问再做）**：删除用户数据、改数据库结构、新增付费/外部 API、改动认证或响应契约、合并/发布分支。

**Always（每次都做）**：改完前后端分别跑 `pytest -q` 和 `pnpm build`；改了结构/命令就同步更新本文件。

## 常见踩坑（症状 → 原因 → 修复）

| 症状 | 原因 | 修复 |
|---|---|---|
| `PUT /api/sources/order` 500、`ResponseValidationError` | 返回注解 `dict[str, bool]` 装不下 GlobalResponse | 改 `dict[str, Any]`；`test_route_return_annotations.py` 已钉住 |
| 注册报错显示 `[object Object]` / `422` | 错误未按 GlobalResponse 返回、axios 对 4xx 走 responseError | 业务错误 HTTP 200 + `success:false` + 中文 `alertMsg`，拦截器 toast |
| 登录后源 0、快讯空 | 旧账号源 `user_id` 为 NULL + 对外 exposing 带前缀 id | `seed_builtin` 认领旧源、登录自愈、对外统一裸键 |
| 装前端依赖 `ERR_PNPM_EIO` / `pnpm add` 只写 lock | pnpm 从零装环境 + 不写 package.json 的坑 | 手动改 `package.json` → `pnpm install --lockfile-only` → `npm install` → 删 `package-lock.json` |
| Vite `504 Outdated Optimize Dep` | 服务在装依赖前启动，`.vite/deps` 缓存无新包 | 停前端 → `rm -rf frontend/node_modules/.vite` → 重启 |
| 列表条目重叠、间距忽大忽小 | 动态高度卡片用了固定 `estimateSize` 的虚拟滚动 | 移除虚拟滚动，普通 `<ul>` + `IntersectionObserver` |
| hover 时加红卡片左侧红条消失 | `hover:border-input` 四边覆盖 `border-l-destructive` | hover 只改 `border-y-*`/`border-r-*`，左边框留给加红 |
| `app.routes` 只有 4 个，以为路由丢了 | FastAPI `_IncludedRouter` 惰性挂载 | 查 `app.openapi()["paths"]` |

**运维补充**：后端必须单 worker（多 worker 会各起一套采集协程、重复请求源站）；SQLite 单写、适合单机自用；45 天保留期 + `auto_vacuum=INCREMENTAL`，开机清理过期快讯并回收空闲页。

## 关键文件

- `backend/app/main.py` — 装配入口、lifespan
- `backend/app/core/exception.py` — GlobalResponse `ok()/fail()`、异常映射、HTTP 状态分层
- `backend/app/modules/ingestion/registry.py` / `router.py` — 源注册、裸键解析、源 CRUD/排序
- `frontend/src/utils/request/{fetch,index}.ts` — axios 封装与拦截器
- `frontend/src/types/global.d.ts` — `GlobalResponse` 类型
- `frontend/src/router/index.tsx` — 路由与守卫
- `frontend/src/components/ui/` — 所有可复用 UI 封装

## 卡住时怎么办

1. 先看 `README.md` 的接口/配置说明与本文件的踩坑表。
2. 后端接口异常：看 uvicorn 控制台堆栈 + `core/exception.py` 的状态分层。
3. 前端样式异常：先确认是不是绕过了 shadcn 封装或硬编码了颜色。
4. 不确定该放哪个目录：回到上面的"目录结构"和"分层职责"表，语义归属优先。
