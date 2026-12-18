# RealYu New API 独立实验

> 本目录现在位于官方 rc.40 隔离迁移候选中。最新范围、基线选型与验证结论以 [发布迁移验收](RELEASE-MIGRATION.md) 为准；以下是旧实验历史记录，不是候选部署指令。生产尚未切换。

2026-09-23 已在此实验上增加团队 API Key 最小验证，管理员前端实际入口为 <https://api.realyu.fun/sign-in>。当前配置、个人额度、Codex API Key 接入、图片生成/编辑回归及待办请以 [团队试点说明](TEAM-PILOT.md) 为准；以下保留原实验记录。

本项目验证：当前桌面 Codex 账号 → New API 渠道 → 独立 OpenClaw，对话和图片共用一个下游 Key、用户余额和消费记录。

实验入口：<https://api.realyu.fun>。这是经用户明确同意临时切入的独立实验数据库，旧站数据没有迁移、覆盖或删除。

## 目录和版本

- 项目：`C:\srv\realyu-newapi-lab`，分支 `codex/openclaw-subscription-lab`。
- 来源：<https://github.com/zhang709571153/new-api>，`realyu` 分支，基线 `721ad319d945af010907d1c5c024adec0d8b70e0`。
- 已获取上游 `QuantumNous/new-api` 的 main，检查时为 `996adffe5165bd5e311e33a03a86b8aede1fe376`。
- 上游前端目录和后端 relaykit 模块已有较大重构；本次没有整分支 rebase，也没有改写或推送远端历史。
- 实际服务由此目录源码编译，不是之前调研用的上游 release 二进制。
- OpenClaw CLI 复用已安装的 `2026.7.1-2`，仅执行；配置、状态、会话、媒体、工作目录和 Codex home 均在本项目 `.lab/openclaw`。

## 链路

```text
独立 OpenClaw（同一 New API Key）
  → https://api.realyu.fun/v1
  → 独立 Cloudflare Tunnel realyu-newapi-lab
  → 127.0.0.1:18301 图片兼容代理
  → 127.0.0.1:18300 New API
  → Codex 渠道 1 → 当前账号的订阅 Responses 接口
```

对话走 `/v1/responses`。图片生成和编辑分别接收 `/v1/images/generations`、`/v1/images/edits`，转换为携带 `image_generation` 工具的 Responses 请求。代理不持有上游 OAuth；每个请求携带调用者原始 New API Key，让 New API 统一认证、扣量和记日志。图片工具模型为 `gpt-image-2`，父 Responses 模型为 `gpt-5.6-luna`，因此日志模型列显示后者。

代码增加三处后端适配：可配置 loopback 监听地址、Codex 的 system → developer 消息兼容、从 `response.output_item.done` 识别图片计费信息，避免最终 `output` 为空时漏记图片调用。

## 已验证

- 公网 OpenClaw agent 对话返回 `OPENCLAW-PUBLIC-NEWAPI-OK`，25,002 个父模型 Token。
- 公网 OpenClaw `infer image generate` 返回真实 PNG（698,393 字节）。
- OpenClaw agent 实际调用 `image_generate`，后台任务完成，智能体返回生成图片路径（749,252 字节）。
- 公网 OpenClaw `infer image edit` 把橙色圆形改成蓝色，返回 1,108,053 字节 PNG。首次上传时 Tunnel 连接中断，重试成功；代理已增加完整请求体检查。
- 管理员和普通测试用户均成功通过公网登录。
- 无效 Key 通过图片兼容层仍返回 HTTP 401。
- 消费日志按测试用户 `openclawlab` / Key `openclaw-lab` 归集；日志扣量总和与用户 `used_quota` 一致。
- 原 cc-connect / OpenClaw 的 9811、9821、18789 端口、进程保持不变；两个原站均返回 HTTP 200。

详细结果见 `results/verification.json`、`results/ledger.json`；PNG 文件同在 `results/`。这里只验证内部模型链路，没有向飞书、企业微信等外部收件人发送消息。

## 登录及接入

管理员用户名：`labadmin`。普通测试用户：`openclawlab`。

密码、下游 Key 及服务会话密钥只在 `.lab/credentials.json`。该文件与数据库均被 Git 忽略，不能上传或分享。旧站密码和余额不适用于本实验库。

OpenClaw 已配置 `https://api.realyu.fun/v1`，调用时由 `lab/openclaw.ps1` 注入测试 Key。示例：

```powershell
Set-Location C:\srv\realyu-newapi-lab
.\lab\openclaw.ps1 agent --local --agent lab --session-key agent:lab:manual --message '你好' --json
.\lab\openclaw.ps1 infer image generate --model openai/gpt-image-2 --prompt '一只橙色的小猫' --quality low --json
```

