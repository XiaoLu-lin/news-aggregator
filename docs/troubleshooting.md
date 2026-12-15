# 本地开发排障

## 前端依赖与锁文件不一致

在 `frontend/` 检查 `pnpm --version` 与 `package.json` 的 `packageManager`，再检查项目和用户级 pnpm 配置。
如果只更新了锁文件，先核对依赖声明是否已正确写入。确认变更后运行 `pnpm install`，检查清单和锁文件差异。
用 `pnpm install --frozen-lockfile` 验证两者一致。不要为绕过错误混用 npm 或删除锁文件。

## Vite 提示 504 Outdated Optimize Dep

先确认浏览器访问的是本项目当前的 Vite 端口。停止该开发服务器，在 `frontend/` 使用 `pnpm dev --force` 重新预构建依赖，再刷新页面。

## 后端重启时等待 SSE 连接关闭

先关闭订阅快讯的浏览器标签页，再停止对应的后端进程。开发时使用单 worker，避免启用自动重载。
重启前确认原服务已退出，避免重复采集。具体命令见 [README](../README.md#本地开发)。
