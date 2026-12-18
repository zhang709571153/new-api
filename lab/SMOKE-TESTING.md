# Realyu 发布验收与冒烟测试

## 2026-09-24 实测结论

本轮验证对象是已发布的 `realyu-provider-v2-20260924`，程序 SHA256 为 `85beaa9832f8f888219ef7ee959844ef6e6fff73f0bf240c08903a59ce3cb155`。上游基线为 New API / QuantumNous 的 `v1.0.0-rc.40`（候选发布版）。本轮只增加测试、修正过时测试断言及格式，没有修改或重启生产应用。

| 验证层 | 实际结果 | 关键覆盖 |
| --- | --- | --- |
| 公网端到端 | 58/58 | 注册、个人单 Key、重复查看、退出再登录、团队权限、成员限额、停用/恢复、重置 Key、安装包、真实 Codex 生图与改图、精确账本核对 |
| 隔离故障验收 | 21/21 | 发布程序 + 图片桥 + 本地假上游；同成员并发 429、同池其他成员可用、上游 500/断连退款、失败不伪装成功、图片参数边界、两次重启后密钥与账本保持 |
| 开放模型 | 2/2 | Sol / Astra 真实 Responses SSE 完成，计费倍率分别 3 / 6，账本一致 |
| 前端全量 | 2119/2119 | 全量 Vitest；类型检查通过；最终修改的两个文件 10/10、lint、格式检查通过 |
| 安装与图片桥 | 14/14 | 安装器、图片 helper、图片桥；包括截断响应、图片失败和无效数量 |
| Go 定向回归 | 3 个包通过 | 工作台/团队权限、额度与缓存、并发、来源校验、WebSocket 首次上游拒绝退款 |
| 公网浏览器 | 通过 | 首页精简导航、注册表单、管理员登录、美元工作台、Key 刷新后再次查看同值、供应商成员账单、退出后正确返回登录页且无过期误报 |

机器汇总：[e2e-20260924-summary.json](results/e2e-20260924-summary.json)。原始公网报告：[public-e2e.json](results/e2ec81884f7/public-e2e.json)；最终故障报告：[faults-2ebf761a.json](results/faults-2ebf761a.json)；模型报告：[models.json](results/e2ec81884f7/models.json)。

真实图片使用公开安装包、独立的 Codex 配置目录和同一成员 Key，经公网域名调用现有供给账号。生成及编辑各一次，均为 `gpt-image-2`、1536×1024、高质量；客户端未配置代理。人工检查确认小猫与比熊经营赛博朋克烧烤店，编辑后围裙分别变为绿色和橙色，主体与构图保留。

- [生成图片](results/e2ec81884f7/generation.png) / [编辑图片](results/e2ec81884f7/edit.png)
- 图片和 Codex 文字调度共 **$0.499024**；两个模型检查共 **$0.000396**；合计 **$0.499420**。
- 所有者钱包扣减 = 成员 Key 消费 = 对应消费日志之和；成员个人钱包未扣费。图片各记账一次。
- 验收仅使用新增的三个 `e2ec81884f7_*` 账号；收尾均已停用，账单保留可追溯。既有用户、团队及供给渠道未因测试而修改。

## 下次发布怎么运行

从仓库根目录运行，Python 3.11+；前端使用 Bun。下面的路径参数必须指向本次候选程序和本机已有私有配置，不能把凭据粘到命令行或报告中。

### 1. 发布前的本地检查

```powershell
# 真实候选程序 + 独立 SQLite + 图片桥 + 本地假上游，不产生模型费用。
python lab/verify_provider_faults.py --binary '<candidate-new-api.exe>'

Push-Location lab
python -m unittest test_setup_client test_realyu_images test_image_bridge -q
Pop-Location

$env:GOWORK = 'off'
go test ./controller -run '^(TestWorkspaceProviderFlow|TestTeamMVP|TestResponsesWebSocketInitialUpstreamRejectionRefundsReservation)$' -count=1
go test ./model -run '^(Test.*Quota.*|TestTokenCacheInitPreservesLiveQuotaAndFenceBlocksStaleSnapshot)$' -count=1
go test ./middleware -run '^(TestUserConcurrency.*|TestSessionCookieOriginGuard.*)$' -count=1

Push-Location web
bun run test
bun run typecheck
bun run lint
bun run format:check
Pop-Location
```

故障套件只绑定回环 20500 / 20501 / 20580；任何端口被占用即退出，不复用或终止既有进程。使用新建的 `.lab/faults-*` SQLite，排除继承的主库、日志库及 Redis 连接配置；只停止自己启动的子进程。