## 启动与回退

```powershell
# 启动缺失的实验组件；不会修改 DNS
.\lab\start.ps1

# 恢复原站 DNS（可重复执行）；等待 Cloudflare 传播后再停实验组件
.\lab\restore-old-site.ps1

# 只停止实验组件，并禁用其自动启动任务
.\lab\stop.ps1
```

Windows 任务 `RealYu-NewAPI-Lab` 在当前用户登录时和每 5 分钟检查一次，只补启缺失的实验进程，已实际触发成功（退出码 0）。它依赖用户登录会话，不是开机前运行的 Windows 服务。停止后需 `Enable-ScheduledTask -TaskName RealYu-NewAPI-Lab` 才恢复自动补启。

DNS 原记录存于 `.lab/dns-before.json`，原目标为 `e6b0724b-85f5-4f31-ab96-451bd69e3f8b.cfargotunnel.com`。实验目标为 `301de9e9-190f-4339-bdca-b07796a5f439.cfargotunnel.com`。原 Tunnel 和原数据库始终保持运行。

实验 SQLite 快照通过数据库 backup API 保存至 `.lab/backups/verified-lab.db`。日志位于 `.lab/*.log` 和 `.lab/logs/`。

## 当前边界

1. 这是一个账号的供应池，并未验证多个上游账号轮换、并发容量或故障切换。
2. 不复制 refresh token，不修改桌面或原 cc-connect 的认证文件。独立同步进程读取同一账号的新 access token；若桌面切换账号，不自动更换池中账号。长期无人值守刷新仍需独立 OAuth 登录/刷新方案。测试时 access token 的到期时间为 2026-10-02 12:55:36 UTC，这不是长期可用性的保证。
3. 余额、模型倍率及图片费是网关实验定价，不是 Codex 订阅实际成本。旧分支对 GPT-5 系列仍使用内置输出倍率 8；`CompletionRatio` 的自定义值不会覆盖该硬编码。图片费沿用旧版 GPT Image 计价表，本次只证明能记账，不证明费率准确。正式售卖前须统一模型与图片费率口径。
4. 图片代理是实验适配层。单张生成、普通编辑已完整验证；mask 编辑、Images 流式输出、图片 URL 托管未实现。多图并发、复杂工具组合、长时间稳定性尚未验证。只转译图片端点，不把所有 OpenAI API 都当作订阅支持的能力。
5. Cloudflare 对部分默认 Python User-Agent 请求会返回 403；实际 OpenClaw 请求和浏览器请求头下的登录成功。没有修改原 Cloudflare 安全规则。
6. 前端生产构建和 TypeScript 检查成功；本次新增 Go 测试、四个图片桥接测试成功（包括真实 socket 的中断上传）。基线完整 service 测试中有两个已有 channel affinity 测试失败；前端有 8 个已有 lint 错误、1 个警告，60 个文件格式检查不通过。未为这次实验批量改写现有前端代码。浏览器自动化读取页面超时；公网 HTML、静态资源、状态与登录接口已经验证。
7. 渠道页的 Codex usage 接口也已验证，可读取当前 Pro 订阅限额。2026-09-22 深夜查询时主周窗口已使用 98%；这是账号共享的上游限额，与下游测试余额及网关 Token 计价分别核算，后续仍会变化。脱敏快照在 `results/subscription-usage.json`。
8. 本机整机内存使用率曾达到 93%，触发 New API 默认的 90% 整机内存拒绝阈值，返回 `system_memory_overloaded` 503。实验四个组件合计约 150 MB；仅在此实验数据库将 `performance_setting.monitor_memory_threshold` 设置为 0，取消这项跨应用的请求拒绝，保留其他监控。未终止或修改用户的其他应用。这台共享桌面的资源与 Tunnel 网络波动仍影响长期运行质量。

## 本地复核

```powershell
python lab\test_image_bridge.py
go test ./relay/channel/codex ./relay/channel/openai
python lab\manage.py ledger
python lab\collect_evidence.py
```

`collect_evidence.py` 读取本次保存的 OpenClaw 运行结果，复核当前账本、无效 Key 和公网登录，并制作实验库快照；不会再次请求生图。

构建使用 Go 1.25.12 和 Bun 1.4.2，两套前端按原 bun.lock 安装。先在 `web/default`、`web/classic` 分别 `bun install --frozen-lockfile` 和 `bun run build`，再在根目录 `go build`。更新服务请构建到新的 `.lab/*.exe` 文件，修改私有配置的 `binary_name`，只重启本实验进程，避免覆盖仍在运行的 Windows 可执行文件。
