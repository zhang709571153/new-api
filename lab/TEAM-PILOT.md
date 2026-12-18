# Realyu API 团队最小验证

> 以下记录对应旧线上试点。当前 rc.40 隔离候选改用原生新认证、API-only 成员开通和新版图片计费，实际迁移结论以 [发布迁移验收](RELEASE-MIGRATION.md) 为准。正式员工仍未开通。

本次按 2026-09-23 用户补充要求收敛：先沿用当前单个订阅账号，建立两个验收成员；正式员工分发和更多账号池留待后续。基于现有 New API / QuantumNous 项目扩展，保留原有署名和高级功能。

## 管理入口

- 公网入口：<https://api.realyu.fun/sign-in>，管理员 `labadmin`。
- 管理员密码：本机被 Git 忽略的 `.lab/admin-access.txt`。不要上传、提交或分发给员工。
- 工作台：`/dashboard/overview`；团队：`/team`；原有用户、渠道、密钥和日志管理仍保留。
- 两个测试成员 `pilot_alice`、`pilot_bob` 的密码和个人 Key 仅在 `.lab/team-pilot.json`。它们是验收数据，不代表正式员工名单。

## 当前链路与权限

```text
员工 Codex（个人 Realyu API Key）
  → https://api.realyu.fun/v1/responses
  → 现有 Cloudflare Tunnel / 图片兼容层
  → New API 用户认证、个人钱包预扣、模型倍率、消费日志
  → 当前订阅账号的 Codex 渠道
```

每人有独立用户身份和独立 Key。预算在成员钱包统一管理，同一成员的所有 Key 共用钱包，另建 Key 不能扩张成员预算。首次发放的 Key 不再设重复的金额上限，管理员增加成员额度即可使用；需要时仍可在密钥页另设 Key 配额及模型限制。模型限制是 Key 级限制，不是不可由成员调整的组织策略。

`POST /api/team/members` 在同一数据库事务中创建普通用户和 Key，返回一次性登录密码及 Key；只允许管理员调用，不在列表或日志返回凭证。`GET /api/team/overview` 按时间范围汇总现有普通成员的调用数、输入/输出 Token、扣量、余额及最后调用时间，按扣量降序。时间范围采用 `[start_timestamp, end_timestamp)`，默认近 24 小时，最大 366 天。汇总只含消费日志；已删除成员不在此列表，历史消费记录仍在日志中。兼容独立日志数据库。

本次部署 `RELAY_USER_CONCURRENCY=2`，同一员工的所有 Key 共用两个进行中的请求名额，允许文本与图片同时进行；超限返回 429 和 `Retry-After: 5`。不同员工互不占用此名额。原有图片验收账号通过 `RELAY_CONCURRENCY_EXEMPT_IDS` 保留既有并发行为；正式使用时再按团队策略收敛。它是单进程限制，多实例部署前要换成分布式限流。`QUOTA_TRUST_THRESHOLD=0` 禁止因余额较多而跳过预扣。余额不足拦截后续请求；已经开始的流式回复按最终实际用量结算，可能超过预估并出现负余额，并非每输出一个 Token 就硬切断。应根据实际长任务预留额度。

## 图片功能优先保留

用户明确要求图片功能不能受影响。原 `lab/image_bridge.py`、`gpt-image-2` 工具和 `gpt-5.6-luna` 父模型保持不变，原 OpenClaw 配置与 Key 保留。新成员的初始 Key 同时授权这两个模型，避免图片转换后的请求被文本模型白名单误拦。

同一名员工、同一个 Key 已实测：公网 `/v1/images/generations` 生成 PNG；再通过 multipart `/v1/images/edits` 上传该图并编辑，返回另一张 PNG。已目视核对橙色帆船变为青色，背景和构图保留。两次请求均归属该成员和 Key，钱包扣量与累计消耗差额一致，日志保留图片工具计费信息。最近一次的尺寸、哈希、用量和核对结果在 `lab/results/team-image-verification.json`，实图为 `team-image-generation.png` 和 `team-image-edit.png`。

