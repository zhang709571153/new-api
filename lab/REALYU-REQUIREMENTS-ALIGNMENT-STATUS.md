# RealYu → [New API](https://github.com/QuantumNous/new-api) 初始需求对齐与进度

## 总结

当前候选已经完成主要后端桥接代码、字段兼容层、迁移 ETL 和定向测试。它还不能标记为生产迁移完成。缺口集中在完整生产快照、真实 Key 调用、真实扣款、真实支付、任务长链路和公网脱敏回归。

前端可以继续渐进适配。后端放行仍以契约、数据逐笔对账和严格冒烟为准。

## 2026-12-19 DC9 事实校正

此前的本机 `preview.db`、旧 Windows New API 发布库和 synthetic rehearsal 都不能代表 DC9。真实源已确认是远端 [DC9 Sub2API](https://github.com/Wei-Shaw/sub2api) PostgreSQL `realyu_production`，只读快照及 `pg_dump` 保存在 [`C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/`](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/)。快照包含 500 个源用户、667 把 API Key、7 个团队、61 条成员关系、259 条 affiliate、82 条返利账本、127 个支付订单、8 条公告和 521 条公告已读记录。源库还有约 350,000 条使用日志、约 144,000 条 usage attribution、23,765 条 funding request 和 350,000 条幂等记录，这些历史明细尚未回放到目标。

隔离空库已用 DC9 快照完成 ETL。目标保留 493 个真实登录用户，7 个 `!workspace-team:` 或明确 team identity 的不可登录技术分账主体按 team-owner 映射排除，保留 667 把 Key、7 个团队、46 个 active/disabled 成员、296 条 allowlist、82 条返利账本、112 条充值订单、15 条订阅订单、363 个兑换码和 690 条历史登录别名。`registration_site`、`pricing_site`、用户兼容字段、Key 原串、团队成员限额、钱包、AffiliateLedger 和返利策略逐项对账通过，钱包量化残差约 1.166e-5 USD。该结果只证明隔离目标迁移，不代表生产切换完成。

供应商拓扑也已在隔离目标应用 105 个渠道，67 个启用、38 个待命，`realyu-video` 原生插件已注册。普通 Key、团队 owner Key、团队 member Key 的不计费 `/v1/models` 请求都返回 200，且各返回 73 个公开模型。3310 已切换到这份 DC9 隔离目标。真实模型扣款、媒体长任务、ZPay、历史 usage 回放和公网切换仍未完成。

### 旧报告口径

文中出现的 492 用户、666 Key、synthetic `all_passed=true` 等数字只作为历史演练参考。它们不再作为 DC9 证据。正式放行必须引用 [`REALYU-DC9-TRUTH-DRIFT-REVIEW-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-TRUTH-DRIFT-REVIEW-20261219.md) 和冻结 `pg_dump` 的哈希。

## 已有隔离演练证据

工作区外已有一份脱敏的隔离演练报告
[`rehearsal_verification_report.redacted.json`](C:/srv/realyu-newapi-db-snapshot-20261218/rehearsal_verification_report.redacted.json)。报告记录的 SQLite 与 PostgreSQL 16.2 阶段均已完成幂等重跑和核心对账，覆盖 492 个真实用户、666 把 Key、7 个团队、46 名成员、111 笔充值、15 笔订阅和 361 条兑换码。钱包总额误差低于 0.0001 USD，活动 Key 原串比对无差异，订阅余量、团队成员限额、订单和兑换码均通过。隔离端口还完成了登录、RBAC、原串 Key 推理、团队订阅扣款和个人钱包回退检查。

这份报告证明了旧版核心迁移方案曾经在 SQLite、PostgreSQL 和本地服务中闭环。报告生成早于本轮独立 `pricing_site`、AffiliateLedger、媒体成员 scope 和 ZPay 扩展，因此当前候选仍需按最新字段和最新代码重跑。它不包含生产数据库写入、真实线上计费、真实支付或公网切换授权。

## 原生插件运行约束

当前候选默认使用 [New API](https://github.com/QuantumNous/new-api) 原生 task plugin 处理图片、视频、任务和 Responses。`lab/manage.py start` 不再默认启动旧 `lab/image_bridge.py`，公网 tunnel 默认指向 New API 后端端口 18300。旧 bridge 只在显式设置 `REALYU_ENABLE_LEGACY_IMAGE_BRIDGE=1` 时启动，并使用隔离的 legacy tunnel 配置。这样首发运行时只有一条图片计费路径，旧 bridge 文件继续保留用于回滚实验。

当前代码的隔离演练结果已写入
[`current-db-rehearsal-report.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/current-db-rehearsal-report.json)。该报告使用完整六档套餐价格、独立 `pricing_site`、逐笔 AffiliateLedger 和 synthetic inviter 归因场景，执行两次 apply 后 `all_passed=true`，`pricing_site_mismatches=0`、`affiliate_ledger_mismatches=0`。synthetic 技术主体被排除时，原始 inviter 关系会写入 `migration_audit.synthetic_inviter_remaps`，供冻结快照归档和后续人工复核。
金额为零或属于被排除用户的历史 ledger 会写入 `migration_audit.affiliate_ledger_skips`，该列表非空时迁移主程序 fail-closed。当前报告该列表为空。

## 初始需求逐项状态

| 初始要求 | 当前状态 | 结论 |
| --- | --- | --- |
| OAuth 暂不启用 | Type 59 Antigravity 强制停用，当前源快照 Type 59/antigravity 均为 0；3 个 Type 57 OpenAI OAuth 账号也保持 disabled，不进入公开模型、价卡和路由 | 已按决定完成，需保留两类 disabled guard |
| 内核迁移到 [New API](https://github.com/QuantumNous/new-api) | 模型路由、Responses、Images、Videos、Tasks、插件和工件使用候选 [New API](https://github.com/QuantumNous/new-api) 内核 | 代码桥已完成，真实环境闭环待执行 |
| 视频桥统一 | `/v1/videos`、Responses、任务、轮询、工件和媒体内容路由已统一，成员任务保存 actor 与 workspace scope | 后端代码与定向测试完成，个人、owner、member 的真实视频和扣款仍未验收 |
| 图片插件接入 | 图片生成、编辑、Responses 和任务插件统一走宿主协议，图片结果清洗为宿主工件或 base64 | 后端代码与定向测试完成，真实图片、失败退款和大图限制仍未验收 |
| 一把 hybrid key 调用全部能力 | 文本、图片、视频和任务路由已具备统一 token 入口，团队成员 Key 的媒体任务 scope 已补齐 | 需要同一普通 Key、owner Key、member Key 做五类真实请求与结算 |
| 保持用户字段 | `registration_site`、不可变 `pricing_site`、`display_name`、独立 `username`、`inviter_id`、affiliate 字段、ledger 和 `legacy_login_aliases` 已接入 User、ETL、管理员 API。`pricing_site` 已补为独立数据库字段 | DC9 隔离目标逐列回读通过。网页旧 session 不能继承，首次切换访问可能需要重新登录 |
| 迁移邀请返利 | frozen quota、用户返利率、订单归因、确定性 operation ID、解冻、转余额、用户和管理员 ledger API 已落地 | 单元与迁移 rehearsal 完成，真实历史账本和线上余额仍待对账 |
| 迁移订单与真实账单 | 充值、订阅、兑换、返利事务边界和 ZPay 回调幂等已接入 | 数学与回调测试完成，[RealYu API](https://api.realyu.fun) 实账未执行 |
| 倍率和套餐 | Claude 0.24x、GPT 0.125x、Gemini 0.16x、DeepSeek 0.8x 和 ¥98/198/398/698/1398/2598 已写入策略与预检 | 策略完成，数据库逐模型表达式、视频分辨率/时长价卡和真实扣款待回读 |
| 历史公告和价卡页面 | 公告 ETL、通知 helper、三类媒体价卡入口和品牌展示已补齐 | 前端定向测试完成，公告时间/active 状态和视频价卡仍需源快照确认 |
| 管理后台 | 复用 [New API](https://github.com/QuantumNous/new-api) 原生 users、wallet、pricing、system-settings 骨架，补返利、注册站点和冻结额度入口 | 前端可以继续调整，后端字段和 API 是当前主线验收边界 |

## 视频中继桥验收范围

已存在的后端桥接代码覆盖以下路径

- 请求进入 [New API](https://github.com/QuantumNous/new-api) 的 `/v1/videos`、Responses 或任务插件路由。
- 任务记录提交者 `workspace_user_id`，列表、查询、Responses 和工件下载按 owner/member scope 隔离。
- 任务完成、失败、取消、超时和重复回调使用候选任务与扣款事务。
- 公共图片协议输出只保留宿主字段，图片 URL 结果转换为宿主工件地址，`b64_json` 下载失败时闭合失败。
- 供应商地址、签名参数、内部 SKU 和原始错误 body 不进入图片协议响应。

仍未形成生产证据的项目包括真实长视频、图生视频、remix、取消、重试、断点下载、重启恢复、团队成员跨 scope 拒绝和媒体用量账单。

## 数据库迁移判定

数据库字段应按业务语义迁净。执行规则如下

1. 影响身份、登录、权限、价卡、余额、订单、返利、团队、Key 和审计的字段必须原样保留，或者落到已验证的 [New API](https://github.com/QuantumNous/new-api) 等价字段。
2. `registration_site` 与 `pricing_site` 都是不可变站点归属，不能只靠 `group` 反推。当前 ETL 已分别写入并在 `reconcile_target` 中核对。
3. `display_name` 作为昵称，`username` 作为登录名。旧登录名冲突由 legacy identity 回退逻辑处理，并报告冲突。
4. 旧 affiliate ledger 不能只汇总到余额，必须保留逐笔订单号、交易号、金额、币种、返利率、冻结到期、operation ID 和余额快照。
5. `frozen_balance`、`signup_source`、并发限制、RPM、余额通知、用户允许分组和平台额度窗口已加入 ETL 与兼容表。源行无法落入目标时会进入审计并阻断正式 apply。
6. [New API](https://github.com/QuantumNous/new-api) 已有等价能力的字段沿用原生表。没有等价能力的字段要么新增兼容列，要么进入可回读的审计表，不能静默丢弃。

当前仍需要从源快照确认的字段范围包括完整 usage 逐请求明细、原站余额冻结语义、团队席位/周限额、注册与价卡站点集合、套餐额度周期和历史公告完整时间范围。没有源快照时，ETL 只能标记 `NOT_RUN`，不能宣布数据迁净。

## 已复跑证据

- Python 迁移与上游同步测试 22/22 通过，迁移子套件 10/10 通过。
- `go test -p 1 ./model -count=1` 通过。
- 注册、价卡站点、ZPay、返利定向 controller 测试通过。
- 模型、媒体、任务、团队、ZPay、注册和路由定向 Go 测试通过。
- `go vet` 覆盖 model、controller、relay、middleware、router 和 operation_setting 通过。
- `relaykit`、`pluginkit`、`tokenkit` 全量测试通过，Gemini helium thinking-level 上游补丁已应用到工作树。
- 前端 5 个定向 Vitest 文件 41/41 通过，Rsbuild build 通过，生产文件定向 Oxlint 通过。
- 旧迁移支付方式中的数字 `min_topup` 已通过兼容解析和回归测试，预览服务的定时 options sync 不再报类型错误。

完整 controller 包级测试在 Windows 工作树上曾因长时间无输出被中止，当前没有把它作为通过证据。当前工作树没有 Bun，类型检查需要在有 Bun 的前端环境复跑。完整生产快照、真实 [RealYu API](https://api.realyu.fun) 账单、真实 ZPay 小额订单和公网普通用户脱敏回归也尚未执行。

## 当前发布阻塞

- 完整源库只读快照、dry-run、目标库回读和逐列 reconcile。
- 同一普通 Key、团队 owner Key、团队 member Key 的文本、图片、视频、任务五类真实请求与结算。
- 目标倍率数据库、视频分辨率/时长价卡和真实扣款与 [RealYu API](https://api.realyu.fun) 对齐。
- 返利历史 ledger、冻结额度、订单归因、余额与管理员视图逐笔对账。
- ZPay 查单、金额、方式、trade number、本地订单和重复回调的真实小额订单。
- 长视频、图生视频、remix、取消、重试、下载、重启恢复和普通用户视角供应商脱敏扫描。

## 当前代码复跑结果

本轮使用当前工作树重新构建并重启本地预览，入口为 [`本地最新版`](http://127.0.0.1:3310/)。`/api/status` 与首页均返回 200，运行时已使用 DC9 隔离目标数据库，数据库含 493 用户、667 Key、105 渠道和 1 个 `realyu-video` 插件。

注册流程也已按当前产品口径补齐。邮箱必填且免验证码，昵称和邀请码可选，昵称空值回退登录名，邀请码命中后保存邀请人。运行时 `EmailVerificationEnabled=false`，旧客户端主动提交验证码时仍保留后端单次验证兼容路径。后端注册定向测试通过，认证前端 11 个测试文件、96 个用例通过，Rsbuild 和生产文件 Oxlint 通过。

数据库演练使用 synthetic fixture 重新执行 apply、二次 apply 和 reconcile，报告在 [`current-db-rehearsal-rerun.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/current-db-rehearsal-rerun.json)。两次计数一致，`all_passed=true`，`pricing_site`、`registration_site`、用户兼容字段、允许分组、平台额度、AffiliateLedger、返利策略、订单和团队字段均为 exact match。该报告不替代冻结源库。

普通 Key、团队 owner Key 和团队 member Key 的后端五类冒烟另含 Responses、音频和模型列表，脱敏结果在 [`current-backend-five-capability-smoke.json`](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/current-backend-five-capability-smoke.json)。DC9 隔离运行时已对三类真实源 Key 做 `/v1/models` 检查，三类均返回 200 和 73 个模型。文本、图片、视频、任务、音频的真实上游扣款、失败退款和账单仍未执行。成员 scope 由定向 controller 测试覆盖，成员自己提交的任务读取返回 200，读取其他成员提交的任务返回 404。

历史 [Sub2API](https://github.com/Wei-Shaw/sub2api) 插件债务已完成深度审计。当前原生宿主可以替代图片、视频、Responses、任务、工件和请求插件的旧主路径，旧 `.s2plugin` ABI、旧视频桥和旧图片桥不应继续作为生产依赖。审计识别出的异步图片别名、批量图片 ZIP、Codex 图片状态头、Files、Batches、Fine-tunes、Images variations、Realtime、音频 host protocol 和部分历史反馈能力已经按 P0/P1/P2 写入 [`REALYU-NATIVE-PLUGIN-DEBT-AUDIT.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NATIVE-PLUGIN-DEBT-AUDIT.md)。其中只有源快照或价卡确认仍在现网使用的路径才升级为首发 P0，不能把插件目录存在当作功能验收通过。

原生插件终审已修复 Type 60 音频适配器，音频请求现在复用 OpenAI 适配器。视频 remix 的 Type 60/61 plugin context 也已修复。旧 `lab/image_bridge.py` 默认关闭，只有显式回滚开关才会启动。音频调研在 [`REALYU-AUDIO-MIGRATION-RESEARCH.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-AUDIO-MIGRATION-RESEARCH.md)。

仍然不能放行的后端语义缺口如下

1. `user_platform_quotas` 运行时尚未接入 [New API](https://github.com/QuantumNous/new-api) 计费热路径的日、周、月准入、窗口重置、Redis usage cache 和 flusher。当前 DC9 冻结快照为 0 行，需在正式冻结窗口双读确认。若出现非空行，切换前必须补齐或保持旧内核承接。
2. `frozen_balance` 已按 quota units 保存，尚未接入旧站图片批处理的 balance 与 frozen_balance 原子 hold、capture、release。源快照或现网批处理依赖该字段时属于 P0 阻塞。
3. 用户 RPM 已接入用户级 fallback。旧 [Sub2API](https://github.com/Wei-Shaw/sub2api) 的 Override → Group → User 级联和完整 public-group policy 尚未完全复刻。源快照出现组级覆盖或允许分组 canonical collision 时必须人工映射并阻止切换。
4. 历史内核评估中的账号级在途并发、等待队列、短冷却、账号 `rate_multiplier` 和成本侧毛利保护仍未形成 [New API](https://github.com/QuantumNous/new-api) 等价实现。当前用户级并发和插件运行时并发不能替代账号级门控。DC9 有 114 个账号、3 个非 1.0 账号倍率，切换前必须补齐或保持旧内核承接。
5. 历史 `usage_logs`、`usage_billing_dedup`、`realyu_usage_attribution`、公告已读、资金请求和支付源状态尚未形成等价目标或只读兼容路径。它们涉及管理员历史视图、迟到重试幂等和订单审计，不能按“报表可丢”处理。
6. 完整源库冻结快照、[RealYu API](https://api.realyu.fun) 实账、ZPay 小额支付、真实视频/图片/音频上游和公网回归仍未执行。

因此当前结论是代码候选可运行，生产迁移 **BLOCKED**。synthetic 数据、定向测试或本地预览都不能替代上述真实门禁。

## 调研和编排文档

- [任务编排与 agent 边界](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-TASK-ORCHESTRATION.md)
- [迁移开发计划](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-MIGRATION-DEVELOPMENT-PLAN.md)
- [用户面与数据面调研](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-SUB2API-SURFACE-MIGRATION-RESEARCH.md)
- [图片视频能力调研](C:/srv/realyu-newapi-rebased-20261218/lab/IMAGE-VIDEO-MIGRATION-RESEARCH.md)
- [价卡与历史公告对账](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-PRICING-ANNOUNCEMENT-MIGRATION-RECONCILIATION.md)
- [ZPay 微信支付迁移](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-ZPAY-WECHAT-MIGRATION.md)
- [原生插件历史债务审计](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NATIVE-PLUGIN-DEBT-AUDIT.md)
- [DC9 登录兼容与公开设置复核](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-LOGIN-SETTINGS-GAP-REVIEW-20261219.md)
- [模型与上游插件能力矩阵](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NATIVE-UPSTREAM-CAPABILITY-MATRIX.md)
- [上游跟随与插件升级方案](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-UPSTREAM-FOLLOWING-PLAN.md)
- [数据库迁移运行手册](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DB-MIGRATION-RUNBOOK.md)
- [跟随 New API 社区能力的升级方案](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-UPSTREAM-FOLLOWING-PLAN.md)

## 2026-12-19 权威回放后修正

第 5 项中的“尚未形成等价目标或只读兼容路径”已被权威回放修正。当前 3310 已写入 `logs`、`workspace_usage_attributions`、`realyu_usage_billing_dedup`、`realyu_funding_requests`、支付审计、管理员审计和 383,991 行不可变快照兼容层。公告已读、removed member、关闭邀请和敏感 provider snapshot 目前是兼容存档，尚未伪装成原生运行时能力。历史数据层已经接全，真实模型、媒体、账单、调度倍率、成员 scope 和支付仍需要 `REAL_E2E` 验收。最新报告见 [`REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-AUTHORITATIVE-REPLAY-20261219.md)。
