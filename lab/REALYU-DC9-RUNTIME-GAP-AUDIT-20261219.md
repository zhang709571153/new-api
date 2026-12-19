# DC9 运行时语义与 New API 缺口审计

更新时间为 2026-12-19。本文只读核对 [Sub2API](https://github.com/Wei-Shaw/sub2api) 源代码、[New API](https://github.com/QuantumNous/new-api) 候选工作树和 DC9 PostgreSQL/Redis 的实际状态。没有修改数据库，没有发起真实模型、支付或媒体请求，也没有输出账号凭据、令牌或 Redis 值。

## 结论摘要

本次核对把四个此前笼统称为“迁移缺口”的项目拆成了数据缺口、运行时缺口和当前是否有用户受影响三层。结论如下。

| 能力 | DC9 当前数据 | 候选 [New API](https://github.com/QuantumNous/new-api) 状态 | 当前切换分级 |
| --- | --- | --- | --- |
| `user_platform_quotas` 日、周、月平台窗口 | 当前复查为 0 行。此前一次瞬时只读读数曾返回 1 行，随后复查和一致性快照均为 0。Redis 仅观察到少量 quota 模式键，不能据此认定存在有效配额 | 只有兼容表结构和字段，准入、窗口重置、Redis 权威缓存、dirty flusher 尚未接入 | **P1**。当前快照没有用户被该表限制。若冻结快照出现非空行，或上线承诺启用该功能，立即升级为 P0 |
| `frozen_balance` 与图片批处理 hold/capture/release | `users.frozen_balance` 总和为 0，非零用户为 0。`batch_image_jobs`、`batch_image_items`、`batch_image_events` 都是 0 行。当前没有在途冻结金额需要迁移 | 候选只保存兼容字段，普通扣费没有批处理 hold 生命周期 | **数据迁移 P2**。若切换后继续开放批处理图片或等价异步任务，新增请求的资金安全是 **P1**，必须先完成或明确关闭入口 |
| 账号并发、等待队列、冷却和临时不可调度 | `accounts` 149 行，113 行为 active 且未删除。113 行都有正并发上限，其中 70 行可调度，43 行手动不可调度。历史字段中有 8 行 `rate_limited_at`、12 行 `temp_unschedulable_until`。当前 active 且未删除的行没有未来冷却时间，但 Redis 仍有并发和等待模式键 | 有用户级并发以及 Channel 的 status、weight、priority。没有 Sub2API 账号级槽位、账号等待计数、短冷却、overload/temp-unschedulable 组合语义 | **P0**。这是当前真实账号池的调度和容量控制，不能用 Channel weight 直接替代 |
| 成本倍率和毛利保护 | 149 行账号中 3 行 `rate_multiplier` 不是 1.0。它们有 88 条历史 usage log，合计 `actual_cost` 约 2.542857。所有 group 的 `profit_control_enabled` 为关闭，利润下限和安全缓冲均为 0 | 候选没有账号级 `rate_multiplier` 和原利润门。已有的 group ratio 或用户折扣不能代表账号成本倍率 | **账号成本倍率 P0**。显式利润门当前为 dormant，按 **P2** 保留字段并加禁用状态回归。启用利润门前必须补运行时 gate |

`rate_multiplier` 和利润保护不是同一个概念。前者已经作用于少数真实账号的成本与账单，后者是按分组决定是否拒绝高成本账号的额外安全门。迁移时不能因为利润门关闭而丢失账号成本倍率。

## 只读数据证据

### DC9 源库

只读连接使用 DC9 主机 `144.34.156.127` 的生产 PostgreSQL 容器。统计来自当前读数，历史一致性快照的计数可能因站点仍在运行而变化。此前的 [DC9 源只读审计](C:/srv/realyu-newapi-rebased-20261218/lab/artifacts/dc9-source-readonly-audit-20261219.md) 已记录一份 MVCC `pg_dump` 快照。正式迁移应以冻结窗口的快照为唯一输入，不应混用实时查询和 synthetic `preview.db`。

当前本次复查的摘要如下。

- `users` 499 行，余额合计约 2974.0029，`frozen_balance` 合计为 0，非零冻结用户为 0。
- `user_platform_quotas` 0 行，配置上限和 usage 均为 0。
- `accounts` 149 行。状态为 active 118、disabled 13、error 3、inactive 15。active 且未删除 113 行，其中 70 行 `schedulable=true`，43 行 `schedulable=false`。
- `accounts` 的并发上限均为正数。分布包括 2、3、4、5、6、8、10、12、15、16、20、30、50 和 500。30 和 500 的账号数量较多，说明它不是仅用于测试的空字段。
- `accounts` 全表有 8 行保存过 `rate_limited_at`，8 行有 `rate_limit_reset_at`，12 行有 `temp_unschedulable_until`，4 行有 session window 字段。当前 active 且未删除的账号没有未来的 rate limit、temp unschedulable 或 overload 时间，但这些字段仍属于账号状态的一部分，不能迁移时丢掉。
- `groups` 178 行。日、周、月限制字段分别有 2、63、2 行非空。它们属于 group 或订阅窗口，不能与当前为空的 `user_platform_quotas` 混为一谈。
- `groups.allow_batch_image_generation` 当前为 0 行。图片能力字段仍有非空配置，因此不能把“没有批处理在途任务”解释成“图片能力已经可以安全开放”。
- `user_affiliate_ledger` 82 行，历史返利仍需按流水迁移。它与本文四项运行时语义相互独立，不能以当前汇总额度为零跳过历史账本。
- `usage_logs` 约 35 万行，覆盖文本、图片和视频。所有 usage log 当前都有 `account_id`。其中非 1.0 账号有 88 条 usage log，说明账号成本倍率有真实历史影响。

Redis 只做模式计数，没有保留键名和值。当前观察到包含 `concurr` 的键 8 个、`wait` 的键 1 个、`quota` 的键 2 个、`billing` 的键 3 个。没有观察到 `cool`、`margin` 或 `profit` 模式键。模式计数只用于判断“运行时确实有缓存活动”，不用于推断配额或利润状态。正式冻结必须对指定命名空间做一次带时间戳的计数和快照校验。

### 数据新鲜度与冻结规则

此前完整性快照记录了 `user_platform_quotas` 最早一次探测短暂读到 1 行，之后复查、导出清单和 `pg_dump` 都为 0。这个现象不能被简单解释为字段永远为空。正式切换需要做到以下几点。

1. 先停止会写账单、配额、账号状态和任务状态的 worker，或由运维提供可证明的冻结窗口。
2. 对源库执行两次只读计数，并核对一致性快照内的表计数。两次不一致时继续排查，不能直接使用较小值。
3. 快照中保留 `users`、`api_keys`、`accounts`、`groups`、`account_groups`、`usage_logs`、`user_affiliate_ledger`、订单、公告和所有任务相关表。目标没有等价运行时表的源表必须进入只读归档。
4. Redis 只作为运行时校验材料，不能替代 PostgreSQL 快照。需要保留活跃槽位、等待计数和配额 dirty set 的摘要，以便判断切换瞬间是否有未落库状态。

## 四项能力在旧站的真实语义

### 1. `user_platform_quotas`

旧实现把一条记录定义为 `user_id + platform` 唯一行。日、周、月上限可为空，空值表示该窗口不限制。显式零表示立即耗尽。月窗口是从 `monthly_window_start` 起算的 30 天滚动窗口，不能按自然月实现。请求准入在标准余额模式下检查三档窗口，任一档达到上限就返回 429 和该窗口的重置时间。订阅模式走订阅自身额度，跳过这个 user × platform 检查。

usage 结算先在 Redis 中原子更新当前绝对 usage 和窗口起点，然后把 key 放入 dirty set。后台 flusher 以 `SPOP dirty → 批量读取当前快照 → DB 覆盖写` 的方式持久化，不使用进程内 delta。数据库写失败会把 key 放回 dirty set。重复刷新同一绝对值不会重复累加。窗口过期需要原子覆盖，不能先删除缓存再等待回源，否则并发请求可能丢成本。

当前 DC9 没有有效的 `user_platform_quotas` 行，因此这项能力在本次快照没有直接用户影响。候选工作树的 `UserPlatformQuota` 只完成了兼容字段和 AutoMigrate。它属于迁移定制能力，不能等同于 [New API](https://github.com/QuantumNous/new-api) 的普通 `Quota` 或 group ratio。

当前处理建议如下。

- 把当前“空表”作为数据事实迁移并对账，不能把运行时实现伪装成已完成。
- 在目标保留表和字段。后台管理入口、请求准入和结算入口在功能启用前完成，或在配置中明确关闭并加空表回归测试。
- 如果冻结快照重新出现任何 `(user_id, platform)` 行，准入、窗口重置、Redis cache、flusher 和团队资金 owner 归属全部恢复为 P0 阻塞项。

### 2. `frozen_balance`、hold、capture、release

旧批量图片流程的 `frozen_balance` 是资金保留状态。创建作业时 hold 会减少可用余额并增加冻结额。成功结算时 capture 按实际成本扣减冻结额并退回未使用部分。失败、取消、超时和无法提交上游时 release 全额归还。三个动作使用稳定 request ID 和请求指纹去重，重复回调不能重复移动余额，指纹冲突需要拒绝。重启恢复还要扫描处于 reserved 或 submitted 中间状态的作业，确保只 release 一次。

候选 [New API](https://github.com/QuantumNous/new-api) 仅保留 `users.frozen_balance` 兼容字段。普通请求的 `Quota` 预扣并不实现批处理 hold 生命周期。候选没有源站 `batch_image_jobs`、hold ledger 和对应状态回调时，不能宣称异步图片任务账单等价。

DC9 当前没有冻结余额和批量图片历史，数据迁移本身不构成切换阻塞。后续是否开放批处理图片要单独做产品开关决策。若开放，必须先完成以下最小链路。

- 创建任务时 hold 与余额变更同事务提交。
- capture 使用实际成本，确保实际成本不超过 hold。
- 失败、取消、超时和重启恢复走幂等 release。
- 任务 owner、团队 funding owner、成员 actor 和工件权限分开校验。
- 对外状态不暴露供应商地址、凭据、内部签名或未脱敏工件 URL。

### 3. 账号并发、等待队列和冷却

这是 [Sub2API](https://github.com/Wei-Shaw/sub2api) 账号池的容量和稳定性控制。它与用户并发是两个维度。

- 账号槽位用 Redis 有序集合保存，Lua 脚本原子检查并发上限后占槽。默认槽位 TTL 为 15 分钟，释放时按 request ID 删除。
- 用户槽位也存在，用于限制同一用户的整体并发。
- 账号和用户各有等待计数器。超过槽位时先加入等待队列，队列有独立上限和 TTL。队列计数进入活跃索引，避免清理 worker 漏掉仍有等待的账号。
- `rate_limit_reset_at`、`overload_until` 和 `temp_unschedulable_until` 是调度过滤条件。当前时间没有超过 reset 前，账号不进入可调度池。临时不可调度还带原因，通常用于 token refresh retry、上游 429、过载或短冷却。
- 选号时还会检查账号状态、过期策略、分组绑定、优先级、负载因子和账号级并发。释放槽位、等待结束或冷却到期后，活跃索引需要及时修正。

候选 [New API](https://github.com/QuantumNous/new-api) 的用户级并发上下文可以复用一部分保护逻辑，Channel 的 status、weight、priority 也可以复用路由排序。它们没有账号级槽位、账号等待队列、临时不可调度原因、rate limit reset 和 overload 的组合语义。把 149 个 Sub2API 账号直接展平为 Channel 会失去这些状态。

DC9 当前 active 且未删除账号中有 113 行并发上限，70 行可调度，43 行手动暂停。即使当前时刻没有 active 账号处于未来冷却，这仍是每次模型请求都要经过的账号池规则。删除它会导致上游单账号过载、429 重试风暴、粘性会话失效和请求耗时变化，因此列为 P0。

### 4. 成本倍率和利润保护

旧站账号的 `rate_multiplier` 是上游账号成本侧倍率。它参与成本和结算计算，不代表用户看到的 group 折扣。当前 DC9 有 3 个非 1.0 倍率账号，且这些账号实际出现 88 条 usage log。目标必须保留该倍率并在真实账单中验证，否则少数账号的毛利会被静默放大或压缩。

利润保护是另一层显式 gate。请求进入标记的 token 路径后，旧实现按 group 的用户倍率、高峰倍率、`profit_min_margin` 和 `profit_safety_buffer` 算出阈值，再对最新账号倍率做终检。账号倍率无效或超过阈值时拒绝该账号，避免选中会造成负毛利的供应商。快照刷新失败按旧实现 fail-open，但要记录可观测性指标。

DC9 当前所有 group 的 `profit_control_enabled` 都为关闭，利润下限和安全缓冲为零。因此显式利润门在本次快照没有活跃拦截。它仍然是源表字段，不能因为当前关闭就删除。切换时至少要做到以下几点。

- P0 迁移并使用账号 `rate_multiplier`，并将它纳入实际账单对账。
- P2 保留利润门字段、禁用状态和配置读写。上线回归要证明禁用时不会误拦截。
- 如果上线前打开任一 group 的利润门，立即把利润 gate 升级为 P0，并完成候选账号刷新、阈值计算、槽位后终检和 fail-open 指标测试。

## 与候选 New API 的能力边界

| 旧站概念 | 候选已有能力 | 仍缺的等价语义 |
| --- | --- | --- |
| 用户基础余额和扣费 | `User.Quota`、BillingSession、普通预扣 | 平台三窗口、Redis authority、flusher |
| user × platform quota | `UserPlatformQuota` 兼容模型 | 请求准入、结算累加、窗口 reset、团队 owner 归属 |
| 批量图片 hold | `FrozenBalance` 兼容字段 | hold/capture/release、任务回调、重启恢复、工件权限 |
| 账号路由 | Channel status、weight、priority、auto-ban | 账号槽位、等待队列、冷却、临时不可调度原因、账号倍率 |
| group ratio | 用户组与 group ratio | 账号成本倍率和利润 gate |

因此，New API 原生 UI 或 Channel 表可以作为管理和展示父版本。后端核心语义不能仅靠前端适配或字段复制完成。

## 迁移与验收建议

### P0 阻塞项

1. 以 DC9 冻结 `pg_dump` 为唯一输入，修复原账号登录后空数据的问题。目标导入后先核验用户、API Key、账号、分组、账户绑定、usage log、返利账本、订单、公告和已读关系。
2. 迁移并运行账号级并发 gate、等待计数和冷却过滤。若短期不能在 New API 中实现，受影响的模型路由必须继续走 Sub2API 账号池桥接，不能静默退化为 Channel 直连。
3. 保留并接入账号 `rate_multiplier` 到成本计算和真实账单。使用 1.0、0.4、0.5693 三类账号做隔离冒烟，并核对 usage log、用户扣费和供应商成本。
4. 在普通 Key、团队 owner Key、团队 member Key 上验证 funding owner、actor、并发槽位、账单归因和任务可见范围。member 只能读取自己提交的任务，读取其他成员任务返回 404。

### P1 阻塞项

1. 如果上线保留 user × platform quota 功能，接入准入、滚动 30 天窗口、Redis 原子递增、dirty flusher 和管理员改额缓存失效。当前空表只允许把它从本次数据切换 P0 降级为 P1。
2. 如果上线保留批量图片或异步媒体任务，接入 hold、capture、release 和重启恢复，并将入口置于完成前的硬开关之后。
3. 对账号 429、过载、token refresh retry 和短冷却做 failover 与恢复测试，确保旧账号池的可用性曲线不变。

### P2 保留项

1. 维持 `frozen_balance`、利润门和源站账号状态字段的只读审计映射。当前快照为空或关闭的字段不能在表结构中删除。
2. 把显式利润门保持关闭并增加配置回归。以后打开时自动触发重新验收，不允许依靠默认值悄悄改变调度。
3. 将 DC9 原始表和迁移 manifest 存为受限只读归档，避免目标库为了适配 New API 而丢失无法立即运行的历史字段。

## 严格冒烟测试矩阵

### 配额

- 日、周、30 天滚动月分别在边界前、恰好达到和跨窗口后验证准入。
- Redis 命中、miss、短暂故障和数据库回源分别验证。窗口覆盖必须与并发 increment 不丢 cost。
- flusher 重复刷新不重复累加，数据库写失败会回填 dirty set，停止服务会做最后刷新。
- 无配置行、空上限和显式零上限分别验证。

### hold

- 并发 hold 不能超出可用余额。
- capture 实际金额低于 hold 时只退差额，重复 capture 只生效一次。
- 失败、取消、超时和重启恢复只 release 一次。phantom release 不能增加余额。
- request ID 或 payload 指纹冲突必须拒绝。

### 账号池

- 账号槽位达到上限后进入等待队列，队列上限、TTL、释放后唤醒和超时清理都要验证。
- account、user 和 API Key 三层槽位同时生效，重复 request ID 不得占用两个槽位。
- rate limit reset、overload、temp unschedulable 和手动 schedulable 组合分别验证。
- 429、token refresh retry 和上游恢复后账号应按旧规则回到候选池。

### 账单和利润

- 同一请求在 1.0、0.4、0.5693 账号上路由时，用户扣费、usage log、供应商成本和毛利计算逐笔相等。
- 利润门关闭时不得误拦截。打开后用阈值边界、无效倍率和快照刷新失败验证拒绝或 fail-open 语义。
- 普通 Key、团队 owner Key、团队 member Key 的 actor、funding owner、订单归因和可见范围逐项对账。

本审计完成的是只读语义和数据事实核对。它不代表迁移已经完成，也不替代冻结快照导入、目标逐表对账或真实端到端验收。