另已用真实 Codex CLI 完成端到端图片验收：`Codex → realyu_images.generate_image → edit_image → 原图片通道`，输出 788630 / 1088916 字节 PNG，蓝色圆形成功改为绿色；两条图片日志归属同一员工 Key，图片扣量 174495，与文字交互合计 225684，个人钱包和累计用量一致。证据为 `lab/results/codex-image-verification.json` 与 `codex-image-generation.png` / `codex-image-edit.png`。

API Key 登录实测未提供 Codex 原生图片工具，因此新增无第三方 Python 依赖的本地 MCP 工具 `lab/realyu_images.py`，只读取员工的 Realyu API Key，经公网调用原图片接口。它不改图片网关、不使用上游 OAuth、不覆盖原图。需要 Python 3.11+；员工使用 `lab/REALYU-CLIENT.md` 与 `lab/codex-images.example.toml` 配置。默认保留生成/上传的交互确认；自动验收只在隔离的测试 home 对这两个工具设置许可，未修改实际桌面或员工的权限设置。

仍沿用既有图片实验费率，文本模型的 1/3/6 倍率表不能代替图片工具费用。既有边界不变：mask 编辑、Images 接口流式输出、图片 URL 托管尚未实现；这次验收覆盖普通单图生成与上传编辑。

## Codex 接入

合并 `lab/codex-client.example.toml` 到员工自己的 `~/.codex/config.toml`，先备份，保留其他配置。关键项：`model_provider = "realyu"`、`wire_api = "responses"`、`requires_openai_auth = true`、公网 `base_url`。不与 `env_key` 混用。

在员工机器执行 API Key 登录，Key 从标准输入传入。例如 PowerShell 安全输入：

```powershell
$realyuSecureKey = Read-Host '粘贴个人 Realyu API Key' -AsSecureString
$realyuKeyPtr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($realyuSecureKey)
try {
    [Runtime.InteropServices.Marshal]::PtrToStringBSTR($realyuKeyPtr) | codex login --with-api-key
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($realyuKeyPtr)
    Remove-Variable realyuSecureKey, realyuKeyPtr -ErrorAction SilentlyContinue
}
```

之后使用 `codex`。默认 `gpt-6-luna`、高推理、Standard；可以选择配置允许的模型。员工无需接触上游 Google / ChatGPT 登录凭证。已验证的是 Codex CLI 0.145.0-alpha.18；不同版本桌面客户端的交互需要单独验收。

