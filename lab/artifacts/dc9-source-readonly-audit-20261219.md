# DC9 实际源库只读审计与快照（2026-12-19）

## 结论

3310 之前使用的是隔离预览库，不能代表 DC9 数据。当前本机能定位到的首个真实、非空 RealYu/New API 账本是
`C:\\srv\\realyu-newapi-releases\\20260924-provider-2bc6a0e3\\.lab\\new-api.db`。
维护文档把该发布目录标记为实际运行目录，发布记录也说明该目录包含线上账本。服务和计划任务当前处于停止状态，因此仅凭本机现场还不能把它等同于此刻 DC9 在线实例。上线迁移前必须让 DC9 的运行库路径或一份新鲜 SQLite Online Backup 与本报告的源哈希对齐。

已使用 SQLite read-only connection 的 Online Backup API 生成一致性快照，没有写入源库，也没有读取或输出密码、API Key、session token、邮箱和姓名。

- 源库：[new-api.db](C:/srv/realyu-newapi-releases/20260924-provider-2bc6a0e3/.lab/new-api.db)
- 快照目录：[20261219T073523Z](C:/srv/realyu-dc9-snapshots/20261219T073523Z)
- 快照库：[snapshot new-api.db](C:/srv/realyu-dc9-snapshots/20261219T073523Z/new-api.db)
- 脱敏清单：[manifest.json](C:/srv/realyu-dc9-snapshots/20261219T073523Z/manifest.json)
- 源库 SHA-256：`a5c972d8bb769f662380f25141274597db45e2e6ce508ce1593000f20c591e8c`
- 快照 SHA-256：`d336a90848f4cc19c1b6cce1c574964633261ee59da5e1e6de7df2b033ad5d61`

## 一致性结果

| 检查 | 结果 |
|---|---|
| journal mode | `wal` |
| SQLite integrity_check | `ok` |
| foreign_key_check | 0 条违规 |
| 源表数量 | 51 |
| 源文件大小 | 137,261,056 bytes |
| 快照文件大小 | 137,277,440 bytes |
| 源库最近文件修改时间 | 2026-10-10 05:26:36（本机时间） |
| 当前本机 API 监听 | 18300/18301 未监听，计划任务 Disabled |

数据库 pragma 中 foreign_keys 当前为 0，但检查未发现现存外键违规。目标迁移必须在事务中开启约束并做迁移后逐表校验。

## 关键业务数据规模

| 领域 | 表及数量 |
|---|---:|
| 账号与 Key | `users` 65，`tokens` 111，`user_sessions` 199 |
| 用量与账单 | `logs` 31,389，`quota_data` 1,723，`subscription_pre_consume_records` 24,841 |
| 套餐与订阅 | `subscription_plans` 7，`user_subscriptions` 10，`billing_orders` 16 |
| 团队 | `workspace_teams` 3，`workspace_members` 34，`workspace_personal_keys` 64，`workspace_member_weekly_usages` 63 |
| 供应商与模型路由 | `channels` 4，`abilities` 36，`perf_metrics` 646 |
| 运维审计 | `audit_logs` 3,254，`system_tasks` 4,769，`weekly_release_receipts` 1 |
| 欢迎额度 | `welcome_browsers` 46，`welcome_credits` 46，`welcome_policies` 1 |

关键状态分布如下。

- 用户：53 个启用，12 个停用。角色分布为普通 62、管理员 2、超级管理员 1。
- Token：91 个状态 1，20 个状态 2。所有 111 条记录均有 `remain_quota`、`used_quota` 和 `workspace_user_id` 字段值。部分 `remain_quota` 为负数，需要按源账本原值保留并在迁移后对账。
- 订单：16 条个人订单，其中 12 条 `pending`，4 条 `wallet_credited`。这些 pending 订单不能在迁移时自动标记成功或退款。
- 订阅：7 条计划中 6 条启用，10 条用户订阅中 7 条 active、3 条 cancelled。
- 预扣：24,266 settled、574 refunded、1 consumed。必须保持 request_id 幂等关系，不能只迁用户余额。
- 团队：3 个团队、34 个成员、63 条周用量。团队 owner 和 member 的 `team_id`、`user_id`、`token_id` 关联必须保留。
- 媒体任务：`tasks`、`task_plugins`、`midjourneys` 都是 0 行。当前源库没有历史媒体任务可用于恢复测试，真实长任务要在隔离副本新建样本后验收。

## 源库现有字段与缺口

### 已存在并需要原样保留

`users` 已包含 `username`、`display_name`、`quota`、`used_quota`、`aff_code`、`aff_count`、`aff_quota`、`aff_history`、`inviter_id`。当前 `aff_count` 与 `aff_quota` 汇总为 0，但 `aff_history` 和 inviter 字段仍属于历史契约，不能因为当前为空就删除。

