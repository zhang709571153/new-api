> **重验证说明（2026-12-19）** 该文档开头的“当前 3310 仍是 synthetic”属于早期审计历史，已被后文的 DC9 只读快照增补取代。当前 3310 已指向 `C:\srv\realyu-newapi-preview-1218\preview.db` 的 DC9 隔离目标。请以 [`REALYU-DC9-AUTHORITY-MANIFEST-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-AUTHORITY-MANIFEST-20261219.md)、[`REALYU-DC9-BRIDGE-SYSTEM-SMOKE-20261219.md`](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DC9-BRIDGE-SYSTEM-SMOKE-20261219.md) 和历史字段审计为当前结论。旧段落保留作事实漂移记录，不得作为现状判断。
# DC9 实际源库与迁移适配审计

## 结论

当前 `3310` 预览实例不能用于判断 DC9 迁移结果。它使用隔离的 `preview.db`，该库只有两条用户记录和两把 Key。原账号登录后看不到历史资料，是因为实际 DC9 数据从未进入这份预览库。

本机发现的 `C:\srv\realyu-newapi-releases\20260924-provider-2bc6a0e3\.lab\new-api.db` 也不能作为 DC9 现网源库。它是旧 Windows [New API](https://github.com/QuantumNous/new-api) 发布槽位留下的 SQLite 库，属于历史参考数据。维护记录显示 DC9 当前运行的是 [Sub2API](https://github.com/Wei-Shaw/sub2api) 五容器拓扑，包含 API、应用网关、PostgreSQL、Redis 和共享 Nginx/TLS 入口。实际生产数据位于 DC9 远端 PostgreSQL 和 Redis。

因此，迁移主线必须调整为以下顺序。

1. 从 DC9 PostgreSQL 建立只读一致快照
2. 从快照生成完整 Sub2API 业务导出和脱敏清单
3. 把真实快照导入隔离 New API 目标库
4. 用原用户、原 Key、团队和账务数据完成逐项对账
5. 通过登录与 API 冒烟后，才允许进入支付或真实上游调用阶段

在真实 DC9 快照完成前，不能宣布数据库迁移完成，也不能以 synthetic rehearsal 作为放行证据。

## 已核实的本地证据

### 旧 Windows 发布库

只读打开旧发布库后得到以下结果。

| 项目 | 结果 |
| --- | --- |
| 文件 | `C:\srv\realyu-newapi-releases\20260924-provider-2bc6a0e3\.lab\new-api.db` |
| SQLite 文件大小 | 137,261,056 bytes |
| journal mode | `wal` |
| `pragma integrity_check` | `ok` |
| 表数量 | 52 |
| `users` | 65 |
| `tokens` | 111 |
| `logs` | 31,389 |
| `quota_data` | 1,723 |
| `workspace_teams` | 3 |
| `workspace_members` | 34 |
| `workspace_personal_keys` | 64 |
| `user_subscriptions` | 10 |
| `billing_orders` | 16 |
| `channels` | 4 |
| `tasks` | 0 |

该库没有当前目标要求的完整 `pricing_site`、`registration_site`、`affiliate_ledgers` 和平台配额运行时数据。它适合做旧发布行为参考，不能替代 DC9 Sub2API 快照。

### 当前 3310 预览库

| 项目 | 结果 |
| --- | --- |
| 文件 | `C:\srv\realyu-newapi-preview-1218\preview.db` |
| `users` | 2 |
| `tokens` | 2 |
| `workspace_teams` | 1 |
| `workspace_members` | 1 |
| `workspace_personal_keys` | 1 |
| `affiliate_ledgers` | 0 |
| `user_platform_quota` | 0 |
| `subscription_orders` | 1 |
| `logs` | 1 |

这组数据是演练夹具。它只能验证认证、路由、错误脱敏和幂等迁移逻辑，不能证明 DC9 用户、Key、余额、团队、订单或返利的迁移正确性。

## 旧发布库与预览库的结构差异

旧发布库相对当前预览库多出以下有业务意义的表。

- `billing_orders`
- `channel_availability_metrics`
- `perf_metrics`
- `vendors`
- `welcome_browsers`
- `welcome_credits`
- `welcome_policies`
- `workspace_funding_migrations`
- `workspace_member_weekly_usages`
- `workspace_team_accounts`
- `workspace_member_opening_receipts`
- `weekly_release_receipts`

当前预览库相对旧发布库新增或改造了以下表。

- `affiliate_ledgers`
- `user_access_tokens`
- `user_allowed_groups`
- `user_platform_quota`
- `workspace_usage_attributions`

关键列也存在不兼容。例如旧发布库的 `workspace_members.weekly_quota` 与预览库的 `weekly_quota_limit`、`weekly_quota_used`、`weekly_reset_at` 语义不同。旧发布库的 `workspace_invites.code` 与预览库的 `code_encrypted` 也不能直接复制。旧发布库的 `user_subscriptions.workspace_team_id` 与预览库的 `team_id` 需要经过明确映射。直接替换数据库文件会留下结构缺口和账务语义错误。

## 为什么原账号登录后没有历史资料

当前预览服务使用的是 `C:\srv\realyu-newapi-preview-1218\preview.db`。该库只有两名用户和两把 Key，原 DC9 用户 ID、密码哈希、历史 Key、余额、团队和订单没有写入。因此登录链路即使本身正常，也只能看到夹具里的账户资料。

根因不是登录接口丢失一部分返回字段，而是迁移输入没有接入实际 DC9 数据源。此前的 `lab/migrate_sub2api_db.py` 设计为读取 Sub2API 快照 JSON 或 PostgreSQL DSN。它没有从旧 Windows SQLite 发布库自动发现或反向推导 DC9 数据，这也是只跑 synthetic rehearsal 后看不到真实账户的原因。

## DC9 快照与适配方案

### 1. 快照边界

- 在 DC9 PostgreSQL 上停止写入或进入受控维护窗口
- 建立 `REPEATABLE READ READ ONLY` 事务
- 用 `pg_dump --no-owner --no-privileges` 生成仓库外受控快照
- 同时导出迁移脚本需要的业务 JSON 清单
- Redis 只导出与计费窗口、幂等键、任务状态和缓存一致性有关的键空间摘要。缓存不能替代 PostgreSQL 真相源
- 图片、视频和音频工件单独记录对象存储清单、哈希、权限和过期时间

快照目录不能放进 git 工作树，报告只写路径、哈希、表行数、列清单和对账结果，不写密码、Key、Cookie、令牌或供应商凭据。

### 2. 输入完整性门禁

导入前必须确认以下源表或等价视图存在。表名若因版本差异变化，需要在 adapter 中登记明确映射，不能静默跳过。

| 领域 | 关键源对象 |
| --- | --- |
| 身份 | `users`、`realyu_legacy_identities`、`auth_identities`、`user_affiliates` |
| Key | `api_keys`、`realyu_key_scopes`、`realyu_personal_access` |
| 团队 | `realyu_teams`、`realyu_team_members`、`realyu_team_invites` |
| 订阅 | `subscription_plans`、`user_subscriptions`、`realyu_funding_subscriptions` |
| 钱包和订单 | `payment_orders`、`realyu_funding_requests`、充值及履约审计表 |
| 返利 | `user_affiliates`、`user_affiliate_ledger`、返利策略设置 |
| 用量 | `usage_logs`、团队用量历史和个人用量历史 |
| 平台额度 | `user_platform_quotas` |
| 图片批处理 | `batch_image_jobs`、`batch_image_items`、`batch_image_events` |
| 公告和站点 | `announcements`、已读表、注册入口与价卡站点配置 |
| 插件和上游 | 渠道、模型定价、任务插件、对象存储设置 |

任意 P0 表缺失、无法确定版本映射或存在无法解释的孤儿外键时，导入应停止并生成差异报告。

### 3. 目标导入

目标库先由当前 [New API](https://github.com/QuantumNous/new-api) 二进制执行完整 schema migration，再由 adapter 分阶段导入。

1. 身份和密码哈希，保留用户 ID、登录名、昵称、邮箱、角色、软删除状态和认证版本
2. Key，保留原 Key 字符串、ID、状态、有效期、额度、IP 白名单、模型限制和历史已用额度
3. 站点字段，分别写入不可变 `pricing_site` 与 `registration_site`
4. 订阅、余额、返利、订单和冻结额度，保持原始金额单位并记录转换因子
5. 团队、成员 Key、周额度、邀请码和分账归属
6. 历史用量、公告、兑换码和后台审计记录
7. 渠道、模型倍率和任务插件。支付凭据在隔离演练中保持脱敏

导入必须幂等。每个批次记录源快照哈希、映射版本、行数、主键范围和校验哈希。重复执行不得新增用户、Key、订单或返利账本。

## 必须通过的对账指标

| 领域 | 放行条件 |
| --- | --- |
| 用户 | 源与目标真实用户数量一致，保留软删除用户和原 ID |
| 登录 | 原用户名和邮箱登录均命中同一用户，原密码哈希可校验 |
| Key | 未删除客户端 Key 原串逐字一致，状态、额度、有效期和限制一致 |
| 余额 | 逐用户金额误差为零，单位转换有可追溯记录 |
| 团队 | 团队、成员、owner、成员 Key 和周限额逐项一致 |
| 订阅 | 计划、实例、开始结束时间、已用额度和剩余额度一致 |
| 订单 | 充值和订阅订单按交易号唯一匹配，状态与归因一致 |
| 返利 | 逐笔 ledger、冻结到期、返利率、邀请人和余额快照一致 |
| 用量 | 历史日志按用户、Key、模型、团队和金额汇总一致 |
| 平台额度 | 日、周、月上限、用量、窗口起点和删除状态一致 |
| 媒体任务 | 未完成任务、工件权限、过期时间和重试状态均有明确去向 |
| 插件 | 公开模型、图片、视频、音频和任务插件的路由及倍率一致 |

## 当前阻塞与下一步

| 优先级 | 阻塞 | 处理方式 |
| --- | --- | --- |
| P0 | 尚未拿到 DC9 PostgreSQL 的一致只读快照 | 通过 DC9 受控入口执行快照并保存哈希 |
| P0 | 当前 ETL 尚未接入 DC9 实际 schema 版本 | 先读取源 `schema_migrations` 和表清单，再实现版本化 adapter |
| P0 | 3310 使用 synthetic `preview.db` | 复制到新隔离目录后导入真实快照，禁止覆盖源库 |
| P0 | 原账号登录和原 Key 调用未在真实数据上验证 | 迁入后执行登录、`/v1/models`、文本、图片、视频、音频和任务冒烟 |
| P1 | Redis、对象存储和任务工件未纳入快照 | 记录缓存摘要、对象哈希和权限清单，再决定迁移或冷处理 |
| P1 | 旧发布 SQLite 与当前目标 schema 不同 | 仅作历史参考，禁止直接作为生产迁移输入 |

## 复核边界

本审计只读检查了本地旧发布 SQLite、当前隔离预览 SQLite、迁移脚本和 DC9 维护记录，没有修改 DC9、没有覆盖 `preview.db`、没有发起支付、没有消耗真实上游额度。真实 DC9 PostgreSQL 行数、返利账本、平台额度和未完成媒体任务必须在建立受控快照后重新统计。

## 2026-12-19 DC9 只读快照复核增补

### 快照状态

已在 DC9 PostgreSQL 上获取受控只读快照并保存在 `C:\srv\realyu-dc9-snapshots\dc9-postgres-20261219T074100Z`。本次快照包含 PostgreSQL custom dump、schema、业务 JSON 清单和脱敏 manifest。报告中只引用文件大小、SHA-256 和统计结果，不记录密码、Key、邮箱、订单号或供应商凭据。

- dump SHA-256 为 `70184d738feb694fafec078451e47d7f3c7224f8c4dc02bc562ef141b10feb60`
- schema SHA-256 为 `4af624a57f226f1fcdb4ec5ec1b2eec0bd481688d578ab912467934c4100578f`
- 业务清单 SHA-256 为 `45d5f91e417da660085c026c780a3381bcca7800c41ee257207928b8779cbf62`
- 快照采集发生在 `2026-12-19T07:43:30Z` 左右，业务清单随后完成

这份快照是当前迁移输入。旧 Windows SQLite 仍只作历史参考，3310 `preview.db` 仍是 synthetic 演练库，二者都不应被当作 DC9 数据源。

### 快照业务规模和空集门禁

快照清单统计到 500 个用户、667 个 API Key、7 个团队、61 个团队成员、269 个个人访问凭证、82 笔返利账本、127 笔支付订单、15 笔订阅订单、29 条订阅实例、8 条公告和 350k 级用量记录。`pricing_site` 全量非空，`registration_site` 有 281 条非空记录。`frozen_balance` 和 `user_platform_quotas` 当前均为空或全零，不能据此跳过对应字段，导入校验仍应确认空集和零值逐项一致。图片批处理任务与插件绑定表在该快照中为空，这表示没有待迁移的运行中媒体任务，不能证明插件运行时已经打通。

### 计划价卡复核

源快照存在两组历史团队价卡。个人和 IPLK 公开价卡包含 98、198、398、698、1398、2598 六档。主站和 IPLK 团队历史价卡另有 399、649、1249、1799、2299、3299 六档。前置脚本把所有可售价格放进一个集合，因发现 399 和 1799 等历史价格而阻断，这个判定不区分 `funding_scope`，不能直接作为上线结论。

必须采用版本化价卡策略。

1. 迁移历史订单和现有有效订阅时保留源计划 ID、金额、额度和开始结束时间，历史账单不能改价。
2. 新的公开团队产品按已经确认的六档团队套餐建模，价格和席位由有效的 `realyu_managed_plans` 配置决定。
3. 被停售的历史计划保留为不可售历史实体，不能因为前台隐藏而删除。
4. 价卡对账按站点、计费范围、计划身份和可售状态分组，不能只比较全局价格集合。
5. 任何计划 ID 重写都要有不可变的 source_plan_id 和订单快照映射，否则暂停导入。

当前快照有 10 条 active user subscription，其中 7 条仍指向旧团队价卡组。它们必须先按原订单快照保持运行时语义，不能在迁移时静默替换成新的六档价格。

### 当前 ETL 预演结果

`C:\srv\realyu-dc9-snapshots\20261219T0745Z\etl-dry-run-v2.json` 已能生成 493 个真实用户、667 个 Key、7 个团队、46 个未移除成员、82 笔返利、112 笔充值订单和 15 笔订阅订单的计划清单。剩余 7 个用户是 `realyu_native_teams` 对应的技术计费主体。它们不是可登录的下游用户，应以团队 owner 和分账关系记录在审计中，不能简单当作数据丢失。

预演仍记录 18 条 `user_allowed_groups` 行来自其中 6 个技术主体。它们应在兼容性报告中标记为预期过滤，并保证所有真实用户行的保留数量和校验哈希一致。技术主体映射需要包含源技术主体、目标团队和实际 owner，避免后续对账把预期过滤误判为缺口。

### 更新后的放行门禁

- P0 已解除：只读快照获取，哈希和业务清单已落盘。
- P0 未解除：真实快照尚未导入隔离 New API 目标库，原账号登录、原 Key、团队、余额和订单尚未在真实数据上验收。
- P0 未解除：价卡预演仍需按 `funding_scope` 和历史计划版本重构，旧团队价卡不能被全局价格集合规则误判或静默删除。
- P0 未解除：真实用户 493 加技术主体 7 的身份映射、Key 归属、团队 owner 和分账关系需要在目标库导入后逐项对账。
- P1：Redis 缓存摘要、任务工件和媒体运行时状态尚未形成同一快照证据。当前批任务和插件绑定为空，但上线前仍要验证运行时桥接能力。

### 回放与验收建议

隔离回放应以快照目录和清单哈希作为唯一输入。先执行目标 schema migration，再按身份、Key、团队、钱包、订阅、返利、订单、用量、公告、渠道和插件顺序导入。每批使用 source primary key 加 snapshot hash 作为幂等键，重复回放前后行数、金额汇总、状态分布、主键集合哈希必须一致。成功后再把同一目标库挂到 3310 的隔离服务，使用原用户名登录、读取原 Key 列表和团队列表，调用模型列表和一个低成本文本请求，最后才进入图片、视频、音频、任务和支付冒烟。

### 适配器覆盖矩阵（以当前脚本为准）

当前脚本的 apply 阶段只写入以下目标表：`options`、`users`、`user_allowed_groups`、`user_platform_quotas`、`affiliate_ledgers`、`two_fas`、`subscription_plans`、`workspace_teams`、`tokens`、`workspace_personal_keys`、`workspace_members`、`workspace_invites`、`user_subscriptions`、`top_ups`、`subscription_orders` 和 `redemptions`。这组表覆盖了登录、Key、团队、钱包、订阅、返利和兑换码的第一阶段主路径，但不能代表 PostgreSQL 149 张源表的逐列迁移。

以下源对象在快照中存在，当前脚本只读取或转换部分字段，尚未形成等价目标存储。`announcement_reads` 没有写入目标，公告转换只处理 active 记录，历史 inactive 公告和用户已读状态会丢失。`usage_logs`、`usage_billing_dedup`、`audit_logs`、监控聚合表、工单表和若干运维表没有进入 apply。`channels`、`accounts`、`channel_model_pricing` 和 `channel_pricing_intervals` 主要被压缩进 options 的模型路由和价卡 JSON，不能证明供应商渠道每列都可恢复。`realyu_legacy_*` 及采购、任务、对象存储相关表也需要单独决定实时迁移、冷归档或重建。

因此字段迁移验收应分成三类并在报告中明确标记。

- **P0 核心运行态**：身份、登录哈希、用户站点字段、API Key 全字段、钱包余额、返利账本、团队 owner/member/key、有效订阅、订单状态和唯一归因、模型价卡、公开路由。缺任意一项都不能切换。
- **P1 用户可见历史态**：历史公告全文和已读状态、兑换码、历史用量明细、后台返利视图、订单退款与查单审计、媒体任务工件权限。需有目标表或不可变冷归档索引，不能静默丢弃。
- **P2 派生/运维态**：监控 rollup、缓存、运行指标、旧审计日志和可从主表重建的聚合。可重建或冷存档，但必须在快照 manifest 记录行数、哈希和恢复策略。

当前 `realyu_legacy_*`、`usage_logs` 和 `usage_billing_dedup` 已有非零行，不能按空表处理。目标若暂不承载这些表，必须把源 dump 保留为只读归档，并在迁移审计中给出可回放的表级 checksum 和查询入口。

### 进一步发现：设置、账单状态与账号级调度

`settings` 表有 365 个键。ETL 当前只生成 42 个目标 options。源站点、注册、微信/支付宝可见方式、余额支付、订阅开关、邮件验证、模型广场、最小充值和注册分组等公开开关必须逐项映射。SMTP、OAuth、通知投递和其他凭据类键不得直接写入报告或普通 options，需使用目标环境的 secret 注入和脱敏策略。`--preserve-payment-gateways` 当前只避免清空少数目标键，不负责从源设置复制支付凭据。

`payment_orders` 的源状态有 `COMPLETED`、`CANCELLED` 和 `EXPIRED`。当前 ETL 将后两者都归并为目标 `expired`，而目标订单表没有 source status、provider snapshot、退款字段或重复回调审计字段。订单计数一致不代表支付语义一致。迁移时应新增订单历史扩展或只读兼容表，保留源状态、支付渠道快照、退款状态、provider instance、时间戳和幂等字段，严禁把生产凭据写入普通日志。

`accounts` 的 114 条非删除记录全部有账号级 `concurrency`，有 3 个非 1.0 `rate_multiplier`，同时包含限流窗口、临时不可调度、overload 和错误状态字段。当前渠道转换主要映射平台、模型、优先级、权重和启停，未形成账号级并发、等待队列、冷却、毛利倍率的等价运行时。若切换后由 New API 直接承接这些账号，必须先补齐调度/计费语义或保持旧内核承接。

`realyu_funding_requests` 的 23,765 条记录以及 `realyu_usage_attribution`、`usage_billing_dedup` 和 `usage_logs` 没有进入当前业务 JSON 或 apply。它们直接关联预扣 hold/capture/release、团队分账、请求指纹幂等和真实成本明细。隔离 ETL 的核心资产对账通过后，仍不能宣布账务逐列迁净。