配置依据：[官方自定义供应商说明](https://learn.chatgpt.com/docs/config-file/config-advanced#custom-model-providers)、[官方供应商认证说明](https://learn.chatgpt.com/docs/auth#alternative-model-providers)。

MCP 接入与工具确认字段依据：[官方配置参考](https://learn.chatgpt.com/docs/config-file/config-reference)。可交付的无密钥员工包位于 `.lab/realyu-codex-client.zip`，包含两份配置模板、图片工具和员工说明；管理员密码不在此包内。

## 内部核算倍率

| 模型 | 内部倍率 | 输入/输出/缓存口径 |
| --- | ---: | --- |
| gpt-6-luna | 1× | 三类 Token 均按基础倍率 |
| gpt-6-sol | 3× | 三类 Token 均按基础倍率 |
| gpt-6-astra | 6× | 三类 Token 均按基础倍率 |

本次采用可修改的内部试点标准，不代表 OpenAI 官方价格、订阅实际成本或对外售价。`1 点 = 500000 额度单位`；扣量为 `(输入 Token + 输出 Token) × 模型倍率`，其中缓存是输入 Token 的子集，不重复相加。实际三次相同短请求各 23 输入 + 10 输出，扣量分别为 33、99、198。旧 `gpt-5.6-luna` / 图片实验费率保持既有设置，不能用本表推算图片成本。

## 验证及复核

- 公网无代理 HTTP 调用三个模型均成功。
- 全新隔离的 Codex home 用个人 Key 登录并调用成功，使用高推理和 Standard；没有修改当前桌面 Codex 登录或设置。
- 两成员账本、Key 消耗及用户累计扣量一致。
- 26 项访问与记账验证全部通过：空钱包、禁用成员、撤销 Key、Key 模型限制、跨用户密钥/日志隔离、普通成员不能读管理员报表、拒绝不扣费、公网管理员登录等。
- 数据库事务回滚、消费汇总边界、并发隔离及释放的 Go 测试通过；现有相关 model / middleware / controller / Codex / OpenAI / billingexpr 包测试通过。
- 管理员浏览器登录、用量排行、开户与增加额度弹窗已实测显示；377px 窄屏下 documentWidth 同为 377，没有全页横向溢出。弹窗 slot 回归测试 3 项通过。
- 证据：`lab/results/team-verification.json`、`codex-team-pilot.json` 及三份 `team-pilot_*.json`。不包含 Key、密码或上游凭证。

```powershell
# 不增加模型调用的访问控制与账本复核
python lab/verify_team_pilot.py
# 真实 Codex 调用，会消耗少量试点额度
python lab/test_codex_team.py
# 真实短模型调用
python lab/team_pilot.py probe --member pilot_bob --model gpt-6-sol
# 真实生成一张图片再编辑，会消耗图片额度
python lab/verify_team_images.py
# 真实 Codex 工具循环：生成后编辑，会消耗图片及文字额度
python lab/test_codex_images.py
go test ./model ./middleware ./controller ./relay/channel/codex ./relay/channel/openai ./pkg/billingexpr
```

## 启动与回退

仍由 `RealYu-NewAPI-Lab` 任务、`lab/start.ps1` 和原有独立 Tunnel 托管。部署前的 SQLite 一致快照及配置在 `.lab/backups/before-team-pilot.db` / `.json`。数据库新增内容只涉及测试成员与日志，没有覆盖旧站数据库。

更新时构建到新的 `.lab/*.exe`，修改 `.lab/credentials.json` 的 `binary_name`，核对 PID 的完整命令行属于本项目后仅重启 New API 进程。不要覆盖正在执行的 exe。回退代码使用快照记录的旧 binary_name，保留当前数据库；若恢复数据库快照会丢失之后的账本，不能直接覆盖运行中的数据库。

2026-09-23 额外回移上游 #7030，当前版 `realyu-team-pilot-20260923-r4-sqlite7030`。默认与本机自定义 SQLite DSN 同步启用 `_pragma=busy_timeout(30000)`、WAL 和 `_txlock=immediate`。升级前备份位于 `.lab/backups/pre-sqlite7030.db` / `.json`；运行库检查 `journal_mode=wal`、`quick_check=ok`。这是小范围回移，不代表已升级为上游 rc.40。

上游仍由既有独立同步进程读取当前选定账号的 access token，没有复制 refresh token。桌面换账号不会自动替换选定供应账号。本次公网直连在本机测试通过，其他办公网络的可达性仍需各自验证。个人限额不会扩大上游订阅总容量。

## TODO（先复用原生能力，再按需扩展）

2026-09-23 用户补充要求：稳定性优先、避免重复实现。主流平台及上游 fork 对照、版本差异和升级门槛见 [UPSTREAM-REVIEW.md](UPSTREAM-REVIEW.md)。当前 `/team` 是原生用户管理的简化入口，尚不是完整组织系统。

- 正式员工名单、每人初始/周期预算和模型权限；停用验收账号后开始分发。
- 新增订阅账号池的入口和管理方式；逐账号独立 OAuth 刷新、容量监控、故障切换及撤下失效凭证。
- 员工模型权限先复用原生分组/渠道范围，周期额度先评估原生订阅；组织成员关系和部门管理员仅在明确需要时扩展。
- 配额原子预扣、缓存一致性优先采用上游已完成的方案并做并发回归；当前单进程并发限制不保证钱包原子预留。
- 先复用原生余额预警；另评估管理员集中异常/上游余量告警。确定通知对象、阈值及渠道后再启用，不自动向员工发送消息。
- 员工桌面 Codex 版本及各办公网络验收；长会话压缩、工具循环、多用户持续压力测试。
- 统一正式核算口径及图片费用；正式迁移确认后，再收回原共享账号和撤销旧登录会话。
- 无人登录时的主机服务托管、外部可用性监控和定期数据库备份。