`tokens` 已包含状态、剩余额度、已用额度、模型限制、分组、过期时间以及 `workspace_user_id`。原始 Key 不能在报告中出现，迁移时须在隔离目标内保留可验证的哈希/值一致性。

团队相关表已同时存在 owner、member、personal key、weekly usage、invite 和 funding migration。成员访问隔离必须以服务端授权测试验证，不能只看前端页面。

### 当前源库没有的表或字段

以下表在该源库不存在，不能假设它们已有历史数据。

- `announcements`、`announcement_reads`
- `affiliate_ledger`、`affiliates`
- `user_platform_quotas`

`users` 也没有 `registration_site` 字段。若 DC9 现网确实要求注册站点，必须从另一份 Sub2API 源快照或配置/审计数据补齐来源，再迁移到目标表。

源库也没有可见的 `frozen_balance` 表或字段，只有普通用户 `quota`、订阅预扣和 workspace funding 字段。冻结余额语义不能凭空从当前账本推导，需要继续核对 DC9 Sub2API 原始库或业务代码。

## 对迁移的直接影响

1. 不能把当前 3310 的 synthetic rehearsal 结果作为迁移验收。必须用本快照初始化隔离目标，再核对 65 个用户、111 个 Token、余额、日志、订单、订阅和团队关联。
2. 目标数据库要先执行 schema migration，再按依赖顺序迁移 users → tokens/sessions → quota/logs → plans/subscriptions/orders/pre-consume → workspace → options/channels/abilities → audit/system tasks。
3. `billing_orders` 中 12 条 pending 订单、`subscription_pre_consume_records` 中 1 条 consumed 及负 Token 余额需要逐条生成对账清单，禁止迁移脚本擅自修正状态或金额。
4. 迁移完成后要用原账号密码或原 Token 在隔离目标核对登录、用户资料、Key 数量、个人余额、团队 owner/member 可见范围、订单/订阅视图。若原密码不可用于本地验证，应由用户提供一次测试账号凭据，或用源库已有 Key 做 API 级验证，报告不得保存凭据。
5. 由于本机服务停止且源文件时间为 2026-10-10，必须先确认它就是 DC9 当前账本。若 DC9 仍在运行或有更晚的 DB，应从 DC9 停止写入窗口执行 SQLite Online Backup，并重新生成 manifest。不能把旧发布目录直接当作最新生产数据。

## 下一步建议

- 先完成 DC9 运行库确认。将 DC9 上实际 `new-api.db` 的路径、大小、mtime、SHA-256 和 `integrity_check` 回读到同一份 manifest，禁止凭文件名判断。
- 以快照库为输入，生成隔离迁移目标，不覆盖 `preview.db` 之外的任何库。
- 迁移脚本增加源/目标的逐表计数、主键范围、用户/Token 映射、订单状态、预扣状态、团队关系和聚合额度对账。所有 mismatch 先阻塞，不自动忽略。
- 再做五类普通/团队 Key 后端冒烟。模型调用与真实计费要在用户确认预算、上游和测试 Key 后执行。

本报告是只读探底结果，不是上线放行结论。当前源库身份和数据新鲜度未完成 DC9 现场确认，迁移也尚未应用到 3310。

## DC9 现场数据库已确认（后续核查）

在完成本机发布库审计后，又通过既有 DC9 维护通道执行了只读核查。DC9 当前运行的是 PostgreSQL 生产容器，数据库为 `realyu_production`。本段结果优先级高于前面的本机 SQLite 发布目录盘点。

- DC9 主机：`144.34.156.127`，生产容器为 `realyu-prod-g20261018t085724z-aa582abb-postgres-1`
- 数据库大小：1,362,106,047 bytes
- [DC9 pg_dump 数据快照](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/realyu_production.dump)，84,744,738 bytes，SHA-256 `70184d738feb694fafec078451e47d7f3c7224f8c4dc02bc562ef141b10feb60`
- [DC9 schema 快照](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/schema.sql)
- [DC9 脱敏 manifest](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/dc9-redacted-manifest.json)

本次使用 `pg_dump` 的 MVCC 一致性读取从运行中的 PostgreSQL 流式导出，没有在 DC9 远端写入文件或修改数据。导出文件含生产敏感数据，仅限隔离迁移使用，不能提交仓库或打印内容。

### DC9 与本机旧发布库的差异

| 项目 | DC9 PostgreSQL | 本机旧 SQLite 发布库 |
|---|---:|---:|
| 用户 | 500 | 65 |
| API Key | 667 | 111 |
| 用量日志 | 350,593 | 31,389 |
| 返利账本 | 82 | 不存在 |
| 公告 | 8 | 不存在 |
| registration_site 非空 | 281，5 个入口 | 字段不存在 |
| user_platform_quotas | 0（初查瞬时读到 1，复查与 pg_dump 为 0） | 表不存在 |
| funding requests | 23,765 | 不存在 |
| usage attribution | 143,978 | 不存在 |
| 真实付款订单 | 127 | top_ups/subscription_orders 均为 0 |
| 媒体批处理历史 | batch image 三表均 0 | tasks/task_plugins/midjourneys 均 0 |

