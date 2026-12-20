# DC9 环境与发布门禁

## 项目背景

本项目当前已经迁移到 New API。功能开发、合并和发布都以 `mainline` 为唯一主线，React 前端和 Go 后端来自同一条主线提交。历史 Sub2API、旧 Vue 页面和临时 worktree 只能用于比对或回滚参考，不能直接作为生产发布入口。

## DC9 运行环境

- 生产系统是 Linux x86_64，运行在 Docker 容器中。
- 当前生产槽位由 `/opt/realyu-dc9-production/active-program.json` 指向，发布时必须使用不可变的 `mainline` 提交目录。
- 公网入口是 [api.realyu.fun](https://api.realyu.fun/) 和 [iplk.realyu.fun](https://iplk.realyu.fun/)。
- `/api/status` 是最低健康检查。API 容器和网关容器必须保持运行，网关日志不能出现 502 或上游连接失败。

## 后端构建硬门禁

DC9 是 Linux 环境，绝对不能把 Windows 构建发布到 Linux。

```powershell
$env:GOOS = "linux"
$env:GOARCH = "amd64"
$env:CGO_ENABLED = "0"
go build -o .\work\new-api-linux-amd64 .
```

构建后必须确认产物是 Linux ELF amd64，并在目标容器启动后再次检查日志。`.exe`、Windows PE 或未指定目标平台的后端产物都不能发布。前端静态资源可以在 Windows 构建，但这不适用于 Go 后端二进制。

## 发布前后检查

1. 在 `mainline` 上形成可回滚提交，记录完整提交哈希。
2. 运行受影响的 Go 测试和前端构建。
3. 检查后端产物目标平台、架构和 SHA-256。
4. 部署到独立目录，启动 Linux 容器，确认 `docker ps` 和容器日志正常。
5. 从公网访问两个入口的 `/api/status`，确认返回 200。
6. 发现 `exec format error`、API 容器退出、网关 502 或健康检查失败时，立即停止切换并回滚上一个已核验版本。

2026-12-20 曾因错误发布 Windows 后端构建导致 DC9 短暂 502。该事故已恢复，Linux 目标构建和产物类型检查现在是阻塞性发布门禁。