前端全局 lint 本轮为 **182 errors / 66 warnings**，与官方 rc.40 逐条比较无新增诊断，详见 [基线比较](results/e2e-lint-baseline.json)。因此全局 lint 不是通过状态；当前采用“修改文件零错误、全局不新增已知基线错误”的门槛。不能仅忽略非零退出码：必须留存同一工具配置下的诊断差异。Windows 上可直接使用 `web/node_modules/.bin/oxlint.exe` 和 `oxfmt.exe` 检查修改文件。本轮通用格式包装脚本因找不到 PATH 中的 oxfmt 退出，随后以项目配置运行原生 oxfmt，两个修改文件检查通过。

如果修改数据库/ORM/迁移逻辑，还必须重跑项目要求的真实 SQLite / MySQL / PostgreSQL 功能和迁移矩阵。已有验证记录为 [provider-final-database-matrix.json](results/provider-final-database-matrix.json)；本轮没有数据库逻辑改动，未重复宣称三库重新验收。

### 2. 发布后的公网检查

```powershell
# 管理流程；会创建三个唯一验收账号并充值少量测试额度，finally 停用。
python lab/verify_provider_release.py --public-acceptance --admin-config '<release>/.lab/credentials.json'

# 需要图片验收时，用下面这条替代上一条；不要两条都运行。
# 会实际消费：一次生图、一次改图及 Codex 文字调度，不自动重试。
python lab/verify_provider_release.py --public-acceptance --images --admin-config '<release>/.lab/credentials.json'

# 复用本次输出对应的、已停用的专用账号，再验 Sol/Astra 各一次。
python lab/verify_provider_models.py --accounts '.lab/<e2e-run-id>/accounts.json' --admin-config '<release>/.lab/credentials.json'
```

公网目的地固定为 `https://api.realyu.fun`，使用系统 TLS 校验、拒绝重定向、不开客户端代理。`--admin-config` 的父目录必须包含该实例的 `new-api.db`，只读查询专用验收 Key 的账本。不适用于远程数据库部署；这时应先适配验收器，不能省略核账。

图片测试读取公开安装文件并与源文件逐字节核对，在 `.lab/<run>/codex` 安装独立配置，使用实际 Codex CLI。只在这个测试配置里预先允许两项图片工具；不改用户桌面配置、登录凭据或全局审批策略。测试后的账号凭据和原始 Codex 输出留在 Git 忽略的 `.lab/`，仓库报告只写白名单字段。

图像用例要求：工具成功、实际有效图片文件、尺寸正确、编辑使用前一张生成图、生成与编辑图片不同、各记账一次、钱包/Key/日志精确一致；还需要人工查看主题和编辑效果。HTTP 200 或工具返回文字不能单独作为成功依据。

每个脚本失败返回非零，报告保留失败阶段；清理失败也不能判定通过。图像测试成员额度限制为 $1.50，模型补验另检查新增消费不超过 $0.05；这些检查不是上游最终费用的绝对承诺。禁止为了得到通过结果而反复重跑付费请求，应先定位失败原因。

最后使用浏览器检查首页 → 注册入口 → 登录 → 美元/Key → 刷新后查看同一 Key → 团队及供应商用量 → 退出。截图、控制台及报告不得暴露完整 Key、密码或邀请凭据。

## 本轮修正及边界

全量前端测试发现旧 Profile 测试仍期待已经移除的偏好保存按钮，已按当前简化页面改为验证修改密码及安全入口，并保留不加载高级安全接口的断言。另一处测试补充了 lint 要求的条件花括号；未修改生产功能。

故障验收器前两次失败报告仍保留：`faults-48ef0ea8.json` 在前一成功请求的异步统计尚未写完时拍摄基线；`faults-8d16ef8a.json` 在结算释放并发槽前立即发下一请求。最终改为等待精确账本完成后取基线，并在服务声明的 5 秒 Retry-After 范围内验证释放；没有放宽金额一致性要求，也没有修改被测程序。首次通过的记录为 `faults-9402373e.json`；补充隔离日志数据库环境变量后再次通过为 `faults-2ebf761a.json`。

这些结果证明本轮覆盖的流程通过，不能保证长期永不故障。未覆盖 24 小时耐久/大规模负载、macOS/Linux 实机 Codex、所有历史数据库最低版本或上游账号长期可用性。图片是安装器配置的兼容工具调用，不能据此声称 API Key 模式具备 ChatGPT 登录模式的完全相同原生工具实现。没有宣称全量 Go 测试和全局 lint 通过。

本报告补充并更新 [此前发布记录](RELEASE-PROVIDER-20260924.md) 的验证状态：此前记录的公网浏览器超时和未完成公网模型验收，在用户此次明确要求完整 E2E 后已完成；原始历史记录保留。