这解释了原账号登录 3310 后没有历史资料。3310 使用的是 synthetic `preview.db`，之前没有接入 DC9 PostgreSQL，也没有接入本机旧发布库。

### DC9 真实能力与迁移优先级

- `users` 已有 `registration_site`、`pricing_site`、`frozen_balance`。非空注册入口 281 条、5 个不同入口，必须按实际值原样迁移。
- `user_affiliate_ledger` 有 82 条流水，`accrue` 41、`transfer` 41。`user_affiliates` 有 259 条，53 条带 inviter。当前汇总返利额度为 0，仍要迁 ledger、归因和历史快照，不能用汇总为零来跳过历史。
- `user_platform_quotas` 在 DC9 初次只读探测瞬时返回 1 条，随后复查和 `pg_dump` 一致快照均为 0。最终迁移输入按 0 行处理，但正式冻结窗口仍要重复查询并把“初查 1、复查 0”的现象记入审计，避免把短事务或并发测试数据漏掉。若冻结快照重新出现非空记录，必须恢复日/周/月准入、窗口重置、缓存和持久化阻塞。
- `realyu_funding_requests` 有 23,765 条，其中 settled 23,106、refunded 202、reserved 457。457 条 reserved 发生在 2026-10-15 至 2026-10-16，属于实际在途预扣/资金归属状态。迁移前要逐条确认这些是否已过期、是否对应活跃请求，不能直接清零。
- `accounts` 有 149 条，118 active、73 schedulable，8 条带 rate limit 时间，12 条带临时不可调度时间。账号级并发、冷却与临时停用在 DC9 真实源中确实存在，不能再标为“可能是历史定制”。
- `groups` 有 178 条，`main` 160、`iplk` 18，已有倍率、图片/视频/音频、模型价卡和利润字段。当前 `profit_control_enabled` 统计为 0，目标迁移必须保留字段并核对实际价格策略是否由其他开关承载。
- `usage_logs` 有 350,593 条，含 `input_cost`、`output_cost`、缓存成本、`total_cost`、`actual_cost`、媒体字段、请求归因和上游模型字段。历史账单不能只映射成 New API 整数 quota 后丢掉成本侧字段，至少要把旧表只读归档或建立等价历史明细表。
- `payment_orders` 有 127 条，已完成 111、取消 8、过期 8，微信支付 111、支付宝 14、钱包 2。支付订单当前没有 pending。订单、支付渠道快照、重复回调幂等字段需要完整迁移，真实 ZPay 复测应在隔离副本进行。
- `announcements` 8 条均为 active，`announcement_reads` 521 条，139 个用户有已读记录。历史公告和已读状态有真实数据，前端公告迁移不能只接 New API 配置公告。
- DC9 `sub2api_plugin_bindings`、`sub2api_plugin_installations` 和三张 batch image 表均为 0。插件能力可以在新架构重新接入，但不能声称有历史任务可恢复。媒体长任务要新建隔离测试样本并验证取消、重试、重启恢复、工件权限与脱敏。

### 修正后的主线动作

1. 以 [DC9 pg_dump](C:/srv/realyu-dc9-snapshots/dc9-postgres-20261219T074100Z/realyu_production.dump) 为唯一首轮迁移输入，禁止继续从 synthetic `preview.db` 或本机 65 用户 SQLite 库推断迁移完成。
2. 在隔离 PostgreSQL 或 SQLite 目标导入后，逐表输出源/目标计数、主键范围、余额聚合、registration_site 集合、pricing_site 集合、返利账本流水、订单状态、reserved funding、平台配额、团队成员关系和公告已读关系。
3. 先迁身份与资产，再迁历史日志和归因，最后迁配置、公告与任务插件绑定。任何非空源表没有目标等价物都要阻塞放行，并记录保留在只读归档表的方案。
4. 3310 重新构建并指向 DC9 数据副本后，优先验证原账号登录、个人资料、余额、Key、团队 owner/member 可见范围、公告和订单。登录为空的情况在这一步解决前，不进入真实模型消费或支付测试。

本报告的放行结论仍是 BLOCKED。现在已经具备真实 DC9 源快照，下一步是把这份快照导入隔离目标并完成逐表对账。


> **一致性观察**：DC9 `user_platform_quotas` 在最早单条 SQL 盘点时短暂返回 1 行，后续同一连接路径复查为 0，导出的 `sub2api_snapshot.json` 与 pg_dump 中也为 0。该表不能仅凭一次瞬时查询判定，正式冻结时需要两次只读读数和快照内计数一致后才可放行。
