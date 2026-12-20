# RealYu 平台额度运行时迁移审计

## 结论

当前工作树已经把 `user_platform_quotas` 的表结构、迁移 ETL 和逐列对账接入了 [New API](https://github.com/QuantumNous/new-api)。运行时还没有把这张表接到请求准入、结算累加、窗口重置、Redis usage cache 或后台 flusher。

这意味着 synthetic 数据库 rehearsal 可以证明字段没有静默丢失，不能证明切换后日、周、月平台额度会继续生效。该缺口属于 P0 运行时阻塞。当前不提交半成品业务代码，生产放行继续保持 BLOCKED。

本审计只读取本机已有源码和当前工作树，没有读取生产凭据，也没有写入 [RealYu API](https://api.realyu.fun) 或 [Sub2API](https://github.com/Wei-Shaw/sub2api) 数据库。

## 对照源

旧实现来自 [Sub2API](https://github.com/Wei-Shaw/sub2api) 的本机脱敏源码快照。

- [billing_cache_service.go](C:/srv/realyu-observability/research/sub2api-migration-20261010/sub2api/source/backend/internal/service/billing_cache_service.go)
- [user_platform_quota_flusher.go](C:/srv/realyu-observability/research/sub2api-migration-20261010/sub2api/source/backend/internal/service/user_platform_quota_flusher.go)
- [user_platform_quota_port.go](C:/srv/realyu-observability/research/sub2api-migration-20261010/sub2api/source/backend/internal/service/user_platform_quota_port.go)
- [user_platform_quota_repo.go](C:/srv/realyu-observability/research/sub2api-migration-20261010/sub2api/source/backend/internal/repository/user_platform_quota_repo.go)
- [gateway_usage_billing.go](C:/srv/realyu-observability/research/sub2api-migration-20261010/sub2api/source/backend/internal/service/gateway_usage_billing.go)
- [billing_cache.go](C:/srv/realyu-observability/research/sub2api-migration-20261010/sub2api/source/backend/internal/repository/billing_cache.go)

当前工作树的字段模型在 [model/user_compatibility.go](C:/srv/realyu-newapi-rebased-20261218/model/user_compatibility.go)，AutoMigrate 注册在 [model/main.go](C:/srv/realyu-newapi-rebased-20261218/model/main.go)。

## 旧运行时语义

### 额度记录

一条记录以 `user_id + platform` 唯一确定。日、周、月上限均为可空值。空值代表该窗口不限额，显式零代表立即耗尽。usage 和 limit 使用计费 quota 单位，窗口起点使用 Unix 时间。

旧实现把月窗口定义为起点后的 30 天滚动窗口。它不等同于自然月。日窗口按站点时区的当天起点计算，周窗口按站点时区的周一起点计算。

### 请求准入

标准余额模式在实际扣费前检查 user × platform 的三档窗口。任意一档满足 `usage >= limit` 就拒绝请求，并携带对应窗口的 `window_resets_at` 元数据。

订阅模式先检查订阅本身，平台额度检查被豁免。简单模式也不走平台额度检查。

准入读取遵循 Redis-first、数据库 fallback 的顺序。

1. 命中当前 schema 的 Redis entry 时直接判断三档 usage。
2. 发现日、周或 30 天窗口已过期时，本地先把对应 usage 视为零，并用新窗口起点覆盖缓存。
3. Redis miss 时通过 singleflight 合并数据库回源，回填完整 entry。
4. 数据库没有配置行时写入短 TTL sentinel。sentinel 的三档 limit 都为空，跨日时不刷新成长 TTL。
5. Redis 读取失败时只用数据库做一次检查，不写回缓存。数据库读取失败采取 fail-open，并记录告警，避免缓存故障演变成全站不可用。

窗口过期时不能先删除缓存再等待下次回源。旧实现专门改成原子覆盖，因为删除和并发累加交错会丢掉一笔 cost。

### usage 累加

请求成功结算后，标准余额模式才累加平台 usage。订阅消费不累加 user × platform quota。累加会同时更新日、周、月三档，窗口过期时先重置再累加。没有配置行时不新建行。

旧实现先同步写 Redis。同步写保证下一次准入立即看到最新 usage，把超支窗口限制在并发中的请求数量。启用 flusher 时，Redis 的当前绝对值进入 dirty set，再由后台批量刷回数据库。关闭 flusher 时，保留数据库同步或独立 goroutine 写入作为降级路径。

### flusher

flusher 的数据流是 `SPOP dirty keys → 批量 HGETALL → 绝对值快照 → 数据库覆盖写`。它不在内存中维护 delta。数据库写失败会把 key 放回 dirty set，FK 失败会记录并丢弃已经不存在的用户 key。每次刷新读取 Redis 的当前绝对值，重复执行不会重复累加。

后台任务具有批大小、刷新间隔、超时、最大批次数和指标。停止时会取消定时器并做最后一次刷新。

### 平台识别

旧实现由 `QuotaPlatform` 先处理强制平台路由，再处理 composite 解析，最后回退到 API Key 关联 Group 的 platform。这个平台标识必须在请求上下文中预先确定，并随异步 usage billing 输入传递。后台 worker 不能重新从丢失 ForcePlatform 的 context 推导平台。

### 团队 Key

平台额度的计费主体需要与实际资金 owner 一致。团队成员的 actor、任务 scope 和资金 owner 是不同概念。当前产品边界要求成员只能读取自己提交的任务，读取其他成员任务返回 404。平台额度实现不能因为读取身份是 member 就把 owner 的资金额度错误记到 member，反之也不能让 member 借用其他成员的额度。

## 当前 [New API](https://github.com/QuantumNous/new-api) 缺口

| 能力 | 当前状态 | 风险 |
| --- | --- | --- |
| 表结构和 AutoMigrate | 已有 `UserPlatformQuota`，字段可对账 | 只有存储，没有运行时效果 |
| 准入检查 | 未接入 `relay.PrepareRequestBilling` 或等价入口 | 达到日、周、月上限仍可能继续请求 |
| 窗口重置 | 没有日、周、30 天滚动月窗口的 runtime helper | 旧 usage 可能跨窗口继续阻断或被错误保留 |
| 平台识别 | 没有 `QuotaPlatform` 和异步 billing 输入字段 | composite、插件和强制平台可能归错平台 |
| usage 累加 | `service.SettleBilling` 没有 user × platform 累加 | 真实消费不会更新迁移过来的 usage |
| Redis cache | 没有 quota entry schema、sentinel、原子增量和 dirty set | 高并发准入会读不到最新 usage |
| flusher | 没有启动、停止、批量快照和失败回填逻辑 | 只写 Redis 会在缓存失效后丢历史 usage |
| 管理员更新 | 没有 quota 更新后的缓存失效或版本处理 | 管理员改限额后旧缓存可能继续生效 |
| 团队计费主体 | token actor、workspace owner 和 quota owner 没有统一契约 | 可能跨成员结算或错误限额 |

当前 `middleware/auth.go` 已经为团队 member Key 设置 member 的并发和 RPM 上下文。该逻辑不能直接当作平台额度 owner 逻辑，两个维度需要单独建模。

## 为什么不能提交半成品

1. 只加数据库检查而不加结算累加，旧 usage 会一直停留在迁移快照值，限额形同虚设。
2. 只写 Redis 而不做 flusher，Redis 重启、TTL 到期或切换节点后会丢失已消费额度。
3. 只写数据库而继续读取未失效缓存，管理员降额、窗口重置和并发请求会看到旧值。
4. 先删除过期缓存再等待回源，会与并发 increment 交错，导致 cost 永久丢失。
5. 把自然月当作旧的 30 天滚动月，会在月末和跨年时产生错误准入结果。
6. 把团队 actor 当作资金 owner，会把团队成员的消费写入错误用户，影响订单、返利和结算。
7. 在 worker 中重新推导平台，会丢掉强制平台和 composite 路由上下文，造成跨平台限额或漏限额。
8. 只测试单请求通过，无法发现重复 settle、重试换渠道、取消退款和缓存故障造成的双计或漏计。

## 完整实现清单

### 契约层

- 增加稳定的 quota platform resolver，覆盖 group platform、resolved target、强制平台、原生插件和 composite 路由。
- 在 `RelayInfo` 或等价 billing input 中保存已解析的平台，并在异步结算、任务回调和重试中沿用同一值。
- 明确额度主体使用 billing owner。actor 只用于团队任务访问控制和审计。

### 数据层

- 增加 `GetByUserPlatform`、`IncrementUsageWithReset`、`ResetExpiredWindow` 和 `BatchSnapshotUsage`。
- 所有重置和累加在事务中完成，使用行锁或等价原子更新。
- 保留空值不限额、零值耗尽、30 天滚动月和不创建缺失行的语义。

### 缓存层

- 定义带 schema version 的 entry，包含三档 limit、三档 usage 和三档 window start。
- 实现 cache miss 回源、sentinel、singleflight、短超时和 Redis 故障回退。
- 实现原子窗口覆盖和同步 usage increment。不能用 delete 作为窗口重置的唯一动作。
- 实现 dirty set、批量读取、失败回填和指标。

### 计费接入

- 在模型定价完成后、预扣费之前做标准余额模式的 eligibility 检查。
- 在最终 durable settle 成功后累加一次。重复 settle、重试和退款不能重复增加 usage。
- 订阅模式、免费请求和没有平台 quota 行的请求必须保持旧行为。
- 图片、视频、音频、任务和普通文本都必须走同一个平台额度入口。

### 管理和生命周期

- 管理员更新或重置平台额度后失效或覆盖缓存。
- 在服务启动时按配置启动 flusher，在停止时取消定时器并执行最后刷新。
- 记录 flush 延迟、失败、回填失败、FK 丢弃和 DB 写失败指标。

## 必须通过的验收用例

### 窗口数学

- 日窗口跨午夜清零，未跨午夜保持 usage。
- 周窗口从周一开始，周日到周一正确清零。
- 30 天滚动月在恰好 30×24 小时清零。
- 30 天减 1 纳秒仍保持旧 usage。
- 空窗口起点可以安全初始化，不能产生过去的 reset 时间。

### 准入和结算

- 日、周、月任一 usage 等于 limit 时拒绝，并返回对应 reset metadata。
- 三档全空时放行，显式零值时拒绝。
- 标准余额模式检查并累加，订阅模式跳过平台额度检查。
- 请求失败退款不增加 usage，重试换渠道只记录一次最终结算。
- 图片、视频、音频、任务和文本使用同一平台 resolver。

### 缓存和故障

- cache miss 只触发一次数据库回源，其余并发请求共享结果。
- Redis GET 失败时使用数据库一次检查，不写 sentinel。
- Redis SET 失败不阻断正常请求，同时留下指标和日志。
- 窗口过期覆盖缓存时，与并发 increment 不丢 cost。
- flusher 写库失败会回填 dirty set，重试后最终一致。
- flusher 重复刷新绝对值不会重复累加。
- Redis 重启后从数据库恢复 limits、usage 和 window start。

### 团队和安全

- 团队 owner Key 的 usage 归 billing owner。
- 团队 member Key 的 usage 归约定的资金 owner，actor 不得改变 owner。
- member 只能读取自己提交的任务，读取其他成员任务返回 404，且响应不泄露任务 ID。
- 普通用户错误、任务和 usage 响应不暴露供应商地址、凭据或内部签名。

### 数据对账

- 迁移快照中的每条 `(user_id, platform)` 逐列回读。
- Redis usage、数据库 usage 和 usage log 汇总在切换前一致。
- 切换窗口的 delta 迁移保留稳定 operation ID，重复执行幂等。
- 真实 [RealYu API](https://api.realyu.fun) 小样本账单与目标库逐笔相等。

## 当前放行判定

当前工作树通过字段迁移和 synthetic reconcile。平台额度运行时尚未实现，真实源快照、真实上游和真实账单也尚未接入本轮验证。该能力继续列为 P0 阻塞，不能因为 `user_platform_quotas_exact_match=true` 就放行生产切换。

本文件与以下门禁材料共同构成主线记忆。

- [初始需求对齐与进度](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-REQUIREMENTS-ALIGNMENT-STATUS.md)
- [主线工作区记忆](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-NEWAPI-MAINLINE-MEMORY.md)
- [数据库迁移运行手册](C:/srv/realyu-newapi-rebased-20261218/lab/REALYU-DB-MIGRATION-RUNBOOK.md)
