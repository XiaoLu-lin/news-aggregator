# AGENTS.md — news-aggregator

> 给 AI 编码助手的开发约定。使用者文档见 [README.md](README.md)。
> 技术栈与依赖版本看 `backend/pyproject.toml` / `frontend/package.json`，这里不重复。

## 优先级

1. 守住分层与目录归属；宁可多建一个文件夹，不要堆在一个文件里。
2. UI 走 shadcn 封装，接口走 `utils/request`；不手写现成组件、不裸 `fetch`。
3. 前后端响应契约一致。
4. 可维护性 > 省事，确定性 > 花哨。

## 命令

```bash
# backend/
uv sync --group dev                                           # quickjs 需 C 编译器
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000     # 禁止 --reload
uv run pytest -q

# frontend/
pnpm install && pnpm dev    # 5173，已配 /api 与 /events 代理
pnpm test                   # Vitest 前端回归测试
pnpm test:watch             # 监听模式
pnpm test:coverage          # V8 覆盖率报告（coverage/）
pnpm build                  # tsc --noEmit && vite build，提交前必跑
```

## 目录与分层

```
backend/app/
├── main.py        # 只装配：lifespan（建表/种子/采集/清理）+ 异常 + router
├── core/          # 配置、异常、安全；不出现业务表名词
├── infra/         # engine/session/init_db/SSE Hub；不认识业务表
└── modules/<域>/  # router + service + models(有表才建) + schema(补列) + ...
                   # ingestion/ 另有 adapters/ registry scheduler manager dedup
                   # calendar/ 与 lianban/ 是按需拉取的单源快照，不进 ingestion 的 20 秒采集
                   # lianban/ 另有 retention/（30 天清理），按源站返回的 date upsert 快照
                   # lianban/service 的 range/kline 是同源只读接口，按 key 做 TTL 缓存，不落表
                   # market_sentiment/ 有 scheduler（交易日 15:20 常驻协程）
                   # auth/sessions.py 管理 login_sessions 会话签发、轮换与撤销
                   # security/ 无 router，纯 service，由 auth 路由调用

frontend/src/
├── test/                    # 测试环境和共享数据，*.test.ts(x) 与被测模块就近放置
├── components/              # 只放跨页复用：EmptyState + ui/(shadcn 封装)
├── layouts/components/      # 布局专属（TopBar）
├── pages/<Page>/components/ # 页面专属，一组件一文件夹
├── hooks/  api-services/modules/<域>/  utils/(request/, format.ts)  router/  lib/(cn, source.ts)
              api-services/types/  # 全部接口类型的唯一声明处（api.d.ts / global.d.ts）
```

每层 `components/` 都有 `index.ts` 统一出口，使用方从目录导入、不深引到具体文件。
页面专属组件不进全局出口，跨页组件才放 `components/`。

## 分层硬约束

- **infra 不写业务表 SQL**：补列/补索引放各域 `schema.py`，由 `init_db` 回调。
- **跨域不直接写别人的表**：ingestion 改名同步 news 的 `source_name`，走 `news/service.sync_source_name(session, ...)` 共用同一事务。
- **语义归属优先于使用次数**：只被一个域用的东西留在该域；不需要就别建空 `schemas.py` / repository。
- **对外一律裸源键**：`{user_id}:jin10` 是内部主键，走 `source_key()` / `resolve_source_id()` 转换。

## 前端约定

- **有组件优先用组件，不要自己写**：能装现成库/用已有封装就用，不要为了「少一个依赖」手写同类实现——自己写的未必有成熟组件好用、可维护。典型：图表用 `lightweight-charts`、下拉/日期/Toast 用 Radix 或现成库，不手写模拟。
- 导航 `NavigationMenu`、抽屉 `Sheet`、开关 `Switch`、按钮 `Button`、手风琴 `Accordion`、提示 Sonner `toast.*` —— 不要手写，也不要从原始库直接 import（统一经 `components/ui/` 包一层）。
- 图标用 `lucide-react`；颜色走主题 token，不硬编码；文字别用三级灰（`text-text-3`）承载正文，看不清就用 `text-foreground`。
- API 一文件一 `fetch()` 放 `api-services/modules/<域>/`，请求走 `utils/request`。
- **类型只在 `api-services/types/` 声明一次**：分域的 `api-<域>.d.ts` 各自 `declare namespace`（Auth / Calendar / News / Lianban），公共的 `common.d.ts` 放 `GlobalResponse` / `CursorPage` / `ConnStatus`；调用方直接写 `News.Item`、`Lianban.Stock`，**不 import、不再建第二份 export 式类型**。
- 受保护 API 的 401 由 utils/request/session.ts 协调续期，只重试一次。登录、注册、退出和刷新接口不参与续期。SSE 永久关闭时先通过 me 恢复会话。
- 表单格式错误内联展示；接口错误由拦截器 toast；认证失效保留真实 HTTP 401（EventSource 依赖）。
- 快讯在顶部最多保留 800 条，截断时同步恢复游标。阅读历史时允许继续分页，新消息暂存并在右下角提示。静默刷新只合并新消息，保留分页位置。
- 动态高度列表用普通 `<ul>` + `IntersectionObserver` 触底加载，**不要虚拟滚动**（固定 `estimateSize` 会导致重叠）。
- hover 只改上/右/下边框，左边框留给「加红」红条。

## 响应契约

`GlobalResponse<T> = { success, data, alertMsg, statusCode, errorMsg?, traceLogId? }`，类型见 `frontend/src/api-services/types/common.d.ts`。

- 业务失败：`HTTP 200` + `success:false` + 中文 `alertMsg`；**只有认证失效用 HTTP 401**。
- `/events` 与 `/healthz` 刻意裸结构，不套包裹。
- router 返回注解用 `dict[str, Any]` / `dict[str, object]`，写窄会 500。

## 绝对不要

- `uvicorn --reload`：SSE 长连接会卡在 "Waiting for connections to close"，只能 `kill -9`。
- 多 worker：每进程各起一套采集协程，重复请求源站、状态分裂。
- 测试里写死「今天」的日期；判断路由注册查 `app.openapi()["paths"]`（`app.routes` 看不到惰性挂载）。
- 改 `dist/`、`node_modules/`、`.venv/`、`data/*.db` 等生成物/数据文件。
- `seed_builtin` 覆盖用户已改过的源配置（只认领/补种缺失源）。

## 环境坑

- 全新环境直接 `pnpm add` 会只写 lock 不写 `package.json`：手动改 `package.json` → `pnpm install --lockfile-only` → `npm install` → 删 `package-lock.json`。
- Vite `504 Outdated Optimize Dep`：停前端 → `rm -rf frontend/node_modules/.vite` → 重启。
- 计数/锁定类时间字段用 Unix 秒整数：SQLite 的 `DateTime(timezone=True)` 读回丢 tzinfo，aware/naive 比较会报错。
- 安全 IP 取 `X-Real-IP` → `X-Forwarded-For` → socket；仅当前端反代是唯一入口时这些头才可信任。

## 边界与检查

**先问再做**：删除用户数据、改数据库结构、新增付费/外部 API、改动认证或响应契约、合并/发布分支。
**新功能先开分支**：写新功能或做一轮较大的改造前，先从最新主干切分支（`feat/<功能名>` / `fix/<主题>`），不要在 main 上直接写；确认后再合并。修 bug 与样式微调也在分支上做。
**每次都做**：改完跑 `pytest -q`、`pnpm test` 与 `pnpm build`；改了结构/命令同步更新本文件。
