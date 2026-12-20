# RealYu → [New API](https://github.com/QuantumNous/new-api) 主线工作区记忆

## 主线目标

在用户无需更换 Key、修改客户端配置或重新理解计费规则的前提下，把 [Sub2API](https://github.com/Wei-Shaw/sub2api) 的模型、图片、视频、任务、团队、订单、返利和后台能力迁入 [New API](https://github.com/QuantumNous/new-api) 内核。前端允许渐进调整，认证、路由、权限、扣款和数据迁移必须先稳定。

## 不变量

- 一把 hybrid Key 需要覆盖文本协议、图片、视频和任务能力。团队 owner Key 与 member Key 需要保持相同能力范围，并分别记录 actor、billing owner 和 workspace scope。成员只能读取自己提交的任务，读取其他成员任务必须返回 404，不得泄露任务存在性。
- `display_name` 是昵称，`username` 是登录名。`registration_site` 记录注册入口，`pricing_site` 记录价卡站点，两个字段独立且不可由普通更新改写。
- 影响身份、权限、价卡、余额、订单、返利、团队、Key、usage 和审计的字段必须原样保留，或者映射到经过对账验证的原生字段。没有等价字段时需要兼容列、关系表或审计表。
- AffiliateLedger 逐笔保留订单、交易号、币种、支付金额、返利率、冻结到期、operation ID 和余额快照。零金额、被排除用户和重复 operation ID 必须进入审计或 fail-closed。
- Type 59 Antigravity OAuth 按用户决定停用。本轮不迁移 OAuth 能力，停用原因必须保留在审计和同步结果中。
- 视频和图片默认只走 [New API](https://github.com/QuantumNous/new-api) 原生 task plugin、Images、Videos、Responses 和工件链路。旧 `lab/image_bridge.py` 只保留显式回滚实验开关，不得默认启动或与原生链路双计费。
- 普通用户响应、错误、流式事件、任务、媒体下载、usage、价卡和文档不能暴露供应商凭据、内部路由、签名参数、供应商地址或私有 SKU。

## 价格政策

- Claude 采用 0.24x
- GPT 采用 0.125x
- Gemini 采用 0.16x
- DeepSeek 采用 0.8x
- 首发套餐金额为 ¥98、¥198、¥398、¥698、¥1398、¥2598
- 视频价格必须按现网模型、分辨率和时长快照回读，不能用旧归档猜测

## DC9 事实校正（2026-12-19）

- 唯一数据源是 DC9 上的 [Sub2API](https://github.com/Wei-Shaw/sub2api) PostgreSQL `realyu_production`。本机 synthetic `preview.db`、旧 Windows SQLite 和早期小样本报告不得继续用于生产数据结论。
- 当前只读 dump 位于 [`C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/realyu_production.dump`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/realyu_production.dump)，SHA-256 为 `70184d738feb694fafec078451e47d7f3c7224f8c4dc02bc562ef141b10feb60`。正式割接仍须从同一冻结事务重新生成。
- 隔离目标和 3310 当前包含 493 个可登录用户、667 把 Key、7 个团队、46 个 active/disabled 成员、82 条返利账本、112 条充值订单、15 条订阅订单、363 个兑换码和 105 个渠道。普通、团队 owner、团队 member Key 的模型列表均返回 73 个公开模型。
- 当前源快照没有 `platform=antigravity` 或 Type 59 行。3 个 `openai/oauth` Type 57 账号保持 disabled。OAuth 继续延期，Type 59 强制停用和 Type 57 disabled guard 都要保留。
- 3310 是 DC9 隔离预览入口，不是生产放行证据。任何 agent 报告必须区分 `DC9_ISOLATED`、`SYNTHETIC`、`REAL_E2E` 三种证据标签。
- 迁移未完成项包括 usage、幂等 dedup、团队 attribution、资金请求、公告已读、订单源状态/provider snapshot、账号级调度和倍率、真实扣款、支付、长媒体任务和公网脱敏。
- DC9 有 12 组/24 行重复 username，已写入 690 条 `legacy_login_aliases` 并做 exact reconcile。旧浏览器 session 不能直接继承，切换说明必须承认首次网页登录可能需要重新登录。公开注册、邮箱验证、入口地址、最低充值和微信支付显示已映射，订阅、模型广场、插件管理仍需运行时 gate。

## 冻结快照与增量迁移

1. 在割接前生成只读源快照，记录 `snapshot_id`、`frozen_at`、每张业务表的最大主键、最大 `updated_at` 和源数据库事务标识。
2. ETL 先对用户、Key、团队、订阅、订单、返利 ledger、公告、站点字段和价卡执行 dry-run、apply、二次 apply、verify。
3. 目标库完成逐列 reconcile 后冻结 [Sub2API](https://github.com/Wei-Shaw/sub2api) 写入并切换入口。
4. 切换窗口产生的源端增量必须按表的高水位导出，使用稳定主键和 `updated_at` 双条件，重复执行需要幂等。目标端需要记录 delta batch、源表、下界、上界和应用结果。
5. 增量范围覆盖注册、余额、Key、团队成员、订阅、充值、返利、兑换码、公告、usage 和任务状态。支付与返利增量需要保留原 operation ID，重复事件只能落一笔。
6. 增量和最终回读全部完成后才能关闭旧入口。旧库保留只读回滚窗口，禁止在目标账单未对齐时清理源数据。

## 验收分层

- 代码契约验收覆盖 Go 单元、包测试、迁移 fixture、前端定向测试和构建。
- 隔离数据库验收覆盖 SQLite、PostgreSQL、幂等重跑、逐列 reconcile、pricing_site 和 AffiliateLedger。
- 后端 smoke 覆盖普通 Key、团队 owner Key、团队 member Key 的 chat、Responses、Anthropic、Images、Videos、Tasks、轮询、下载、失败退款、usage 和扣款。
- 生产放行必须再增加 [RealYu API](https://api.realyu.fun) 实账对齐、ZPay 小额支付、冻结快照增量、供应商脱敏、公网入口和回滚演练。

## 运行时兼容门禁

- `user_platform_quotas` 当前已完成字段迁移、关系表和 reconcile。日、周、月 eligibility、窗口重置、Redis usage cache 和 usage flusher 仍未接入 [New API](https://github.com/QuantumNous/new-api) 的计费热路径。生产快照存在非空平台额度时必须阻断切换。
- `frozen_balance` 当前只作为兼容列保存。旧 [Sub2API](https://github.com/Wei-Shaw/sub2api) 图片批处理使用 balance ↔ frozen_balance 原子 hold、capture、release。现网依赖存在时必须先实现等价事务。
- 用户 `rpm_limit` 已接入普通 Key 与团队 member Key 的用户级 fallback。组级 override 和完整 public-group 语义需要源快照确认，canonical group collision 必须人工处理。
- Type 60 音频适配器已经委托 OpenAI 适配器，Suno 继续走原生 task plugin。旧图片 bridge 默认关闭。
- 历史原生插件债务审计已完成，结果见 [`REALYU-NATIVE-PLUGIN-DEBT-AUDIT.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NATIVE-PLUGIN-DEBT-AUDIT.md)、[`REALYU-NATIVE-UPSTREAM-CAPABILITY-MATRIX.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NATIVE-UPSTREAM-CAPABILITY-MATRIX.md) 和 [`REALYU-NEWAPI-UPSTREAM-FOLLOWING-PLAN.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-UPSTREAM-FOLLOWING-PLAN.md)。结论是图片、视频、Responses、任务、工件和请求插件统一以原生宿主为主路径，旧 `.s2plugin`、旧视频桥和旧图片桥只保留归档或显式回滚。官方插件未承诺的 `incho`、`typesafe`、Files、Batches、Fine-tunes 和 Images variations 不进入公开模型列表。
- 当前上游共同基线到 `upstream/main` 的唯一增量是 Gemini helium thinking levels，已应用到工作树并通过 `relaykit` 全量测试。官方插件市场继续采用版本和 source hash 双锁，`alibaba`、`doubao`、`vidu` 的 RealYu 定制不能静默覆盖。
- `PayMethods` 解析已兼容旧迁移数据中的数字和布尔标量，避免 ZPay 配置定时同步被旧 JSON 类型阻断。该修复已通过定向测试并进入最新预览二进制。

当前 synthetic 复跑报告在 [`current-db-rehearsal-rerun.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/current-db-rehearsal-rerun.json)，普通、团队 owner 和团队 member Key 冒烟在 [`current-backend-five-capability-smoke.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/current-backend-five-capability-smoke.json)，最终门禁摘要在 [`release-gate-summary.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/release-gate-summary.json)。本地最新版入口是 [`http://127.0.0.1:3310/`](http://127.0.0.1:3310/)。这些证据仅证明当前代码和隔离预览的行为，不能替代真实源快照、真实上游和账单验收。

早期前端构建记录为 5 个文件、41 个用例。注册流程补齐后，认证定向 Vitest 为 11 个文件、96 个用例全部通过。隔离预览库当前只有普通 Key 和团队 owner Key，独立团队 member Key 不在这份数据库中，因此成员五类 HTTP 实单仍由 controller scope 测试覆盖，结果为本人任务 200、其他成员任务 404。

## 当前调度

- 主线对话负责模型路由、倍率和账单、API、原生插件、团队 scope、数据库迁移、返利、支付、脱敏和最终放行。
- 数据库 agent 负责迁移 dry-run、字段逐列对账、pricing_site、AffiliateLedger、审计和 delta 高水位。
- 插件 agent 负责原生 plugin 路由、图片视频任务、团队 Key scope、旧 bridge 禁用和插件测试契约。
- 需求审计 agent 负责回顾 [Sub2API](https://github.com/Wei-Shaw/sub2api) 二次 fork 的表、字段、权限、usage、公告、支付和后台能力，优先寻找 [New API](https://github.com/QuantumNous/new-api) 原生等价能力。
- 前端独立对话只消费已经稳定的后端契约，不能在页面中模拟支付、返利、权限或任务成功。

关联文档见 [初始需求对齐与进度](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-REQUIREMENTS-ALIGNMENT-STATUS.md)、[任务编排与 agent 边界](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-TASK-ORCHESTRATION.md) 和 [跟随 New API 社区能力的升级方案](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-UPSTREAM-FOLLOWING-PLAN.md)。

## 2026-12-19 重新验证增补

- 权威清单见 [`REALYU-DC9-AUTHORITY-MANIFEST-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-AUTHORITY-MANIFEST-20261219.md)。3310 当前确实指向 DC9 隔离目标，旧 synthetic 库不再参与运行。
- 最新非付费桥接报告见 [`REALYU-DC9-BRIDGE-SYSTEM-SMOKE-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-BRIDGE-SYSTEM-SMOKE-20261219.md)。普通、owner、member Key 的 `/v1/models` 均为 200/73，站点、返利、订单、Type59/Type57 guard 和原生视频插件已经在隔离目标验证。
- 最新前端锚点审计见 [`REALYU-DC9-FRONTEND-ANCHOR-REVIEW-20261219.md`](C:/srv/realyu-newapi-rebased-20261219/lab/REALYU-DC9-FRONTEND-ANCHOR-REVIEW-20261219.md)。截图中的工作台用量、团队请求明细、管理员调用记录、健康网格和视频聚合，因历史 usage/归因/指标没有迁入，当前不能宣布等价。
- 最新逐域字段审计见 [`REALYU-DC9-HISTORY-FIELD-MIGRATION-REVIEW-20261219.md`](C:/srv/realyu-newapi-rebased-20261219/lab/REALYU-DC9-HISTORY-FIELD-MIGRATION-REVIEW-20261219.md)。`usage_logs`、`usage_billing_dedup`、`realyu_usage_attribution`、`realyu_funding_requests`、公告已读、订单源状态和账号级调度仍是切换阻塞。
- DC9 同一目录的分时清单对 `usage_logs`、实际成本和 `user_platform_quotas` 存在读数冲突。最终冻结必须在同一 `REPEATABLE READ READ ONLY` 事务中同时生成 dump、表计数、主键哈希、usage 成本、dedup 唯一性、归因状态和平台额度双读，任何差异停止切换。
- 运行证据等级固定为 `DC9_ISOLATED`、`SYNTHETIC`、`REAL_E2E`。没有 `REAL_E2E` 证据，不得把 3310 作为生产放行证据。

## 注册流程补充（2026-12-19）

- 创建账号沿用 [Sub2API](https://github.com/Wei-Shaw/sub2api) 的用户名登录模型。邮箱必填并保留到 `users.email`，当前注册不等待验证码；`display_name` 映射为可选昵称，空值回退 `username`；`aff_code` 为可选邀请码，命中时写入 `inviter_id`。
- 3310 的 `EmailVerificationEnabled` 已按本次产品要求设为 `false`。旧客户端仍可主动提交 `verification_code`，后端在旧开关开启时执行单次验证兼容路径。
- 注册站点继续从服务端 Host 写入不可变 `registration_site`，价卡站点按入口计算 `pricing_site`。前端已经同步邮箱、昵称和邀请码字段，认证定向测试 11 个文件、96 个用例通过，注册后端定向测试通过。
- 最新预览构建 SHA-256 为 `7A37DBE7678CE47FD6E4FCD165F196B9BCCFFDE06097DDAC0F11F97DDF86E246`，入口 [`http://127.0.0.1:3310/`](http://127.0.0.1:3310/) 已重启并回读 `version=dc9-rebased-20261219`。


## 历史字段迁移优先级补充（2026-12-19）

- 本轮以已验 hash 的 DC9 冻结 dump 作为唯一迁移源。功能开发阶段不做 live DC9 实时同步，也不把运行中的目标库当作历史源。
- 先完成历史 bridge 的目标表、只读归档表、usage、订单归因、账单幂等、资金请求和充值 readiness，再执行一次性数据迁移、二次 apply 和逐表 reconcile。
- 任何源表、主键集合、金额、状态分布或请求指纹无法在目标中保存或解释，都必须进入阻塞报告。空表、汇总字段或 synthetic fixture 不能替代历史明细。
- 真实模型、媒体和团队 Key 冒烟依赖 bridge 功能完成。真实支付保持原生 fail-closed，管理员注入已核实的支付凭据后才进行实单验收，迁移不增加额外合规门控。

## 2026-12-19 权威回放已落地

本记忆文件中的早期“历史表未进入目标”描述已被纠正。当前主线使用 DC9 冻结快照，不读 live DC9，也不做实时同步。权威回放已接入历史用量、团队归因、扣费幂等、资金请求、返利、订单、支付审计、管理员审计和不可变快照 envelope，3310 绑定回放后的 `preview.db`。保留 105 条渠道、944 条能力记录和 73 个公开模型。下一阶段只在该真实回放库上做普通 Key、团队 owner Key、团队 member Key 的真实模型、媒体、任务和账单测试。OAuth 继续停用，支付继续 fail-closed，详情见 [`REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md)。

## 2026-12-19 字段接全终检

最新权威回放再次执行后，`realyu_dc9_subscription_projection_state` 25 条已进入目标。目标当前有 350,597 条 logs、143,969 条 workspace attribution、7,455 个 perf_metrics 小时桶、384,814 条 generic history envelope、28,768 条 typed archive rows。字段审计 30/30、迁移测试 15/15、历史 bridge 测试 5/5 通过。工作台和运营概况的历史统计现在走原生 quota、logs 与 perf_metrics 读路径。生产放行仍需真实上游、真实扣款、长媒体恢复和 ZPay 实单证据。

## 2026-12-19 真实能力终检

- 普通、团队 owner 和额度充足的团队 member Key 已完成真实 Chat Completions。普通 Key 的 GPT、Claude、Gemini、DeepSeek、Responses、Anthropic Messages、Images、Audio Transcriptions 和短 Video 均成功，团队 member Key 的短 Video、轮询和 Content HEAD/Range 也成功。
- 成员任务读取按 `workspace_user_id` 隔离，错误 scope 返回 `task_not_exist`。一个属于已耗尽团队订阅的成员 Key 返回 `insufficient_user_quota`，这是 DC9 原始额度状态，不能用另一把有额度的成员 Key 结果覆盖它。
- 真实视频内容源拒绝 HEAD 的兼容缺口已修复。代理在受限 GET Range 回退后投影总长度，保持空 HEAD 响应、脱敏和凭据隔离。全量 `go test ./...` 通过，实测 HEAD 200、Range GET 206。
- 真实回执见 [`REALYU-DC9-REAL-E2E-SMOKE-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-REAL-E2E-SMOKE-20261219.md)。这些请求在回放基线上产生受控日志和任务增量，若要再次得到纯冻结快照运行库，必须重新执行 authoritative replace。

## 2026-12-19 逐行字段哈希终检

- 新增只读审计 [`verify_dc9_snapshot_field_exactness.py`](C:/srv/realyu-newapi-rebased-20261218/lab/verify_dc9_snapshot_field_exactness.py)，逐行按迁移器相同的脱敏、稳定主键和规范 JSON 规则重算快照字段哈希。
- DC9 快照 9,019/9,019 行、37 个业务 section 全部匹配，缺失 0、意外 0、无效行 0、快照指纹不一致 0。结果见 [`dc9-snapshot-field-exactness-final.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/dc9-snapshot-field-exactness-final.json)。这确认字段没有在兼容 envelope 中被静默截断或漏行。
- 字段完整性审计与原生运行时接管是两项独立门槛。账号调度细节、平台额度窗口、冻结余额 hold/capture/release、公告已读写入和支付敏感原文仍是上线阻塞，OAuth 按要求继续延期。

## 2026-12-19 原生基线收敛决策

- 最终产品目标收敛为一条链路。上游提供 token，平台使用 [New API](https://github.com/QuantumNous/new-api) 原生渠道、原生 TokenAuth、原生 workspace scope、原生 relay、原生 task plugin、原生 usage 和原生 settlement，把个人 Key 与团队 owner/member Key 稳定提供给下游，并保持 DC9 的权限、额度、倍率、归因和计费结果。
- 原生内核负责协议转发、渠道选择、模型映射、任务持久化、轮询、工件代理、重试、权限 scope、usage facts 和基础结算。RealYu 业务层只保留 DC9 数据兼容所必需的字段、历史账本、团队资金归属、注册站点、价卡站点、订单归因和审计，不再复制一套转发、任务、下载或账单引擎。
- 视频主路径继续使用 [New API](https://github.com/QuantumNous/new-api) 原生 task plugin 宿主。`realyu-video` 仅作为当前 DC9 公共模型别名与 `480=...|720=...|default=...` 渠道映射的薄适配层，不能新增 worker、轮询器、下载器或第二套扣费。待渠道模型名统一后，应优先切到官方插件或删除该适配层。
- 本次清理移除了 `realyu-video` 完成响应中错误的 `vendor: sora` 元数据。插件不再伪造供应商身份，也不向下游暴露内部上游信息。
- 本轮重新构建的本地预览二进制 SHA-256 为 `D59F3CCE4DA850982E92EBAF2205B4AD69BEF3637537F7FDA1EE5E5CC0586F1D`，已重启 [`http://127.0.0.1:3310/`](http://127.0.0.1:3310/) 并确认服务健康。
- 自定义代码保留标准只有三项。它必须是 [New API](https://github.com/QuantumNous/new-api) 原生能力明确缺失的 DC9 业务语义，必须有源快照字段或真实行为证据支撑，必须有可重复的单测或端到端验收。只用于遮盖配置缺失、模拟支付成功、重复实现原生任务生命周期或生成展示假数据的代码一律删除。
- 当前仍不能放行。真实上游与账单、长媒体恢复和工件权限、原生支付商户配置与 [ZPay](https://zpayz.cn) 实单、冻结余额运行时、平台额度窗口、公告已读写入和生产切换回滚仍需完成证据闭环。清理二次封装不会把这些未验证项变成已完成。
- 验证记录。`go test -p 1 ./...` 全部通过，插件定向测试通过，`pnpm exec rsbuild build` 通过。一次并行 `go test ./...` 在 Windows HTTP/2 模拟的 graceful GOAWAY 用例出现瞬时连接中止，随后该用例 `-count=3` 全部通过，当前不把这次并行波动当作产品路径通过证据。

## 2026-12-19 ZPay 本地配置复核

- 3310 隔离库已写入冻结配置中的原生 ZPay 商户字段，兼容模式为 `zpay`，签名类型为 MD5，微信方法已启用，最低充值为 5，快捷金额为 50、100、200、500、1000。商户字段只存在本机 options 和受限私有配置，不进入报告、日志或响应。
- 临时账号的充值信息接口返回 `payment_ready=true`，创建支付接口能得到 [ZPay](https://zpayz.cn) `/submit.php` 结算地址，未发生扣款，临时账号和订单已清理。支付前端已重新构建并部署到 [`http://127.0.0.1:3310/`](http://127.0.0.1:3310/)。
- 真实支付仍未放行。当前 `CustomCallbackAddress` 和 `ServerAddress` 为 [RealYu API](https://api.realyu.fun)，公网入口仍返回旧 [Sub2API](https://github.com/Wei-Shaw/sub2api) 服务，ZPay 通知不会进入 3310 的本地订单库。必须先完成 DC9 的回调切换或提供受控公网回调入口，再执行真实小额支付、查单、余额入账和重复通知验收。

## 2026-12-19 人民币面值基线

- 充值和支付的公开基线固定为人民币面值。输入 5 时支付订单必须是 5.00，前端充值表单、确认弹窗、金额接口、订单记录和状态接口都不得再把金额乘以旧的 7 倍价格。
- 新易支付订单写入 `currency=CNY`，结算时只在钱包入账边界将人民币面值转换为历史 quota 存储单位一次。历史空 `currency` 订单保持原语义，余额、usage 和历史账单不做批量重算。
- `Price` 已在 3310 运行库更新为 1，`USDExchangeRate=7` 仅保留为历史 quota 显示和兼容结算参数，不作为前端充值倍率。详细记录见 [`REALYU-CNY-BILLING-BASELINE-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-CNY-BILLING-BASELINE-20261219.md)。
- 本次 CNY 基线重建的预览二进制 SHA-256 为 `2A4E7B0262F7ADD71FF0F59FB6BE40E98E6DCD4F383F5CFD9DF495FCB5C61B94`，数据库快照位于 `C:\srv\realyu-newapi-preview-1218\preview.db.before-cny-face-value-20261219.bak`。

## 2026-12-19 人民币前端面值回归

- 充值卡和支付确认弹窗在 `currency_baseline=true` 时使用固定 CNY 面值格式，输入 5 显示并提交 `¥5.00`，不再依赖前端的 1 到 7 旧倍率，也不会显示 `¥35`。
- 新增前端断言已通过，钱包定向测试为 2 个文件、10 个用例，Rsbuild 构建和变更文件 oxlint 均通过。
- 3310 已切换到最新运行二进制，SHA-256 为 `903B22286356318B9362926995B7B94CD189F78842837C82457B92475AB4CC81`。`GET /api/status` 回读 `price=1`、`quota_display_type=CNY`、`usd_exchange_rate=7`。后者只用于历史 quota 兼容，不是前端充值倍率。

## 2026-12-19 人民币全账单显示复核

- 用量列表、请求详情、任务详情和模型费率详情已经切换到配置的计费币种格式化器。当前 CNY 配置下，页面消费、费率和任务费用均显示人民币，不再保留可见美元账单。
- 用量详情与钱包回归共 18 个文件、357 个用例通过，变更文件 oxlint 通过，Rsbuild 构建通过。
- 最新 3310 进程已替换为新构建，二进制 SHA-256 为 `0A71B294812CE8C8C4F26F380E7E9E647FD96B5D1220A91AFFFA6436FDC8B218`。HTTP 回读已确认 `price=1`、`quota_display_type=CNY`，输入 5 的前端回归显示 `¥5.00`，不会再出现 `¥35`。


## 2026-12-19 DC9 消费人民币参考系校正

用户确认 DC9 的所有客户可见计费单位均为人民币。消费、用量日志、团队用量、工作台、运营概况和调用记录中的历史 `quota` 只代表存储刻度，展示金额按 `quota / quotaPerUnit` 计算，不能再乘 `USDExchangeRate=7`。因此旧工作台示例 `¥94,617.64` 应显示为约 `¥13,516.81`（除以 7，按页面精度）。

本轮已统一修正工作台实际消费与趋势、模型和用户图表、调用详情、团队用量、管理员运营图表及日志费率。充值面值保持独立的 CNY 语义，输入 5 仍是 `¥5.00`，不会映射为 `¥35`。历史空币种订单保持原始值和状态，不追溯改写。

`USDExchangeRate=7` 仍保留用于历史余额与套餐额度的兼容读取。本轮没有批量重算余额和套餐可用额度，避免改变已迁移余额。这是明确的兼容决策，不应被理解为消费汇总仍按美元计费。

证据为前端相关全量套件 38 个文件、608 个用例通过，核心回归 6 个文件、79 个用例通过，`pnpm exec rsbuild build` 通过。当前工作区没有可用 `tsc` 命令，因此不能宣称 TypeScript 独立类型检查通过。`flow-charts.tsx` 有一个本轮前已存在的 oxlint `react(set-state-in-effect)` 错误，未影响构建和上述测试。

3310 当前运行二进制 SHA-256 为 `36B947A33CC694BEA462C2418FD50393F88045F5BCFBB9317DDA8501D48106BC`，`/api/status` 返回 `price=1`、`quota_display_type=CNY`、`usd_exchange_rate=7`。本地 [`http://127.0.0.1:3310/`](http://127.0.0.1:3310/) 已接管新构建。此证据只覆盖本地 [New API](https://github.com/QuantumNous/new-api) 预览，不宣称生产或 DC9 已切换，也不宣称真实 [ZPay](https://zpayz.cn) 回调已闭环。
---

## 2026-12-19 payment open and layout alignment repair

- User requested online payment to be opened after the site reported that the administrator had not configured the payment gateway. The local 3310 runtime database was backed up before the change to `C:\srv\realyu-newapi-preview-1218\preview.db.before-payment-open-20261219-104950.bak`.
- The native payment storefront and payment compliance records were written as enabled in the local 3310 options. Existing pending top-up rows were left unchanged. No callback was forged and no balance was credited manually.
- The rebuilt local binary is `C:\srv\realyu-newapi-preview-1218\new-api-rebased-cny-20261219-ui.exe`. It was started on `http://127.0.0.1:3310/` and the local health endpoint returned HTTP 200. The build includes the payment readiness response and the left-aligned layout changes.
- UI alignment was adjusted against the Sub2API-style left-start layout by removing page-level `mx-auto` centering from the authenticated public shell, wallet page, and model pricing page while keeping bounded content widths.
- Source changes are in `web/src/components/layout/components/public-layout.tsx`, `web/src/features/wallet/index.tsx`, and `web/src/features/pricing/index.tsx`.
- The public hostname currently returns a different cached/app-slot asset set than local 3310. Public `https://api.realyu.fun/` still advertises the older `index.96285d9565.js`, while local 3310 serves the rebuilt `index.22b68e29c7.js`. Treat public UI deployment and public payment callback verification as pending until the public slot is pointed at this rebuilt instance.

## 2026-12-19 DC9 New API 正式上线（权威更正）

- 正式生产目标为 DC9，不是本地 3310。DC9 活跃槽位为 `ry-newapi-1219-4254a795`，服务 `realyu-app-ry-newapi-1219.service` 当前为 `active`。
- 正确的 Linux amd64 构建已部署到该槽位，二进制 SHA-256 为 `D45F9C4834EBE6315E1F8E99DEBD8333346087691A2E53B1A390A7346083F42A`。发布清单与 active-program 已同步为 `realyu-newapi-bridge-ui-20261219`，源码提交为 `d59e6685be5a669ed2c9c86d41863125e7816f95`。
- 公网 [`api.realyu.fun`](https://api.realyu.fun) 已由 DC9 直出，`/api/status` 返回 HTTP 200，响应头槽位为 `ry-newapi-1219-4254a795`，入口标记为 `dc9-direct`。公网前端资源已更新为 `index.efa2efb035.js` 和 `index.368b6c5fda.css`。
- DC9 原生支付配置已存在并启用。微信支付方法、最低充值 5、快捷金额 50/100/200/500/1000、ZPay 兼容模式、MD5 签名、支付门店开关和合规确认均已写入目标库。商户字段只记录为已存在，不写入记忆或报告。
- 充值与模型价格页的左起布局修复已经包含在生产构建中，源文件为 `web/src/components/layout/components/public-layout.tsx`、`web/src/features/wallet/index.tsx`、`web/src/features/pricing/index.tsx`。
- DC9 PostgreSQL 变更前备份位于 `/opt/realyu-dc9-production/backups/ry-newapi-1219-before-payment-ui-20261219T190949Z.dump`。发布清单更新前的 JSON 备份保存在同目录。
- 35 元历史订单没有被手工改状态或补余额。本轮没有伪造支付回调，也没有重新发起真实支付，因此该订单仍需以真实异步回调、唯一入账和重复通知幂等证据单独判定。
- 之前“公网仍是旧槽位、正式部署待完成”的记录被本节覆盖。曾误上传 Windows 可执行文件导致 Linux `exec format error`，已立即恢复旧程序并改用正确 Linux amd64 构建重新发布，当前生产服务健康。

## 2026-12-19 DC9 正式发布最终校正

- 模型价格页外层残留的 `mx-auto` 已移除，充值页与模型价格页均按 Sub2API 风格从内容区左侧起排。标题和搜索框保留局部居中，不影响页面主体对齐。
- 重新构建时明确使用 `GOOS=linux GOARCH=amd64 CGO_ENABLED=0`。最终生产二进制 SHA-256 为 `F6E3FDF9E2663AF6B5BAE53E1686F584BA0E8DE7AD1039D29072FFA57C22F8AB`，远端 `file` 确认为 Linux ELF x86-64，服务持续 active。
- DC9 发布清单与 active-program 已更新为 `realyu-newapi-bridge-ui-align-20261219`。公网 [`api.realyu.fun`](https://api.realyu.fun) HTTP 200，槽位 `ry-newapi-1219-4254a795`，入口 `dc9-direct`，前端主脚本为 `index.dd8d5898ac.js`，样式为 `index.368b6c5fda.css`。
- 本节覆盖此前同日记录中的旧二进制哈希、旧资源哈希和“价格页外层仍可能居中”的描述。生产当前以本节为准。

## 2026-12-19 DC9 活动文件最终同步

- DC9 活动槽位实际运行的 v2 Linux ELF 构建为 `new-api.pricing-20261219-linux-amd64-v2`，活动文件 SHA-256 为 `FD313619D9BCDF7CBA029186181FC5DF5AA3AD628E66DC129FF2AC50C384E1E5`。服务持续 active，公网继续返回新的前端主脚本 `index.dd8d5898ac.js`。
- `manifest.json` 与 `active-program.json` 已同步为 `realyu-newapi-bridge-ui-align-20261219-v2` 和上述活动文件哈希。此前记录的 F6E3... 是本次构建过程中生成的候选文件哈希，当前生产以 FD3136... 活动文件为准。
