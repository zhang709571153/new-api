# Realyu 简化工作台发布记录 — 2026-09-24

最新验证状态见 [完整 E2E 与冒烟测试](SMOKE-TESTING.md)：同日后续已完成公网 58 项、故障恢复 21 项、真实 Codex 生图/改图和浏览器验收。下文保留最初发布时的历史验证范围。

## 发布状态

- 公网：<https://api.realyu.fun/sign-in>。
- 功能提交：`2bc6a0e3`；安装器公网兼容修复：`f0acb74d`。
- 上游基线是官方 New API `v1.0.0-rc.40`，属于 release candidate，不称为官方稳定版。
- 运行目录：`C:\srv\realyu-newapi-releases\20260924-provider-2bc6a0e3`。
- 最终程序：`.lab/new-api-provider-release-r2.exe`。
- SHA256：`85beaa9832f8f888219ef7ee959844ef6e6fff73f0bf240c08903a59ce3cb155`。
- 服务版本：`realyu-provider-v2-20260924`；后端、图片桥分别只监听回环 18300 / 18301。
- `RealYu-NewAPI-Lab` 保留登录启动及五分钟看护。发布后再次启动任务结果为 0，复用既有认证同步、隧道和服务进程。

## 用户行为

个人首页显示美元余额、已用金额和一把 API Key。Key 默认遮罩，可随时查看、复制；退出再登录仍为同一把 Key，只有主动重置才使旧 Key 失效。恢复注册，简化公共导航和个人菜单，供应商管理保留独立入口。管理员用户名为 `chunhei`，密码为用户指定值，不记录在仓库。

用户可以选择个人使用，也可以创建团队、邀请已注册用户加入、分配剩余额度、查看成员消费和停用成员。团队共用所有者原生钱包，成员原生 Token 限额提供扣费和停用保障；不新增另一套账本。成员只看到自己的额度和用量。现有用户、余额、密钥和日志均保留。

Codex 首次仍须一次接入设置：安装包配置地址、API Key 登录、模型目录及图片兼容工具。需要 Codex 0.155+ 和 Python 3.11+，脚本不自动安装前置软件。对话中可生成、编辑图片，无需切换 Image 模型；图片功能通过自动配置的兼容工具提供，不声称与 ChatGPT 登录的原生工具完全相同。首次调用可能需要用户允许。

## 生产数据和供给

本轮从停机后的真实生产数据库做 SQLite 在线备份后迁移，没有使用隔离验收库覆盖生产。迁移前 5 个用户、4 把 Key、52 条日志的原有字段全部保留，完整性检查通过，未复制任何测试团队。证据：`results/provider-production-migration.json`。此后管理员验收产生正常审计记录，并为管理员创建一把可持久查看的个人 Key。

旧上游 OAuth 虽然 JWT 过期时间尚未到达，但真实请求返回已撤销 401。按照用户使用当前账号的授权，先在隔离环境验证当前桌面账号，再在生产新增通道 2；原通道 1 停用保留。认证同步仅复制选定账号的 access token 和账号标识，不复制 refresh token，不修改桌面登录文件。未来桌面切换到其他账号时仍拒绝自动改变选定池。

生产启用 Secure / HttpOnly / SameSite=Strict 的 refresh cookie，可信来源限定为公网 HTTPS 地址。公开安装包请求使用明确的安装器 User-Agent；未关闭 Cloudflare 防护。底层额度仍为 500000 原始单位 / USD，不重写历史余额。

## 验证证据与范围

- 前端 39 项测试、类型检查、lint、格式和生产构建通过。五条回归覆盖退出登录后的查询停止。
- 安装器和图片 helper 共 9 项测试通过，PowerShell / shell 语法通过；Windows Codex 0.155 真实独立配置验证通过。macOS / Linux 尚未进行原机 E2E。
- 隔离网关真实 HTTP 权限、限额、Key 持久性与重置等 18 项通过：`results/provider-workspace-verification.json`。
- SQLite 3.50.4 / MySQL 8.4.11 / PostgreSQL 18.6，三库功能测试及新库、rc.40 升级共 6 种迁移场景通过：`results/provider-final-database-matrix.json`。没有测试数据库声明的最低历史版本。
- 三库验收后的后端代码未变；最终程序只增加前端退出查询守卫和安装脚本公网兼容修复。
- 浏览器隔离环境验证过管理员登录、注册表单、美元显示、Key 刷新后重复查看、供应商团队成员行，以及桌面和窄屏布局：`results/provider-ui-verification.json`。
- **发布后公网 18 项检查通过**：登录、刷新、退出、错误来源拒绝、Secure cookie、注册、USD、Key 退出再登录后同值、供应商接口，以及 5 个安装文件和源文件逐字节一致。证据：`results/provider-public-smoke.json`。首次检查误将预期 SameSite 写成 Lax，检查脚本修正为项目实际的 Strict 后通过；生产安全配置未因此变更。
- 发布后浏览器自动化读取页面持续超时，无法重新完成视觉和点击验收；公网 HTTP 和认证接口正常。临时视口覆盖已恢复。

真实图片验收使用隔离实例连接真实上游，同一成员 Key 在 Codex 对话中各生成、编辑一次 1536×1024 图片：赛博朋克烧烤店的小猫咪和比熊，以及改变围裙颜色的编辑版本。15 项检查通过，所有者钱包与成员 Key 的扣减、账单完全一致，成员个人钱包未动；含文字调度共 USD 0.630512。证据：`results/provider-codex-images-verification.json`，图片：`results/provider-codex-images-generation.png` / `results/provider-codex-images-edit.png`。首次旧账号 401 的零收费失败也已保留。

补充的一次发布后公网文字模型调用被自动安全审查拒绝，提示 `Potentially unintended activity`，未重试或换路径调用。不能将前述隔离环境真实图片验收写成最终版本发布后的公网图片验收。本轮公网检查未产生模型费用。

未宣称全量 Go 测试通过：上游 rc.40 在 Windows 上已有审计清理、时间戳碰撞和 HTTP/2 socket 相关失败；此次针对变更的后端测试和 vet 已通过，详见 `PROVIDER-WORKSPACE.md`。

## 回退与后续

本次 r2 更新保留前一程序及 `.lab/backups/before-r2-*` 下的私有配置、数据库备份。若只回退安装器修复，可在停止新请求并确认无进行中生成任务后，恢复同目录前一程序文件名并重启服务；保留当前数据库及新增消费记录。跨版本数据库回退需另行评估，不能把旧快照直接覆盖到仍在使用的生产数据。

正式员工名单、初始额度和新增账号池仍是用户暂缓的 TODO。当前提供最小团队创建、邀请、额度和停用流程；多角色、团队转让和成员迁移留待明确需求后再做。
